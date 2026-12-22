"""Running the AI workers over events (index.ts AI routes and batchAi.ts).

Single events are analysed in the request. Bulk runs and the staged batch run in the
background as asyncio tasks, one of each kind at a time, with the same status objects the Node
server kept in memory. ``DemoAi.shutdown`` stops them and the workers when the app stops.
"""

import asyncio
import contextlib
import logging
import math
import os
import re
from collections.abc import Awaitable, Callable
from typing import Any

from oacs.services.demo import js
from oacs.services.demo.js import UNDEFINED, get, truthy
from oacs.services.demo.paths import DemoPaths
from oacs.services.demo.store import DemoStore, read_jsonl, write_text_atomic
from oacs.services.demo.workers import DemoWorkers, WorkerError

logger = logging.getLogger(__name__)

SPARK_CONF_MIN = 0.45  # OACS_SPARK_CONF_MIN
EQUIPMENT_CONF_MIN = 0.5  # OACS_EQUIPMENT_CONF_MIN

VLM_UNAVAILABLE = "VLM worker unavailable. Run ai/scripts/setup_arc_vlm.sh first."
EQUIPMENT_UNAVAILABLE = (
    "OHL detector unavailable. Run ai/scripts/setup_yolo.sh and make sure section/neutral "
    "YOLO weights exist."
)
SPARK_UNAVAILABLE = (
    "Spark detector unavailable. Add ai/scripts/spark_detect_server.py and dual-head weights."
)


def error_message(exc: BaseException) -> str:
    """``(e as Error).message``."""
    return str(exc)


# ---------------------------------------------------------------- media and paths


def _playable(view: Any, side: str) -> bool:
    asset = get(get(view, "assets"), f"{side}_mp4")
    return (
        truthy(get(asset, "exists"))
        and not truthy(get(asset, "is_zero_byte"))
        and truthy(get(view, f"{side}_mp4"))
    )


def analyzable_videos(paths: DemoPaths, view: Any) -> dict[str, str]:
    """Absolute paths of the cameras with a playable video, by side."""
    videos: dict[str, str] = {}
    for side in ("left", "right"):
        if view is not None and _playable(view, side):
            videos[side] = paths.resolve(js.to_string(view[f"{side}_mp4"]))
    return videos


def repo_rel(paths: DemoPaths, abs_or_rel: Any) -> str:
    """A worker's output path relative to the repository root, with forward slashes."""
    text = js.to_string(abs_or_rel)
    abs_path = os.path.normpath(text) if os.path.isabs(text) else paths.resolve(text)
    rel = os.path.relpath(abs_path, paths.repo_root)
    return "" if rel == "." else rel.replace(os.sep, "/")


def _relativize_spark_side(paths: DemoPaths, view: Any, side: str, block: Any) -> dict[str, Any]:
    annotated = get(block, "annotated_video")
    frames = get(block, "annotated_frames")
    return {
        **block,
        "video": get(view, f"{side}_mp4"),
        "annotated_video": repo_rel(paths, annotated) if truthy(annotated) else annotated,
        "annotated_frames": UNDEFINED
        if js.nullish(frames)
        else [{**f, "image_path": repo_rel(paths, get(f, "image_path"))} for f in frames],
    }


# ---------------------------------------------------------------- one event


async def analyze_vlm_one(
    paths: DemoPaths, store: DemoStore, workers: DemoWorkers, view: dict[str, Any]
) -> dict[str, Any] | None:
    videos = analyzable_videos(paths, view)
    if not videos:
        raise WorkerError("No playable media to analyze")
    pred = await workers.vlm.analyze_event(view["event_id"], videos)
    model_prediction = {k: v for k, v in pred.items() if k != "event_id"}
    return await store.upsert_prediction(view["event_id"], model_prediction)


async def analyze_spark_one(
    paths: DemoPaths, store: DemoStore, workers: DemoWorkers, view: dict[str, Any]
) -> dict[str, Any] | None:
    videos = analyzable_videos(paths, view)
    if not videos:
        raise WorkerError("No playable media to analyze")
    raw = await workers.spark.analyze(view["event_id"], videos, SPARK_CONF_MIN)
    sides = raw["sides"]
    result = {
        **raw,
        "event_id": view["event_id"],
        "sides": {
            side: _relativize_spark_side(paths, view, side, get(sides, side))
            if truthy(get(sides, side))
            else UNDEFINED
            for side in ("left", "right")
        },
    }
    return await store.upsert_spark_detection(view["event_id"], result)


async def analyze_equipment_one(
    paths: DemoPaths,
    store: DemoStore,
    workers: DemoWorkers,
    view: dict[str, Any],
    confidence_threshold: float | None = None,
) -> dict[str, Any] | None:
    videos = analyzable_videos(paths, view)
    if not videos:
        raise WorkerError("No playable media to analyze")
    result = await workers.equipment.analyze(
        view["event_id"],
        videos,
        EQUIPMENT_CONF_MIN if confidence_threshold is None else confidence_threshold,
    )
    sides = result["sides"]

    def side_block(side: str) -> Any:
        block = get(sides, side)
        if not truthy(block):
            return UNDEFINED
        annotated = get(block, "annotated_video")
        return {
            **block,
            "video": get(view, f"{side}_mp4"),
            "annotated_video": repo_rel(paths, annotated) if truthy(annotated) else annotated,
        }

    rel_result = {**result, "sides": {"left": side_block("left"), "right": side_block("right")}}
    return await store.upsert_equipment_detection(view["event_id"], rel_result)


def confidence_threshold_from_body(body: Any) -> float | None:
    raw = js.coalesce(get(body, "confidenceThreshold"), get(body, "conf"))
    if js.nullish(raw) or raw == "":
        return None
    value = js.to_number(raw)
    if not js.is_finite(value):
        return None
    return js.js_max(0.01, js.js_min(0.99, value))


# ---------------------------------------------------------------- bulk runs


def _job_state() -> dict[str, Any]:
    return {
        "running": False,
        "total": 0,
        "processed": 0,
        "lastEvent": None,
        "startedAt": None,
        "finishedAt": None,
        "error": None,
    }


class BulkJob:
    """One model over many events in the background (vlmJob, equipmentJob, sparkJob)."""

    def __init__(self, log_action: str) -> None:
        self.state = _job_state()
        self.log_action = log_action
        self.task: asyncio.Task[None] | None = None

    @property
    def running(self) -> bool:
        return bool(self.state["running"])

    def start(
        self,
        store: DemoStore,
        targets: list[dict[str, Any]],
        actor: str,
        analyze: Callable[[dict[str, Any]], Awaitable[Any]],
    ) -> None:
        self.state.update(
            running=True,
            total=len(targets),
            processed=0,
            lastEvent=None,
            startedAt=js.iso_now(),
            finishedAt=None,
            error=None,
        )
        self.task = asyncio.create_task(self._run(store, targets, actor, analyze))

    async def _run(
        self,
        store: DemoStore,
        targets: list[dict[str, Any]],
        actor: str,
        analyze: Callable[[dict[str, Any]], Awaitable[Any]],
    ) -> None:
        last_error: str | None = None
        for i, view in enumerate(targets):
            try:
                await analyze(view)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                last_error = f"{view['event_id']}: {error_message(exc)}"
            self.state["processed"] = i + 1
            self.state["lastEvent"] = view["event_id"]
        self.state["running"] = False
        self.state["finishedAt"] = js.iso_now()
        self.state["error"] = last_error
        await store.log(
            {
                "actor": actor,
                "action": self.log_action,
                "detail": f"analyzed {self.state['processed']}/{self.state['total']} events",
            }
        )


# ---------------------------------------------------------------- staged batch (batchAi.ts)


def _top_ohl_class(view: Any) -> Any:
    best: tuple[Any, Any] | None = None
    sides = get(get(view, "equipment_detection"), "sides")
    for side in ("left", "right"):
        for seg in js.coalesce(get(get(sides, side), "segments"), []):
            conf = get(seg, "max_confidence")
            if best is None or js.less_than(best[0], conf):
                best = (conf, get(seg, "class_name"))
    return None if best is None else best[1]


def format_queue_ai_label(view: Any) -> str:
    spark = get(view, "spark_detection")
    status = get(spark, "status")
    if status == "not_analyzed":
        return "Not analyzed"
    if status == "error":
        return "Spark error"
    summary = get(spark, "summary")
    if not truthy(get(summary, "detected")):
        return "No spark detected"
    tier = js.coalesce(get(summary, "peak_tier"), "Spark")
    ohl = _top_ohl_class(view)
    return f"{js.to_string(tier)} · {js.to_string(ohl)}" if truthy(ohl) else tier


def default_staging_selection(row: dict[str, Any]) -> bool:
    if row["ai_label"] in ("Not analyzed", "No spark detected"):
        return False
    return bool(row["ai_label"] != "Spark error")


def _empty_row(event_id: Any) -> dict[str, Any]:
    return {
        "event_id": event_id,
        "ai_label": "Not analyzed",
        "spark_peak_tier": None,
        "spark_peak_conf": None,
        "ohl_class": None,
        "vlm_label": None,
        "spark_status": "pending",
        "equipment_status": "pending",
        "vlm_status": "pending",
        "selected_for_import": False,
        "error": None,
    }


_SAFE_BATCH_ID = re.compile(r"[^/\\\0]+")


class Staging:
    """The staged batches under data/curated/catalog/alarm_queue_staging."""

    def __init__(self, paths: DemoPaths) -> None:
        self.dir = paths.alarm_queue_staging_dir

    def manifest_path(self, batch_id: str) -> str:
        return os.path.join(self.dir, f"{batch_id}.json")

    def write_manifest(self, batch: dict[str, Any]) -> None:
        write_text_atomic(self.manifest_path(batch["batch_id"]), js.stringify(batch, 2) + "\n")

    def append(self, batch_id: str, name: str, line: dict[str, Any]) -> None:
        folder = os.path.join(self.dir, batch_id)
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, f"{name}.jsonl"), "a", encoding="utf-8", newline="") as f:
            f.write(js.stringify(line) + "\n")

    def read(self, batch_id: str) -> dict[str, Any] | None:
        if not _SAFE_BATCH_ID.fullmatch(batch_id):
            return None
        path = self.manifest_path(batch_id)
        if not os.path.exists(path):
            return None
        with open(path, encoding="utf-8", errors="replace", newline="") as f:
            batch: dict[str, Any] = js.parse(f.read())
        return batch

    def latest(self) -> dict[str, Any] | None:
        if not os.path.exists(self.dir):
            return None
        best: dict[str, Any] | None = None
        for name in sorted(os.listdir(self.dir)):
            if not name.endswith(".json"):
                continue
            with open(os.path.join(self.dir, name), encoding="utf-8", errors="replace") as f:
                batch = js.parse(f.read())
            if best is None or js.less_than(get(best, "started_at"), get(batch, "started_at")):
                best = batch
        return best

    def update_selection(
        self, batch_id: str, event_id: str, selected: bool
    ) -> dict[str, Any] | None:
        batch = self.read(batch_id)
        if batch is None:
            return None
        row = next((r for r in batch["rows"] if get(r, "event_id") == event_id), None)
        if row is not None:
            row["selected_for_import"] = selected
        self.write_manifest(batch)
        return batch

    def staged_predictions(self, batch_id: str) -> dict[str, dict[Any, Any]]:
        folder = os.path.join(self.dir, batch_id)
        out: dict[str, dict[Any, Any]] = {}
        for name in ("spark", "equipment", "vlm"):
            rows: dict[Any, Any] = {}
            for row in read_jsonl(os.path.join(folder, f"{name}.jsonl")):
                if truthy(get(row, "event_id")):
                    rows[row["event_id"]] = row
            out[name] = rows
        return out


def positive_floor(value: Any) -> float | None:
    """``typeof v === "number" && v > 0 ? Math.floor(v) : undefined``."""
    if isinstance(value, bool) or not isinstance(value, int | float) or not value > 0:
        return None
    return float(value) if math.isinf(value) else float(math.floor(value))


def _batch_job_state() -> dict[str, Any]:
    return {
        "running": False,
        "batch_id": None,
        "total": 0,
        "processed": 0,
        "current_event_id": None,
        "started_at": None,
        "finished_at": None,
        "error": None,
        "options": None,
    }


class DemoAi:
    """Workers, bulk jobs and the staged batch for one app (held on ``app.state.demo_ai``)."""

    def __init__(self, paths: DemoPaths, store: DemoStore) -> None:
        self.paths = paths
        self.store = store
        self.workers = DemoWorkers.from_paths(paths)
        self.vlm_job = BulkJob("run_vlm")
        self.equipment_job = BulkJob("run_equipment_detection")
        self.spark_job = BulkJob("run_spark_detection")
        self.batch_job = _batch_job_state()
        self.staging = Staging(paths)
        self._batch_task: asyncio.Task[None] | None = None

    async def shutdown(self) -> None:
        """Stop background jobs and kill the workers (on app shutdown)."""
        tasks = [
            t
            for t in (
                self.vlm_job.task,
                self.equipment_job.task,
                self.spark_job.task,
                self._batch_task,
            )
            if t is not None and not t.done()
        ]
        for task in tasks:
            task.cancel()
        for task in tasks:
            with contextlib.suppress(BaseException):
                await task
        await self.workers.shutdown()

    # ------------------------------------------------------------ staged batch

    async def _spark_for_event(
        self, view: dict[str, Any], batch_id: str, reanalyze: bool
    ) -> tuple[dict[str, Any], Any]:
        spark = view["spark_detection"]
        if not reanalyze and get(spark, "status") == "analyzed":
            summary = get(spark, "summary")
            return {
                "spark_status": "skipped",
                "spark_peak_tier": get(summary, "peak_tier"),
                "spark_peak_conf": get(summary, "max_spark_conf"),
            }, spark
        if not self.workers.spark.is_available():
            return {"spark_status": "error", "error": "Spark worker unavailable"}, None
        videos = analyzable_videos(self.paths, view)
        if not videos:
            return {"spark_status": "skipped", "error": "no playable media"}, None
        raw = await self.workers.spark.analyze(view["event_id"], videos)
        result = {**raw, "event_id": view["event_id"]}
        sides: dict[str, Any] = {}
        for side in ("left", "right"):
            block = get(get(result, "sides"), side)
            if truthy(block):
                sides[side] = _relativize_spark_side(self.paths, view, side, block)
        result = {**result, "sides": sides}
        self.staging.append(batch_id, "spark", result)
        summary = get(result, "summary")
        return {
            "spark_status": "done",
            "spark_peak_tier": get(summary, "peak_tier"),
            "spark_peak_conf": get(summary, "max_spark_conf"),
        }, result

    async def _equipment_for_event(
        self, view: dict[str, Any], batch_id: str, reanalyze: bool
    ) -> tuple[dict[str, Any], Any]:
        if not reanalyze and get(view["equipment_detection"], "status") == "analyzed":
            return {"equipment_status": "skipped", "ohl_class": _top_ohl_class(view)}, view[
                "equipment_detection"
            ]
        if not self.workers.equipment.is_available():
            return {"equipment_status": "error", "error": "OHL worker unavailable"}, None
        videos = analyzable_videos(self.paths, view)
        if not videos:
            return {"equipment_status": "skipped"}, None
        raw = await self.workers.equipment.analyze(view["event_id"], videos)
        sides = raw["sides"]

        def block(side: str) -> Any:
            b = get(sides, side)
            return {**b, "video": get(view, f"{side}_mp4")} if truthy(b) else UNDEFINED

        result = {
            **raw,
            "event_id": view["event_id"],
            "sides": {"left": block("left"), "right": block("right")},
        }
        self.staging.append(batch_id, "equipment", result)
        temp_view = {**view, "equipment_detection": result}
        return {"equipment_status": "done", "ohl_class": _top_ohl_class(temp_view)}, result

    async def _vlm_for_event(
        self, view: dict[str, Any], batch_id: str, reanalyze: bool
    ) -> dict[str, Any]:
        prediction = view["model_prediction"]
        if not reanalyze and get(prediction, "arc") is not None:
            return {"vlm_status": "skipped", "vlm_label": get(prediction, "label")}
        if not self.workers.vlm.is_available():
            return {"vlm_status": "error", "error": "VLM worker unavailable"}
        videos = analyzable_videos(self.paths, view)
        if not videos:
            return {"vlm_status": "skipped"}
        pred = await self.workers.vlm.analyze_event(view["event_id"], videos)
        result = {k: v for k, v in pred.items() if k != "event_id"}
        self.staging.append(batch_id, "vlm", {"event_id": view["event_id"], **result})
        return {"vlm_status": "done", "vlm_label": get(result, "label")}

    def start_batch(
        self,
        *,
        run_spark: bool,
        run_equipment: bool,
        run_vlm: bool,
        reanalyze: bool,
        limit: float | None,
        actor: str,
    ) -> dict[str, Any]:
        """Score catalog events into a staging batch; live AI files stay as they are."""
        if self.batch_job["running"]:
            raise RuntimeError("Batch AI detection already running")
        limit = positive_floor(limit)
        opts: dict[str, Any] = {
            "runSpark": run_spark,
            "runEquipment": run_equipment,
            "runVlm": run_vlm,
            "reanalyze": reanalyze,
            "source": "catalog",
            "limit": UNDEFINED if limit is None else limit,
        }

        targets: list[dict[str, Any]] = []
        self.store.refresh()
        for key in list(self.store.order):
            if limit is not None and len(targets) >= limit:
                break
            view = self.store.get_view(key)
            if view is None or not analyzable_videos(self.paths, view):
                continue
            targets.append(view)

        batch_id = f"batch-{js.now_ms()}"
        batch: dict[str, Any] = {
            "batch_id": batch_id,
            "status": "running",
            "started_at": js.iso_now(),
            "finished_at": None,
            "options": opts,
            "total": len(targets),
            "processed": 0,
            "current_event_id": None,
            "error": None,
            "rows": [_empty_row(v["event_id"]) for v in targets],
        }
        self.batch_job.update(
            running=True,
            batch_id=batch_id,
            total=len(targets),
            processed=0,
            current_event_id=None,
            started_at=batch["started_at"],
            finished_at=None,
            error=None,
            options=opts,
        )
        self.staging.write_manifest(batch)
        self._batch_task = asyncio.create_task(self._run_batch(batch, targets, opts, actor))
        return {"batch_id": batch_id, "total": len(targets)}

    async def _run_batch(
        self,
        batch: dict[str, Any],
        targets: list[dict[str, Any]],
        opts: dict[str, Any],
        actor: str,
    ) -> None:
        batch_id = batch["batch_id"]
        last_error: str | None = None
        for i, original in enumerate(targets):
            view = original
            batch["current_event_id"] = view["event_id"]
            self.batch_job["current_event_id"] = view["event_id"]
            row = batch["rows"][i]
            try:
                if opts["runSpark"]:
                    fields, result = await self._spark_for_event(view, batch_id, opts["reanalyze"])
                    row.update(fields)
                    if result is not None:
                        view = {**view, "spark_detection": result}
                else:
                    row["spark_status"] = "skipped"
                if opts["runEquipment"]:
                    fields, result = await self._equipment_for_event(
                        view, batch_id, opts["reanalyze"]
                    )
                    row.update(fields)
                    if result is not None:
                        view = {**view, "equipment_detection": result}
                else:
                    row["equipment_status"] = "skipped"
                if opts["runVlm"]:
                    row.update(await self._vlm_for_event(view, batch_id, opts["reanalyze"]))
                else:
                    row["vlm_status"] = "skipped"
                row["ai_label"] = format_queue_ai_label(view)
                summary = get(view["spark_detection"], "summary")
                if not truthy(row["spark_peak_tier"]) and truthy(get(summary, "detected")):
                    row["spark_peak_tier"] = get(summary, "peak_tier")
                    row["spark_peak_conf"] = get(summary, "max_spark_conf")
                row["selected_for_import"] = default_staging_selection(row)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                last_error = f"{view['event_id']}: {error_message(exc)}"
                row["error"] = last_error
                for flag, status in (
                    ("runSpark", "spark_status"),
                    ("runEquipment", "equipment_status"),
                    ("runVlm", "vlm_status"),
                ):
                    if opts[flag] and row[status] == "pending":
                        row[status] = "error"
            batch["processed"] = i + 1
            self.batch_job["processed"] = i + 1
            # In a thread: the manifest grows with the batch, and the loop must not hold up
            # other requests between events.
            await asyncio.to_thread(self.staging.write_manifest, batch)

        batch["status"] = "error" if last_error else "complete"
        batch["finished_at"] = js.iso_now()
        batch["error"] = last_error
        batch["current_event_id"] = None
        self.batch_job.update(
            running=False,
            finished_at=batch["finished_at"],
            error=last_error,
            current_event_id=None,
        )
        self.staging.write_manifest(batch)
        await self.store.log(
            {
                "actor": actor,
                "action": "batch_ai_detection",
                "detail": f"{batch['processed']}/{batch['total']} events in {batch_id}",
            }
        )

    async def import_staging(self, batch_id: str, mode: str, actor: str) -> dict[str, Any]:
        batch = self.staging.read(batch_id)
        if batch is None:
            raise ValueError("staging batch not found")
        event_ids = [r["event_id"] for r in batch["rows"] if truthy(get(r, "selected_for_import"))]
        staged = self.staging.staged_predictions(batch_id)
        result = await self.store.import_alarm_queue_staging(batch_id, event_ids, mode, staged)
        batch["status"] = "imported"
        batch["finished_at"] = js.coalesce(get(batch, "finished_at"), js.iso_now())
        self.staging.write_manifest(batch)
        await self.store.log(
            {
                "actor": actor,
                "action": "import_alarm_queue_staging",
                "detail": f"{result['imported_count']} event(s) from {batch_id} ({mode})",
            }
        )
        return result

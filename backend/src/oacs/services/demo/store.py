"""The demo event store: the catalog and the label files under data/curated, held in memory.

A port of the Node demo server's store.js. It reads and writes the same JSONL files, line for
line in the same shape. The Node server still runs some routes that write these files (AI
predictions, alarm-queue flags, the activity log), so before each read the store checks each
file's modification time and size, and reloads a file that changed on disk. Its own writes are
remembered, so it does not reload what it wrote itself.

Mutations take ``lock``, so two requests in this process never interleave their writes.
"""

import asyncio
import contextlib
import logging
import os
import tempfile
from collections.abc import Callable
from typing import Any

from oacs.services.demo import js
from oacs.services.demo.js import UNDEFINED, coalesce, get, truthy
from oacs.services.demo.paths import DemoPaths
from oacs.services.demo.samples import DEMO_V21_SAMPLES, apply_demo_sample, sample_for_event
from oacs.services.demo.v8sort import js_sort
from oacs.services.demo.vlm import NOT_ANALYZED, merge_vlm_side_results

logger = logging.getLogger(__name__)

HUMAN_LABELS = "human_labels.jsonl"
ARC_SEGMENTS = "arc_segments.jsonl"
COMMENTS = "comments.jsonl"
ACTIVITY_LOG = "activity_log.jsonl"
VLM_PREDICTIONS = "vlm_predictions.jsonl"
SPARK_PREDICTIONS = "spark_predictions.jsonl"
EQUIPMENT_DETECTIONS = "equipment_detections.jsonl"

NOT_ANALYZED_EQUIPMENT: dict[str, Any] = {
    "event_id": "",
    "status": "not_analyzed",
    "model_version": "yolo-section-insulator-v1",
    "confidence_threshold": None,
    "neutral_confidence_threshold": None,
    "analyzed_at": None,
    "error": None,
    "sides": {},
    "summary": {
        "box_count": 0,
        "neutral_box_count": 0,
        "annotated_frame_count": 0,
        "segment_count": 0,
        "detected": False,
        "max_confidence": 0,
        "max_neutral_confidence": 0,
    },
}

NOT_ANALYZED_SPARK: dict[str, Any] = {
    "event_id": "",
    "status": "not_analyzed",
    "model_version": "spark-dualhead-v2.1",
    "confidence_threshold": None,
    "analyzed_at": None,
    "error": None,
    "sides": {},
    "summary": {
        "box_count": 0,
        "segment_count": 0,
        "detected": False,
        "max_spark_conf": 0,
        "peak_tier": None,
        "peak_timestamp_ms": None,
        "annotated_frame_count": 0,
    },
}

_Signature = tuple[int, int, int] | None


def _signature(path: str) -> _Signature:
    try:
        st = os.stat(path)
    except OSError:
        return None
    return (st.st_mtime_ns, st.st_size, st.st_ino)


def read_jsonl(path: str) -> list[Any]:
    """Every line that parses; malformed lines are skipped, as the Node server did."""
    try:
        with open(path, encoding="utf-8", errors="replace", newline="") as f:
            text = f.read()
    except FileNotFoundError:
        return []
    out = []
    for line in text.split("\n"):
        trimmed = js.trim(line)
        if not trimmed:
            continue
        try:
            out.append(js.parse(trimmed))
        except ValueError:
            continue
    return out


def _key(value: Any) -> Any:
    """A dict key for a Map key read from a file (JavaScript Maps key objects by identity)."""
    try:
        hash(value)
    except TypeError:
        return object()
    return UNDEFINED if value is UNDEFINED else value


def _sort_newest_first(records: list[Any]) -> list[Any]:
    """``records.sort((a, b) => (a.sort_key < b.sort_key ? 1 : -1))``."""

    def compare(a: Any, b: Any) -> int:
        return 1 if js.less_than(get(a, "sort_key"), get(b, "sort_key")) else -1

    return js_sort(records, compare)


def write_text_atomic(path: str, text: str) -> None:
    """Replace a file's contents in one step, so a reader never sees half a file."""
    folder = os.path.dirname(path)
    os.makedirs(folder, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=folder, prefix=f".{os.path.basename(path)}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            f.write(text)
        try:
            os.chmod(tmp, os.stat(path).st_mode & 0o777)
        except FileNotFoundError:
            os.chmod(tmp, 0o644)
        os.replace(tmp, path)
    except BaseException:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(tmp)
        raise


def _jsonl_text(rows: list[Any]) -> str:
    lines = [js.stringify(r) for r in rows]
    return "\n".join(lines) + ("\n" if lines else "")


class DemoStore:
    """The demo catalog, labels, segments, comments, AI results and activity log."""

    def __init__(self, paths: DemoPaths) -> None:
        self.paths = paths
        self.lock = asyncio.Lock()
        self.catalog: dict[Any, dict[str, Any]] = {}
        self.order: list[Any] = []  # event IDs, newest first
        self.labels: dict[Any, dict[str, Any]] = {}
        self.segments: dict[Any, list[Any]] = {}
        self.comments: dict[Any, list[Any]] = {}
        self.predictions: dict[Any, dict[str, Any]] = {}
        self.spark: dict[Any, Any] = {}
        self.equipment: dict[Any, Any] = {}
        self._activity: list[Any] = []
        self._loaders: dict[str, Callable[[], None]] = {
            paths.events_jsonl: self._load_catalog,
            paths.label_file(HUMAN_LABELS): self._load_labels,
            paths.label_file(ARC_SEGMENTS): self._load_segments,
            paths.label_file(COMMENTS): self._load_comments,
            paths.label_file(ACTIVITY_LOG): self._load_activity,
            paths.label_file(VLM_PREDICTIONS): self._load_predictions,
            paths.label_file(EQUIPMENT_DETECTIONS): self._load_equipment,
            paths.label_file(SPARK_PREDICTIONS): self._load_spark,
        }
        self._seen: dict[str, _Signature | str] = dict.fromkeys(self._loaders, "unread")

    # ------------------------------------------------------------------ loading

    def refresh(self) -> None:
        """Reload every file that changed on disk since it was last read or written here."""
        for path, loader in self._loaders.items():
            sig = _signature(path)
            if self._seen[path] != sig:
                loader()
                self._seen[path] = sig

    def _mark_written(self, path: str) -> None:
        self._seen[path] = _signature(path)

    def _load_catalog(self) -> None:
        self.catalog = {}
        self.order = []
        for rec in _sort_newest_first(read_jsonl(self.paths.events_jsonl)):
            if not isinstance(rec, dict):
                continue
            key = _key(get(rec, "event_id"))
            self.catalog[key] = rec
            self.order.append(key)

    def _load_labels(self) -> None:
        self.labels = {}
        for row in read_jsonl(self.paths.label_file(HUMAN_LABELS)):
            if not isinstance(row, dict):
                continue
            self.labels[_key(get(row, "event_id"))] = {
                "human_label": get(row, "human_label"),
                "reviewer": get(row, "reviewer"),
                "reviewed_at": get(row, "reviewed_at"),
                "verification_status": coalesce(get(row, "verification_status"), "unverified"),
                "detection_verdict": coalesce(get(row, "detection_verdict"), None),
                "detection_verdicts": coalesce(get(row, "detection_verdicts"), None),
                "retrain": coalesce(get(row, "retrain"), None),
            }

    def _load_grouped(self, name: str) -> dict[Any, list[Any]]:
        grouped: dict[Any, list[Any]] = {}
        for row in read_jsonl(self.paths.label_file(name)):
            if isinstance(row, dict):
                grouped.setdefault(_key(get(row, "event_id")), []).append(row)
        return grouped

    def _load_segments(self) -> None:
        self.segments = self._load_grouped(ARC_SEGMENTS)

    def _load_comments(self) -> None:
        self.comments = self._load_grouped(COMMENTS)

    def _load_activity(self) -> None:
        self._activity = read_jsonl(self.paths.label_file(ACTIVITY_LOG))

    def _load_predictions(self) -> None:
        self.predictions = {}
        for row in read_jsonl(self.paths.label_file(VLM_PREDICTIONS)):
            if isinstance(row, dict):
                rest = {k: v for k, v in row.items() if k != "event_id"}
                self.predictions[_key(get(row, "event_id"))] = rest

    def _load_by_event(self, name: str) -> dict[Any, Any]:
        rows: dict[Any, Any] = {}
        for row in read_jsonl(self.paths.label_file(name)):
            if truthy(get(row, "event_id")):
                rows[_key(row["event_id"])] = row
        return rows

    def _load_equipment(self) -> None:
        self.equipment = self._load_by_event(EQUIPMENT_DETECTIONS)

    def _load_spark(self) -> None:
        self.spark = self._load_by_event(SPARK_PREDICTIONS)

    # ------------------------------------------------------------------ views

    def get_view(self, event_id: Any) -> dict[str, Any] | None:
        self.refresh()
        rec = self.catalog.get(event_id)
        return None if rec is None else self._to_view(event_id, rec)

    def all_views(self) -> list[dict[str, Any]]:
        self.refresh()
        return [self._to_view(key, self.catalog[key]) for key in self.order]

    @property
    def activity(self) -> list[Any]:
        self.refresh()
        return self._activity

    def has_event(self, event_id: str) -> bool:
        self.refresh()
        return event_id in self.catalog

    def _to_view(self, key: Any, rec: dict[str, Any]) -> dict[str, Any]:
        event_id = get(rec, "event_id")
        catalog_rec = apply_demo_sample(self.paths, rec) if sample_for_event(event_id) else rec
        label = self.labels.get(key)
        segs = self.segments.get(key, [])
        arc_duration: Any = None
        if segs:
            arc_duration = 0
            for s in segs:
                arc_duration = arc_duration + js.js_max(0, js.to_number(get(s, "duration_ms")))
        prediction = self.predictions.get(key)
        sides = get(prediction, "sides")
        if truthy(sides):
            analyzed_at = coalesce(get(prediction, "analyzed_at"), UNDEFINED)
            model_prediction = merge_vlm_side_results(
                sides, js.iso_now() if analyzed_at is UNDEFINED else analyzed_at
            )
        else:
            model_prediction = prediction if prediction is not None else NOT_ANALYZED

        view = dict(catalog_rec)
        view["model_prediction"] = model_prediction
        spark = self.spark.get(key)
        view["spark_detection"] = (
            spark if spark is not None else {**NOT_ANALYZED_SPARK, "event_id": event_id}
        )
        equipment = self.equipment.get(key)
        view["equipment_detection"] = (
            equipment if equipment is not None else {**NOT_ANALYZED_EQUIPMENT, "event_id": event_id}
        )
        view["human_label"] = coalesce(get(label, "human_label"), None)
        view["arc_segments"] = segs
        view["comments"] = self.comments.get(key, [])
        view["derived"] = {
            "has_temporal_label": len(segs) > 0,
            "arc_duration_ms": _int_if_whole(arc_duration),
        }
        view["verification_status"] = coalesce(get(label, "verification_status"), "unverified")
        view["reviewer"] = coalesce(get(label, "reviewer"), None)
        view["reviewed_at"] = coalesce(get(label, "reviewed_at"), None)
        view["detection_verdict"] = coalesce(get(label, "detection_verdict"), None)
        view["detection_verdicts"] = coalesce(get(label, "detection_verdicts"), None)
        view["retrain"] = coalesce(get(label, "retrain"), None)
        return view

    # ------------------------------------------------------------------ mutations

    async def record_verdict(
        self,
        event_id: str,
        target: dict[str, Any],
        reviewer: Any,
        retrain: Any,
        total_ai: int | None = None,
    ) -> dict[str, Any] | None:
        """Record a reviewer's verdict on one AI detection.

        ``target`` is ``{detection_id, side, start_ms, end_ms, verdict}``. Each detection's
        verdict is kept in ``detection_verdicts`` under its ID (a new verdict replaces that
        detection's old one). The event is verified once ``total_ai`` detections have one;
        without ``total_ai`` a single verdict verifies it. ``detection_verdict`` and the
        ``Detection correct/incorrect`` label sum up all verdicts: incorrect if any is.

        (The Node store took a verdict string here while its route passed this target, so it
        never kept per-detection verdicts; this replaces that behaviour.)
        """
        verdict = target["verdict"]
        async with self.lock:
            self.refresh()
            if event_id not in self.catalog:
                return None
            prev = self.labels.get(event_id)
            now = js.iso_now()

            verdicts: dict[str, Any] = dict(get(prev, "detection_verdicts") or {})
            entry: dict[str, Any] = {
                "detection_id": target["detection_id"],
                "side": target["side"],
                "start_ms": target["start_ms"],
                "end_ms": target["end_ms"],
                "verdict": verdict,
                "reviewed_at": now,
            }
            if verdict == "incorrect":
                entry["ls_task_id"] = js.coalesce(get(retrain, "task_id"), None)
            verdicts[str(target["detection_id"])] = entry

            any_incorrect = any(v.get("verdict") == "incorrect" for v in verdicts.values())
            overall = "incorrect" if any_incorrect else "correct"
            all_reviewed = total_ai is None or len(verdicts) >= total_ai

            human_label: Any = "Detection incorrect" if any_incorrect else "Detection correct"
            prev_label = get(prev, "human_label")
            if truthy(prev_label) and prev_label not in (
                "Detection correct",
                "Detection incorrect",
            ):
                human_label = prev_label

            self.labels[event_id] = {
                "human_label": human_label,
                "reviewer": reviewer,
                "reviewed_at": now,
                "verification_status": "verified" if all_reviewed else "unverified",
                "detection_verdict": overall,
                "detection_verdicts": verdicts,
                # The latest incorrect verdict's retraining record; a correct one keeps it.
                "retrain": retrain
                if verdict == "incorrect"
                else js.coalesce(get(prev, "retrain"), None),
            }
            self._persist_labels()
            self._log(
                {
                    "actor": reviewer,
                    "action": "flag_incorrect" if verdict == "incorrect" else "mark_correct",
                    "event_id": event_id,
                    "detail": f"{target['detection_id']}: {verdict}",
                }
            )
            return self._view_after_write(event_id)

    async def set_label(
        self, event_id: str, human_label: Any, reviewer: Any
    ) -> dict[str, Any] | None:
        async with self.lock:
            self.refresh()
            if event_id not in self.catalog:
                return None
            self.labels[event_id] = {
                "human_label": human_label,
                "reviewer": reviewer,
                "reviewed_at": js.iso_now(),
                "verification_status": "verified" if truthy(human_label) else "unverified",
            }
            self._persist_labels()
            self._log(
                {
                    "actor": reviewer,
                    "action": "set_label",
                    "event_id": event_id,
                    "detail": coalesce(human_label, "(cleared)"),
                }
            )
            return self._view_after_write(event_id)

    async def set_segments(
        self, event_id: str, segments: list[Any], reviewer: Any
    ) -> dict[str, Any] | None:
        async with self.lock:
            self.refresh()
            if event_id not in self.catalog:
                return None
            now = js.iso_now()
            # Saving sends every segment: one that has not changed stays its author's.
            saved = {
                tuple(get(s, k) for k in ("segment_id", "view", "start_ms", "end_ms")): s
                for s in self.segments.get(event_id, [])
            }
            normalized = []
            for i, s in enumerate(segments):
                if s is None:
                    raise TypeError("Cannot read properties of null (reading 'segment_id')")
                start = js.to_number(get(s, "start_ms"))
                end = js.to_number(get(s, "end_ms"))
                seg = {
                    "event_id": event_id,
                    "segment_id": js.or_(get(s, "segment_id"), f"seg-{i + 1}"),
                    "view": coalesce(get(s, "view"), "both"),
                    "start_ms": _int_if_whole(js.js_round(start)),
                    "end_ms": _int_if_whole(js.js_round(end)),
                    "duration_ms": _int_if_whole(js.js_max(0, js.js_round(end - start))),
                    "reviewer": reviewer,
                    "reviewed_at": now,
                    "note": get(s, "note"),
                }
                same = saved.get((seg["segment_id"], seg["view"], seg["start_ms"], seg["end_ms"]))
                if same is not None:
                    seg["reviewer"] = get(same, "reviewer")
                    seg["reviewed_at"] = get(same, "reviewed_at")
                normalized.append(seg)
            self.segments[event_id] = normalized
            self._persist_segments()
            self._log(
                {
                    "actor": reviewer,
                    "action": "set_segments",
                    "event_id": event_id,
                    "detail": f"{len(normalized)} segment(s)",
                }
            )
            return self._view_after_write(event_id)

    async def add_comment(self, event_id: str, author: Any, text: str) -> dict[str, Any] | None:
        async with self.lock:
            self.refresh()
            if event_id not in self.catalog:
                return None
            self.comments.setdefault(event_id, []).append(
                {
                    "event_id": event_id,
                    "comment_id": f"c-{js.now_ms()}",
                    "author": author,
                    "text": text,
                    "created_at": js.iso_now(),
                }
            )
            self._persist_comments()
            self._log({"actor": author, "action": "comment", "event_id": event_id})
            return self._view_after_write(event_id)

    async def delete_event(self, event_id: str, actor: str) -> bool:
        async with self.lock:
            self.refresh()
            if event_id not in self.catalog:
                return False
            del self.catalog[event_id]
            self.order = [k for k in self.order if k != event_id]
            for table in (
                self.labels,
                self.segments,
                self.comments,
                self.predictions,
                self.spark,
                self.equipment,
            ):
                table.pop(event_id, None)
            self._persist_catalog()
            self._persist_labels()
            self._persist_segments()
            self._persist_comments()
            self._persist_predictions()
            self._persist_by_event(SPARK_PREDICTIONS, self.spark)
            self._persist_by_event(EQUIPMENT_DETECTIONS, self.equipment)
            self._log({"actor": actor, "action": "delete_event", "event_id": event_id})
            return True

    # ------------------------------------------------------------------ AI results

    async def upsert_prediction(self, event_id: str, pred: dict[str, Any]) -> dict[str, Any] | None:
        """Store one event's VLM prediction (without its event_id) and answer the view."""
        async with self.lock:
            self.refresh()
            if event_id not in self.catalog:
                return None
            self.predictions[event_id] = pred
            self._persist_predictions()
            return self._view_after_write(event_id)

    async def upsert_spark_detection(
        self, event_id: str, result: dict[str, Any]
    ) -> dict[str, Any] | None:
        async with self.lock:
            self.refresh()
            if event_id not in self.catalog:
                return None
            self.spark[event_id] = {**result, "event_id": event_id}
            self._persist_by_event(SPARK_PREDICTIONS, self.spark)
            return self._view_after_write(event_id)

    async def upsert_equipment_detection(
        self, event_id: str, result: dict[str, Any]
    ) -> dict[str, Any] | None:
        async with self.lock:
            self.refresh()
            if event_id not in self.catalog:
                return None
            self.equipment[event_id] = {**result, "event_id": event_id}
            self._persist_by_event(EQUIPMENT_DETECTIONS, self.equipment)
            return self._view_after_write(event_id)

    def reload(self, *names: str) -> None:
        """Read files again from disk: these label files, or every file when none is named."""
        paths = [self.paths.label_file(n) for n in names] if names else list(self._loaders)
        for path in paths:
            self._loaders[path]()
            self._seen[path] = _signature(path)

    def reload_ai_results(self) -> None:
        """store.loadSparkDetections() and loadEquipmentDetections()."""
        self.reload(SPARK_PREDICTIONS, EQUIPMENT_DETECTIONS)

    # ------------------------------------------------------------------ alarm queue

    async def import_alarm_queue_staging(
        self,
        batch_id: str,
        event_ids: list[Any],
        mode: str,
        staged: dict[str, dict[Any, Any]],
    ) -> dict[str, Any]:
        """Merge staged AI results for the chosen events into the live files, and flag those
        events in the alarm queue (``replace``: and take every other event out of it)."""
        async with self.lock:
            self.refresh()
            selected = set(event_ids)
            for event_id, result in staged["spark"].items():
                if event_id in selected:
                    self.spark[event_id] = result
            for event_id, result in staged["equipment"].items():
                if event_id in selected:
                    self.equipment[event_id] = result
            for event_id, pred in staged["vlm"].items():
                if event_id in selected:
                    self.predictions[event_id] = pred
            for rec in self.catalog.values():
                if get(rec, "event_id") in selected:
                    rec["metadata"] = {
                        **_metadata(rec),
                        "in_alarm_queue": True,
                        "alarm_queue_batch_id": batch_id,
                    }
                elif mode == "replace":
                    rec["metadata"] = {
                        **_metadata(rec),
                        "in_alarm_queue": False,
                        "alarm_queue_batch_id": UNDEFINED,
                    }
            self._persist_catalog()
            self._persist_by_event(SPARK_PREDICTIONS, self.spark)
            self._persist_by_event(EQUIPMENT_DETECTIONS, self.equipment)
            self._persist_predictions()
            queue_size = sum(
                1 for r in self.catalog.values() if get(_metadata(r), "in_alarm_queue") is True
            )
            return {"imported_count": len(selected), "queue_size": queue_size}

    async def clear_alarm_queue(self) -> dict[str, Any]:
        """Take every catalog row out of the alarm queue."""
        async with self.lock:
            self.refresh()
            for rec in self.catalog.values():
                metadata = {**_metadata(rec), "in_alarm_queue": False}
                metadata.pop("alarm_queue_batch_id", None)
                rec["metadata"] = metadata
            self._persist_catalog()
            return {"queue_size": 0, "cleared": len(self.catalog)}

    async def configure_demo_v21_alarm_queue(self) -> dict[str, Any]:
        """The demo queue: the five v2.1 samples in it, every other row out of it."""
        async with self.lock:
            self.refresh()
            missing = [s.event_id for s in DEMO_V21_SAMPLES if s.event_id not in self.catalog]
            for key, rec in list(self.catalog.items()):
                nxt = dict(rec)
                if sample_for_event(get(rec, "event_id")):
                    nxt = apply_demo_sample(self.paths, nxt)
                else:
                    metadata = {**_metadata(nxt), "in_alarm_queue": False}
                    for k in _DEMO_METADATA_KEYS:
                        metadata.pop(k, None)
                    nxt["metadata"] = metadata
                self.catalog[key] = nxt
            self._persist_catalog()
            return {"queue_size": len(DEMO_V21_SAMPLES), "missing_event_ids": missing}

    async def add_catalog_records(self, records: list[dict[str, Any]]) -> None:
        async with self.lock:
            self.refresh()
            for rec in records:
                self.catalog[_key(get(rec, "event_id"))] = rec
            self.order = [
                _key(get(r, "event_id")) for r in _sort_newest_first(list(self.catalog.values()))
            ]
            self._persist_catalog()

    async def log(self, entry: dict[str, Any]) -> None:
        """Append to the activity log: ``{"ts": ..., **entry}``."""
        async with self.lock:
            self.refresh()
            self._log(entry)

    def _view_after_write(self, event_id: str) -> dict[str, Any] | None:
        rec = self.catalog.get(event_id)
        return None if rec is None else self._to_view(event_id, rec)

    # ------------------------------------------------------------------ files

    def _log(self, entry: dict[str, Any]) -> None:
        full = {"ts": js.iso_now(), **entry}
        self._activity.append(full)
        path = self.paths.label_file(ACTIVITY_LOG)
        unchanged = self._seen.get(path) == _signature(path)
        os.makedirs(self.paths.labels_dir, exist_ok=True)
        with open(path, "a", encoding="utf-8", newline="") as f:
            f.write(js.stringify(full) + "\n")
        if unchanged:
            self._mark_written(path)
        # Otherwise another process appended too: leave it for refresh() to reload.

    def _write(self, path: str, rows: list[Any]) -> None:
        write_text_atomic(path, _jsonl_text(rows))
        self._mark_written(path)

    def _persist_labels(self) -> None:
        rows = [
            {"event_id": event_id, **state}
            for event_id, state in self.labels.items()
            if truthy(get(state, "human_label"))
        ]
        self._write(self.paths.label_file(HUMAN_LABELS), rows)

    def _persist_segments(self) -> None:
        rows = [s for segs in self.segments.values() for s in segs]
        self._write(self.paths.label_file(ARC_SEGMENTS), rows)

    def _persist_comments(self) -> None:
        rows = [c for comments in self.comments.values() for c in comments]
        self._write(self.paths.label_file(COMMENTS), rows)

    def _persist_predictions(self) -> None:
        rows = [{"event_id": event_id, **pred} for event_id, pred in self.predictions.items()]
        self._write(self.paths.label_file(VLM_PREDICTIONS), rows)

    def _persist_by_event(self, name: str, table: dict[Any, Any]) -> None:
        self._write(self.paths.label_file(name), list(table.values()))

    def _persist_catalog(self) -> None:
        self._write(self.paths.events_jsonl, _sort_newest_first(list(self.catalog.values())))


def _int_if_whole(value: Any) -> Any:
    """Integral floats as ints, so arithmetic results read the same as JavaScript numbers."""
    if isinstance(value, float) and value.is_integer() and abs(value) < 2**53:
        return int(value)
    return value


_DEMO_METADATA_KEYS = (
    "alarm_queue_batch_id",
    "demo_model",
    "demo_sample",
    "demo_primary_view",
    "playback_mp4",
)


def _metadata(rec: dict[str, Any]) -> dict[str, Any]:
    """``{...rec.metadata}``: an object's own keys, nothing for null or undefined."""
    metadata = rec.get("metadata")
    return dict(metadata) if isinstance(metadata, dict) else {}

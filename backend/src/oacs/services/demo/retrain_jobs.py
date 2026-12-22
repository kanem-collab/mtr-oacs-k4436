"""Spark retraining: its schedule, the training job, and the readiness numbers (retrain.ts).

The schedule and the last job live in data/curated/retraining (schedule.json, last-job.json,
last-job.log). One training run at a time: ``ai/scripts/retrain_spark_demo.py`` in the spark
detector's Python. ``run_scheduler`` checks the schedule at startup and then every hour.
"""

import asyncio
import contextlib
import logging
import math
import os
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from oacs.services.demo import js
from oacs.services.demo.analytics import build_model_performance
from oacs.services.demo.js import get, truthy
from oacs.services.demo.paths import DemoPaths
from oacs.services.demo.store import DemoStore, write_text_atomic

logger = logging.getLogger(__name__)

WELL_COVERED_MIN = 200
SCHEDULER_INTERVAL_SECONDS = 60 * 60
_LOG_TAIL = 4000
# Who the activity log names for a run the schedule started.
SCHEDULER = "schedule"
_DAY_MS = 86_400_000


def default_schedule() -> dict[str, Any]:
    return {
        "enabled": False,
        "interval_days": 30,
        "min_verified_labels": 200,
        "run_when_ready": False,
        "last_scheduled_check_at": None,
        "next_run_at": None,
    }


def default_job() -> dict[str, Any]:
    return {
        "running": False,
        "started_at": None,
        "finished_at": None,
        "pid": None,
        "exit_code": None,
        "log_tail": None,
        "smoke": False,
        "triggered_by": None,
        "error": None,
    }


def _spread(value: Any) -> dict[str, Any]:
    """``{...value}`` for a parsed JSON value."""
    if isinstance(value, dict):
        return dict(value)
    if isinstance(value, list):
        return {str(i): v for i, v in enumerate(value)}
    if isinstance(value, str):
        return {str(i): c for i, c in enumerate(value)}
    return {}


def _read_json(path: str) -> Any:
    with open(path, encoding="utf-8", errors="replace") as f:
        return js.parse(f.read())


def iso_from_ms(ms: float) -> str:
    """``new Date(ms).toISOString()``."""
    if not js.is_finite(ms):
        raise ValueError("Invalid time value")
    when = datetime.fromtimestamp(math.floor(ms) / 1000, UTC)
    return when.strftime("%Y-%m-%dT%H:%M:%S.") + f"{when.microsecond // 1000:03d}Z"


def parse_date_ms(text: Any) -> float:
    """``Date.parse`` for ISO 8601 text; NaN otherwise."""
    if not isinstance(text, str):
        return math.nan
    try:
        when = datetime.fromisoformat(text)
    except ValueError:
        return math.nan
    if when.tzinfo is None:
        # JavaScript: a date alone is UTC, a date and time without an offset is local time.
        when = when.replace(tzinfo=UTC) if len(text) <= 10 else when.astimezone()
    return when.timestamp() * 1000


class Retraining:
    """The schedule, the one training job and its child process (per app)."""

    def __init__(self, paths: DemoPaths, store: DemoStore) -> None:
        self.paths = paths
        self.store = store
        self._child: asyncio.subprocess.Process | None = None
        self._watch: asyncio.Task[None] | None = None

    def _file(self, name: str) -> str:
        return os.path.join(self.paths.retraining_dir, name)

    # ------------------------------------------------------------ schedule

    def read_schedule(self) -> dict[str, Any]:
        path = self._file("schedule.json")
        if not os.path.exists(path):
            return default_schedule()
        try:
            return {**default_schedule(), **_spread(_read_json(path))}
        except (ValueError, OSError):
            return default_schedule()

    def write_schedule(self, schedule: dict[str, Any]) -> dict[str, Any]:
        normalized = {
            **schedule,
            "interval_days": js.js_max(
                1, js.js_round(js.to_number(get(schedule, "interval_days")))
            ),
            "min_verified_labels": js.js_max(
                1, js.js_round(js.to_number(get(schedule, "min_verified_labels")))
            ),
            "last_scheduled_check_at": js.iso_now(),
        }
        if truthy(normalized.get("enabled")) and not truthy(normalized.get("next_run_at")):
            normalized["next_run_at"] = iso_from_ms(
                js.now_ms() + normalized["interval_days"] * _DAY_MS
            )
        write_text_atomic(self._file("schedule.json"), js.stringify(normalized, 2) + "\n")
        return normalized

    # ------------------------------------------------------------ job

    @property
    def child_running(self) -> bool:
        return self._child is not None

    def read_job(self) -> dict[str, Any]:
        path = self._file("last-job.json")
        if not os.path.exists(path):
            return default_job()
        try:
            disk = _spread(_read_json(path))
        except (ValueError, OSError):
            return default_job()
        running = self.child_running and truthy(disk.get("running", js.UNDEFINED))
        return {**default_job(), **disk, "running": running}

    def _write_job(self, job: dict[str, Any]) -> None:
        write_text_atomic(self._file("last-job.json"), js.stringify(job, 2) + "\n")

    def _count_incorrect_flags(self) -> int:
        path = self.paths.retrain_batch_jsonl
        if not os.path.exists(path):
            return 0
        with open(path, encoding="utf-8", errors="replace", newline="") as f:
            return sum(1 for line in f.read().split("\n") if js.trim(line))

    def status(self, views: list[dict[str, Any]]) -> dict[str, Any]:
        performance = build_model_performance(views)
        return {
            "schedule": self.read_schedule(),
            "job": self.read_job(),
            "readiness": performance["readiness"],
            "vlm_validation": {
                "evaluated": performance["evaluated"],
                "precision": performance["precision"],
                "recall": performance["recall"],
                "f1": performance["f1"],
            },
            "queued_incorrect_count": self._count_incorrect_flags(),
            "classes": class_coverage(views),
            "well_covered_min": WELL_COVERED_MIN,
        }

    async def start(
        self, *, smoke: bool, classes: list[str] | None, triggered_by: str, actor: str
    ) -> dict[str, Any]:
        """Start a training run. Raises RuntimeError if one is running or the script is
        missing."""
        current = self.read_job()
        if current["running"] or self._child is not None:
            raise RuntimeError("Retrain job already running")
        script = self.paths.retrain_script
        if not _exists(script):
            raise RuntimeError(f"Retrain script missing at {script} (Python worker not yet added)")

        job = {
            "running": True,
            "started_at": js.iso_now(),
            "finished_at": None,
            "pid": None,
            "exit_code": None,
            "log_tail": None,
            "smoke": smoke,
            "triggered_by": js.coalesce(triggered_by, "manual"),
            "error": None,
        }
        self._write_job(job)
        wanted = [c for c in (classes or []) if c]
        args = [script]
        if smoke:
            args.append("--smoke")
        if wanted:
            args += ["--classes", ",".join(wanted)]
        try:
            child = await asyncio.create_subprocess_exec(
                self.paths.spark_detect_python,
                *args,
                cwd=self.paths.repo_root,
                stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
        except OSError as exc:
            # Node left the job "running" forever here; record the failure instead.
            self._write_job(
                {**job, "running": False, "finished_at": js.iso_now(), "error": str(exc)}
            )
            return job
        self._child = child
        job["pid"] = child.pid
        self._write_job(job)
        self._watch = asyncio.create_task(self._follow(child, job, wanted, actor))
        return job

    async def _follow(
        self, child: asyncio.subprocess.Process, job: dict[str, Any], classes: list[str], actor: str
    ) -> None:
        tail = ""
        log_path = self._file("last-job.log")

        async def pump(stream: asyncio.StreamReader | None) -> None:
            nonlocal tail
            if stream is None:
                return
            while chunk := await stream.read(4096):
                text = chunk.decode("utf-8", "replace")
                tail = (tail + text)[-_LOG_TAIL:]
                _append(log_path, text)

        try:
            await asyncio.gather(pump(child.stdout), pump(child.stderr))
            code = await child.wait()
        finally:
            self._child = None
        exit_code = None if code < 0 else code  # Node gives null after a signal
        error = None if exit_code == 0 else f"Retrain exited with code {js.to_string(exit_code)}"
        self._write_job(
            {
                **job,
                "running": False,
                "finished_at": js.iso_now(),
                "exit_code": exit_code,
                "log_tail": js.trim(tail) or None,
                "error": error,
            }
        )
        detail = "success" if exit_code == 0 else (error or "failed")
        if classes:
            detail += f" · classes: {', '.join(classes)}"
        await self.store.log({"actor": actor, "action": "retrain_spark", "detail": detail})

    # ------------------------------------------------------------ schedule check

    async def maybe_run_scheduled(self, views: list[dict[str, Any]]) -> None:
        """Start a run when the schedule is due or enough labels are ready."""
        schedule = self.read_schedule()
        if self.read_job()["running"]:
            return
        now = js.now_ms()
        readiness = build_model_performance(views)["readiness"]
        should_run = False
        triggered_by = "schedule"
        if truthy(schedule.get("enabled")) and truthy(schedule.get("next_run_at")):
            due = parse_date_ms(schedule["next_run_at"])
            if not math.isnan(due) and now >= due:
                should_run = True
        if (
            truthy(schedule.get("run_when_ready"))
            and readiness["ready"]
            and readiness["labelled_total"] >= js.to_number(schedule.get("min_verified_labels"))
        ):
            should_run = True
            triggered_by = "threshold"
        if not should_run:
            return
        try:
            await self.start(smoke=False, classes=None, triggered_by=triggered_by, actor=SCHEDULER)
            interval = js.to_number(schedule.get("interval_days"))
            self.write_schedule(
                {
                    **schedule,
                    "last_scheduled_check_at": js.iso_now(),
                    "next_run_at": iso_from_ms(now + interval * _DAY_MS),
                }
            )
        except (RuntimeError, ValueError, OSError) as exc:
            logger.warning("Scheduled retrain skipped: %s", exc)

    async def run_scheduler(self, views: Callable[[], list[dict[str, Any]]]) -> None:
        """At startup and then hourly, as the Node server did. Runs until cancelled."""
        while True:
            try:
                await self.maybe_run_scheduled(views())
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("Scheduled retrain check failed")
            await asyncio.sleep(SCHEDULER_INTERVAL_SECONDS)

    async def shutdown(self) -> None:
        """Stop a training run still going when the app stops; it is recorded as ended."""
        child = self._child
        if child is not None and child.returncode is None:
            with contextlib.suppress(ProcessLookupError):
                child.kill()
        if self._watch is not None and not self._watch.done():
            try:
                await asyncio.wait_for(self._watch, timeout=5)
            except (TimeoutError, asyncio.CancelledError, Exception):
                self._watch.cancel()


def class_coverage(views: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Verified-label counts per class, fewest first, for the retrain class picker."""
    counts: dict[Any, int] = {}
    for v in views:
        label = get(v, "human_label")
        if get(v, "verification_status") != "verified" or not truthy(label):
            continue
        counts[label] = counts.get(label, 0) + 1
    rows = [
        {"name": name, "count": count, "well_covered": count >= WELL_COVERED_MIN}
        for name, count in counts.items()
    ]
    return sorted(rows, key=lambda r: r["count"])


def _exists(path: str) -> bool:
    return os.path.exists(path)


def _append(path: str, text: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a", encoding="utf-8", newline="") as f:
        f.write(text)

"""Resident AI workers: the VLM arc check, the OHL equipment detector and the spark detector
(vlm.ts, equipment.ts, spark.ts).

Each is one long-lived child process that loads its model once. Requests go to its stdin as
JSON lines with an ``id``; it answers on stdout with ``{"event": "ready"}`` once loaded, then
one JSON line per request with the same ``id`` (or ``{"event": "error"}`` if loading failed).
"""

import asyncio
import contextlib
import errno
import logging
import os
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from oacs.services.demo import js
from oacs.services.demo.js import get
from oacs.services.demo.paths import DemoPaths
from oacs.services.demo.vlm import merge_vlm_side_results

logger = logging.getLogger(__name__)

_STDERR_TAIL = 1000
# asyncio's default line limit is 64 KiB; detector results with every box are larger.
_LINE_LIMIT = 64 * 1024 * 1024


class WorkerError(Exception):
    """A request the worker could not answer; the message is what the client sees."""


@dataclass(frozen=True)
class WorkerSpec:
    name: str  # in messages: "VLM worker", "Spark detector", "OHL detector"
    log_prefix: str
    python: str
    args: tuple[str, ...]
    required: tuple[str, ...]  # files that must exist for the worker to be available
    env: dict[str, str]


class ResidentWorker:
    """One child process, started on first use and kept running (VlmManager and friends)."""

    def __init__(self, spec: WorkerSpec, cwd: str) -> None:
        self.spec = spec
        self.cwd = cwd
        self.state = "cold"  # cold | loading | ready | error
        self.error: str | None = None
        self._proc: asyncio.subprocess.Process | None = None
        self._next_id = 1
        self._pending: dict[int, asyncio.Future[dict[str, Any]]] = {}
        self._ready_waiters: list[asyncio.Future[None]] = []
        self._stderr_tail = ""
        self._tasks: list[asyncio.Task[None]] = []
        self._starting: asyncio.Lock | None = None

    def is_available(self) -> bool:
        return all(os.path.exists(p) for p in (self.spec.python, *self.spec.required))

    def status(self) -> dict[str, Any]:
        return {"modelState": self.state, "modelError": self.error, "pending": len(self._pending)}

    # ------------------------------------------------------------ process

    async def _ensure_started(self) -> None:
        if self._proc is not None:
            return
        if self._starting is None:
            self._starting = asyncio.Lock()
        async with self._starting:
            if self._proc is not None:
                return
            self.state = "loading"
            self.error = None
            try:
                proc = await asyncio.create_subprocess_exec(
                    self.spec.python,
                    *self.spec.args,
                    cwd=self.cwd,
                    env={**os.environ, **self.spec.env},
                    stdin=asyncio.subprocess.PIPE,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                    limit=_LINE_LIMIT,
                )
            except OSError as exc:
                # Node reports "Error: spawn <file> EACCES" and leaves waiting requests hanging;
                # here they fail with the same message instead.
                code = errno.errorcode.get(exc.errno or 0, "EUNKNOWN")
                self.state = "error"
                self.error = f"Error: spawn {self.spec.python} {code}"
                return
            self._proc = proc
            self._tasks = [
                asyncio.create_task(self._read_stdout(proc)),
                asyncio.create_task(self._read_stderr(proc)),
            ]

    async def _read_stderr(self, proc: asyncio.subprocess.Process) -> None:
        assert proc.stderr is not None  # noqa: S101
        while chunk := await proc.stderr.read(4096):
            text = chunk.decode("utf-8", "replace")
            self._stderr_tail = (self._stderr_tail + text)[-_STDERR_TAIL:]
            logger.info("[%s] %s", self.spec.log_prefix, text.rstrip())

    async def _read_stdout(self, proc: asyncio.subprocess.Process) -> None:
        assert proc.stdout is not None  # noqa: S101
        try:
            while line := await proc.stdout.readline():
                self._on_line(line.decode("utf-8", "replace"))
        finally:
            code = await proc.wait()
            self._on_exit(proc, code)

    def _on_line(self, line: str) -> None:
        trimmed = js.trim(line)
        if not trimmed:
            return
        try:
            msg = js.parse(trimmed)
        except ValueError:
            return
        event = get(msg, "event")
        if event == "ready":
            self.state = "ready"
            waiters, self._ready_waiters = self._ready_waiters, []
            for w in waiters:
                if not w.done():
                    w.set_result(None)
            return
        if event == "error":
            self.state = "error"
            self.error = js.to_string(js.coalesce(get(msg, "error"), "model load failed"))
            return
        msg_id = get(msg, "id")
        if isinstance(msg_id, int | float) and not isinstance(msg_id, bool):
            fut = self._pending.pop(int(msg_id), None) if float(msg_id).is_integer() else None
            if fut is None or fut.done():
                return
            if js.truthy(get(msg, "error")):
                fut.set_exception(WorkerError(js.to_string(msg["error"])))
            else:
                fut.set_result({k: v for k, v in msg.items() if k != "id"})

    def _on_exit(self, proc: asyncio.subprocess.Process, code: int) -> None:
        if self._proc is not proc:
            return
        exit_code = "null" if code < 0 else str(code)  # Node gives null after a signal
        err = WorkerError(
            f"{self.spec.name} exited (code {exit_code}). {self._stderr_tail.strip()[-300:]}"
        )
        pending, self._pending = self._pending, {}
        for fut in pending.values():
            if not fut.done():
                fut.set_exception(err)
        waiters, self._ready_waiters = self._ready_waiters, []
        for w in waiters:
            if not w.done():
                w.set_exception(err)
        self._proc = None
        if self.state == "loading":
            self.state = "error"
            self.error = str(err)
        else:
            self.state = "cold"

    async def shutdown(self) -> None:
        """Kill the worker (SIGKILL, as the Node server did) and stop reading it."""
        proc, self._proc = self._proc, None
        if proc is not None and proc.returncode is None:
            with contextlib.suppress(ProcessLookupError):
                proc.kill()
            with contextlib.suppress(Exception):
                await proc.wait()
        for task in self._tasks:
            task.cancel()
        for task in self._tasks:
            with contextlib.suppress(BaseException):
                await task
        self._tasks = []
        for pending in self._pending.values():
            pending.cancel()
        for waiter in self._ready_waiters:
            waiter.cancel()
        self._pending, self._ready_waiters = {}, []

    # ------------------------------------------------------------ requests

    async def request(self, payload: Callable[[int], dict[str, Any]], unavailable: str) -> Any:
        """Send one request (built from its id) once the model is ready; its answer."""
        await self._ensure_started()
        loop = asyncio.get_running_loop()
        req_id = self._next_id
        self._next_id += 1
        fut: asyncio.Future[dict[str, Any]] = loop.create_future()
        self._pending[req_id] = fut
        # The answer may never be awaited (the model failed to load); do not warn about it.
        fut.add_done_callback(lambda f: f.cancelled() or f.exception())

        if self.state == "error":
            self._pending.pop(req_id, None)
            raise WorkerError(self.error or unavailable)
        if self.state != "ready":
            ready: asyncio.Future[None] = loop.create_future()
            ready.add_done_callback(lambda f: f.cancelled() or f.exception())
            self._ready_waiters.append(ready)

            # The request failing while the model loads ends the wait too.
            def end_wait(f: asyncio.Future[dict[str, Any]]) -> None:
                if ready.done() or f.cancelled():
                    return
                exc = f.exception()
                if exc is not None:
                    ready.set_exception(exc)

            fut.add_done_callback(end_wait)
            await ready

        proc = self._proc
        if proc is None or proc.stdin is None:
            self._pending.pop(req_id, None)
            raise WorkerError(f"{self.spec.name} not running")
        proc.stdin.write((js.stringify(payload(req_id)) + "\n").encode("utf-8"))
        with contextlib.suppress(ConnectionError):
            await proc.stdin.drain()
        return await fut


# ---------------------------------------------------------------- the three workers


class VlmWorker(ResidentWorker):
    async def analyze_event(self, event_id: str, videos: dict[str, str]) -> dict[str, Any]:
        """VLM on each camera separately, merged: ``{event_id, ...prediction}``."""
        if not self.is_available():
            raise WorkerError(
                f"VLM worker unavailable. Expected python at {self.spec.python} "
                f"and {self.spec.args[0]}. Run ai/scripts/setup_arc_vlm.sh first."
            )
        sides: dict[str, Any] = {}
        analyzed_at = js.iso_now()
        for side in ("left", "right"):
            video = videos.get(side)
            if not video:
                continue

            def clip_request(i: int, s: str = side, v: str = video) -> dict[str, Any]:
                return {"id": i, "event_id": event_id, "side": s, "video": v}

            clip = await self.request(clip_request, "VLM worker error")
            sides[side] = {
                "arc": get(clip, "arc"),
                "confidence": js.coalesce(get(clip, "confidence"), 0),
                "when": get(clip, "when"),
                "evidence": get(clip, "evidence"),
                "signal": get(clip, "signal"),
                "review": get(clip, "review"),
            }
            analyzed_at = js.iso_now()
        if not sides:
            raise WorkerError("No playable media to analyze")
        return {"event_id": event_id, **merge_vlm_side_results(sides, analyzed_at)}


class DetectorWorker(ResidentWorker):
    """The spark and OHL detectors: one request per event with both videos."""

    def __init__(self, spec: WorkerSpec, cwd: str, unavailable: str) -> None:
        super().__init__(spec, cwd)
        self.unavailable_message = unavailable

    async def analyze(
        self, event_id: str, videos: dict[str, str], confidence_threshold: Any = js.UNDEFINED
    ) -> Any:
        if not self.is_available():
            raise WorkerError(self.unavailable_message)
        return await self.request(
            lambda i: {
                "id": i,
                "event_id": event_id,
                "videos": videos,
                "conf": confidence_threshold,
            },
            f"{self.spec.name} error",
        )


@dataclass
class DemoWorkers:
    vlm: VlmWorker
    equipment: DetectorWorker
    spark: DetectorWorker

    @classmethod
    def from_paths(cls, paths: DemoPaths) -> "DemoWorkers":
        root = paths.repo_root
        offline = os.environ.get("ARC_VLM_OFFLINE") == "1" or (
            os.environ.get("HF_HUB_OFFLINE") == "1"
        )
        vlm_script = paths.repo("ai", "scripts", "arc_vlm_server.py")
        vlm = VlmWorker(
            WorkerSpec(
                name="VLM worker",
                log_prefix="vlm",
                python=paths.arc_vlm_python,
                args=(vlm_script,),
                required=(vlm_script,),
                env={
                    **({"HF_HUB_OFFLINE": "1"} if offline else {}),
                    "PYTORCH_CUDA_ALLOC_CONF": "expandable_segments:True",
                },
            ),
            root,
        )
        ohl_script = paths.repo("ai", "scripts", "ohl_detect_server.py")
        section, neutral = paths.ohl_section_insulator_weights, paths.ohl_neutral_section_weights
        equipment = DetectorWorker(
            WorkerSpec(
                name="OHL detector",
                log_prefix="ohl",
                python=paths.ohl_detect_python,
                args=(ohl_script, "--weights", section, "--neutral-weights", neutral),
                required=(ohl_script, section, neutral),
                env={},
            ),
            root,
            f"OHL detector unavailable. Expected python at {paths.ohl_detect_python}, "
            f"script at {ohl_script}, section weights at {section}, "
            f"and neutral weights at {neutral}.",
        )
        spark_script = paths.repo("ai", "scripts", "spark_detect_server.py")
        weights = paths.spark_dualhead_weights
        spark = DetectorWorker(
            WorkerSpec(
                name="Spark detector",
                log_prefix="spark",
                python=paths.spark_detect_python,
                args=(spark_script, "--weights", weights),
                required=(spark_script, weights),
                env={},
            ),
            root,
            f"Spark detector unavailable. Expected python at {paths.spark_detect_python}, "
            f"script at {spark_script}, and weights at {weights}.",
        )
        return cls(vlm=vlm, equipment=equipment, spark=spark)

    async def shutdown(self) -> None:
        for worker in (self.vlm, self.equipment, self.spark):
            await worker.shutdown()

"""Demo media by repo-relative path (GET /media?path=...), as the Node server served it.

Paths must resolve inside data/ or ai/models/demos, and name a video or an image: data/ also
holds databases, secrets and logs, and data/labelstudio is never served.
An MP4 the browser may not decode is re-encoded once by ffmpeg into a ``<name>.browser.mp4``
next to it, which is served instead.
"""

import asyncio
import contextlib
import logging
import os
from dataclasses import dataclass, field

from oacs.services.demo import js
from oacs.services.demo.label_studio import run_process
from oacs.services.demo.paths import DemoPaths

logger = logging.getLogger(__name__)

MIME = {
    ".mp4": "video/mp4",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
}
# The types an upload may have. The last two are served without a type of their own.
SERVED_EXTENSIONS = frozenset({*MIME, ".mov", ".m4v"})


def content_type(path: str) -> str:
    return MIME.get(os.path.splitext(path)[1].lower(), "application/octet-stream")


def resolve_safe(paths: DemoPaths, rel: str) -> str | None:
    """The absolute path, or None when it is not a media file in a folder media may come from."""
    if "\0" in rel:
        return None
    abs_path = paths.resolve(rel)
    if os.path.splitext(abs_path)[1].lower() not in SERVED_EXTENSIONS:
        return None
    # Ignoring case, as the disk may (macOS).
    private = os.path.join(paths.data_dir, "labelstudio").lower()
    if abs_path.lower().startswith(private + os.sep):
        return None
    if any(abs_path == root or abs_path.startswith(root + os.sep) for root in paths.serve_roots):
        return abs_path
    return None


def _usable(path: str) -> bool:
    try:
        st = os.stat(path)
    except OSError:
        return False
    return os.path.isfile(path) and st.st_size > 0


def _sidecar_path(path: str) -> str | None:
    folder, name = os.path.split(path)
    stem, ext = os.path.splitext(name)
    if ext.lower() != ".mp4" or stem.endswith(".browser"):
        return None
    return os.path.join(folder, f"{stem}.browser{ext}")


@dataclass
class BrowserSafeMedia:
    """Makes browser-safe copies of MP4s, one ffmpeg job per file however many ask at once."""

    paths: DemoPaths
    _jobs: dict[str, asyncio.Task[str | None]] = field(default_factory=dict)

    async def path_for(self, abs_path: str) -> str:
        sidecar = _sidecar_path(abs_path)
        if sidecar is None:
            return abs_path
        if _usable(sidecar):
            return sidecar
        job = self._jobs.get(abs_path)
        if job is None:
            job = asyncio.create_task(self._create(abs_path, sidecar))
            self._jobs[abs_path] = job
            job.add_done_callback(lambda _: self._jobs.pop(abs_path, None))
        # A client that goes away must not cancel the encode others are waiting for.
        return (await asyncio.shield(job)) or abs_path

    def _rel(self, path: str) -> str:
        return os.path.relpath(path, self.paths.repo_root)

    async def _validate(self, path: str) -> bool:
        if not _usable(path):
            return False
        status, _, _ = await run_process(
            "ffprobe",
            [
                "-v",
                "error",
                "-select_streams",
                "v:0",
                "-show_entries",
                "stream=duration",
                "-of",
                "json",
                path,
            ],
            cwd=self.paths.repo_root,
        )
        return status == 0

    async def _create(self, source: str, sidecar: str) -> str | None:
        tmp = f"{sidecar}.{os.getpid()}.{js.now_ms()}.tmp.mp4"
        _remove(tmp)
        status, _, stderr = await run_process(
            "ffmpeg",
            [
                "-y",
                "-v",
                "error",
                "-fflags",
                "+genpts",
                "-err_detect",
                "ignore_err",
                "-i",
                source,
                "-an",
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "18",
                "-pix_fmt",
                "yuv420p",
                "-movflags",
                "+faststart",
                "-vsync",
                "cfr",
                tmp,
            ],
            cwd=self.paths.repo_root,
        )
        stderr = stderr[-4000:]
        if not await self._validate(tmp):
            _remove(tmp)
            logger.warning(
                "Could not make a browser-safe copy of %s: %s", self._rel(source), stderr.strip()
            )
            return None
        os.replace(tmp, sidecar)
        if status != 0:
            logger.warning(
                "Made a browser-safe copy of %s despite ffmpeg warnings: %s",
                self._rel(source),
                stderr.strip(),
            )
        return sidecar


def _remove(path: str) -> None:
    with contextlib.suppress(OSError):
        os.remove(path)

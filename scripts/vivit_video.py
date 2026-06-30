"""Load OPMS clips with optional start/end trim for ViViT."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Literal, Optional

import numpy as np

SideCrop = Optional[Literal["left", "right"]]


def _ffprobe_duration(path: Path) -> float | None:
    try:
        out = subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "csv=p=0",
                str(path),
            ],
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip()
        duration = float(out)
        return duration if duration > 0 else None
    except (subprocess.CalledProcessError, ValueError, OSError):
        return None


def _ffprobe_size(path: Path) -> tuple[int, int] | None:
    try:
        out = subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-select_streams",
                "v:0",
                "-show_entries",
                "stream=width,height",
                "-of",
                "csv=p=0:s=x",
                str(path),
            ],
            stderr=subprocess.DEVNULL,
            text=True,
        ).strip()
        w, h = out.split("x")
        return int(w), int(h)
    except (subprocess.CalledProcessError, ValueError, OSError):
        return None


def probe_video(path: Path) -> tuple[float, int] | None:
    """Return (fps_estimate, frame_count_estimate) or None if unreadable."""
    duration = _ffprobe_duration(path)
    if duration is None:
        return None
    fps = 25.0
    frames = max(1, int(round(duration * fps)))
    return fps, frames


def trimmed_window(
    duration_s: float,
    trim_start_s: float,
    trim_end_s: float,
) -> tuple[float, float]:
    """Return (start_t, window_s) for the trimmed segment."""
    start_t = trim_start_s
    end_t = duration_s - trim_end_s
    if end_t - start_t < 0.25:
        mid = duration_s / 2
        window = max(0.25, duration_s * 0.6)
        start_t = max(0.0, mid - window / 2)
        end_t = min(duration_s, mid + window / 2)
    return start_t, max(0.1, end_t - start_t)


def trimmed_frame_indices(
    fps: float,
    total_frames: int,
    num_frames: int,
    trim_start_s: float,
    trim_end_s: float,
) -> np.ndarray:
    """Evenly sample `num_frames` indices from [trim_start, duration - trim_end]."""
    duration = total_frames / fps
    start_t, window = trimmed_window(duration, trim_start_s, trim_end_s)
    start_frame = int(start_t * fps)
    end_frame = min(total_frames - 1, int((start_t + window) * fps))
    if end_frame <= start_frame:
        end_frame = min(start_frame + 1, total_frames - 1)
    return np.linspace(start_frame, end_frame, num_frames).astype(int)


def apply_side_crop(frames: list[np.ndarray], side: SideCrop) -> list[np.ndarray]:
    if not side:
        return frames
    from vivit_side import crop_frames_for_side

    return crop_frames_for_side(frames, side)


def read_video_frames_ffmpeg(
    path: Path,
    num_frames: int = 32,
    trim_start_s: float = 1.0,
    trim_end_s: float = 1.0,
    crop_side: SideCrop = None,
) -> list[np.ndarray]:
    """Decode frames via ffmpeg (tolerates quirky OPMS H.264 better than PyAV)."""
    duration = _ffprobe_duration(path)
    size = _ffprobe_size(path)
    if duration is None or size is None:
        raise ValueError(f"unreadable video: {path}")

    width, height = size
    start_t, window = trimmed_window(duration, trim_start_s, trim_end_s)
    sample_fps = max(1.0, num_frames / window)

    vf_parts = [f"fps={sample_fps:.4f}"]
    if crop_side == "right":
        vf_parts.append("crop=iw/2:ih:0:0")
    elif crop_side == "left":
        vf_parts.append("crop=iw/2:ih:iw/2:0")

    cmd = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "error",
        "-ss",
        f"{start_t:.3f}",
        "-i",
        str(path),
        "-t",
        f"{window:.3f}",
        "-vf",
        ",".join(vf_parts),
        "-frames:v",
        str(num_frames),
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "pipe:1",
    ]
    try:
        raw = subprocess.check_output(cmd, stderr=subprocess.PIPE)
    except subprocess.CalledProcessError as exc:
        err = exc.stderr.decode("utf-8", errors="replace")[:500]
        raise ValueError(f"ffmpeg failed on {path}: {err}") from exc

    frame_bytes = width * height * 3
    if crop_side in ("left", "right"):
        width = width // 2
        frame_bytes = width * height * 3
    if frame_bytes <= 0:
        raise ValueError(f"invalid frame size for {path}")

    n_decoded = len(raw) // frame_bytes
    if n_decoded < 1:
        raise ValueError(f"no frames decoded from {path}")

    frames: list[np.ndarray] = []
    for i in range(n_decoded):
        chunk = raw[i * frame_bytes : (i + 1) * frame_bytes]
        frames.append(np.frombuffer(chunk, dtype=np.uint8).reshape(height, width, 3).copy())

    # Pad or subsample to exactly num_frames.
    if len(frames) < num_frames:
        while len(frames) < num_frames:
            frames.append(frames[-1].copy())
    elif len(frames) > num_frames:
        pick = np.linspace(0, len(frames) - 1, num_frames).astype(int)
        frames = [frames[i] for i in pick]
    if crop_side:
        return frames
    return apply_side_crop(frames, crop_side)


def read_video_frames_pyav(
    path: Path,
    num_frames: int = 32,
    trim_start_s: float = 1.0,
    trim_end_s: float = 1.0,
    crop_side: SideCrop = None,
) -> list[np.ndarray]:
    """PyAV fallback decoder."""
    import av

    meta = probe_video(path)
    if meta is None:
        raise ValueError(f"unreadable video: {path}")
    fps, total = meta
    indices = trimmed_frame_indices(fps, total, num_frames, trim_start_s, trim_end_s)

    with av.open(str(path)) as container:
        stream = container.streams.video[0]
        out: list[np.ndarray] = []
        want = set(int(i) for i in indices)
        max_want = max(want)
        for i, frame in enumerate(container.decode(stream)):
            if i in want:
                out.append(frame.to_ndarray(format="rgb24"))
            if i >= max_want and len(out) >= len(indices):
                break

    if len(out) < num_frames:
        raise ValueError(f"only decoded {len(out)}/{num_frames} frames from {path}")
    return apply_side_crop(out, crop_side)


def read_video_frames(
    path: Path,
    num_frames: int = 32,
    trim_start_s: float = 1.0,
    trim_end_s: float = 1.0,
    crop_side: SideCrop = None,
) -> list[np.ndarray]:
    """Decode RGB uint8 frames from a trimmed segment of a clip."""
    try:
        return read_video_frames_ffmpeg(path, num_frames, trim_start_s, trim_end_s, crop_side)
    except ValueError:
        return read_video_frames_pyav(path, num_frames, trim_start_s, trim_end_s, crop_side)


def validate_video_frames(
    path: Path,
    num_frames: int = 32,
    trim_start_s: float = 1.0,
    trim_end_s: float = 1.0,
) -> bool:
    """True if we can decode a full trimmed sample (used when building manifests)."""
    try:
        frames = read_video_frames(path, num_frames, trim_start_s, trim_end_s)
        return len(frames) == num_frames
    except Exception:
        return False

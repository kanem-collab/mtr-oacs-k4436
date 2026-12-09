"""Prepare/validate MP4 for Label Studio video labeling (official LS format)."""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path

# MTR OPMS roof-camera sample is 25 fps CFR (verified via ffprobe on catalog).
LABEL_STUDIO_FPS = 25.0


@dataclass
class VideoProbe:
    duration_sec: float
    nb_frames: int
    fps: float
    width: int
    height: int


def ffprobe_video(path: Path) -> VideoProbe | None:
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-select_streams",
        "v:0",
        "-show_entries",
        "stream=nb_frames,r_frame_rate,avg_frame_rate,width,height,duration",
        "-show_entries",
        "format=duration",
        "-of",
        "json",
        str(path),
    ]
    try:
        raw = subprocess.check_output(cmd, text=True, timeout=60)
        data = json.loads(raw)
    except (subprocess.CalledProcessError, json.JSONDecodeError, subprocess.TimeoutExpired, FileNotFoundError):
        return None
    streams = data.get("streams") or []
    if not streams:
        return None
    s = streams[0]

    def parse_rate(r: str) -> float:
        if not r or r == "0/0":
            return 0.0
        if "/" in r:
            a, b = r.split("/", 1)
            return float(a) / float(b) if float(b) else 0.0
        return float(r)

    fps = parse_rate(s.get("avg_frame_rate") or s.get("r_frame_rate") or "0")
    fmt_dur = float((data.get("format") or {}).get("duration") or 0)
    st_dur = float(s.get("duration") or 0)
    duration = st_dur or fmt_dur
    nb = int(s.get("nb_frames") or 0)
    return VideoProbe(
        duration_sec=duration,
        nb_frames=nb,
        fps=fps,
        width=int(s.get("width") or 0),
        height=int(s.get("height") or 0),
    )


def video_duration_sec(path: Path) -> float | None:
    probe = ffprobe_video(path)
    return probe.duration_sec if probe and probe.duration_sec > 0 else None


def validate_for_label_studio(path: Path, fps: float = LABEL_STUDIO_FPS) -> list[str]:
    """Return list of problems (empty == OK for LS video stepping)."""
    issues: list[str] = []
    if not path.is_file():
        return [f"missing file: {path}"]
    probe = ffprobe_video(path)
    if not probe:
        return [f"ffprobe failed: {path}"]
    if probe.fps and abs(probe.fps - fps) > 0.5:
        issues.append(f"fps {probe.fps:.3f} != expected {fps}")
    if probe.duration_sec <= 0:
        issues.append("duration missing or zero")
    if probe.nb_frames <= 0:
        issues.append("nb_frames missing (re-mux required for LS frame index)")
    elif probe.duration_sec > 0:
        expected = probe.duration_sec * fps
        if abs(probe.nb_frames - expected) > max(2, 0.05 * expected):
            issues.append(
                f"nb_frames {probe.nb_frames} inconsistent with duration {probe.duration_sec:.3f}s @ {fps}fps"
            )
    return issues


def export_clip(
    source: Path,
    dest: Path,
    *,
    start_sec: float,
    end_sec: float,
    fps: float = LABEL_STUDIO_FPS,
) -> bool:
    """
    Subclip + transcode to Label Studio recommended format.
    See https://labelstud.io/tags/video (H.264, yuv420p, CFR).
    """
    dest.parent.mkdir(parents=True, exist_ok=True)
    duration = max(0.04, end_sec - start_sec)
    n_frames = max(1, int(round(duration * fps)))
    tmp = dest.with_suffix(".tmp.mp4")
    cmd = [
        "ffmpeg",
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-fflags",
        "+discardcorrupt",
        "-i",
        str(source),
        "-ss",
        f"{start_sec:.3f}",
        "-t",
        f"{duration:.3f}",
        "-vf",
        f"fps={fps},format=yuv420p,setpts=PTS-STARTPTS",
        "-c:v",
        "libx264",
        "-profile:v",
        "high",
        "-level",
        "4.0",
        "-pix_fmt",
        "yuv420p",
        "-r",
        str(fps),
        "-vsync",
        "cfr",
        "-frames:v",
        str(n_frames),
        "-an",
        "-movflags",
        "+faststart",
        str(tmp),
    ]
    try:
        subprocess.run(cmd, check=True, timeout=300)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired, FileNotFoundError):
        if tmp.is_file():
            tmp.unlink(missing_ok=True)
        return False
    if dest.is_file():
        dest.unlink()
    tmp.replace(dest)
    return len(validate_for_label_studio(dest, fps)) == 0


def ensure_label_studio_clip(
    source: Path,
    dest: Path,
    *,
    peak_sec: float,
    margin_sec: float = 6.0,
    force: bool = False,
) -> tuple[float, float] | None:
    """Write dest if missing/invalid. Returns (peak_in_clip, clip_duration) or None."""
    if not force and dest.is_file() and not validate_for_label_studio(dest):
        start_guess = max(0.0, peak_sec - margin_sec)
        return peak_sec - start_guess, max(margin_sec * 2, 4.0)

    probe_src = ffprobe_video(source)
    src_dur = probe_src.duration_sec if probe_src else peak_sec + margin_sec * 2
    start = max(0.0, peak_sec - margin_sec)
    end = min(src_dur, peak_sec + margin_sec)
    if end <= start + 0.5:
        end = min(src_dur, start + 12.0)
    peak_in_clip = peak_sec - start
    clip_len = end - start

    if not force and dest.is_file() and not validate_for_label_studio(dest):
        return peak_in_clip, clip_len

    if not export_clip(source, dest, start_sec=start, end_sec=end):
        return None
    return peak_in_clip, clip_len
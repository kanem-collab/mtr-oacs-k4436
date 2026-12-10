"""Write detection overlays into full-length MP4s (hold-last-box between keyed frames)."""

from __future__ import annotations

from pathlib import Path


def safe_name(value: str) -> str:
    return "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in value)[:80]


def annotated_video_out_path(root: Path, event_id: str, side: str, tag: str = "annotated") -> Path:
    return root / safe_name(event_id) / f"{side}_{tag}.mp4"


def clear_annotated_video(root: Path, event_id: str, side: str, tag: str) -> None:
    path = annotated_video_out_path(root, event_id, side, tag)
    if path.is_file():
        path.unlink()


def rel_repo_path(repo_root: Path, path: Path) -> str:
    try:
        return path.resolve().relative_to(repo_root.resolve()).as_posix()
    except ValueError:
        return str(path.resolve())
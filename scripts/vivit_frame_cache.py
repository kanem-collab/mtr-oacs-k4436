"""Pre-extracted ViViT frame caches (side-cropped RGB clips on disk)."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CACHE_DIR = REPO_ROOT / "data" / "curated" / "vivit" / "frame_cache_cropped"


def cache_npz_path(cache_dir: Path, event_id: str) -> Path:
    return cache_dir / f"{event_id}.npz"


def cache_meta_path(cache_dir: Path) -> Path:
    return cache_dir / "cache_meta.json"


def resolve_side_for_video(
    video_path: Path,
    *,
    side_model=None,
    side_device=None,
) -> tuple[str, str]:
    from vivit_side import (
        companion_jpg_for_video,
        predict_side_from_jpg,
        side_from_filename,
    )

    filename_side = side_from_filename(video_path)
    if side_model is not None:
        jpg = companion_jpg_for_video(video_path)
        if jpg is not None:
            pred, conf = predict_side_from_jpg(jpg, side_model, side_device)
            if conf >= 0.6:
                return pred, "model_jpg"
    if filename_side:
        return filename_side, "filename"
    return "right", "default"


def extract_clip_to_cache(
    row: dict,
    repo_root: Path,
    cache_dir: Path,
    *,
    num_frames: int,
    trim_start_s: float,
    trim_end_s: float,
    auto_crop_side: bool,
    side_model=None,
    side_device=None,
    crop_side: str | None = None,
    side_source: str | None = None,
) -> Path:
    from vivit_video import read_video_frames

    event_id = row["event_id"]
    out = cache_npz_path(cache_dir, event_id)
    video_path = repo_root / row["video"]

    if auto_crop_side and crop_side is None:
        crop_side, side_source = resolve_side_for_video(
            video_path,
            side_model=side_model,
            side_device=side_device,
        )
    elif not auto_crop_side:
        crop_side = None
        side_source = side_source or "none"

    frames = read_video_frames(
        video_path,
        num_frames=num_frames,
        trim_start_s=trim_start_s,
        trim_end_s=trim_end_s,
        crop_side=crop_side,
    )
    stack = np.stack(frames, axis=0).astype(np.uint8)
    cache_dir.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(
        out,
        frames=stack,
        event_id=event_id,
        side=crop_side or "",
        side_source=side_source or "none",
        video=str(row["video"]),
    )
    return out


def load_cached_frames(cache_dir: Path, event_id: str) -> list[np.ndarray]:
    path = cache_npz_path(cache_dir, event_id)
    if not path.exists():
        raise FileNotFoundError(path)
    data = np.load(path)
    frames = data["frames"]
    return [frames[i] for i in range(len(frames))]


def write_cache_meta(cache_dir: Path, meta: dict) -> None:
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_meta_path(cache_dir).write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")

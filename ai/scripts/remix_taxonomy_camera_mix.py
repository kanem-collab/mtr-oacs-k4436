#!/usr/bin/env python3
"""Remix taxonomy LS tasks to ~40% left / 60% right camera with ±2s left subclips."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "ai" / "scripts"))

from build_labelstudio_taxonomy_tasks import (  # noqa: E402
    DEFAULT_OUT,
    load_catalog,
    local_files_url_for_ls,
    peak_from_rec,
    resolve_media_path,
    resolve_video_for_task,
)
from labelstudio_media import video_duration_sec  # noqa: E402
from labelstudio_taxonomy_queue import task_key_for_video  # noqa: E402

CLIP_DIR = REPO_ROOT / "data" / "curated" / "clips" / "taxonomy_label"


def assign_display_side(event_id: str, left_fraction: float) -> str:
    h = int(hashlib.md5(str(event_id).encode()).hexdigest()[:8], 16) % 100
    return "left" if h < int(round(left_fraction * 100)) else "right"


def best_peak(meta: dict, catalog_row: dict) -> float:
    passes = meta.get("vlm_passes") or []
    best = None
    best_conf = -1
    for p in passes:
        c = p.get("confidence")
        if isinstance(c, int) and c >= best_conf:
            pk = p.get("peak_time_s")
            if pk is None:
                pk = peak_from_rec(p)
            best_conf = c
            best = float(pk)
    return best if best is not None else 1.0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--tasks-json", type=Path, default=DEFAULT_OUT)
    p.add_argument("--left-fraction", type=float, default=0.4)
    p.add_argument("--left-margin", type=float, default=2.0)
    p.add_argument("--dry-run", action="store_true")
    args = p.parse_args()

    tasks = json.loads(args.tasks_json.read_text(encoding="utf-8"))
    catalog = load_catalog()
    n_left = n_right = n_skip = 0
    clipped = 0

    for i, item in enumerate(tasks):
        data = item["data"]
        meta = item.get("meta") or {}
        eid = str(data["event_id"])
        row = catalog.get(eid, {})
        display = assign_display_side(eid, args.left_fraction)
        rel_key = f"{display}_mp4"
        mp4_rel = row.get(rel_key)
        mp4_path = resolve_media_path(mp4_rel)
        if not mp4_path:
            display = "right"
            mp4_rel = row.get("right_mp4")
            mp4_path = resolve_media_path(mp4_rel)
            n_skip += 1
        if not mp4_path or not mp4_rel:
            continue

        peak = best_peak(meta, row)
        if args.dry_run:
            if display == "left":
                n_left += 1
            else:
                n_right += 1
            continue

        if display == "left":
            # Always catalog left MP4 (no taxonomy_label re-cut).
            video_repo = mp4_rel.replace("\\", "/")
            peak_in_clip = peak
            clip_len = video_duration_sec(mp4_path) or 5.0
            n_left += 1
        else:
            video_repo, peak_in_clip, clip_len, _did = resolve_video_for_task(
                mp4_path,
                mp4_rel.replace("\\", "/"),
                eid,
                "right",
                peak,
                margin=6.0,
                force_reencode=False,
                reuse_clips=True,
            )
            n_right += 1

        task_key = task_key_for_video(eid, display)
        detections = data.get("label_target", "")
        if detections.startswith("VLM detections"):
            det_tail = detections
        else:
            det_tail = data.get("vlm_detections") or detections

        data["camera_side"] = display
        data["task_key"] = task_key
        data["video"] = local_files_url_for_ls(video_repo)
        data["arc_window"] = (
            f"{display} camera · ~{clip_len:.1f}s · peak≈{peak_in_clip:.2f}s · "
            f"{det_tail} · label the best human class."
        )
        meta["camera_side"] = display
        meta["clip_path"] = video_repo
        meta["video_path"] = mp4_rel.replace("\\", "/")

        if (i + 1) % 50 == 0:
            print(f"PROGRESS {i+1}/{len(tasks)} left={n_left} right={n_right}", flush=True)

    print(f"mix: left={n_left} right={n_right} missing_left_fallback={n_skip} left_clips_encoded={clipped}")
    if args.dry_run:
        return 0
    args.tasks_json.write_text(json.dumps(tasks, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"wrote {args.tasks_json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
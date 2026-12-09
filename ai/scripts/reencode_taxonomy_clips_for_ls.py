#!/usr/bin/env python3
"""Re-prepare taxonomy clips to Label Studio media spec (ffmpeg only). No VLM."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "ai" / "scripts"))
from build_labelstudio_taxonomy_tasks import CLIP_DIR, resolve_media_path  # noqa: E402
from labelstudio_media import ensure_label_studio_clip, validate_for_label_studio  # noqa: E402

DEFAULT_TASKS = REPO_ROOT / "data" / "labelstudio_taxonomy" / "taxonomy_tasks.json"


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--tasks-json", type=Path, default=DEFAULT_TASKS)
    p.add_argument("--margin", type=float, default=6.0)
    p.add_argument("--force", action="store_true")
    p.add_argument("--verify-only", action="store_true")
    args = p.parse_args()

    if not args.tasks_json.is_file():
        print(f"error: {args.tasks_json} missing")
        return 1

    tasks = json.loads(args.tasks_json.read_text(encoding="utf-8"))
    bad = ok = 0
    for item in tasks:
        meta = item.get("meta") or {}
        eid = meta.get("event_id")
        side = meta.get("camera_side") or "right"
        src = meta.get("video_path")
        peak = float(meta.get("peak_sec") or meta.get("vlm_peak_source") or 1.0)
        if not eid or not src:
            bad += 1
            continue
        mp4 = resolve_media_path(src)
        if not mp4:
            bad += 1
            continue
        out = CLIP_DIR / f"{eid}_{side}.mp4"
        if args.verify_only:
            issues = validate_for_label_studio(out) if out.is_file() else ["missing clip"]
            if issues:
                print(eid, issues)
                bad += 1
            else:
                ok += 1
            continue
        if not ensure_label_studio_clip(
            mp4, out, peak_sec=peak, margin_sec=args.margin, force=args.force
        ):
            bad += 1
            continue
        ok += 1
    print(f"{'verified' if args.verify_only else 'prepared'} {ok} clips, {bad} problems")
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
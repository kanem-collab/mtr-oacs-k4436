#!/usr/bin/env python3
"""Build a Label Studio JSON import from extracted frame folders.

Expects frames under:
    data/curated/frames/overlap/<clip_stem>/000050.jpg
    data/curated/frames/phase break/<clip_stem>/000053.jpg
    ...

Label Studio local storage setup:
  1. Set LOCAL_FILES_DOCUMENT_ROOT to the frames root (e.g. .../data/curated/frames).
  2. Add a Local Files storage connection in Label Studio pointing at that root.
  3. Import the generated tasks.json (Project → Import).

Each task includes metadata for filtering: category, clip_id, source video path,
frame index, and timestamp.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from urllib.parse import quote

REPO_ROOT = Path(__file__).resolve().parents[1]
FRAMES_ROOT = REPO_ROOT / "data" / "curated" / "frames"
DEFAULT_OUT = REPO_ROOT / "data" / "curated" / "labelstudio" / "tasks.json"

CATEGORIES = ("overlap", "phase break", "section insulator")
FRAME_RE = re.compile(r"^(\d{6})$")


def log(msg: str) -> None:
    print(msg, flush=True)


def parse_frame_index(stem: str) -> int | None:
    m = FRAME_RE.match(stem)
    return int(m.group(1)) if m else None


def discover_tasks(frames_root: Path, fps_default: float, category: str = "") -> list[dict]:
    tasks: list[dict] = []
    categories = (category,) if category else CATEGORIES
    for cat in categories:
        if cat not in CATEGORIES:
            continue
        cat_dir = frames_root / cat
        if not cat_dir.is_dir():
            continue
        for clip_dir in sorted(cat_dir.iterdir()):
            if not clip_dir.is_dir():
                continue
            for jpg in sorted(clip_dir.glob("*.jpg")):
                frame_idx = parse_frame_index(jpg.stem)
                if frame_idx is None:
                    continue
                rel = jpg.relative_to(frames_root).as_posix()
                tasks.append(
                    {
                        "data": {
                            "image": f"/data/local-files/?d={quote(rel, safe='/')}",
                        },
                        "meta": {
                            "category": cat,
                            "clip_id": clip_dir.name,
                            "frame_index": frame_idx,
                            "timestamp_s": round(frame_idx / fps_default, 3),
                            "image_path": str(jpg.relative_to(REPO_ROOT)),
                        },
                    }
                )
    return tasks


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--frames-root",
        type=Path,
        default=FRAMES_ROOT,
        help="Root containing overlap/, phase break/, section insulator/ frame dirs.",
    )
    p.add_argument(
        "--out",
        type=Path,
        default=DEFAULT_OUT,
        help="Output Label Studio import JSON path.",
    )
    p.add_argument(
        "--fps",
        type=float,
        default=25.0,
        help="FPS used to estimate timestamp_s in task metadata.",
    )
    p.add_argument(
        "--category",
        type=str,
        default="",
        help="Only include this category folder (e.g. 'section insulator').",
    )
    p.add_argument(
        "--limit",
        type=int,
        default=0,
        help="Emit only the first N tasks (0 = all).",
    )
    args = p.parse_args()

    frames_root = args.frames_root.resolve()
    if not frames_root.is_dir():
        log(f"error: frames root not found: {frames_root}")
        log("run: python scripts/extract_detection_frames.py")
        return 1

    tasks = discover_tasks(frames_root, args.fps, args.category)
    if args.limit > 0:
        tasks = tasks[: args.limit]

    if not tasks:
        log(f"no JPG frames found under {frames_root}")
        return 1

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(tasks, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    by_cat: dict[str, int] = {}
    for t in tasks:
        cat = t["meta"]["category"]
        by_cat[cat] = by_cat.get(cat, 0) + 1

    log(f"wrote {len(tasks)} tasks -> {args.out}")
    log(f"  by category: {', '.join(f'{k}={v}' for k, v in sorted(by_cat.items()))}")
    log("")
    log("Label Studio:")
    log(f"  export LOCAL_FILES_DOCUMENT_ROOT={frames_root}")
    log("  Settings → Cloud Storage → Local files")
    log(f"    Absolute path: {frames_root / 'section insulator'}")
    log(f"  Project → Import → upload {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

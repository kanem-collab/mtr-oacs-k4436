#!/usr/bin/env python3
"""Build Label Studio import JSON from YOLO detection crop folders."""

from __future__ import annotations

import argparse
import json
import re
import shutil
from pathlib import Path
from urllib.parse import quote

from PIL import Image

REPO_ROOT = Path(__file__).resolve().parents[1]
FRAMES_ROOT = REPO_ROOT / "data" / "curated" / "frames"
DEFAULT_CROPS_ROOT = (
    REPO_ROOT / "data" / "curated" / "yolo" / "section_insulator" / "detection_crops" / "conf0.50"
)
DEFAULT_OUT = REPO_ROOT / "data/labelstudio/neutral_section_tasks.json"
DEFAULT_LS_DIR = FRAMES_ROOT / "yolo crops"
CLASS_NAME = "neutral section"
CONF_RE = re.compile(r"_c(\d+\.\d+)\.jpg$", re.I)
LS_REL_DIR = "yolo crops"
CROP_SUBDIRS = ("section_insulator", "neutral_section", "overlap")
SOURCE_LABELS = {
    "section_insulator": "section insulator",
    "neutral_section": "neutral section",
    "overlap": "overlap",
}


def log(msg: str) -> None:
    print(msg, flush=True)


def parse_confidence(stem: str) -> float | None:
    m = CONF_RE.search(stem + ".jpg")
    return float(m.group(1)) if m else None


def full_image_prediction(from_name: str, to_name: str, width: int, height: int) -> dict:
    return {
        "id": "yolo_crop_full",
        "type": "rectanglelabels",
        "from_name": from_name,
        "to_name": to_name,
        "original_width": width,
        "original_height": height,
        "value": {
            "x": 0,
            "y": 0,
            "width": 100,
            "height": 100,
            "rotation": 0,
            "rectanglelabels": [CLASS_NAME],
        },
    }


def sync_crops_to_frames(crops_root: Path, ls_dir: Path) -> int:
    """Copy detection crops into the Label Studio document-root folder."""
    ls_dir.mkdir(parents=True, exist_ok=True)
    synced = 0
    for subdir in CROP_SUBDIRS:
        src_dir = crops_root / subdir
        if not src_dir.is_dir():
            log(f"warning: missing crop subdir: {src_dir}")
            continue
        for jpg in sorted(src_dir.glob("*.jpg")):
            dest = ls_dir / jpg.name
            if not dest.exists() or dest.stat().st_size != jpg.stat().st_size:
                shutil.copy2(jpg, dest)
            synced += 1
    return synced


def build_tasks(
    crops_root: Path,
    ls_dir: Path,
    class_name: str,
    prelabel: bool,
    sync: bool,
) -> list[dict]:
    if sync:
        count = sync_crops_to_frames(crops_root, ls_dir)
        log(f"synced {count} crops -> {ls_dir}")

    tasks: list[dict] = []
    for subdir in CROP_SUBDIRS:
        src_dir = crops_root / subdir
        if not src_dir.is_dir():
            continue
        source_label = SOURCE_LABELS.get(subdir, subdir)
        for jpg in sorted(src_dir.glob("*.jpg")):
            frame_jpg = ls_dir / jpg.name
            if not frame_jpg.is_file():
                log(f"warning: missing frame copy: {frame_jpg}")
                continue
            rel = f"{LS_REL_DIR}/{jpg.name}"
            conf = parse_confidence(jpg.stem)
            task: dict = {
                "data": {
                    "image": f"/data/local-files/?d={quote(rel, safe='/')}",
                },
                "meta": {
                    "category": class_name,
                    "source_folder": source_label,
                    "source_subdir": subdir,
                    "crop_filename": jpg.name,
                    "yolo_confidence": conf,
                    "image_path": str(jpg.relative_to(REPO_ROOT)),
                },
            }
            if prelabel:
                with Image.open(frame_jpg) as im:
                    w, h = im.size
                task["predictions"] = [
                    {
                        "model_version": "yolo-section-insulator-crop",
                        "score": conf or 0.5,
                        "result": [full_image_prediction("label", "image", w, h)],
                    }
                ]
            tasks.append(task)
    return tasks


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--crops-root",
        type=Path,
        default=DEFAULT_CROPS_ROOT,
        help="Root containing section_insulator/, neutral_section/, overlap/ crop subdirs.",
    )
    p.add_argument(
        "--ls-dir",
        type=Path,
        default=DEFAULT_LS_DIR,
        help="Flat folder under frames/ for Label Studio local-files serving.",
    )
    p.add_argument("--out", type=Path, default=DEFAULT_OUT)
    p.add_argument("--class-name", type=str, default=CLASS_NAME)
    p.add_argument(
        "--no-prelabel",
        action="store_true",
        help="Omit full-image neutral section pre-label predictions.",
    )
    p.add_argument(
        "--no-sync",
        action="store_true",
        help="Skip copying crops into frames/ (use if already synced).",
    )
    args = p.parse_args()

    crops_root = args.crops_root.resolve()
    ls_dir = args.ls_dir.resolve()
    if not crops_root.is_dir():
        log(f"error: crops root not found: {crops_root}")
        return 1

    tasks = build_tasks(
        crops_root,
        ls_dir,
        args.class_name,
        prelabel=not args.no_prelabel,
        sync=not args.no_sync,
    )
    if not tasks:
        log(f"no JPG crops under {crops_root}")
        return 1

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(tasks, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    by_source: dict[str, int] = {}
    for task in tasks:
        key = task["meta"]["source_subdir"]
        by_source[key] = by_source.get(key, 0) + 1

    log(f"wrote {len(tasks)} tasks -> {args.out}")
    log(f"  class: {args.class_name}")
    log(f"  local-files dir: {ls_dir}")
    log(f"  by source: {by_source}")
    log(f"  example URL: {tasks[0]['data']['image']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

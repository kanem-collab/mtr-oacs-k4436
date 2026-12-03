#!/usr/bin/env python3
"""Run section-insulator YOLO on image folders and save bbox crops as JPGs."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import cv2
import torch
from ultralytics import YOLO

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_WEIGHTS = REPO_ROOT / "models" / "yolo-section-insulator" / "best.pt"
DEFAULT_OUT = REPO_ROOT / "data" / "curated" / "yolo" / "section_insulator" / "detection_crops"

FOLDERS = {
    "section insulator": REPO_ROOT / "data/curated/frames/section insulator",
    "neutral section": REPO_ROOT / "data/Neutral Section",
    "overlap": REPO_ROOT / "data/Overlap",
}


def log(msg: str) -> None:
    print(msg, flush=True)


def crop_and_save(img, xyxy, out_path: Path, pad: int = 0) -> bool:
    h, w = img.shape[:2]
    x1, y1, x2, y2 = (int(v) for v in xyxy)
    x1 = max(0, x1 - pad)
    y1 = max(0, y1 - pad)
    x2 = min(w, x2 + pad)
    y2 = min(h, y2 + pad)
    if x2 <= x1 or y2 <= y1:
        return False
    crop = img[y1:y2, x1:x2]
    if crop.size == 0:
        return False
    out_path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(out_path), crop, [int(cv2.IMWRITE_JPEG_QUALITY), 92])
    return True


def process_folder(
    model: YOLO,
    label: str,
    root: Path,
    out_root: Path,
    conf: float,
    batch: int,
    device,
) -> dict:
    images = sorted(root.rglob("*.jpg"))
    out_dir = out_root / label.replace(" ", "_")
    if out_dir.exists():
        for old in out_dir.glob("*.jpg"):
            old.unlink()

    stats = {
        "folder": str(root.relative_to(REPO_ROOT)),
        "images": len(images),
        "images_with_detections": 0,
        "crops_saved": 0,
        "out_dir": str(out_dir.relative_to(REPO_ROOT)),
    }

    log(f"=== {label}: {len(images)} images -> {out_dir.relative_to(REPO_ROOT)}")

    for start in range(0, len(images), batch):
        chunk = images[start : start + batch]
        preds = model.predict(
            [str(p) for p in chunk],
            conf=conf,
            device=device,
            verbose=False,
        )
        for img_path, result in zip(chunk, preds):
            boxes = result.boxes
            if boxes is None or len(boxes) == 0:
                continue
            stats["images_with_detections"] += 1
            img = result.orig_img
            rel_parent = img_path.relative_to(root).parent
            stem = img_path.stem
            for i in range(len(boxes)):
                conf_val = float(boxes.conf[i])
                out_name = f"{rel_parent.as_posix().replace('/', '_')}_{stem}_b{i:02d}_c{conf_val:.3f}.jpg"
                out_path = out_dir / out_name
                if crop_and_save(img, boxes.xyxy[i], out_path):
                    stats["crops_saved"] += 1

        if start and start % (batch * 20) == 0:
            log(f"  ... {start}/{len(images)}")

    log(
        f"  saved {stats['crops_saved']} crops from "
        f"{stats['images_with_detections']}/{stats['images']} images"
    )
    return stats


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--weights", type=Path, default=DEFAULT_WEIGHTS)
    p.add_argument("--out", type=Path, default=DEFAULT_OUT)
    p.add_argument("--conf", type=float, default=0.5)
    p.add_argument("--batch", type=int, default=16)
    p.add_argument("--device", type=str, default="0")
    p.add_argument(
        "--folders",
        nargs="*",
        default=list(FOLDERS.keys()),
        help="Subset of: section insulator, neutral section, overlap",
    )
    args = p.parse_args()

    if not args.weights.is_file():
        log(f"error: weights not found: {args.weights}")
        return 1

    device = args.device
    if device != "cpu" and not torch.cuda.is_available():
        device = "cpu"

    out_root = args.out / f"conf{args.conf:.2f}"
    out_root.mkdir(parents=True, exist_ok=True)

    model = YOLO(str(args.weights))
    log(f"model={args.weights.name} conf>={args.conf} device={device}")

    all_stats = {}
    for label in args.folders:
        root = FOLDERS.get(label)
        if root is None or not root.is_dir():
            log(f"warning: skipping unknown/missing folder: {label}")
            continue
        all_stats[label] = process_folder(
            model, label, root, out_root, args.conf, args.batch, device
        )

    manifest = out_root / "manifest.json"
    manifest.write_text(json.dumps(all_stats, indent=2) + "\n", encoding="utf-8")
    log(f"\nmanifest: {manifest.relative_to(REPO_ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Fine-tune YOLO on Label Studio section-insulator bbox annotations."""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATA = REPO_ROOT / "data" / "curated" / "yolo" / "section_insulator" / "data.yaml"
DEFAULT_OUT = REPO_ROOT / "models" / "yolo-section-insulator"


def log(msg: str) -> None:
    print(msg, flush=True)


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", type=Path, default=DEFAULT_DATA, help="YOLO data.yaml path.")
    p.add_argument("--model", type=str, default="yolo11n.pt", help="Ultralytics base checkpoint.")
    p.add_argument("--epochs", type=int, default=80)
    p.add_argument("--imgsz", type=int, default=640)
    p.add_argument("--batch", type=int, default=8)
    p.add_argument("--patience", type=int, default=20)
    p.add_argument("--device", type=str, default="0", help="CUDA device id or 'cpu'.")
    p.add_argument("--out", type=Path, default=DEFAULT_OUT, help="Run output directory.")
    p.add_argument("--export-only", type=Path, default=None, help="Copy weights from existing run dir.")
    args = p.parse_args()

    if args.export_only:
        src = args.export_only / "weights" / "best.pt"
        if not src.is_file():
            log(f"error: weights not found: {src}")
            return 1
        args.out.mkdir(parents=True, exist_ok=True)
        dst = args.out / "best.pt"
        shutil.copy2(src, dst)
        log(f"copied {src} -> {dst}")
        return 0

    if not args.data.is_file():
        log(f"error: data.yaml not found: {args.data}")
        log("run: python scripts/export_labelstudio_to_yolo.py")
        return 1

    from ultralytics import YOLO

    args.out.mkdir(parents=True, exist_ok=True)
    model = YOLO(args.model)
    log(f"training {args.model} on {args.data}")
    log(f"  epochs={args.epochs} imgsz={args.imgsz} batch={args.batch} device={args.device}")

    results = model.train(
        data=str(args.data.resolve()),
        epochs=args.epochs,
        imgsz=args.imgsz,
        batch=args.batch,
        patience=args.patience,
        device=args.device,
        project=str(args.out.parent),
        name=args.out.name,
        exist_ok=True,
        pretrained=True,
        optimizer="AdamW",
        lr0=0.001,
        mosaic=1.0,
        flipud=0.1,
        fliplr=0.5,
        degrees=5.0,
        translate=0.1,
        scale=0.5,
        copy_paste=0.1,
        close_mosaic=10,
    )

    best = Path(results.save_dir) / "weights" / "best.pt"
    deploy = args.out / "best.pt"
    if best.is_file():
        shutil.copy2(best, deploy)
        log(f"best weights -> {deploy}")
    else:
        log(f"warning: expected weights at {best}")

    metrics = getattr(results, "results_dict", {}) or {}
    if metrics:
        log(f"metrics: {metrics}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

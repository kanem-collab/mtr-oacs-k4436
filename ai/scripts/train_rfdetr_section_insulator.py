#!/usr/bin/env python3
"""Fine-tune RF-DETR-S on the section-insulator YOLO dataset (run after YOLO train/export)."""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATASET = REPO_ROOT / "data" / "curated" / "yolo" / "section_insulator"
DEFAULT_OUT = REPO_ROOT / "models" / "rfdetr-section-insulator"


def log(msg: str) -> None:
    print(msg, flush=True)


def yolo_layout_to_rfdetr(dataset_dir: Path, out_dataset: Path) -> Path:
    """Copy YOLO split into RF-DETR-detectable layout (uses same data.yaml + images)."""
    yaml_src = dataset_dir / "data.yaml"
    if not yaml_src.is_file():
        raise FileNotFoundError(f"missing {yaml_src} — run export_labelstudio_to_yolo.py")
    out_dataset.mkdir(parents=True, exist_ok=True)
    shutil.copy2(yaml_src, out_dataset / "data.yaml")
    for split in ("train", "val"):
        for sub in ("images", "labels"):
            src = dataset_dir / sub / split
            dst = out_dataset / sub / split
            if src.is_dir():
                if dst.exists():
                    shutil.rmtree(dst)
                shutil.copytree(src, dst)
    return out_dataset


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    p.add_argument("--out", type=Path, default=DEFAULT_OUT)
    p.add_argument("--epochs", type=int, default=50)
    p.add_argument("--batch-size", type=int, default=4, help="Use integer batch on CPU.")
    p.add_argument("--device", type=str, default="cpu")
    args = p.parse_args()

    staging = args.out / "dataset_staging"
    dataset_dir = yolo_layout_to_rfdetr(args.dataset, staging)

    try:
        from rfdetr import RFDETRSmall
    except ImportError:
        log("error: install .venv-rfdetr — bash ai/scripts/setup_rfdetr.sh")
        return 1

    args.out.mkdir(parents=True, exist_ok=True)
    log(f"[rfdetr] dataset={dataset_dir}")
    log(f"[rfdetr] output={args.out}")

    model = RFDETRSmall()
    batch = args.batch_size if args.device == "cpu" else "auto"
    model.train(
        dataset_dir=str(dataset_dir),
        epochs=args.epochs,
        batch_size=batch,
        lr=1e-4,
        output_dir=str(args.out / "runs"),
    )
    log("[rfdetr] training finished")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
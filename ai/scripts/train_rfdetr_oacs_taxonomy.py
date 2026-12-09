#!/usr/bin/env python3
"""Fine-tune RF-DETR-S on a per-class taxonomy YOLO export under data/training/<class_id>/."""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
TRAINING_ROOT = REPO_ROOT / "data" / "training"
DEFAULT_OUT_ROOT = REPO_ROOT / "ai" / "models" / "taxonomy-rfdetr"
METRICS_JSON = "eval_metrics.json"

sys.path.insert(0, str(REPO_ROOT / "ai"))
from oacs_taxonomy import CLASS_ID_TO_LABEL, IDENTIFIED_CLASS_IDS  # noqa: E402


def log(msg: str) -> None:
    print(msg, flush=True)


def patch_triton_linear_assignment() -> None:
    """Avoid Triton JIT (needs python3.11-dev on host); SciPy CPU assignment is fine."""
    import torch_linear_assignment.assignment as tla

    tla._cuda_uses_triton = lambda cost: False  # type: ignore[method-assign]


def yolo_layout_to_rfdetr(dataset_dir: Path, out_dataset: Path) -> Path:
    yaml_src = dataset_dir / "data.yaml"
    if not yaml_src.is_file():
        raise FileNotFoundError(f"missing {yaml_src} — run export_labelstudio_taxonomy_to_yolo.py")
    out_dataset.mkdir(parents=True, exist_ok=True)
    for split in ("train", "val"):
        for sub in ("images", "labels"):
            src = dataset_dir / sub / split
            dst = out_dataset / sub / split
            if not src.is_dir():
                continue
            if dst.exists():
                shutil.rmtree(dst)
            shutil.copytree(src, dst)
    label_block = ""
    in_names = False
    for line in yaml_src.read_text(encoding="utf-8").splitlines():
        if line.strip() == "names:":
            in_names = True
            label_block = "names:\n"
            continue
        if in_names:
            if line.startswith("  "):
                label_block += line + "\n"
            else:
                break
    val_rel = "images/val" if (out_dataset / "images" / "val").is_dir() and list((out_dataset / "images" / "val").glob("*.jpg")) else "images/train"
    (out_dataset / "data.yaml").write_text(
        "\n".join(
            [
                f"path: {out_dataset.resolve()}",
                "train: images/train",
                f"val: {val_rel}",
                label_block.rstrip(),
                "",
            ]
        ),
        encoding="utf-8",
    )
    return out_dataset


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--class",
        dest="class_id",
        type=str,
        required=True,
        help=f"Class id, e.g. section_insulator. One of: {IDENTIFIED_CLASS_IDS}",
    )
    p.add_argument("--dataset", type=Path, default=None)
    p.add_argument("--out", type=Path, default=None)
    p.add_argument("--epochs", type=int, default=50)
    p.add_argument("--batch-size", type=int, default=2)
    p.add_argument("--device", type=str, default="cuda")
    args = p.parse_args()

    if args.class_id not in CLASS_ID_TO_LABEL:
        log(f"error: unknown class {args.class_id!r}")
        return 1

    dataset_dir = args.dataset or (TRAINING_ROOT / args.class_id)
    out_dir = args.out or (DEFAULT_OUT_ROOT / args.class_id)
    staging = out_dir / "dataset_staging"
    yolo_layout_to_rfdetr(dataset_dir, staging)

    patch_triton_linear_assignment()
    try:
        from rfdetr import RFDETRSmall
    except ImportError:
        log("error: install .venv-rfdetr — bash ai/scripts/setup_rfdetr.sh")
        return 1

    out_dir.mkdir(parents=True, exist_ok=True)
    label = CLASS_ID_TO_LABEL[args.class_id]
    log(f"[rfdetr] class={args.class_id} ({label!r}) dataset={staging} out={out_dir}")

    model = RFDETRSmall()
    batch = args.batch_size if args.device == "cpu" else "auto"
    run_dir = out_dir / "runs"
    model.train(
        dataset_dir=str(staging),
        epochs=args.epochs,
        batch_size=batch,
        lr=1e-4,
        device=args.device,
        output_dir=str(run_dir),
    )
    metrics: dict[str, float] = {}
    try:
        metrics = model.evaluate(dataset_dir=str(staging), split="val") or {}
    except Exception as exc:
        log(f"[rfdetr] evaluate warning: {exc}")
    if metrics:
        import json

        (out_dir / METRICS_JSON).write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")
        log(f"[rfdetr] metrics -> {out_dir / METRICS_JSON}")
        for key in sorted(metrics):
            if "mAP" in key or "f1" in key.lower() or "precision" in key.lower() or "recall" in key.lower():
                log(f"  {key}: {metrics[key]:.4f}")
    log(f"[rfdetr] finished -> {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
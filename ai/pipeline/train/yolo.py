"""Step 4: train a YOLO detector with Ultralytics."""

from __future__ import annotations

import argparse
import shutil
from dataclasses import dataclass
from pathlib import Path

from ai.oacs_taxonomy import CLASS_ID_TO_LABEL, IDENTIFIED_CLASS_IDS
from ai.pipeline.paths import (
    OHL_STRUCTURE_DATA,
    OHL_STRUCTURE_WEIGHTS,
    SECTION_INSULATOR_WEIGHTS,
    SECTION_INSULATOR_YOLO_DATA,
    SPARK_TIERS_DATA,
    SPARK_TIERS_WEIGHTS,
    TRAINING_ROOT,
    MODELS_PROD,
)


def log(msg: str) -> None:
    print(msg, flush=True)


@dataclass
class YoloTrainJob:
    """One training job: where data lives and where weights should land."""

    name: str
    data_yaml: Path
    out_dir: Path
    model: str = "yolo11n.pt"
    epochs: int = 80
    imgsz: int = 640
    batch: int = 8
    patience: int = 20


DEFAULT_AUG = dict(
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


def run_job(job: YoloTrainJob, device: str = "0") -> int:
    if not job.data_yaml.is_file():
        log(f"error: missing dataset {job.data_yaml}")
        return 1

    from ultralytics import YOLO

    job.out_dir.mkdir(parents=True, exist_ok=True)
    model = YOLO(job.model)
    log(f"[train] {job.name}")
    log(f"  data={job.data_yaml}")
    log(f"  out={job.out_dir}")

    results = model.train(
        data=str(job.data_yaml.resolve()),
        epochs=job.epochs,
        imgsz=job.imgsz,
        batch=job.batch,
        patience=job.patience,
        device=device,
        project=str(job.out_dir.parent),
        name=job.out_dir.name,
        exist_ok=True,
        **DEFAULT_AUG,
    )

    best = Path(results.save_dir) / "weights" / "best.pt"
    deploy = job.out_dir / "best.pt"
    if best.is_file():
        shutil.copy2(best, deploy)
        log(f"  best -> {deploy}")
    else:
        log(f"  warning: no weights at {best}")
    return 0


def job_taxonomy_class(class_id: str) -> YoloTrainJob:
    if class_id not in CLASS_ID_TO_LABEL:
        raise ValueError(f"unknown class {class_id!r}; use one of {IDENTIFIED_CLASS_IDS}")
    data = TRAINING_ROOT / class_id / "data.yaml"
    out = MODELS_PROD / "training" / class_id
    return YoloTrainJob(
        name=f"taxonomy:{class_id} ({CLASS_ID_TO_LABEL[class_id]!r})",
        data_yaml=data,
        out_dir=out,
    )


def job_spark_tiers() -> YoloTrainJob:
    return YoloTrainJob(
        name="spark tiers (3-class YOLO)",
        data_yaml=SPARK_TIERS_DATA / "data.yaml",
        out_dir=SPARK_TIERS_WEIGHTS,
        patience=0,
    )


def job_ohl_structure() -> YoloTrainJob:
    return YoloTrainJob(
        name="2-class OHL equipment (section insulator + neutral section)",
        data_yaml=OHL_STRUCTURE_DATA / "data.yaml",
        out_dir=OHL_STRUCTURE_WEIGHTS,
        patience=20,
    )


def job_section_insulator() -> YoloTrainJob:
    return YoloTrainJob(
        name="section insulator (production layout)",
        data_yaml=SECTION_INSULATOR_YOLO_DATA,
        out_dir=SECTION_INSULATOR_WEIGHTS,
    )


def add_parser(subparsers) -> None:
    train = subparsers.add_parser("train", help="Step 4 — fit YOLO weights")
    sub = train.add_subparsers(dest="target", required=True)

    def _common(p: argparse.ArgumentParser) -> None:
        p.add_argument("--epochs", type=int, default=80)
        p.add_argument("--device", type=str, default="0")
        p.add_argument("--model", type=str, default="yolo11n.pt")

    p_tc = sub.add_parser(
        "taxonomy-class",
        help="One bbox class from data/training/<id>/ (export taxonomy first)",
    )
    p_tc.add_argument("--class", dest="class_id", required=True)
    _common(p_tc)

    p_sp = sub.add_parser("spark", help="3-class spark model (prepare spark-dataset first)")
    _common(p_sp)

    p_ohl = sub.add_parser(
        "ohl",
        help="2-class OHL equipment detector (prepare ohl-structure first)",
    )
    _common(p_ohl)

    p_si = sub.add_parser("section-insulator", help="Production insulator detector")
    _common(p_si)

    p_dh = sub.add_parser(
        "spark-dualhead",
        help="Dual-head spark model — 1-class detect + tier head (see spark_dualhead.py)",
    )
    p_dh.add_argument("--epochs", type=int, default=80)
    p_dh.add_argument("--device", type=str, default="0")
    p_dh.add_argument("--batch-size", type=int, default=8)
    p_dh.add_argument("--smoke", action="store_true")


def dispatch(args) -> int:
    device = args.device
    if args.target == "taxonomy-class":
        job = job_taxonomy_class(args.class_id)
        job.epochs = args.epochs
        job.model = args.model
        return run_job(job, device=device)
    if args.target == "spark":
        job = job_spark_tiers()
        job.epochs = args.epochs
        job.model = args.model
        return run_job(job, device=device)
    if args.target == "ohl":
        job = job_ohl_structure()
        job.epochs = args.epochs
        job.model = args.model
        return run_job(job, device=device)
    if args.target == "section-insulator":
        job = job_section_insulator()
        job.epochs = args.epochs
        job.model = args.model
        return run_job(job, device=device)
    if args.target == "spark-dualhead":
        from ai.pipeline.train import spark_dualhead

        argv = ["--epochs", str(args.epochs), "--device", device, "--batch-size", str(args.batch_size)]
        if getattr(args, "smoke", False):
            argv.append("--smoke")
        return spark_dualhead.main(argv)
    raise AssertionError(args.target)
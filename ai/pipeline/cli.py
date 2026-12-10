"""Command-line entry for the OACS ML pipeline."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from ai.pipeline.demo import overlay as demo_overlay
from ai.pipeline.export import section_insulator as export_si
from ai.pipeline.export import taxonomy as export_taxonomy
from ai.pipeline.prepare import ohl_structure as prepare_ohl
from ai.pipeline.prepare import spark_tiers as prepare_spark
from ai.pipeline.train import yolo as train_yolo


def _argv_from_ns(args: argparse.Namespace, keys: tuple[str, ...]) -> list[str]:
    out: list[str] = []
    for key in keys:
        if not hasattr(args, key):
            continue
        val = getattr(args, key)
        flag = f"--{key.replace('_', '-')}"
        if isinstance(val, bool):
            if val:
                out.append(flag)
            continue
        if val is None:
            continue
        out.extend([flag, str(val)])
    return out


def main(argv: list[str] | None = None) -> int:
    argv = argv if argv is not None else sys.argv[1:]
    parser = argparse.ArgumentParser(
        prog="python -m ai.pipeline",
        description="OACS ML pipeline — export → prepare → train → demo",
    )
    sub = parser.add_subparsers(dest="stage", required=True)

    # export taxonomy
    p_export = sub.add_parser("export", help="Step 2 — Label Studio → data/training/")
    ex = p_export.add_subparsers(dest="target", required=True)
    p_tax = ex.add_parser("taxonomy", help="Positive-classes (10) video keyframes")
    p_tax.add_argument("--db", type=Path, default=export_taxonomy.DEFAULT_DB)
    p_tax.add_argument("--training-root", type=Path, default=export_taxonomy.TRAINING_ROOT)
    p_tax.add_argument("--val-fraction", type=float, default=0.2)
    p_tax.add_argument("--seed", type=int, default=42)
    p_tax.add_argument("--project-id", type=int, default=0)
    p_tax.add_argument("--keep-legacy", action="store_true")

    p_si = ex.add_parser("section-insulator", help="Legacy insulator still-image project")
    p_si.add_argument("--db", type=Path, default=export_si.DEFAULT_DB)
    p_si.add_argument("--frames-root", type=Path, default=export_si.DEFAULT_FRAMES)
    p_si.add_argument("--out", type=Path, default=export_si.DEFAULT_OUT)
    p_si.add_argument("--val-fraction", type=float, default=0.2)
    p_si.add_argument("--seed", type=int, default=42)
    p_si.add_argument("--symlink-images", action="store_true")
    p_si.add_argument("--project-id", type=int, default=0)

    # prepare
    p_prep = sub.add_parser("prepare", help="Step 3 — combined datasets")
    pr = p_prep.add_subparsers(dest="target", required=True)
    p_sp = pr.add_parser("spark-dataset", help="normal + spark + excessive → spark_tiers/")
    p_sp.add_argument("--out", type=Path, default=prepare_spark.OUT_DIR)
    p_sp.add_argument("--val-fraction", type=float, default=0.2)
    p_sp.add_argument("--seed", type=int, default=42)

    p_ohl = pr.add_parser(
        "ohl-structure",
        help="section_insulator + neutral_section → ohl_structure/ (nc=2)",
    )
    p_ohl.add_argument("--out", type=Path, default=prepare_ohl.OUT_DIR)
    p_ohl.add_argument("--val-fraction", type=float, default=0.2)
    p_ohl.add_argument("--seed", type=int, default=42)

    # train
    train_yolo.add_parser(sub)

    # demo
    p_demo = sub.add_parser("demo", help="Step 5 — visualize")
    dm = p_demo.add_subparsers(dest="target", required=True)
    p_ov = dm.add_parser("overlay", help="Draw boxes on MP4")
    p_ov.add_argument("--video", type=Path)
    p_ov.add_argument("--event-id", type=str)
    p_ov.add_argument("--out", type=Path, default=None)
    p_ov.add_argument("--conf", type=float, default=0.5)
    p_ov.add_argument("--spark-conf", type=float, default=0.45)
    p_ov.add_argument("--device", type=str, default="0")
    p_ov.add_argument("--max-frames", type=int, default=0)
    p_ov.add_argument("--classes", nargs="*", default=demo_overlay.DEFAULT_CLASSES)
    p_ov.add_argument("--frames-dir", type=Path, default=None)
    p_ov.add_argument("--sample-index", type=int, default=None)
    p_ov.add_argument("--no-extract-frames", action="store_true")
    p_ov.add_argument("--no-video", action="store_true")
    p_ov.add_argument("--force", action="store_true")
    p_ov.add_argument("--legacy-section-insulator", action="store_true")
    p_ov.add_argument("--spark-multiclass", action="store_true")
    p_ov.add_argument("--spark-dualhead", action="store_true")
    p_ov.add_argument("--ohl-structure", action="store_true")

    args = parser.parse_args(argv)

    if args.stage == "export" and args.target == "taxonomy":
        return export_taxonomy.main(
            _argv_from_ns(
                args,
                ("db", "training_root", "val_fraction", "seed", "project_id", "keep_legacy"),
            )
        )
    if args.stage == "export" and args.target == "section-insulator":
        return export_si.main(
            _argv_from_ns(
                args,
                (
                    "db",
                    "frames_root",
                    "out",
                    "val_fraction",
                    "seed",
                    "symlink_images",
                    "project_id",
                ),
            )
        )
    if args.stage == "prepare" and args.target == "spark-dataset":
        return prepare_spark.main(_argv_from_ns(args, ("out", "val_fraction", "seed")))
    if args.stage == "prepare" and args.target == "ohl-structure":
        return prepare_ohl.main(_argv_from_ns(args, ("out", "val_fraction", "seed")))
    if args.stage == "train":
        return train_yolo.dispatch(args)
    if args.stage == "demo" and args.target == "overlay":
        return demo_overlay.main(
            _argv_from_ns(
                args,
                (
                    "video",
                    "event_id",
                    "out",
                    "conf",
                    "spark_conf",
                    "device",
                    "max_frames",
                    "classes",
                    "frames_dir",
                    "sample_index",
                    "no_extract_frames",
                    "no_video",
                    "force",
                    "legacy_section_insulator",
                    "spark_multiclass",
                    "spark_dualhead",
                    "ohl_structure",
                ),
            )
        )
    parser.error(f"unhandled command: {args}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
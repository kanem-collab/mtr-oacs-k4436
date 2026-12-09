"""Step 3a — merge normal/spark/excessive exports into one multi-class dataset."""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path

from ai.pipeline.paths import REPO_ROOT, SPARK_TIERS_DATA, TRAINING_ROOT
from ai.pipeline.prepare import assign_splits_by_event, merge_label_lines, rewrite_label_lines

OUT_DIR = SPARK_TIERS_DATA

# YOLO class index → contract label string
SPARK_CLASS_IDS = [
    ("normal_spark", 0, "Normal spark"),
    ("spark", 1, "Spark"),
    ("excessive_spark", 2, "Excessive spark"),
]


def log(msg: str) -> None:
    print(msg, flush=True)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, default=OUT_DIR)
    p.add_argument("--val-fraction", type=float, default=0.2)
    p.add_argument("--seed", type=int, default=42)
    args = p.parse_args(argv)

    if args.out.exists():
        shutil.rmtree(args.out)

    names_block = "names:\n" + "\n".join(f"  {i}: {name}" for _, i, name in SPARK_CLASS_IDS)

    all_samples: list[tuple[str, Path, Path, int]] = []
    for folder_id, class_idx, _ in SPARK_CLASS_IDS:
        src = TRAINING_ROOT / folder_id
        img_dir = src / "images" / "train"
        lbl_dir = src / "labels" / "train"
        if not img_dir.is_dir():
            log(f"warning: missing {img_dir} — run: python -m ai.pipeline export taxonomy")
            continue
        for img in sorted(img_dir.glob("*.jpg")):
            lbl = lbl_dir / f"{img.stem}.txt"
            if not lbl.is_file():
                continue
            all_samples.append((img.stem, img, lbl, class_idx))

    if not all_samples:
        log("error: no spark training images found")
        return 1

    by_stem: dict[str, list[tuple[str, Path, Path, int]]] = {}
    stem_order: list[str] = []
    for sample in all_samples:
        stem = sample[0]
        if stem not in by_stem:
            stem_order.append(stem)
            by_stem[stem] = []
        by_stem[stem].append(sample)

    split_map = assign_splits_by_event(stem_order, args.val_fraction, args.seed)

    image_counts = {"train": 0, "val": 0}
    box_counts = {"train": 0, "val": 0}
    multi_box_frames = 0

    for stem in stem_order:
        samples = by_stem[stem]
        split = split_map[stem]
        img = samples[0][1]
        out_img = args.out / "images" / split / f"{stem}.jpg"
        out_lbl = args.out / "labels" / split / f"{stem}.txt"
        out_img.parent.mkdir(parents=True, exist_ok=True)
        out_lbl.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(img, out_img)

        per_sample_lines = [rewrite_label_lines(lbl, class_idx) for _, _, lbl, class_idx in samples]
        merged = merge_label_lines(per_sample_lines)
        if len(merged) > 1:
            multi_box_frames += 1
        out_lbl.write_text("\n".join(merged) + ("\n" if merged else ""), encoding="utf-8")

        image_counts[split] += 1
        box_counts[split] += len(merged)

    n_val = image_counts["val"]
    val_rel = "images/val" if n_val > 0 else "images/train"
    (args.out / "data.yaml").write_text(
        "\n".join(
            [
                f"path: {args.out.resolve()}",
                "train: images/train",
                f"val: {val_rel}",
                names_block,
                "",
            ]
        ),
        encoding="utf-8",
    )
    n_train = image_counts["train"]
    total_boxes = box_counts["train"] + box_counts["val"]
    log(
        f"{args.out.relative_to(REPO_ROOT)}  train={n_train} val={n_val} images, "
        f"boxes={total_boxes}, multi-box frames: {multi_box_frames}"
    )
    log("next: python -m ai.pipeline train spark")
    return 0
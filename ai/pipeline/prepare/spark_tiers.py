"""Step 3a — merge normal/spark/excessive exports into one multi-class dataset."""

from __future__ import annotations

import argparse
import random
import shutil
from pathlib import Path

from ai.pipeline.paths import REPO_ROOT, SPARK_TIERS_DATA, TRAINING_ROOT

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
    p.add_argument("--val-fraction", type=float, default=0.0)
    args = p.parse_args(argv)

    if args.out.exists():
        shutil.rmtree(args.out)

    names_block = "names:\n" + "\n".join(f"  {i}: {name}" for _, i, name in SPARK_CLASS_IDS)

    all_stems: list[tuple[str, Path, Path, int]] = []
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
            all_stems.append((img.stem, img, lbl, class_idx))

    if not all_stems:
        log("error: no spark training images found")
        return 1

    rng = random.Random(42)
    rng.shuffle(all_stems)
    n_val = 0
    if args.val_fraction > 0 and len(all_stems) > 1:
        n_val = max(1, int(len(all_stems) * args.val_fraction))

    for i, (stem, img, lbl, class_idx) in enumerate(all_stems):
        split = "val" if i < n_val else "train"
        out_img = args.out / "images" / split / f"{stem}.jpg"
        out_lbl = args.out / "labels" / split / f"{stem}.txt"
        out_img.parent.mkdir(parents=True, exist_ok=True)
        out_lbl.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(img, out_img)
        line = lbl.read_text(encoding="utf-8").strip().splitlines()[0]
        parts = line.split()
        if len(parts) >= 5:
            parts[0] = str(class_idx)
            out_lbl.write_text(" ".join(parts) + "\n", encoding="utf-8")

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
    n_train = len(list((args.out / "images" / "train").glob("*.jpg")))
    n_v = len(list((args.out / "images" / "val").glob("*.jpg"))) if n_val else 0
    log(f"{args.out.relative_to(REPO_ROOT)}  train={n_train} val={n_v} total={len(all_stems)}")
    log("next: python -m ai.pipeline train spark")
    return 0
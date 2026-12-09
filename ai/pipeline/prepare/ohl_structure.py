"""Step 3b — merge section_insulator + phase_break_neutral_section into one 2-class dataset."""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

from ai.pipeline.paths import OHL_STRUCTURE_DATA, REPO_ROOT, TRAINING_ROOT
from ai.pipeline.prepare import (
    assign_splits_by_event,
    event_id_from_stem,
    merge_label_lines,
    rewrite_label_lines,
)

OUT_DIR = OHL_STRUCTURE_DATA

# folder_id → YOLO class index → contract label string
OHL_CLASS_IDS = [
    ("section_insulator", 0, "Section insulator"),
    ("phase_break_neutral_section", 1, "Phase break (neutral section)"),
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

    names_block = "names:\n" + "\n".join(f"  {i}: {name}" for _, i, name in OHL_CLASS_IDS)

    all_samples: list[tuple[str, Path, Path, int, str]] = []
    for folder_id, class_idx, _ in OHL_CLASS_IDS:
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
            all_samples.append((img.stem, img, lbl, class_idx, folder_id))

    if not all_samples:
        log("error: no OHL structure training images found")
        return 1

    by_stem: dict[str, list[tuple[str, Path, Path, int, str]]] = {}
    stem_order: list[str] = []
    for sample in all_samples:
        stem = sample[0]
        if stem not in by_stem:
            stem_order.append(stem)
            by_stem[stem] = []
        by_stem[stem].append(sample)

    split_map = assign_splits_by_event(stem_order, args.val_fraction, args.seed)

    sources_path = args.out / "sources.jsonl"
    box_counts: dict[str, dict[int, int]] = {
        "train": {0: 0, 1: 0},
        "val": {0: 0, 1: 0},
    }
    image_counts = {"train": 0, "val": 0}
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

        merged = merge_label_lines(
            [rewrite_label_lines(lbl, class_idx) for _, _, lbl, class_idx, _ in samples]
        )
        if len(merged) > 1:
            multi_box_frames += 1

        seen: set[str] = set()
        boxes_out: list[dict[str, int | str]] = []
        for _, _, lbl, class_idx, folder_id in samples:
            for line in rewrite_label_lines(lbl, class_idx):
                if line not in seen:
                    seen.add(line)
                    boxes_out.append({"class_index": class_idx, "source_class_id": folder_id})

        out_lbl.write_text("\n".join(merged) + ("\n" if merged else ""), encoding="utf-8")

        image_counts[split] += 1
        for line in merged:
            cls = int(line.split()[0])
            box_counts[split][cls] += 1

        rel_img = out_img.relative_to(REPO_ROOT).as_posix()
        with sources_path.open("a", encoding="utf-8") as f:
            f.write(
                json.dumps(
                    {
                        "event_id": event_id_from_stem(stem),
                        "image": rel_img,
                        "split": split,
                        "boxes": boxes_out,
                    },
                    ensure_ascii=False,
                )
                + "\n"
            )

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
    si_tr, si_va = box_counts["train"][0], box_counts["val"][0]
    neu_tr, neu_va = box_counts["train"][1], box_counts["val"][1]
    total_boxes = si_tr + si_va + neu_tr + neu_va
    log(
        f"{args.out.relative_to(REPO_ROOT)}  train_images={n_train} val_images={n_val} "
        f"(SI boxes: {si_tr}/{si_va}, neutral boxes: {neu_tr}/{neu_va}, "
        f"total_boxes={total_boxes}, multi-box frames: {multi_box_frames})"
    )
    log("next: python -m ai.pipeline train ohl")
    return 0
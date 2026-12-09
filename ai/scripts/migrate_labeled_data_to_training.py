#!/usr/bin/env python3
"""Copy existing section-insulator / neutral-section YOLO exports into data/training/<class>/.

Only real file copies land under data/training (never symlinks). Legacy curated/yolo image entries may
be symlinks to another machine; this script readlinks them only to find the source JPG under
data/curated/frames/, then shutil.copy2 into training.

Does not touch Label Studio. Safe to re-run (replaces class folders).
"""

from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
TRAINING_ROOT = REPO_ROOT / "data" / "training"
FRAMES = REPO_ROOT / "data" / "curated" / "frames"

sys.path.insert(0, str(REPO_ROOT / "ai"))
from oacs_taxonomy import CLASS_ID_TO_LABEL  # noqa: E402

MIGRATIONS: list[tuple[str, Path, str]] = [
    (
        "section_insulator",
        REPO_ROOT / "data" / "curated" / "yolo" / "section_insulator",
        "legacy LS bbox export → section insulator frames",
    ),
    (
        "phase_break_neutral_section",
        REPO_ROOT / "data" / "curated" / "yolo" / "neutral_section_crop",
        "legacy LS neutral-section crop export (yolo crops)",
    ),
]


def log(msg: str) -> None:
    print(msg, flush=True)


def resolve_symlink_to_local(symlink: Path) -> Path | None:
    if not symlink.is_symlink():
        return symlink if symlink.is_file() else None
    raw = os.readlink(symlink)
    if "curated/frames/" in raw:
        rel = raw.split("curated/frames/", 1)[1]
        local = FRAMES / rel
        return local if local.is_file() else None
    return None


def migrate_dataset(class_id: str, src_yolo: Path, note: str) -> int:
    label_name = CLASS_ID_TO_LABEL[class_id]
    dest = TRAINING_ROOT / class_id
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True, exist_ok=True)
    sources = dest / "sources.jsonl"
    n = 0

    for split in ("train", "val"):
        img_dir = src_yolo / "images" / split
        lbl_dir = src_yolo / "labels" / split
        if not lbl_dir.is_dir():
            continue
        out_img = dest / "images" / split
        out_lbl = dest / "labels" / split
        out_img.mkdir(parents=True, exist_ok=True)
        out_lbl.mkdir(parents=True, exist_ok=True)

        for lbl in sorted(lbl_dir.glob("*.txt")):
            src_link = img_dir / f"{lbl.stem}.jpg"
            local = resolve_symlink_to_local(src_link)
            if not local and src_link.is_file():
                local = src_link
            if not local:
                log(f"  skip missing image for {lbl.name}")
                continue
            dst_img = out_img / f"{lbl.stem}.jpg"
            dst_lbl = out_lbl / lbl.name
            shutil.copy2(local, dst_img)
            shutil.copy2(lbl, dst_lbl)
            if dst_img.is_symlink():
                raise RuntimeError(f"refusing symlink in training: {dst_img}")
            with sources.open("a", encoding="utf-8") as f:
                f.write(
                    json.dumps(
                        {
                            "class_id": class_id,
                            "taxonomy_label": label_name,
                            "split": split,
                            "image": dst_img.relative_to(REPO_ROOT).as_posix(),
                            "label": dst_lbl.relative_to(REPO_ROOT).as_posix(),
                            "source_frame": local.relative_to(REPO_ROOT).as_posix(),
                            "provenance": note,
                        },
                        ensure_ascii=False,
                    )
                    + "\n"
                )
            n += 1

    (dest / "data.yaml").write_text(
        "\n".join(
            [
                f"path: {dest.resolve()}",
                "train: images/train",
                "val: images/val",
                "names:",
                f"  0: {label_name}",
                "",
            ]
        ),
        encoding="utf-8",
    )
    return n


def main() -> int:
    TRAINING_ROOT.mkdir(parents=True, exist_ok=True)
    for class_id, src, note in MIGRATIONS:
        if not src.is_dir():
            log(f"skip {class_id}: {src} missing")
            continue
        n = migrate_dataset(class_id, src, note)
        log(f"data/training/{class_id}/  migrated {n} labeled images ({note})")

    log("\nNot migrated (no YOLO box export in repo):")
    log("  overlap, spark tiers, arc duration — label via Positive classes (10) + export_labelstudio_taxonomy_to_yolo.py")
    log("  raw frame folders under data/curated/frames/{overlap,phase break,...} without LS boxes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
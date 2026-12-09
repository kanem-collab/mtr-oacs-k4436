#!/usr/bin/env python3
"""Export mtr_neutral_section Label Studio annotations to YOLO dataset layout.

Reads completed bbox tasks from project mtr_neutral_section (YOLO detection crops
under data/curated/frames/yolo crops/) and writes an Ultralytics train/val split.
"""

from __future__ import annotations

import argparse
import json
import random
import shutil
import sqlite3
import sys
from pathlib import Path
from urllib.parse import unquote, urlparse, parse_qs

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "ai"))
from oacs_taxonomy import CLASS_ID_TO_LABEL  # noqa: E402

DEFAULT_DB = REPO_ROOT / "data" / "labelstudio" / "label_studio.sqlite3"
DEFAULT_FRAMES = REPO_ROOT / "data" / "curated" / "frames"
DEFAULT_OUT = REPO_ROOT / "data" / "training" / "phase_break_neutral_section"
PROJECT_TITLE = "mtr_neutral_section"
LS_CLASS_ALIASES = {"neutral section", "Phase break (neutral section)"}
TAXONOMY_LABEL = CLASS_ID_TO_LABEL["phase_break_neutral_section"]


def log(msg: str) -> None:
    print(msg, flush=True)


def ls_url_to_rel_path(image_url: str) -> str | None:
    if not image_url:
        return None
    if image_url.startswith("/data/local-files/"):
        parsed = urlparse(image_url)
        qs = parse_qs(parsed.query)
        rel = unquote(qs.get("d", [""])[0])
        return rel.replace("\\", "/") if rel else None
    return None


def ls_box_to_yolo(box: dict) -> tuple[float, float, float, float]:
    v = box["value"]
    x, y, w, h = v["x"], v["y"], v["width"], v["height"]
    cx = (x + w / 2.0) / 100.0
    cy = (y + h / 2.0) / 100.0
    return cx, cy, w / 100.0, h / 100.0


def resolve_image_path(
    meta: dict, data: dict, frames_root: Path
) -> Path | None:
    raw = meta.get("image_path")
    if raw:
        p = Path(raw)
        if not p.is_absolute():
            p = REPO_ROOT / p
        if p.is_file():
            return p.resolve()

    rel = ls_url_to_rel_path(data.get("image", ""))
    if rel:
        p = frames_root / rel
        if p.is_file():
            return p.resolve()

    crop_name = meta.get("crop_filename")
    if crop_name:
        p = frames_root / "yolo crops" / crop_name
        if p.is_file():
            return p.resolve()

    return None


def project_id_for_title(db_path: Path, title: str) -> int:
    con = sqlite3.connect(db_path)
    try:
        row = con.execute("SELECT id FROM project WHERE title = ?", (title,)).fetchone()
        if not row:
            raise SystemExit(f"project not found: {title!r} in {db_path}")
        return int(row[0])
    finally:
        con.close()


def load_annotations_from_db(db_path: Path, project_id: int) -> list[dict]:
    con = sqlite3.connect(db_path)
    con.row_factory = sqlite3.Row
    try:
        rows = con.execute(
            """
            SELECT t.id AS task_id, t.data, t.meta, tc.result
            FROM task t
            JOIN task_completion tc ON tc.task_id = t.id
            WHERE t.project_id = ?
              AND (tc.was_cancelled = 0 OR tc.was_cancelled IS NULL)
            ORDER BY t.id
            """,
            (project_id,),
        ).fetchall()
    finally:
        con.close()

    samples: list[dict] = []
    for row in rows:
        data = json.loads(row["data"]) if row["data"] else {}
        meta = json.loads(row["meta"]) if row["meta"] else {}
        result = json.loads(row["result"]) if row["result"] else []
        boxes = [item for item in result if item.get("type") == "rectanglelabels"]
        if not boxes:
            continue

        src = resolve_image_path(meta, data, DEFAULT_FRAMES)
        if src is None:
            log(f"  skip task {row['task_id']}: cannot resolve image path")
            continue

        yolo_boxes = []
        for box in boxes:
            labels = box.get("value", {}).get("rectanglelabels") or []
            if labels and labels[0] != CLASS_NAME:
                continue
            yolo_boxes.append(ls_box_to_yolo(box))

        if not yolo_boxes:
            continue

        samples.append(
            {
                "task_id": row["task_id"],
                "src_path": src,
                "source_subdir": meta.get("source_subdir"),
                "boxes": yolo_boxes,
            }
        )
    return samples


def write_dataset(
    samples: list[dict],
    out_dir: Path,
    val_fraction: float,
    seed: int,
    copy_images: bool,
) -> dict:
    rng = random.Random(seed)
    shuffled = samples[:]
    rng.shuffle(shuffled)
    n_val = max(1, int(len(shuffled) * val_fraction))
    val_set = shuffled[:n_val]
    train_set = shuffled[n_val:]

    by_source: dict[str, int] = {}
    for split, split_samples in (("train", train_set), ("val", val_set)):
        img_dir = out_dir / "images" / split
        lbl_dir = out_dir / "labels" / split
        img_dir.mkdir(parents=True, exist_ok=True)
        lbl_dir.mkdir(parents=True, exist_ok=True)

        for sample in split_samples:
            src = sample["src_path"]
            if not src.is_file():
                log(f"  warning: missing image {src}")
                continue
            stem = f"{sample['task_id']}_{src.stem}"
            dst_img = img_dir / f"{stem}{src.suffix}"
            dst_lbl = lbl_dir / f"{stem}.txt"

            if copy_images:
                shutil.copy2(src, dst_img)
            else:
                if dst_img.exists() or dst_img.is_symlink():
                    dst_img.unlink()
                dst_img.symlink_to(src)

            lbl_lines = []
            for cx, cy, w, h in sample["boxes"]:
                lbl_lines.append(f"0 {cx:.6f} {cy:.6f} {w:.6f} {h:.6f}")
            dst_lbl.write_text("\n".join(lbl_lines) + "\n", encoding="utf-8")

            src_key = sample.get("source_subdir") or "unknown"
            by_source[src_key] = by_source.get(src_key, 0) + 1

    data_yaml = out_dir / "data.yaml"
    data_yaml.write_text(
        "\n".join(
            [
                f"path: {out_dir.resolve()}",
                "train: images/train",
                "val: images/val",
                "names:",
                f"  0: {CLASS_NAME}",
                "",
                f"  0: {TAXONOMY_LABEL}",
        ),
        encoding="utf-8",
    )

    return {
        "train": len(train_set),
        "val": len(val_set),
        "total_boxes": sum(len(s["boxes"]) for s in samples),
        "by_source": by_source,
        "data_yaml": str(data_yaml),
    }


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db", type=Path, default=DEFAULT_DB)
    p.add_argument("--out", type=Path, default=DEFAULT_OUT)
    p.add_argument("--val-fraction", type=float, default=0.2)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--copy-images", action="store_true")
    p.add_argument("--project-id", type=int, default=0)
    p.add_argument(
        "--symlink-images",
        action="store_true",
        help="Symlink JPGs (default: copy into output tree).",
    )

    if not args.db.is_file():
        log(f"error: Label Studio DB not found: {args.db}")
        return 1

    project_id = args.project_id or project_id_for_title(args.db.resolve(), PROJECT_TITLE)
    samples = load_annotations_from_db(args.db.resolve(), project_id)
    if not samples:
        log("error: no bbox annotations found for neutral section crops")
        return 1

    if args.out.exists():
        shutil.rmtree(args.out)
    args.out.mkdir(parents=True, exist_ok=True)

    stats = write_dataset(
        samples,
        args.out.resolve(),
        args.val_fraction,
        args.seed,
        args.copy_images,
    )
        args.symlink_images,
    log(f"exported {len(samples)} annotated crops -> {args.out}")
    log(f"  train={stats['train']}  val={stats['val']}  boxes={stats['total_boxes']}")
    log(f"  sources: {stats['by_source']}")
    log(f"  data.yaml: {stats['data_yaml']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

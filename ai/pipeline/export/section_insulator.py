"""Step 2b — export legacy section-insulator LS project to YOLO layout (production path)."""

from __future__ import annotations

import argparse
import json
import random
import shutil
import sqlite3
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from ai.oacs_taxonomy import CLASS_ID_TO_LABEL
from ai.pipeline.paths import DATA, LABELSTUDIO_DB, REPO_ROOT, TRAINING_ROOT

TAXONOMY_LABEL = CLASS_ID_TO_LABEL["section_insulator"]
DEFAULT_DB = LABELSTUDIO_DB
DEFAULT_FRAMES = DATA / "curated" / "frames"
DEFAULT_OUT = DATA / "curated" / "yolo" / "section_insulator"
LS_CLASS_ALIASES = {"section insulator", "Section insulator"}


def log(msg: str) -> None:
    print(msg, flush=True)


def ls_url_to_rel_path(image_url: str) -> str | None:
    """Map /data/local-files/?d=section%20insulator/... to relative path under frames root."""
    if not image_url:
        return None
    if image_url.startswith("/data/local-files/"):
        parsed = urlparse(image_url)
        qs = parse_qs(parsed.query)
        rel = unquote(qs.get("d", [""])[0]).replace("\\", "/")
        if rel.startswith("curated/frames/"):
            rel = rel[len("curated/frames/") :]
        return rel or None
    return None


def ls_box_to_yolo(box: dict) -> tuple[float, float, float, float]:
    """Convert Label Studio percent bbox to YOLO normalized cx,cy,w,h."""
    v = box["value"]
    x, y, w, h = v["x"], v["y"], v["width"], v["height"]
    cx = (x + w / 2.0) / 100.0
    cy = (y + h / 2.0) / 100.0
    return cx, cy, w / 100.0, h / 100.0


def load_annotations_from_db(db_path: Path, project_id: int = 0) -> list[dict]:
    con = sqlite3.connect(db_path)
    con.row_factory = sqlite3.Row
    try:
        if project_id <= 0:
            row = con.execute("SELECT id FROM project ORDER BY id LIMIT 1").fetchone()
            if not row:
                raise SystemExit(f"no projects in {db_path}")
            project_id = row["id"]

        rows = con.execute(
            """
            SELECT t.id AS task_id, t.data, t.meta, tc.result
            FROM task t
            JOIN task_completion tc ON tc.task_id = t.id
            WHERE t.project_id = ?
              AND tc.was_cancelled = 0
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

        rel = meta.get("image_path")
        if rel:
            p = Path(rel)
            if p.is_absolute():
                try:
                    rel = p.relative_to(REPO_ROOT).as_posix()
                except ValueError:
                    rel = p.as_posix()
            else:
                rel = p.as_posix()
            prefix = "data/curated/frames/"
            if rel.startswith(prefix):
                rel = rel[len(prefix) :]
        else:
            rel = ls_url_to_rel_path(data.get("image", ""))

        if not rel:
            log(f"  skip task {row['task_id']}: cannot resolve image path")
            continue

        yolo_boxes = []
        for box in boxes:
            labels = box.get("value", {}).get("rectanglelabels") or []
            if labels and labels[0] not in LS_CLASS_ALIASES:
                continue
            yolo_boxes.append(ls_box_to_yolo(box))

        if not yolo_boxes:
            continue

        samples.append(
            {
                "task_id": row["task_id"],
                "rel_path": rel,
                "boxes": yolo_boxes,
            }
        )
    return samples


def write_dataset(
    samples: list[dict],
    frames_root: Path,
    out_dir: Path,
    val_fraction: float,
    seed: int,
    use_symlinks: bool,
) -> dict:
    rng = random.Random(seed)
    shuffled = samples[:]
    rng.shuffle(shuffled)
    n_val = max(1, int(len(shuffled) * val_fraction))
    val_set = shuffled[:n_val]
    train_set = shuffled[n_val:]

    for split, split_samples in (("train", train_set), ("val", val_set)):
        img_dir = out_dir / "images" / split
        lbl_dir = out_dir / "labels" / split
        img_dir.mkdir(parents=True, exist_ok=True)
        lbl_dir.mkdir(parents=True, exist_ok=True)

        for sample in split_samples:
            src = frames_root / sample["rel_path"]
            if not src.is_file():
                log(f"  warning: missing image {src}")
                continue
            stem = f"{sample['task_id']}_{src.stem}"
            dst_img = img_dir / f"{stem}{src.suffix}"
            dst_lbl = lbl_dir / f"{stem}.txt"

            if use_symlinks:
                if dst_img.exists() or dst_img.is_symlink():
                    dst_img.unlink()
                dst_img.symlink_to(src.resolve())
            else:
                shutil.copy2(src, dst_img)
                if dst_img.is_symlink():
                    raise RuntimeError(f"refusing symlink in training export: {dst_img}")

            lbl_lines = []
            for cx, cy, w, h in sample["boxes"]:
                lbl_lines.append(f"0 {cx:.6f} {cy:.6f} {w:.6f} {h:.6f}")
            dst_lbl.write_text("\n".join(lbl_lines) + "\n", encoding="utf-8")

    data_yaml = out_dir / "data.yaml"
    data_yaml.write_text(
        "\n".join(
            [
                f"path: {out_dir.resolve()}",
                "train: images/train",
                "val: images/val",
                "names:",
                f"  0: {TAXONOMY_LABEL}",
                "",
            ]
        ),
        encoding="utf-8",
    )

    return {
        "train": len(train_set),
        "val": len(val_set),
        "total_boxes": sum(len(s["boxes"]) for s in samples),
        "data_yaml": str(data_yaml),
    }


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db", type=Path, default=DEFAULT_DB, help="Label Studio SQLite DB.")
    p.add_argument("--frames-root", type=Path, default=DEFAULT_FRAMES)
    p.add_argument("--out", type=Path, default=DEFAULT_OUT)
    p.add_argument("--val-fraction", type=float, default=0.2)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument(
        "--symlink-images",
        action="store_true",
        help="Symlink JPGs (default: copy into output tree).",
    )
    p.add_argument("--project-id", type=int, default=0)
    args = p.parse_args(argv)

    if not args.db.is_file():
        log(f"error: Label Studio DB not found: {args.db}")
        return 1

    samples = load_annotations_from_db(args.db.resolve(), args.project_id)
    if not samples:
        log("error: no bbox annotations found in Label Studio DB")
        log("  annotate tasks in Label Studio first, then re-run this script")
        return 1

    if args.out.exists():
        shutil.rmtree(args.out)
    args.out.mkdir(parents=True, exist_ok=True)

    stats = write_dataset(
        samples,
        args.frames_root.resolve(),
        args.out.resolve(),
        args.val_fraction,
        args.seed,
        args.symlink_images,
    )

    log(f"exported {len(samples)} annotated images -> {args.out}")
    log(f"  train={stats['train']}  val={stats['val']}  boxes={stats['total_boxes']}")
    log(f"  data.yaml: {stats['data_yaml']}")
    log("next: python -m ai.pipeline train section-insulator")
    return 0

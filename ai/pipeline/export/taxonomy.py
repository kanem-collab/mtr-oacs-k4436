"""Step 2a — export Label Studio taxonomy keyframes to data/training/<class_id>/."""

from __future__ import annotations

import argparse
import json
import random
import shutil
import sqlite3
import subprocess
from collections import defaultdict
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from ai.oacs_taxonomy import (
    IDENTIFIED_LABEL2ID,
    LABEL_TO_CLASS_ID,
    LS_FALSE_DETECTION_CLASS_ID,
    LS_FALSE_DETECTION_LABEL,
)

# Label Studio simplified queue (spark + 3 OHL + false detection)
LS_QUEUE_LABELS = {
    "Spark",
    "Section insulator",
    "Overlap",
    "Phase break (neutral section)",
    *IDENTIFIED_LABEL2ID.keys(),
}

from ai.pipeline.paths import LABELSTUDIO_DB, LEGACY_TRAINING_PATHS, REPO_ROOT, TRAINING_ROOT

DEFAULT_DB = LABELSTUDIO_DB
LEGACY_PATHS = LEGACY_TRAINING_PATHS


def log(msg: str) -> None:
    print(msg, flush=True)


def resolve_project_id(con: sqlite3.Connection, project_id: int) -> int:
    if project_id > 0:
        return project_id
    for title in ("LABEL HERE — positive classes (10)", "Positive classes (10)"):
        row = con.execute("SELECT id FROM project WHERE title = ?", (title,)).fetchone()
        if row:
            return row["id"]
    row = con.execute(
        "SELECT id FROM project WHERE title LIKE '%positive classes%' ORDER BY id DESC LIMIT 1"
    ).fetchone()
    if row:
        return row["id"]
    raise SystemExit("error: taxonomy project not found in Label Studio DB")


def task_video_path(data: dict) -> Path | None:
    raw = (data.get("video") or "").strip()
    if not raw:
        return None
    rel = raw
    if "d=" in raw:
        rel = unquote(parse_qs(urlparse(raw).query).get("d", [""])[0])
    rel = rel.replace("\\", "/").lstrip("/")
    if rel.startswith("data/"):
        rel = rel[5:]
    for candidate in (REPO_ROOT / "data" / rel, REPO_ROOT / rel):
        if candidate.is_file():
            return candidate
    return None


def extract_frame_jpg(video: Path, frame_1based: int, dest: Path) -> bool:
    dest.parent.mkdir(parents=True, exist_ok=True)
    n0 = max(0, frame_1based - 1)
    cmd = [
        "ffmpeg",
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(video),
        "-vf",
        f"select=eq(n\\,{n0})",
        "-vsync",
        "vfr",
        "-frames:v",
        "1",
        "-q:v",
        "2",
        str(dest),
    ]
    try:
        subprocess.run(cmd, check=True, timeout=120)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired, FileNotFoundError):
        return False
    return dest.is_file() and dest.stat().st_size > 0


def completion_is_false_detection(result: list[dict]) -> bool:
    for item in result:
        if item.get("type") == "choices":
            choices = (item.get("value") or {}).get("choices") or []
            if LS_FALSE_DETECTION_LABEL in choices:
                return True
        if item.get("type") != "videorectangle":
            continue
        labels = (item.get("value") or {}).get("labels") or []
        if LS_FALSE_DETECTION_LABEL in labels:
            return True
    return False


def _primary_class_from_result(result: list[dict]) -> str | None:
    for item in result:
        if item.get("type") != "videorectangle":
            continue
        labels = (item.get("value") or {}).get("labels") or []
        if labels and labels[0] in IDENTIFIED_LABEL2ID and labels[0] != LS_FALSE_DETECTION_LABEL:
            return labels[0]
    return None


def load_false_detection_clips(db_path: Path, project_id: int) -> list[dict]:
    con = sqlite3.connect(db_path)
    con.row_factory = sqlite3.Row
    try:
        pid = resolve_project_id(con, project_id)
        rows = con.execute(
            """
            SELECT t.id AS task_id, t.data, tc.id AS completion_id, tc.result, tc.updated_at
            FROM task t
            JOIN task_completion tc ON tc.task_id = t.id
            WHERE t.project_id = ? AND tc.was_cancelled = 0
            ORDER BY t.id
            """,
            (pid,),
        ).fetchall()
    finally:
        con.close()

    clips: list[dict] = []
    for row in rows:
        result = json.loads(row["result"]) if row["result"] else []
        if not completion_is_false_detection(result):
            continue
        data = json.loads(row["data"]) if row["data"] else {}
        video = task_video_path(data)
        if not video:
            log(f"  skip false-detection task {row['task_id']}: missing video")
            continue
        clips.append(
            {
                "task_id": row["task_id"],
                "completion_id": row["completion_id"],
                "verified_at": row["updated_at"],
                "event_id": data.get("event_id") or str(row["task_id"]),
                "video_src": video,
                "peak_hint": data.get("peak_hint"),
            }
        )
    return clips


def export_false_detection_clips(clips: list[dict], training_root: Path) -> int:
    out_dir = training_root / LS_FALSE_DETECTION_CLASS_ID
    clips_dir = out_dir / "clips"
    if out_dir.exists():
        shutil.rmtree(out_dir)
    clips_dir.mkdir(parents=True, exist_ok=True)
    sources = out_dir / "sources.jsonl"
    n = 0
    for clip in clips:
        stem = f"{clip['event_id']}"
        dest = clips_dir / f"{stem}.mp4"
        shutil.copy2(clip["video_src"], dest)
        if dest.is_symlink():
            raise RuntimeError(f"refusing symlink in false_detection export: {dest}")
        with sources.open("a", encoding="utf-8") as f:
            f.write(
                json.dumps(
                    {
                        "class_id": LS_FALSE_DETECTION_CLASS_ID,
                        "routing_label": LS_FALSE_DETECTION_LABEL,
                        "event_id": clip["event_id"],
                        "task_id": clip["task_id"],
                        "completion_id": clip["completion_id"],
                        "verified_at": clip["verified_at"],
                        "clip": dest.relative_to(REPO_ROOT).as_posix(),
                        "source_video": clip["video_src"].relative_to(REPO_ROOT).as_posix(),
                        "peak_hint": clip.get("peak_hint"),
                        "next_step": "Assign one of FALSE_POSITIVE_CLASSES (ai/oacs_taxonomy.py) for ViViT / FP training",
                    },
                    ensure_ascii=False,
                )
                + "\n"
            )
        n += 1
    readme = out_dir / "README.txt"
    readme.write_text(
        "Clips verified as not matching any of the 10 identified classes.\n"
        "Subclassify into the 10 false-positive taxonomy labels for clip training.\n",
        encoding="utf-8",
    )
    return n


def load_samples_from_db(db_path: Path, project_id: int) -> list[dict]:
    con = sqlite3.connect(db_path)
    con.row_factory = sqlite3.Row
    try:
        pid = resolve_project_id(con, project_id)
        rows = con.execute(
            """
            SELECT t.id AS task_id, t.data, tc.id AS completion_id, tc.result, tc.updated_at
            FROM task t
            JOIN task_completion tc ON tc.task_id = t.id
            WHERE t.project_id = ? AND tc.was_cancelled = 0
            ORDER BY t.id
            """,
            (pid,),
        ).fetchall()
    finally:
        con.close()

    samples: list[dict] = []
    for row in rows:
        data = json.loads(row["data"]) if row["data"] else {}
        result = json.loads(row["result"]) if row["result"] else []
        if completion_is_false_detection(result):
            continue
        video = task_video_path(data)
        if not video:
            log(f"  skip task {row['task_id']}: missing video")
            continue
        event_id = data.get("event_id") or str(row["task_id"])
        task_class = data.get("label_target") or data.get("suggested_class")
        if not task_class or task_class not in IDENTIFIED_LABEL2ID:
            task_class = _primary_class_from_result(result)

        for item in result:
            if item.get("type") != "videorectangle":
                continue
            val = item.get("value") or {}
            labels = val.get("labels") or val.get("rectanglelabels") or []
            class_name = labels[0] if labels else None
            if class_name == LS_FALSE_DETECTION_LABEL:
                continue
            if not class_name or class_name not in LS_QUEUE_LABELS:
                class_name = task_class
            if not class_name or class_name == LS_FALSE_DETECTION_LABEL:
                continue
            if class_name not in LABEL_TO_CLASS_ID:
                continue
            inherited = not (val.get("labels") or val.get("rectanglelabels"))

            for kf in val.get("sequence") or []:
                # `enabled` only controls UI interpolation to the *next* keyframe, not whether this frame is labeled.
                frame = int(kf.get("frame") or 0)
                if frame < 1:
                    continue
                if inherited:
                    log(f"  note: {event_id} frame {frame} inherited class {class_name!r}")
                x, y, w, h = float(kf["x"]), float(kf["y"]), float(kf["width"]), float(kf["height"])
                cx = (x + w / 2.0) / 100.0
                cy = (y + h / 2.0) / 100.0
                stem = f"{event_id}_f{frame:05d}"
                samples.append(
                    {
                        "task_id": row["task_id"],
                        "completion_id": row["completion_id"],
                        "verified_at": row["updated_at"],
                        "event_id": event_id,
                        "class_name": class_name,
                        "video": video,
                        "frame_ls": frame,
                        "time_s": kf.get("time"),
                        "stem": stem,
                        "bbox_yolo": (0, cx, cy, w / 100.0, h / 100.0),
                        "bbox_pct": {"x": x, "y": y, "width": w, "height": h},
                    }
                )
    return samples


def write_class_dataset(
    class_name: str,
    samples: list[dict],
    out_dir: Path,
    val_fraction: float,
    seed: int,
) -> dict:
    rng = random.Random(seed)
    shuffled = samples[:]
    rng.shuffle(shuffled)
    if val_fraction <= 0 or len(shuffled) <= 1:
        n_val = 0
    else:
        n_val = max(1, int(len(shuffled) * val_fraction))
    val_set = {id(s) for s in shuffled[:n_val]}

    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    sources_path = out_dir / "sources.jsonl"
    n_written = 0

    for sample in shuffled:
        split = "val" if id(sample) in val_set else "train"
        img_dir = out_dir / "images" / split
        lbl_dir = out_dir / "labels" / split
        img_dir.mkdir(parents=True, exist_ok=True)
        lbl_dir.mkdir(parents=True, exist_ok=True)

        dst_img = img_dir / f"{sample['stem']}.jpg"
        dst_lbl = lbl_dir / f"{sample['stem']}.txt"
        if not extract_frame_jpg(sample["video"], sample["frame_ls"], dst_img):
            log(f"  warning: extract failed {sample['event_id']} frame {sample['frame_ls']}")
            continue

        cid, cx, cy, bw, bh = sample["bbox_yolo"]
        dst_lbl.write_text(f"{cid} {cx:.6f} {cy:.6f} {bw:.6f} {bh:.6f}\n", encoding="utf-8")

        rel_img = dst_img.relative_to(REPO_ROOT).as_posix()
        with sources_path.open("a", encoding="utf-8") as f:
            f.write(
                json.dumps(
                    {
                        "event_id": sample["event_id"],
                        "task_id": sample["task_id"],
                        "completion_id": sample["completion_id"],
                        "verified_at": sample["verified_at"],
                        "class_name": class_name,
                        "frame_ls": sample["frame_ls"],
                        "time_s": sample["time_s"],
                        "image": rel_img,
                        "split": split,
                        "video": sample["video"].relative_to(REPO_ROOT).as_posix(),
                        "bbox_pct": sample["bbox_pct"],
                    },
                    ensure_ascii=False,
                )
                + "\n"
            )
        n_written += 1

    data_yaml = out_dir / "data.yaml"
    data_yaml.write_text(
        "\n".join(
            [
                f"path: {out_dir.resolve()}",
                "train: images/train",
                "val: images/val",
                "names:",
                f"  0: {class_name}",
                "",
            ]
        ),
        encoding="utf-8",
    )
    train_n = sum(1 for _ in (out_dir / "images" / "train").glob("*.jpg")) if (out_dir / "images" / "train").is_dir() else 0
    val_n = sum(1 for _ in (out_dir / "images" / "val").glob("*.jpg")) if (out_dir / "images" / "val").is_dir() else 0
    return {
        "images": n_written,
        "train": train_n,
        "val": val_n,
        "data_yaml": str(data_yaml),
        "sources": str(sources_path),
    }


def _remove_legacy() -> None:
    for path in LEGACY_PATHS:
        if path.exists():
            shutil.rmtree(path)
            log(f"removed legacy (not authoritative): {path.relative_to(REPO_ROOT)}")
    stale_named = TRAINING_ROOT / "Excessive spark"
    if stale_named.is_dir():
        shutil.rmtree(stale_named)
        log(f"removed stale folder: {stale_named.relative_to(REPO_ROOT)}")
    curated_training = REPO_ROOT / "data" / "curated" / "training"
    if curated_training.is_dir():
        shutil.rmtree(curated_training)
        log(f"removed stale curated/training (arc/structure layout)")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db", type=Path, default=DEFAULT_DB)
    p.add_argument("--training-root", type=Path, default=TRAINING_ROOT)
    p.add_argument("--val-fraction", type=float, default=0.2)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--project-id", type=int, default=0)
    p.add_argument("--keep-legacy", action="store_true", help="Do not delete old curated/yolo paths.")
    args = p.parse_args(argv)

    if not args.db.is_file():
        log(f"error: Label Studio DB not found: {args.db}")
        return 1

    db_path = args.db.resolve()
    false_clips = load_false_detection_clips(db_path, args.project_id)
    if false_clips:
        n_fd = export_false_detection_clips(false_clips, args.training_root)
        log(f"data/training/{LS_FALSE_DETECTION_CLASS_ID}/  {n_fd} clip(s) copied (route to FP 10-class training)")

    samples = load_samples_from_db(db_path, args.project_id)
    if not samples and not false_clips:
        log("error: no labeled video keyframes or false-detection clips in DB")
        return 1
    if not samples:
        log("no identified-class keyframes to export (false-detection only)")

    if not args.keep_legacy:
        _remove_legacy()

    by_class: dict[str, list[dict]] = defaultdict(list)
    for s in samples:
        by_class[s["class_name"]].append(s)

    args.training_root.mkdir(parents=True, exist_ok=True)
    for class_name, class_samples in sorted(by_class.items()):
        if class_name not in LABEL_TO_CLASS_ID:
            log(f"  skip unknown class {class_name!r}")
            continue
        class_id = LABEL_TO_CLASS_ID[class_name]
        out_dir = args.training_root / class_id
        stats = write_class_dataset(
            class_name, class_samples, out_dir, args.val_fraction, args.seed
        )
        log(f"data/training/{class_id}/  train={stats['train']} val={stats['val']}")

    log(f"\nroot: {args.training_root.resolve()}")
    log("next: python -m ai.pipeline train taxonomy-class --class excessive_spark")
    return 0
#!/usr/bin/env python3
"""Build train/val/test manifests for 20-class taxonomy ViViT from exported LS labels + catalog."""

from __future__ import annotations

import argparse
import json
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from taxonomy_vivit_labels import DEFAULT_NUM_FRAMES, LABEL2ID  # noqa: E402

CATALOG = REPO_ROOT / "data" / "curated" / "catalog" / "events.jsonl"
LABELS = REPO_ROOT / "data" / "curated" / "taxonomy" / "labels.jsonl"
OUT_DIR = REPO_ROOT / "data" / "curated" / "taxonomy" / "vivit"


def catalog_by_id() -> dict[str, dict]:
    out: dict[str, dict] = {}
    for line in CATALOG.read_text(encoding="utf-8").splitlines():
        if line.strip():
            r = json.loads(line)
            out[r["event_id"]] = r
    return out


def pick_clip_path(rec: dict) -> str | None:
    for key in ("right_mp4", "left_mp4"):
        p = rec.get(key)
        if p and Path(REPO_ROOT / p.replace("\\", "/")).is_file():
            return p
    return None


def split_by_date(rows: list[dict], val_ratio: float, test_ratio: float, seed: int) -> tuple[list, list, list]:
    by_date: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        by_date[r.get("event_date") or "unknown"].append(r)
    dates = sorted(by_date.keys())
    rng = random.Random(seed)
    rng.shuffle(dates)
    n = len(dates)
    n_test = max(1, int(n * test_ratio)) if n > 2 else 0
    n_val = max(1, int(n * val_ratio)) if n > 2 else 0
    test_dates = set(dates[:n_test])
    val_dates = set(dates[n_test : n_test + n_val])
    train, val, test = [], [], []
    for d, items in by_date.items():
        if d in test_dates:
            test.extend(items)
        elif d in val_dates:
            val.extend(items)
        else:
            train.extend(items)
    return train, val, test


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--labels", type=Path, default=LABELS)
    p.add_argument("--val-ratio", type=float, default=0.15)
    p.add_argument("--test-ratio", type=float, default=0.15)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--num-frames", type=int, default=DEFAULT_NUM_FRAMES)
    args = p.parse_args()

    if not args.labels.is_file():
        print(f"error: {args.labels} — export Label Studio first")
        return 1

    cat = catalog_by_id()
    merged: list[dict] = []
    skipped = 0
    for line in args.labels.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        lab = json.loads(line)
        eid = lab.get("event_id")
        if eid not in cat:
            skipped += 1
            continue
        c = cat[eid]
        clip = pick_clip_path(c)
        if not clip:
            skipped += 1
            continue
        label_name = lab["label"]
        if label_name not in LABEL2ID:
            skipped += 1
            continue
        merged.append(
            {
                "event_id": eid,
                "label": label_name,
                "label_id": LABEL2ID[label_name],
                "video": clip,
                "event_date": c.get("event_date"),
                "context_label": c.get("context_label"),
                "num_frames": args.num_frames,
            }
        )

    train, val, test = split_by_date(merged, args.val_ratio, args.test_ratio, args.seed)
    write_jsonl(OUT_DIR / "train.jsonl", train)
    write_jsonl(OUT_DIR / "val.jsonl", val)
    write_jsonl(OUT_DIR / "test.jsonl", test)
    print(f"manifest: train={len(train)} val={len(val)} test={len(test)} skipped={skipped}")
    print(Counter(r["label"] for r in train))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
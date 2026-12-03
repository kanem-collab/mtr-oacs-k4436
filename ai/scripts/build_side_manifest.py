#!/usr/bin/env python3
"""Build left/right camera manifests from events.jsonl."""

from __future__ import annotations

import argparse
import json
import random
import sys
from collections import Counter
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
CATALOG = REPO_ROOT / "data" / "curated" / "catalog" / "events.jsonl"
OUT_DIR = REPO_ROOT / "data" / "curated" / "side"
sys.path.insert(0, str(Path(__file__).resolve().parent))

from vivit_side import companion_jpg_for_video  # noqa: E402


def log(msg: str) -> None:
    print(msg, flush=True)


def attach_frame_jpg(row: dict) -> dict | None:
    video = REPO_ROOT / row["video"]
    jpg = companion_jpg_for_video(video)
    if jpg is None:
        return None
    return {**row, "frame_jpg": str(jpg.relative_to(REPO_ROOT))}


def collect_rows(max_per_side: int | None, seed: int) -> list[dict]:
    rng = random.Random(seed)
    by_side: dict[str, list[dict]] = {"left": [], "right": []}
    records = [
        json.loads(line)
        for line in CATALOG.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    for rec in records:
        assets = rec.get("assets") or {}
        for side, key in (("left", "left_mp4"), ("right", "right_mp4")):
            rel = rec.get(key)
            if not rel:
                continue
            asset = assets.get(key, {})
            if not asset.get("exists") or asset.get("is_zero_byte"):
                continue
            video = REPO_ROOT / rel
            row = {
                "event_id": rec["event_id"],
                "video": str(video.relative_to(REPO_ROOT)),
                "side": side,
                "context_label": rec.get("context_label"),
            }
            enriched = attach_frame_jpg(row)
            if enriched is None:
                continue
            by_side[side].append(enriched)

    rows: list[dict] = []
    for side in ("left", "right"):
        items = by_side[side]
        rng.shuffle(items)
        if max_per_side is not None:
            items = items[:max_per_side]
        rows.extend(items)
    rng.shuffle(rows)
    return rows


def split_rows(rows: list[dict], val_ratio: float, seed: int) -> tuple[list[dict], list[dict]]:
    rng = random.Random(seed)
    by_side = {"left": [], "right": []}
    for row in rows:
        by_side[row["side"]].append(row)
    train, val = [], []
    for side in ("left", "right"):
        items = by_side[side]
        rng.shuffle(items)
        n_val = max(1, int(round(len(items) * val_ratio)))
        val.extend(items[:n_val])
        train.extend(items[n_val:])
    rng.shuffle(train)
    rng.shuffle(val)
    return train, val


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--val-ratio", type=float, default=0.15)
    p.add_argument("--max-per-side", type=int, default=None, help="Cap samples per side (debug).")
    p.add_argument("--seed", type=int, default=42)
    args = p.parse_args()

    rows = collect_rows(args.max_per_side, args.seed)
    train, val = split_rows(rows, args.val_ratio, args.seed)
    write_jsonl(OUT_DIR / "train.jsonl", train)
    write_jsonl(OUT_DIR / "val.jsonl", val)
    manifest = {
        "train": len(train),
        "val": len(val),
        "counts": dict(Counter(r["side"] for r in train + val)),
        "image_source": "companion_jpg",
    }
    (OUT_DIR / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    log(f"[side-manifest] train={len(train)} val={len(val)} -> {OUT_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

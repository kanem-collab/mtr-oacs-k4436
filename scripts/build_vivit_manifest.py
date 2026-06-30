#!/usr/bin/env python3
"""Build train/val/test manifests for ViViT clip classification from events.jsonl."""

from __future__ import annotations

import argparse
import json
import random
import sys
import time
from collections import Counter
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
CATALOG = REPO_ROOT / "data" / "curated" / "catalog" / "events.jsonl"
OUT_DIR = REPO_ROOT / "data" / "curated" / "vivit"

from vivit_labels import CONTEXT_TO_DEMO, DEMO_CLASSES, DEFAULT_NUM_FRAMES, LABEL2ID  # noqa: E402
from vivit_video import probe_video, validate_video_frames  # noqa: E402


def pick_clip(record: dict) -> Path | None:
    right = record.get("right_mp4")
    left = record.get("left_mp4")
    assets = record.get("assets") or {}
    if right and assets.get("right_mp4", {}).get("exists") and not assets.get("right_mp4", {}).get("is_zero_byte"):
        return REPO_ROOT / right
    if left and assets.get("left_mp4", {}).get("exists") and not assets.get("left_mp4", {}).get("is_zero_byte"):
        return REPO_ROOT / left
    return None


def log(msg: str) -> None:
    print(msg, flush=True)


def split_three_way(
    group: list[dict],
    val_ratio: float,
    test_ratio: float,
    rng: random.Random,
) -> tuple[list[dict], list[dict], list[dict]]:
    """Stratified split: test first, then val, remainder train."""
    items = list(group)
    rng.shuffle(items)
    n = len(items)
    if n == 0:
        return [], [], []
    if n == 1:
        return items, [], []
    if n == 2:
        return [items[0]], [], [items[1]]

    n_test = max(1, int(round(n * test_ratio)))
    n_val = max(1, int(round(n * val_ratio)))
    if n_test + n_val >= n:
        n_test = max(1, n // 5)
        n_val = max(1, n // 5)
    if n_test + n_val >= n:
        n_val = max(1, n - n_test - 1)

    test = items[:n_test]
    val = items[n_test : n_test + n_val]
    train = items[n_test + n_val :]
    if not train:
        train = [val.pop()]
    return train, val, test


def write_jsonl(path: Path, rows: list[dict]) -> None:
    with path.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--val-ratio", type=float, default=0.15, help="Validation fraction per class.")
    p.add_argument("--test-ratio", type=float, default=0.15, help="Held-out test fraction per class.")
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--trim-start", type=float, default=1.0, help="Seconds to skip at clip start.")
    p.add_argument("--trim-end", type=float, default=1.0, help="Seconds to skip at clip end.")
    p.add_argument("--num-frames", type=int, default=DEFAULT_NUM_FRAMES)
    p.add_argument(
        "--progress-every",
        type=int,
        default=25,
        help="Print a progress line every N catalog rows scanned (default: 25).",
    )
    args = p.parse_args()

    if args.val_ratio + args.test_ratio >= 1.0:
        log("error: val_ratio + test_ratio must be < 1.0")
        return 2

    log(f"[vivit-manifest] loading catalog {CATALOG}")
    catalog_lines = [ln for ln in CATALOG.read_text(encoding="utf-8").splitlines() if ln.strip()]
    total = len(catalog_lines)
    train_ratio = 1.0 - args.val_ratio - args.test_ratio
    log(
        f"[vivit-manifest] {total} events | split ~{train_ratio:.0%}/{args.val_ratio:.0%}/{args.test_ratio:.0%} "
        f"(train/val/test) | trim={args.trim_start}s..{args.trim_end}s"
    )
    log("[vivit-manifest] scanning + decoding (this takes a few minutes)...")

    rows: list[dict] = []
    skipped = Counter()
    t0 = time.time()

    for i, line in enumerate(catalog_lines, start=1):
        rec = json.loads(line)
        event_id = rec.get("event_id", "?")

        if not rec.get("media_complete"):
            skipped["incomplete"] += 1
        elif rec.get("context_label") not in CONTEXT_TO_DEMO:
            skipped["unknown_context"] += 1
        else:
            clip = pick_clip(rec)
            if clip is None or not clip.exists():
                skipped["no_clip"] += 1
            else:
                meta = probe_video(clip)
                if meta is None:
                    skipped["bad_video"] += 1
                    log(f"[vivit-manifest]   skip {event_id}: ffprobe failed")
                elif not validate_video_frames(
                    clip, args.num_frames, args.trim_start, args.trim_end
                ):
                    skipped["decode_failed"] += 1
                    log(f"[vivit-manifest]   skip {event_id}: decode failed ({clip.name})")
                else:
                    fps, frames = meta
                    duration = frames / fps
                    trimmed = duration - args.trim_start - args.trim_end
                    if trimmed < 0.5:
                        skipped["too_short_after_trim"] += 1
                    else:
                        ctx = rec["context_label"]
                        demo_label = CONTEXT_TO_DEMO[ctx]
                        rows.append(
                            {
                                "event_id": event_id,
                                "video": str(clip.relative_to(REPO_ROOT)).replace("\\", "/"),
                                "context_label": ctx,
                                "label": demo_label,
                                "label_id": LABEL2ID[demo_label],
                                "duration_s": round(duration, 3),
                                "trimmed_s": round(trimmed, 3),
                                "fps": round(fps, 3),
                                "frames": frames,
                            }
                        )

        if args.progress_every > 0 and (i % args.progress_every == 0 or i == total):
            elapsed = time.time() - t0
            rate = i / elapsed if elapsed > 0 else 0.0
            eta = (total - i) / rate if rate > 0 else 0.0
            log(
                f"[vivit-manifest] {i}/{total} ({100 * i / total:.1f}%) "
                f"ok={len(rows)} skipped={sum(skipped.values())} "
                f"elapsed={elapsed:.0f}s eta={eta:.0f}s last={event_id}"
            )

    log("[vivit-manifest] splitting train/val/test (stratified per class)...")
    rng = random.Random(args.seed)
    by_label: dict[str, list[dict]] = {c: [] for c in DEMO_CLASSES}
    for row in rows:
        by_label[row["label"]].append(row)

    train: list[dict] = []
    val: list[dict] = []
    test: list[dict] = []
    for label, group in by_label.items():
        tr, va, te = split_three_way(group, args.val_ratio, args.test_ratio, rng)
        train.extend(tr)
        val.extend(va)
        test.extend(te)
        log(f"[vivit-manifest]   {label}: train={len(tr)} val={len(va)} test={len(te)}")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    manifest = {
        "classes": DEMO_CLASSES,
        "label2id": LABEL2ID,
        "split_seed": args.seed,
        "train_ratio": round(train_ratio, 4),
        "val_ratio": args.val_ratio,
        "test_ratio": args.test_ratio,
        "trim_start_s": args.trim_start,
        "trim_end_s": args.trim_end,
        "num_frames": args.num_frames,
        "train_count": len(train),
        "val_count": len(val),
        "test_count": len(test),
        "skipped": dict(skipped),
    }
    (OUT_DIR / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    write_jsonl(OUT_DIR / "train.jsonl", train)
    write_jsonl(OUT_DIR / "val.jsonl", val)
    write_jsonl(OUT_DIR / "test.jsonl", test)

    log(f"[vivit-manifest] done in {time.time() - t0:.1f}s")
    log(f"train={len(train)} val={len(val)} test={len(test)} skipped={dict(skipped)}")
    log(f"wrote {OUT_DIR / 'train.jsonl'}")
    log(f"wrote {OUT_DIR / 'val.jsonl'}")
    log(f"wrote {OUT_DIR / 'test.jsonl'}  ← held out, do not use during training")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

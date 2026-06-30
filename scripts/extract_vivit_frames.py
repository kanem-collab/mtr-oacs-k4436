#!/usr/bin/env python3
"""Pre-extract side-cropped ViViT frame tensors to disk (one .npz per clip)."""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
VIVIT_DIR = REPO_ROOT / "data" / "curated" / "vivit"
sys.path.insert(0, str(Path(__file__).resolve().parent))

from vivit_frame_cache import (  # noqa: E402
    DEFAULT_CACHE_DIR,
    cache_npz_path,
    extract_clip_to_cache,
    resolve_side_for_video,
    write_cache_meta,
)
from vivit_labels import DEFAULT_NUM_FRAMES  # noqa: E402


def log(msg: str) -> None:
    print(msg, flush=True)


def load_rows(paths: list[Path]) -> list[dict]:
    rows: list[dict] = []
    seen: set[str] = set()
    for path in paths:
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            if row["event_id"] in seen:
                continue
            seen.add(row["event_id"])
            rows.append(row)
    return rows


def _worker(task: tuple) -> dict:
    (
        row,
        repo_root_str,
        cache_dir_str,
        num_frames,
        trim_start_s,
        trim_end_s,
        auto_crop_side,
        crop_side,
        side_source,
        skip_existing,
    ) = task
    event_id = row["event_id"]
    cache_dir = Path(cache_dir_str)
    out = cache_npz_path(cache_dir, event_id)
    if skip_existing and out.exists():
        return {"status": "skip", "event_id": event_id}

    try:
        extract_clip_to_cache(
            row,
            Path(repo_root_str),
            cache_dir,
            num_frames=num_frames,
            trim_start_s=trim_start_s,
            trim_end_s=trim_end_s,
            auto_crop_side=auto_crop_side,
            crop_side=crop_side,
            side_source=side_source,
        )
        return {"status": "ok", "event_id": event_id}
    except Exception as exc:  # noqa: BLE001
        return {"status": "error", "event_id": event_id, "error": str(exc)}


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--train-jsonl", type=Path, default=VIVIT_DIR / "train.jsonl")
    p.add_argument("--val-jsonl", type=Path, default=VIVIT_DIR / "val.jsonl")
    p.add_argument("--cache-dir", type=Path, default=DEFAULT_CACHE_DIR)
    p.add_argument("--num-frames", type=int, default=DEFAULT_NUM_FRAMES)
    p.add_argument("--trim-start", type=float, default=1.0)
    p.add_argument("--trim-end", type=float, default=1.0)
    p.add_argument("--auto-crop-side", action="store_true", default=True)
    p.add_argument("--no-auto-crop-side", action="store_true")
    p.add_argument(
        "--side-model-dir",
        type=Path,
        default=REPO_ROOT / "models" / "vivit-side-v1",
    )
    p.add_argument("--skip-existing", action="store_true", default=True)
    p.add_argument("--progress-every", type=int, default=50)
    p.add_argument(
        "--workers",
        type=int,
        default=os.cpu_count() or 4,
        help="Parallel ffmpeg extract workers (default: all CPU cores).",
    )
    args = p.parse_args()

    auto_crop = args.auto_crop_side and not args.no_auto_crop_side
    rows = load_rows([args.train_jsonl, args.val_jsonl])
    if not rows:
        log("error: no manifest rows found")
        return 2

    side_model, side_device = None, None
    if auto_crop:
        from vivit_side import load_side_model

        side_model, _meta, side_device = load_side_model(args.side_model_dir)
        log(f"[vivit-cache] side model loaded from {args.side_model_dir}")

    log(
        f"[vivit-cache] clips={len(rows)} cache={args.cache_dir} "
        f"auto_crop={auto_crop} frames={args.num_frames} workers={args.workers}"
    )

    side_by_event: dict[str, tuple[str | None, str]] = {}
    if auto_crop:
        log(f"[vivit-cache] resolving camera side for {len(rows)} clips...")
        t_side = time.time()
        for row in rows:
            video_path = REPO_ROOT / row["video"]
            side_by_event[row["event_id"]] = resolve_side_for_video(
                video_path,
                side_model=side_model,
                side_device=side_device,
            )
        log(f"[vivit-cache] side resolution done in {time.time() - t_side:.1f}s")

    tasks: list[tuple] = []
    for row in rows:
        crop_side, side_source = side_by_event.get(row["event_id"], (None, "none"))
        tasks.append(
            (
                row,
                str(REPO_ROOT),
                str(args.cache_dir),
                args.num_frames,
                args.trim_start,
                args.trim_end,
                auto_crop,
                crop_side,
                side_source,
                args.skip_existing,
            )
        )

    done = 0
    skipped = 0
    errors: list[dict] = []
    t0 = time.time()
    total = len(tasks)

    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        futures = {pool.submit(_worker, task): task[0]["event_id"] for task in tasks}
        for i, fut in enumerate(as_completed(futures), start=1):
            result = fut.result()
            status = result["status"]
            if status == "ok":
                done += 1
            elif status == "skip":
                skipped += 1
            else:
                errors.append({"event_id": result["event_id"], "error": result.get("error", "?")})
                if len(errors) <= 5:
                    log(f"[vivit-cache]   error {result['event_id']}: {result.get('error', '?')}")

            if args.progress_every > 0 and (i % args.progress_every == 0 or i == total):
                elapsed = time.time() - t0
                rate = i / elapsed if elapsed > 0 else 0.0
                eta = (total - i) / rate if rate > 0 else 0.0
                log(
                    f"[vivit-cache] {i}/{total} extracted={done} skipped={skipped} "
                    f"errors={len(errors)} {rate:.1f} clips/s elapsed={elapsed:.0f}s eta={eta:.0f}s"
                )

    write_cache_meta(
        args.cache_dir,
        {
            "auto_crop_side": auto_crop,
            "side_model_dir": str(args.side_model_dir) if auto_crop else None,
            "num_frames": args.num_frames,
            "trim_start_s": args.trim_start,
            "trim_end_s": args.trim_end,
            "workers": args.workers,
            "total_clips": len(rows),
            "extracted": done,
            "skipped": skipped,
            "errors": errors,
        },
    )
    elapsed = time.time() - t0
    log(
        f"[vivit-cache] finished extracted={done} skipped={skipped} errors={len(errors)} "
        f"in {elapsed:.0f}s ({total / max(elapsed, 0.001):.1f} clips/s)"
    )
    return 1 if errors and done == 0 else 0


if __name__ == "__main__":
    raise SystemExit(main())

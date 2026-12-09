#!/usr/bin/env python3
"""Run four MiniCPM-V passes per event (spark + 3 OHL structure) → vlm_oacs_passes.jsonl.

Spark pass uses ARC: prompt + reconcile; structure passes use DETECT: prompts.
Merge-append JSONL; safe to resume.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "ai" / "scripts"))

from arc_vlm import (  # noqa: E402
    DEFAULT_MODEL,
    analyze_frames,
    load_model,
    resolve_playable_video,
)
from vlm_oacs_passes import (  # noqa: E402
    MODEL_VERSION,
    OACS_PASS_ORDER,
    PASS_ID_TO_LABEL,
    PASS_ID_TO_PROMPT,
    PASS_SPARK,
    parse_pass_answer,
)

DEFAULT_CATALOG = REPO_ROOT / "data" / "curated" / "catalog" / "events.jsonl"
DEFAULT_OUT = REPO_ROOT / "data" / "curated" / "labels" / "vlm_oacs_passes.jsonl"


def log(msg: str) -> None:
    print(msg, flush=True)


def resolve_media_path(rel: str | None) -> Path | None:
    if not rel:
        return None
    rel = rel.replace("\\", "/")
    p = REPO_ROOT / rel
    return p if p.is_file() else None


def pick_camera(row: dict, *, camera_side: str = "prefer-right") -> tuple[Path | None, str | None]:
    """Resolve video for one catalog row.

    camera_side: prefer-right | prefer-left | right | left
    For right/left, only that side's file counts (no fallback).
    """
    if camera_side in ("right", "left"):
        path = resolve_media_path(row.get(f"{camera_side}_mp4"))
        return (path, camera_side) if path else (None, camera_side)
    order = ("left", "right") if camera_side == "prefer-left" else ("right", "left")
    for side in order:
        path = resolve_media_path(row.get(f"{side}_mp4"))
        if path:
            return path, side
    return None, None


def load_done_keys(path: Path) -> set[tuple[str, str, str]]:
    done: set[tuple[str, str, str]] = set()
    if not path.is_file():
        return done
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            rec = json.loads(line)
            side = str(rec.get("camera_side") or "right")
            done.add((str(rec["event_id"]), str(rec["pass_id"]), side))
        except (json.JSONDecodeError, KeyError):
            continue
    return done


def append_record(path: Path, rec: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--catalog", type=Path, default=DEFAULT_CATALOG)
    p.add_argument("--out", type=Path, default=DEFAULT_OUT)
    p.add_argument("--model", default=DEFAULT_MODEL)
    p.add_argument("--num-frames", type=int, default=48)
    p.add_argument("--max-new-tokens", type=int, default=384)
    p.add_argument("--min-confidence", type=int, default=0, help="Record only; enqueue filters later.")
    p.add_argument("--limit", type=int, default=0, help="Max events (0 = all with video).")
    p.add_argument("--passes", nargs="*", default=OACS_PASS_ORDER)
    args = p.parse_args()

    if not args.catalog.is_file():
        log(f"error: missing catalog {args.catalog}")
        return 1

    events: list[dict] = []
    for line in args.catalog.read_text(encoding="utf-8").splitlines():
        if line.strip():
            events.append(json.loads(line))
    if args.limit > 0:
        events = events[: args.limit]

    done = load_done_keys(args.out)
    log(f"[oacs_pass_batch] catalog events={len(events)} already_done={len(done)}")

    log(f"[oacs_pass_batch] loading {args.model} ...")
    t0 = time.time()
    model, processor = load_model(args.model)
    log(f"[oacs_pass_batch] model ready in {time.time() - t0:.1f}s")

    n_written = 0
    for i, row in enumerate(events, start=1):
        eid = str(row["event_id"])
        video_path, side = pick_camera(row)
        if not video_path:
            log(f"PROGRESS {i}/{len(events)} {eid} skip=no_video")
            continue
        playable = resolve_playable_video(video_path)

        for pass_id in args.passes:
            if (eid, pass_id) in done:
                continue
            prompt = PASS_ID_TO_PROMPT[pass_id]
            is_spark = pass_id == PASS_SPARK
            try:
                text = analyze_frames(
                    model,
                    processor,
                    playable,
                    num_frames=args.num_frames,
                    max_slice_nums=1,
                    detail="fast",
                    max_new_tokens=args.max_new_tokens,
                    prompt=prompt,
                    reconcile_arc=is_spark,
                )
                parsed = parse_pass_answer(text, is_spark_pass=is_spark)
                detected = parsed.get("detected")
                rec = {
                    "event_id": eid,
                    "pass_id": pass_id,
                    "label": PASS_ID_TO_LABEL[pass_id],
                    "detected": detected,
                    "confidence": parsed.get("confidence"),
                    "when": parsed.get("when"),
                    "peak_time_s": parsed.get("peak_time_s"),
                    "evidence": parsed.get("evidence"),
                    "camera_side": side,
                    "source_mp4": video_path.relative_to(REPO_ROOT).as_posix(),
                    "model_version": MODEL_VERSION,
                    "analyzed_at": datetime.now(timezone.utc).isoformat(),
                }
                append_record(args.out, rec)
                done.add((eid, pass_id))
                n_written += 1
                log(
                    f"PROGRESS {i}/{len(events)} {eid} {pass_id} "
                    f"detect={detected} conf={rec.get('confidence')}"
                )
            except Exception as exc:  # noqa: BLE001
                log(f"PROGRESS {i}/{len(events)} {eid} {pass_id} error={exc}")

    log(f"DONE written={n_written} -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
#!/usr/bin/env python3
"""Persistent MiniCPM-V arc-detection worker.

Loads the model once and then serves analysis requests over stdin/stdout as JSON
lines. Each request analyzes exactly ONE clip — run left and right as separate
requests if you need both cameras.

Protocol (one JSON object per line):
    stdin :  {"id": 1, "event_id": "501673", "side": "right",
              "video": "/abs/path/501673_right.mp4"}
    stdout:  {"event": "ready"}                            # once, after model load
             {"id": 1, "event_id": "501673", "side": "right", "arc": true, ...}
             {"id": 1, "event_id": "501673", "error": "..."}   # on failure

Run with the isolated env created by scripts/setup_arc_vlm.sh:
    .venv-arc-vlm/bin/python scripts/arc_vlm_server.py
"""

from __future__ import annotations

import argparse
import json
import sys
import traceback
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from arc_vlm import (  # noqa: E402
    DEFAULT_MODEL,
    MODEL_VERSION,
    analyze_frames,
    brightness_isolation_signal,
    load_model,
    parse_arc_result,
)


def emit(obj: dict) -> None:
    sys.stdout.write(json.dumps(obj) + "\n")
    sys.stdout.flush()


def make_clip_record(event_id: str, side: str | None, parsed: dict, signal: dict) -> dict:
    arc = parsed.get("arc")
    conf = parsed.get("confidence")
    review = None
    if arc is True:
        if signal.get("strong_isolated_peak"):
            review = "strong_positive"
        else:
            review = "weak_positive"
            arc = False
    elif arc is False:
        review = "negative"
    return {
        "event_id": event_id,
        "side": side,
        "arc": arc,
        "label": "Arc" if arc else ("No Arc" if arc is False else "Not analyzed"),
        "confidence": (conf / 100.0) if isinstance(conf, int) else None,
        "when": parsed.get("when"),
        "evidence": parsed.get("evidence"),
        "model_version": MODEL_VERSION,
        "analyzed_at": datetime.now(timezone.utc).isoformat(),
        "signal": signal,
        "review": review,
    }


def infer_side(video: Path, side: str | None) -> str | None:
    if side in ("left", "right"):
        return side
    name = video.name.lower()
    if "_left" in name:
        return "left"
    if "_right" in name:
        return "right"
    return side


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--model", default=DEFAULT_MODEL)
    p.add_argument("--num-frames", type=int, default=72)
    p.add_argument("--max-slice-nums", type=int, default=1)
    p.add_argument("--detail", choices=["fast", "fine"], default="fast")
    p.add_argument("--max-new-tokens", type=int, default=512)
    args = p.parse_args()

    print(f"[arc_vlm_server] loading {args.model} ...", file=sys.stderr, flush=True)
    try:
        model, processor = load_model(args.model)
    except Exception as exc:  # noqa: BLE001
        emit({"event": "error", "error": str(exc)})
        traceback.print_exc()
        return 1
    print("[arc_vlm_server] model ready", file=sys.stderr, flush=True)
    emit({"event": "ready"})

    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            continue
        if req.get("event") == "shutdown":
            break
        req_id = req.get("id")
        event_id = str(req.get("event_id", ""))
        video = req.get("video")
        try:
            if not video:
                raise ValueError("video path required")
            vp = Path(video)
            if not vp.exists():
                raise FileNotFoundError(str(video))
            side = infer_side(vp, req.get("side"))
            text = analyze_frames(
                model,
                processor,
                vp,
                num_frames=args.num_frames,
                max_slice_nums=args.max_slice_nums,
                detail=args.detail,
                max_new_tokens=args.max_new_tokens,
            )
            rec = make_clip_record(
                event_id,
                side,
                parse_arc_result(text),
                brightness_isolation_signal(vp),
            )
            rec["id"] = req_id
            emit(rec)
        except Exception as exc:  # noqa: BLE001 - keep worker alive on per-clip errors
            emit({"id": req_id, "event_id": event_id, "error": str(exc)})
            traceback.print_exc()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Batch-run the MiniCPM-V arc detector over many OPMS clips.

The OACS server calls this to populate model predictions for the Alarm Queue.
It loads the VLM once, then analyzes each clip listed in a manifest and writes
one structured prediction per event to a JSONL file (merged with any existing
predictions so re-running on a subset never wipes the others).

Manifest format (JSON):
    [{"event_id": "501673", "video": "/abs/path/501673_right.mp4"}, ...]

Output record (one JSON line per event):
    {"event_id", "arc", "label", "confidence", "when", "evidence",
     "model_version", "analyzed_at"}

Progress is printed to stdout as `PROGRESS <done>/<total> <event_id>` lines so
the caller can show a progress bar; a final `DONE <count>` line is emitted.

Run with the isolated env created by scripts/setup_arc_vlm.sh:
    .venv-arc-vlm/bin/python scripts/arc_vlm_batch.py \
        --manifest manifest.json --out data/curated/labels/vlm_predictions.jsonl
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from arc_vlm import DEFAULT_MODEL, analyze_frames, load_model, parse_arc_result  # noqa: E402

MODEL_VERSION = "minicpm-v-4.6-arc-v1"


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--manifest", type=Path, required=True,
                   help="JSON file: list of {event_id, video} entries to analyze.")
    p.add_argument("--out", type=Path, required=True,
                   help="JSONL file to write/merge predictions into.")
    p.add_argument("--model", default=DEFAULT_MODEL)
    p.add_argument("--num-frames", type=int, default=72)
    p.add_argument("--max-slice-nums", type=int, default=1)
    p.add_argument("--detail", choices=["fast", "fine"], default="fast")
    p.add_argument("--max-new-tokens", type=int, default=512)
    return p.parse_args()


def load_existing(out_path: Path) -> dict[str, dict]:
    preds: dict[str, dict] = {}
    if not out_path.exists():
        return preds
    for line in out_path.read_text().splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            rec = json.loads(line)
            preds[str(rec["event_id"])] = rec
        except (json.JSONDecodeError, KeyError):
            continue
    return preds


def write_all(out_path: Path, preds: dict[str, dict]) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    lines = [json.dumps(preds[k]) for k in preds]
    out_path.write_text("\n".join(lines) + ("\n" if lines else ""))


def make_record(event_id: str, parsed: dict) -> dict:
    arc = parsed.get("arc")
    conf = parsed.get("confidence")
    return {
        "event_id": event_id,
        "arc": arc,
        "label": "Arc" if arc else ("No Arc" if arc is False else "Not analyzed"),
        "confidence": (conf / 100.0) if isinstance(conf, int) else None,
        "when": parsed.get("when"),
        "evidence": parsed.get("evidence"),
        "model_version": MODEL_VERSION,
        "analyzed_at": datetime.now(timezone.utc).isoformat(),
    }


def main() -> int:
    args = parse_args()
    entries = json.loads(args.manifest.read_text())
    total = len(entries)
    print(f"[arc_vlm_batch] {total} clip(s) to analyze", flush=True)

    preds = load_existing(args.out)

    print(f"[arc_vlm_batch] loading {args.model} ...", flush=True)
    t0 = time.time()
    model, processor = load_model(args.model)
    print(f"[arc_vlm_batch] model ready in {time.time() - t0:.1f}s", flush=True)

    for i, entry in enumerate(entries, start=1):
        event_id = str(entry["event_id"])
        video = Path(entry["video"])
        try:
            if not video.exists():
                raise FileNotFoundError(str(video))
            text = analyze_frames(
                model,
                processor,
                video,
                num_frames=args.num_frames,
                max_slice_nums=args.max_slice_nums,
                detail=args.detail,
                max_new_tokens=args.max_new_tokens,
            )
            parsed = parse_arc_result(text)
            preds[event_id] = make_record(event_id, parsed)
            arc = preds[event_id]["arc"]
            print(f"PROGRESS {i}/{total} {event_id} arc={arc}", flush=True)
        except Exception as exc:  # noqa: BLE001 - keep batch resilient
            print(f"PROGRESS {i}/{total} {event_id} error={exc}", flush=True)
        # persist incrementally so partial progress survives interruption
        write_all(args.out, preds)

    print(f"DONE {total}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

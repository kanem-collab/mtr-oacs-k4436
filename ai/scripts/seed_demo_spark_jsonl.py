#!/usr/bin/env python3
"""Run spark dual-head on the five demo alarm-queue events and append spark_predictions.jsonl."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import torch

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "ai" / "scripts"))

from spark_detect_server import (  # noqa: E402
    analyze_event,
    default_weights_path,
    load_model,
    resolve_device,
)

DEMO_IDS = ["487333", "488094", "483376", "486857", "485688"]
TAXONOMY = REPO_ROOT / "data" / "curated" / "clips" / "taxonomy_label"
CATALOG = REPO_ROOT / "data" / "curated" / "catalog" / "events.jsonl"
OUT = REPO_ROOT / "data" / "curated" / "labels" / "spark_predictions.jsonl"


def catalog_videos(event_id: str) -> dict[str, str]:
    for line in CATALOG.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        rec = json.loads(line)
        if str(rec.get("event_id")) != event_id:
            continue
        out: dict[str, str] = {}
        for side in ("left", "right"):
            rel = rec.get(f"{side}_mp4")
            if not rel:
                continue
            abs_p = REPO_ROOT / rel
            if abs_p.is_file() and abs_p.stat().st_size > 0:
                out[side] = str(abs_p)
        return out
    return {}


def taxonomy_fallback(event_id: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for side in ("left", "right"):
        p = TAXONOMY / f"{event_id}_{side}.mp4"
        if p.is_file():
            out[side] = str(p)
    return out


def main() -> int:
    _, dev = resolve_device("0")
    model = load_model(default_weights_path(None), dev)
    lines_out: list[str] = []
    for eid in DEMO_IDS:
        videos = catalog_videos(eid) or taxonomy_fallback(eid)
        if not videos:
            print(f"[skip] {eid}: no mp4", flush=True)
            continue
        print(f"[spark] {eid} {list(videos)}", flush=True)
        result = analyze_event(eid, videos, model)
        result["event_id"] = eid
        lines_out.append(json.dumps(result))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("a", encoding="utf-8") as fh:
        for line in lines_out:
            fh.write(line + "\n")
    print(f"wrote {len(lines_out)} row(s) to {OUT.relative_to(REPO_ROOT)} — restart API or POST /api/admin/reload-ai-jsonl")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
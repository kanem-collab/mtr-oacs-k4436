#!/usr/bin/env python3
"""Batch-run spark dual-head detection over catalog clips.

Mirrors ``arc_vlm_batch.py``: merge-friendly JSONL, ``PROGRESS`` lines for callers,
and a final ``DONE`` line. Loads the dual-head model once, then calls the same
``analyze_event`` implementation as the resident ``spark_detect_server.py`` worker.

Typical use::

    python ai/scripts/spark_predict_batch.py \\
        --catalog data/curated/catalog/events.jsonl \\
        --out data/curated/labels/spark_predictions.jsonl
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from ai.pipeline.train.spark_dualhead import load_model  # noqa: E402
from spark_detect_server import (  # noqa: E402
    DEFAULT_CONF,
    analyze_event,
    default_weights_path,
    resolve_device,
)

DEFAULT_CATALOG = REPO_ROOT / "data" / "curated" / "catalog" / "events.jsonl"
DEFAULT_OUT = REPO_ROOT / "data" / "curated" / "labels" / "spark_predictions.jsonl"


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--catalog", type=Path, default=DEFAULT_CATALOG, help="events.jsonl catalog.")
    p.add_argument("--out", type=Path, default=DEFAULT_OUT, help="JSONL predictions file (merged).")
    p.add_argument("--weights", type=Path, default=None)
    p.add_argument("--conf", type=float, default=DEFAULT_CONF)
    p.add_argument("--device", default="0")
    p.add_argument("--annotated-root", type=Path, default=None, help="Override spark_frames root.")
    p.add_argument("--limit", type=int, default=0, help="Max events (0 = all playable).")
    return p.parse_args()


def load_existing(out_path: Path) -> dict[str, dict]:
    preds: dict[str, dict] = {}
    if not out_path.is_file():
        return preds
    for line in out_path.read_text(encoding="utf-8").splitlines():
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
    keys = sorted(preds.keys())
    lines = [json.dumps(preds[k]) for k in keys]
    out_path.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")


def resolve_playable_mp4(rec: dict, side: str) -> str | None:
    key = f"{side}_mp4"
    rel = rec.get(key)
    if not rel:
        return None
    assets = rec.get("assets") or {}
    asset = assets.get(key) or {}
    if asset.get("is_zero_byte") or asset.get("exists") is False:
        return None
    path = (REPO_ROOT / str(rel).replace("\\", "/")).resolve()
    if not path.is_file():
        return None
    return str(path)


def build_manifest_from_catalog(catalog_jsonl: Path) -> list[dict]:
    """Read ``events.jsonl`` and return playable left/right mp4 paths per event."""
    if not catalog_jsonl.is_file():
        raise FileNotFoundError(str(catalog_jsonl))
    manifest: list[dict] = []
    for line in catalog_jsonl.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        rec = json.loads(line)
        videos: dict[str, str] = {}
        for side in ("left", "right"):
            path = resolve_playable_mp4(rec, side)
            if path:
                videos[side] = path
        if not videos:
            continue
        manifest.append({"event_id": str(rec["event_id"]), "videos": videos})
    return manifest


def main() -> int:
    args = parse_args()
    manifest = build_manifest_from_catalog(args.catalog)
    if args.limit > 0:
        manifest = manifest[: args.limit]
    total = len(manifest)
    print(f"[spark_predict_batch] {total} event(s) with playable video", flush=True)

    preds = load_existing(args.out)
    weights = default_weights_path(args.weights)
    if not weights.is_file():
        print(f"ERROR weights not found: {weights}", flush=True)
        return 1

    print(f"[spark_predict_batch] loading {weights} ...", flush=True)
    t0 = time.time()
    _device_str, dev = resolve_device(args.device)
    model = load_model(weights, dev)
    print(f"[spark_predict_batch] model ready in {time.time() - t0:.1f}s", flush=True)

    annotated_root = args.annotated_root
    for i, entry in enumerate(manifest, start=1):
        event_id = str(entry["event_id"])
        try:
            result = analyze_event(
                event_id,
                entry["videos"],
                model,
                conf=args.conf,
                annotated_root=annotated_root,
            )
            preds[event_id] = result
            detected = result.get("summary", {}).get("detected")
            print(f"PROGRESS {i}/{total} {event_id} detected={detected}", flush=True)
        except Exception as exc:  # noqa: BLE001
            print(f"PROGRESS {i}/{total} {event_id} error={exc}", flush=True)
        write_all(args.out, preds)

    print(f"DONE {total}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
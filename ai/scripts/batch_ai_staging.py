#!/usr/bin/env python3
"""Headless orchestrator for Admin **Batch AI detection** (spark + optional VLM).

Writes the same staging artifacts the Node ``batchAi.ts`` job will produce:
  - ``data/curated/catalog/alarm_queue_staging/<batch_id>.json`` manifest
  - ``data/curated/catalog/alarm_queue_staging/staging/<batch_id>/spark.jsonl`` per-event spark rows

This script **never** sets ``metadata.in_alarm_queue`` on the catalog. An operator
imports staged rows through the demo Admin UI (or a future CLI import).

Equipment (OHL YOLO) is not run in-process here yet — manifest rows record
``equipment_status: "not_run"`` with a short note. Wire a subprocess to
``ohl_detect_server.py`` in a follow-up if overnight CPU budget allows.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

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
from spark_predict_batch import (  # noqa: E402
    build_manifest_from_catalog,
    load_existing,
    resolve_playable_mp4,
)

DEFAULT_CATALOG = REPO_ROOT / "data" / "curated" / "catalog" / "events.jsonl"
DEFAULT_STAGING_DIR = REPO_ROOT / "data" / "curated" / "catalog" / "alarm_queue_staging"
DEFAULT_SPARK_JSONL = REPO_ROOT / "data" / "curated" / "labels" / "spark_predictions.jsonl"
ARC_VLM_BATCH = REPO_ROOT / "ai" / "scripts" / "arc_vlm_batch.py"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def new_batch_id() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def default_selected_for_import(spark_summary: dict | None) -> bool:
    """Default import checkbox: alerts on, non-alerts off (demo queue narrowing)."""
    if not spark_summary:
        return False
    return bool(spark_summary.get("detected"))


def format_ai_label(spark_summary: dict | None) -> str:
    if not spark_summary:
        return "Not analyzed"
    if not spark_summary.get("detected"):
        return "No spark segment"
    tier = spark_summary.get("peak_tier") or "Spark"
    return str(tier)


def append_jsonl(path: Path, record: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


def write_manifest(path: Path, manifest: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


def catalog_row_map(catalog_path: Path) -> dict[str, dict]:
    out: dict[str, dict] = {}
    if not catalog_path.is_file():
        return out
    for line in catalog_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        rec = json.loads(line)
        out[str(rec["event_id"])] = rec
    return out


def pick_vlm_video(rec: dict) -> Path | None:
    for side in ("right", "left"):
        path = resolve_playable_mp4(rec, side)
        if path:
            return Path(path)
    return None


def run_vlm_slice(event_id: str, video: Path, out_jsonl: Path, python_exe: str) -> str:
    """Run one VLM clip via arc_vlm_batch manifest slice; returns status string."""
    if not ARC_VLM_BATCH.is_file():
        return "skipped"
    tmp_manifest = out_jsonl.parent / f"vlm_manifest_{event_id}.json"
    tmp_manifest.write_text(json.dumps([{"event_id": event_id, "video": str(video)}]), encoding="utf-8")
    try:
        proc = subprocess.run(
            [python_exe, str(ARC_VLM_BATCH), "--manifest", str(tmp_manifest), "--out", str(out_jsonl)],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0:
            return "error"
        return "analyzed"
    finally:
        if tmp_manifest.is_file():
            tmp_manifest.unlink()


def run_batch(
    catalog_path: Path,
    staging_dir: Path,
    options: dict[str, Any],
    *,
    weights: Path | None = None,
    conf: float = DEFAULT_CONF,
    device: str = "0",
    python_exe: str | None = None,
) -> dict:
    """Score catalog events and write staging manifest + spark JSONL slice."""
    run_spark = bool(options.get("spark", True))
    run_equipment = bool(options.get("equipment", True))
    run_vlm = bool(options.get("vlm", False))
    reanalyze = bool(options.get("reanalyze", False))

    batch_id = str(options.get("batch_id") or new_batch_id())
    started_at = utc_now()
    manifest_path = staging_dir / f"{batch_id}.json"
    spark_slice = staging_dir / "staging" / batch_id / "spark.jsonl"
    vlm_slice = staging_dir / "staging" / batch_id / "vlm_predictions.jsonl"

    entries = build_manifest_from_catalog(catalog_path)
    existing_spark = load_existing(DEFAULT_SPARK_JSONL) if not reanalyze else {}
    if options.get("only_incomplete") and not reanalyze:
        entries = [e for e in entries if str(e["event_id"]) not in existing_spark]
    catalog_by_id = catalog_row_map(catalog_path)

    batch_doc: dict[str, Any] = {
        "batch_id": batch_id,
        "status": "running",
        "started_at": started_at,
        "finished_at": None,
        "source": "catalog",
        "options": {
            "spark": run_spark,
            "equipment": run_equipment,
            "vlm": run_vlm,
            "reanalyze": reanalyze,
        },
        "total": len(entries),
        "processed": 0,
        "current_event_id": None,
        "error": None,
        "rows": [],
    }
    write_manifest(manifest_path, batch_doc)

    py = python_exe or sys.executable
    model = None
    if run_spark:
        wpath = default_weights_path(weights)
        if not wpath.is_file():
            raise FileNotFoundError(f"spark weights not found: {wpath}")
        _dev_s, dev = resolve_device(device)
        model = load_model(wpath, dev)

    total = len(entries)
    for i, entry in enumerate(entries, start=1):
        event_id = str(entry["event_id"])
        batch_doc["current_event_id"] = event_id
        batch_doc["processed"] = i - 1
        write_manifest(manifest_path, batch_doc)
        print(f"PROGRESS {i}/{total} {event_id}", flush=True)

        row: dict[str, Any] = {
            "event_id": event_id,
            "context_label": catalog_by_id.get(event_id, {}).get("context_label"),
            "selected_for_import": False,
            "spark_status": "skipped",
            "equipment_status": "skipped",
            "vlm_status": "skipped",
            "ai_label": "Not analyzed",
            "spark_summary": None,
            "vlm_label": None,
            "error": None,
        }

        try:
            spark_result: dict | None = None
            if run_spark:
                if not reanalyze and event_id in existing_spark:
                    spark_result = existing_spark[event_id]
                    row["spark_status"] = "cached"
                else:
                    assert model is not None
                    spark_result = analyze_event(event_id, entry["videos"], model, conf=conf)
                    row["spark_status"] = "analyzed"
                append_jsonl(spark_slice, spark_result)
                summary = spark_result.get("summary") or {}
                row["spark_summary"] = summary
                row["ai_label"] = format_ai_label(summary)
                row["selected_for_import"] = default_selected_for_import(summary)

            if run_equipment:
                # Node integration will call equipment.analyze here; Python path is a stub for now.
                row["equipment_status"] = "not_run"
                row["equipment_note"] = (
                    "Use demo server equipment manager or extend this script to call ohl_detect_server."
                )

            if run_vlm:
                cat_rec = catalog_by_id.get(event_id, {})
                vpath = pick_vlm_video(cat_rec)
                if vpath is None:
                    row["vlm_status"] = "skipped"
                else:
                    st = run_vlm_slice(event_id, vpath, vlm_slice, py)
                    row["vlm_status"] = st
                    if vlm_slice.is_file():
                        for line in vlm_slice.read_text(encoding="utf-8").splitlines():
                            if not line.strip():
                                continue
                            rec = json.loads(line)
                            if str(rec.get("event_id")) == event_id:
                                row["vlm_label"] = rec.get("label")
                                break
        except Exception as exc:  # noqa: BLE001
            row["error"] = str(exc)
            if row["spark_status"] == "skipped":
                row["spark_status"] = "error"

        batch_doc["rows"].append(row)
        batch_doc["processed"] = i
        write_manifest(manifest_path, batch_doc)

    batch_doc["status"] = "complete"
    batch_doc["finished_at"] = utc_now()
    batch_doc["current_event_id"] = None
    write_manifest(manifest_path, batch_doc)
    print(f"DONE {total} batch_id={batch_id}", flush=True)
    return batch_doc


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--catalog", type=Path, default=DEFAULT_CATALOG)
    p.add_argument("--out-dir", type=Path, default=DEFAULT_STAGING_DIR)
    p.add_argument("--weights", type=Path, default=None)
    p.add_argument("--conf", type=float, default=DEFAULT_CONF)
    p.add_argument("--device", default="0")
    p.add_argument("--no-spark", action="store_true")
    p.add_argument("--no-equipment", action="store_true")
    p.add_argument("--vlm", action="store_true", help="Run arc_vlm_batch per event (slow).")
    p.add_argument("--reanalyze", action="store_true", help="Ignore existing spark_predictions.jsonl cache.")
    p.add_argument("--only-incomplete", action="store_true", help="Skip events already in live spark JSONL.")
    p.add_argument("--skip-vlm", action="store_true", help=argparse.SUPPRESS)
    return p.parse_args()


def main() -> int:
    args = parse_args()
    options = {
        "spark": not args.no_spark,
        "equipment": not args.no_equipment,
        "vlm": args.vlm and not args.skip_vlm,
        "reanalyze": args.reanalyze,
    }
    if args.only_incomplete:
        options["only_incomplete"] = True

    try:
        run_batch(
            args.catalog,
            args.out_dir,
            options,
            weights=args.weights,
            conf=args.conf,
            device=args.device,
        )
    except Exception as exc:  # noqa: BLE001
        print(f"ERROR {exc}", flush=True)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
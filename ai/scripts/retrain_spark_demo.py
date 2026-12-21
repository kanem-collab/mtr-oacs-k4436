#!/usr/bin/env python3
"""One-shot spark dual-head retrain entry point for the demo Admin panel.

The Node server spawns this script (like detector workers, but not resident).
Stdout uses simple ``PROGRESS`` / ``DONE`` / ``ERROR`` lines the server can parse
into ``data/curated/retraining/last-job.json``.

Steps:
    1. Count verified labels / arc positives / incorrect flags for readiness UI.
    2. Build a ``training_manifest.jsonl``-compatible JSONL from catalog + labels.
    3. Run ``python -m ai.pipeline train spark-dualhead`` (full or ``--smoke``).
    4. Copy candidate weights to a versioned folder (does not promote production).
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))

from ai.pipeline.paths import SPARK_DUALHEAD_WEIGHTS  # noqa: E402
from ai.pipeline.train.spark_dualhead import WEIGHTS_FILE  # noqa: E402

LABELS_DIR = REPO_ROOT / "data" / "curated" / "labels"
CATALOG_JSONL = REPO_ROOT / "data" / "curated" / "catalog" / "events.jsonl"
RETRAIN_DIR = REPO_ROOT / "data" / "curated" / "retraining"
DEFAULT_MANIFEST = RETRAIN_DIR / "manifest.jsonl"


def log_progress(msg: str) -> None:
    print(f"PROGRESS {msg}", flush=True)


def log_done(msg: str) -> None:
    print(f"DONE {msg}", flush=True)


def log_error(msg: str) -> None:
    print(f"ERROR {msg}", flush=True)


def read_jsonl(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    rows: list[dict] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return rows


def load_catalog() -> dict[str, dict]:
    catalog: dict[str, dict] = {}
    for rec in read_jsonl(CATALOG_JSONL):
        catalog[str(rec["event_id"])] = rec
    return catalog


def count_training_signals(repo_root: Path) -> dict[str, int]:
    """Summarize label files for Admin readiness tiles."""
    labels_path = repo_root / "data" / "curated" / "labels" / "human_labels.jsonl"
    segments_path = repo_root / "data" / "curated" / "labels" / "arc_segments.jsonl"
    next_batch_path = repo_root / "data" / "curated" / "retraining" / "next-batch.jsonl"

    human_rows = read_jsonl(labels_path)
    verified_labels = sum(
        1 for r in human_rows if str(r.get("verification_status", "verified")) == "verified" and r.get("human_label")
    )
    arc_positives = sum(1 for r in human_rows if str(r.get("human_label")) == "True Arc")

    segment_events = {str(r["event_id"]) for r in read_jsonl(segments_path)}
    arc_positives = max(arc_positives, len(segment_events))

    incorrect_flags = len(read_jsonl(next_batch_path))
    return {
        "verified_labels": verified_labels,
        "arc_positives": arc_positives,
        "incorrect_flags": incorrect_flags,
    }


def segments_for_event(segment_rows: list[dict], event_id: str) -> tuple[list[dict], int | None]:
    segs = [r for r in segment_rows if str(r.get("event_id")) == event_id]
    arc_duration_ms = sum(int(s.get("duration_ms") or 0) for s in segs) if segs else None
    out = [
        {
            "start_ms": s.get("start_ms"),
            "end_ms": s.get("end_ms"),
            "view": s.get("view"),
        }
        for s in segs
    ]
    return out, arc_duration_ms


def build_spark_training_manifest(
    repo_root: Path, out_path: Path, classes: set[str] | None = None
) -> int:
    """Write training manifest rows for verified labels and incorrect-queue events."""
    labels_path = repo_root / "data" / "curated" / "labels" / "human_labels.jsonl"
    segments_path = repo_root / "data" / "curated" / "labels" / "arc_segments.jsonl"
    next_batch_path = repo_root / "data" / "curated" / "retraining" / "next-batch.jsonl"
    catalog_path = repo_root / "data" / "curated" / "catalog" / "events.jsonl"

    human_rows = read_jsonl(labels_path)
    segment_rows = read_jsonl(segments_path)
    incorrect_rows = read_jsonl(next_batch_path)
    catalog = {str(r["event_id"]): r for r in read_jsonl(catalog_path)}

    event_ids: set[str] = set()
    clip_labels: dict[str, str] = {}

    for row in human_rows:
        if str(row.get("verification_status", "verified")) != "verified":
            continue
        if not row.get("human_label"):
            continue
        if classes is not None and str(row["human_label"]) not in classes:
            continue  # class not selected for this retrain run
        eid = str(row["event_id"])
        event_ids.add(eid)
        clip_labels[eid] = str(row["human_label"])

    for row in incorrect_rows:
        event_ids.add(str(row["event_id"]))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    lines: list[str] = []
    for eid in sorted(event_ids):
        cat = catalog.get(eid)
        if not cat:
            continue
        human_label = clip_labels.get(eid)
        segments, arc_duration_ms = segments_for_event(segment_rows, eid)
        has_temporal = bool(segments)
        if human_label is None and not any(str(r.get("event_id")) == eid for r in incorrect_rows):
            continue
        lines.append(
            json.dumps(
                {
                    "event_id": eid,
                    "context_label": cat.get("context_label"),
                    "clip_label": human_label,
                    "has_temporal_label": has_temporal,
                    "arc_duration_ms": arc_duration_ms,
                    "segments": segments,
                    "media": {
                        "left_mp4": cat.get("left_mp4"),
                        "right_mp4": cat.get("right_mp4"),
                        "left_jpg": cat.get("left_jpg"),
                        "right_jpg": cat.get("right_jpg"),
                    },
                    "source": "retrain_spark_demo",
                },
                ensure_ascii=False,
            )
        )

    out_path.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
    return len(lines)


def candidate_weights_dir(repo_root: Path, smoke: bool) -> Path:
    tag = "smoke" if smoke else "full"
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H%M%SZ")
    return repo_root / "ai" / "models" / "spark-dualhead-yolo" / f"v2.1-candidate-{stamp}-{tag}"


def run_spark_train(manifest_path: Path, device: str, smoke: bool) -> Path:
    """Invoke the existing spark-dualhead trainer; copy weights to a candidate folder."""
    log_progress("train spark-dualhead starting")
    cmd = [
        sys.executable,
        "-m",
        "ai.pipeline",
        "train",
        "spark-dualhead",
        "--device",
        str(device),
    ]
    if smoke:
        cmd.append("--smoke")

    proc = subprocess.run(cmd, cwd=str(REPO_ROOT), capture_output=True, text=True, check=False)
    if proc.stdout:
        for line in proc.stdout.splitlines():
            if line.strip():
                print(line, flush=True)
    if proc.stderr:
        for line in proc.stderr.splitlines():
            if line.strip():
                print(line, file=sys.stderr, flush=True)
    if proc.returncode != 0:
        raise RuntimeError(f"spark-dualhead train failed (exit {proc.returncode})")

    prod_weights = SPARK_DUALHEAD_WEIGHTS / WEIGHTS_FILE
    if not prod_weights.is_file():
        raise FileNotFoundError(f"expected trainer output not found: {prod_weights}")

    out_dir = candidate_weights_dir(REPO_ROOT, smoke)
    out_dir.mkdir(parents=True, exist_ok=True)
    candidate_pt = out_dir / WEIGHTS_FILE
    shutil.copy2(prod_weights, candidate_pt)

    metrics = {
        "manifest_path": str(manifest_path.relative_to(REPO_ROOT)) if manifest_path.is_file() else None,
        "smoke": smoke,
        "device": device,
        "candidate_weights": str(candidate_pt.relative_to(REPO_ROOT)),
        "finished_at": datetime.now(timezone.utc).isoformat(),
    }
    (out_dir / "metrics.json").write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")
    log_progress(f"candidate weights {candidate_pt.relative_to(REPO_ROOT)}")
    return out_dir


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--smoke", action="store_true", help="Short trainer dry-run (1 epoch subset).")
    p.add_argument("--device", default="0")
    p.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    p.add_argument(
        "--classes",
        default="",
        help="Comma-separated human_label classes to train on (default: all).",
    )
    p.add_argument("--count-only", action="store_true", help="Only print training signal counts as JSON.")
    p.add_argument("--manifest-only", action="store_true", help="Build manifest and exit.")
    return p.parse_args()


def main() -> int:
    args = parse_args()
    try:
        counts = count_training_signals(REPO_ROOT)
        if args.count_only:
            print(json.dumps(counts))
            log_done("count-only")
            return 0

        log_progress(
            f"signals verified={counts['verified_labels']} "
            f"arc_positives={counts['arc_positives']} incorrect={counts['incorrect_flags']}"
        )

        selected = {c.strip() for c in args.classes.split(",") if c.strip()} or None
        if selected:
            log_progress(f"classes selected: {sorted(selected)}")
        n = build_spark_training_manifest(REPO_ROOT, args.manifest, selected)
        log_progress(f"manifest rows={n} path={args.manifest.relative_to(REPO_ROOT)}")
        if args.manifest_only:
            log_done("manifest-only")
            return 0

        out_dir = run_spark_train(args.manifest, device=args.device, smoke=args.smoke)
        log_done(f"weights={out_dir / WEIGHTS_FILE}")
        return 0
    except Exception as exc:  # noqa: BLE001
        log_error(str(exc))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
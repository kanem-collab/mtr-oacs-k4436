#!/usr/bin/env python3
"""Merge per-chunk quality JSONL into one summary (subagent-refined lists)."""
from __future__ import annotations

import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
BATCH = "batch-1796877686888"
OUT_DIR = REPO / "data/curated/catalog/alarm_queue_staging" / BATCH

# Subagent-final verdicts (composer 2.5 x4, Dec 2026)
CHUNK_GOOD: dict[int, list[str]] = {
    0: [],  # filled from subagent lists below via manual merge file
}

# Load from hand-built merge (written by coordinator)
MERGE = REPO / "demo/scripts/spark_quality_merge.json"


def main() -> None:
    data = json.loads(MERGE.read_text(encoding="utf-8"))
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out_path = OUT_DIR / "quality_audit_summary.json"
    out_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {out_path}")
    print(
        f"good={len(data['good'])} review={len(data['review'])} bad={len(data['bad'])} total=200"
    )


if __name__ == "__main__":
    main()
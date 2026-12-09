#!/usr/bin/env bash
# Wait for arc_vlm_oacs_pass_batch.py to exit, print pass stats, refresh LS queue, start LS.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"
LOG="$ROOT/data/curated/labels/vlm_oacs_pass_batch.log"
PASSES="$ROOT/data/curated/labels/vlm_oacs_passes.jsonl"
REPORT="$ROOT/data/curated/labels/vlm_oacs_pass_batch_report.txt"

while pgrep -f "arc_vlm_oacs_pass_batch.py" >/dev/null 2>&1; do
  sleep 60
done

{
  echo "=== VLM four-pass batch complete $(date -Is) ==="
  python3 <<'PY'
import json
from collections import Counter
from pathlib import Path
p = Path("data/curated/labels/vlm_oacs_passes.jsonl")
rows = [json.loads(l) for l in p.read_text().splitlines() if l.strip()]
by_pass = Counter()
detected_yes = Counter()
for r in rows:
    pid = r["pass_id"]
    by_pass[pid] += 1
    if r.get("detected") is True:
        detected_yes[pid] += 1
labels = {
    "spark": "Spark",
    "section_insulator": "Section insulator",
    "overlap": "Overlap",
    "phase_break": "Phase break (neutral section)",
}
print("Total pass records:", len(rows))
print("\nPer pass (all runs / VLM Yes):")
for pid in ("spark", "section_insulator", "overlap", "phase_break"):
    print(f"  {labels[pid]:35}  runs={by_pass[pid]:4}  detected_yes={detected_yes[pid]:4}")
PY
  bash ai/scripts/refresh_taxonomy_label_queue.sh
  python3 <<'PY'
import sqlite3
from pathlib import Path
db = Path("data/labelstudio/label_studio.sqlite3")
con = sqlite3.connect(db)
n = con.execute("SELECT COUNT(*) FROM task WHERE project_id=4").fetchone()[0]
print(f"\nLS tasks in project 4: {n}")
con.close()
PY
} | tee "$REPORT"

if ! ss -tlnp 2>/dev/null | grep -q ':8081 '; then
  bash ai/scripts/start_labelstudio.sh </dev/null >>"$ROOT/data/labelstudio/ls_server.log" 2>&1 &
  sleep 5
fi
echo "READY" >> "$REPORT"
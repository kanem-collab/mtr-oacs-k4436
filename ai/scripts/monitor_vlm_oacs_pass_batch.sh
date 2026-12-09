#!/usr/bin/env bash
# Live status for arc_vlm_oacs_pass_batch.py (four-pass MiniCPM catalog run).
#
#   bash ai/scripts/monitor_vlm_oacs_pass_batch.sh          # one-shot
#   bash ai/scripts/monitor_vlm_oacs_pass_batch.sh --watch # refresh every 30s
#   bash ai/scripts/monitor_vlm_oacs_pass_batch.sh --watch 60
#
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
LOG="$ROOT/data/curated/labels/vlm_oacs_pass_batch.log"
PASSES="$ROOT/data/curated/labels/vlm_oacs_passes.jsonl"
REPORT="$ROOT/data/curated/labels/vlm_oacs_pass_batch_report.txt"

watch_secs=0
if [[ "${1:-}" == "--watch" ]]; then
  watch_secs="${2:-30}"
fi

print_status() {
  clear 2>/dev/null || true
  echo "=== VLM OACS four-pass batch ===  $(date -Is)"
  echo ""

  if pgrep -f "arc_vlm_oacs_pass_batch.py" >/dev/null 2>&1; then
    echo "Process:  RUNNING  (pid $(pgrep -f 'arc_vlm_oacs_pass_batch.py' | head -1))"
    ps -p "$(pgrep -f 'arc_vlm_oacs_pass_batch.py' | head -1)" -o etime= 2>/dev/null | xargs -I{} echo "  elapsed: {}"
  else
    echo "Process:  not running"
    if [[ -f "$REPORT" ]] && grep -q READY "$REPORT" 2>/dev/null; then
      echo "  → batch finished; see $REPORT"
    fi
  fi

  if [[ -f "$LOG" ]]; then
    last_prog=$(grep -oE 'PROGRESS [0-9]+/[0-9]+' "$LOG" | tail -1 || true)
    echo ""
    echo "Log:      $LOG"
    echo "Progress: ${last_prog:-(no PROGRESS lines yet)}"
    echo "Last line:"
    tail -1 "$LOG" | sed 's/^/  /'
  else
    echo ""
    echo "Log:      (missing $LOG)"
  fi

  echo ""
  echo "--- JSONL: detected Yes per pass (enqueue candidates) ---"
  if [[ -f "$PASSES" ]]; then
    python3 <<PY
import json
from collections import Counter
from pathlib import Path
rows = [json.loads(l) for l in Path("$PASSES").read_text().splitlines() if l.strip()]
yes = Counter()
total = Counter()
events = set()
for r in rows:
    pid = r["pass_id"]
    total[pid] += 1
    events.add(r["event_id"])
    if r.get("detected") is True:
        yes[pid] += 1
labels = {
    "spark": "Spark",
    "section_insulator": "Section insulator",
    "overlap": "Overlap",
    "phase_break": "Phase break (neutral section)",
}
for pid in ("spark", "section_insulator", "overlap", "phase_break"):
    print(f"  {labels[pid]:35}  yes={yes[pid]:5}   records={total[pid]:5}")
print(f"  {'Unique events in JSONL':35}  {len(events):5}")
print(f"  {'Total pass records':35}  {len(rows):5}")
PY
  else
    echo "  (no $PASSES yet)"
  fi

  echo ""
  echo "--- ETA (rough) ---"
  python3 <<PY
import os, re
from pathlib import Path
log = Path("$LOG")
if not log.is_file():
    print("  (need log)")
    raise SystemExit(0)
text = log.read_text()
m = re.findall(r"PROGRESS (\d+)/(\d+)", text)
if not m:
    print("  (no progress yet)")
    raise SystemExit(0)
cur, total = int(m[-1][0]), int(m[-1][1])
done_ev = max(0, cur - 1)
pid = "$(pgrep -f 'arc_vlm_oacs_pass_batch.py' | head -1)"
elapsed = 0
if pid:
    import subprocess
    out = subprocess.check_output(["ps", "-p", pid, "-o", "etimes="], text=True).strip()
    elapsed = int(out) if out.isdigit() else 0
if done_ev > 0 and elapsed > 0:
    spe = elapsed / done_ev
    rem = (total - done_ev) * spe
    print(f"  ~{spe:.1f}s per event ({done_ev}/{total} events started)")
    print(f"  ~{rem/3600:.1f}h remaining (~{(elapsed+rem)/3600:.1f}h total wall)")
else:
    print(f"  event {cur}/{total} (waiting for stable rate)")
PY

  echo ""
  echo "When finished, refresh report:  cat data/curated/labels/vlm_oacs_pass_batch_report.txt"
  echo "Follow log:  tail -f data/curated/labels/vlm_oacs_pass_batch.log"
}

if [[ "$watch_secs" -gt 0 ]]; then
  while true; do
    print_status
    sleep "$watch_secs"
  done
else
  print_status
fi
#!/usr/bin/env bash
# Clear v2.1 demo queue artifacts, re-bake overlays, re-detect, re-configure alarm queue (5 clips).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../../.." && pwd)"
cd "$ROOT"

PYTHON="${ROOT}/.venv-yolo/bin/python"
# The backend CLI (oacs demo ...), from the backend's venv (cd backend && uv sync).
OACS="${OACS:-${ROOT}/backend/.venv/bin/oacs}"

echo "== 1/5 Clear alarm queue flags (all catalog rows) =="
cd "${ROOT}/backend"
"${OACS}" demo clear-queue

echo "== 2/5 Remove demo event rows from detection JSONL + frame/video dirs =="
"${PYTHON}" - <<PY
import json
import shutil
from pathlib import Path

ROOT = Path("${ROOT}")
EVENTS = {"487333", "488094", "483376", "486857", "485688"}

def strip_jsonl(path: Path) -> int:
    if not path.is_file():
        return 0
    kept, removed = [], 0
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            kept.append(line)
            continue
        if str(row.get("event_id")) in EVENTS:
            removed += 1
            continue
        kept.append(line)
    path.write_text("\n".join(kept) + ("\n" if kept else ""), encoding="utf-8")
    return removed

labels = ROOT / "data" / "curated" / "labels"
for name in ("spark_predictions.jsonl", "equipment_detections.jsonl"):
    n = strip_jsonl(labels / name)
    print(f"  {name}: removed {n} rows")

for eid in EVENTS:
    for sub in (
        ROOT / "data" / "curated" / "detection_videos" / eid,
        ROOT / "data" / "curated" / "spark_frames" / eid,
        ROOT / "data" / "curated" / "equipment_frames" / eid,
    ):
        if sub.is_dir():
            shutil.rmtree(sub)
            print(f"  removed {sub}")
PY

echo "== 3/5 Re-bake demo overlay MP4s (model_yolo_v2.1 SAMPLE_*) =="
cd "${ROOT}"
"${PYTHON}" ai/scripts/bake_demo_v21_samples.py

echo "== 4/5 Run OHL + spark detection on five taxonomy clips =="
"${PYTHON}" ai/scripts/detect_demo_v21_queue.py

echo "== 5/5 Sync store: load JSONL + configure demo alarm queue =="
cd "${ROOT}/backend"
"${OACS}" demo sync-queue

echo "Done. The backend reads the changed files on its next request; refresh the alarm queue UI."
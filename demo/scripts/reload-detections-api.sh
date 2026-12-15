#!/usr/bin/env bash
# Reload spark + equipment JSONL into a running OACS server (no queue/catalog changes).
set -euo pipefail
BASE="${OACS_URL:-http://127.0.0.1:8787}"
TOKEN=$(curl -s -X POST "$BASE/api/login" -H 'Content-Type: application/json' \
  -d '{"username":"oacs","password":"oacs"}' | python3 -c 'import sys,json; print(json.load(sys.stdin)["token"])')
AUTH="Authorization: Bearer $TOKEN"
ids=("$@")
if [ ${#ids[@]} -eq 0 ]; then
  mapfile -t ids < <(python3 -c "
import json
s=set()
for p in ['data/curated/labels/spark_predictions.jsonl','data/curated/labels/equipment_detections.jsonl']:
  for l in open('/mnt/isds_data/Code/mtr-overhead-line-alarm/'+p):
    if l.strip(): s.add(json.loads(l)['event_id'])
print('\n'.join(sorted(s)))
")
fi
for id in "${ids[@]}"; do
  curl -s -X POST -H "$AUTH" "$BASE/api/events/$id/reload-detections" >/dev/null \
    && echo "reloaded $id" || echo "fail $id"
done
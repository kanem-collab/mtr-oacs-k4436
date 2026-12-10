#!/usr/bin/env bash
# Poll staging manifest until complete, select all rows, import to alarm queue.
set -euo pipefail
BASE="${OACS_URL:-http://127.0.0.1:8787}"
BATCH_ID="${1:-}"
MODE="${2:-merge}"

login() {
  curl -s -X POST "$BASE/api/login" -H 'Content-Type: application/json' \
    -d '{"username":"oacs","password":"oacs"}' | python3 -c 'import sys,json; print(json.load(sys.stdin)["token"])'
}

TOKEN=$(login)
AUTH="Authorization: Bearer $TOKEN"

if [ -z "$BATCH_ID" ]; then
  BATCH_ID=$(curl -s -H "$AUTH" "$BASE/api/admin/batch-ai-detection-status" | python3 -c \
    'import json,sys; d=json.load(sys.stdin); print(d.get("batch_id") or d.get("latest_batch_id") or "")')
fi

if [ -z "$BATCH_ID" ]; then
  echo "[batch] No batch_id to watch" >&2
  exit 1
fi

echo "[batch] Watching staging $BATCH_ID (import mode=$MODE)"

while true; do
  # Re-auth if token expired (simple refresh each loop is fine for demo).
  TOKEN=$(login)
  AUTH="Authorization: Bearer $TOKEN"
  STAGING=$(curl -s -H "$AUTH" "$BASE/api/admin/alarm-queue-staging/$BATCH_ID")
  if ! python3 -c 'import json,sys; json.loads(sys.argv[1])' "$STAGING" 2>/dev/null; then
    echo "[batch] staging fetch failed: $STAGING"
    sleep 30
    continue
  fi
  read -r STATUS PROC TOTAL RUNNING <<<"$(python3 -c "
import json,sys
b=json.loads(sys.argv[1])
print(b.get('status','?'), b.get('processed',0), b.get('total',0))
" "$STAGING")"
  JOB=$(curl -s -H "$AUTH" "$BASE/api/admin/batch-ai-detection-status")
  JOB_RUNNING=$(python3 -c 'import json,sys; print(json.loads(sys.argv[1]).get("running"))' "$JOB" 2>/dev/null || echo false)
  echo "[batch] manifest=$STATUS processed=$PROC/$TOTAL job_running=$JOB_RUNNING"
  if [ "$STATUS" = "complete" ] || [ "$STATUS" = "error" ] || [ "$STATUS" = "imported" ]; then
    break
  fi
  sleep 30
done

if [ "$STATUS" = "imported" ]; then
  echo "[batch] Already imported"
  exit 0
fi

STAGING=$(curl -s -H "$AUTH" "$BASE/api/admin/alarm-queue-staging/$BATCH_ID")
SELECTIONS=$(python3 -c 'import json,sys; b=json.loads(sys.argv[1]); print(json.dumps({"selections":[{"event_id":r["event_id"],"selected":True} for r in b["rows"]]}))' "$STAGING")
echo "[batch] Selecting all rows for import"
curl -s -X PATCH -H "$AUTH" -H 'Content-Type: application/json' \
  -d "$SELECTIONS" \
  "$BASE/api/admin/alarm-queue-staging/$BATCH_ID" >/dev/null
IMPORT=$(curl -s -X POST -H "$AUTH" -H 'Content-Type: application/json' \
  -d "{\"mode\":\"$MODE\"}" \
  "$BASE/api/admin/alarm-queue-staging/$BATCH_ID/import")
echo "[batch] import result: $IMPORT"
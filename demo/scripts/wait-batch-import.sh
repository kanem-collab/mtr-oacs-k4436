#!/usr/bin/env bash
# Poll a staging batch until it is complete, select all rows, import them to the alarm queue.
#
#   OACS_USERNAME=admin OACS_PASSWORD=... bash demo/scripts/wait-batch-import.sh [BATCH_ID] [merge|replace]
#
# OACS_POLL_SECONDS sets how often to check (default 30). OACS_URL is the backend (default
# http://127.0.0.1:8000; http://127.0.0.1:8080 through the
# Docker web container). The password is read from OACS_PASSWORD, or asked for.
set -euo pipefail
BASE="${OACS_URL:-http://127.0.0.1:8000}/api/v1"
BATCH_ID="${1:-}"
MODE="${2:-merge}"
USERNAME="${OACS_USERNAME:-admin}"
if [ -z "${OACS_PASSWORD:-}" ]; then
  read -r -s -p "Password for $USERNAME: " OACS_PASSWORD
  echo
fi
JAR="$(mktemp)"
trap 'rm -f "$JAR"' EXIT

login() {
  python3 -c 'import json,sys; print(json.dumps({"username": sys.argv[1], "password": sys.argv[2]}))' \
    "$USERNAME" "$OACS_PASSWORD" |
    curl -sf -c "$JAR" -o /dev/null -H 'Content-Type: application/json' --data-binary @- "$BASE/auth/login"
}

api() {  # METHOD PATH [JSON body]
  if [ $# -ge 3 ]; then
    curl -s -b "$JAR" -X "$1" -H 'Content-Type: application/json' -d "$3" "$BASE$2"
  else
    curl -s -b "$JAR" -X "$1" "$BASE$2"
  fi
}

login || { echo "[batch] sign-in failed" >&2; exit 1; }

if [ -z "$BATCH_ID" ]; then
  BATCH_ID=$(api GET /admin/batch-ai-detection-status | python3 -c \
    'import json,sys; d=json.load(sys.stdin); print(d.get("batch_id") or d.get("latest_batch_id") or "")')
fi

if [ -z "$BATCH_ID" ]; then
  echo "[batch] No batch_id to watch" >&2
  exit 1
fi

echo "[batch] Watching staging $BATCH_ID (import mode=$MODE)"

while true; do
  # Sign in again each round: a session ends after its idle or maximum time.
  login || { echo "[batch] sign-in failed" >&2; exit 1; }
  STAGING=$(api GET "/admin/alarm-queue-staging/$BATCH_ID")
  if ! python3 -c 'import json,sys; json.loads(sys.argv[1])' "$STAGING" 2>/dev/null; then
    echo "[batch] staging fetch failed: $STAGING"
    sleep ${OACS_POLL_SECONDS:-30}
    continue
  fi
  read -r STATUS PROC TOTAL RUNNING <<<"$(python3 -c "
import json,sys
b=json.loads(sys.argv[1])
print(b.get('status','?'), b.get('processed',0), b.get('total',0))
" "$STAGING")"
  JOB=$(api GET /admin/batch-ai-detection-status)
  JOB_RUNNING=$(python3 -c 'import json,sys; print(json.loads(sys.argv[1]).get("running"))' "$JOB" 2>/dev/null || echo false)
  echo "[batch] manifest=$STATUS processed=$PROC/$TOTAL job_running=$JOB_RUNNING"
  if [ "$STATUS" = "complete" ] || [ "$STATUS" = "error" ] || [ "$STATUS" = "imported" ]; then
    break
  fi
  sleep ${OACS_POLL_SECONDS:-30}
done

if [ "$STATUS" = "imported" ]; then
  echo "[batch] Already imported"
  exit 0
fi

STAGING=$(api GET "/admin/alarm-queue-staging/$BATCH_ID")
SELECTIONS=$(python3 -c 'import json,sys; b=json.loads(sys.argv[1]); print(json.dumps({"selections":[{"event_id":r["event_id"],"selected":True} for r in b["rows"]]}))' "$STAGING")
echo "[batch] Selecting all rows for import"
api PATCH "/admin/alarm-queue-staging/$BATCH_ID" "$SELECTIONS" >/dev/null
IMPORT=$(api POST "/admin/alarm-queue-staging/$BATCH_ID/import" "{\"mode\":\"$MODE\"}")
echo "[batch] import result: $IMPORT"
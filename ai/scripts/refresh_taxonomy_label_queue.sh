#!/usr/bin/env bash
# Rebuild LS import JSON from vlm_oacs_passes.jsonl and import into Label Studio.
#
#   bash ai/scripts/refresh_taxonomy_label_queue.sh
#       → replace entire queue (default)
#   bash ai/scripts/refresh_taxonomy_label_queue.sh --append
#       → keep existing tasks; add only new event+pass rows
#
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"
PROJECT_TITLE="${LS_TAXONOMY_PROJECT:-Positive classes (10)}"

APPEND=0
EXTRA=()
for arg in "$@"; do
  case "$arg" in
    --append) APPEND=1 ;;
    *) EXTRA+=("$arg") ;;
  esac
done

BUILD_ARGS=(--reuse-clips "${EXTRA[@]}")
IMPORT_ARGS=()
if [[ "$APPEND" -eq 1 ]]; then
  BUILD_ARGS+=(--skip-queued)
  IMPORT_ARGS+=(--append-tasks)
else
  IMPORT_ARGS+=(--replace-tasks)
fi

python3 ai/scripts/build_labelstudio_taxonomy_tasks.py "${BUILD_ARGS[@]}"
.venv-labelstudio/bin/python ai/scripts/setup_labelstudio_taxonomy_project.py \
  --config-only --project "$PROJECT_TITLE"
.venv-labelstudio/bin/python ai/scripts/setup_labelstudio_taxonomy_project.py \
  "${IMPORT_ARGS[@]}" --project "$PROJECT_TITLE"
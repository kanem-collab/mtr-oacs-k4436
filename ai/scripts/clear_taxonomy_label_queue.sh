#!/usr/bin/env bash
# Delete all tasks in the taxonomy LS project (no re-import).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"
PROJECT_TITLE="${LS_TAXONOMY_PROJECT:-Positive classes (10)}"
echo '[]' > data/labelstudio_taxonomy/taxonomy_tasks.json
.venv-labelstudio/bin/python ai/scripts/setup_labelstudio_taxonomy_project.py \
  --replace-tasks --project "$PROJECT_TITLE"
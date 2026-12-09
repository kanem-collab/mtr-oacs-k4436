#!/usr/bin/env bash
# Taxonomy Label Studio instance (serves MP4/JPG under data/, separate SQLite).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
VENV="$ROOT/.venv-labelstudio"
DATA_DIR="$ROOT/data/labelstudio"

if ! command -v uv >/dev/null 2>&1; then
  echo "error: uv not found"
  exit 1
fi

if [[ ! -d "$VENV" ]]; then
  echo "creating $VENV ..."
  uv venv --python 3.11 "$VENV"
fi
# shellcheck disable=SC1091
source "$VENV/bin/activate"
uv pip install -q "label-studio>=1.15.0" "sentry-sdk>=2.0,<3"

mkdir -p "$DATA_DIR"

if [[ ! -f "$DATA_DIR/label_studio.sqlite3" ]]; then
  echo "Creating Label Studio DB (first boot)..."
  export LABEL_STUDIO_LOCAL_FILES_SERVING_ENABLED=true
  export LABEL_STUDIO_LOCAL_FILES_DOCUMENT_ROOT="$ROOT/data"
  export LABEL_STUDIO_BASE_DATA_DIR="$DATA_DIR"
  label-studio start --data-dir "$DATA_DIR" --host 127.0.0.1 --port 8082 \
    -b --username bootstrap@local.dev --password bootstrap123 &
  LS_PID=$!
  sleep 25
  kill "$LS_PID" 2>/dev/null || true
  wait "$LS_PID" 2>/dev/null || true
fi

echo ""
echo "Four-pass VLM batch then refresh queue:"
echo "  .venv-arc-vlm/bin/python ai/scripts/arc_vlm_oacs_pass_batch.py"
echo "  bash ai/scripts/refresh_taxonomy_label_queue.sh"
echo "First-time task import (legacy — uses vlm_predictions.jsonl):"
echo "  python ai/scripts/build_vlm_triage_manifest.py    # optional, refresh queue from catalog"
echo "  python ai/scripts/build_labelstudio_taxonomy_tasks.py"
echo "  python ai/scripts/setup_labelstudio_taxonomy_project.py --replace-tasks"
echo ""
echo "Video-only fix (frame stepping), no VLM:"
echo "  python ai/scripts/reencode_taxonomy_clips_for_ls.py"
echo ""
echo "Next: create your annotator login (password via env only):"
echo "  export LABEL_STUDIO_PASSWORD='...'"
echo "  python ai/scripts/ensure_labelstudio_user.py --email you@company.com --make-superuser"
echo "Start server: bash ai/scripts/start_labelstudio_taxonomy.sh"
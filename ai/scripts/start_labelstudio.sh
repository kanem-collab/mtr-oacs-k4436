#!/usr/bin/env bash
# Single Label Studio instance for all MTR OHL bbox projects.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
VENV="$ROOT/.venv-labelstudio"
FRAMES="$ROOT/data/curated/frames"
DATA_DIR="$ROOT/data/labelstudio"
PORT="${LABEL_STUDIO_PORT:-8081}"

if [[ ! -d "$VENV" ]]; then
  echo "run first: bash scripts/setup_labelstudio.sh"
  exit 1
fi

# shellcheck disable=SC1091
source "$VENV/bin/activate"

export LABEL_STUDIO_LOCAL_FILES_SERVING_ENABLED=true
export LABEL_STUDIO_LOCAL_FILES_DOCUMENT_ROOT="$FRAMES"
export LABEL_STUDIO_BASE_DATA_DIR="$DATA_DIR"

mkdir -p "$DATA_DIR"

DB="$DATA_DIR/label_studio.sqlite3"
if [[ -f "$DB" ]]; then
  python3 - <<PY 2>/dev/null || true
import sqlite3
con = sqlite3.connect("$DB", timeout=60)
con.execute("PRAGMA journal_mode=WAL")
con.execute("PRAGMA busy_timeout=60000")
con.commit()
con.close()
PY
fi

echo "Label Studio → http://localhost:${PORT}"
echo "  login: admin@local.dev / admin123"
echo "  images: $FRAMES"
echo ""
echo "Projects:"
echo "  • mtr_section_insulator  (1925 frames)"
echo "  • mtr_neutral_section    (1037 YOLO crops)"
echo ""

exec label-studio start \
  --data-dir "$DATA_DIR" \
  --host 0.0.0.0 \
  --port "$PORT" \
  -b \
  --username "${LABEL_STUDIO_USER:-admin@local.dev}" \
  --password "${LABEL_STUDIO_PASSWORD:-admin123}" \
  --log-level INFO

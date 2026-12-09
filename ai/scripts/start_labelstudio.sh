#!/usr/bin/env bash
# One Label Studio for bbox + taxonomy (port 8081 only).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
VENV="$ROOT/.venv-labelstudio"
DATA_ROOT="$ROOT/data"
DATA_DIR="$ROOT/data/labelstudio"
PORT="${LABEL_STUDIO_PORT:-8081}"

if [[ ! -d "$VENV" ]]; then
  echo "run first: bash ai/scripts/setup_labelstudio.sh"
  exit 1
fi

# shellcheck disable=SC1091
source "$VENV/bin/activate"
uv pip install -q "sentry-sdk>=2.0,<3" 2>/dev/null || true

export LABEL_STUDIO_LOCAL_FILES_SERVING_ENABLED=true
export LABEL_STUDIO_LOCAL_FILES_DOCUMENT_ROOT="$DATA_ROOT"
export LABEL_STUDIO_BASE_DATA_DIR="$DATA_DIR"

mkdir -p "$DATA_DIR"

python3 "$ROOT/ai/scripts/patch_labelstudio_disable_video_interpolation.py" || true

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

echo "Label Studio (all projects) → http://localhost:${PORT}"
echo "  LAN: http://$(hostname -I 2>/dev/null | awk '{print $1}'):${PORT}"
echo "  document root: $DATA_ROOT"
echo ""
echo "Project:"
echo "  • LABEL HERE — positive classes (10)"
echo ""

exec label-studio start \
  --data-dir "$DATA_DIR" \
  --host 0.0.0.0 \
  --port "$PORT" \
  --log-level INFO
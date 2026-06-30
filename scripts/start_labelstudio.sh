#!/usr/bin/env bash
# Start Label Studio with local frame serving for MTR OHL bbox review.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VENV="$ROOT/.venv-labelstudio"
FRAMES="$ROOT/data/curated/frames"
DATA_DIR="$ROOT/data/labelstudio"
CONFIG="$ROOT/labelstudio/labeling_config.xml"
PORT="${LABEL_STUDIO_PORT:-8080}"

if [[ ! -d "$VENV" ]]; then
  echo "run first: bash scripts/setup_labelstudio.sh"
  exit 1
fi

# shellcheck disable=SC1091
source "$VENV/bin/activate"

export LABEL_STUDIO_LOCAL_FILES_SERVING_ENABLED=true
export LABEL_STUDIO_LOCAL_FILES_DOCUMENT_ROOT="$FRAMES"

mkdir -p "$DATA_DIR"

echo "Label Studio → http://localhost:${PORT}"
echo "  frames root: $FRAMES"
echo "  config:      $CONFIG"
echo ""
echo "Setup (no Cloud Storage sync needed):"
echo "  1. Login → open project mtr_section_insulator"
echo "  2. Project → Import → upload data/labelstudio/section_insulator_tasks.json"
echo "  3. Open a task — images load via local file serving (no sync required)"
echo ""
echo "  Skip Cloud Storage sync for 7712 JPGs (causes SQLite lock)."
echo "  If you added Local Files storage, delete it or leave unsynced."
echo ""

# Reduce SQLite lock errors if anything else touches the DB
DB="$DATA_DIR/label_studio.sqlite3"
if [[ -f "$DB" ]]; then
  python3 - <<PY 2>/dev/null || true
import sqlite3
db = "$DB"
con = sqlite3.connect(db, timeout=60)
con.execute("PRAGMA journal_mode=WAL")
con.execute("PRAGMA busy_timeout=60000")
con.commit()
con.close()
print(f"SQLite WAL enabled: {db}")
PY
fi

exec label-studio start mtr_section_insulator \
  --data-dir "$DATA_DIR" \
  --host 0.0.0.0 \
  --port "$PORT" \
  -l "$CONFIG" \
  --init \
  -b \
  --username "${LABEL_STUDIO_USER:-admin@local.dev}" \
  --password "${LABEL_STUDIO_PASSWORD:-admin123}" \
  --log-level INFO

#!/usr/bin/env bash
# Full local deploy: ML venvs (optional skip), single-port API+SPA.
# Default: hot reload (tsx watch + vite build --watch). Set HOT_RELOAD=0 for one-shot prod build.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

export NVM_DIR="${NVM_DIR:-$HOME/.nvm}"
# shellcheck disable=SC1091
[[ -s "$NVM_DIR/nvm.sh" ]] && . "$NVM_DIR/nvm.sh"
nvm use 24.11.1 >/dev/null 2>&1 || true

SETUP_ML="${SETUP_ML:-1}"
if [[ "$SETUP_ML" == "1" ]]; then
  if [[ ! -d "$ROOT/.venv-yolo" ]]; then
    echo "[deploy] YOLO venv ..."
    bash "$ROOT/ai/scripts/setup_yolo.sh"
  fi
  if [[ ! -d "$ROOT/.venv-arc-vlm" ]]; then
    echo "[deploy] Arc VLM venv (GPU, large download) ..."
    bash "$ROOT/ai/scripts/setup_arc_vlm.sh"
  fi
fi

if [[ ! -f "$ROOT/data/curated/catalog/events.jsonl" ]]; then
  echo "[deploy] building event catalog ..."
  python3 "$ROOT/ai/scripts/build_event_catalog.py"
fi

LS_PY="$ROOT/.venv-labelstudio/bin/python"
if [[ -x "$LS_PY" ]]; then
  echo "[deploy] Label Studio local user oacs@local ..."
  "$LS_PY" "$ROOT/ai/scripts/ensure_labelstudio_user.py" \
    --email oacs@local --password oacs-local --make-superuser >/dev/null
fi

if [[ ! -f "$ROOT/demo/app/.env" ]]; then
  echo "[deploy] writing demo/app/.env (Label Studio oacs@local) ..."
  cat >"$ROOT/demo/app/.env" <<'EOF'
LABEL_STUDIO_URL=http://127.0.0.1:8081
LABEL_STUDIO_EMAIL=oacs@local
LABEL_STUDIO_PASSWORD=oacs-local
LABEL_STUDIO_DEFAULT_PROJECT_TITLE=MTR_demo
EOF
fi

cd "$ROOT/demo/app"
npm install
npm --prefix client install

export PORT="${PORT:-8787}"
HOT_RELOAD="${HOT_RELOAD:-1}"

export OACS_BIND="${OACS_BIND:-0.0.0.0}"
export OACS_DEMO_AUTH="${OACS_DEMO_AUTH:-1}"

if [[ "$HOT_RELOAD" == "1" ]]; then
  echo "[deploy] OACS on http://localhost:$PORT (API + UI, hot reload; LAN bind $OACS_BIND)"
  echo "[deploy] Sign-in (demo auth): OACS_USER / OACS_PASSWORD (default oacs / oacs)"
  echo "[deploy] For FastAPI sessions: start backend :8000 and set OACS_DEMO_AUTH=0"
  echo "[deploy] Server restarts on demo/app/server changes; UI rebuilds on client/src changes."
  npm run build:client
  exec npm run watch
fi

echo "[deploy] OACS on http://localhost:$PORT (API + UI, production build)"
npm run build:client
exec npm start
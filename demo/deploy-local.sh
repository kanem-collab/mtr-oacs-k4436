#!/usr/bin/env bash
# Full local deploy: ML venvs (optional skip), production UI build, single-port API+SPA.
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

cd "$ROOT/demo/app"
npm install
npm --prefix client install
npm run build:client

export PORT="${PORT:-8787}"
echo "[deploy] OACS on http://localhost:$PORT (API + UI)"
exec npm start
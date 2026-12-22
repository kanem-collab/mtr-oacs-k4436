#!/usr/bin/env bash
# Local setup and run: ML venvs (optional), the event catalog, Label Studio's local user, then
#   HOT_RELOAD=1 (default): the backend (uvicorn --reload, :8000) and the web client's Vite dev
#                           server (:5173), in this terminal; Ctrl+C stops both.
#   HOT_RELOAD=0:           the Docker stack (backend + nginx web on :8080), in the background.
# The backend needs PostgreSQL and Redis (see backend/README.md) and backend/.env.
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

if [[ ! -f "$ROOT/backend/.env" ]]; then
  echo "[deploy] writing backend/.env from backend/.env.example (review it) ..."
  cp "$ROOT/backend/.env.example" "$ROOT/backend/.env"
fi

if [[ "${HOT_RELOAD:-1}" != "1" ]]; then
  echo "[deploy] Docker: backend + web on http://localhost:${OACS_PORT:-8080}"
  docker compose up --build -d
  docker compose run --rm migrate
  echo "[deploy] First time only: docker compose exec api oacs create-user --username admin --display-name 'OACS Admin' --role superadmin"
  exit 0
fi

echo "[deploy] backend: uv sync + migrations ..."
(cd "$ROOT/backend" && uv sync && uv run alembic upgrade head)
npm --prefix "$ROOT/frontend" install

echo "[deploy] OACS: API http://localhost:8000, UI http://localhost:5173 (hot reload)"
(cd "$ROOT/backend" && exec uv run uvicorn oacs.main:create_app --factory --reload) &
BACKEND_PID=$!
trap 'kill "$BACKEND_PID" 2>/dev/null' EXIT
npm --prefix "$ROOT/frontend" run dev

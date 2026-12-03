#!/usr/bin/env bash
# Install Label Studio in an isolated venv and build section-insulator import tasks.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
VENV="$ROOT/.venv-labelstudio"

if ! command -v uv >/dev/null 2>&1; then
  echo "error: uv not found — install from https://docs.astral.sh/uv/"
  exit 1
fi

if [[ ! -d "$VENV" ]]; then
  echo "creating $VENV ..."
  uv venv --python 3.11 "$VENV"
fi
# shellcheck disable=SC1091
source "$VENV/bin/activate"
uv pip install -q "label-studio>=1.15.0"

mkdir -p "$ROOT/data/labelstudio"

python "$ROOT/ai/scripts/build_labelstudio_import.py" \
  --category "section insulator" \
  --out "$ROOT/data/labelstudio/section_insulator_tasks.json"

echo ""
echo "Label Studio installed: $VENV"
echo "Start:  bash scripts/start_labelstudio.sh"
echo "Import: data/labelstudio/section_insulator_tasks.json (Project → Import)"
echo "Later:  re-import data/curated/gemini_prelabels/section_insulator/labelstudio_tasks.json for Gemini boxes"

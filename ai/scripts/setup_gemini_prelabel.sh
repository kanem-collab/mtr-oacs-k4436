#!/usr/bin/env bash
# Isolated env for Gemini bbox pre-labeling (uv-managed).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
VENV="$ROOT/.venv-gemini"

if ! command -v uv >/dev/null 2>&1; then
  echo "error: uv not found - install from https://docs.astral.sh/uv/"
  exit 1
fi

# google-genai requires Python 3.9+
uv venv --python 3.11 "$VENV" --clear

# shellcheck disable=SC1091
source "$VENV/bin/activate"

uv pip install "google-genai>=1.0.0" pydantic pillow

echo "Created $VENV (uv, Python $(python -V))"
echo "Activate: source $VENV/bin/activate"
echo "Set key:  export GEMINI_API_KEY=your_key"
echo "Test:     python scripts/gemini_prelabel.py --image data/overlap/485647_left/000070.jpg --model gemini-3.5-flash --workers 1"

#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
VENV="$ROOT/.venv-rfdetr"

if ! command -v uv >/dev/null 2>&1; then
  echo "error: uv not found"
  exit 1
fi

if [[ ! -d "$VENV" ]]; then
  uv venv --python 3.11 "$VENV"
fi
# shellcheck disable=SC1091
source "$VENV/bin/activate"
uv pip install torch torchvision --index-url https://download.pytorch.org/whl/cu124
uv pip install -q "rfdetr[train]" "torch" "torchvision"

echo "RF-DETR env ready: $VENV"
echo "Train after YOLO export: python ai/scripts/train_rfdetr_section_insulator.py"
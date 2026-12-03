#!/usr/bin/env bash
# Isolated env for NVIDIA LocateAnything-3B pre-labeling (uv-managed).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
VENV="$ROOT/.venv-locateanything"

if ! command -v uv >/dev/null 2>&1; then
  echo "error: uv not found — install from https://docs.astral.sh/uv/"
  exit 1
fi

# Python 3.11+ for transformers 4.57.x
uv venv --python 3.11 "$VENV" --clear

# shellcheck disable=SC1091
source "$VENV/bin/activate"

uv pip install torch torchvision --index-url https://download.pytorch.org/whl/cu121
uv pip install \
  opencv-python-headless==4.11.0.86 \
  transformers==4.57.1 \
  "numpy>=1.25.0,<2" \
  Pillow==11.1.0 \
  peft \
  decord==0.6.0 \
  lmdb==1.7.5 \
  huggingface_hub \
  accelerate \
  bitsandbytes

echo "Created $VENV (uv, Python $(python -V))"
echo "Activate: source $VENV/bin/activate"
echo "Download: huggingface-cli download nvidia/LocateAnything-3B --local-dir $ROOT/models/LocateAnything-3B"
echo "Test:     python scripts/locateanything_prelabel.py --limit 3"

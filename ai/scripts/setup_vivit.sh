#!/usr/bin/env bash
# Isolated env for ViViT clip classification (separate from arc VLM).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
VENV="$ROOT/.venv-vivit"

python3 -m venv "$VENV"
# shellcheck disable=SC1091
source "$VENV/bin/activate"
pip install -U pip wheel
pip install \
  "torch>=2.1" \
  "torchvision>=0.16" \
  "transformers>=4.40" \
  "av>=12.0" \
  "numpy>=1.24" \
  "accelerate>=0.27"

echo ""
echo "ViViT env ready: $VENV"
echo "Next:"
echo "  source $VENV/bin/activate"
echo "  python scripts/build_vivit_manifest.py"
echo "  python scripts/train_vivit.py --epochs 5 --batch-size 2"
echo "  python scripts/vivit_infer.py path/to/clip_right.mp4 --json"

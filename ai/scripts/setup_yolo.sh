#!/usr/bin/env bash
# Isolated env for YOLO training and Label Studio ML backend (Python 3.11).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
VENV="$ROOT/.venv-yolo"

if ! command -v uv >/dev/null 2>&1; then
  echo "error: uv not found — install from https://docs.astral.sh/uv/"
  exit 1
fi

if [[ ! -d "$VENV" ]]; then
  echo "creating $VENV (Python 3.11) ..."
  uv venv --python 3.11 "$VENV"
fi
# shellcheck disable=SC1091
source "$VENV/bin/activate"
uv pip install -U pip wheel
# cu124 wheels match typical host drivers; bare "torch>=2.1" can pull cu132 (no GPU on older stacks).
uv pip install torch torchvision --index-url https://download.pytorch.org/whl/cu124
uv pip install \
  "ultralytics>=8.3" \
  "pillow>=10.0" \
  "redis>=5.0" \
  "rq>=2.0" \
  "label-studio-ml @ git+https://github.com/HumanSignal/label-studio-ml-backend.git@master"

echo ""
echo "YOLO env ready: $VENV"
echo "Next:"
echo "  source $VENV/bin/activate"
echo "  python scripts/export_labelstudio_to_yolo.py"
echo "  python scripts/train_yolo_section_insulator.py --epochs 80"
echo "  bash scripts/setup_yolo_ml_backend.sh"
echo "  bash scripts/start_yolo_ml_backend.sh"

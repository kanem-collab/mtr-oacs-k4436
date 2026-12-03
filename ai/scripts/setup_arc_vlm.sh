#!/usr/bin/env bash
# Create an isolated env for running MiniCPM-V locally on OPMS clips.
#
# MiniCPM-V 4.6 needs transformers>=5.7.0 (Python 3.10+), so we build a
# dedicated uv venv instead of touching the system Python (3.8/3.9).
#
# Driver here is 570 (CUDA 12.x capable), so we install the cu124 torch wheels.
# Video is decoded with PyAV (`av`) to avoid the torchcodec/CUDA issues noted
# in the MiniCPM-V README.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"
VENV_DIR=".venv-arc-vlm"

echo "[setup] creating uv venv ($VENV_DIR) with Python 3.11 ..."
uv venv --python 3.11 "$VENV_DIR"

echo "[setup] installing torch (cu124) ..."
uv pip install --python "$VENV_DIR/bin/python" \
  torch torchvision --index-url https://download.pytorch.org/whl/cu124

echo "[setup] installing transformers + deps ..."
uv pip install --python "$VENV_DIR/bin/python" \
  "transformers[torch]>=5.7.0" accelerate av pillow

echo "[setup] applying MiniCPM-V video-processor fix (enables --stack-frames > 1) ..."
"$VENV_DIR/bin/python" "$ROOT/ai/scripts/patch_minicpmv.py"

echo "[setup] done. Run a clip with:"
echo "  $VENV_DIR/bin/python ai/scripts/arc_vlm.py 'path/to/<event>_right.mp4'"
#!/usr/bin/env bash
# Pinned OpenCV for deterministic frame extraction across machines.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
VENV="$ROOT/.venv-frames"
PY="${VENV}/bin/python3"

if [[ ! -d "$VENV" ]]; then
  python3 -m venv "$VENV"
fi

"$PY" -m pip install -q -U pip
"$PY" -m pip install -q "opencv-python-headless==4.10.0.84" "numpy==1.24.4"

echo "venv: $VENV"
"$PY" -c "import cv2, numpy; print('opencv', cv2.__version__, 'numpy', numpy.__version__)"

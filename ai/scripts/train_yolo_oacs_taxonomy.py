#!/usr/bin/env python3
"""Moved to ai.pipeline.train.yolo — use: python -m ai.pipeline train taxonomy-class --class <id>"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from ai.pipeline.cli import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main(["train", "taxonomy-class", *sys.argv[1:]]))
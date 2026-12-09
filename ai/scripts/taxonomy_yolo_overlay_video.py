#!/usr/bin/env python3
"""Moved to ai.pipeline.demo.overlay — use: python -m ai.pipeline demo overlay"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from ai.pipeline.demo.overlay import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
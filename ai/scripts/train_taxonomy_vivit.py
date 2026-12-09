#!/usr/bin/env python3
"""Train ViViT on exported OACS taxonomy labels (20 classes)."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
MANIFEST = REPO_ROOT / "data" / "curated" / "taxonomy" / "vivit"
TRAIN = REPO_ROOT / "ai" / "scripts" / "train_vivit.py"
OUT = REPO_ROOT / "models" / "vivit-oacs-taxonomy-v1"


def main() -> int:
    cmd = [
        sys.executable,
        str(TRAIN),
        "--taxonomy",
        "--train-jsonl",
        str(MANIFEST / "train.jsonl"),
        "--val-jsonl",
        str(MANIFEST / "val.jsonl"),
        "--output-dir",
        str(OUT),
        *sys.argv[1:],
    ]
    return subprocess.call(cmd, cwd=str(REPO_ROOT / "ai" / "scripts"))


if __name__ == "__main__":
    raise SystemExit(main())
#!/usr/bin/env python3
"""Bake overlay MP4s for model_yolo_v2.1 demo samples (hero clips first: 2 and 5)."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PYTHON = REPO_ROOT / ".venv-yolo" / "bin" / "python"

# SAMPLE_<n>_<stem> under ai/models/demos/model_yolo_v2.1/
SAMPLES: list[tuple[int, str, str]] = [
    (2, "488094", "data/curated/clips/taxonomy_label/488094_right.mp4"),
    (5, "485688", "data/curated/clips/taxonomy_label/485688_right.mp4"),
    (1, "487333", "data/curated/clips/taxonomy_label/487333_left.mp4"),
    (3, "483376", "data/curated/clips/taxonomy_label/483376_left.mp4"),
    (4, "486857", "data/curated/clips/taxonomy_label/486857_right.mp4"),
]


def run_sample(sample_index: int, video_rel: str) -> int:
    video = REPO_ROOT / video_rel
    if not video.is_file():
        print(f"[skip] sample {sample_index}: missing {video}", flush=True)
        return 0
    cmd = [
        str(PYTHON),
        "-m",
        "ai.pipeline",
        "demo",
        "overlay",
        "--video",
        str(video),
        "--sample-index",
        str(sample_index),
        "--spark-dualhead",
        "--ohl-structure",
        "--force",
    ]
    print(f"[run] SAMPLE_{sample_index} ← {video_rel}", flush=True)
    proc = subprocess.run(cmd, cwd=REPO_ROOT)
    return proc.returncode


def main() -> int:
    only = {int(x) for x in sys.argv[1:] if x.isdigit()} if len(sys.argv) > 1 else None
    rc = 0
    for sample_index, _eid, video_rel in SAMPLES:
        if only is not None and sample_index not in only:
            continue
        code = run_sample(sample_index, video_rel)
        if code != 0:
            rc = code
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
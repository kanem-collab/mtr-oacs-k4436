"""20-class taxonomy for clip-level training (identified + false-positive)."""

from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "ai"))
from oacs_taxonomy import (  # noqa: E402
    FALSE_POSITIVE_CLASSES,
    IDENTIFIED_CLASSES,
)

# Single head: index 0..19 (identified first, then false-positive).
TAXONOMY_CLASSES: list[str] = [*IDENTIFIED_CLASSES, *FALSE_POSITIVE_CLASSES]
LABEL2ID: dict[str, int] = {name: i for i, name in enumerate(TAXONOMY_CLASSES)}
ID2LABEL: dict[int, str] = {i: name for name, i in LABEL2ID.items()}

CONTEXT_TO_EQUIPMENT_HINT: dict[str, str] = {
    "Overlap": "Overlap",
    "Neutral Section": "Phase break (neutral section)",
    "Section Insulator": "Section insulator",
}

DEFAULT_MODEL = "google/vivit-b-16x2-kinetics400"
DEFAULT_NUM_FRAMES = 32
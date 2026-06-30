"""Label vocabulary for OHL clip-level ViViT classification."""

from __future__ import annotations

# Folder context_label -> demo class name (Demo Test Plan §2.5).
CONTEXT_TO_DEMO: dict[str, str] = {
    "Overlap": "Overlap",
    "Neutral Section": "Phase Break",
    "Section Insulator": "Section Insulator",
}

DEMO_CLASSES: list[str] = ["Overlap", "Phase Break", "Section Insulator"]

LABEL2ID: dict[str, int] = {name: i for i, name in enumerate(DEMO_CLASSES)}
ID2LABEL: dict[int, str] = {i: name for name, i in LABEL2ID.items()}

DEFAULT_MODEL = "google/vivit-b-16x2-kinetics400"
DEFAULT_NUM_FRAMES = 32

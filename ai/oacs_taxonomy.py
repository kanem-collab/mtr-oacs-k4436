"""Contract taxonomy v0 — single source for class names and ids (PS §3.3.19, App. D/H)."""

from __future__ import annotations

IDENTIFIED_CLASSES: list[str] = [
    "Normal spark",
    "Spark",
    "Excessive spark",
    "Yellow flame",
    "Section insulator",
    "Overlap",
    "Phase break (neutral section)",
    "Arc — short duration",
    "Arc — long duration",
    "Arc — other",
]

FALSE_POSITIVE_CLASSES: list[str] = [
    "Tunnel paint / label",
    "Ceiling grid",
    "Black",
    "Lighting",
    "Star",
    "Cloud",
    "Sky",
    "Building",
    "Glare / reflection",
    "Other false positive",
]

IDENTIFIED_LABEL2ID: dict[str, int] = {name: i for i, name in enumerate(IDENTIFIED_CLASSES)}
IDENTIFIED_ID2LABEL: dict[int, str] = dict(enumerate(IDENTIFIED_CLASSES))

FALSE_POSITIVE_LABEL2ID: dict[str, int] = {
    name: i for i, name in enumerate(FALSE_POSITIVE_CLASSES) if name
}
ALL_TRAIN_LABELS_V1: list[str] = [
    *[f"id:{n}" for n in IDENTIFIED_CLASSES],
    *[f"fp:{n}" for n in FALSE_POSITIVE_CLASSES],
]
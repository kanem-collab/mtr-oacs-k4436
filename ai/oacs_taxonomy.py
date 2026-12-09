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

# Training paths / CLI: lowercase snake_case class ids. data.yaml `names` use IDENTIFIED_CLASSES strings.
IDENTIFIED_CLASS_IDS: list[str] = [
    "normal_spark",
    "spark",
    "excessive_spark",
    "yellow_flame",
    "section_insulator",
    "overlap",
    "phase_break_neutral_section",
    "arc_short_duration",
    "arc_long_duration",
    "arc_other",
]

IDENTIFIED_LABEL2ID: dict[str, int] = {name: i for i, name in enumerate(IDENTIFIED_CLASSES)}
IDENTIFIED_ID2LABEL: dict[int, str] = dict(enumerate(IDENTIFIED_CLASSES))
LABEL_TO_CLASS_ID: dict[str, str] = dict(zip(IDENTIFIED_CLASSES, IDENTIFIED_CLASS_IDS, strict=True))
CLASS_ID_TO_LABEL: dict[str, str] = dict(zip(IDENTIFIED_CLASS_IDS, IDENTIFIED_CLASSES, strict=True))

# Label Studio only: clip is not one of the 10 identified classes → queue for false-positive (10) training.
LS_FALSE_DETECTION_LABEL = "False detection"
LS_FALSE_DETECTION_CLASS_ID = "false_detection"

FALSE_POSITIVE_LABEL2ID: dict[str, int] = {
    name: i for i, name in enumerate(FALSE_POSITIVE_CLASSES) if name
}
ALL_TRAIN_LABELS_V1: list[str] = [
    *[f"id:{n}" for n in IDENTIFIED_CLASSES],
    *[f"fp:{n}" for n in FALSE_POSITIVE_CLASSES],
]
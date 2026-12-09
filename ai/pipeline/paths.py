"""Fixed paths for the OACS ML pipeline (all paths relative to repo root)."""

from __future__ import annotations

from pathlib import Path

PIPELINE_ROOT = Path(__file__).resolve().parent
AI_ROOT = PIPELINE_ROOT.parent
REPO_ROOT = AI_ROOT.parent

DATA = REPO_ROOT / "data"
LABELSTUDIO_DB = DATA / "labelstudio" / "label_studio.sqlite3"
TRAINING_ROOT = DATA / "training"

MODELS_PROD = REPO_ROOT / "models"
MODELS_EXPERIMENTS = AI_ROOT / "models"
DEMOS_DIR = MODELS_EXPERIMENTS / "demos"

TAXONOMY_YOLO_WEIGHTS = MODELS_EXPERIMENTS / "taxonomy-yolo"
SPARK_TIERS_DATA = TRAINING_ROOT / "spark_tiers"
SPARK_TIERS_WEIGHTS = MODELS_EXPERIMENTS / "spark-tiers-yolo"
SPARK_DUALHEAD_WEIGHTS = MODELS_EXPERIMENTS / "spark-dualhead-yolo" / "v2.1"
OHL_STRUCTURE_DATA = TRAINING_ROOT / "ohl_structure"
OHL_STRUCTURE_WEIGHTS = MODELS_EXPERIMENTS / "ohl-structure-yolo"
SECTION_INSULATOR_YOLO_DATA = DATA / "curated" / "yolo" / "section_insulator" / "data.yaml"
SECTION_INSULATOR_WEIGHTS = MODELS_PROD / "yolo-section-insulator"
LEGACY_SECTION_INSULATOR_WEIGHTS = SECTION_INSULATOR_WEIGHTS / "best.pt"

LEGACY_TRAINING_PATHS = (
    DATA / "curated" / "yolo" / "oacs_positive_classes",
    DATA / "curated" / "frames" / "taxonomy_label",
)
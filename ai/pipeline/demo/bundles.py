"""Demo output bundles — versioned by the training pipeline that produced the weights."""

from __future__ import annotations

# Folder: ai/models/demos/model_<bundle_id>/SAMPLE_<n>_<video_stem>/
YOLO_V1 = "yolo_v1"
YOLO_V2 = "yolo_v2"  # dual-head, bare recipe (early-stopped) — superseded
YOLO_V2_1 = "yolo_v2.1"  # dual-head, full 120-epoch recipe (letterbox + aug)
YOLO_LEGACY_SECTION_INSULATOR = "yolo_legacy_section_insulator"
YOLO_TAXONOMY_HEADS = "yolo_taxonomy_heads"

# Documented in ai/models/demos/README.md — bump id when training recipe / checkpoints change.
YOLO_V1_PIPELINE = {
    "export": "python -m ai.pipeline export taxonomy",
    "prepare": ["prepare spark-dataset", "prepare ohl-structure"],
    "train": ["train spark", "train ohl"],
    "backbone": "yolo11n.pt",
    "checkpoints": {
        "spark_tiers_nc3": "ai/models/spark-tiers-yolo/best.pt",
        "ohl_structure_nc2": "ai/models/ohl-structure-yolo/best.pt",
    },
}

# Dual-head spark (1-class detect + tier MLP) + optional same OHL checkpoint as v1.
# v2.1 = current recipe: letterbox + augmentation, full 120-epoch cosine schedule.
YOLO_V2_1_PIPELINE = {
    "export": "python -m ai.pipeline export taxonomy",
    "prepare": ["prepare spark-dataset"],
    "train": ["train spark-dualhead"],
    "backbone": "yolo11n.pt (layers 0–22) + fresh Detect nc=1",
    "checkpoints": {
        "spark_dualhead": "ai/models/spark-dualhead-yolo/v2.1/dualhead.pt",
        "ohl_structure_nc2": "ai/models/ohl-structure-yolo/best.pt",
    },
}


def resolve_demo_bundle_id(
    *,
    spark_multiclass: bool,
    spark_dualhead: bool,
    ohl_structure: bool,
    legacy_section_insulator: bool,
) -> str:
    """Map overlay flags → demo folder bundle (matches how weights were trained)."""
    if legacy_section_insulator:
        return YOLO_LEGACY_SECTION_INSULATOR
    if spark_dualhead:
        return YOLO_V2_1
    if spark_multiclass or ohl_structure:
        return YOLO_V1
    return YOLO_TAXONOMY_HEADS


def demo_model_dir_name(bundle_id: str) -> str:
    return f"model_{bundle_id}"
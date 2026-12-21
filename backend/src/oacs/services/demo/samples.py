"""The December demo: five model_yolo_v2.1 samples shown in the alarm queue (demoCatalog.ts)."""

import os
import re
from dataclasses import dataclass
from typing import Any

from oacs.services.demo.js import get
from oacs.services.demo.paths import DemoPaths

DEMO_V21_MODEL = "model_yolo_v2.1"

_DEMO_ROOT = f"ai/models/demos/{DEMO_V21_MODEL}"
_CLIP = "data/curated/clips/taxonomy_label"


@dataclass(frozen=True)
class DemoSample:
    event_id: str
    sample_name: str
    source_left: str | None
    source_right: str | None
    overlay_left: str | None
    overlay_right: str | None
    primary_view: str


def _sample(event_id: str, number: int, view: str) -> DemoSample:
    name = f"SAMPLE_{number}_{event_id}_{view}"
    overlay = f"{_DEMO_ROOT}/{name}/{event_id}_{view}_overlay.mp4"
    return DemoSample(
        event_id=event_id,
        sample_name=name,
        source_left=f"{_CLIP}/{event_id}_left.mp4",
        source_right=f"{_CLIP}/{event_id}_right.mp4",
        overlay_left=overlay if view == "left" else None,
        overlay_right=overlay if view == "right" else None,
        primary_view=view,
    )


DEMO_V21_SAMPLES = (
    _sample("487333", 1, "left"),
    _sample("488094", 2, "right"),
    _sample("483376", 3, "left"),
    _sample("486857", 4, "right"),
    _sample("485688", 5, "right"),
)
_BY_EVENT = {s.event_id: s for s in DEMO_V21_SAMPLES}

_MP4 = re.compile(r"\.mp4\Z", re.IGNORECASE)


def sample_for_event(event_id: Any) -> DemoSample | None:
    return _BY_EVENT.get(event_id) if isinstance(event_id, str) else None


def _asset_info(paths: DemoPaths, rel: str | None) -> dict[str, Any]:
    if not rel:
        return {"path": None, "size_bytes": 0, "is_zero_byte": False, "exists": False}
    abs_path = paths.resolve(rel)
    if not paths.inside_repo(abs_path) or not os.path.exists(abs_path):
        return {"path": rel, "size_bytes": 0, "is_zero_byte": False, "exists": False}
    st = os.stat(abs_path)
    return {
        "path": rel,
        "size_bytes": st.st_size,
        "is_zero_byte": st.st_size == 0,
        "exists": os.path.isfile(abs_path),
    }


def apply_demo_sample(paths: DemoPaths, rec: dict[str, Any]) -> dict[str, Any]:
    """Merge a demo sample's paths into its catalog row (sources, and overlays in metadata)."""
    spec = sample_for_event(rec.get("event_id"))
    if spec is None:
        return rec
    left_mp4, right_mp4 = spec.source_left, spec.source_right
    left_jpg = _MP4.sub(".jpg", left_mp4, count=1) if left_mp4 is not None else None
    right_jpg = _MP4.sub(".jpg", right_mp4, count=1) if right_mp4 is not None else None

    out = dict(rec)
    out["left_mp4"] = left_mp4
    out["right_mp4"] = right_mp4
    out["left_jpg"] = (
        left_jpg if left_jpg and os.path.exists(paths.resolve(left_jpg)) else get(rec, "left_jpg")
    )
    out["right_jpg"] = (
        right_jpg
        if right_jpg and os.path.exists(paths.resolve(right_jpg))
        else get(rec, "right_jpg")
    )
    out["assets"] = {
        "left_mp4": _asset_info(paths, left_mp4),
        "right_mp4": _asset_info(paths, right_mp4),
        "left_jpg": _asset_info(paths, left_jpg),
        "right_jpg": _asset_info(paths, right_jpg),
    }
    left, right = _asset_info(paths, left_mp4), _asset_info(paths, right_mp4)
    out["media_complete"] = (
        left["exists"]
        and not left["is_zero_byte"]
        and right["exists"]
        and not right["is_zero_byte"]
    )
    metadata = rec.get("metadata")
    merged = dict(metadata) if isinstance(metadata, dict) else {}
    merged["in_alarm_queue"] = True
    merged["alarm_queue_batch_id"] = "demo-v21-samples"
    merged["demo_model"] = DEMO_V21_MODEL
    merged["demo_sample"] = spec.sample_name
    merged["demo_primary_view"] = spec.primary_view
    merged["playback_mp4"] = {"left": spec.overlay_left, "right": spec.overlay_right}
    out["metadata"] = merged
    return out

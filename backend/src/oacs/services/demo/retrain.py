"""A reviewer's verdict on one detection (retrain.ts handleDetectionVerdict).

An incorrect detection is queued for the next training batch, and its raw clip is sent to
Label Studio so a reviewer can correct it.
"""

import os
from typing import Any

from oacs.services.demo import js
from oacs.services.demo.clips import extract_raw_detection_clip, video_url_for_label_studio
from oacs.services.demo.js import get
from oacs.services.demo.label_studio import import_configured, import_label_task
from oacs.services.demo.paths import DemoPaths

LS_UNAVAILABLE = "Label Studio import unavailable — run ai/scripts/setup_labelstudio_taxonomy.sh"


def _file_exists(paths: DemoPaths, rel: Any) -> bool:
    if not js.truthy(rel) or not isinstance(rel, str):
        return False
    abs_path = paths.resolve(rel)
    return (
        paths.inside_repo(abs_path) and os.path.exists(abs_path) and os.stat(abs_path).st_size > 0
    )


def _raw_mp4_for_side(paths: DemoPaths, event: dict[str, Any], side: str) -> str | None:
    rel = get(event, "left_mp4" if side == "left" else "right_mp4")
    return rel if _file_exists(paths, rel) else None


def _record(
    status: str,
    queued_at: str,
    project_id: Any,
    project_title: Any,
    error: Any,
    task_id: Any = None,
) -> dict[str, Any]:
    return {
        "status": status,
        "queued_at": queued_at,
        "task_id": task_id,
        "label_studio_project_id": project_id,
        "label_studio_project_title": project_title,
        "label_studio_error": error,
    }


def _append_line(path: str, row: dict[str, Any]) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a", encoding="utf-8", newline="") as f:
        f.write(js.stringify(row) + "\n")


async def handle_detection_verdict(
    paths: DemoPaths,
    event: dict[str, Any],
    target: dict[str, Any],
    reviewer: str,
    project_id: Any,
    project_title: Any,
) -> dict[str, Any] | None:
    """None for a correct detection; otherwise the retrain record (queued, or sent to LS)."""
    if target["verdict"] == "correct":
        return None

    queued_at = js.iso_now()
    event_id = get(event, "event_id")
    source = _raw_mp4_for_side(paths, event, target["side"])
    clip_rel = (
        await extract_raw_detection_clip(
            paths,
            event_id=event_id,
            detection_id=target["detection_id"],
            start_ms=target["start_ms"],
            end_ms=target["end_ms"],
            source_mp4_rel=source,
        )
        if source
        else None
    )

    _append_line(
        paths.retrain_batch_jsonl,
        {
            "event_id": event_id,
            "detection_id": target["detection_id"],
            "side": target["side"],
            "segment_start_ms": target["start_ms"],
            "segment_end_ms": target["end_ms"],
            "reviewer": reviewer,
            "flagged_at": queued_at,
            "reason": "reviewer_marked_incorrect_detection",
            "batch": "next",
            "clip_mp4": clip_rel,
            "left_mp4": get(event, "left_mp4"),
            "right_mp4": get(event, "right_mp4"),
        },
    )

    if not clip_rel:
        return _record(
            "queued", queued_at, project_id, project_title, "could not extract raw segment clip"
        )
    if not js.truthy(project_id):
        return _record("queued", queued_at, None, project_title, "no Label Studio project selected")
    if not import_configured(paths):
        return _record("queued", queued_at, project_id, project_title, LS_UNAVAILABLE)

    side = target["side"]
    window = (
        f"{side} · {js.to_fixed(target['start_ms'] / 1000, 2)}s\u2013"
        f"{js.to_fixed(target['end_ms'] / 1000, 2)}s"
    )
    try:
        task_id, error = await import_label_task(
            paths,
            project_id,
            {
                "event_id": event_id,
                "task_key": f"{js.to_string(event_id)}:{target['detection_id']}",
                "camera_side": side,
                "video": video_url_for_label_studio(paths, clip_rel),
                "fps": 25,
                "label_target": "Review this clip and annotate.",
                "model_summary": "",
                "model_hint": "",
                "arc_window": window,
            },
        )
    except Exception as exc:
        return _record("queued", queued_at, project_id, project_title, str(exc))
    if error:
        return _record("queued", queued_at, project_id, project_title, error)
    return _record("sent", queued_at, project_id, project_title, None, task_id)

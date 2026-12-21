"""Send one camera window of an alarm to Label Studio, or reuse its task (labelWindow.ts)."""

from typing import Any

from oacs.services.demo import js
from oacs.services.demo.clips import extract_raw_detection_clip, video_url_for_label_studio
from oacs.services.demo.js import get
from oacs.services.demo.label_studio import (
    WindowTaskKey,
    find_window_task,
    import_configured,
    import_label_task,
    label_studio_url,
    list_projects,
)
from oacs.services.demo.paths import DemoPaths
from oacs.services.demo.retrain import LS_UNAVAILABLE


async def open_window_in_label_studio(
    paths: DemoPaths,
    event: dict[str, Any],
    *,
    side: str,
    start_ms: float,
    end_ms: float,
    detection_id: str | None,
    project_id: float | None,
) -> dict[str, Any]:
    """The task for this window: made now, or the one made before (``reused``)."""
    url = label_studio_url(paths)
    start = js.js_max(0, js.js_round(start_ms))
    end = js.js_round(end_ms)

    def fail(error: str, project: Any = None) -> dict[str, Any]:
        return {
            "task_id": None,
            "project_id": project,
            "label_studio_url": url,
            "reused": False,
            "error": error,
        }

    if end <= start:
        return fail("end_ms must be after start_ms")
    if project_id is not None and not js.is_integer(project_id):
        return fail("label_studio_project_id must be a whole number")
    if not import_configured(paths):
        return fail(LS_UNAVAILABLE)

    project = (
        project_id if project_id is not None else (await list_projects(paths))["default_project_id"]
    )
    if project is None:
        return fail("no Label Studio project to send to")

    detection = js.trim(detection_id) if detection_id is not None else ""
    detection = detection or (f"{side}-{js.number_to_string(start)}-{js.number_to_string(end)}")
    event_id = get(event, "event_id")
    key = WindowTaskKey(
        event_id=event_id, side=side, detection_id=detection, start_ms=start, end_ms=end
    )

    existing = await find_window_task(paths, key, project)
    if existing:
        return {
            "task_id": get(existing, "taskId"),
            "project_id": get(existing, "projectId"),
            "label_studio_url": url,
            "reused": True,
            "error": None,
        }

    source = get(event, "left_mp4" if side == "left" else "right_mp4")
    if not js.truthy(source):
        return fail(f"no {side} camera video for this alarm", project)
    clip = await extract_raw_detection_clip(
        paths,
        event_id=event_id,
        detection_id=detection,
        start_ms=start,
        end_ms=end,
        source_mp4_rel=source,
    )
    if not clip:
        return fail("could not cut the clip for this window", project)

    try:
        video = video_url_for_label_studio(paths, clip)
    except Exception as exc:
        return fail(str(exc), project)

    task_id, error = await import_label_task(
        paths,
        project,
        {
            "event_id": event_id,
            "task_key": f"{js.to_string(event_id)}:{side}:{detection}",
            "camera_side": side,
            "detection_id": detection,
            "clip_start_ms": start,
            "clip_end_ms": end,
            "video": video,
            "fps": 25,
            "arc_window": f"{side} camera · {js.to_fixed(start / 1000, 2)}s\u2013"
            f"{js.to_fixed(end / 1000, 2)}s",
        },
    )
    if error:
        return fail(error, project)
    return {
        "task_id": task_id,
        "project_id": project,
        "label_studio_url": url,
        "reused": False,
        "error": None,
    }

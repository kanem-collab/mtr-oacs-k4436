"""A reviewer's work on one event: detection verdicts, the label, arc segments and comments.

POST /events/{id}/verdict, PUT /events/{id}/label, PUT /events/{id}/segments,
POST /events/{id}/comments. Each answers with the event as it now is.
"""

import math
from typing import Any

from fastapi import APIRouter, Request, Response

from oacs.api.demo._http import (
    DEFAULT_REVIEWER,
    NOT_FOUND,
    BodyError,
    Paths,
    Store,
    error,
    js_json,
    read_body,
)
from oacs.api.deps import require_permission
from oacs.services.auth.permissions import Permission
from oacs.services.demo import js
from oacs.services.demo.js import coalesce, get, or_
from oacs.services.demo.label_studio import list_projects
from oacs.services.demo.retrain import handle_detection_verdict

router = APIRouter(dependencies=[require_permission(Permission.ALARMS_REVIEW)])


async def _body(request: Request) -> Any:
    return await read_body(request)


def _detection_ok(detection: Any) -> bool:
    return (
        js.truthy(detection)
        and isinstance(get(detection, "detection_id"), str)
        and get(detection, "side") in ("left", "right")
        and js.is_finite(js.to_number(get(detection, "start_ms")))
        and js.is_finite(js.to_number(get(detection, "end_ms")))
    )


@router.post("/events/{event_id}/verdict")
async def verdict(event_id: str, request: Request, store: Store, paths: Paths) -> Response:
    """Mark one AI detection correct or incorrect. An incorrect one is queued for retraining
    and its clip sent to Label Studio (the default project unless one is chosen)."""
    try:
        body = await _body(request)
    except BodyError as exc:
        return error(exc.status_code, exc.message)
    decision = get(body, "verdict")
    if decision not in ("correct", "incorrect"):
        return error(400, "verdict must be correct or incorrect")
    detection = get(body, "detection")
    if not _detection_ok(detection):
        return error(
            400,
            "detection required: { detection_id, side, start_ms, end_ms } in source video time",
        )
    reviewer = js.to_string(or_(get(body, "reviewer"), DEFAULT_REVIEWER))
    existing = store.get_view(event_id)
    if existing is None:
        return error(404, NOT_FOUND)

    catalog = await list_projects(paths)
    project_id: Any = None
    project_title: Any = None
    raw_id = get(body, "label_studio_project_id")
    if not js.nullish(raw_id) and raw_id != "":
        wanted = js.to_number(raw_id)
        match = next((p for p in catalog["projects"] if p["id"] == wanted), None)
        if match:
            project_id, project_title = match["id"], match["title"]
    default_id = catalog["default_project_id"]
    if project_id is None and default_id is not None:
        project_id = default_id
        match = next((p for p in catalog["projects"] if p["id"] == default_id), None)
        project_title = coalesce(
            match["title"] if match else None, catalog["default_project_title"]
        )

    target = {
        "detection_id": detection["detection_id"],
        "side": detection["side"],
        "start_ms": _number(get(detection, "start_ms")),
        "end_ms": _number(get(detection, "end_ms")),
        "verdict": decision,
    }
    retrain = await handle_detection_verdict(
        paths, existing, target, reviewer, project_id, project_title
    )
    total = js.to_number(get(body, "total_ai_detections"))
    total_ai = int(total) if math.isfinite(total) and total > 0 else None
    view = await store.record_verdict(event_id, target, reviewer, retrain, total_ai)
    return error(404, NOT_FOUND) if view is None else js_json(view)


def _number(value: Any) -> Any:
    n = js.to_number(value)
    return int(n) if n.is_integer() and abs(n) < 2**53 else n


@router.put("/events/{event_id}/label")
async def set_label(event_id: str, request: Request, store: Store) -> Response:
    """Set or clear (``human_label: null``) the event's label."""
    try:
        body = await _body(request)
    except BodyError as exc:
        return error(exc.status_code, exc.message)
    view = await store.set_label(
        event_id,
        coalesce(get(body, "human_label"), None),
        or_(get(body, "reviewer"), DEFAULT_REVIEWER),
    )
    return error(404, NOT_FOUND) if view is None else js_json(view)


@router.put("/events/{event_id}/segments")
async def set_segments(event_id: str, request: Request, store: Store) -> Response:
    """Replace the event's arc segments (``{segments: [{start_ms, end_ms, view, ...}]}``)."""
    try:
        body = await _body(request)
    except BodyError as exc:
        return error(exc.status_code, exc.message)
    segments = get(body, "segments")
    if not isinstance(segments, list):
        return error(400, "segments must be an array")
    view = await store.set_segments(
        event_id, segments, or_(get(body, "reviewer"), DEFAULT_REVIEWER)
    )
    return error(404, NOT_FOUND) if view is None else js_json(view)


@router.post("/events/{event_id}/comments")
async def add_comment(event_id: str, request: Request, store: Store) -> Response:
    """Add a comment (``{text, author}``)."""
    try:
        body = await _body(request)
    except BodyError as exc:
        return error(exc.status_code, exc.message)
    text = get(body, "text")
    if not js.truthy(text) or not js.trim(js.to_string(text)):
        return error(400, "text required")
    view = await store.add_comment(
        event_id, or_(get(body, "author"), DEFAULT_REVIEWER), js.trim(js.to_string(text))
    )
    return error(404, NOT_FOUND) if view is None else js_json(view)

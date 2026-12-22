"""The demo event list, one event, deleting one, and its Label Studio window and corrections.

GET /events, GET /events/{id}, DELETE /events/{id}, POST /events/{id}/label-studio-window,
GET /events/{id}/corrections, GET /label-studio/projects.
"""

from fastapi import APIRouter, Request, Response

from oacs.api.demo._http import (
    DEFAULT_REVIEWER,
    NOT_FOUND,
    BodyError,
    Paths,
    Query,
    Store,
    error,
    js_json,
    read_body,
)
from oacs.api.deps import require_permission
from oacs.services.auth.permissions import Permission
from oacs.services.demo import js
from oacs.services.demo.js import get
from oacs.services.demo.label_studio import label_studio_url, list_projects, read_corrections
from oacs.services.demo.label_window import open_window_in_label_studio
from oacs.services.demo.queue import list_events

router = APIRouter()


@router.get("/events", dependencies=[require_permission(Permission.ALARMS_VIEW)])
async def events(store: Store, q: Query) -> Response:
    """Events newest first, filtered and a page at a time: ``{total, page, pageSize, items}``.

    Only events in the alarm queue unless ``catalog=all``. Filters: search, context,
    status, completeness, ohl, spark, prediction, human_label, hasArc, dateFrom, dateTo.
    Sort with sortField and sortOrder (ascend or descend).
    """
    return js_json(list_events(store.all_views(), q))


@router.get("/events/{event_id}", dependencies=[require_permission(Permission.ALARMS_VIEW)])
async def event(event_id: str, store: Store) -> Response:
    """One event with its AI results, label, segments and comments."""
    view = store.get_view(event_id)
    return error(404, NOT_FOUND) if view is None else js_json(view)


@router.delete("/events/{event_id}", dependencies=[require_permission(Permission.ALARMS_DELETE)])
async def delete_event(event_id: str, store: Store) -> Response:
    """Remove an event and its labels, segments, comments and AI results from the files."""
    if not await store.delete_event(event_id, DEFAULT_REVIEWER):
        return error(404, NOT_FOUND)
    return js_json({"ok": True, "event_id": event_id})


@router.post(
    "/events/{event_id}/label-studio-window",
    dependencies=[require_permission(Permission.ALARMS_REVIEW)],
)
async def label_studio_window(
    event_id: str, request: Request, store: Store, paths: Paths
) -> Response:
    """Send one camera window to Label Studio as a task, or reuse the task made for it."""
    view = store.get_view(event_id)
    if view is None:
        return error(404, NOT_FOUND)
    try:
        body = await read_body(request)
    except BodyError as exc:
        return error(exc.status_code, exc.message)
    side = get(body, "side")
    start_ms = js.to_number(get(body, "start_ms"))
    end_ms = js.to_number(get(body, "end_ms"))
    if side not in ("left", "right") or not js.is_finite(start_ms) or not js.is_finite(end_ms):
        return error(400, "side (left or right), start_ms and end_ms are required")
    project_raw = get(body, "label_studio_project_id")
    detection_id = get(body, "detection_id")
    result = await open_window_in_label_studio(
        paths,
        view,
        side=side,
        start_ms=start_ms,
        end_ms=end_ms,
        detection_id=detection_id if isinstance(detection_id, str) else None,
        project_id=None
        if js.nullish(project_raw) or project_raw == ""
        else js.to_number(project_raw),
    )
    return js_json(result)


@router.get(
    "/events/{event_id}/corrections", dependencies=[require_permission(Permission.ALARMS_VIEW)]
)
async def corrections(event_id: str, store: Store, paths: Paths) -> Response:
    """What reviewers saved in Label Studio for this event."""
    if not store.has_event(event_id):
        return error(404, NOT_FOUND)
    return js_json(
        {
            "label_studio_url": label_studio_url(paths),
            "corrections": await read_corrections(paths, event_id),
        }
    )


@router.get("/label-studio/projects", dependencies=[require_permission(Permission.ALARMS_VIEW)])
async def label_studio_projects(paths: Paths) -> Response:
    """Label Studio projects a detection can be sent to, and the default one."""
    return js_json(await list_projects(paths))

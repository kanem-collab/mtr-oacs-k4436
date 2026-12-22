"""Downloads: GET /exports/{name} and GET /events/{id}/equipment-detections/export."""

from fastapi import APIRouter, Response

from oacs.api.demo._http import DEFAULT_REVIEWER, NOT_FOUND, Paths, Query, Store, error
from oacs.api.deps import require_permission
from oacs.services.auth.permissions import Permission
from oacs.services.demo import js
from oacs.services.demo.exports import EXPORT_NAMES, generate_export, persist_export

router = APIRouter(dependencies=[require_permission(Permission.DATA_EXPORT)])


def _download(body: str, content_type: str, filename: str) -> Response:
    # Express's res.send adds the charset to a string body's type.
    return Response(
        content=body.encode("utf-8"),
        media_type=f"{content_type}; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/exports/{name}")
async def export(name: str, q: Query, store: Store, paths: Paths) -> Response:
    """A training or review export, also saved under data/curated/exports.

    ``filter`` (true_arc_clips.csv only): true_arc (default), any_segment or labelled_no_arc.
    """
    if name not in EXPORT_NAMES:
        return error(404, "unknown export")
    result = generate_export(name, store.all_views(), q.get("filter", js.UNDEFINED))
    persist_export(paths, result)
    await store.log({"actor": DEFAULT_REVIEWER, "action": "export", "detail": name})
    return _download(result.body, result.content_type, result.filename)


@router.get("/events/{event_id}/equipment-detections/export")
async def equipment_detections_export(event_id: str, store: Store) -> Response:
    """One event's section insulator and neutral section detections, as a JSON file."""
    view = store.get_view(event_id)
    if view is None:
        return error(404, NOT_FOUND)
    body = js.stringify(view["equipment_detection"], indent=2) + "\n"
    await store.log(
        {
            "actor": DEFAULT_REVIEWER,
            "action": "export_equipment_detection",
            "event_id": view["event_id"],
        }
    )
    return _download(
        body, "application/json", f"{js.to_string(view['event_id'])}_equipment_detections.json"
    )

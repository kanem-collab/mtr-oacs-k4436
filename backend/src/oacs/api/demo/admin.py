"""The alarm queue and the staged batch: what goes into the queue, and catalog reloads.

POST /admin/demo-alarm-queue, POST /admin/clear-alarm-queue, POST /admin/batch-ai-detection,
GET /admin/batch-ai-detection-status, GET and PATCH /admin/alarm-queue-staging/{batch_id},
POST /admin/alarm-queue-staging/{batch_id}/import, POST /admin/reload-ai-jsonl,
POST /admin/rescan.
"""

import re
from typing import Any

from fastapi import APIRouter, Request, Response

from oacs.api.demo._http import Actor, Ai, BodyError, error, js_json, read_body
from oacs.api.deps import require_permission
from oacs.services.auth.permissions import Permission
from oacs.services.demo import js
from oacs.services.demo.ai_jobs import error_message
from oacs.services.demo.js import get, truthy
from oacs.services.demo.label_studio import run_process
from oacs.services.demo.samples import DEMO_V21_SAMPLES

router = APIRouter()

_DIGITS = re.compile(r"[0-9]+")
BATCH_NOT_FOUND = "batch not found"


async def _body(request: Request) -> Any:
    return await read_body(request)


@router.post("/admin/demo-alarm-queue", dependencies=[require_permission(Permission.DEMO_MAINTAIN)])
async def demo_alarm_queue(request: Request, ai: Ai, actor: Actor) -> Response:
    """Reset the queue to the five demo v2.1 samples (rewrites events.jsonl)."""
    try:
        await _body(request)
    except BodyError as exc:
        return error(exc.status_code, exc.message)
    event_ids = [s.event_id for s in DEMO_V21_SAMPLES]
    try:
        result = await ai.store.configure_demo_v21_alarm_queue()
        await ai.store.log(
            {
                "actor": actor,
                "action": "demo_alarm_queue",
                "detail": f"{result['queue_size']} events: {', '.join(event_ids)}",
            }
        )
    except Exception as exc:
        return js_json({"ok": False, "error": error_message(exc)}, 500)
    return js_json({"ok": True, **result, "event_ids": event_ids})


@router.post(
    "/admin/clear-alarm-queue", dependencies=[require_permission(Permission.DEMO_MAINTAIN)]
)
async def clear_alarm_queue(request: Request, ai: Ai, actor: Actor) -> Response:
    """Take every event out of the alarm queue."""
    try:
        await _body(request)
    except BodyError as exc:
        return error(exc.status_code, exc.message)
    try:
        result = await ai.store.clear_alarm_queue()
        await ai.store.log(
            {
                "actor": actor,
                "action": "clear_alarm_queue",
                "detail": f"{result['cleared']} catalog row(s)",
            }
        )
    except Exception as exc:
        return js_json({"ok": False, "error": error_message(exc)}, 500)
    return js_json({"ok": True, **result})


def _limit(raw: Any) -> float | None:
    if isinstance(raw, int | float) and not isinstance(raw, bool) and raw > 0:
        return float(raw)
    if isinstance(raw, str) and _DIGITS.fullmatch(raw):
        return float(int(raw))
    return None


@router.post("/admin/batch-ai-detection", dependencies=[require_permission(Permission.ML_RUN)])
async def batch_ai_detection(request: Request, ai: Ai, actor: Actor) -> Response:
    """Score catalog events into a staging batch in the background (spark and OHL by default,
    VLM with ``vlm: true``; ``limit``, ``reanalyze``). Live AI files stay as they are until
    the batch is imported."""
    try:
        body = await _body(request)
    except BodyError as exc:
        return error(exc.status_code, exc.message)
    if ai.batch_job["running"]:
        return js_json({"ok": False, "error": "Batch AI detection already running"}, 409)
    try:
        started = ai.start_batch(
            run_spark=get(body, "spark") is not False,
            run_equipment=get(body, "equipment") is not False,
            run_vlm=get(body, "vlm") is True,
            reanalyze=get(body, "reanalyze") is True,
            actor=actor,
            limit=_limit(get(body, "limit")),
        )
    except Exception as exc:
        return js_json({"ok": False, "error": error_message(exc)}, 409)
    return js_json({"ok": True, "started": True, **started})


@router.get(
    "/admin/batch-ai-detection-status", dependencies=[require_permission(Permission.ML_VIEW)]
)
async def batch_ai_detection_status(ai: Ai) -> Response:
    """The batch run, and the newest staging batch on disk."""
    latest = ai.staging.latest()
    latest_id = js.coalesce(get(latest, "batch_id"), ai.batch_job["batch_id"])
    return js_json({**ai.batch_job, "latest_batch_id": latest_id})


@router.get(
    "/admin/alarm-queue-staging/{batch_id}", dependencies=[require_permission(Permission.ML_VIEW)]
)
async def staging_batch(batch_id: str, ai: Ai) -> Response:
    """A staging batch: its options, progress and one row per event."""
    batch = ai.staging.read(batch_id)
    return error(404, BATCH_NOT_FOUND) if batch is None else js_json(batch)


@router.patch(
    "/admin/alarm-queue-staging/{batch_id}",
    dependencies=[require_permission(Permission.DATA_IMPORT)],
)
async def update_staging_batch(batch_id: str, request: Request, ai: Ai) -> Response:
    """Choose which events to import: ``{selections: [{event_id, selected}]}``."""
    try:
        body = await _body(request)
    except BodyError as exc:
        return error(exc.status_code, exc.message)
    selections = get(body, "selections")
    if not isinstance(selections, list):
        return error(400, "selections[] required")
    batch = ai.staging.read(batch_id)
    if batch is None:
        return error(404, BATCH_NOT_FOUND)
    for sel in selections:
        event_id = get(sel, "event_id")
        if js.nullish(event_id):
            continue
        updated = ai.staging.update_selection(
            batch_id, js.to_string(event_id), truthy(get(sel, "selected"))
        )
        batch = updated if updated is not None else batch
    return js_json(batch)


@router.post(
    "/admin/alarm-queue-staging/{batch_id}/import",
    dependencies=[require_permission(Permission.DATA_IMPORT)],
)
async def import_staging_batch(batch_id: str, request: Request, ai: Ai, actor: Actor) -> Response:
    """Put the batch's selected events in the alarm queue with their staged AI results
    (``mode: "replace"`` also takes every other event out of the queue)."""
    try:
        body = await _body(request)
    except BodyError as exc:
        return error(exc.status_code, exc.message)
    mode = "replace" if get(body, "mode") == "replace" else "merge"
    try:
        result = await ai.import_staging(batch_id, mode, actor)
    except Exception as exc:
        return error(400, error_message(exc))
    return js_json({"ok": True, **result})


@router.post("/admin/reload-ai-jsonl", dependencies=[require_permission(Permission.DEMO_MAINTAIN)])
async def reload_ai_jsonl(request: Request, ai: Ai) -> Response:
    """Read spark_predictions.jsonl and equipment_detections.jsonl again from disk."""
    try:
        await _body(request)
    except BodyError as exc:
        return error(exc.status_code, exc.message)
    ai.store.reload_ai_results()
    return js_json({"ok": True})


@router.post("/admin/rescan", dependencies=[require_permission(Permission.DEMO_MAINTAIN)])
async def rescan(request: Request, ai: Ai, actor: Actor) -> Response:
    """Rebuild the event catalog from the media folders (ai/scripts/build_event_catalog.py),
    then read every file again."""
    try:
        await _body(request)
    except BodyError as exc:
        return error(exc.status_code, exc.message)
    status, out, err = await run_process(
        "python3", [ai.paths.importer_script], cwd=ai.paths.repo_root
    )
    if status is None:
        return js_json({"ok": False, "error": f"Error: spawn python3 {err}"}, 500)
    if status != 0:
        return js_json({"ok": False, "output": js.trim(out), "error": js.trim(err)}, 500)
    ai.store.reload()
    await ai.store.log({"actor": actor, "action": "rescan", "detail": js.trim(out)})
    return js_json({"ok": True, "output": js.trim(out), "events": len(ai.store.catalog)})

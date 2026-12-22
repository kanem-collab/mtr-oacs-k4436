"""Retraining and the holding area.

GET /admin/retrain-status, PUT /admin/retrain-schedule, POST /admin/retrain-now;
GET /admin/holding, PUT /admin/holding/threshold, POST /admin/holding/scan,
POST /admin/holding, DELETE /admin/holding/{event_id}, POST /admin/holding/release.
"""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request, Response

from oacs.api.demo._http import (
    DEFAULT_REVIEWER,
    BodyError,
    Store,
    error,
    js_json,
    read_body,
)
from oacs.api.deps import require_permission
from oacs.services.auth.permissions import Permission
from oacs.services.demo import js
from oacs.services.demo.holding import Holding
from oacs.services.demo.js import get
from oacs.services.demo.retrain_jobs import Retraining

router = APIRouter()


def get_retraining(request: Request) -> Retraining:
    retraining: Retraining = request.app.state.demo_retraining
    return retraining


def get_holding(request: Request) -> Holding:
    holding: Holding = request.app.state.demo_holding
    return holding


Retrain = Annotated[Retraining, Depends(get_retraining)]
Held = Annotated[Holding, Depends(get_holding)]


async def _body(request: Request) -> Any:
    return await read_body(request)


# ---------------------------------------------------------------- retraining


@router.get("/admin/retrain-status", dependencies=[require_permission(Permission.ML_VIEW)])
async def retrain_status(store: Store, retrain: Retrain) -> Response:
    """The schedule, the last training run, label readiness and per-class coverage."""
    return js_json(retrain.status(store.all_views()))


@router.put("/admin/retrain-schedule", dependencies=[require_permission(Permission.ML_TRAIN)])
async def retrain_schedule(request: Request, store: Store, retrain: Retrain) -> Response:
    """Change the schedule (``enabled``, ``interval_days``, ``min_verified_labels``,
    ``run_when_ready``); answers the new status."""
    try:
        body = js.coalesce(await _body(request), {})
    except BodyError as exc:
        return error(exc.status_code, exc.message)
    current = retrain.read_schedule()
    spread = dict(body) if isinstance(body, dict) else {str(i): v for i, v in enumerate(body)}
    merged = {
        **current,
        **spread,
        "interval_days": js.coalesce(get(body, "interval_days"), current["interval_days"]),
        "min_verified_labels": js.coalesce(
            get(body, "min_verified_labels"), current["min_verified_labels"]
        ),
    }
    if js.less_than(merged["interval_days"], 1) or js.less_than(merged["min_verified_labels"], 1):
        return error(400, "interval_days and min_verified_labels must be >= 1")
    retrain.write_schedule(merged)
    return js_json(retrain.status(store.all_views()))


@router.post("/admin/retrain-now", dependencies=[require_permission(Permission.ML_TRAIN)])
async def retrain_now(request: Request, retrain: Retrain) -> Response:
    """Start a training run now (``smoke: true`` for a quick check; ``classes`` to limit it)."""
    try:
        body = await _body(request)
    except BodyError as exc:
        return error(exc.status_code, exc.message)
    classes = get(body, "classes")
    try:
        job = await retrain.start(
            smoke=get(body, "smoke") is True,
            classes=[js.to_string(c) for c in classes] if isinstance(classes, list) else None,
            triggered_by="manual",
        )
    except RuntimeError as exc:
        return js_json({"ok": False, "error": str(exc)}, 409)
    return js_json({"ok": True, "job": job})


# ---------------------------------------------------------------- holding


@router.get("/admin/holding", dependencies=[require_permission(Permission.ML_VIEW)])
async def holding(held: Held) -> Response:
    """Held events by group, and the group size that makes a group ready to release."""
    return js_json(held.state())


@router.put("/admin/holding/threshold", dependencies=[require_permission(Permission.ML_TRAIN)])
async def holding_threshold(request: Request, held: Held) -> Response:
    try:
        body = await _body(request)
    except BodyError as exc:
        return error(exc.status_code, exc.message)
    n = js.to_number(get(body, "threshold"))
    if not js.is_finite(n):
        return error(400, "threshold must be a number")
    return js_json(held.set_threshold(n))


@router.post("/admin/holding/scan", dependencies=[require_permission(Permission.ML_TRAIN)])
async def holding_scan(request: Request, store: Store, held: Held) -> Response:
    """Hold every unverified event whose spark-tier confidence is low."""
    try:
        await _body(request)
    except BodyError as exc:
        return error(exc.status_code, exc.message)
    added = held.scan_atypical(store.all_views(), DEFAULT_REVIEWER)
    await store.log(
        {"actor": DEFAULT_REVIEWER, "action": "holding_scan", "detail": f"{added} atypical held"}
    )
    return js_json({"added": added, **held.state()})


@router.post("/admin/holding", dependencies=[require_permission(Permission.ML_TRAIN)])
async def holding_add(request: Request, store: Store, held: Held) -> Response:
    """Hold these events (``event_ids``)."""
    try:
        body = await _body(request)
    except BodyError as exc:
        return error(exc.status_code, exc.message)
    raw = get(body, "event_ids")
    ids = [js.to_string(i) for i in raw] if isinstance(raw, list) else []
    added = held.add(store.all_views(), ids, DEFAULT_REVIEWER, "manual")
    if added:
        await store.log(
            {"actor": DEFAULT_REVIEWER, "action": "holding_add", "detail": f"{added} held"}
        )
    return js_json({"added": added, **held.state()})


@router.delete("/admin/holding/{event_id}", dependencies=[require_permission(Permission.ML_TRAIN)])
async def holding_discard(event_id: str, store: Store, held: Held) -> Response:
    ok = held.remove(event_id)
    if ok:
        await store.log(
            {"actor": DEFAULT_REVIEWER, "action": "holding_discard", "event_id": event_id}
        )
    return js_json({"ok": ok, **held.state()})


@router.post("/admin/holding/release", dependencies=[require_permission(Permission.ML_TRAIN)])
async def holding_release(request: Request, store: Store, held: Held) -> Response:
    """Release a ready group (``group``) into the next retrain batch."""
    try:
        body = await _body(request)
    except BodyError as exc:
        return error(exc.status_code, exc.message)
    group = js.to_string(js.coalesce(get(body, "group"), ""))
    released = held.release(store.all_views(), group, DEFAULT_REVIEWER)
    if released is None:
        return error(409, "Group does not have enough similar samples yet")
    await store.log(
        {
            "actor": DEFAULT_REVIEWER,
            "action": "holding_release",
            "detail": f"{group}: {released} to next retrain batch",
        }
    )
    return js_json({"released": released, **held.state()})

"""Running the AI models: one event now, or every event in the background.

POST /events/{id}/run-vlm, /events/{id}/run-equipment-detection,
/events/{id}/run-spark-detection; POST /admin/run-vlm, /admin/run-equipment-detection,
/admin/run-spark-detection; GET /admin/vlm-status, /admin/equipment-detection-status,
/admin/spark-detection-status.
"""

from collections.abc import Awaitable, Callable
from typing import Any

from fastapi import APIRouter, Request, Response

from oacs.api.demo._http import (
    NOT_FOUND,
    Actor,
    Ai,
    BodyError,
    error,
    js_json,
    read_body,
)
from oacs.api.deps import require_permission
from oacs.services.auth.permissions import Permission
from oacs.services.demo import js
from oacs.services.demo.ai_jobs import (
    EQUIPMENT_UNAVAILABLE,
    SPARK_UNAVAILABLE,
    VLM_UNAVAILABLE,
    BulkJob,
    DemoAi,
    analyzable_videos,
    analyze_equipment_one,
    analyze_spark_one,
    analyze_vlm_one,
    confidence_threshold_from_body,
    error_message,
)
from oacs.services.demo.js import get
from oacs.services.demo.workers import ResidentWorker

router = APIRouter()

View = dict[str, Any]


async def _run_one(
    ai: DemoAi,
    event_id: str,
    request: Request,
    actor: str,
    worker: ResidentWorker,
    unavailable: str,
    run: Callable[[View, Any], Awaitable[View | None]],
    log: Callable[[View | None, Any], dict[str, Any]],
) -> Response:
    try:
        body = await read_body(request)
    except BodyError as exc:
        return error(exc.status_code, exc.message)
    view = ai.store.get_view(event_id)
    if view is None:
        return error(404, NOT_FOUND)
    if not worker.is_available():
        return error(500, unavailable)
    try:
        updated = await run(view, body)
        entry = log(updated, body)
        await ai.store.log(
            {
                "actor": actor,
                "action": entry["action"],
                "event_id": view["event_id"],
                "detail": entry["detail"],
            }
        )
    except Exception as exc:
        return error(500, error_message(exc))
    return js_json(updated)


@router.post("/events/{event_id}/run-vlm", dependencies=[require_permission(Permission.ML_RUN)])
async def run_vlm_event(event_id: str, request: Request, ai: Ai, actor: Actor) -> Response:
    """Run the VLM arc check on one event and store its prediction."""

    def log(updated: View | None, _: Any) -> dict[str, Any]:
        label = get(get(updated, "model_prediction"), "label")
        return {"action": "run_vlm_event", "detail": js.coalesce(label, "")}

    return await _run_one(
        ai,
        event_id,
        request,
        actor,
        ai.workers.vlm,
        VLM_UNAVAILABLE,
        lambda view, _: analyze_vlm_one(ai.paths, ai.store, ai.workers, view),
        log,
    )


@router.post(
    "/events/{event_id}/run-equipment-detection",
    dependencies=[require_permission(Permission.ML_RUN)],
)
async def run_equipment_event(event_id: str, request: Request, ai: Ai, actor: Actor) -> Response:
    """Detect section insulators and neutral sections in one event (``confidenceThreshold``
    or ``conf`` optional, 0.01-0.99)."""

    def log(updated: View | None, body: Any) -> dict[str, Any]:
        threshold = confidence_threshold_from_body(body)
        count = js.coalesce(
            get(get(get(updated, "equipment_detection"), "summary"), "segment_count"), 0
        )
        detail = f"{js.to_string(count)} segment(s)"
        if threshold is not None:
            detail += f" @ conf {js.to_string(js.js_round(threshold * 100))}%"
        return {"action": "run_equipment_detection_event", "detail": detail}

    return await _run_one(
        ai,
        event_id,
        request,
        actor,
        ai.workers.equipment,
        EQUIPMENT_UNAVAILABLE,
        lambda view, body: analyze_equipment_one(
            ai.paths, ai.store, ai.workers, view, confidence_threshold_from_body(body)
        ),
        log,
    )


@router.post(
    "/events/{event_id}/run-spark-detection", dependencies=[require_permission(Permission.ML_RUN)]
)
async def run_spark_event(event_id: str, request: Request, ai: Ai, actor: Actor) -> Response:
    """Run the spark detector on one event and store its result."""

    def log(updated: View | None, _: Any) -> dict[str, Any]:
        tier = get(get(get(updated, "spark_detection"), "summary"), "peak_tier")
        return {"action": "run_spark_detection_event", "detail": js.coalesce(tier, "")}

    return await _run_one(
        ai,
        event_id,
        request,
        actor,
        ai.workers.spark,
        SPARK_UNAVAILABLE,
        lambda view, _: analyze_spark_one(ai.paths, ai.store, ai.workers, view),
        log,
    )


# ---------------------------------------------------------------- every event


async def _start_bulk(
    ai: DemoAi,
    request: Request,
    actor: str,
    job: BulkJob,
    worker: ResidentWorker,
    running_message: str,
    unavailable: str,
    wanted: Callable[[View, bool], bool],
    analyze: Callable[[View, Any], Awaitable[Any]],
) -> Response:
    try:
        body = await read_body(request)
    except BodyError as exc:
        return error(exc.status_code, exc.message)
    if job.running:
        return js_json({"ok": False, "error": running_message}, 409)
    if not worker.is_available():
        return js_json({"ok": False, "error": unavailable}, 500)
    reanalyze = get(body, "reanalyze") is True
    targets = [
        v for v in ai.store.all_views() if wanted(v, reanalyze) and analyzable_videos(ai.paths, v)
    ]
    if not targets:
        return js_json({"ok": True, "started": False, "total": 0, "message": "Nothing to analyze"})
    job.start(ai.store, targets, actor, lambda view: analyze(view, body))
    return js_json({"ok": True, "started": True, "total": len(targets)})


def _unverified(view: View) -> bool:
    return bool(get(view, "verification_status") == "unverified")


def _status(job: BulkJob, worker: ResidentWorker) -> Response:
    return js_json({**job.state, **worker.status()})


@router.post("/admin/run-vlm", dependencies=[require_permission(Permission.ML_RUN)])
async def run_vlm_all(request: Request, ai: Ai, actor: Actor) -> Response:
    """VLM on every unverified event without a prediction (all of them with
    ``reanalyze: true``), in the background. Poll GET /admin/vlm-status."""
    return await _start_bulk(
        ai,
        request,
        actor,
        ai.vlm_job,
        ai.workers.vlm,
        "VLM analysis already running",
        VLM_UNAVAILABLE,
        lambda v, re: _unverified(v) and (re or get(v["model_prediction"], "arc") is None),
        lambda view, _: analyze_vlm_one(ai.paths, ai.store, ai.workers, view),
    )


@router.get("/admin/vlm-status", dependencies=[require_permission(Permission.ML_VIEW)])
async def vlm_status(ai: Ai) -> Response:
    """The background VLM run and the worker's state."""
    return _status(ai.vlm_job, ai.workers.vlm)


@router.post("/admin/run-equipment-detection", dependencies=[require_permission(Permission.ML_RUN)])
async def run_equipment_all(request: Request, ai: Ai, actor: Actor) -> Response:
    """Equipment detection on every event not yet analysed, in the background."""
    return await _start_bulk(
        ai,
        request,
        actor,
        ai.equipment_job,
        ai.workers.equipment,
        "Equipment detection already running",
        EQUIPMENT_UNAVAILABLE,
        lambda v, re: re or get(v["equipment_detection"], "status") != "analyzed",
        lambda view, body: analyze_equipment_one(
            ai.paths, ai.store, ai.workers, view, confidence_threshold_from_body(body)
        ),
    )


@router.get(
    "/admin/equipment-detection-status", dependencies=[require_permission(Permission.ML_VIEW)]
)
async def equipment_status(ai: Ai) -> Response:
    return _status(ai.equipment_job, ai.workers.equipment)


@router.post("/admin/run-spark-detection", dependencies=[require_permission(Permission.ML_RUN)])
async def run_spark_all(request: Request, ai: Ai, actor: Actor) -> Response:
    """Spark detection on every unverified event not yet analysed, in the background."""
    return await _start_bulk(
        ai,
        request,
        actor,
        ai.spark_job,
        ai.workers.spark,
        "Spark detection already running",
        SPARK_UNAVAILABLE,
        lambda v, re: _unverified(v) and (re or get(v["spark_detection"], "status") != "analyzed"),
        lambda view, _: analyze_spark_one(ai.paths, ai.store, ai.workers, view),
    )


@router.get("/admin/spark-detection-status", dependencies=[require_permission(Permission.ML_VIEW)])
async def spark_status(ai: Ai) -> Response:
    return _status(ai.spark_job, ai.workers.spark)

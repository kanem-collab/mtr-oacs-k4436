"""Dashboard and admin read-outs: GET /stats, /model-performance (and /live),
/issues and /activity."""

from fastapi import APIRouter, Response

from oacs.api.demo._http import Paths, Store, js_json
from oacs.api.deps import DbSession, require_permission
from oacs.services.auth.permissions import Permission
from oacs.services.demo.analytics import build_model_performance, build_stats
from oacs.services.demo.files import media_issues
from oacs.services.verification.metrics import live_metrics

router = APIRouter()

ACTIVITY_LIMIT = 500


@router.get("/stats", dependencies=[require_permission(Permission.DASHBOARD_VIEW)])
async def stats(store: Store) -> Response:
    """Counts over every event in the catalog, for the dashboard."""
    return js_json(build_stats(store.all_views()))


@router.get("/model-performance/live", dependencies=[require_permission(Permission.DASHBOARD_VIEW)])
async def model_performance_live(db: DbSession) -> Response:
    """Metrics from reviewers' verdicts on the model's boxes, from the database."""
    return js_json(await live_metrics(db))


@router.get("/model-performance", dependencies=[require_permission(Permission.DASHBOARD_VIEW)])
async def model_performance(store: Store) -> Response:
    """The VLM arc check scored against reviewers' labels."""
    return js_json(build_model_performance(store.all_views()))


@router.get("/issues", dependencies=[require_permission(Permission.DASHBOARD_VIEW)])
async def issues(paths: Paths) -> Response:
    """The media issues found when the catalog was built."""
    return js_json(media_issues(paths))


@router.get("/activity", dependencies=[require_permission(Permission.ACTIVITY_VIEW)])
async def activity(store: Store) -> Response:
    """The latest activity log entries, newest first."""
    return js_json({"entries": list(reversed(store.activity))[:ACTIVITY_LIMIT]})

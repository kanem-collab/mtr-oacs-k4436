"""Dashboard and admin read-outs: GET /stats, /model-performance (and /held-out, /live),
/issues and /activity."""

from fastapi import APIRouter, Response

from oacs.api.demo._http import Paths, Store, js_json
from oacs.api.deps import require_permission
from oacs.services.auth.permissions import Permission
from oacs.services.demo.analytics import build_model_performance, build_stats
from oacs.services.demo.files import held_out_metrics, live_metrics, media_issues

router = APIRouter(dependencies=[require_permission(Permission.DASHBOARD_VIEW)])

ACTIVITY_LIMIT = 500


@router.get("/stats")
async def stats(store: Store) -> Response:
    """Counts over every event in the catalog, for the dashboard."""
    return js_json(build_stats(store.all_views()))


@router.get("/model-performance/held-out")
async def model_performance_held_out(paths: Paths) -> Response:
    """Held-out test metrics, from datasets/model_performance/*.csv."""
    return js_json(held_out_metrics(paths))


@router.get("/model-performance/live")
async def model_performance_live(paths: Paths) -> Response:
    """Metrics from reviewers' verdicts, from datasets/model_performance/*.csv."""
    return js_json(live_metrics(paths))


@router.get("/model-performance")
async def model_performance(store: Store) -> Response:
    """The VLM arc check scored against reviewers' labels."""
    return js_json(build_model_performance(store.all_views()))


@router.get("/issues")
async def issues(paths: Paths) -> Response:
    """The media issues found when the catalog was built."""
    return js_json(media_issues(paths))


@router.get("/activity")
async def activity(store: Store) -> Response:
    """The latest activity log entries, newest first."""
    return js_json({"entries": list(reversed(store.activity))[:ACTIVITY_LIMIT]})

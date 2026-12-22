"""Alarm routes: the queue, the filter values, one alarm, and adding files to it.
Mounted behind the sign-in check.

Each sub-router is included with the prefix, because the queue's own path is empty
(``GET /alarms``) and FastAPI needs a prefix or a path on every route it includes.
"""

from enum import Enum

from fastapi import APIRouter

from oacs.api.alarms import detail, filters, media, queue, trends_routes
from oacs.api.deps import require_permission
from oacs.services.auth.permissions import Permission

PREFIX = "/alarms"
TAGS: list[str | Enum] = ["alarms"]

router = APIRouter(tags=TAGS, dependencies=[require_permission(Permission.ALARMS_VIEW)])
router.include_router(queue.router, prefix=PREFIX)
# Before the detail route, so "filters" is not read as an alarm ID.
router.include_router(filters.router, prefix=PREFIX)
router.include_router(detail.router, prefix=PREFIX)
router.include_router(media.router, prefix=PREFIX)
router.include_router(trends_routes.router, prefix=PREFIX)

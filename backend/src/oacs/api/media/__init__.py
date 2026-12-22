"""Media routes: streaming video and images. Mounted behind the sign-in check.

A router of its own, because files will later belong to more than alarms (labels, reports).
"""

from enum import Enum

from fastapi import APIRouter

from oacs.api.deps import require_permission
from oacs.api.media import content
from oacs.services.auth.permissions import Permission

TAGS: list[str | Enum] = ["media"]

router = APIRouter(
    prefix="/media", tags=TAGS, dependencies=[require_permission(Permission.ALARMS_VIEW)]
)
router.include_router(content.router)

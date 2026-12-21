"""Media routes: streaming video and images. Mounted behind the sign-in check.

A router of its own, because files will later belong to more than alarms (labels, reports).
"""

from enum import Enum

from fastapi import APIRouter

from oacs.api.media import content

TAGS: list[str | Enum] = ["media"]

router = APIRouter(prefix="/media", tags=TAGS)
router.include_router(content.router)

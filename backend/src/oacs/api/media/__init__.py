"""Media routes: streaming video and images. Mounted open: each route checks for a
signed link or a session itself (``access.py``).

A router of its own, because files will later belong to more than alarms (labels, reports).
"""

from enum import Enum

from fastapi import APIRouter

from oacs.api.media import content

TAGS: list[str | Enum] = ["media"]

public_router = APIRouter(prefix="/media", tags=TAGS)
public_router.include_router(content.router)

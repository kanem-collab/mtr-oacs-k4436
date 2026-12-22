"""Demo routes, moved from the Node demo server with the same paths (under /api/v1), request
bodies and responses: the event catalog and its reviews, dashboard numbers, exports, Label
Studio hand-off, media, the AI models and the alarm queue.

``router`` is mounted behind the sign-in check. ``media_router`` is not: GET /media checks the
session itself, because it also accepts the signed links Label Studio uses.
"""

from enum import Enum

from fastapi import APIRouter

from oacs.api.demo import admin, ai, events, exports, insights, media, review, training, uploads

TAGS: list[str | Enum] = ["demo"]

router = APIRouter(tags=TAGS)
router.include_router(events.router)
router.include_router(review.router)
router.include_router(insights.router)
router.include_router(exports.router)
router.include_router(ai.router)
router.include_router(admin.router)
router.include_router(training.router)
router.include_router(uploads.router)

media_router = APIRouter(tags=TAGS)
media_router.include_router(media.router)

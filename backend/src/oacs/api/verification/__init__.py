"""Verification routes: the class list, suggestions, and people's reviews of an alarm.
Mounted behind the sign-in check, before the alarm routes, so "next-unverified" is not read as
an alarm ID.
"""

from enum import Enum

from fastapi import APIRouter

from oacs.api.verification import classes, evaluations, next_alarm, review, suggestions

TAGS: list[str | Enum] = ["verification"]

router = APIRouter(tags=TAGS)
router.include_router(classes.router)
router.include_router(evaluations.router)
router.include_router(next_alarm.router)
router.include_router(review.router)
router.include_router(suggestions.router)

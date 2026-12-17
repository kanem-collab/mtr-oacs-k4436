"""Auth routes: sign-in, sign-out and the current user.

``public_router`` holds the routes open to anyone (sign-in); ``router`` holds the rest, and
``api/router.py`` mounts it behind the sign-in check.
"""

from enum import Enum

from fastapi import APIRouter

from oacs.api.auth import login, me

PREFIX = "/auth"
TAGS: list[str | Enum] = ["auth"]

public_router = APIRouter(prefix=PREFIX, tags=TAGS)
public_router.include_router(login.public_router)

router = APIRouter(prefix=PREFIX, tags=TAGS)
router.include_router(login.router)
router.include_router(me.router)

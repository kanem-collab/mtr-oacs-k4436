"""Auth routes: sign-in, sign-out, the current user, and managing users, roles and
connected systems.

``public_router`` holds the routes open to anyone (sign-in); ``router`` holds the rest, and
``api/router.py`` mounts it behind the sign-in check.
"""

from enum import Enum

from fastapi import APIRouter

from oacs.api.auth import login, me, password, roles, sso, systems, users

PREFIX = "/auth"
TAGS: list[str | Enum] = ["auth"]

public_router = APIRouter(prefix=PREFIX, tags=TAGS)
public_router.include_router(login.public_router)
public_router.include_router(sso.public_router)

router = APIRouter(prefix=PREFIX, tags=TAGS)
router.include_router(login.router)
router.include_router(me.router)
router.include_router(password.router)

# Managing access: outside /auth, because these are records rather than the caller's own session.
admin_router = APIRouter(tags=TAGS)
admin_router.include_router(roles.router)
admin_router.include_router(users.router)
admin_router.include_router(systems.router)

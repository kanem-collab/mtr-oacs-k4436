"""Versioned API router. Each domain's router (``api/<domain>/__init__.py``) is mounted here.

Every route needs a signed-in user or a connected system's key, unless it is mounted on
``public``. Mount new domains on ``protected``, and give each route or router a
``require_permission`` (see ``api/deps.py``).
"""

from fastapi import APIRouter

from oacs.api import alarms, auth, demo, media, training, verification, ws
from oacs.api.deps import require_auth

# Open to anyone: sign-in. The WebSocket checks the session itself, because router-level
# HTTP dependencies cannot reject a WebSocket handshake cleanly.
public = APIRouter()
public.include_router(ws.router)
public.include_router(auth.public_router)
# Media routes check for a signed link or a session themselves.
public.include_router(media.public_router)
public.include_router(demo.media_router)

protected = APIRouter(dependencies=[require_auth])
protected.include_router(auth.router)
protected.include_router(auth.admin_router)
protected.include_router(verification.router)
protected.include_router(alarms.router)
protected.include_router(demo.router)
protected.include_router(training.router)

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(public)
api_router.include_router(protected)

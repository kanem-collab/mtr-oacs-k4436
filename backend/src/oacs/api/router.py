"""Versioned API router. Each domain's router (``api/<domain>/__init__.py``) is mounted here."""

from fastapi import APIRouter

from oacs.api import auth, ws

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(ws.router)
api_router.include_router(auth.router)

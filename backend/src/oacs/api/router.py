"""Versioned API router. Each business module mounts its router here."""

from fastapi import APIRouter

from oacs.api import ws

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(ws.router)

# Example, once a module exists:
#   from oacs.modules.verification.api import router as verification_router
#   api_router.include_router(verification_router)

"""Liveness and readiness probes for the container platform."""

import asyncio
import logging
from collections.abc import Awaitable
from typing import Literal

from fastapi import APIRouter, Request, Response, status
from pydantic import BaseModel
from sqlalchemy import text

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/health", tags=["health"])

PROBE_TIMEOUT_SECONDS = 2


class HealthStatus(BaseModel):
    status: Literal["ok", "unavailable"]
    checks: dict[str, Literal["ok", "unavailable"]] = {}


@router.get("/live")
async def live() -> HealthStatus:
    """The process is up. Does not touch dependencies."""
    return HealthStatus(status="ok")


async def _check(name: str, probe: Awaitable[object]) -> Literal["ok", "unavailable"]:
    try:
        await asyncio.wait_for(probe, PROBE_TIMEOUT_SECONDS)
    except Exception:
        logger.warning("Readiness check: %s unavailable", name, exc_info=True)
        return "unavailable"
    return "ok"


async def _ping_database(request: Request) -> None:
    async with request.app.state.engine.connect() as conn:
        await conn.execute(text("SELECT 1"))


@router.get("/ready")
async def ready(request: Request, response: Response) -> HealthStatus:
    """The process can serve traffic: the database and the job broker answer."""
    database, broker = await asyncio.gather(
        _check("database", _ping_database(request)),
        _check("redis", request.app.state.redis.ping()),
    )
    checks: dict[str, Literal["ok", "unavailable"]] = {"database": database, "redis": broker}
    if "unavailable" in checks.values():
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return HealthStatus(status="unavailable", checks=checks)
    return HealthStatus(status="ok", checks=checks)

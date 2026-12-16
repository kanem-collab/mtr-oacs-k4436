from unittest.mock import AsyncMock, MagicMock

from fastapi import FastAPI
from httpx2 import AsyncClient


async def test_live(client: AsyncClient) -> None:
    response = await client.get("/health/live")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


async def test_ready_reports_database_down(app: FastAPI, client: AsyncClient) -> None:
    failing = MagicMock()
    failing.connect.return_value.__aenter__ = AsyncMock(side_effect=OSError("connection refused"))
    failing.connect.return_value.__aexit__ = AsyncMock(return_value=False)
    app.state.redis.ping = AsyncMock(return_value=True)
    app.state.engine, real = failing, app.state.engine
    try:
        response = await client.get("/health/ready")
    finally:
        app.state.engine = real

    assert response.status_code == 503
    assert response.json()["checks"]["database"] == "unavailable"


async def test_ready_reports_redis_down(app: FastAPI, client: AsyncClient) -> None:
    app.state.redis.ping = AsyncMock(side_effect=ConnectionError("refused"))
    healthy_db = MagicMock()
    healthy_db.connect.return_value.__aenter__ = AsyncMock(return_value=AsyncMock())
    healthy_db.connect.return_value.__aexit__ = AsyncMock(return_value=False)
    app.state.engine, real = healthy_db, app.state.engine
    try:
        response = await client.get("/health/ready")
    finally:
        app.state.engine = real

    assert response.status_code == 503
    assert response.json()["checks"] == {"database": "ok", "redis": "unavailable"}

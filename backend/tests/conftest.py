from collections.abc import AsyncIterator

import pytest
from fastapi import FastAPI
from httpx2 import ASGITransport, AsyncClient

from oacs.main import create_app
from oacs.settings import Environment, Settings


@pytest.fixture
def settings() -> Settings:
    return Settings(
        environment=Environment.TEST,
        log_json=False,
        realtime_enabled=False,
        cors_origins=["http://localhost:5173"],
        _env_file=None,
    )


@pytest.fixture
def app(settings: Settings) -> FastAPI:
    return create_app(settings)


@pytest.fixture
async def client(app: FastAPI) -> AsyncIterator[AsyncClient]:
    # Runs the app's startup and shutdown, as uvicorn would.
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app, raise_app_exceptions=False),
            base_url="http://test",
        ) as client,
    ):
        yield client

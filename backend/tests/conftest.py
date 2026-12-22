from collections.abc import AsyncIterator, Iterator

import pytest
from fastapi import FastAPI
from httpx2 import ASGITransport, AsyncClient
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import (
    AsyncConnection,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from oacs.main import create_app
from oacs.models.alarms import Alarm, Line, Train
from oacs.models.opms import CollectionRun
from oacs.services.alarms.ingest import ensure_line, ensure_train
from oacs.services.opms.client import OpmsClient
from oacs.settings import Environment, Settings
from tests.db import migrated_database_url
from tests.opms_fake import FakeOpms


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


# ---------------------------------------------------------------- PostgreSQL (tests marked db)


@pytest.fixture(scope="session")
def database_url() -> Iterator[str]:
    """A freshly migrated test database. Skips the test unless OACS_TEST_DATABASE_URL is set."""
    yield from migrated_database_url()


@pytest.fixture
async def conn(database_url: str) -> AsyncIterator[AsyncConnection]:
    """A connection inside a transaction that is rolled back after the test."""
    engine = create_async_engine(database_url)
    async with engine.connect() as connection:
        transaction = await connection.begin()
        try:
            yield connection
        finally:
            await transaction.rollback()
    await engine.dispose()


@pytest.fixture
async def db_session(conn: AsyncConnection) -> AsyncSession:
    """An ORM session on ``conn``: services can flush and commit; the test still rolls back."""
    return AsyncSession(bind=conn, join_transaction_mode="create_savepoint", expire_on_commit=False)


@pytest.fixture
async def db_client(database_url: str) -> AsyncIterator[AsyncClient]:
    """A client for an app on the test database. Its requests commit for real."""
    settings = Settings(
        environment=Environment.TEST,
        log_json=False,
        realtime_enabled=False,
        database_url=database_url,
        _env_file=None,
    )
    app = create_app(settings)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(
            transport=ASGITransport(app=app, raise_app_exceptions=False),
            base_url="http://test",
        ) as client,
    ):
        yield client


# ---------------------------------------------------------------- OPMS


@pytest.fixture
def opms(monkeypatch: pytest.MonkeyPatch) -> FakeOpms:
    fake = FakeOpms()
    monkeypatch.setattr("urllib.request.urlopen", fake)
    monkeypatch.setattr("oacs.services.opms.client.RETRY_DELAYS", (0, 0))
    return fake


@pytest.fixture
def opms_client() -> OpmsClient:
    return OpmsClient(
        Settings(
            opms_base_url="http://opms.test",
            opms_username="user",
            opms_password="se/cret",
            _env_file=None,
        )
    )


@pytest.fixture
async def opms_sessions(database_url: str) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    """Commits for real, on a line of its own: other tests count the alarms on theirs."""
    engine = create_async_engine(database_url)
    async with AsyncSession(engine) as db:
        await ensure_line(db, code="opmstest", name="Test", opms_line_id="test1")
        await ensure_train(db, line_code="opmstest", opms_train_no="T27")
        await db.commit()
    yield async_sessionmaker(engine, expire_on_commit=False)
    async with AsyncSession(engine) as db:
        await db.execute(delete(CollectionRun).where(CollectionRun.line_code == "opmstest"))
        await db.execute(delete(Alarm).where(Alarm.line_code == "opmstest"))
        await db.execute(delete(Train).where(Train.line_code == "opmstest"))
        await db.execute(delete(Line).where(Line.code == "opmstest"))
        await db.commit()
    await engine.dispose()

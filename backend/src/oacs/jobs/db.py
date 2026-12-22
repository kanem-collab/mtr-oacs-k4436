"""Database sessions for code running inside a Celery job.

Celery jobs are synchronous; run async code in them with ``asyncio.run``::

    @celery_app.task(name="opms.collect_day")
    def collect_day(line: str) -> None:
        asyncio.run(_collect_day(line))

    async def _collect_day(line: str) -> None:
        async with job_session() as session:
            ...

Each ``asyncio.run`` creates a new event loop, and pooled asyncpg connections cannot move
between loops, so jobs use an engine that does not pool connections.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from functools import lru_cache

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from oacs.core.db import create_session_factory, session_scope
from oacs.settings import get_settings


@lru_cache
def _session_factory() -> async_sessionmaker[AsyncSession]:
    engine = create_async_engine(get_settings().database_url.get_secret_value(), poolclass=NullPool)
    return create_session_factory(engine)


def job_sessions() -> async_sessionmaker[AsyncSession]:
    """For services that open several transactions of their own."""
    return _session_factory()


@asynccontextmanager
async def job_lock(name: str) -> AsyncIterator[bool]:
    """Whether this job may run: False while another worker is in the same block. PostgreSQL
    drops the lock with the connection, so a crashed worker does not keep it."""
    engine = create_async_engine(
        get_settings().database_url.get_secret_value(),
        poolclass=NullPool,
        isolation_level="AUTOCOMMIT",
    )
    try:
        async with engine.connect() as connection:
            yield bool(
                await connection.scalar(select(func.pg_try_advisory_lock(func.hashtext(name))))
            )
    finally:
        await engine.dispose()


@asynccontextmanager
async def job_session() -> AsyncIterator[AsyncSession]:
    async with session_scope(_session_factory()) as session:
        yield session

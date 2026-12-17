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

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from oacs.core.db import create_session_factory, session_scope
from oacs.settings import get_settings


@lru_cache
def _session_factory() -> async_sessionmaker[AsyncSession]:
    engine = create_async_engine(get_settings().database_url.get_secret_value(), poolclass=NullPool)
    return create_session_factory(engine)


@asynccontextmanager
async def job_session() -> AsyncIterator[AsyncSession]:
    async with session_scope(_session_factory()) as session:
        yield session

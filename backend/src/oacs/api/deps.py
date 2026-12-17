"""Shared FastAPI dependencies."""

from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from oacs.core.db import session_scope


async def get_db(request: Request) -> AsyncIterator[AsyncSession]:
    # FastAPI throws the request's exception in at this yield; session_scope sees it.
    async with session_scope(request.app.state.session_factory) as session:
        yield session


DbSession = Annotated[AsyncSession, Depends(get_db)]

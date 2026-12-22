"""Which lines a user covers. Defaults only: see ``UserLine``."""

import uuid
from collections.abc import Iterable

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from oacs.core.errors import NotFoundError
from oacs.models.auth import User, UserLine
from oacs.services.alarms.queries import line_codes


async def user_lines(db: AsyncSession, user_id: uuid.UUID) -> list[str]:
    """The codes of the lines the user covers, or none if they are not assigned to any."""
    query = (
        select(UserLine.line_code).where(UserLine.user_id == user_id).order_by(UserLine.line_code)
    )
    return list(await db.scalars(query))


async def set_user_lines(db: AsyncSession, user: User, codes: Iterable[str]) -> list[str]:
    """Replace the lines the user covers. Returns the new list, sorted."""
    wanted = sorted(set(codes))
    known = await line_codes(db)
    unknown = [code for code in wanted if code not in known]
    if unknown:
        raise NotFoundError(
            f"No line {', '.join(unknown)}. Lines: {', '.join(known) or 'none loaded yet'}"
        )
    await db.execute(delete(UserLine).where(UserLine.user_id == user.id))
    db.add_all(UserLine(user_id=user.id, line_code=code) for code in wanted)
    await db.flush()
    return wanted

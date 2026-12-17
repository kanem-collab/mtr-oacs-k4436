"""Writing the sign-in log (``auth_events``). The table is append-only."""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from oacs.core.request_id import get_request_id
from oacs.models.auth import AuthEvent
from oacs.services.auth.client import ClientInfo

USERNAME_ATTEMPTED_MAX = 128


async def record_event(
    session: AsyncSession,
    event_type: str,
    *,
    client: ClientInfo | None = None,
    user_id: uuid.UUID | None = None,
    username_attempted: str | None = None,
    session_id: uuid.UUID | None = None,
    reason: str | None = None,
) -> None:
    """Add one row to the sign-in log, in the caller's transaction."""
    client = client or ClientInfo()
    session.add(
        AuthEvent(
            event_type=event_type,
            user_id=user_id,
            username_attempted=(
                username_attempted[:USERNAME_ATTEMPTED_MAX] if username_attempted else None
            ),
            session_id=session_id,
            reason=reason,
            ip=client.ip,
            user_agent=client.user_agent,
            request_id=get_request_id(),
        )
    )
    await session.flush()

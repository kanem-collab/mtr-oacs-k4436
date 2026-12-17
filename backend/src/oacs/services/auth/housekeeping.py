"""Deleting auth records that are past their retention period."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, func, or_, text
from sqlalchemy.ext.asyncio import AsyncSession

from oacs.models.auth import AuthEvent, Session
from oacs.settings import Settings

# Must match the auth_events_append_only trigger, which refuses younger deletes [PS §5.3.3].
AUTH_EVENTS_RETENTION = "180 days"


@dataclass(frozen=True, slots=True)
class PurgeResult:
    sessions: int
    auth_events: int


async def purge_expired(
    db: AsyncSession, settings: Settings, *, now: datetime | None = None
) -> PurgeResult:
    """Delete sessions that ended over ``session_retention_days`` ago, and sign-in log rows
    past 180 days. Safe to run any number of times."""
    now = now or datetime.now(UTC)
    cutoff = now - timedelta(days=settings.session_retention_days)

    # A session has ended by its expires_at at the latest, or earlier if revoked.
    sessions = await db.execute(
        delete(Session)
        .where(or_(Session.expires_at < cutoff, Session.revoked_at < cutoff))
        .returning(Session.id)
    )
    # The database's own clock, as the trigger uses, so the two never disagree at the edge.
    events = await db.execute(
        delete(AuthEvent)
        .where(AuthEvent.occurred_at < func.now() - text(f"interval '{AUTH_EVENTS_RETENTION}'"))
        .returning(AuthEvent.id)
    )
    return PurgeResult(
        sessions=len(sessions.scalars().all()), auth_events=len(events.scalars().all())
    )

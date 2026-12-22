"""Domain events, published through Postgres NOTIFY.

Publishing is transactional: listeners receive the event only when the transaction that
published it commits, so a client never hears about a change that was rolled back.
The same call works from the API and from background workers.

Postgres limits a notification to 8000 bytes. Send identifiers, not records: clients
fetch the details through the API, which also applies permission checks.
"""

from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

EVENTS_CHANNEL = "oacs_events"
MAX_PAYLOAD_BYTES = 7900


class Event(BaseModel):
    # Dotted name, e.g. "alarm.labelled", "job.finished". The first part decides who receives it:
    # list new ones in services/auth/permissions.py, or nobody will.
    type: str
    data: dict[str, Any] = {}
    occurred_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


async def publish(session: AsyncSession, event: Event) -> None:
    payload = event.model_dump_json()
    if len(payload.encode()) > MAX_PAYLOAD_BYTES:
        raise ValueError(f"Event {event.type!r} is too large for NOTIFY; send IDs only")
    await session.execute(select(func.pg_notify(EVENTS_CHANNEL, payload)))

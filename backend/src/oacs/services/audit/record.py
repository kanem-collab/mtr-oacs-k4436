"""Writing the activity log (``audit_records``). The table is append-only."""

import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from oacs.core.request_id import get_request_id
from oacs.models.audit import AuditRecord
from oacs.services.auth.sessions import AuthContext
from oacs.services.auth.systems import SystemContext


@dataclass(frozen=True, slots=True)
class Actor:
    """The person or the connected system making a change."""

    user_id: uuid.UUID | None = None
    system_id: uuid.UUID | None = None

    @classmethod
    def of(cls, caller: AuthContext | SystemContext) -> "Actor":
        if isinstance(caller, SystemContext):
            return cls(system_id=caller.system.id)
        return cls(user_id=caller.user.id)


async def record_change(
    session: AsyncSession,
    actor: Actor,
    action: str,
    *,
    entity: tuple[str, object],
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
) -> None:
    """Add one record in the caller's transaction, so it is kept only if the change is.
    ``entity`` is the type and ID of what changed: ``("alarm", alarm.id)``."""
    entity_type, entity_id = entity
    session.add(
        AuditRecord(
            user_id=actor.user_id,
            system_id=actor.system_id,
            action=action,
            entity_type=entity_type,
            entity_id=str(entity_id),
            before=before,
            after=after,
            request_id=get_request_id(),
        )
    )
    await session.flush()

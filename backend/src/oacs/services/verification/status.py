"""An alarm's verification status [architecture §5.3].

    unverified <-> in review -> verified -> follow-up -> closed
                                (true alarms only)

Saving a verdict moves an alarm by itself (``after_verdict``). ``change_status`` makes the other
moves. Only people do either.
"""

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from oacs.core.errors import AppError, ConflictError
from oacs.core.events import Event, publish
from oacs.models.alarms import Alarm
from oacs.models.verification import Label
from oacs.services.alarms.queries import AlarmNotFoundError
from oacs.services.audit.record import Actor, record_change

MOVES = {
    ("unverified", "in_review"),
    ("in_review", "unverified"),
    ("verified", "follow_up"),
    ("follow_up", "closed"),
}


async def lock_alarm(session: AsyncSession, alarm_id: uuid.UUID) -> Alarm:
    """The alarm, locked until the transaction ends, so two people's changes take turns."""
    query = (
        select(Alarm)
        .where(Alarm.id == alarm_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    alarm = (await session.execute(query)).scalar_one_or_none()
    if alarm is None:
        raise AlarmNotFoundError("Alarm not found")
    return alarm


def after_verdict(status: str, verdict: str) -> str:
    """The status once a person has given this verdict. An uncertain alarm still needs someone."""
    if verdict == "uncertain":
        return "in_review"
    if verdict == "true_alarm" and status in ("follow_up", "closed"):
        return status
    return "verified"


async def change_status(
    session: AsyncSession,
    actor: Actor,
    alarm_id: uuid.UUID,
    status: str,
    *,
    note: str | None = None,
) -> Alarm:
    """Move an alarm to the next status."""
    alarm = await lock_alarm(session, alarm_id)
    # Read under the lock, so a verdict saved at the same moment counts.
    verdict = await session.scalar(
        select(Label.verdict).where(Label.alarm_id == alarm_id).order_by(Label.id.desc()).limit(1)
    )
    old = alarm.verification_status
    if (old, status) not in MOVES:
        raise ConflictError(f"An alarm cannot go from {old} to {status}", code="invalid_status")
    if status == "unverified" and verdict is not None:
        raise ConflictError("This alarm already has a verdict", code="invalid_status")
    if status == "follow_up" and verdict != "true_alarm":
        raise ConflictError("Only a true alarm needs a follow-up", code="invalid_status")
    if status == "closed" and not note:
        raise AppError("A note is needed to close the follow-up", code="note_required")
    alarm.verification_status = status
    await record_change(
        session,
        actor,
        "alarm.status_changed",
        entity=("alarm", alarm.id),
        before={"status": old},
        after={"status": status, "note": note},
    )
    await publish(session, Event(type="alarm.status_changed", data={"alarm_id": str(alarm.id)}))
    return alarm

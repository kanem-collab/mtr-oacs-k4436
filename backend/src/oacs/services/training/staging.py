"""The staging area [MTR, 15 Dec]: one unusual alarm teaches the model little, so held alarms wait
here, grouped by class, until about 8-10 similar ones have built up. Then they are released
together: sent to Label Studio for boxes, as one batch.

"Similar" is the same class for now. An alarm with two classes waits in both groups, and leaves
both once either releases it.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from oacs.core.errors import AppError
from oacs.models.alarms import Alarm
from oacs.models.training import TrainingSettings
from oacs.models.training.setting import HOLD_THRESHOLD_MAX, HOLD_THRESHOLD_MIN
from oacs.services.alarms.queries import get_alarms
from oacs.services.audit.record import Actor, record_change
from oacs.services.training.picks import (
    FALSE_ALARM,
    Outcome,
    Sender,
    decide,
    in_group,
    picks_of,
    verified_labels,
)
from oacs.services.verification.classes import active_list


async def settings(session: AsyncSession) -> TrainingSettings:
    found = await session.get(TrainingSettings, 1)
    if found is None:  # the migration adds the row; this covers a database without it
        found = TrainingSettings(id=1, hold_threshold=HOLD_THRESHOLD_MIN)
        session.add(found)
        await session.flush()
    return found


async def set_threshold(session: AsyncSession, actor: Actor, threshold: int) -> TrainingSettings:
    if not HOLD_THRESHOLD_MIN <= threshold <= HOLD_THRESHOLD_MAX:
        raise AppError(
            f"The threshold is {HOLD_THRESHOLD_MIN} to {HOLD_THRESHOLD_MAX}",
            code="invalid_threshold",
        )
    found = await settings(session)
    before = found.hold_threshold
    found.hold_threshold, found.updated_by = threshold, actor.user_id
    await record_change(
        session,
        actor,
        "training.hold_threshold_changed",
        entity=("training_settings", 1),
        before={"hold_threshold": before},
        after={"hold_threshold": threshold},
    )
    return found


@dataclass(frozen=True, slots=True)
class Group:
    group: str  # a class code, or "false_alarm"
    name: str
    colour: str | None
    alarms: list[Alarm]  # newest first


async def groups(session: AsyncSession) -> list[Group]:
    """Every class with held alarms, in class-list order, false alarms last."""
    verified = await verified_labels(session)
    picks = await picks_of(session, list(verified))
    held = {a: verified[a] for a, p in picks.items() if p.purpose == "hold"}
    alarms = {a.id: a for a in await get_alarms(session, list(held))}
    active = (await active_list(session)).classes
    classes: list[tuple[str, str, str | None]] = [(c.code, c.name, c.colour) for c in active]
    classes.append((FALSE_ALARM, "False alarm, no class", None))
    found = []
    for code, name, colour in classes:
        members = [alarms[a] for a, v in held.items() if in_group(v, code) and a in alarms]
        if members:
            members.sort(key=lambda a: a.occurred_at, reverse=True)
            found.append(Group(code, name, colour, members))
    return found


async def release(
    session: AsyncSession, actor: Actor, sender: Sender, group: str, cameras: Sequence[str]
) -> Outcome:
    """Send a full group's held alarms to Label Studio together. Refused until it is full."""
    threshold = (await settings(session)).hold_threshold
    found = next((g for g in await groups(session) if g.group == group), None)
    if found is None:
        raise AppError("No held alarms in this group", code="nothing_held")
    if len(found.alarms) < threshold:
        raise AppError(
            f"The group has {len(found.alarms)} of the {threshold} similar alarms it needs",
            code="group_not_ready",
        )
    return await decide(session, actor, sender, [a.id for a in found.alarms], "training", cameras)

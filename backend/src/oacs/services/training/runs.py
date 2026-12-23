"""Retraining runs [architecture §7.1]: choose the classes, then keep a fixed copy of what the run
learns from. A run takes every alarm of those classes that was sent for training and has its
boxes back for every camera. Alarms kept for testing, held or skipped are never in a run.
"""

import uuid
from collections.abc import Collection
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from oacs.core.errors import AppError, NotFoundError
from oacs.models.training import TrainingPick, TrainingRun, TrainingRunItem
from oacs.services.alarms.queries import get_alarms
from oacs.services.audit.record import Actor, record_change
from oacs.services.training.picks import (
    FALSE_ALARM,
    Verified,
    boxed,
    in_group,
    picks_of,
    verified_labels,
)
from oacs.services.verification.classes import active_list


class RunNotFoundError(NotFoundError):
    code = "run_not_found"


@dataclass(frozen=True, slots=True)
class Chosen:
    pick: TrainingPick
    verified: Verified


async def _known_groups(session: AsyncSession, groups: Collection[str]) -> list[str]:
    known = {c.code for c in (await active_list(session)).classes} | {FALSE_ALARM}
    if unknown := sorted(set(groups) - known):
        raise AppError(f"Not in the class list: {', '.join(unknown)}", code="invalid_class")
    return sorted(set(groups))


async def chosen(session: AsyncSession, groups: Collection[str]) -> list[Chosen]:
    """The boxed training alarms of any of these groups, each once."""
    wanted = await _known_groups(session, groups)
    verified = {
        a: v
        for a, v in (await verified_labels(session)).items()
        if any(in_group(v, g) for g in wanted)
    }
    picks = await picks_of(session, list(verified))
    return [
        Chosen(p, verified[a]) for a, p in picks.items() if p.purpose == "training" and boxed(p)
    ]


def _boxes(result: list[dict[str, Any]]) -> int:
    return sum(1 for r in result if r.get("type") == "videorectangle")


@dataclass(frozen=True, slots=True)
class Preview:
    alarms: int
    clips: int
    boxes: int


async def preview(session: AsyncSession, groups: Collection[str]) -> Preview:
    found = await chosen(session, groups) if groups else []
    tasks = [t for c in found for t in c.pick.tasks]
    return Preview(len(found), len(tasks), sum(_boxes(t.result or []) for t in tasks))


async def start_run(session: AsyncSession, actor: Actor, groups: Collection[str]) -> TrainingRun:
    """Keep a fixed copy of what the run learns from. Refused when there is nothing to learn."""
    if actor.user_id is None:
        raise AppError("Only a person starts a retraining run", code="not_a_person")
    wanted = await _known_groups(session, groups)
    if not wanted:
        raise AppError("Choose at least one class", code="no_classes")
    found = await chosen(session, wanted)
    if not found:
        raise AppError("None of these classes has boxed alarms yet", code="nothing_to_train")
    items = [
        TrainingRunItem(
            task_id=t.id,
            alarm_id=c.pick.alarm_id,
            media_id=t.media_id,
            camera=t.camera,
            verdict=c.verified.label.verdict,
            classes=sorted(c.verified.codes),
            result=list(t.result or []),
        )
        for c in found
        for t in c.pick.tasks
    ]
    run = TrainingRun(
        groups=wanted,
        class_list_version=(await active_list(session)).version,
        alarms=len(found),
        clips=len(items),
        boxes=sum(_boxes(i.result) for i in items),
        created_by=actor.user_id,
        items=items,
    )
    session.add(run)
    await session.flush()
    await session.refresh(run, ["number", "created_at", "status"])
    await record_change(
        session,
        actor,
        "training.run_started",
        entity=("training_run", run.id),
        after={"number": run.number, "groups": wanted, "alarms": run.alarms, "clips": run.clips},
    )
    return run


async def list_runs(session: AsyncSession) -> list[TrainingRun]:
    """Newest first."""
    return list(await session.scalars(select(TrainingRun).order_by(TrainingRun.number.desc())))


async def get_run(session: AsyncSession, run_id: uuid.UUID) -> TrainingRun:
    run = (
        await session.execute(
            select(TrainingRun)
            .where(TrainingRun.id == run_id)
            .options(selectinload(TrainingRun.items))
        )
    ).scalar_one_or_none()
    if run is None:
        raise RunNotFoundError("Run not found")
    return run


async def snapshot(session: AsyncSession, run: TrainingRun) -> dict[str, Any]:
    """The run as the ML team takes it: each clip, where its video is, and its boxes."""
    alarms = {a.id: a for a in await get_alarms(session, {i.alarm_id for i in run.items})}
    media = {m.id: m for a in alarms.values() for m in a.media}
    return {
        "run": run.number,
        "started_at": run.created_at.isoformat(),
        "classes": run.groups,
        "class_list_version": run.class_list_version,
        # Boxes are Label Studio video rectangles: x, y, width, height in % of the frame.
        "clips": [
            {
                "alarm": alarms[i.alarm_id].source_alarm_id,
                "alarm_id": str(i.alarm_id),
                "camera": i.camera,
                "video": media[i.media_id].storage_key,
                "verdict": i.verdict,
                "classes": i.classes,
                "boxes": i.result,
            }
            for i in run.items
        ],
    }

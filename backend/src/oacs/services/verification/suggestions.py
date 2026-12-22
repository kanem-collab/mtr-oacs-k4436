"""What a model says about an alarm. It never changes a label or the alarm's status."""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from oacs.core.errors import AppError
from oacs.core.events import Event, publish
from oacs.models.verification import Detection, Suggestion, SuggestionClass
from oacs.services.alarms.queries import get_alarm
from oacs.services.audit.record import Actor, record_change
from oacs.services.verification.classes import resolve_classes


@dataclass(frozen=True, slots=True)
class NewDetection:
    class_code: str
    camera: str
    confidence: float
    frame_start: int
    frame_end: int
    start_ms: int
    end_ms: int
    box: tuple[float, float, float, float]  # centre x, centre y, width, height


async def add_suggestion(
    session: AsyncSession,
    actor: Actor,
    alarm_id: uuid.UUID,
    *,
    source: str,
    model_name: str,
    model_version: str,
    model_type: str,
    classes: Sequence[tuple[str, float]],
    detections: Sequence[NewDetection],
) -> Suggestion:
    """Save one model run on an alarm: ``classes`` are (code, confidence) for the whole clip.
    Everything is kept, also what is below its class's threshold."""
    alarm = await get_alarm(session, alarm_id)
    codes = [code for code, _ in classes]
    if len(set(codes)) != len(codes):
        raise AppError("A class appears twice", code="invalid_class")
    known = await resolve_classes(session, {*codes, *(d.class_code for d in detections)})
    suggestion = Suggestion(
        alarm_id=alarm.id,
        source=source,
        model_name=model_name,
        model_version=model_version,
        model_type=model_type,
        classes=[
            SuggestionClass(class_id=known[code].id, confidence=confidence)
            for code, confidence in classes
        ],
        detections=[
            Detection(
                class_id=known[d.class_code].id,
                camera=d.camera,
                confidence=d.confidence,
                frame_start=d.frame_start,
                frame_end=d.frame_end,
                start_ms=d.start_ms,
                end_ms=d.end_ms,
                box_x=d.box[0],
                box_y=d.box[1],
                box_width=d.box[2],
                box_height=d.box[3],
            )
            for d in detections
        ],
    )
    session.add(suggestion)
    await session.flush()
    await record_change(
        session,
        actor,
        "alarm.suggested",
        entity=("alarm", alarm.id),
        after={
            "suggestion_id": str(suggestion.id),
            "source": source,
            "model": f"{model_name} {model_version}",
            "classes": dict(classes),
            "detections": len(detections),
        },
    )
    await publish(session, Event(type="alarm.suggested", data={"alarm_id": str(alarm.id)}))
    return suggestion


async def current_suggestions(session: AsyncSession, alarm_id: uuid.UUID) -> list[Suggestion]:
    """The newest run of each model on this alarm, newest first."""
    newest = (
        select(Suggestion.id)
        .where(Suggestion.alarm_id == alarm_id)
        .ext(distinct_on(Suggestion.source, Suggestion.model_name))
        .order_by(Suggestion.source, Suggestion.model_name, Suggestion.created_at.desc())
    )
    query = (
        select(Suggestion)
        .where(Suggestion.id.in_(newest))
        .order_by(Suggestion.created_at.desc())
        .options(
            selectinload(Suggestion.classes).selectinload(SuggestionClass.alarm_class),
            selectinload(Suggestion.detections).selectinload(Detection.alarm_class),
        )
        .execution_options(populate_existing=True)
    )
    return list(await session.scalars(query))

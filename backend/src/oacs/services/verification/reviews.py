"""Saving and reading what people decide about an alarm.

A save is one transaction: the verdict with its classes, arc segments and tags, the reviews of
the boxes, the alarm's status and the activity record. Nothing is overwritten.
"""

import uuid
from collections.abc import Collection, Sequence
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from oacs.core.errors import AppError, ConflictError, NotFoundError
from oacs.core.events import Event, publish
from oacs.models.verification import (
    Detection,
    DetectionReview,
    Label,
    LabelClass,
    LabelSegment,
    LabelTag,
    Suggestion,
)
from oacs.services.audit.record import Actor, record_change
from oacs.services.verification.classes import resolve_classes
from oacs.services.verification.status import after_verdict, lock_alarm


class DetectionNotFoundError(NotFoundError):
    code = "detection_not_found"


@dataclass(frozen=True, slots=True)
class BoxReview:
    detection_id: uuid.UUID
    verdict: str
    note: str | None = None
    reason: str | None = None


@dataclass(frozen=True, slots=True)
class NewLabel:
    verdict: str
    classes: tuple[str, ...] = ()
    segments: tuple[tuple[str, int, int], ...] = ()  # (camera, start_ms, end_ms)
    tags: tuple[str, ...] = ()
    note: str | None = None
    accepted_suggestion_id: uuid.UUID | None = None
    detections: tuple[BoxReview, ...] = field(default=())


async def save_review(
    session: AsyncSession,
    user_id: uuid.UUID,
    alarm_id: uuid.UUID,
    new: NewLabel,
    *,
    previous_label_id: int | None,
    source: str = "review",
) -> Label:
    """Add this person's label to the alarm.

    ``previous_label_id`` is the label they saw, or None for none. If someone else has labelled
    the alarm since, this raises instead of hiding their work.
    """
    alarm = await lock_alarm(session, alarm_id)
    previous = await current_label(session, alarm_id)
    if (previous.id if previous else None) != previous_label_id:
        raise ConflictError(
            "Someone else has labelled this alarm; load it again", code="label_changed"
        )
    known = await resolve_classes(session, new.classes)
    if new.accepted_suggestion_id is not None:
        found = await session.get(Suggestion, new.accepted_suggestion_id)
        if found is None or found.alarm_id != alarm_id:
            raise NotFoundError("Suggestion not found", code="suggestion_not_found")
    await _require_detections(session, alarm_id, [d.detection_id for d in new.detections])

    label = Label(
        alarm_id=alarm_id,
        source=source,
        verdict=new.verdict,
        note=new.note,
        accepted_suggestion_id=new.accepted_suggestion_id,
        created_by=user_id,
        classes=[LabelClass(class_id=c.id) for c in known.values()],
        segments=[
            LabelSegment(camera=camera, start_ms=start, end_ms=end)
            for camera, start, end in new.segments
        ],
        tags=[LabelTag(tag=tag) for tag in sorted(set(new.tags))],
    )
    session.add(label)
    await session.flush()
    _add_box_reviews(session, user_id, new.detections, label.id)

    old_status = alarm.verification_status
    alarm.verification_status = after_verdict(old_status, new.verdict)
    await record_change(
        session,
        Actor(user_id=user_id),
        "alarm.labelled",
        entity=("alarm", alarm_id),
        before={
            "status": old_status,
            "label_id": previous.id if previous else None,
            "verdict": previous.verdict if previous else None,
            "classes": sorted(c.alarm_class.code for c in previous.classes) if previous else [],
        },
        after={
            "status": alarm.verification_status,
            "label_id": label.id,
            "source": source,
            "verdict": new.verdict,
            "classes": sorted(known),
            "segments": len(new.segments),
            "tags": sorted(set(new.tags)),
            "detections": {str(d.detection_id): d.verdict for d in new.detections},
        },
    )
    await publish(session, Event(type="alarm.labelled", data={"alarm_id": str(alarm_id)}))
    return label


async def review_detection(
    session: AsyncSession, user_id: uuid.UUID, alarm_id: uuid.UUID, review: BoxReview
) -> None:
    """Mark one box correct or incorrect, without a verdict on the alarm. An unverified alarm
    is then in review."""
    alarm = await lock_alarm(session, alarm_id)
    await _require_detections(session, alarm_id, [review.detection_id])
    before = (await box_reviews(session, [review.detection_id])).get(review.detection_id)
    _add_box_reviews(session, user_id, [review], None)
    old_status = alarm.verification_status
    if old_status == "unverified":
        alarm.verification_status = "in_review"
    box = str(review.detection_id)
    await record_change(
        session,
        Actor(user_id=user_id),
        "detection.reviewed",
        entity=("alarm", alarm_id),
        before={
            "detection_id": box,
            "verdict": before.verdict if before else None,
            "status": old_status,
        },
        after={
            "detection_id": box,
            "verdict": review.verdict,
            "status": alarm.verification_status,
        },
    )
    await publish(session, Event(type="alarm.detection_reviewed", data={"alarm_id": str(alarm_id)}))


async def label_history(
    session: AsyncSession, alarm_id: uuid.UUID, *, limit: int | None = None
) -> list[Label]:
    """The alarm's labels, newest first. The first one is the current one."""
    query = (
        select(Label)
        .where(Label.alarm_id == alarm_id)
        .order_by(Label.id.desc())
        .limit(limit)
        .options(
            selectinload(Label.classes).selectinload(LabelClass.alarm_class),
            selectinload(Label.segments),
            selectinload(Label.tags),
        )
        .execution_options(populate_existing=True)
    )
    return list(await session.scalars(query))


async def current_label(session: AsyncSession, alarm_id: uuid.UUID) -> Label | None:
    return next(iter(await label_history(session, alarm_id, limit=1)), None)


async def current_labels(session: AsyncSession) -> list[Label]:
    """The current label of every alarm that has one, newest alarm label first."""
    newest = (
        select(Label.id)
        .ext(distinct_on(Label.alarm_id))
        .order_by(Label.alarm_id, Label.id.desc())
        .scalar_subquery()
    )
    query = (
        select(Label)
        .where(Label.id.in_(newest))
        .order_by(Label.id.desc())
        .options(
            selectinload(Label.classes).selectinload(LabelClass.alarm_class),
            selectinload(Label.segments),
        )
    )
    return list(await session.scalars(query))


async def box_reviews(
    session: AsyncSession, detection_ids: Collection[uuid.UUID]
) -> dict[uuid.UUID, DetectionReview]:
    """The newest review of each of these boxes that has one."""
    query = (
        select(DetectionReview)
        .where(DetectionReview.detection_id.in_(detection_ids))
        .ext(distinct_on(DetectionReview.detection_id))
        .order_by(DetectionReview.detection_id, DetectionReview.id.desc())
    )
    return {r.detection_id: r for r in await session.scalars(query)}


def _add_box_reviews(
    session: AsyncSession, user_id: uuid.UUID, reviews: Sequence[BoxReview], label_id: int | None
) -> None:
    session.add_all(
        DetectionReview(
            detection_id=r.detection_id,
            label_id=label_id,
            verdict=r.verdict,
            note=r.note,
            reason=r.reason,
            created_by=user_id,
        )
        for r in reviews
    )


async def _require_detections(
    session: AsyncSession, alarm_id: uuid.UUID, ids: Sequence[uuid.UUID]
) -> None:
    if len(set(ids)) != len(ids):
        raise AppError("A detection appears twice", code="duplicate_detection")
    if not ids:
        return
    query = (
        select(Detection.id)
        .join(Suggestion, Suggestion.id == Detection.suggestion_id)
        .where(Suggestion.alarm_id == alarm_id, Detection.id.in_(ids))
    )
    if set(ids) - set(await session.scalars(query)):
        raise DetectionNotFoundError("Detection not found on this alarm")

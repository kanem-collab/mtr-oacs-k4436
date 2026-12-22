"""People's work on one alarm: GET and POST /alarms/{id}/review, POST /alarms/{id}/status and
POST /alarms/{id}/detections/{id}/review. A connected system cannot write any of these."""

import uuid
from http import HTTPStatus

from fastapi import APIRouter
from sqlalchemy.ext.asyncio import AsyncSession

from oacs.api.deps import CurrentAuth, DbSession, require_permission
from oacs.core.errors import ErrorResponse
from oacs.schemas.verification.review import (
    DetectionReviewIn,
    LabelOut,
    ReviewCreate,
    ReviewOut,
    StatusChange,
    StatusOut,
)
from oacs.schemas.verification.suggestion import SuggestionOut
from oacs.services.alarms.queries import get_alarm
from oacs.services.audit.record import Actor
from oacs.services.auth.permissions import Permission
from oacs.services.auth.users import display_names
from oacs.services.verification.classes import current_codes
from oacs.services.verification.reviews import (
    box_reviews,
    label_history,
    review_detection,
    save_review,
)
from oacs.services.verification.status import change_status
from oacs.services.verification.suggestions import current_suggestions

router = APIRouter(
    prefix="/alarms/{alarm_id}",
    responses={404: {"model": ErrorResponse}},
)
can_review = require_permission(Permission.ALARMS_REVIEW)


@router.get("/review", dependencies=[require_permission(Permission.ALARMS_VIEW)])
async def alarm_review(alarm_id: uuid.UUID, db: DbSession) -> ReviewOut:
    """The alarm's status, every label, and what each model suggests."""
    return await _review(db, alarm_id)


@router.post(
    "/review",
    status_code=HTTPStatus.CREATED,
    dependencies=[can_review],
    responses={409: {"model": ErrorResponse}},
)
async def save_alarm_review(
    alarm_id: uuid.UUID, body: ReviewCreate, db: DbSession, auth: CurrentAuth
) -> ReviewOut:
    """Save a verdict with its classes, arc segments, tags and detection reviews, all or none.

    It is added to the alarm's history. 409 ``label_changed`` if someone else labelled the alarm
    after ``previous_label_id``.
    """
    await save_review(
        db, auth.user.id, alarm_id, body.to_new(), previous_label_id=body.previous_label_id
    )
    return await _review(db, alarm_id)


@router.post(
    "/detections/{detection_id}/review",
    status_code=HTTPStatus.CREATED,
    dependencies=[can_review],
)
async def save_detection_review(
    alarm_id: uuid.UUID,
    detection_id: uuid.UUID,
    body: DetectionReviewIn,
    db: DbSession,
    auth: CurrentAuth,
) -> ReviewOut:
    """Mark one detection correct or incorrect, before or without a verdict on the alarm."""
    await review_detection(db, auth.user.id, alarm_id, body.to_new(detection_id))
    return await _review(db, alarm_id)


@router.post(
    "/status",
    dependencies=[require_permission(Permission.ALARMS_REVIEW, Permission.ALARMS_CLOSE)],
    responses={409: {"model": ErrorResponse}},
)
async def set_status(
    alarm_id: uuid.UUID, body: StatusChange, db: DbSession, auth: CurrentAuth
) -> StatusOut:
    """Start or drop a review, send a true alarm to follow-up, or close its follow-up (with a
    note, and ``alarms.close``). Saving a verdict is what makes an alarm verified."""
    closing = body.status == "closed"
    auth.require(Permission.ALARMS_CLOSE if closing else Permission.ALARMS_REVIEW)
    alarm = await change_status(
        db,
        Actor.of(auth),
        alarm_id,
        body.status,
        note=body.note,
    )
    return StatusOut(verification_status=alarm.verification_status)


async def _review(db: AsyncSession, alarm_id: uuid.UUID) -> ReviewOut:
    alarm = await get_alarm(db, alarm_id)
    labels = await label_history(db, alarm_id)
    suggestions = await current_suggestions(db, alarm_id)
    reviews = await box_reviews(db, [d.id for s in suggestions for d in s.detections])
    names = await display_names(
        db, {x.created_by for x in labels} | {r.created_by for r in reviews.values()}
    )
    current = await current_codes(db, {c.class_id for x in labels for c in x.classes})
    return ReviewOut(
        alarm_id=alarm.id,
        verification_status=alarm.verification_status,
        labels=[LabelOut.build(x, current, names) for x in labels],
        suggestions=[SuggestionOut.build(s, reviews, names) for s in suggestions],
    )

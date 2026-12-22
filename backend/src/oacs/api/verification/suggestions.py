"""POST /alarms/{alarm_id}/suggestions."""

import uuid
from http import HTTPStatus

from fastapi import APIRouter

from oacs.api.deps import Caller, DbSession, require_permission
from oacs.core.errors import ErrorResponse
from oacs.schemas.verification.suggestion import SuggestionCreate, SuggestionCreated
from oacs.services.audit.record import Actor
from oacs.services.auth.permissions import Permission
from oacs.services.verification.suggestions import add_suggestion

router = APIRouter(prefix="/alarms", dependencies=[require_permission(Permission.ML_RUN)])


@router.post(
    "/{alarm_id}/suggestions",
    status_code=HTTPStatus.CREATED,
    responses={404: {"model": ErrorResponse}},
)
async def create_suggestion(
    alarm_id: uuid.UUID, body: SuggestionCreate, db: DbSession, caller: Caller
) -> SuggestionCreated:
    """Save one model run on an alarm: its classes for the clip, and its boxes.

    For the ML service, with a connected system's key. Send every result, also below its
    class's threshold. This never changes a verdict or the alarm's status.
    """
    suggestion = await add_suggestion(
        db,
        Actor.of(caller),
        alarm_id,
        source=body.source,
        model_name=body.model_name,
        model_version=body.model_version,
        model_type=body.model_type,
        classes=[(c.code, c.confidence) for c in body.classes],
        detections=[d.to_new() for d in body.detections],
    )
    return SuggestionCreated(id=suggestion.id)

"""GET /alarms/{alarm_id}."""

import uuid

from fastapi import APIRouter

from oacs.api.deps import DbSession, Links
from oacs.core.errors import ErrorResponse
from oacs.schemas.alarms.alarm import AlarmDetail
from oacs.services.alarms.queries import get_alarm

router = APIRouter()


@router.get("/{alarm_id}", responses={404: {"model": ErrorResponse}})
async def alarm_detail(alarm_id: uuid.UUID, db: DbSession, links: Links) -> AlarmDetail:
    """One alarm with every field and its video and images."""
    return AlarmDetail.build(await get_alarm(db, alarm_id), links)

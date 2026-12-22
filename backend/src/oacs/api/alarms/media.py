"""POST /alarms/{alarm_id}/media."""

import logging
import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Form, UploadFile, status

from oacs.api.deps import Caller, DbSession, Links, MediaStorage, require_permission
from oacs.core.errors import ErrorResponse
from oacs.schemas.alarms.alarm import AlarmDetail
from oacs.services.alarms.uploads import upload_media
from oacs.services.auth.permissions import Permission
from oacs.services.auth.systems import SystemContext

logger = logging.getLogger(__name__)

router = APIRouter(dependencies=[require_permission(Permission.DATA_IMPORT)])


@router.post(
    "/{alarm_id}/media",
    status_code=status.HTTP_201_CREATED,
    responses={code: {"model": ErrorResponse} for code in (400, 404, 409, 413)},
)
async def add_alarm_media(
    alarm_id: uuid.UUID,
    file: UploadFile,
    camera: Annotated[Literal["left", "right"], Form()],
    db: DbSession,
    storage: MediaStorage,
    links: Links,
    caller: Caller,
) -> AlarmDetail:
    """Add a JPEG image or MP4 video the alarm lacks. 409 if it already has that one."""
    alarm = await upload_media(db, storage, alarm_id, camera=camera, file=file.file)
    who = caller.system.id if isinstance(caller, SystemContext) else caller.user.id
    logger.info("File from the %s camera added to alarm %s by %s", camera, alarm_id, who)
    return AlarmDetail.build(alarm, links)

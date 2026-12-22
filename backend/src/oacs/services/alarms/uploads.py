"""Adding a file by hand to an alarm that lacks one, for example when OPMS had none."""

import asyncio
import uuid
from typing import BinaryIO

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from oacs.core.errors import AppError, ConflictError
from oacs.core.storage import Storage
from oacs.models.alarms import Alarm, Line
from oacs.services.alarms.ingest import MediaRecord, add_media
from oacs.services.alarms.queries import AlarmNotFoundError

MAX_UPLOAD_BYTES = 200 * 1024 * 1024  # OPMS clips are about 3 MB


class UploadError(AppError):
    code = "invalid_file"


class MediaExistsError(ConflictError):
    code = "media_exists"


async def upload_media(
    db: AsyncSession, storage: Storage, alarm_id: uuid.UUID, *, camera: str, file: BinaryIO
) -> Alarm:
    """Store a JPEG image or MP4 clip as the alarm's file from this camera.

    Never replaces a file: what OPMS sent is the evidence. Returns the alarm with its files.
    """
    # Locked, so that two uploads of the same file cannot both find the place empty.
    alarm = await db.scalar(select(Alarm).where(Alarm.id == alarm_id).with_for_update())
    if alarm is None:
        raise AlarmNotFoundError("Alarm not found")
    kind, content_type, extension = await asyncio.to_thread(_recognise, file)
    size = await asyncio.to_thread(file.seek, 0, 2)
    if size > MAX_UPLOAD_BYTES:
        raise UploadError(
            f"The file is larger than {MAX_UPLOAD_BYTES // 1024**2} MB",
            code="file_too_large",
            status_code=413,
        )
    await db.refresh(alarm, ["media"])
    if any((m.kind, m.camera, m.variant) == (kind, camera, "original") for m in alarm.media):
        raise MediaExistsError(f"This alarm already has a {camera} {kind}")

    line = await db.get_one(Line, alarm.line_code)
    key = f"uploads/{alarm.line_code}/{alarm.operating_day:%Y/%m/%d}/{uuid.uuid4()}.{extension}"
    record = MediaRecord(
        kind=kind,
        camera=camera,
        spectrum=line.left_spectrum if camera == "left" else line.right_spectrum,
        storage_key=key,
        content_type=content_type,
        size_bytes=size,
        sha256=await storage.save(key, file),
    )
    await add_media(db, alarm_id, (record,))
    return (
        await db.scalars(
            select(Alarm)
            .where(Alarm.id == alarm_id)
            .options(selectinload(Alarm.media))
            .execution_options(populate_existing=True)
        )
    ).one()


def _recognise(file: BinaryIO) -> tuple[str, str, str]:
    """(kind, content type, extension), from the contents: a name can say anything."""
    file.seek(0)
    start = file.read(12)
    if start.startswith(b"\xff\xd8\xff"):
        return "image", "image/jpeg", "jpg"
    if start[4:8] == b"ftyp":
        return "video", "video/mp4", "mp4"
    raise UploadError("Only JPEG images and MP4 videos can be added")

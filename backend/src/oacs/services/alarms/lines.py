"""The lines OACS covers and the trains fitted with OPMS on each: set up by ``oacs set-line``."""

from collections.abc import Collection
from datetime import time

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from oacs.core.errors import AppError, ConflictError
from oacs.models.alarms import Alarm, Line, MediaFile, Train
from oacs.services.alarms.ingest import ensure_train


async def set_line(
    db: AsyncSession,
    code: str,
    *,
    name: str | None = None,
    opms_line_id: str | None = None,
    trains: Collection[str] = (),
    data_cutoff: time | None = None,
    left_spectrum: str | None = None,
    right_spectrum: str | None = None,
) -> tuple[Line, list[str]]:
    """Add a line, or change what is given on an existing one. Trains are added, never removed:
    alarms refer to them. A camera's spectrum also applies to the files OPMS sent before.
    Returns the line and all its trains."""
    line = await db.get(Line, code)
    if line is None:
        if not name or not opms_line_id:
            raise AppError("A new line needs a name and its OPMS line number", code="invalid_line")
        line = Line(code=code, name=name, opms_line_id=opms_line_id)
    if opms_line_id is not None:
        holder = await db.scalar(
            select(Line.code).where(Line.opms_line_id == opms_line_id, Line.code != code)
        )
        if holder is not None:
            raise ConflictError(f"Line {holder!r} already has the OPMS line number {opms_line_id}")
        line.opms_line_id = opms_line_id
    if name is not None:
        line.name = name
    if data_cutoff is not None:
        if not time(1, 0) <= data_cutoff <= time(12, 0):
            raise AppError("The cut-off must be between 01:00 and 12:00", code="invalid_line")
        line.data_cutoff = data_cutoff
    db.add(line)
    await db.flush()
    for camera, spectrum in (("left", left_spectrum), ("right", right_spectrum)):
        if spectrum is None:
            continue
        setattr(line, f"{camera}_spectrum", spectrum)
        await db.execute(
            update(MediaFile)
            .where(
                MediaFile.camera == camera,
                MediaFile.alarm_id.in_(
                    select(Alarm.id).where(Alarm.line_code == code, Alarm.source == "opms")
                ),
            )
            .values(spectrum=spectrum)
            .execution_options(synchronize_session=False)
        )
    await db.flush()
    for train in trains:
        await ensure_train(db, line_code=code, opms_train_no=train.upper())
    await db.refresh(line)
    held = await db.scalars(
        select(Train.opms_train_no).filter_by(line_code=code).order_by(Train.opms_train_no)
    )
    return line, list(held)

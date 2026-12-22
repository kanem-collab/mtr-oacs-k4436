"""Writing alarms and their files. Every source (the demo seed now, the OPMS connector later)
goes through ``upsert_alarm``, so the rules live in one place:

- One alarm per (source, line, source alarm ID). Importing it again updates it in place.
- A re-import never touches ``verification_status``: it must not undo a person's work.
- The alarm's files are replaced by the files sent, and ``media_complete`` is worked out from
  them.
"""

import uuid
from collections.abc import Collection, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import Boolean, delete, literal_column, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from oacs.core.errors import AppError
from oacs.models.alarms import Alarm, Line, MediaFile, Train
from oacs.models.alarms._common import CAMERAS, MEDIA_KINDS, SOURCES

# An alarm is complete when all four slots hold an original file, visible light or infrared.
COMPLETE_SLOTS = frozenset((kind, camera) for kind in MEDIA_KINDS for camera in CAMERAS)


class InvalidAlarmError(AppError):
    code = "invalid_alarm"


@dataclass(frozen=True)
class MediaRecord:
    kind: str
    camera: str
    storage_key: str
    content_type: str
    size_bytes: int
    spectrum: str = "visible"
    variant: str = "original"
    sha256: bytes | None = None
    duration_ms: int | None = None
    width: int | None = None
    height: int | None = None


@dataclass(frozen=True)
class AlarmRecord:
    source_alarm_id: str
    line_code: str
    train_no: str
    occurred_at: datetime
    operating_day: date
    track: str | None = None
    fault_section: str | None = None
    station: str | None = None
    next_station: str | None = None
    distance_from_last_station: Decimal | None = None
    chainage: Decimal | None = None
    equipment_name: str | None = None
    equipment_kind: str | None = None
    equipment_distance: Decimal | None = None
    speed: Decimal | None = None
    fault_item: str | None = None
    fault_type: str | None = None
    fault_value: Decimal | None = None
    fault_unit: str | None = None
    grade: str | None = None
    opms_state: str | None = None
    context_label: str | None = None
    raw_record: dict[str, Any] = field(default_factory=dict)
    media: tuple[MediaRecord, ...] = ()


@dataclass(frozen=True)
class UpsertResult:
    alarm: Alarm
    created: bool


@dataclass(frozen=True)
class UpsertCounts:
    created: int
    updated: int


async def ensure_line(session: AsyncSession, *, code: str, name: str, opms_line_id: str) -> None:
    """Add the line if it is not there yet. An existing line is left as it is."""
    await session.execute(
        insert(Line)
        .values(code=code, name=name, opms_line_id=opms_line_id)
        .on_conflict_do_nothing(index_elements=[Line.code])
    )


async def ensure_train(session: AsyncSession, *, line_code: str, opms_train_no: str) -> None:
    """Add the train to its line if it is not there yet."""
    await session.execute(
        insert(Train)
        .values(line_code=line_code, opms_train_no=opms_train_no)
        .on_conflict_do_nothing(index_elements=[Train.line_code, Train.opms_train_no])
    )


def is_media_complete(media: Sequence[MediaRecord | MediaFile]) -> bool:
    present = {(m.kind, m.camera) for m in media if m.variant == "original"}
    return present >= COMPLETE_SLOTS


def _check(source: str, record: AlarmRecord) -> None:
    if source not in SOURCES:
        raise InvalidAlarmError(f"Unknown source {source!r}")
    if record.occurred_at.tzinfo is None:
        raise InvalidAlarmError("occurred_at must include a time zone")
    slots = [(m.kind, m.camera, m.spectrum, m.variant) for m in record.media]
    if len(slots) != len(set(slots)):
        raise InvalidAlarmError("Two files for the same slot (kind, camera, spectrum, variant)")


async def upsert_alarm(session: AsyncSession, source: str, record: AlarmRecord) -> UpsertResult:
    """Insert the alarm, or update it if this source already sent it, and replace its files.

    The alarm's line and train must exist (see ``ensure_line`` and ``ensure_train``).
    """
    _check(source, record)
    ((alarm_id, created),) = await _upsert(session, source, [record])
    await replace_media(session, alarm_id, record.media)

    alarm = (
        await session.execute(
            select(Alarm).where(Alarm.id == alarm_id).execution_options(populate_existing=True)
        )
    ).scalar_one()
    return UpsertResult(alarm=alarm, created=created)


async def upsert_records(
    session: AsyncSession, source: str, records: Collection[AlarmRecord]
) -> UpsertCounts:
    """``upsert_alarm`` for many alarms in one statement. Leaves their files as they are."""
    for record in records:
        _check(source, record)
    # One statement cannot update a row twice: of two copies, the later wins.
    unique = {(r.line_code, r.source_alarm_id): r for r in records}
    rows = await _upsert(session, source, list(unique.values())) if unique else []
    created = sum(is_new for _, is_new in rows)
    return UpsertCounts(created=created, updated=len(rows) - created)


async def replace_media(
    session: AsyncSession, alarm_id: uuid.UUID, media: tuple[MediaRecord, ...]
) -> None:
    """Make these the alarm's files, and work out ``media_complete`` again."""
    await session.execute(delete(MediaFile).where(MediaFile.alarm_id == alarm_id))
    await _insert_media(session, alarm_id, media, complete=is_media_complete(media))


async def add_media(
    session: AsyncSession, alarm_id: uuid.UUID, media: tuple[MediaRecord, ...]
) -> None:
    """Add these files, in place of any of the same kind and camera, and keep the others."""
    rows = list(await session.scalars(select(MediaFile).filter_by(alarm_id=alarm_id)))
    new = {(m.kind, m.camera, m.variant) for m in media}
    kept = [row for row in rows if (row.kind, row.camera, row.variant) not in new]
    for row in rows:
        if row not in kept:
            await session.delete(row)
    await session.flush()
    await _insert_media(session, alarm_id, media, complete=is_media_complete([*kept, *media]))


async def _insert_media(
    session: AsyncSession, alarm_id: uuid.UUID, media: tuple[MediaRecord, ...], *, complete: bool
) -> None:
    session.add_all(
        MediaFile(
            alarm_id=alarm_id,
            kind=m.kind,
            camera=m.camera,
            spectrum=m.spectrum,
            variant=m.variant,
            storage_key=m.storage_key,
            content_type=m.content_type,
            size_bytes=m.size_bytes,
            sha256=m.sha256,
            duration_ms=m.duration_ms,
            width=m.width,
            height=m.height,
        )
        for m in media
    )
    await session.execute(update(Alarm).where(Alarm.id == alarm_id).values(media_complete=complete))
    await session.flush()


async def _upsert(
    session: AsyncSession, source: str, records: Sequence[AlarmRecord]
) -> list[tuple[uuid.UUID, bool]]:
    """Insert or update the alarms, without their files. Returns (id, is new) for each."""
    values = [
        {
            "source": source,
            "source_alarm_id": record.source_alarm_id,
            "line_code": record.line_code,
            "train_no": record.train_no,
            "occurred_at": record.occurred_at,
            "operating_day": record.operating_day,
            "track": record.track,
            "fault_section": record.fault_section,
            "station": record.station,
            "next_station": record.next_station,
            "distance_from_last_station": record.distance_from_last_station,
            "chainage": record.chainage,
            "equipment_name": record.equipment_name,
            "equipment_kind": record.equipment_kind,
            "equipment_distance": record.equipment_distance,
            "speed": record.speed,
            "fault_item": record.fault_item,
            "fault_type": record.fault_type,
            "fault_value": record.fault_value,
            "fault_unit": record.fault_unit,
            "grade": record.grade,
            "opms_state": record.opms_state,
            "context_label": record.context_label,
            "raw_record": record.raw_record,
        }
        for record in records
    ]
    key = {"source", "line_code", "source_alarm_id"}
    new = insert(Alarm).values(values)
    statement = new.on_conflict_do_update(
        constraint="uq_alarms_source_line_code_source_alarm_id",
        # verification_status is deliberately absent: a re-import keeps a person's verdict.
        set_={name: new.excluded[name] for name in values[0] if name not in key},
    ).returning(
        Alarm.id,
        # xmax is 0 on a row this statement inserted, and set on one it updated.
        literal_column("xmax = 0", Boolean),
    )
    return [(alarm_id, bool(created)) for alarm_id, created in await session.execute(statement)]

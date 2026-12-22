"""Reading alarms for the API: the filtered, paged queue, one alarm, and the filter values."""

import base64
import binascii
import json
import uuid
from collections.abc import Collection
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

from sqlalchemy import Select, func, or_, select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from oacs.core.errors import AppError, NotFoundError
from oacs.models.alarms import Alarm, Line, MediaFile, Train

DEFAULT_PAGE_SIZE = 50
MAX_PAGE_SIZE = 200


# What the free-text search looks in.
SEARCHED_COLUMNS = (
    Alarm.source_alarm_id,
    Alarm.station,
    Alarm.next_station,
    Alarm.fault_section,
    Alarm.train_no,
)


class InvalidCursorError(AppError):
    code = "invalid_cursor"


@dataclass(frozen=True)
class AlarmFilters:
    """Each field narrows the list; a list field matches any of its values; empty means all."""

    # Free text: part of the alarm ID, station, next station, section or train number, any case.
    search: str | None = None
    lines: tuple[str, ...] = ()
    trains: tuple[str, ...] = ()
    # Operating days, inclusive at both ends.
    day_from: date | None = None
    day_to: date | None = None
    tracks: tuple[str, ...] = ()
    fault_types: tuple[str, ...] = ()
    fault_sections: tuple[str, ...] = ()
    grades: tuple[str, ...] = ()
    context_labels: tuple[str, ...] = ()
    statuses: tuple[str, ...] = ()
    media_complete: bool | None = None


@dataclass(frozen=True)
class Cursor:
    """Where a page ended: the last alarm's (occurred_at, id), in the queue's sort order."""

    occurred_at: datetime
    id: uuid.UUID

    def encode(self) -> str:
        raw = json.dumps({"t": self.occurred_at.isoformat(), "id": str(self.id)})
        return base64.urlsafe_b64encode(raw.encode()).decode().rstrip("=")

    @classmethod
    def decode(cls, value: str) -> "Cursor":
        try:
            padded = value + "=" * (-len(value) % 4)
            data = json.loads(base64.urlsafe_b64decode(padded.encode()))
            cursor = cls(datetime.fromisoformat(data["t"]), uuid.UUID(data["id"]))
        except (binascii.Error, ValueError, KeyError, TypeError) as exc:
            raise InvalidCursorError(
                "The cursor is not valid; start again from the first page"
            ) from exc
        if cursor.occurred_at.tzinfo is None:
            raise InvalidCursorError("The cursor is not valid; start again from the first page")
        return cursor


def apply_filters(query: Select[Alarm], filters: AlarmFilters) -> Select[Alarm]:
    if filters.day_from and filters.day_to and filters.day_from > filters.day_to:
        raise AppError("'from' must not be after 'to'", code="invalid_date_range")
    columns = (
        (Alarm.line_code, filters.lines),
        (Alarm.train_no, filters.trains),
        (Alarm.track, filters.tracks),
        (Alarm.fault_type, filters.fault_types),
        (Alarm.fault_section, filters.fault_sections),
        (Alarm.grade, filters.grades),
        (Alarm.context_label, filters.context_labels),
        (Alarm.verification_status, filters.statuses),
    )
    for column, values in columns:
        if values:
            query = query.where(column.in_(values))
    if filters.search and (needle := filters.search.strip()):
        query = query.where(
            or_(*(column.icontains(needle, autoescape=True) for column in SEARCHED_COLUMNS))
        )
    if filters.day_from:
        query = query.where(Alarm.operating_day >= filters.day_from)
    if filters.day_to:
        query = query.where(Alarm.operating_day <= filters.day_to)
    if filters.media_complete is not None:
        query = query.where(Alarm.media_complete.is_(filters.media_complete))
    return query


async def list_alarms(
    session: AsyncSession,
    filters: AlarmFilters,
    *,
    limit: int = DEFAULT_PAGE_SIZE,
    cursor: str | None = None,
) -> tuple[list[Alarm], str | None]:
    """One page of alarms, newest first, and the cursor for the next page (None on the last).

    Keyset paging on (occurred_at, id) uses the queue index, and new alarms arriving between
    pages cannot shift rows across pages the way OFFSET would.
    """
    limit = max(1, min(limit, MAX_PAGE_SIZE))
    query = apply_filters(select(Alarm), filters)
    if cursor:
        after = Cursor.decode(cursor)
        query = query.where(tuple_(Alarm.occurred_at, Alarm.id) < (after.occurred_at, after.id))
    query = (
        query.order_by(Alarm.occurred_at.desc(), Alarm.id.desc())
        .limit(limit + 1)
        .options(selectinload(Alarm.media))
    )
    rows = list((await session.execute(query)).scalars())
    if len(rows) <= limit:
        return rows, None
    page = rows[:limit]
    return page, Cursor(page[-1].occurred_at, page[-1].id).encode()


async def line_codes(session: AsyncSession) -> list[str]:
    """The code of every line, sorted."""
    return list(await session.scalars(select(Line.code).order_by(Line.code)))


async def count_alarms(session: AsyncSession, filters: AlarmFilters) -> int:
    """How many alarms match the filters, across every page."""
    query = apply_filters(select(func.count()).select_from(Alarm), filters)
    return (await session.execute(query)).scalar_one()


@dataclass(frozen=True)
class FilterValues:
    lines: list[tuple[str, str, list[str]]]  # (code, name, train numbers)
    tracks: list[str]
    fault_types: list[str]
    fault_sections: list[str]
    grades: list[str]
    context_labels: list[str]
    earliest: datetime | None
    latest: datetime | None


async def filter_values(session: AsyncSession) -> FilterValues:
    """The values each filter can take: every line and train, and the distinct values in use."""

    async def distinct(column: Any) -> list[str]:
        query = select(column).where(column.is_not(None)).distinct().order_by(column)
        return list((await session.execute(query)).scalars())

    trains: dict[str, list[str]] = {}
    for line_code, train_no in await session.execute(
        select(Train.line_code, Train.opms_train_no).order_by(Train.opms_train_no)
    ):
        trains.setdefault(line_code, []).append(train_no)
    lines = [
        (code, name, trains.get(code, []))
        for code, name in await session.execute(select(Line.code, Line.name).order_by(Line.code))
    ]
    earliest, latest = (
        await session.execute(select(func.min(Alarm.occurred_at), func.max(Alarm.occurred_at)))
    ).one()
    return FilterValues(
        lines=lines,
        tracks=await distinct(Alarm.track),
        fault_types=await distinct(Alarm.fault_type),
        fault_sections=await distinct(Alarm.fault_section),
        grades=await distinct(Alarm.grade),
        context_labels=await distinct(Alarm.context_label),
        earliest=earliest,
        latest=latest,
    )


class AlarmNotFoundError(NotFoundError):
    code = "alarm_not_found"


async def get_alarm(session: AsyncSession, alarm_id: uuid.UUID) -> Alarm:
    """One alarm with its files. Raises AlarmNotFoundError if there is none."""
    alarm = (
        await session.execute(
            select(Alarm).where(Alarm.id == alarm_id).options(selectinload(Alarm.media))
        )
    ).scalar_one_or_none()
    if alarm is None:
        raise AlarmNotFoundError("Alarm not found")
    return alarm


async def get_alarms(session: AsyncSession, alarm_ids: Collection[uuid.UUID]) -> list[Alarm]:
    """These alarms with their files, newest first. Missing ones are left out."""
    if not alarm_ids:
        return []
    query = (
        select(Alarm)
        .where(Alarm.id.in_(alarm_ids))
        .order_by(Alarm.occurred_at.desc(), Alarm.id.desc())
        .options(selectinload(Alarm.media))
    )
    return list(await session.scalars(query))


class MediaFileNotFoundError(NotFoundError):
    code = "media_not_found"


async def get_media_file(session: AsyncSession, media_id: uuid.UUID) -> MediaFile:
    media = await session.get(MediaFile, media_id)
    if media is None:
        raise MediaFileNotFoundError("Media file not found")
    return media


async def next_unverified(session: AsyncSession, filters: AlarmFilters) -> Alarm | None:
    """The oldest unverified alarm that matches the filters, with its files."""
    query = (
        apply_filters(select(Alarm), filters)
        .where(Alarm.verification_status == "unverified")
        .order_by(Alarm.occurred_at, Alarm.id)
        .limit(1)
        .options(selectinload(Alarm.media))
    )
    return (await session.execute(query)).scalar_one_or_none()

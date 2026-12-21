"""Reading alarms for the API: the filtered, paged queue, one alarm, and the filter values."""

import base64
import binascii
import json
import uuid
from dataclasses import dataclass
from datetime import date, datetime

from sqlalchemy import Select, select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from oacs.core.errors import AppError
from oacs.models.alarms import Alarm

DEFAULT_PAGE_SIZE = 50
MAX_PAGE_SIZE = 200


class InvalidCursorError(AppError):
    code = "invalid_cursor"


@dataclass(frozen=True)
class AlarmFilters:
    """Each field narrows the list; a list field matches any of its values; empty means all."""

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

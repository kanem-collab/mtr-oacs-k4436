"""GET /alarms."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query

from oacs.api.deps import DbSession, Links
from oacs.schemas.alarms.alarm import AlarmPage, AlarmSummary
from oacs.services.alarms.queries import (
    DEFAULT_PAGE_SIZE,
    MAX_PAGE_SIZE,
    AlarmFilters,
    count_alarms,
    list_alarms,
)

router = APIRouter()

Many = Annotated[list[str], Query()]


@router.get("")
async def alarm_queue(
    db: DbSession,
    links: Links,
    search: Annotated[str | None, Query(max_length=64)] = None,
    line: Many = [],  # noqa: B006 - FastAPI copies query defaults
    train: Many = [],  # noqa: B006
    day_from: Annotated[date | None, Query(alias="from")] = None,
    day_to: Annotated[date | None, Query(alias="to")] = None,
    track: Many = [],  # noqa: B006
    fault_type: Many = [],  # noqa: B006
    fault_section: Many = [],  # noqa: B006
    grade: Many = [],  # noqa: B006
    context_label: Many = [],  # noqa: B006
    status: Many = [],  # noqa: B006
    media_complete: bool | None = None,
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = DEFAULT_PAGE_SIZE,
    cursor: Annotated[str | None, Query(max_length=512)] = None,
) -> AlarmPage:
    """Alarms newest first, a page at a time.

    ``search`` matches alarms whose ID, station, next station, section or train number contains
    it, in any case, and works with the other filters. Repeat a filter
    to match any of several values (``?line=tml&line=tcl``). ``from`` and ``to``
    are operating days, inclusive. Pass the response's ``next_cursor`` as ``cursor`` for the next
    page. ``total`` counts every alarm that matches the filters, on all pages.
    """
    filters = AlarmFilters(
        search=search,
        lines=tuple(line),
        trains=tuple(train),
        day_from=day_from,
        day_to=day_to,
        tracks=tuple(track),
        fault_types=tuple(fault_type),
        fault_sections=tuple(fault_section),
        grades=tuple(grade),
        context_labels=tuple(context_label),
        statuses=tuple(status),
        media_complete=media_complete,
    )
    alarms, next_cursor = await list_alarms(db, filters, limit=limit, cursor=cursor)
    total = await count_alarms(db, filters)
    return AlarmPage(
        items=[AlarmSummary.build(a, links) for a in alarms], next_cursor=next_cursor, total=total
    )

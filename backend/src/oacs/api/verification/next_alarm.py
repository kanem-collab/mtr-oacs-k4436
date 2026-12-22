"""GET /alarms/next-unverified."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query

from oacs.api.deps import DbSession, Links, require_permission
from oacs.schemas.alarms.alarm import AlarmSummary
from oacs.services.alarms.queries import AlarmFilters, next_unverified
from oacs.services.auth.permissions import Permission

router = APIRouter(prefix="/alarms", dependencies=[require_permission(Permission.ALARMS_VIEW)])

Many = Annotated[list[str], Query()]


@router.get("/next-unverified")
async def next_unverified_alarm(
    db: DbSession,
    links: Links,
    line: Many = [],  # noqa: B006 - FastAPI copies query defaults
    train: Many = [],  # noqa: B006
    day_from: Annotated[date | None, Query(alias="from")] = None,
    day_to: Annotated[date | None, Query(alias="to")] = None,
    track: Many = [],  # noqa: B006
    fault_type: Many = [],  # noqa: B006
    fault_section: Many = [],  # noqa: B006
    grade: Many = [],  # noqa: B006
    context_label: Many = [],  # noqa: B006
    media_complete: bool | None = None,
) -> AlarmSummary | None:
    """The oldest unverified alarm that matches the queue's filters; null if there is none."""
    alarm = await next_unverified(
        db,
        AlarmFilters(
            lines=tuple(line),
            trains=tuple(train),
            day_from=day_from,
            day_to=day_to,
            tracks=tuple(track),
            fault_types=tuple(fault_type),
            fault_sections=tuple(fault_section),
            grades=tuple(grade),
            context_labels=tuple(context_label),
            media_complete=media_complete,
        ),
    )
    return AlarmSummary.build(alarm, links) if alarm else None

"""GET /alarms/filters."""

from fastapi import APIRouter

from oacs.api.deps import DbSession
from oacs.models.alarms._common import VERIFICATION_STATUSES
from oacs.schemas.alarms.filters import FilterOptions, LineOption
from oacs.services.alarms.queries import filter_values

router = APIRouter()


@router.get("/filters")
async def alarm_filters(db: DbSession) -> FilterOptions:
    """The values each queue filter can take, so the MMI does not hard-code them."""
    values = await filter_values(db)
    return FilterOptions(
        lines=[LineOption(code=c, name=n, trains=t) for c, n, t in values.lines],
        tracks=values.tracks,
        fault_types=values.fault_types,
        fault_sections=values.fault_sections,
        grades=values.grades,
        context_labels=values.context_labels,
        verification_statuses=list(VERIFICATION_STATUSES),
        earliest=values.earliest,
        latest=values.latest,
    )

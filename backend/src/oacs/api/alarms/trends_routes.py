"""Station alarm trends endpoint."""

from datetime import date

from fastapi import APIRouter, Query

from oacs.api.alarms.trends import get_monthly_station_counts, get_monthly_station_trends
from oacs.api.deps import DbSession

router = APIRouter()


@router.get("/trends/test")
async def test_endpoint():
    """Test endpoint to verify auth is working."""
    return {"status": "ok", "message": "auth working"}


@router.get("/trends/monthly-by-station")
async def monthly_station_trends(
    db: DbSession,
    months: int = 12,
    line: str | None = None,
    station: str | None = None,
    since: date | None = None,
):
    """Get monthly alarm counts grouped by station."""
    return await get_monthly_station_trends(
        db, months=months, line=line, station=station, since=since
    )


@router.get("/trends/monthly-counts")
async def monthly_station_counts(
    db: DbSession, months: int = Query(12, ge=1, le=60), line: str | None = None
):
    """Alarms per station per operating month, oldest month first."""
    return await get_monthly_station_counts(db, months=months, line=line)

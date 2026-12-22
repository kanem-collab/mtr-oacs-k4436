"""Station alarm trends endpoint."""

from fastapi import APIRouter

from oacs.api.deps import DbSession
from oacs.api.alarms.trends import get_monthly_station_trends

router = APIRouter()


@router.get("/trends/test")
async def test_endpoint():
    """Test endpoint to verify auth is working."""
    return {"status": "ok", "message": "auth working"}


@router.get("/trends/monthly-by-station")
async def monthly_station_trends(db: DbSession, months: int = 12):
    """Get monthly alarm counts grouped by station."""
    return await get_monthly_station_trends(db, months=months)

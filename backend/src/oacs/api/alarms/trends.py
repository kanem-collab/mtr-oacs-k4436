"""Alarm trends and reports."""

from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from oacs.models.alarms import Alarm


async def get_monthly_station_trends(session: AsyncSession, months: int = 12) -> list[dict]:
    """Get alarm details by station for each month in the last N months."""
    cutoff = datetime.utcnow() - timedelta(days=30 * months)

    stmt = (
        select(
            func.to_char(func.date_trunc("month", Alarm.occurred_at), "YYYY-MM").label("month"),
            Alarm.station,
            Alarm.next_station,
            Alarm.track,
            Alarm.chainage,
            Alarm.speed,
            Alarm.occurred_at,
        )
        .where(Alarm.occurred_at >= cutoff)
        .where(Alarm.station.isnot(None))
        .order_by(func.date_trunc("month", Alarm.occurred_at).desc(), Alarm.station)
    )

    result = await session.execute(stmt)
    rows = result.fetchall()

    return [
        {
            "month": row[0],
            "station": row[1],
            "next_station": row[2],
            "track": row[3],
            "chainage": float(row[4]) if row[4] else None,
            "speed": float(row[5]) if row[5] else None,
            "occurred_at": row[6].isoformat() if row[6] else None,
        }
        for row in rows
    ]

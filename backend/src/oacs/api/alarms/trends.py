"""Alarm trends and reports."""

from datetime import date, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from oacs.models.alarms import Alarm


async def get_monthly_station_trends(
    session: AsyncSession,
    months: int = 12,
    line: str | None = None,
    station: str | None = None,
    since: date | None = None,
) -> list[dict]:
    """Get alarm details by station for each month in the last N months."""
    cutoff = datetime.utcnow() - timedelta(days=30 * months)

    stmt = (
        select(
            func.to_char(Alarm.operating_day, "YYYY-MM").label("month"),
            Alarm.station,
            Alarm.next_station,
            Alarm.track,
            Alarm.chainage,
            Alarm.speed,
            Alarm.occurred_at,
            Alarm.line_code,
        )
        .where(Alarm.occurred_at >= cutoff)
        .where(Alarm.station.isnot(None))
        .order_by(func.date_trunc("month", Alarm.occurred_at).desc(), Alarm.station)
    )

    if line:
        stmt = stmt.where(Alarm.line_code == line)
    if station:
        stmt = stmt.where(Alarm.station == station)
    if since:
        stmt = stmt.where(Alarm.operating_day >= since)
    result = await session.execute(stmt)
    rows = result.fetchall()

    return [
        {
            "month": row[0],
            "station": row[1],
            "next_station": row[2],
            "track": row[3],
            "chainage": float(row[4]) if row[4] is not None else None,
            "speed": float(row[5]) if row[5] is not None else None,
            "occurred_at": row[6].isoformat() if row[6] else None,
            "line": row[7],
        }
        for row in rows
    ]


def first_month(today: date, months: int) -> date:
    """The first day of the earliest of the last ``months`` months, this one included."""
    index = today.year * 12 + today.month - 1 - (months - 1)
    return date(index // 12, index % 12 + 1, 1)


async def get_monthly_station_counts(
    session: AsyncSession, months: int = 12, today: date | None = None, line: str | None = None
) -> list[dict]:
    """How many alarms each station had in each of the last ``months`` operating months."""
    month = func.to_char(Alarm.operating_day, "YYYY-MM")
    stmt = (
        select(month.label("month"), Alarm.station, func.count().label("alarms"))
        .where(Alarm.operating_day >= first_month(today or date.today(), months))
        .where(Alarm.station.isnot(None))
        .group_by(month, Alarm.station)
        .order_by(month, Alarm.station)
    )
    if line:
        stmt = stmt.where(Alarm.line_code == line)
    rows = (await session.execute(stmt)).all()
    return [{"month": m, "station": station, "alarms": alarms} for m, station, alarms in rows]

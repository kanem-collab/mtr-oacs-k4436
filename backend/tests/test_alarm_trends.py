"""GET /alarms/trends/monthly-counts: alarms per station per operating month."""

from collections.abc import AsyncIterator
from datetime import date
from decimal import Decimal

import pytest
from httpx2 import AsyncClient

from oacs.api.alarms.trends import first_month
from tests.alarm_data import add_alarms, cleanup, record, sign_in


def test_first_month_crosses_the_year() -> None:
    assert first_month(date(2026, 12, 22), 1) == date(2026, 12, 1)
    assert first_month(date(2026, 2, 5), 3) == date(2025, 12, 1)


@pytest.fixture
async def api(db_client: AsyncClient, database_url: str) -> AsyncIterator[AsyncClient]:
    await add_alarms(
        database_url,
        [
            record(0, station="Kai Tak"),
            record(1, station="Kai Tak"),
            record(2, station="Hong Kong"),
            record(3, station=None),
            record(4, station="Kai Tak", operating_day=date(2026, 11, 30)),
        ],
    )
    await sign_in(db_client, database_url)
    try:
        yield db_client
    finally:
        await cleanup(database_url)


@pytest.mark.db
async def test_needs_a_session(db_client: AsyncClient) -> None:
    assert (await db_client.get("/api/v1/alarms/trends/monthly-counts")).status_code == 401


@pytest.mark.db
async def test_counts_by_month_and_station(api: AsyncClient) -> None:
    response = await api.get("/api/v1/alarms/trends/monthly-counts", params={"months": 60})
    assert response.status_code == 200
    assert response.json() == [
        {"month": "2026-11", "station": "Kai Tak", "alarms": 1},
        {"month": "2026-12", "station": "Hong Kong", "alarms": 1},
        {"month": "2026-12", "station": "Kai Tak", "alarms": 2},
    ]


@pytest.mark.db
async def test_months_is_bounded(api: AsyncClient) -> None:
    response = await api.get("/api/v1/alarms/trends/monthly-counts", params={"months": 0})
    assert response.status_code == 422


@pytest.mark.db
async def test_counts_for_one_line(api: AsyncClient) -> None:
    url = "/api/v1/alarms/trends/monthly-counts"
    everything = (await api.get(url, params={"months": 60})).json()
    line = record(0).line_code
    assert (await api.get(url, params={"months": 60, "line": line})).json() == everything
    assert (await api.get(url, params={"months": 60, "line": "none"})).json() == []


@pytest.mark.db
async def test_report_keeps_a_speed_and_chainage_of_zero(
    db_client: AsyncClient, database_url: str
) -> None:
    zero = Decimal("0")
    await add_alarms(database_url, [record(0, station="Kai Tak", speed=zero, chainage=zero)])
    await sign_in(db_client, database_url)
    try:
        response = await db_client.get("/api/v1/alarms/trends/monthly-by-station?months=60")
    finally:
        await cleanup(database_url)
    assert [(row["speed"], row["chainage"]) for row in response.json()] == [(0.0, 0.0)]

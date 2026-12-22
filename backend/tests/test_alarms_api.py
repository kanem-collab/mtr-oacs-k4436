"""GET /alarms: protection, order, paging and every filter, end to end."""

from collections.abc import AsyncIterator
from decimal import Decimal

import pytest
from httpx2 import AsyncClient

from tests.alarm_data import add_alarms, cleanup, media_files, record, sign_in

pytestmark = pytest.mark.db


@pytest.fixture
async def api(db_client: AsyncClient, database_url: str) -> AsyncIterator[AsyncClient]:
    """A signed-in client over 6 alarms; alarm 5 is the newest."""
    await add_alarms(
        database_url,
        [
            record(0, media=media_files(0), distance_from_last_station=Decimal("3303")),
            record(
                1,
                track="DN",
                grade="2",
                distance_from_last_station=Decimal("0"),
                station="Long Ping",
                next_station="Yuen Long",
            ),
            record(2, line_code="tcl", train_no="T16", fault_type="Hard spot"),
            record(
                3,
                context_label="Neutral Section",
                media=media_files(3, kinds=("image",)),
                fault_item="Contact wire",
            ),
            record(4, fault_section="Siu Hong - Tin Shui Wai"),
            record(5, operating_day=record(5).operating_day.replace(day=3)),
        ],
    )
    await sign_in(db_client, database_url)
    try:
        yield db_client
    finally:
        await cleanup(database_url)


def ids(response: object) -> list[str]:
    return [item["source_alarm_id"] for item in response.json()["items"]]  # type: ignore[attr-defined]


async def test_needs_a_session(db_client: AsyncClient) -> None:
    response = await db_client.get("/api/v1/alarms")
    assert response.status_code == 401


async def test_newest_first(api: AsyncClient) -> None:
    response = await api.get("/api/v1/alarms")
    assert response.status_code == 200
    assert ids(response) == ["1005", "1004", "1003", "1002", "1001", "1000"]
    assert response.json()["next_cursor"] is None
    assert response.json()["total"] == 6


async def test_summary_fields(api: AsyncClient) -> None:
    items = {i["source_alarm_id"]: i for i in (await api.get("/api/v1/alarms")).json()["items"]}
    first = items["1000"]
    assert (first["line_code"], first["train_no"], first["speed"]) == ("tml", "T27", 60.0)
    distances = [items[i]["distance_from_last_station"] for i in ("1000", "1001", "1002")]
    assert distances == [3303.0, 0.0, None]
    assert first["media_complete"] is True
    assert first["thumbnail_url"].startswith("/api/v1/media/")
    assert items["1001"]["thumbnail_url"] is None
    assert "media" not in first and "raw_record" not in first


async def test_pages_cover_every_alarm_once(api: AsyncClient) -> None:
    seen: list[str] = []
    cursor = None
    pages = 0
    while True:
        params = {"limit": 4} | ({"cursor": cursor} if cursor else {})
        body = (await api.get("/api/v1/alarms", params=params)).json()
        assert body["total"] == 6  # every page counts all matches, not just its own rows
        seen += [i["source_alarm_id"] for i in body["items"]]
        pages += 1
        cursor = body["next_cursor"]
        if cursor is None:
            break
    assert pages == 2
    assert seen == ["1005", "1004", "1003", "1002", "1001", "1000"]


@pytest.mark.parametrize(
    ("params", "expected"),
    [
        ({"line": "tcl"}, ["1002"]),
        ({"line": ["tml", "tcl"]}, ["1005", "1004", "1003", "1002", "1001", "1000"]),
        ({"train": "T16"}, ["1002"]),
        ({"track": "DN"}, ["1001"]),
        ({"grade": "2"}, ["1001"]),
        ({"fault_type": "Hard spot"}, ["1002"]),
        ({"fault_section": "Siu Hong - Tin Shui Wai"}, ["1004"]),
        ({"context_label": "Neutral Section"}, ["1003"]),
        ({"media_complete": "true"}, ["1000"]),
        ({"status": "verified"}, []),
        ({"from": "2026-12-03"}, ["1005"]),
        ({"to": "2026-12-01"}, ["1004", "1003", "1002", "1001", "1000"]),
        ({"line": "tml", "track": "UP", "grade": "1"}, ["1005", "1004", "1003", "1000"]),
        # Search: part of any searched field, any case, ignoring spaces around it.
        ({"search": "1003"}, ["1003"]),
        ({"search": " 1004 "}, ["1004"]),
        ({"search": "00"}, ["1005", "1004", "1003", "1002", "1001", "1000"]),
        ({"search": "long ping"}, ["1001"]),
        ({"search": "YUEN"}, ["1001"]),
        ({"search": "tin shui"}, ["1004"]),
        ({"search": "t16"}, ["1002"]),
        # Line, fault type and faulty equipment are not searched.
        ({"search": "TCL"}, []),
        ({"search": "hard"}, []),
        ({"search": "contact"}, []),
        ({"search": "nowhere"}, []),
        # % and _ are not wildcards.
        ({"search": "%"}, []),
        ({"search": "10_3"}, []),
        # It narrows the other filters, not replaces them.
        ({"search": "1002", "line": "tml"}, []),
        ({"search": "tuen mun", "grade": "2"}, ["1001"]),
    ],
)
async def test_filters(api: AsyncClient, params: dict[str, object], expected: list[str]) -> None:
    response = await api.get("/api/v1/alarms", params=params)
    assert response.status_code == 200
    assert ids(response) == expected
    assert response.json()["total"] == len(expected)


@pytest.mark.parametrize(
    ("params", "status", "code"),
    [
        ({"cursor": "not-a-cursor"}, 400, "invalid_cursor"),
        ({"from": "2026-12-05", "to": "2026-12-01"}, 400, "invalid_date_range"),
        ({"limit": 0}, 422, "validation_error"),
        ({"limit": 201}, 422, "validation_error"),
        ({"from": "yesterday"}, 422, "validation_error"),
        ({"search": "1" * 65}, 422, "validation_error"),
    ],
)
async def test_bad_requests(
    api: AsyncClient, params: dict[str, object], status: int, code: str
) -> None:
    response = await api.get("/api/v1/alarms", params=params)
    assert response.status_code == status
    assert response.json()["error"]["code"] == code


# ---------------------------------------------------------------- GET /alarms/filters


async def test_filters_endpoint(api: AsyncClient) -> None:
    response = await api.get("/api/v1/alarms/filters")
    assert response.status_code == 200
    body = response.json()
    assert body["lines"] == [
        {"code": "tcl", "name": "Tung Chung Line", "trains": ["T16"]},
        {"code": "tml", "name": "Tuen Ma Line", "trains": ["T27"]},
    ]
    assert body["tracks"] == ["DN", "UP"]
    assert body["grades"] == ["1", "2"]
    assert body["fault_types"] == ["Arcing", "Hard spot"]
    assert body["fault_sections"] == ["Siu Hong - Tin Shui Wai", "Tuen Mun - Siu Hong"]
    assert body["context_labels"] == ["Neutral Section", "Overlap"]
    assert body["verification_statuses"][0] == "unverified"
    assert body["earliest"].startswith("2026-12-01T02:00")
    assert body["latest"].startswith("2026-12-01T07:00")


async def test_filters_endpoint_needs_a_session(db_client: AsyncClient) -> None:
    assert (await db_client.get("/api/v1/alarms/filters")).status_code == 401


async def test_filters_with_no_alarms(db_client: AsyncClient, database_url: str) -> None:
    await sign_in(db_client, database_url)
    body = (await db_client.get("/api/v1/alarms/filters")).json()
    assert body["lines"] == [] and body["tracks"] == []
    assert body["earliest"] is None and body["latest"] is None


# ---------------------------------------------------------------- GET /alarms/{id}


async def test_detail(api: AsyncClient) -> None:
    listed = (await api.get("/api/v1/alarms", params={"media_complete": "true"})).json()["items"][0]
    response = await api.get(f"/api/v1/alarms/{listed['id']}")
    assert response.status_code == 200
    body = response.json()
    assert body["source_alarm_id"] == "1000"
    assert body["fault_section"] == "Tuen Mun - Siu Hong"
    assert {(m["kind"], m["camera"]) for m in body["media"]} == {
        (k, c) for k in ("image", "video") for c in ("left", "right")
    }
    assert all(
        m["url"].startswith(f"/api/v1/media/{m['id']}/content?expires=") for m in body["media"]
    )
    assert "raw_record" not in body
    assert body["thumbnail_url"] in {m["url"] for m in body["media"]}


async def test_detail_unknown_id(api: AsyncClient) -> None:
    response = await api.get("/api/v1/alarms/00000000-0000-0000-0000-000000000000")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "alarm_not_found"


async def test_detail_malformed_id(api: AsyncClient) -> None:
    assert (await api.get("/api/v1/alarms/not-a-uuid")).status_code == 422


async def test_detail_needs_a_session(db_client: AsyncClient) -> None:
    response = await db_client.get("/api/v1/alarms/00000000-0000-0000-0000-000000000000")
    assert response.status_code == 401

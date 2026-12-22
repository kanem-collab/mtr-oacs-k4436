"""Equipment from MTR's table, and what is nearest to an alarm. All made up."""

from collections.abc import Sequence
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from httpx2 import AsyncClient
from openpyxl import Workbook
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from oacs.core.errors import NotFoundError
from oacs.models.alarms import Alarm, Equipment, StationChainage
from oacs.services.alarms.equipment import Nearest, nearest, read_equipment
from oacs.services.alarms.location import import_equipment
from oacs.services.alarms.mapping_file import InvalidMappingFileError
from oacs.services.opms.client import OpmsClient
from oacs.services.opms.ingest import ingest
from tests.alarm_data import add_alarms, cleanup, record, sign_in
from tests.opms_fake import RAW, FakeOpms

DAY = date(2026, 12, 15)
POINTS = [("UT", "U", 13.4, "AAA 701 SI", "SI"), ("DT", "D", 13.3, "AAA 702 SI", "SI")]
OVERLAPS = [("Overlap of TL 01 and TL 03", "Uninsulated Overlap", None, "U14+100", "U14+000")]
Rows = Sequence[tuple[object, ...]]


def table(
    folder: Path, points: Rows = POINTS, overlaps: Rows = OVERLAPS, line: str = "OPMSTEST"
) -> Path:
    sheets: dict[str, list[tuple[object, ...]]] = {
        "SI & NS": [("Track", "Preflix ", "Chainage", "Equipment ID", "ITEM"), *points],
        "OVERLAP": [
            (
                "Tension Length (TL)",
                "Equipment Type",
                "Drawing Chainage",
                "Endpoint A",
                "Endpoint B",
            ),
            *overlaps,
        ],
        "System Boundarys": [("Line", "Class"), (line, "X"), (line, "Y")],
    }
    book = Workbook()
    book.remove(book.worksheets[0])
    for title, rows in sheets.items():
        sheet = book.create_sheet(title)
        for row in rows:
            sheet.append(row)
    path = folder / "table.xlsx"
    book.save(path)
    return path


def piece(name: str, begins_at: int, ends_at: int | None = None, track: str = "UP") -> Equipment:
    return Equipment(
        track=track,
        name=name,
        kind="SI",
        begins_at=Decimal(begins_at),
        ends_at=Decimal(begins_at if ends_at is None else ends_at),
    )


@pytest.mark.parametrize(
    ("chainage", "name", "distance"),
    [
        (900, "point", 100),
        (1040, "point", 40),
        (1960, "overlap", 40),
        (2050, "overlap", 0),  # inside it
        (2130, "overlap", 30),
        (2080, "inside", 0),  # as close as the overlap around it, and shorter
        (9000, "overlap", 6900),  # however far
    ],
)
def test_nearest(chainage: int, name: str, distance: int) -> None:
    equipment = [
        piece("overlap", 2000, 2100),
        piece("point", 1000),
        piece("inside", 2080),
        piece("other track", 1041, track="DN"),
    ]
    assert nearest(equipment, "UP", Decimal(chainage)) == Nearest(name, "SI", Decimal(distance))


def test_nothing_is_nearest_when_the_place_is_not_known() -> None:
    equipment = [piece("point", 1000)]
    assert nearest(equipment, "UP", None) is None
    assert nearest(equipment, None, Decimal(1000)) is None
    assert nearest(equipment, "DN", Decimal(1000)) is None
    assert nearest([], "UP", Decimal(1000)) is None


def test_table_is_read_in_metres(tmp_path: Path) -> None:
    read = read_equipment(table(tmp_path), "opmstest")
    assert [
        (e.track, e.name, e.kind, int(e.begins_at), int(e.ends_at)) for e in read.equipment
    ] == [
        ("UP", "AAA 701 SI", "SI", 13400, 13400),
        ("DN", "AAA 702 SI", "SI", 13300, 13300),
        ("UP", "Overlap of TL 01 and TL 03", "Uninsulated Overlap", 14000, 14100),
    ]
    assert read.warnings == []


@pytest.mark.parametrize(
    ("row", "extent", "warning"),
    [
        (("A", "O", None, "U14+17", "U14+100"), (14100, 14170), "U14+17 read as 14+170"),
        (("A", "O", None, "U14.200", "U14+100"), (14100, 14200), None),
        (("A", "O", None, "U14+200", 14.1), (14100, 14200), "no track letter; U used"),
        (("A", "O", "D14+150", "U14+200", "U14+100"), (14100, 14200), "D14+150 is on the other"),
        (
            ("Overlap of TL D14 and TL D12", "O", None, "U14+200", "U14+100"),
            (14100, 14200),
            "is given on the other track, U",
        ),
        (("Overlap of TL D14 and TL U12", "O", None, "U14+200", "U14+100"), (14100, 14200), None),
    ],
)
def test_ways_an_overlap_is_written(
    tmp_path: Path, row: tuple[object, ...], extent: tuple[int, int], warning: str | None
) -> None:
    read = read_equipment(table(tmp_path, overlaps=[row]), "opmstest")
    overlap = read.equipment[-1]
    assert (overlap.track, int(overlap.begins_at), int(overlap.ends_at)) == ("UP", *extent)
    if warning is None:
        assert read.warnings == []
    else:
        assert len(read.warnings) == 1
        assert warning in read.warnings[0]


def test_prefix_of_the_other_track_is_reported(tmp_path: Path) -> None:
    read = read_equipment(table(tmp_path, points=[("UT", "D", 1, "A", "SI")]), "opmstest")
    assert read.equipment[0].track == "UP"
    assert read.warnings == ["SI & NS row 2: track UT but prefix D; UT used"]


@pytest.mark.parametrize(
    ("points", "overlaps", "message"),
    [
        ([("XT", "U", 1, "A", "SI")], OVERLAPS, "not a track"),
        ([("UT", "U", "soon", "A", "SI")], OVERLAPS, "not a chainage"),
        ([("UT", "U", 1, None, "SI")], OVERLAPS, "missing"),
        ([POINTS[0], POINTS[0]], OVERLAPS, "twice"),
        (POINTS, [("A", "O", None, "U14+100", "D14+000")], "do not say one track"),
        (POINTS, [("A", "O", None, 14.1, 14.2)], "do not say one track"),
        (POINTS, [("A", "O", None, "U14+100", None)], "not a chainage"),
        (POINTS, [("A", "O", None, "U14+100", "U14+1000")], "not a chainage"),
    ],
)
def test_bad_row_refuses_the_file(
    tmp_path: Path, points: Rows, overlaps: Rows, message: str
) -> None:
    with pytest.raises(InvalidMappingFileError, match=message):
        read_equipment(table(tmp_path, points, overlaps), "opmstest")


def test_table_of_another_line_is_refused(tmp_path: Path) -> None:
    with pytest.raises(InvalidMappingFileError, match="is for TCL, not 'opmstest'"):
        read_equipment(table(tmp_path, line="TCL"), "opmstest")


@pytest.mark.db
async def test_saved_alarms_and_new_ones_get_the_nearest(
    opms_sessions: async_sessionmaker[AsyncSession],
    opms: FakeOpms,
    opms_client: OpmsClient,
    tmp_path: Path,
) -> None:
    async def saved() -> dict[str, tuple[object, ...]]:
        async with opms_sessions() as db:
            rows = await db.execute(
                select(
                    Alarm.source_alarm_id,
                    Alarm.chainage,
                    Alarm.equipment_name,
                    Alarm.equipment_kind,
                    Alarm.equipment_distance,
                ).filter_by(line_code="opmstest")
            )
            return {row[0]: tuple(row[1:]) for row in rows}

    async with opms_sessions.begin() as db:
        for station, midpoint in (("Nam Cheong", 10000), ("Mei Foo", 15000)):
            db.add(
                StationChainage(
                    line_code="opmstest",
                    track="UP",
                    station=station,
                    station_code=station,
                    midpoint=midpoint,
                    source_file="x",
                )
            )
    opms.records = [RAW, RAW | {"faultId": 2, "distanceFromLastStation": None}]
    await ingest(opms_sessions, opms_client, line_code="opmstest", first=DAY, last=DAY)
    assert await saved() == {"552392": (13303, None, None, None), "2": (None,) * 4}

    async with opms_sessions.begin() as db:
        result = await import_equipment(db, "opmstest", table(tmp_path))
    assert (result.saved, result.alarms, result.located) == (3, 2, 1)
    expected = {"552392": (13303, "AAA 701 SI", "SI", 97), "2": (None,) * 4}
    assert await saved() == expected

    await ingest(opms_sessions, opms_client, line_code="opmstest", first=DAY, last=DAY)
    assert await saved() == expected

    # A new table replaces the old one.
    async with opms_sessions.begin() as db:
        await import_equipment(db, "opmstest", table(tmp_path, points=POINTS[1:]))
    assert (await saved())["552392"][1:] == (
        "Overlap of TL 01 and TL 03",
        "Uninsulated Overlap",
        697,
    )


@pytest.mark.db
async def test_the_api_gives_the_nearest(db_client: AsyncClient, database_url: str) -> None:
    near = record(
        0, equipment_name="AAA 701 SI", equipment_kind="SI", equipment_distance=Decimal("97")
    )
    await add_alarms(database_url, [near, record(1)])
    try:
        await sign_in(db_client, database_url)
        items = (await db_client.get("/api/v1/alarms")).json()["items"]
        got = [(i["equipment_name"], i["equipment_kind"], i["equipment_distance"]) for i in items]
        assert got == [(None, None, None), ("AAA 701 SI", "SI", 97.0)]
    finally:
        await cleanup(database_url)


@pytest.mark.db
async def test_unknown_line(db_session: AsyncSession, tmp_path: Path) -> None:
    with pytest.raises(NotFoundError):
        await import_equipment(db_session, "nope", table(tmp_path))

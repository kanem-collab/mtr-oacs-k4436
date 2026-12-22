"""Station chainages from MTR's table, and the alarms' chainage from them. All made up."""

from collections.abc import Sequence
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from openpyxl import Workbook
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from oacs import cli
from oacs.core.errors import NotFoundError
from oacs.models.alarms import Alarm
from oacs.services.alarms.chainage import (
    chainage,
    read_chainages,
    read_station_names,
)
from oacs.services.alarms.location import import_chainages
from oacs.services.alarms.mapping_file import InvalidMappingFileError
from oacs.services.opms.client import OpmsClient
from oacs.services.opms.ingest import ingest
from tests.opms_fake import RAW, FakeOpms

DAY = date(2026, 12, 15)
HEADER = ("Landmark FromM", "Landmark ToM", "Landmark", "Station Midpoint")
UP = [(9.9, 10.1, "Platform(NAC)", 10), (14.9, 15.1, "Platform(MEF)", 15.0004)]
DN = [(9.8, 10.2, "Platform(NAC)", 10.05), (14.8, 15.2, "Platform(MEF)", 15.05)]
NAMES = {"NAC": "Nam Cheong", "MEF": "Mei Foo"}
MIDPOINTS = {
    ("UP", "A"): Decimal(1000),
    ("UP", "B"): Decimal(3000),
    ("DN", "A"): Decimal(1010),
    ("DN", "B"): Decimal(3010),
}


def table(
    folder: Path,
    up: Sequence[tuple[object, ...]] = UP,
    down: Sequence[tuple[object, ...]] = DN,
    *,
    line: str = "OPMSTEST",
    header: tuple[str, ...] = HEADER,
) -> Path:
    book = Workbook()
    book.remove(book.worksheets[0])
    for track, rows in (("UP", up), ("DN", down)):
        sheet = book.create_sheet(f"{line} {track}")
        for row in (header, *rows):
            sheet.append(row)
    path = folder / "table.xlsx"
    book.save(path)
    return path


def station_list(folder: Path) -> Path:
    path = folder / "stations.csv"
    path.write_text(
        '"Line Code","Station Code","English Name"\n'
        '"OPMSTEST","NAC","Nam Cheong"\n"OPMSTEST","MEF","Mei Foo"\n"OTHER","XXX","Elsewhere"\n',
        encoding="utf-8-sig",
    )
    return path


@pytest.mark.parametrize(
    ("track", "station", "next_station", "distance", "expected"),
    [
        ("UP", "A", "B", 250, 1250),  # chainage rises toward the next station
        ("DN", "B", "A", 250, 2760),  # and falls the other way
        ("UP", "B", "A", 250, 2750),  # whatever the track is called
        ("UP", "A", "B", 0, 1000),
        ("UP", "A", "B", 2000, 3000),
        ("UP", "A", "B", 2001, None),  # past the next station
        ("UP", "A", "A", 0, None),
        ("UP", "A", "C", 250, None),
        ("?", "A", "B", 250, None),
        (None, "A", "B", 250, None),
        ("UP", None, "B", 250, None),
        ("UP", "A", None, 250, None),
        ("UP", "A", "B", None, None),
    ],
)
def test_chainage(
    track: str | None,
    station: str | None,
    next_station: str | None,
    distance: int | None,
    expected: int | None,
) -> None:
    given = None if distance is None else Decimal(distance)
    assert chainage(MIDPOINTS, track, station, next_station, given) == expected


def test_station_names_are_those_of_the_line(tmp_path: Path) -> None:
    assert read_station_names(station_list(tmp_path), "opmstest") == NAMES
    with pytest.raises(InvalidMappingFileError, match="no stations"):
        read_station_names(station_list(tmp_path), "tml")
    with pytest.raises(InvalidMappingFileError, match="Cannot read"):
        read_station_names(tmp_path / "nope.csv", "tml")


def test_table_is_read_in_metres(tmp_path: Path) -> None:
    read = read_chainages(table(tmp_path), "opmstest", NAMES)
    assert [(s.track, s.station, s.midpoint) for s in read.stations] == [
        ("UP", "Nam Cheong", Decimal("10000")),
        ("UP", "Mei Foo", Decimal("15000.4")),
        ("DN", "Nam Cheong", Decimal("10050")),
        ("DN", "Mei Foo", Decimal("15050")),
    ]
    assert read.warnings == []


def test_doubtful_rows_are_reported(tmp_path: Path) -> None:
    path = table(
        tmp_path,
        up=[(10.1, 9.9, "Platform(NAC)", 10), (14.9, 15.1, "Platform(MEF)", 14.9)],
        down=DN[:1],
    )
    assert read_chainages(path, "opmstest", NAMES).warnings == [
        "OPMSTEST UP row 2: the platform of NAC starts after it ends",
        "OPMSTEST UP row 3: the midpoint of MEF is not inside its platform",
        "OPMSTEST DN: no chainage for MEF",
    ]


@pytest.mark.parametrize(
    ("row", "message"),
    [
        ((1, 2, "Platform(ZZZ)", 1.5), "not a station"),
        ((1, 2, "Platform(NAC)", 1.5), "twice"),
        ((1, 2, "Platform(MEF)", "soon"), "not a chainage"),
        ((1, 2, "Platform(MEF)", None), "not a chainage"),
        ((1, 2, "Platform(MEF)", -1), "not a chainage"),
    ],
)
def test_bad_row_refuses_the_file(tmp_path: Path, row: tuple[object, ...], message: str) -> None:
    with pytest.raises(InvalidMappingFileError, match=message):
        read_chainages(table(tmp_path, up=[UP[0], row]), "opmstest", NAMES)


def test_wrong_file_is_refused(tmp_path: Path) -> None:
    with pytest.raises(InvalidMappingFileError, match="no sheet"):
        read_chainages(table(tmp_path, line="TCL"), "opmstest", NAMES)
    with pytest.raises(InvalidMappingFileError, match="no column Station Midpoint"):
        read_chainages(table(tmp_path, header=HEADER[:3]), "opmstest", NAMES)
    with pytest.raises(InvalidMappingFileError, match="as an Excel file"):
        read_chainages(station_list(tmp_path), "opmstest", NAMES)


@pytest.mark.db
async def test_saved_alarms_and_new_ones_get_a_chainage(
    opms_sessions: async_sessionmaker[AsyncSession],
    opms: FakeOpms,
    opms_client: OpmsClient,
    tmp_path: Path,
) -> None:
    async def collect() -> None:
        await ingest(opms_sessions, opms_client, line_code="opmstest", first=DAY, last=DAY)

    async def saved() -> dict[str, Decimal | None]:
        async with opms_sessions() as db:
            rows = await db.execute(
                select(Alarm.source_alarm_id, Alarm.chainage).filter_by(line_code="opmstest")
            )
            return {key: value for key, value in rows}

    down = {"faultId": 2, "track": "下行", "faultSection": "美孚站-南昌站"}
    opms.records = [RAW, RAW | down, RAW | {"faultId": 3, "distanceFromLastStation": 9999}]
    await collect()
    assert set((await saved()).values()) == {None}

    async with opms_sessions.begin() as db:
        result = await import_chainages(db, "opmstest", table(tmp_path), station_list(tmp_path))
    assert (result.saved, result.alarms, result.located) == (4, 3, 2)
    expected = {"552392": Decimal(13303), "2": Decimal(11747), "3": None}
    assert await saved() == expected

    await collect()  # OPMS sends them again
    assert await saved() == expected

    # A corrected table replaces the old one.
    moved = [(11.9, 12.1, "Platform(NAC)", 12), UP[1]]
    async with opms_sessions.begin() as db:
        await import_chainages(db, "opmstest", table(tmp_path, up=moved), station_list(tmp_path))
    assert (await saved())["552392"] is None  # now past Mei Foo


@pytest.mark.db
async def test_unknown_line(db_session: AsyncSession, tmp_path: Path) -> None:
    with pytest.raises(NotFoundError):
        await import_chainages(db_session, "nope", table(tmp_path), station_list(tmp_path))


def test_command_needs_both_files(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        cli.main(["import-chainages", "--line", "tml", "--file", "x.xlsx"])
    assert "--stations" in capsys.readouterr().err

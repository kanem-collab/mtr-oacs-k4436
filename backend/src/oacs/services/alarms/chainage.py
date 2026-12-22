"""An alarm's chainage: the last station's chainage, plus or minus the distance from it.

The stations' chainages come from MTR's equipment mapping table (an Excel file with a sheet per
track), loaded with ``oacs import-chainages``. Nothing about a line is written in the code: which
way chainage runs is read from the two stations the train is between.

OPMS does not say from which point of the station it measures. The midpoint is used, as that is
what MTR's table gives.
"""

import csv
import zipfile
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from oacs.core.errors import AppError, NotFoundError
from oacs.models.alarms import Alarm, Line, StationChainage
from oacs.models.alarms._common import TRACKS

COLUMNS = ("Landmark FromM", "Landmark ToM", "Landmark", "Station Midpoint")
METRES = 1000  # MTR's table is in kilometres
BATCH = 1000

# The midpoint in metres of each (track, station) of one line.
Midpoints = Mapping[tuple[str, str], Decimal]


class InvalidChainageFileError(AppError):
    code = "invalid_chainage_file"


@dataclass
class ChainageFile:
    stations: list[StationChainage] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class ImportResult:
    stations: int
    alarms: int
    with_chainage: int
    warnings: list[str]

    def summary(self) -> str:
        lines = [
            f"{self.stations} station chainages saved",
            f"{self.with_chainage} of {self.alarms} OPMS alarms have a chainage",
        ]
        return "\n".join(lines + [f"  check with MTR: {warning}" for warning in self.warnings])


def chainage(
    midpoints: Midpoints,
    track: str | None,
    station: str | None,
    next_station: str | None,
    distance: Decimal | None,
) -> Decimal | None:
    """In metres. None if anything is missing, or the distance goes past the next station."""
    if track is None or station is None or next_station is None or distance is None:
        return None
    start, end = midpoints.get((track, station)), midpoints.get((track, next_station))
    if start is None or end is None or start == end or distance > abs(end - start):
        return None
    return start + distance if end > start else start - distance


async def load_midpoints(db: AsyncSession, line_code: str) -> Midpoints:
    rows = await db.scalars(select(StationChainage).filter_by(line_code=line_code))
    return {(row.track, row.station): row.midpoint for row in rows}


def read_station_names(path: Path, line_code: str) -> dict[str, str]:
    """Station names by code, from MTR's open data file mtr_lines_and_stations.csv."""
    try:
        with path.open(encoding="utf-8-sig", newline="") as file:
            names = {
                row["Station Code"].strip(): row["English Name"].strip()
                for row in csv.DictReader(file)
                if (row["Line Code"] or "").strip().lower() == line_code
            }
    except (OSError, UnicodeDecodeError, KeyError, AttributeError, csv.Error) as error:
        raise InvalidChainageFileError(f"Cannot read the station list {path.name}") from error
    if not names:
        raise InvalidChainageFileError(f"{path.name} has no stations of line {line_code!r}")
    return names


def read_chainages(path: Path, line_code: str, names: Mapping[str, str]) -> ChainageFile:
    """The stations in the sheets "<LINE> UP" and "<LINE> DN" of MTR's table."""
    try:
        book = load_workbook(path, read_only=True, data_only=True)
    except (OSError, InvalidFileException, zipfile.BadZipFile, KeyError) as error:
        raise InvalidChainageFileError(f"Cannot read {path.name} as an Excel file") from error
    result = ChainageFile()
    try:
        for track in TRACKS:
            title = f"{line_code.upper()} {track}"
            if title not in book.sheetnames:
                raise InvalidChainageFileError(f"{path.name} has no sheet {title!r}")
            _read_sheet(result, book[title].iter_rows(values_only=True), line_code, track, names)
    finally:
        book.close()
    for station in result.stations:
        station.source_file = path.name
    return result


def _read_sheet(
    result: ChainageFile,
    rows: Iterable[tuple[Any, ...]],
    line_code: str,
    track: str,
    names: Mapping[str, str],
) -> None:
    sheet = f"{line_code.upper()} {track}"
    numbered = enumerate(rows, start=1)
    _, first = next(numbered, (1, ()))
    header = [str(cell or "").strip() for cell in first]
    if missing := [name for name in COLUMNS if name not in header]:
        raise InvalidChainageFileError(f"Sheet {sheet!r} has no column {', '.join(missing)}")
    places = [header.index(name) for name in COLUMNS]
    seen: set[str] = set()
    for number, row in numbered:
        if all(cell is None for cell in row):
            continue
        where = f"{sheet} row {number}"
        cells = [row[place] if place < len(row) else None for place in places]
        code = str(cells[2] or "").strip().removeprefix("Platform(").removesuffix(")")
        if code not in names:
            raise InvalidChainageFileError(f"{where}: {cells[2]!r} is not a station of the line")
        if code in seen:
            raise InvalidChainageFileError(f"{where}: {code} is there twice")
        seen.add(code)
        begin, end, midpoint = (_metres(cells[i], where) for i in (0, 1, 3))
        if begin > end:
            result.warnings.append(f"{where}: the platform of {code} starts after it ends")
        elif not begin < midpoint < end:
            result.warnings.append(f"{where}: the midpoint of {code} is not inside its platform")
        result.stations.append(
            StationChainage(
                line_code=line_code,
                track=track,
                station=names[code],
                station_code=code,
                midpoint=midpoint,
            )
        )
    if absent := sorted(set(names) - seen):
        result.warnings.append(f"{sheet}: no chainage for {', '.join(absent)}")


def _metres(value: Any, where: str) -> Decimal:
    try:
        # Excel keeps 127.26 as a binary fraction; a millimetre is more than precise enough.
        metres = round(Decimal(str(value)) * METRES, 3)
    except InvalidOperation:
        raise InvalidChainageFileError(f"{where}: {value!r} is not a chainage") from None
    if not metres.is_finite() or metres < 0:
        raise InvalidChainageFileError(f"{where}: {value!r} is not a chainage")
    return metres


async def import_chainages(
    db: AsyncSession, line_code: str, path: Path, names_path: Path
) -> ImportResult:
    """Replace the line's station chainages with the file's, and work out its alarms' again."""
    if await db.get(Line, line_code) is None:
        raise NotFoundError(f"No line {line_code!r}")
    read = read_chainages(path, line_code, read_station_names(names_path, line_code))
    await db.execute(delete(StationChainage).where(StationChainage.line_code == line_code))
    db.add_all(read.stations)
    await db.flush()
    alarms, with_chainage = await refresh_chainages(db, line_code)
    return ImportResult(len(read.stations), alarms, with_chainage, read.warnings)


async def refresh_chainages(db: AsyncSession, line_code: str) -> tuple[int, int]:
    """Work out the chainage of the line's OPMS alarms. Returns how many there are, and how many
    have one. Demo alarms keep their made-up values."""
    midpoints = await load_midpoints(db, line_code)
    rows = (
        await db.execute(
            select(
                Alarm.id,
                Alarm.chainage,
                Alarm.track,
                Alarm.station,
                Alarm.next_station,
                Alarm.distance_from_last_station,
            ).where(Alarm.line_code == line_code, Alarm.source == "opms")
        )
    ).all()
    found = [(row.id, row.chainage, chainage(midpoints, *row[2:])) for row in rows]
    changed = [{"id": key, "chainage": new} for key, old, new in found if new != old]
    for start in range(0, len(changed), BATCH):
        await db.execute(update(Alarm), changed[start : start + BATCH])
    return len(found), sum(new is not None for _, _, new in found)

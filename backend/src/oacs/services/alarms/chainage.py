"""An alarm's chainage: the last station's chainage, plus or minus the distance from it.

The stations' chainages come from MTR's equipment mapping table (an Excel file with a sheet per
track), loaded with ``oacs import-chainages``. Nothing about a line is written in the code: which
way chainage runs is read from the two stations the train is between.

OPMS does not say from which point of the station it measures. The midpoint is used, as that is
what MTR's table gives.
"""

import csv
from collections.abc import Mapping
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from oacs.models.alarms import StationChainage
from oacs.models.alarms._common import TRACKS
from oacs.services.alarms.mapping_file import (
    InvalidMappingFileError,
    metres,
    open_table,
    sheet_rows,
)

COLUMNS = ("Landmark FromM", "Landmark ToM", "Landmark", "Station Midpoint")

# The midpoint in metres of each (track, station) of one line.
Midpoints = Mapping[tuple[str, str], Decimal]


@dataclass
class ChainageFile:
    stations: list[StationChainage] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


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
        raise InvalidMappingFileError(f"Cannot read the station list {path.name}") from error
    if not names:
        raise InvalidMappingFileError(f"{path.name} has no stations of line {line_code!r}")
    return names


def read_chainages(path: Path, line_code: str, names: Mapping[str, str]) -> ChainageFile:
    """The stations in the sheets "<LINE> UP" and "<LINE> DN" of MTR's table."""
    result = ChainageFile()
    with open_table(path) as book:
        for track in TRACKS:
            _read_sheet(result, book, line_code, track, names)
    for station in result.stations:
        station.source_file = path.name
    return result


def _read_sheet(
    result: ChainageFile, book: Any, line_code: str, track: str, names: Mapping[str, str]
) -> None:
    sheet = f"{line_code.upper()} {track}"
    seen: set[str] = set()
    for where, cells in sheet_rows(book, sheet, COLUMNS):
        code = str(cells[2] or "").strip().removeprefix("Platform(").removesuffix(")")
        if code not in names:
            raise InvalidMappingFileError(f"{where}: {cells[2]!r} is not a station of the line")
        if code in seen:
            raise InvalidMappingFileError(f"{where}: {code} is there twice")
        seen.add(code)
        begin, end, midpoint = (metres(cells[i], where) for i in (0, 1, 3))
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

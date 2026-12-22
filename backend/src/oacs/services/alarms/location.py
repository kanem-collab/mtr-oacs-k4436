"""Where an alarm is: its chainage, and the equipment nearest to it.

Both come from MTR's equipment mapping table, loaded with ``oacs import-chainages`` and
``oacs import-equipment``. Loading either works out the saved alarms' location again; new alarms
get theirs as they are collected.
"""

from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from oacs.core.errors import NotFoundError
from oacs.models.alarms import Alarm, Equipment, Line, StationChainage
from oacs.services.alarms.chainage import (
    Midpoints,
    chainage,
    load_midpoints,
    read_chainages,
    read_station_names,
)
from oacs.services.alarms.equipment import load_equipment, nearest, read_equipment

BATCH = 1000


@dataclass(frozen=True)
class Places:
    """What is known of one line."""

    midpoints: Midpoints
    equipment: list[Equipment]


@dataclass(frozen=True)
class Location:
    chainage: Decimal | None = None
    equipment_name: str | None = None
    equipment_kind: str | None = None
    equipment_distance: Decimal | None = None


@dataclass(frozen=True)
class ImportResult:
    what: str
    saved: int
    alarms: int
    located: int
    warnings: list[str]

    def summary(self) -> str:
        lines = [
            f"{self.saved} {self.what} saved",
            f"{self.located} of {self.alarms} OPMS alarms have a chainage",
        ]
        return "\n".join(lines + [f"  check with MTR: {warning}" for warning in self.warnings])


async def load_places(db: AsyncSession, line_code: str) -> Places:
    return Places(await load_midpoints(db, line_code), await load_equipment(db, line_code))


def locate(
    places: Places,
    track: str | None,
    station: str | None,
    next_station: str | None,
    distance: Decimal | None,
) -> Location:
    at = chainage(places.midpoints, track, station, next_station, distance)
    found = nearest(places.equipment, track, at)
    if found is None:
        return Location(chainage=at)
    return Location(at, found.name, found.kind, found.distance)


async def import_chainages(
    db: AsyncSession, line_code: str, path: Path, names_path: Path
) -> ImportResult:
    """Replace the line's station chainages with the file's."""
    await _check_line(db, line_code)
    read = read_chainages(path, line_code, read_station_names(names_path, line_code))
    await db.execute(delete(StationChainage).where(StationChainage.line_code == line_code))
    db.add_all(read.stations)
    await db.flush()
    counts = await refresh_locations(db, line_code)
    return ImportResult("station chainages", len(read.stations), *counts, read.warnings)


async def import_equipment(db: AsyncSession, line_code: str, path: Path) -> ImportResult:
    """Replace the line's equipment with the file's."""
    await _check_line(db, line_code)
    read = read_equipment(path, line_code)
    await db.execute(delete(Equipment).where(Equipment.line_code == line_code))
    db.add_all(read.equipment)
    await db.flush()
    counts = await refresh_locations(db, line_code)
    return ImportResult("pieces of equipment", len(read.equipment), *counts, read.warnings)


async def refresh_locations(db: AsyncSession, line_code: str) -> tuple[int, int]:
    """Work out where the line's OPMS alarms are. Returns how many there are, and how many have
    a chainage. Demo alarms keep their made-up values."""
    places = await load_places(db, line_code)
    rows = (
        await db.execute(
            select(
                Alarm.id,
                Alarm.track,
                Alarm.station,
                Alarm.next_station,
                Alarm.distance_from_last_station,
                Alarm.chainage,
                Alarm.equipment_name,
                Alarm.equipment_kind,
                Alarm.equipment_distance,
            ).where(Alarm.line_code == line_code, Alarm.source == "opms")
        )
    ).all()
    found = [(row.id, Location(*row[5:]), locate(places, *row[1:5])) for row in rows]
    changed = [{"id": key, **vars(new)} for key, old, new in found if new != old]
    for start in range(0, len(changed), BATCH):
        await db.execute(update(Alarm), changed[start : start + BATCH])
    return len(found), sum(new.chainage is not None for _, _, new in found)


async def _check_line(db: AsyncSession, line_code: str) -> None:
    if await db.get(Line, line_code) is None:
        raise NotFoundError(f"No line {line_code!r}")

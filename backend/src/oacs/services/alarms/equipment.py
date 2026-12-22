"""The equipment nearest to an alarm, from MTR's equipment mapping table.

This says what is nearest and how far away it is, not what caused the alarm. The chainage may be
off by as much as the point OPMS measures from differs from the station's midpoint, and MTR has
not said how close counts as a match.
"""

import re
from collections.abc import Collection, Iterator
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from oacs.models.alarms import Equipment
from oacs.services.alarms.mapping_file import (
    InvalidMappingFileError,
    metres,
    open_table,
    sheet_rows,
)

POINTS = "SI & NS"
OVERLAPS = "OVERLAP"
BOUNDARIES = "System Boundarys"  # spelt as in MTR's file
TRACK_OF = {"UT": "UP", "DT": "DN"}  # as the first sheet names the tracks
LETTER_OF = {"UP": "U", "DN": "D"}  # as chainages are written, e.g. U107+690

_CHAINAGE = re.compile(r"(?P<letter>[UD])?(?P<km>\d+)(?P<mark>[+.])(?P<rest>\d{1,3})")
_TENSION_LENGTHS = re.compile(r"Overlap of TL ([UD])\S* and TL ([UD])\S*")


@dataclass
class EquipmentFile:
    equipment: list[Equipment] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class Nearest:
    name: str
    kind: str
    distance: Decimal  # metres along the track; 0 inside an overlap


def nearest(
    equipment: Collection[Equipment], track: str | None, chainage: Decimal | None
) -> Nearest | None:
    """The closest equipment on the same track. Of two as close, the shorter."""
    if track is None or chainage is None:
        return None
    found = [
        (max(e.begins_at - chainage, chainage - e.ends_at, Decimal(0)), e.ends_at - e.begins_at, e)
        for e in equipment
        if e.track == track
    ]
    if not found:
        return None
    distance, _, closest = min(found, key=lambda each: (each[0], each[1], each[2].name))
    return Nearest(closest.name, closest.kind, distance)


async def load_equipment(db: AsyncSession, line_code: str) -> list[Equipment]:
    return list(await db.scalars(select(Equipment).filter_by(line_code=line_code)))


def read_equipment(path: Path, line_code: str) -> EquipmentFile:
    """The section insulators and neutral sections, and the overlaps, of MTR's table."""
    result = EquipmentFile()
    with open_table(path) as book:
        # The sheet with the line's boundaries is what says which line the table is for.
        lines = {str(line or "").strip() for _, (line,) in sheet_rows(book, BOUNDARIES, ("Line",))}
        if lines != {line_code.upper()}:
            raise InvalidMappingFileError(
                f"{path.name} is for {', '.join(sorted(lines)) or 'no line'}, not {line_code!r}"
            )
        found = [*_points(book, result.warnings), *_overlaps(book, result.warnings)]
    seen: set[tuple[str, str]] = set()
    for where, item in found:
        if (item.track, item.name) in seen:
            raise InvalidMappingFileError(f"{where}: {item.name!r} is there twice")
        seen.add((item.track, item.name))
        item.line_code = line_code
        item.source_file = path.name
        result.equipment.append(item)
    return result


def _points(book: Any, warnings: list[str]) -> Iterator[tuple[str, Equipment]]:
    columns = ("Track", "Preflix", "Chainage", "Equipment ID", "ITEM")
    for where, (side, letter, chainage, name, kind) in sheet_rows(book, POINTS, columns):
        track = TRACK_OF.get(str(side or "").strip())
        if track is None:
            raise InvalidMappingFileError(f"{where}: {side!r} is not a track")
        if str(letter or "").strip() != LETTER_OF[track]:
            warnings.append(f"{where}: track {side} but prefix {letter}; {side} used")
        at = metres(chainage, where)
        yield (
            where,
            Equipment(
                track=track,
                name=_text(name, where),
                kind=_text(kind, where),
                begins_at=at,
                ends_at=at,
            ),
        )


def _overlaps(book: Any, warnings: list[str]) -> Iterator[tuple[str, Equipment]]:
    columns = (
        "Tension Length (TL)",
        "Equipment Type",
        "Drawing Chainage",
        "Endpoint A",
        "Endpoint B",
    )
    for where, (name, kind, drawing, *ends) in sheet_rows(book, OVERLAPS, columns):
        read = [_written(end, where, warnings) for end in ends]
        letters = {letter for letter, _ in read if letter}
        if len(letters) != 1:
            raise InvalidMappingFileError(f"{where}: the endpoints do not say one track")
        (letter,) = letters
        if any(not each for each, _ in read):
            warnings.append(f"{where}: an endpoint has no track letter; {letter} used")
        if drawing is not None and _written(drawing, where, warnings)[0] not in ("", letter):
            warnings.append(f"{where}: {drawing} is on the other track than its endpoints")
        sides = _TENSION_LENGTHS.fullmatch(_text(name, where))
        if sides and sides[1] == sides[2] != letter:
            warnings.append(f"{where}: {name} is given on the other track, {letter}")
        begin, end = sorted(at for _, at in read)
        yield (
            where,
            Equipment(
                track=next(track for track, each in LETTER_OF.items() if each == letter),
                name=_text(name, where),
                kind=_text(kind, where),
                begins_at=begin,
                ends_at=end,
            ),
        )


def _written(value: Any, where: str, warnings: list[str]) -> tuple[str, Decimal]:
    """ "U107+690" as its track letter and metres. Excel drops a last zero: "98+17" is 98.170."""
    match = _CHAINAGE.fullmatch(str(value).strip())
    if match is None:
        raise InvalidMappingFileError(f"{where}: {value!r} is not a chainage")
    if match["mark"] == "+" and len(match["rest"]) < 3:
        warnings.append(f"{where}: {value} read as {match['km']}+{match['rest']:0<3}")
    return match["letter"] or "", metres(f"{match['km']}.{match['rest']}", where)


def _text(value: Any, where: str) -> str:
    text = str(value or "").strip()
    if not text:
        raise InvalidMappingFileError(f"{where}: a name or type is missing")
    return text

"""Demo alarms, for building and demonstrating the screens before OPMS access arrives.

Two sources, both written with ``source = 'demo'`` through ``upsert_alarm``:

- ``seed_from_catalog`` loads the demo event catalog (``data/curated/catalog/events.jsonl``):
  the real event IDs, dates, location types and video and images. The catalog has none of the
  OPMS fields, so those are filled with made-up values.
- ``seed_dummy`` makes alarms with made-up values and no files, for machines without ``data/``.

Made-up values come from a random generator seeded with the event ID, so every machine gets the
same data and running the seed again changes nothing.
"""

import json
import random
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from oacs.core.errors import AppError
from oacs.models.alarms import Alarm
from oacs.services.alarms.ingest import (
    AlarmRecord,
    MediaRecord,
    ensure_line,
    ensure_train,
    upsert_alarm,
)

SOURCE = "demo"
HONG_KONG = ZoneInfo("Asia/Hong_Kong")
# Assumed until MTR gives each line's cut-off [architecture Input 2]: an alarm before 01:00
# belongs to the previous operating day.
OPERATING_DAY_CUTOFF = time(1, 0)

# (code, name, NANNAR line ID, NANNAR train number), from the NANNAR openAPI v1.5.
LINES = (
    ("tml", "Tuen Ma Line", "tml2", "T27"),
    ("tcl", "Tung Chung Line", "tcl2", "T16"),
)
STATIONS = {
    "tml": (
        "Tuen Mun", "Siu Hong", "Tin Shui Wai", "Long Ping", "Yuen Long", "Kam Sheung Road",
        "Tsuen Wan West", "Mei Foo", "Nam Cheong", "Austin", "East Tsim Sha Tsui", "Hung Hom",
        "Ho Man Tin", "To Kwa Wan", "Sung Wong Toi", "Kai Tak", "Diamond Hill", "Hin Keng",
        "Tai Wai", "Che Kung Temple", "Sha Tin Wai", "City One", "Shek Mun", "Tai Shui Hang",
        "Heng On", "Ma On Shan", "Wu Kai Sha",
    ),
    "tcl": (
        "Hong Kong", "Kowloon", "Olympic", "Nam Cheong", "Lai King", "Tsing Yi", "Sunny Bay",
        "Tung Chung",
    ),
}  # fmt: skip
TRACKS = ("UP", "DN")
FAULT_TYPES = ("Arcing", "Hard spot", "Contact loss")
FAULT_ITEMS = ("Overlap", "Neutral Section", "Section Insulator", "Contact wire")
GRADES = ("1", "2", "3")

# Catalog asset name -> (kind, camera, content type).
CATALOG_ASSETS = {
    "left_jpg": ("image", "left", "image/jpeg"),
    "left_mp4": ("video", "left", "video/mp4"),
    "right_jpg": ("image", "right", "image/jpeg"),
    "right_mp4": ("video", "right", "video/mp4"),
}
# Catalog paths start with the repo's data folder; storage keys are relative to the media root.
CATALOG_PATH_PREFIX = "data/"


class CatalogError(AppError):
    code = "invalid_catalog"


@dataclass
class SeedResult:
    created: int = 0
    updated: int = 0
    media_files: int = 0
    skipped: dict[str, int] = field(default_factory=dict)

    def skip(self, reason: str) -> None:
        self.skipped[reason] = self.skipped.get(reason, 0) + 1

    def summary(self) -> str:
        parts = [
            f"{self.created} alarms created",
            f"{self.updated} updated",
            f"{self.media_files} media files",
        ]
        parts += [f"{count} skipped ({reason})" for reason, count in sorted(self.skipped.items())]
        return ", ".join(parts)


async def ensure_demo_lines(session: AsyncSession) -> None:
    for code, name, opms_line_id, train_no in LINES:
        await ensure_line(session, code=code, name=name, opms_line_id=opms_line_id)
        await ensure_train(session, line_code=code, opms_train_no=train_no)


async def delete_demo_alarms(session: AsyncSession) -> int:
    """Delete every demo alarm; their file rows go with them. Returns how many."""
    result = await session.execute(delete(Alarm).where(Alarm.source == SOURCE))
    return int(result.rowcount)  # type: ignore[attr-defined]


def operating_day(occurred_at: datetime) -> date:
    local = occurred_at.astimezone(HONG_KONG)
    day = local.date()
    return day - timedelta(days=1) if local.time() < OPERATING_DAY_CUTOFF else day


def made_up_record(
    event_id: str, day: date, seed: int, *, context_label: str | None = None
) -> AlarmRecord:
    """An alarm with plausible OPMS values, the same every time for the same event and seed."""
    rng = random.Random(f"{seed}:{event_id}")  # noqa: S311 - demo data, not security
    line_code, _, _, train_no = rng.choice(LINES)
    stations = STATIONS[line_code]
    first = rng.randrange(len(stations) - 1)
    local = datetime.combine(day, time(0, 0), HONG_KONG) + timedelta(
        seconds=rng.randrange(24 * 3600)
    )
    occurred_at = local.astimezone(UTC)
    fault_type = rng.choice(FAULT_TYPES)
    station = stations[first]
    next_station = stations[first + 1]
    return AlarmRecord(
        source_alarm_id=event_id,
        line_code=line_code,
        train_no=train_no,
        occurred_at=occurred_at,
        operating_day=operating_day(occurred_at),
        track=rng.choice(TRACKS),
        station=station,
        next_station=next_station,
        fault_section=f"{station} - {next_station}",
        distance_from_last_station=Decimal(rng.randrange(0, 3000)),
        chainage=Decimal(rng.randrange(0, 50000)) / 100,  # Random chainage in meters
        speed=Decimal(rng.randrange(0, 1300)) / 10,
        # The catalog's location type is the closest thing it has to OPMS's faulty equipment.
        fault_item=context_label or rng.choice(FAULT_ITEMS),
        fault_type=fault_type,
        fault_value=Decimal(rng.randrange(20, 2000)),
        fault_unit="ms",
        grade=rng.choice(GRADES),
        context_label=context_label,
    )


def catalog_media(entry: dict[str, Any], result: SeedResult) -> tuple[MediaRecord, ...]:
    media = []
    for name, (kind, camera, content_type) in CATALOG_ASSETS.items():
        asset = entry.get("assets", {}).get(name) or {}
        path = asset.get("path")
        if not path or not asset.get("exists") or asset.get("is_zero_byte"):
            continue
        if not path.startswith(CATALOG_PATH_PREFIX):
            result.skip("media path outside data/")
            continue
        media.append(
            MediaRecord(
                kind=kind,
                camera=camera,
                storage_key=path.removeprefix(CATALOG_PATH_PREFIX),
                content_type=content_type,
                size_bytes=int(asset["size_bytes"]),
            )
        )
    return tuple(media)


def read_catalog(path: Path) -> Iterator[tuple[int, dict[str, Any]]]:
    if not path.is_file():
        raise CatalogError(f"Catalog not found: {path}")
    with path.open(encoding="utf-8") as lines:
        for number, line in enumerate(lines, start=1):
            if not line.strip():
                continue
            try:
                yield number, json.loads(line)
            except json.JSONDecodeError as exc:
                raise CatalogError(f"{path}:{number}: not valid JSON ({exc.msg})") from exc


async def seed_from_catalog(session: AsyncSession, catalog: Path, *, seed: int = 42) -> SeedResult:
    result = SeedResult()
    await ensure_demo_lines(session)
    for number, entry in read_catalog(catalog):
        event_id = str(entry.get("event_id") or "").strip()
        if not event_id:
            raise CatalogError(f"{catalog}:{number}: missing event_id")
        if not entry.get("event_date"):
            result.skip("no date")
            continue
        try:
            day = date.fromisoformat(entry["event_date"])
        except ValueError as exc:
            raise CatalogError(f"{catalog}:{number}: bad event_date") from exc

        record = made_up_record(event_id, day, seed, context_label=entry.get("context_label"))
        media = catalog_media(entry, result)
        record = AlarmRecord(**{**record.__dict__, "raw_record": entry, "media": media})
        upserted = await upsert_alarm(session, SOURCE, record)
        result.created += upserted.created
        result.updated += not upserted.created
        result.media_files += len(media)
    return result


async def seed_dummy(
    session: AsyncSession, count: int, *, seed: int = 42, last_day: date = date(2026, 12, 15)
) -> SeedResult:
    """``count`` alarms without files, spread over the 30 days up to ``last_day``."""
    if count < 1:
        raise CatalogError("Count must be at least 1")
    result = SeedResult()
    await ensure_demo_lines(session)
    for number in range(1, count + 1):
        event_id = f"dummy-{number:05d}"
        rng = random.Random(f"{seed}:{event_id}:day")  # noqa: S311 - demo data
        day = last_day - timedelta(days=rng.randrange(30))
        record = made_up_record(event_id, day, seed)
        upserted = await upsert_alarm(session, SOURCE, record)
        result.created += upserted.created
        result.updated += not upserted.created
    return result

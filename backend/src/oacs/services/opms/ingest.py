"""From OPMS to the alarms tables: fetch, translate, store the files, save.

Each alarm is saved in its own transaction, so a run that stops keeps what it has, and running
it again fetches only what is missing.
"""

import asyncio
import hashlib
import logging
import re
import shutil
import tempfile
import zipfile
import zlib
from collections.abc import AsyncIterator, Collection, Iterator
from dataclasses import dataclass, field, replace
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from oacs.core.db import session_scope
from oacs.core.errors import AppError, NotFoundError
from oacs.models.alarms import Alarm, Line, MediaFile, Train
from oacs.services.alarms.ingest import AlarmRecord, MediaRecord, upsert_alarm
from oacs.services.alarms.operating_day import DEFAULT_CUTOFF, HONG_KONG, operating_day
from oacs.services.opms.client import MAX_DAYS, TOO_MANY_DAYS, AlarmPage, OpmsClient, OpmsError

logger = logging.getLogger(__name__)

SOURCE = "opms"
PAGE_SIZE = 100
MAX_FILE_BYTES = 1_000_000_000

_FILE = re.compile(r"(?P<id>\d+)_(?P<camera>left|right)\.(?P<ext>jpg|mp4)", re.IGNORECASE)
_UNSAFE = re.compile(r"[^A-Za-z0-9._-]+")
_TYPES = {"jpg": ("image", "image/jpeg"), "mp4": ("video", "video/mp4")}

# OPMS answers in simplified Chinese. Anything not listed is kept as sent; raw_record always is.
TRACKS = {"上行": "UP", "下行": "DN"}
GRADES = {"一级": "1", "二级": "2", "三级": "3"}
FAULT_TYPES = {"燃弧时长": "Arc duration"}
STATIONS = {
    "屯门": "Tuen Mun", "兆康": "Siu Hong", "天水围": "Tin Shui Wai", "朗屏": "Long Ping",
    "元朗": "Yuen Long", "锦上路": "Kam Sheung Road", "荃湾西": "Tsuen Wan West",
    "美孚": "Mei Foo", "南昌": "Nam Cheong", "柯士甸": "Austin", "尖东": "East Tsim Sha Tsui",
    "红磡": "Hung Hom", "何文田": "Ho Man Tin", "土瓜湾": "To Kwa Wan",
    "宋皇台": "Sung Wong Toi", "启德": "Kai Tak", "钻石山": "Diamond Hill",
    "显径": "Hin Keng", "大围": "Tai Wai", "车公庙": "Che Kung Temple",
    "沙田围": "Sha Tin Wai", "第一城": "City One", "石门": "Shek Mun",
    "大水坑": "Tai Shui Hang", "恒安": "Heng On", "马鞍山": "Ma On Shan",
    "乌溪沙": "Wu Kai Sha",
    # East Rail Line
    "金钟": "Admiralty", "会展": "Exhibition Centre", "旺角东": "Mong Kok East",
    "九龙塘": "Kowloon Tong", "沙田": "Sha Tin", "火炭": "Fo Tan", "马场": "Racecourse",
    "大学": "University", "大埔墟": "Tai Po Market", "太和": "Tai Wo", "粉岭": "Fanling",
    "上水": "Sheung Shui", "罗湖": "Lo Wu", "落马洲": "Lok Ma Chau",
}  # fmt: skip


@dataclass
class IngestResult:
    found: int = 0  # what OPMS says there is, whatever the limit
    created: int = 0
    updated: int = 0
    already_here: int = 0
    media_files: int = 0
    no_media: int = 0  # OPMS has the alarm but no files for it
    quarantined: int = 0
    failed: list[str] = field(default_factory=list)

    def summary(self) -> str:
        text = (
            f"OPMS has {self.found} alarms: {self.created} created, {self.updated} updated, "
            f"{self.already_here} already here, {self.media_files} media files"
        )
        if self.no_media:
            text += f", {self.no_media} without files at OPMS"
        if self.quarantined:
            text += f", {self.quarantined} files in quarantine"
        return text + "".join(f"\n  failed: {reason}" for reason in self.failed)


def windows(first: date, last: date) -> Iterator[tuple[date, date]]:
    """The dates in pieces of at most 7 days, both ends included."""
    while first <= last:
        end = min(first + timedelta(days=MAX_DAYS - 1), last)
        yield first, end
        first = end + timedelta(days=1)


async def alarm_pages(
    client: OpmsClient, line_id: str, train_no: str, first: date, last: date, page_size: int
) -> AsyncIterator[AlarmPage]:
    """Every page of a train's alarms. If OPMS finds a window too long, it is halved."""
    todo = list(windows(first, last))[::-1]
    while todo:
        start, end = todo.pop()
        number, seen = 1, 0
        while True:
            try:
                page = await asyncio.to_thread(
                    client.query, line_id, train_no, start, end, number, page_size
                )
            except OpmsError as error:
                if error.opms_code != TOO_MANY_DAYS or start == end:
                    raise
                middle = start + (end - start) // 2
                todo += [(middle + timedelta(days=1), end), (start, middle)]
                break
            yield page
            seen += len(page.records)
            number += 1
            if not page.records or seen >= page.total:
                break


def to_record(raw: dict[str, Any], line_code: str, cutoff: time = DEFAULT_CUTOFF) -> AlarmRecord:
    """An OPMS record as an alarm. Times carry no zone; Hong Kong is assumed."""
    try:
        occurred_at = datetime.fromisoformat(raw["faultTime"]).replace(tzinfo=HONG_KONG)
        grade = _text(raw.get("faultGrande"))
        fault_type = _text(raw.get("faultType"))
        track = _text(raw.get("track"))
        return AlarmRecord(
            source_alarm_id=str(int(raw["faultId"])),
            line_code=line_code,
            train_no=str(raw["carId"]).upper(),
            occurred_at=occurred_at,
            operating_day=operating_day(occurred_at, cutoff),
            track=TRACKS.get(track or "", track),
            fault_section=_section(_text(raw.get("faultSection"))),
            distance_from_last_station=_number(raw.get("distanceFromLastStation")),
            speed=_number(raw.get("speed")),
            fault_item=_text(raw.get("faultItem")),
            fault_type=FAULT_TYPES.get(fault_type or "", fault_type),
            fault_value=_number(raw.get("faultValue")),
            fault_unit=_text(raw.get("unit")),
            grade=GRADES.get((grade or "")[:2], grade),
            opms_state=_text(raw.get("state")),
            raw_record=raw,
        )
    except (KeyError, TypeError, ValueError, ArithmeticError) as error:
        raise OpmsError(f"unreadable record: {type(error).__name__}") from error


@dataclass(frozen=True, slots=True)
class Unpacked:
    media: dict[str, tuple[MediaRecord, ...]]  # by alarm ID; an alarm without files is not in it
    quarantined: int


def store_files(archive: Path, records: Collection[AlarmRecord], media_root: Path) -> Unpacked:
    """Unpack these alarms' files from ``archive`` into the media root.

    A file that is not one of theirs, or is not what its name says, goes to
    ``opms/quarantine`` for a person to look at. Empty files count as missing.
    """
    alarms = {record.source_alarm_id: record for record in records}
    media: dict[str, dict[str, MediaRecord]] = {}
    quarantined = 0
    try:
        with zipfile.ZipFile(archive) as zipped:
            for number, info in enumerate(zipped.infolist()):
                if info.is_dir() or not info.file_size:
                    continue
                if info.file_size > MAX_FILE_BYTES:
                    raise OpmsError("a file in the download is too large")
                # Only the last part of the name is used, so it cannot point elsewhere.
                name = info.filename.replace("\\", "/").rsplit("/", 1)[-1]
                match = _FILE.fullmatch(name)
                record = alarms.get(match["id"]) if match else None
                key = ""
                if match and record and _is_what_it_says(zipped, info, match["ext"].lower()):
                    file = f"{match['id']}_{match['camera']}.{match['ext']}".lower()
                    key = f"opms/{record.line_code}/{record.operating_day:%Y/%m/%d}/{file}"
                if match is None or not key or key in media.get(match["id"], {}):
                    owner = next(iter(alarms.values()))
                    safe = _UNSAFE.sub("_", name)[-100:]
                    _unpack(
                        zipped,
                        info,
                        media_root
                        / f"opms/quarantine/{owner.line_code}/{owner.operating_day:%Y-%m-%d}"
                        / f"{owner.source_alarm_id}_{number}_{safe}",
                    )
                    quarantined += 1
                    continue
                kind, content_type = _TYPES[match["ext"].lower()]
                media.setdefault(match["id"], {})[key] = MediaRecord(
                    kind=kind,
                    camera=match["camera"].lower(),
                    storage_key=key,
                    content_type=content_type,
                    size_bytes=info.file_size,
                    sha256=_unpack(zipped, info, media_root / key),
                )
    except (zipfile.BadZipFile, zlib.error, EOFError):
        raise OpmsError("the download is not a complete zip file") from None
    return Unpacked({k: tuple(files.values()) for k, files in media.items()}, quarantined)


def _is_what_it_says(zipped: zipfile.ZipFile, info: zipfile.ZipInfo, ext: str) -> bool:
    with zipped.open(info) as file:
        start = file.read(12)
    return start.startswith(b"\xff\xd8\xff") if ext == "jpg" else start[4:8] == b"ftyp"


def _unpack(zipped: zipfile.ZipFile, info: zipfile.ZipInfo, target: Path) -> bytes:
    """Write one file, whole or not at all, and return its SHA-256."""
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(target.name + ".part")
    with zipped.open(info) as source, part.open("wb") as file:
        shutil.copyfileobj(source, file)
    with part.open("rb") as file:
        digest = hashlib.file_digest(file, "sha256").digest()
    part.replace(target)
    return digest


async def ingest(
    sessions: async_sessionmaker[AsyncSession],
    client: OpmsClient,
    media_root: Path,
    *,
    line_code: str,
    first: date,
    last: date,
    limit: int | None = None,
) -> IngestResult:
    """Fetch a line's alarms for these days, at most ``limit`` of them, with their files."""
    if first > last:
        raise OpmsError("The first day is after the last")
    result = IngestResult()
    async with session_scope(sessions) as db:
        line = await db.get(Line, line_code)
        trains = list(await db.scalars(select(Train.opms_train_no).filter_by(line_code=line_code)))
    if line is None or not trains:
        raise NotFoundError(f"No line {line_code!r} with trains")

    handled = 0
    for train in trains:
        async for page in alarm_pages(client, line.opms_line_id, train, first, last, PAGE_SIZE):
            result.found += page.total if page.number == 1 else 0
            for raw in page.records:
                if limit is not None and handled >= limit:
                    return result
                handled += 1
                await _ingest_one(sessions, client, media_root, line, raw, result)
    return result


async def _ingest_one(
    sessions: async_sessionmaker[AsyncSession],
    client: OpmsClient,
    media_root: Path,
    line: Line,
    raw: dict[str, Any],
    result: IngestResult,
) -> None:
    name = f"alarm {raw.get('faultId')}"
    try:
        record = to_record(raw, line.code, line.data_cutoff)
        async with session_scope(sessions) as db:
            has_files = await db.scalar(
                select(MediaFile.id)
                .join(Alarm, Alarm.id == MediaFile.alarm_id)
                .where(
                    Alarm.source == SOURCE,
                    Alarm.line_code == line.code,
                    Alarm.source_alarm_id == record.source_alarm_id,
                )
                .limit(1)
            )
        if has_files is not None:
            result.already_here += 1
            return
        # The alarm is kept even when its files cannot be fetched; the next run tries again.
        try:
            with tempfile.TemporaryDirectory(prefix="oacs-opms-") as folder:
                archive = Path(folder) / "alarm.zip"
                await asyncio.to_thread(
                    client.download,
                    line.opms_line_id,
                    record.train_no,
                    record.source_alarm_id,
                    archive,
                )
                unpacked = await asyncio.to_thread(store_files, archive, [record], media_root)
            record = replace(record, media=unpacked.media.get(record.source_alarm_id, ()))
            result.no_media += not record.media
            result.quarantined += unpacked.quarantined
        except OpmsError as error:
            result.failed.append(f"files of {name}: {error.message}")
        async with session_scope(sessions) as db:
            upserted = await upsert_alarm(db, SOURCE, record)
        result.created += upserted.created
        result.updated += not upserted.created
        result.media_files += len(record.media)
        logger.info("OPMS %s saved with %d files", name, len(record.media))
    except AppError as error:
        result.failed.append(f"{name}: {error.message}")


def _text(value: Any) -> str | None:
    return str(value).strip() or None if value is not None else None


def _number(value: Any) -> Decimal | None:
    return None if value is None or value == "" else Decimal(str(value))


def _section(value: str | None) -> str | None:
    """ "南昌站-美孚站" as "Nam Cheong - Mei Foo", if both stations are known."""
    names = [STATIONS.get(part.strip().removesuffix("站")) for part in (value or "").split("-")]
    if len(names) == 2 and names[0] and names[1]:
        return f"{names[0]} - {names[1]}"
    return value

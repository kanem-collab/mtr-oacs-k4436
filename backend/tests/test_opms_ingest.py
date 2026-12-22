"""From OPMS to the alarms tables."""

import hashlib
import zipfile
from datetime import date, time
from pathlib import Path

import pytest
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from oacs.models.alarms import Alarm, Line, MediaFile, Train
from oacs.services.alarms.ingest import ensure_line, ensure_train
from oacs.services.opms.client import OpmsClient, OpmsError
from oacs.services.opms.ingest import alarm_pages, ingest, store_files, to_record, windows
from tests.opms_fake import RAW, FakeOpms, archive

DAY = date(2026, 12, 15)


def test_record() -> None:
    record = to_record(RAW, "tml")
    assert record.source_alarm_id == "552392"
    assert record.occurred_at.isoformat() == "2026-12-15T05:04:42.528000+08:00"
    assert (record.track, record.grade, record.fault_type) == ("UP", "3", "Arc duration")
    assert record.fault_section == "Nam Cheong - Mei Foo"
    assert record.raw_record == RAW


def test_unknown_values_are_kept_and_night_belongs_to_the_day_before() -> None:
    changed = {"faultSection": "南昌站-HTD_E1", "track": "?", "faultTime": "2026-12-15 00:30:00"}
    record = to_record(RAW | changed, "tml")
    assert (record.fault_section, record.track) == ("南昌站-HTD_E1", "?")
    assert record.operating_day == date(2026, 12, 14)
    erl = to_record(RAW | {"faultSection": "上水-粉岭"}, "erl")
    assert erl.fault_section == "Sheung Shui - Fanling"
    late = to_record(RAW, "tml", cutoff=time(5, 30))
    assert late.operating_day == date(2026, 12, 14)


def test_unreadable_record() -> None:
    with pytest.raises(OpmsError, match="unreadable"):
        to_record({"faultId": 1}, "tml")


def test_windows() -> None:
    assert list(windows(date(2026, 12, 1), date(2026, 12, 9))) == [
        (date(2026, 12, 1), date(2026, 12, 7)),
        (date(2026, 12, 8), date(2026, 12, 9)),
    ]


async def test_window_that_is_too_long_is_halved(opms: FakeOpms, opms_client: OpmsClient) -> None:
    opms.max_days = 2
    opms.records = [
        RAW | {"faultId": day, "faultTime": f"2026-12-{day:02} 09:00:00"} for day in range(1, 9)
    ]
    pages = alarm_pages(opms_client, "tml2", "T27", date(2026, 12, 1), date(2026, 12, 8), 1)
    found = [raw["faultId"] async for page in pages for raw in page.records]
    assert found == list(range(1, 9))


def test_only_the_alarms_own_files_are_stored(tmp_path: Path) -> None:
    zipped = tmp_path / "a.zip"
    names = ("x/", "x/../../552392_right.mp4", "999_left.jpg", "../no tes.txt", "552392_left.png")
    zipped.write_bytes(archive(*names, "again/552392_right.mp4"))
    with zipfile.ZipFile(zipped, "a") as more:
        more.writestr("552392_left.jpg", b"<html>not a picture")
        more.writestr("552392_right.jpg", b"")
    root = tmp_path / "media"
    unpacked = store_files(zipped, [to_record(RAW, "tml")], root)
    (stored,) = unpacked.media["552392"]
    assert stored.storage_key == "opms/tml/2026/12/15/552392_right.mp4"
    content = (root / stored.storage_key).read_bytes()
    assert stored.sha256 == hashlib.sha256(content).digest()
    assert unpacked.quarantined == 5
    kept = sorted(p.name for p in (root / "opms/quarantine/tml/2026-12-15").iterdir())
    assert kept == [
        "552392_2_999_left.jpg",
        "552392_3_no_tes.txt",
        "552392_4_552392_left.png",
        "552392_5_552392_right.mp4",
        "552392_6_552392_left.jpg",
    ]
    assert len([p for p in tmp_path.rglob("*") if p.is_file()]) == 1 + 1 + 5


def test_empty_folder_means_no_media(tmp_path: Path) -> None:
    # What OPMS sends for alarms whose files it no longer has.
    zipped = tmp_path / "a.zip"
    zipped.write_bytes(archive("alarmListMedia/2024/06/18/"))
    unpacked = store_files(zipped, [to_record(RAW, "tml")], tmp_path / "media")
    assert (unpacked.media, unpacked.quarantined) == ({}, 0)


@pytest.mark.db
async def test_ingest_twice_and_retry_files(
    database_url: str, opms: FakeOpms, opms_client: OpmsClient, tmp_path: Path
) -> None:
    engine = create_async_engine(database_url)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    # A line of its own: this commits, and other tests count the alarms on theirs.
    opms.records = [RAW, RAW | {"faultId": 552393}]

    async def run(limit: int | None = 1) -> str:
        result = await ingest(
            sessions, opms_client, tmp_path, line_code="opmstest", first=DAY, last=DAY, limit=limit
        )
        return result.summary()

    try:
        async with AsyncSession(engine) as db:
            await ensure_line(db, code="opmstest", name="Test", opms_line_id="test1")
            await ensure_train(db, line_code="opmstest", opms_train_no="T27")
            await db.commit()
        good, opms.files = opms.files, b"not a zip"
        assert "1 created" in (text := await run()) and "not a complete zip" in text
        opms.files = good
        assert "2 alarms: 0 created, 1 updated, 0 already here, 2 media" in await run()
        assert "0 created, 0 updated, 1 already here" in await run()
        async with AsyncSession(engine) as db:
            query = select(MediaFile.storage_key).join(Alarm).where(Alarm.line_code == "opmstest")
            keys = list(await db.scalars(query))
        assert len(keys) == 2 and all((tmp_path / key).is_file() for key in keys)
    finally:
        async with AsyncSession(engine) as db:
            await db.execute(delete(Alarm).where(Alarm.line_code == "opmstest"))
            await db.execute(delete(Train).where(Train.line_code == "opmstest"))
            await db.execute(delete(Line).where(Line.code == "opmstest"))
            await db.commit()
        await engine.dispose()

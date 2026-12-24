"""From OPMS to the alarms tables."""

import hashlib
import threading
import zipfile
from datetime import date, time
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from oacs.models.alarms import Alarm, MediaFile
from oacs.services.opms.client import OpmsClient, OpmsError
from oacs.services.opms.ingest import (
    IngestResult,
    MediaResult,
    alarm_pages,
    fetch_media,
    ingest,
    store_files,
    to_record,
    windows,
)
from tests.opms_fake import RAW, FakeOpms, archive

DAY = date(2026, 12, 15)


def test_record() -> None:
    record = to_record(RAW, "tml")
    assert record.source_alarm_id == "552392"
    assert record.occurred_at.isoformat() == "2026-12-15T05:04:42.528000+08:00"
    assert (record.track, record.grade, record.fault_type) == ("UP", "3", "Arc duration")
    assert record.fault_section == "Nam Cheong - Mei Foo"
    assert (record.station, record.next_station) == ("Nam Cheong", "Mei Foo")
    assert record.raw_record == RAW


@pytest.mark.parametrize(
    ("sent", "kept"),
    [("温度", "Temperature"), ("温度(悬挂)", "Temperature (suspension)"), ("新", "新")],
)
def test_fault_types(sent: str, kept: str) -> None:
    assert to_record(RAW | {"faultType": sent}, "tml").fault_type == kept


def test_unknown_values_are_kept_and_night_belongs_to_the_day_before() -> None:
    changed = {"faultSection": "南昌站-HTD_E1", "track": "?", "faultTime": "2026-12-15 00:30:00"}
    record = to_record(RAW | changed, "tml")
    assert (record.fault_section, record.track) == ("南昌站-HTD_E1", "?")
    assert record.operating_day == date(2026, 12, 14)
    erl = to_record(RAW | {"faultSection": "上水-粉岭"}, "erl")
    assert erl.fault_section == "Sheung Shui - Fanling"
    late = to_record(RAW, "tml", cutoff=time(5, 30))
    assert late.operating_day == date(2026, 12, 14)


@pytest.mark.parametrize(
    ("sent", "kept"),
    [(3303, Decimal("3303")), (12.5, Decimal("12.5")), (0, Decimal("0")), (None, None), (-1, None)],
)
def test_distance_is_kept_as_opms_sent_it(sent: float | None, kept: Decimal | None) -> None:
    record = to_record(RAW | {"distanceFromLastStation": sent}, "tml")
    assert record.distance_from_last_station == kept
    assert record.raw_record["distanceFromLastStation"] == sent


def test_distance_may_be_left_out() -> None:
    raw = {key: value for key, value in RAW.items() if key != "distanceFromLastStation"}
    assert to_record(raw, "tml").distance_from_last_station is None


def test_tung_chung_line_stations() -> None:
    chinese = ["香港", "九龙", "奥运", "南昌", "荔景", "青衣", "欣澳", "东涌"]
    english = [
        "Hong Kong", "Kowloon", "Olympic", "Nam Cheong",
        "Lai King", "Tsing Yi", "Sunny Bay", "Tung Chung",
    ]  # fmt: skip
    for i in range(len(chinese) - 1):
        section = f"{chinese[i]}站-{chinese[i + 1]}站"
        record = to_record(RAW | {"faultSection": section, "carId": "T16"}, "tcl")
        assert (record.station, record.next_station) == (english[i], english[i + 1])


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


def test_download_by_range_holds_several_alarms(tmp_path: Path) -> None:
    zipped = tmp_path / "a.zip"
    zipped.write_bytes(archive("20261215-20261215.csv", "m/552392_left.jpg", "m/7_right.mp4"))
    records = [to_record(RAW | {"faultId": n}, "tml") for n in (552392, 7, 8)]
    unpacked = store_files(zipped, records, tmp_path / "media")
    assert {k: len(files) for k, files in unpacked.media.items()} == {"552392": 1, "7": 1}
    assert unpacked.quarantined == 0


def test_empty_folder_means_no_media(tmp_path: Path) -> None:
    # What OPMS sends for alarms whose files it no longer has.
    zipped = tmp_path / "a.zip"
    zipped.write_bytes(archive("alarmListMedia/2024/06/18/"))
    unpacked = store_files(zipped, [to_record(RAW, "tml")], tmp_path / "media")
    assert (unpacked.media, unpacked.quarantined) == ({}, 0)


@pytest.mark.db
async def test_records_then_files(
    opms_sessions: async_sessionmaker[AsyncSession],
    opms: FakeOpms,
    opms_client: OpmsClient,
    tmp_path: Path,
) -> None:
    opms.records = [
        RAW,
        RAW | {"faultId": 1, "faultGrande": "一级告警", "speed": -1},
        RAW | {"faultId": 2, "carId": "T99"},
    ]

    async def save() -> IngestResult:
        return await ingest(opms_sessions, opms_client, line_code="opmstest", first=DAY, last=DAY)

    async def fetch(limit: int | None = None, seconds: float | None = None) -> MediaResult:
        return await fetch_media(
            opms_sessions, opms_client, tmp_path, line_code="opmstest",
            first=DAY, last=DAY, limit=limit, seconds=seconds,
        )  # fmt: skip

    saved = await save()
    assert (saved.found, saved.created, saved.updated) == (3, 2, 0)
    assert saved.failed == ["alarm 2: train T99 is not set up on this line"]

    # The most serious first. This one's files are not in the zip, so they are quarantined.
    first = await fetch(limit=1)
    assert (first.wanted, first.no_media, first.quarantined) == (1, 1, 2)
    good, opms.files = opms.files, b"not a zip"
    assert "not a complete zip" in (await fetch()).summary()
    opms.files = good
    assert (await fetch(seconds=0)).tried == 0
    assert (await fetch()).files == 2
    assert (await fetch()).wanted == 1

    # Saving the records again keeps the files.
    assert ((again := await save()).created, again.updated) == (0, 2)
    async with opms_sessions() as db:
        query = select(MediaFile.storage_key).join(Alarm).where(Alarm.line_code == "opmstest")
        keys = list(await db.scalars(query))
    assert len(keys) == 2 and all((tmp_path / key).is_file() for key in keys)


@pytest.mark.db
async def test_limit(
    opms_sessions: async_sessionmaker[AsyncSession], opms: FakeOpms, opms_client: OpmsClient
) -> None:
    opms.records = [RAW | {"faultId": n} for n in range(1, 6)]
    saved = await ingest(
        opms_sessions, opms_client, line_code="opmstest", first=DAY, last=DAY, limit=2
    )
    assert (saved.found, saved.created, saved.alarm_ids) == (5, 2, ["1", "2"])


@pytest.mark.db
async def test_files_of_several_alarms_at_a_time(
    opms_sessions: async_sessionmaker[AsyncSession],
    opms: FakeOpms,
    opms_client: OpmsClient,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    opms.records = [RAW | {"faultId": n} for n in range(1, 7)]
    await ingest(opms_sessions, opms_client, line_code="opmstest", first=DAY, last=DAY)
    together = threading.Barrier(3, timeout=10)  # breaks unless three downloads overlap
    asked: list[str] = []

    def download(line_id: str, train_no: str, fault_id: str, target: Path) -> None:
        asked.append(fault_id)
        together.wait()
        if fault_id == "2":
            raise OpmsError("no")
        target.write_bytes(archive(f"{fault_id}_left.jpg", f"{fault_id}_left.mp4"))

    monkeypatch.setattr(opms_client, "download", download)

    async def fetch(min_free_bytes: int = 0) -> MediaResult:
        return await fetch_media(
            opms_sessions, opms_client, tmp_path, line_code="opmstest",
            first=DAY, last=DAY, workers=3, min_free_bytes=min_free_bytes,
        )  # fmt: skip

    full = await fetch(min_free_bytes=10**18)
    assert (full.tried, len(full.failed)) == (0, 1)

    result = await fetch()
    assert sorted(asked) == ["1", "2", "3", "4", "5", "6"]
    assert (result.tried, result.files, len(result.failed)) == (6, 10, 1)
    async with opms_sessions() as db:
        query = select(Alarm.source_alarm_id, MediaFile.storage_key).join(MediaFile.alarm)
        rows = (await db.execute(query.where(Alarm.line_code == "opmstest"))).all()
    assert len(rows) == 10
    assert all(Path(key).name.startswith(f"{alarm}_") for alarm, key in rows)

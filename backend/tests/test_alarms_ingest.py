"""upsert_alarm: insert, re-import, files, and what a re-import must never change."""

from dataclasses import replace
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from oacs.models.alarms import Alarm, Line, MediaFile, Train
from oacs.services.alarms.ingest import (
    AlarmRecord,
    InvalidAlarmError,
    MediaRecord,
    ensure_line,
    ensure_train,
    is_media_complete,
    upsert_alarm,
)

pytestmark = pytest.mark.db


def media(kind: str, camera: str, **values: object) -> MediaRecord:
    ext = "mp4" if kind == "video" else "jpg"
    base = {
        "kind": kind,
        "camera": camera,
        "storage_key": f"Overlap/2026/12/14/147528_{camera}.{ext}",
        "content_type": "video/mp4" if kind == "video" else "image/jpeg",
        "size_bytes": 1000,
    }
    return MediaRecord(**(base | values))  # type: ignore[arg-type]


ALL_FOUR = tuple(media(k, c) for k in ("image", "video") for c in ("left", "right"))

RECORD = AlarmRecord(
    source_alarm_id="147528",
    line_code="tml",
    train_no="T27",
    occurred_at=datetime(2026, 12, 14, 15, 41, 7, tzinfo=UTC),
    operating_day=date(2026, 12, 14),
    track="UP",
    fault_section="Tuen Mun - Siu Hong",
    speed=Decimal("72.5"),
    raw_record={"faultId": 147528},
    media=ALL_FOUR,
)


@pytest.fixture(autouse=True)
async def tml(db_session: AsyncSession) -> None:
    await ensure_line(db_session, code="tml", name="Tuen Ma Line", opms_line_id="tml2")
    await ensure_train(db_session, line_code="tml", opms_train_no="T27")


async def count(db: AsyncSession, model: type) -> int:
    return (await db.execute(select(func.count()).select_from(model))).scalar_one()


async def test_ensure_line_and_train_are_idempotent(db_session: AsyncSession) -> None:
    await ensure_line(db_session, code="tml", name="Renamed", opms_line_id="other")
    await ensure_train(db_session, line_code="tml", opms_train_no="T27")
    line = await db_session.get(Line, "tml")
    assert line is not None and line.name == "Tuen Ma Line"
    assert await count(db_session, Train) == 1


async def test_insert(db_session: AsyncSession) -> None:
    result = await upsert_alarm(db_session, "demo", RECORD)
    assert result.created
    alarm = result.alarm
    assert (alarm.line_code, alarm.train_no, alarm.track) == ("tml", "T27", "UP")
    assert alarm.speed == Decimal("72.5")
    assert alarm.raw_record == {"faultId": 147528}
    assert alarm.verification_status == "unverified"
    assert alarm.media_complete
    assert await count(db_session, MediaFile) == 4


async def test_reimport_updates_in_place(db_session: AsyncSession) -> None:
    first = await upsert_alarm(db_session, "demo", RECORD)
    second = await upsert_alarm(db_session, "demo", replace(RECORD, speed=Decimal("80")))
    assert not second.created
    assert second.alarm.id == first.alarm.id
    assert second.alarm.speed == Decimal("80")
    assert await count(db_session, Alarm) == 1


async def test_reimport_keeps_the_verification_status(db_session: AsyncSession) -> None:
    first = await upsert_alarm(db_session, "demo", RECORD)
    await db_session.execute(
        update(Alarm).where(Alarm.id == first.alarm.id).values(verification_status="verified")
    )
    second = await upsert_alarm(db_session, "demo", RECORD)
    assert second.alarm.verification_status == "verified"


async def test_reimport_replaces_the_files(db_session: AsyncSession) -> None:
    await upsert_alarm(db_session, "demo", RECORD)
    result = await upsert_alarm(db_session, "demo", replace(RECORD, media=ALL_FOUR[:2]))
    keys = (await db_session.execute(select(MediaFile.storage_key))).scalars().all()
    assert sorted(keys) == sorted(m.storage_key for m in ALL_FOUR[:2])
    assert not result.alarm.media_complete


async def test_same_id_from_another_source_is_another_alarm(db_session: AsyncSession) -> None:
    await upsert_alarm(db_session, "demo", replace(RECORD, media=()))
    result = await upsert_alarm(db_session, "opms", replace(RECORD, media=()))
    assert result.created
    assert await count(db_session, Alarm) == 2


@pytest.mark.parametrize(
    ("files", "complete"),
    [
        (ALL_FOUR, True),
        (ALL_FOUR[:3], False),
        ((), False),
        ((*ALL_FOUR[:3], media("video", "right", variant="browser")), False),
        ((*ALL_FOUR[:3], media("video", "right", spectrum="infrared")), False),
    ],
)
def test_media_complete_needs_all_four_originals(
    files: tuple[MediaRecord, ...], complete: bool
) -> None:
    assert is_media_complete(files) is complete


async def test_unknown_source_rejected(db_session: AsyncSession) -> None:
    with pytest.raises(InvalidAlarmError):
        await upsert_alarm(db_session, "csv", RECORD)


async def test_naive_time_rejected(db_session: AsyncSession) -> None:
    with pytest.raises(InvalidAlarmError):
        await upsert_alarm(db_session, "demo", replace(RECORD, occurred_at=datetime(2026, 12, 14)))


async def test_two_files_for_one_slot_rejected(db_session: AsyncSession) -> None:
    doubled = (*ALL_FOUR, media("video", "left", storage_key="other.mp4"))
    with pytest.raises(InvalidAlarmError):
        await upsert_alarm(db_session, "demo", replace(RECORD, media=doubled))

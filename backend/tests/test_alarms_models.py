"""The alarm models' relationships, through the ORM against real PostgreSQL."""

from datetime import UTC, date, datetime

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from oacs.models.alarms import Alarm, Line, MediaFile, Train

pytestmark = pytest.mark.db


async def make_alarm(db: AsyncSession) -> Alarm:
    db.add(Line(code="tml", name="Tuen Ma Line", opms_line_id="tml2"))
    await db.flush()
    db.add(Train(line_code="tml", opms_train_no="T27"))
    await db.flush()
    alarm = Alarm(
        source="demo",
        source_alarm_id="147528",
        line_code="tml",
        train_no="T27",
        occurred_at=datetime(2026, 12, 14, 15, 41, tzinfo=UTC),
        operating_day=date(2026, 12, 14),
    )
    for camera in ("right", "left"):
        alarm.media.append(
            MediaFile(
                kind="video",
                camera=camera,
                storage_key=f"Overlap/147528_{camera}.mp4",
                content_type="video/mp4",
                size_bytes=100,
            )
        )
    db.add(alarm)
    await db.flush()
    return alarm


async def test_alarm_loads_its_media_in_camera_order(db_session: AsyncSession) -> None:
    alarm = await make_alarm(db_session)
    db_session.expunge_all()
    loaded = (
        await db_session.execute(
            select(Alarm).where(Alarm.id == alarm.id).options(selectinload(Alarm.media))
        )
    ).scalar_one()
    assert [m.camera for m in loaded.media] == ["left", "right"]
    assert loaded.media[0].alarm is loaded


async def test_deleting_an_alarm_deletes_its_media(db_session: AsyncSession) -> None:
    alarm = await make_alarm(db_session)
    await db_session.delete(alarm)
    await db_session.flush()
    count = (await db_session.execute(select(func.count()).select_from(MediaFile))).scalar_one()
    assert count == 0

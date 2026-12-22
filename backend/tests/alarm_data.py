"""Committed alarm data and a signed-in client, for tests that call the alarm API.

API requests commit for real, so these helpers commit too, and ``cleanup`` removes every alarm,
train and line afterwards. Nothing else writes those tables, so clearing them is safe.
"""

import uuid
from collections.abc import Sequence
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from httpx2 import AsyncClient
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from oacs.models.alarms import Alarm, Line, Train
from oacs.services.alarms.ingest import (
    AlarmRecord,
    MediaRecord,
    ensure_line,
    ensure_train,
    upsert_alarm,
)
from oacs.services.auth.roles import grant_role
from oacs.services.auth.users import create_user

PASSWORD = "correct horse battery"
START = datetime(2026, 12, 1, 2, 0, tzinfo=UTC)


def record(number: int, **values: object) -> AlarmRecord:
    """Alarm ``number`` is ``number`` hours after START, on TML unless told otherwise."""
    occurred_at = START + timedelta(hours=number)
    base: dict[str, object] = {
        "source_alarm_id": str(1000 + number),
        "line_code": "tml",
        "train_no": "T27",
        "occurred_at": occurred_at,
        "operating_day": occurred_at.date(),
        "track": "UP",
        "fault_section": "Tuen Mun - Siu Hong",
        "speed": Decimal("60"),
        "fault_type": "Arcing",
        "grade": "1",
        "context_label": "Overlap",
    }
    return AlarmRecord(**(base | values))  # type: ignore[arg-type]


def media_files(
    number: int, *, kinds: Sequence[str] = ("image", "video")
) -> tuple[MediaRecord, ...]:
    return tuple(
        MediaRecord(
            kind=kind,
            camera=camera,
            storage_key=f"test/{number}_{camera}.{'jpg' if kind == 'image' else 'mp4'}",
            content_type="image/jpeg" if kind == "image" else "video/mp4",
            size_bytes=1000,
        )
        for kind in kinds
        for camera in ("left", "right")
    )


async def add_alarms(database_url: str, records: Sequence[AlarmRecord]) -> list[uuid.UUID]:
    engine = create_async_engine(database_url)
    try:
        async with AsyncSession(engine) as session, session.begin():
            await ensure_line(session, code="tml", name="Tuen Ma Line", opms_line_id="tml2")
            await ensure_train(session, line_code="tml", opms_train_no="T27")
            await ensure_line(session, code="tcl", name="Tung Chung Line", opms_line_id="tcl2")
            await ensure_train(session, line_code="tcl", opms_train_no="T16")
            return [(await upsert_alarm(session, "demo", r)).alarm.id for r in records]
    finally:
        await engine.dispose()


async def cleanup(database_url: str) -> None:
    engine = create_async_engine(database_url)
    try:
        async with AsyncSession(engine) as session, session.begin():
            for model in (Alarm, Train, Line):
                await session.execute(delete(model))
    finally:
        await engine.dispose()


async def sign_in(client: AsyncClient, database_url: str) -> None:
    """Create a uniquely named user and sign the client in; the cookie stays on the client."""
    username = f"alarms-{uuid.uuid4().hex[:10]}"
    engine = create_async_engine(database_url)
    try:
        async with AsyncSession(engine) as session, session.begin():
            user = await create_user(
                session, username=username, display_name="Alarm Tester", password=PASSWORD
            )
            await grant_role(session, user, "admin")
    finally:
        await engine.dispose()
    response = await client.post(
        "/api/v1/auth/login", json={"username": username, "password": PASSWORD}
    )
    assert response.status_code == 200, response.text


__all__ = ["START", "add_alarms", "cleanup", "date", "media_files", "record", "sign_in"]

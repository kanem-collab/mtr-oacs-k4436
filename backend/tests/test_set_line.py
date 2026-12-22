"""Setting up lines and trains."""

from datetime import date, time
from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import selectinload

from oacs.core.errors import AppError, ConflictError
from oacs.models.alarms import Alarm
from oacs.services.alarms.lines import set_line
from oacs.services.opms.client import OpmsClient
from oacs.services.opms.ingest import fetch_media, ingest
from tests.opms_fake import FakeOpms, archive

pytestmark = pytest.mark.db


async def test_add_then_change(db_session: AsyncSession) -> None:
    line, trains = await set_line(
        db_session, "erl", name="East Rail Line", opms_line_id="erl", trains=["t5"]
    )
    assert (line.opms_line_id, line.data_cutoff, trains) == ("erl", time(1, 0), ["T5"])
    line, trains = await set_line(db_session, "erl", trains=["T6", "T5"], data_cutoff=time(2, 0))
    assert (line.name, line.data_cutoff) == ("East Rail Line", time(2, 0))
    assert trains == ["T5", "T6"]


async def test_refused(db_session: AsyncSession) -> None:
    with pytest.raises(AppError, match="needs a name"):
        await set_line(db_session, "erl", trains=["T5"])
    await set_line(db_session, "erl", name="East Rail Line", opms_line_id="erl")
    with pytest.raises(ConflictError, match="'erl' already has"):
        await set_line(db_session, "ktl", name="Kwun Tong Line", opms_line_id="erl")
    with pytest.raises(AppError, match="cut-off"):
        await set_line(db_session, "erl", data_cutoff=time(0, 30))


async def test_camera_applies_to_files_already_here(
    opms_sessions: async_sessionmaker[AsyncSession],
    opms: FakeOpms,
    opms_client: OpmsClient,
    tmp_path: Path,
) -> None:
    day = date(2026, 12, 15)
    opms.files = archive(
        "552392_left.jpg", "552392_right.jpg", "552392_left.mp4", "552392_right.mp4"
    )
    await ingest(opms_sessions, opms_client, line_code="opmstest", first=day, last=day)

    async def spectrums() -> tuple[dict[str, str], bool]:
        async with opms_sessions() as db:
            alarm = (
                await db.scalars(
                    select(Alarm)
                    .where(Alarm.line_code == "opmstest")
                    .options(selectinload(Alarm.media))
                )
            ).one()
            return {m.camera: m.spectrum for m in alarm.media}, alarm.media_complete

    async def camera(**settings: str) -> None:
        async with opms_sessions() as db:
            await set_line(db, "opmstest", **settings)  # type: ignore[arg-type]
            await db.commit()

    await camera(left_spectrum="infrared")
    await fetch_media(
        opms_sessions, opms_client, tmp_path, line_code="opmstest", first=day, last=day
    )
    assert await spectrums() == ({"left": "infrared", "right": "visible"}, True)
    await camera(left_spectrum="visible", right_spectrum="infrared")
    assert await spectrums() == ({"left": "visible", "right": "infrared"}, True)

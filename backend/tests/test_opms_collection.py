"""Collecting an operating day and comparing the counts."""

from datetime import date
from pathlib import Path

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from oacs.services.opms.client import OpmsClient
from oacs.services.opms.collection import collect_day, count_clips, run_summary
from oacs.services.opms.ingest import fetch_media
from tests.opms_fake import RAW, FakeOpms

pytestmark = pytest.mark.db
DAY = date(2026, 12, 15)
Sessions = async_sessionmaker[AsyncSession]


async def test_the_operating_day_and_its_clips(
    opms_sessions: Sessions, opms: FakeOpms, opms_client: OpmsClient, tmp_path: Path
) -> None:
    opms.records = [
        RAW,
        RAW | {"faultId": 1, "faultTime": "2026-12-15 00:30:00"},  # the day before
        RAW | {"faultId": 2, "faultTime": "2026-12-16 00:30:00"},  # still this day
        RAW | {"faultId": 3, "faultTime": "2026-12-16 09:00:00"},
    ]
    run = await collect_day(
        opms_sessions, opms_client, line_code="opmstest", day=DAY, clip_minimum=800
    )
    assert (run.status, run.opms_count, run.saved_count, run.clip_count) == ("complete", 2, 2, 0)

    await fetch_media(
        opms_sessions, opms_client, tmp_path, line_code="opmstest", first=DAY, last=DAY
    )
    counted = await count_clips(opms_sessions, "opmstest", DAY)
    assert counted is not None and counted.id == run.id and counted.clip_count == 1
    assert "1 clips (minimum 800, BELOW the minimum)" in run_summary(counted)
    assert await count_clips(opms_sessions, "opmstest", date(2026, 12, 1)) is None


async def test_what_could_not_be_saved_is_reported(
    opms_sessions: Sessions, opms: FakeOpms, opms_client: OpmsClient
) -> None:
    opms.records = [RAW, RAW | {"faultId": 2, "carId": "T99"}]
    run = await collect_day(
        opms_sessions, opms_client, line_code="opmstest", day=DAY, clip_minimum=800
    )
    assert (run.status, run.opms_count, run.saved_count) == ("incomplete", 2, 1)
    assert run.problems == [
        "alarm 2: train T99 is not set up on this line",
        "OPMS has 2 alarms for the day, OACS has 1",
    ]


async def test_opms_does_not_answer(
    opms_sessions: Sessions, opms: FakeOpms, opms_client: OpmsClient
) -> None:
    opms.network_errors = 99
    run = await collect_day(
        opms_sessions, opms_client, line_code="opmstest", day=DAY, clip_minimum=800
    )
    assert (run.status, run.problems) == ("failed", ["OPMS query: error 10001"])
    assert run.finished_at is not None

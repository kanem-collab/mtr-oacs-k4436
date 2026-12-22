"""The scheduled OPMS jobs."""

from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path

import pytest
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from oacs.jobs.app import TASK_MODULES, celery_app
from oacs.models.alarms import Line
from oacs.models.opms import CollectionRun
from oacs.services.opms.client import OpmsClient
from oacs.services.opms.daily import collect_due, fetch_due_media
from oacs.settings import Settings
from oacs.tasks import opms as tasks
from tests.opms_fake import FakeOpms

Sessions = async_sessionmaker[AsyncSession]
# 01:30 on 16 December in Hong Kong: the 15th has just ended.
NOW = datetime(2026, 12, 15, 17, 30, tzinfo=UTC)


def settings(media_root: Path = Path("unused")) -> Settings:
    return Settings(
        opms_collect_lines=["opmstest"],
        media_root=media_root,
        opms_min_free_bytes=0,
        _env_file=None,
    )


async def runs(sessions: Sessions) -> list[tuple[date, str]]:
    query = select(CollectionRun).order_by(CollectionRun.started_at)
    async with sessions() as db:
        return [(run.operating_day, run.status) for run in await db.scalars(query)]


@pytest.mark.db
async def test_collects_each_finished_day_once(
    opms_sessions: Sessions, opms: FakeOpms, opms_client: OpmsClient, tmp_path: Path
) -> None:
    assert await collect_due(opms_sessions, opms_client, settings(), now=NOW) == 7
    done = await runs(opms_sessions)
    assert done[0] == (date(2026, 12, 9), "complete") and done[-1] == (DAY, "complete")
    assert await collect_due(opms_sessions, opms_client, settings(), now=NOW) == 0

    await fetch_due_media(opms_sessions, opms_client, settings(tmp_path), seconds=60, now=NOW)
    async with opms_sessions() as db:
        clips = await db.scalar(
            select(CollectionRun.clip_count).where(CollectionRun.operating_day == DAY)
        )
    assert clips == 1


DAY = date(2026, 12, 15)


@pytest.mark.db
async def test_waits_for_the_lines_own_cutoff_and_tries_failures_again(
    opms_sessions: Sessions, opms: FakeOpms, opms_client: OpmsClient
) -> None:
    async with opms_sessions() as db:
        await db.execute(update(Line).where(Line.code == "opmstest").values(data_cutoff=time(2, 0)))
        await db.commit()
    opms.network_errors = 3  # the first day fails
    assert await collect_due(opms_sessions, opms_client, settings(), now=NOW) == 7
    done = await runs(opms_sessions)
    assert done[0] == (date(2026, 12, 8), "failed")
    assert done[-1] == (date(2026, 12, 14), "complete")
    assert await collect_due(opms_sessions, opms_client, settings(), now=NOW) == 1


@pytest.mark.db
async def test_asks_again_the_next_day_about_a_day_without_alarms(
    opms_sessions: Sessions, opms: FakeOpms, opms_client: OpmsClient
) -> None:
    await collect_due(opms_sessions, opms_client, settings(), now=NOW)
    async with opms_sessions() as db:
        await db.execute(update(CollectionRun).values(started_at=NOW))
        await db.execute(
            update(CollectionRun)
            .where(CollectionRun.operating_day == date(2026, 12, 14))
            .values(opms_count=0)
        )
        await db.execute(
            update(CollectionRun)
            .where(CollectionRun.operating_day != date(2026, 12, 14))
            .values(opms_count=5)
        )
        await db.commit()
    soon, next_day = NOW + timedelta(hours=1), NOW + timedelta(hours=23)
    assert await collect_due(opms_sessions, opms_client, settings(), now=soon) == 0
    # The 14th again; the 16th has not ended yet.
    assert await collect_due(opms_sessions, opms_client, settings(), now=next_day) == 1
    assert (await runs(opms_sessions))[-1][0] == date(2026, 12, 14)


@pytest.mark.db
async def test_downloads_no_files_when_the_disk_is_nearly_full(
    opms_sessions: Sessions, opms: FakeOpms, opms_client: OpmsClient, tmp_path: Path
) -> None:
    await collect_due(opms_sessions, opms_client, settings(), now=NOW)
    full = settings(tmp_path).model_copy(update={"opms_min_free_bytes": 10**18})
    await fetch_due_media(opms_sessions, opms_client, full, seconds=60, now=NOW)
    assert not (tmp_path / "opms").exists()


def test_jobs_are_scheduled_but_off(monkeypatch: pytest.MonkeyPatch, opms: FakeOpms) -> None:
    celery_app.loader.import_default_modules()
    assert "oacs.tasks.opms" in TASK_MODULES
    scheduled = {entry["task"] for entry in celery_app.conf.beat_schedule.values()}
    assert {"opms.collect_due", "opms.fetch_media"} <= scheduled & set(celery_app.tasks)
    monkeypatch.setattr(tasks, "get_settings", lambda: Settings(_env_file=None))
    tasks.collect_due_task()
    tasks.fetch_media_task()
    assert opms.calls == []

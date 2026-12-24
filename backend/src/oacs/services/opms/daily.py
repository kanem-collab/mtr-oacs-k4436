"""What the scheduled jobs do: collect each finished operating day, then fetch its files.

Both look back a week, so a day missed while the system or OPMS was down is caught up. Both can
be run at any time: a day that is complete, or a file we have, is not fetched again. A day OPMS
had no alarms for is asked about again once a day, in case OPMS was late.
"""

import logging
from datetime import UTC, date, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from oacs.core.db import session_scope
from oacs.models.alarms import Line
from oacs.models.opms import CollectionRun
from oacs.services.alarms.operating_day import operating_day
from oacs.services.opms.client import OpmsClient
from oacs.services.opms.collection import collect_day, count_clips, latest_run, run_summary
from oacs.services.opms.ingest import fetch_media
from oacs.settings import Settings

logger = logging.getLogger(__name__)

LOOK_BACK_DAYS = 7
# A little under a day, so that the hourly job does not drift later each time.
EMPTY_DAY_RETRY = timedelta(hours=23)


async def collect_due(
    sessions: async_sessionmaker[AsyncSession],
    client: OpmsClient,
    settings: Settings,
    *,
    now: datetime | None = None,
) -> int:
    """Collect every finished day without a complete run, oldest first. Returns how many."""
    collected = 0
    now = now or datetime.now(UTC)
    for code in settings.opms_collect_lines:
        for day in await _finished_days(sessions, code, now):
            async with session_scope(sessions) as db:
                run = await latest_run(db, code, day)
            if run is not None and _is_done(run, now):
                continue
            await collect_day(
                sessions,
                client,
                line_code=code,
                day=day,
                clip_minimum=settings.opms_daily_clip_minimum,
            )
            collected += 1
    return collected


async def fetch_due_media(
    sessions: async_sessionmaker[AsyncSession],
    client: OpmsClient,
    settings: Settings,
    *,
    seconds: float,
    now: datetime | None = None,
) -> None:
    """Fetch missing files of the last days for ``seconds``, shared between the lines."""
    codes = settings.opms_collect_lines
    for code in codes:
        days = await _finished_days(sessions, code, now or datetime.now(UTC))
        if not days:
            continue
        result = await fetch_media(
            sessions,
            client,
            settings.media_root,
            line_code=code,
            first=days[0],
            last=days[-1],
            seconds=seconds / len(codes),
            min_free_bytes=settings.opms_min_free_bytes,
            workers=settings.opms_download_workers,
        )
        logger.info("OPMS %s: %s", code, result.summary())
        for day in days:
            run = await count_clips(sessions, code, day)
            if run is not None:
                logger.info("OPMS collection: %s", run_summary(run))


def _is_done(run: CollectionRun, now: datetime) -> bool:
    if run.status != "complete":
        return False
    return bool(run.opms_count) or now - run.started_at < EMPTY_DAY_RETRY


async def _finished_days(
    sessions: async_sessionmaker[AsyncSession], code: str, now: datetime
) -> list[date]:
    async with session_scope(sessions) as db:
        line = await db.get(Line, code)
    if line is None:
        logger.error("OACS_OPMS_COLLECT_LINES names a line that is not set up: %s", code)
        return []
    today = operating_day(now, line.data_cutoff)
    return [today - timedelta(days=n) for n in range(LOOK_BACK_DAYS, 0, -1)]

"""Collecting one operating day, and checking the result against OPMS [PS §4.5.9.1].

Each attempt is a row in ``collection_runs``. Collecting a day again is safe.
"""

import logging
import uuid
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from oacs.core.db import session_scope
from oacs.core.errors import NotFoundError
from oacs.models.alarms import Alarm, Line, MediaFile
from oacs.models.opms import CollectionRun
from oacs.services.opms.client import OpmsClient, OpmsError
from oacs.services.opms.ingest import SOURCE, ingest

logger = logging.getLogger(__name__)

MAX_PROBLEMS = 50


async def collect_day(
    sessions: async_sessionmaker[AsyncSession],
    client: OpmsClient,
    *,
    line_code: str,
    day: date,
    clip_minimum: int,
) -> CollectionRun:
    """Save the records of this operating day and compare the counts. Files come later, with
    ``fetch_media``."""
    async with session_scope(sessions) as db:
        if await db.get(Line, line_code) is None:
            raise NotFoundError(f"No line {line_code!r}")
        run = CollectionRun(line_code=line_code, operating_day=day, clip_minimum=clip_minimum)
        db.add(run)
        await db.flush()
        run_id = run.id
    try:
        # OPMS goes by calendar day; the operating day runs into the next one.
        result = await ingest(
            sessions,
            client,
            line_code=line_code,
            first=day,
            last=day + timedelta(days=1),
            operating_day=day,
        )
    except Exception as error:
        known = isinstance(error, OpmsError | NotFoundError)
        problem = error.message if known else f"unexpected {type(error).__name__}"  # type: ignore[attr-defined]
        run = await _finish(sessions, run_id, "failed", [problem])
        logger.error("OPMS collection of %s %s failed: %s", line_code, day, problem)
        if not known:
            raise
        return run

    problems = list(result.failed)
    if result.received != result.found:
        problems.append(f"OPMS announced {result.found} alarms but sent {result.received}")
    async with session_scope(sessions) as db:
        saved = await db.scalar(
            select(func.count())
            .select_from(Alarm)
            .where(
                Alarm.source == SOURCE,
                Alarm.line_code == line_code,
                Alarm.operating_day == day,
            )
        )
    if saved != result.expected:
        problems.append(f"OPMS has {result.expected} alarms for the day, OACS has {saved}")
    run = await _finish(
        sessions,
        run_id,
        "incomplete" if problems else "complete",
        problems,
        opms_count=result.expected,
        saved_count=saved,
    )
    level = logging.WARNING if problems else logging.INFO
    logger.log(level, "OPMS collection: %s", run_summary(run))
    return run


async def count_clips(
    sessions: async_sessionmaker[AsyncSession], line_code: str, day: date
) -> CollectionRun | None:
    """Bring the clip count of the day's latest run up to date. None if it was never run."""
    async with session_scope(sessions) as db:
        run = await latest_run(db, line_code, day)
        if run is None:
            return None
        run.clip_count = await _clips(db, line_code, day)
        return run


async def latest_run(db: AsyncSession, line_code: str, day: date) -> CollectionRun | None:
    run: CollectionRun | None = await db.scalar(
        select(CollectionRun)
        .where(CollectionRun.line_code == line_code, CollectionRun.operating_day == day)
        .order_by(CollectionRun.started_at.desc())
        .limit(1)
    )
    return run


def run_summary(run: CollectionRun) -> str:
    text = f"{run.line_code} {run.operating_day}: {run.status}"
    if run.opms_count is not None:
        text += f", {run.saved_count} of {run.opms_count} alarms"
    if run.clip_count is not None:
        short = "" if run.clip_count >= run.clip_minimum else ", BELOW the minimum"
        text += f", {run.clip_count} clips (minimum {run.clip_minimum}{short})"
    return text + "".join(f"\n  {problem}" for problem in run.problems)


async def _clips(db: AsyncSession, line_code: str, day: date) -> int:
    count = await db.scalar(
        select(func.count())
        .select_from(MediaFile)
        .join(Alarm, Alarm.id == MediaFile.alarm_id)
        .where(
            Alarm.source == SOURCE,
            Alarm.line_code == line_code,
            Alarm.operating_day == day,
            MediaFile.kind == "video",
            MediaFile.variant == "original",
        )
    )
    return count or 0


async def _finish(
    sessions: async_sessionmaker[AsyncSession],
    run_id: uuid.UUID,
    status: str,
    problems: list[str],
    **counts: int | None,
) -> CollectionRun:
    async with session_scope(sessions) as db:
        run = await db.scalar(
            update(CollectionRun)
            .where(CollectionRun.id == run_id)
            .values(
                status=status,
                finished_at=datetime.now(UTC),
                problems=problems[:MAX_PROBLEMS],
                **counts,
            )
            .returning(CollectionRun)
        )
        assert run is not None
        run.clip_count = await _clips(db, run.line_code, run.operating_day)
        return run

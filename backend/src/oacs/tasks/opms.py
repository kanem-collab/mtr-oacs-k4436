"""OPMS background jobs. They do nothing until OACS_OPMS_COLLECT_LINES names a line."""

import asyncio
import logging

from oacs.jobs.app import celery_app
from oacs.jobs.db import job_lock, job_sessions
from oacs.services.opms.client import OpmsClient
from oacs.services.opms.daily import collect_due, fetch_due_media
from oacs.settings import get_settings

logger = logging.getLogger(__name__)

# Well inside the 30 minute limit for a job: a download under way still has to finish.
MEDIA_SECONDS = 20 * 60


@celery_app.task(name="opms.collect_due")
def collect_due_task() -> None:
    """Save the records of finished days that are not complete yet. Idempotent."""
    asyncio.run(_collect_due())


@celery_app.task(name="opms.fetch_media")
def fetch_media_task() -> None:
    """Fetch files for a while; the next run goes on. Idempotent."""
    asyncio.run(_fetch_media())


async def _collect_due() -> None:
    settings = get_settings()
    if not settings.opms_collect_lines:
        return
    async with job_lock("opms.collect_due") as ours:
        if ours:
            await collect_due(job_sessions(), OpmsClient(settings), settings)
        else:
            logger.info("OPMS collection is already running")


async def _fetch_media() -> None:
    settings = get_settings()
    if not settings.opms_collect_lines:
        return
    async with job_lock("opms.fetch_media") as ours:
        if ours:
            await fetch_due_media(
                job_sessions(), OpmsClient(settings), settings, seconds=MEDIA_SECONDS
            )
        else:
            logger.info("OPMS media download is already running")

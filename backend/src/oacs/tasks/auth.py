"""Auth background jobs."""

import asyncio
import logging

from oacs.jobs.app import celery_app
from oacs.jobs.db import job_session
from oacs.services.auth.housekeeping import purge_expired
from oacs.settings import get_settings

logger = logging.getLogger(__name__)


@celery_app.task(name="auth.purge_expired", autoretry_for=(OSError,), retry_backoff=True)
def purge_expired_task() -> None:
    """Delete ended sessions and sign-in log rows past retention. Idempotent."""
    asyncio.run(_purge_expired())


async def _purge_expired() -> None:
    async with job_session() as session:
        result = await purge_expired(session, get_settings())
    logger.info(
        "auth housekeeping: deleted %d sessions, %d sign-in log rows",
        result.sessions,
        result.auth_events,
    )

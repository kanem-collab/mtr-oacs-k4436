"""Example job showing the pattern. Remove once real jobs exist."""

import asyncio
import logging

from oacs.core.events import Event, publish
from oacs.jobs.app import celery_app
from oacs.jobs.db import job_session

logger = logging.getLogger(__name__)


@celery_app.task(
    name="examples.echo",
    autoretry_for=(OSError,),
    retry_backoff=True,
    max_retries=3,
)
def echo(message: str) -> None:
    """Publish ``message`` to every connected WebSocket client."""
    logger.info("echo: %s", message)
    asyncio.run(_echo(message))


async def _echo(message: str) -> None:
    async with job_session() as session:
        await publish(session, Event(type="examples.echo", data={"message": message}))

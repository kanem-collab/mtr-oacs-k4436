"""The Celery app shared by the API (to queue jobs), workers (to run them) and beat (schedules).

celery -A oacs.jobs.app worker --loglevel=INFO
celery -A oacs.jobs.app beat --loglevel=INFO      # exactly one instance
"""

import asyncio
from typing import Any

from celery import Celery, Task
from celery.schedules import crontab
from celery.signals import setup_logging

from oacs.core.logging import configure_logging
from oacs.settings import get_settings

# Every module that defines jobs. Workers import these to find the jobs.
TASK_MODULES = [
    "oacs.jobs.examples",
    "oacs.tasks.auth",
    "oacs.tasks.opms",
]

_settings = get_settings()
_redis_url = _settings.redis_url.get_secret_value()

celery_app = Celery("oacs", broker=_redis_url, backend=_redis_url, include=TASK_MODULES)
celery_app.conf.update(
    # JSON only: never unpickle data from the broker.
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="Asia/Hong_Kong",
    enable_utc=True,
    # A job is acknowledged only after it finishes, so a crashed worker's job runs again.
    # Jobs must therefore be idempotent.
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    # Most jobs record their outcome in the database; opt in per task with ignore_result=False.
    task_ignore_result=True,
    result_expires=24 * 3600,
    task_soft_time_limit=30 * 60,
    task_time_limit=35 * 60,
    broker_connection_retry_on_startup=True,
    # Must exceed the longest job, or Redis re-delivers it while it is still running.
    broker_transport_options={"visibility_timeout": 2 * 3600},
    worker_hijack_root_logger=False,
)

# Recurring jobs, run by `celery beat`.
celery_app.conf.beat_schedule = {
    # Ended sessions and sign-in log rows past retention. Quiet hours, Hong Kong time.
    "auth-purge-expired": {
        "task": "auth.purge_expired",
        "schedule": crontab(hour=3, minute=15),
    },
    # Hourly, because each line has its own cut-off and a failed day is tried again. Does
    # nothing when every finished day is complete.
    "opms-collect-due": {
        "task": "opms.collect_due",
        "schedule": crontab(minute=5),
    },
    # Files take minutes each, so they are fetched a while at a time.
    "opms-fetch-media": {
        "task": "opms.fetch_media",
        "schedule": crontab(minute="10,40"),
    },
}


@setup_logging.connect
def _configure_worker_logging(**_: Any) -> None:
    """Workers and beat log in the same format as the API."""
    configure_logging(_settings.log_level, json_output=_settings.log_json)


async def enqueue(task: Task[..., Any], /, *args: Any, **kwargs: Any) -> str:
    """Queue a job from async code without blocking the event loop. Returns the job ID."""
    result = await asyncio.to_thread(task.apply_async, args=args, kwargs=kwargs)
    return str(result.id)

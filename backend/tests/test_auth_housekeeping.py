"""Nightly auth housekeeping: what is deleted, what is kept, and the job wiring."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from oacs.jobs.app import TASK_MODULES, celery_app
from oacs.models.auth import AuthEvent, Session, User
from oacs.services.auth.housekeeping import purge_expired
from oacs.services.auth.sessions import create_session, revoke_session
from oacs.services.auth.users import create_user
from oacs.settings import Settings

NOW = datetime.now(UTC)


@pytest.fixture
def settings() -> Settings:
    return Settings(_env_file=None)  # session_retention_days = 30


@pytest.fixture
async def user(db_session: AsyncSession) -> User:
    return await create_user(
        db_session, username="hk1", display_name="Housekeeping", password="correct horse battery"
    )


async def session_ids(db: AsyncSession, user: User) -> set[object]:
    return set((await db.scalars(select(Session.id).where(Session.user_id == user.id))).all())


@pytest.mark.db
async def test_purges_sessions_ended_past_retention(
    db_session: AsyncSession, user: User, settings: Settings
) -> None:
    expired_long_ago, _ = await create_session(
        db_session, user, settings, now=NOW - timedelta(days=40)
    )
    revoked_long_ago, _ = await create_session(
        db_session, user, settings, now=NOW - timedelta(days=31, minutes=30)
    )
    await revoke_session(
        db_session, revoked_long_ago, "logout", now=NOW - timedelta(days=31, minutes=10)
    )
    expired_recently, _ = await create_session(
        db_session, user, settings, now=NOW - timedelta(days=29)
    )
    live, _ = await create_session(db_session, user, settings, now=NOW)

    result = await purge_expired(db_session, settings, now=NOW)

    assert result.sessions == 2
    assert await session_ids(db_session, user) == {expired_recently.id, live.id}
    assert expired_long_ago.id not in await session_ids(db_session, user)


@pytest.mark.db
async def test_purges_sign_in_log_only_past_180_days(db_session: AsyncSession) -> None:
    for days in (181, 179, 0):
        await db_session.execute(
            text(
                "INSERT INTO auth_events (occurred_at, event_type, username_attempted) "
                "VALUES (now() - make_interval(days => :days), 'login_failed', 'hk-probe')"
            ),
            {"days": days},
        )

    result = await purge_expired(db_session, Settings(_env_file=None))

    assert result.auth_events >= 1  # other tests' rows are all recent
    left = (
        await db_session.scalars(
            select(AuthEvent.occurred_at).where(AuthEvent.username_attempted == "hk-probe")
        )
    ).all()
    assert len(left) == 2  # the trigger would have refused deleting these anyway


@pytest.mark.db
async def test_purge_is_idempotent(db_session: AsyncSession, settings: Settings) -> None:
    await purge_expired(db_session, settings)
    again = await purge_expired(db_session, settings)
    assert again.sessions == again.auth_events == 0


def test_job_is_registered_and_scheduled() -> None:
    celery_app.loader.import_default_modules()
    assert "oacs.tasks.auth" in TASK_MODULES
    assert "auth.purge_expired" in celery_app.tasks
    schedule = celery_app.conf.beat_schedule["auth-purge-expired"]
    assert schedule["task"] == "auth.purge_expired"

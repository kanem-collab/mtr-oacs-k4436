"""Sign-in sessions: creation, the per-request check, time-outs and revocation."""

import hashlib
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from oacs.core.db import session_scope
from oacs.core.errors import AppError
from oacs.models.auth import AuthEvent, Session, User
from oacs.services.auth.client import ClientInfo
from oacs.services.auth.errors import NotAuthenticatedError
from oacs.services.auth.sessions import (
    authenticate_token,
    create_session,
    ends_at,
    revoke_session,
    revoke_user_sessions,
)
from oacs.services.auth.users import create_user
from oacs.settings import Settings

T0 = datetime(2026, 12, 17, 9, 0, tzinfo=UTC)


@pytest.fixture
def settings() -> Settings:
    return Settings(_env_file=None)


@pytest.fixture
async def user(db_session: AsyncSession) -> User:
    return await create_user(
        db_session, username="op1", display_name="Operator", password="correct horse battery"
    )


async def events(db: AsyncSession, user: User) -> list[tuple[str, str | None]]:
    rows = await db.execute(
        select(AuthEvent.event_type, AuthEvent.reason).where(AuthEvent.user_id == user.id)
    )
    return [tuple(r) for r in rows]  # type: ignore[misc]


@pytest.mark.db
async def test_create_stores_only_the_token_hash(
    db_session: AsyncSession, user: User, settings: Settings
) -> None:
    client = ClientInfo.from_values("10.0.0.7", "Firefox")
    session, token = await create_session(db_session, user, settings, client=client, now=T0)

    assert session.token_hash == hashlib.sha256(token.encode()).digest()
    assert token.encode() not in session.token_hash
    assert session.expires_at == T0 + timedelta(minutes=60)
    assert str(session.ip) == "10.0.0.7"
    assert ends_at(session, settings) == T0 + timedelta(minutes=30)


@pytest.mark.db
async def test_valid_token_returns_user(
    db_session: AsyncSession, user: User, settings: Settings
) -> None:
    _, token = await create_session(db_session, user, settings, now=T0)
    context = await authenticate_token(db_session, token, settings, now=T0 + timedelta(minutes=5))
    assert context.user.id == user.id


@pytest.mark.db
async def test_last_seen_is_written_at_most_once_a_minute(
    db_session: AsyncSession, user: User, settings: Settings
) -> None:
    session, token = await create_session(db_session, user, settings, now=T0)
    await authenticate_token(db_session, token, settings, now=T0 + timedelta(seconds=30))
    assert session.last_seen_at == T0
    await authenticate_token(db_session, token, settings, now=T0 + timedelta(seconds=90))
    assert session.last_seen_at == T0 + timedelta(seconds=90)


@pytest.mark.db
async def test_activity_keeps_session_past_idle_limit(
    db_session: AsyncSession, user: User, settings: Settings
) -> None:
    _, token = await create_session(db_session, user, settings, now=T0)
    for minute in (20, 40, 55):  # never 30 minutes apart
        await authenticate_token(db_session, token, settings, now=T0 + timedelta(minutes=minute))


@pytest.mark.parametrize("token", [None, "", "no-such-token"])
@pytest.mark.db
async def test_missing_or_unknown_token(
    db_session: AsyncSession, settings: Settings, token: str | None
) -> None:
    with pytest.raises(NotAuthenticatedError):
        await authenticate_token(db_session, token, settings)


@pytest.mark.db
async def test_idle_timeout_revokes_and_logs(
    db_session: AsyncSession, user: User, settings: Settings
) -> None:
    session, token = await create_session(db_session, user, settings, now=T0)
    with pytest.raises(NotAuthenticatedError) as caught:
        await authenticate_token(db_session, token, settings, now=T0 + timedelta(minutes=30))

    assert caught.value.code == "session_expired"
    assert session.revoked_reason == "idle_timeout"
    assert await events(db_session, user) == [("session_expired", "idle_timeout")]
    # Once revoked it stays dead, whatever the clock says.
    with pytest.raises(NotAuthenticatedError):
        await authenticate_token(db_session, token, settings, now=T0 + timedelta(minutes=1))


@pytest.mark.db
async def test_max_age_ends_an_active_session(
    db_session: AsyncSession, user: User, settings: Settings
) -> None:
    session, token = await create_session(db_session, user, settings, now=T0)
    for minute in (20, 40):
        await authenticate_token(db_session, token, settings, now=T0 + timedelta(minutes=minute))
    with pytest.raises(NotAuthenticatedError):
        await authenticate_token(db_session, token, settings, now=T0 + timedelta(minutes=60))
    assert session.revoked_reason == "max_age"
    assert await events(db_session, user) == [("session_expired", "max_age")]


@pytest.mark.db
async def test_revoked_session_is_rejected(
    db_session: AsyncSession, user: User, settings: Settings
) -> None:
    session, token = await create_session(db_session, user, settings, now=T0)
    await revoke_session(db_session, session, "logout", now=T0)
    with pytest.raises(NotAuthenticatedError):
        await authenticate_token(db_session, token, settings, now=T0)


@pytest.mark.db
async def test_disabled_user_loses_session(
    db_session: AsyncSession, user: User, settings: Settings
) -> None:
    session, token = await create_session(db_session, user, settings, now=T0)
    user.is_active = False
    await db_session.flush()
    with pytest.raises(NotAuthenticatedError):
        await authenticate_token(db_session, token, settings, now=T0)
    assert session.revoked_reason == "user_disabled"


@pytest.mark.db
async def test_revoke_user_sessions(
    db_session: AsyncSession, user: User, settings: Settings
) -> None:
    for _ in range(3):
        await create_session(db_session, user, settings, now=T0)
    assert await revoke_user_sessions(db_session, user.id, "password_changed", now=T0) == 3
    live = await db_session.scalar(
        select(Session.id).where(Session.user_id == user.id, Session.revoked_at.is_(None))
    )
    assert live is None


# ---------------------------------------------------------------- core: AppError.commit


class _CommittingError(AppError):
    commit = True


@pytest.mark.parametrize(
    ("error", "committed"), [(_CommittingError("x"), True), (AppError("x"), False)]
)
async def test_session_scope_commits_only_flagged_errors(error: AppError, committed: bool) -> None:
    session = MagicMock(commit=AsyncMock(), rollback=AsyncMock())
    factory = MagicMock(return_value=MagicMock(__aenter__=AsyncMock(return_value=session)))
    factory.return_value.__aexit__ = AsyncMock(return_value=False)

    scope = session_scope(factory)
    await anext(scope)
    with pytest.raises(type(error)):
        await scope.athrow(error)

    assert session.commit.await_count == (1 if committed else 0)
    assert session.rollback.await_count == (0 if committed else 1)

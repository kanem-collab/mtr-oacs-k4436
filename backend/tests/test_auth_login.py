"""Sign-in: passwords, lockout, disabled accounts, the sign-in log, and sign-out."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from oacs.models.auth import AuthEvent, User
from oacs.services.auth.errors import (
    AccountDisabledError,
    AccountLockedError,
    InvalidCredentialsError,
)
from oacs.services.auth.login import sign_in, sign_out
from oacs.services.auth.sessions import AuthContext, authenticate_token
from oacs.services.auth.users import create_user
from oacs.settings import Settings

pytestmark = pytest.mark.db

PASSWORD = "correct horse battery"
T0 = datetime(2026, 12, 17, 9, 0, tzinfo=UTC)


@pytest.fixture
def settings() -> Settings:
    return Settings(_env_file=None)


@pytest.fixture
async def user(db_session: AsyncSession) -> User:
    return await create_user(db_session, username="op1", display_name="Operator", password=PASSWORD)


async def log(db: AsyncSession) -> list[tuple[str, str | None]]:
    """This test's sign-in log: other tests commit to the same table."""
    rows = await db.execute(
        select(AuthEvent.event_type, AuthEvent.reason)
        .outerjoin(User, AuthEvent.user_id == User.id)
        .where(or_(User.username == "op1", AuthEvent.username_attempted.in_(["op1", "nobody"])))
        .order_by(AuthEvent.id)
    )
    return [(r.event_type, r.reason) for r in rows]


async def fail(db: AsyncSession, settings: Settings, times: int, now: datetime = T0) -> None:
    for _ in range(times):
        with pytest.raises(InvalidCredentialsError):
            await sign_in(db, "op1", "wrong password!", settings, now=now)


async def test_sign_in_succeeds(db_session: AsyncSession, user: User, settings: Settings) -> None:
    result = await sign_in(db_session, " OP1 ", PASSWORD, settings, now=T0)

    assert result.user.id == user.id
    assert user.last_login_at == T0
    context = await authenticate_token(db_session, result.token, settings, now=T0)
    assert context.session.id == result.session.id
    assert await log(db_session) == [("login_succeeded", None)]


async def test_unknown_user_and_wrong_password_look_the_same(
    db_session: AsyncSession, user: User, settings: Settings
) -> None:
    with pytest.raises(InvalidCredentialsError) as unknown:
        await sign_in(db_session, "nobody", PASSWORD, settings)
    with pytest.raises(InvalidCredentialsError) as wrong:
        await sign_in(db_session, "op1", "wrong password!", settings)

    assert unknown.value.message == wrong.value.message
    assert unknown.value.status_code == wrong.value.status_code == 401
    assert await log(db_session) == [
        ("login_failed", "unknown_user"),
        ("login_failed", "bad_password"),
    ]
    unknown_row = await db_session.scalar(
        select(AuthEvent).where(AuthEvent.reason == "unknown_user")
    )
    assert unknown_row is not None
    assert unknown_row.username_attempted == "nobody"
    assert unknown_row.user_id is None


async def test_failures_lock_the_account(
    db_session: AsyncSession, user: User, settings: Settings
) -> None:
    await fail(db_session, settings, 4)
    assert user.failed_login_count == 4
    assert user.locked_until is None

    await fail(db_session, settings, 1)
    assert user.locked_until == T0 + timedelta(minutes=15)
    assert user.failed_login_count == 0
    assert (await log(db_session))[-1] == ("account_locked", None)


async def test_locked_account_tells_only_the_right_password(
    db_session: AsyncSession, user: User, settings: Settings
) -> None:
    await fail(db_session, settings, 5)
    later = T0 + timedelta(minutes=10)

    with pytest.raises(InvalidCredentialsError):
        await sign_in(db_session, "op1", "wrong password!", settings, now=later)
    with pytest.raises(AccountLockedError) as caught:
        await sign_in(db_session, "op1", PASSWORD, settings, now=later)
    assert caught.value.status_code == 423
    assert "5 minutes" in caught.value.message
    assert (await log(db_session))[-1] == ("login_failed", "locked")


async def test_lock_expires(db_session: AsyncSession, user: User, settings: Settings) -> None:
    await fail(db_session, settings, 5)
    result = await sign_in(db_session, "op1", PASSWORD, settings, now=T0 + timedelta(minutes=15))
    assert result.user.locked_until is None


async def test_success_resets_failure_count(
    db_session: AsyncSession, user: User, settings: Settings
) -> None:
    await fail(db_session, settings, 4)
    await sign_in(db_session, "op1", PASSWORD, settings, now=T0)
    assert user.failed_login_count == 0
    await fail(db_session, settings, 4)
    assert user.locked_until is None


async def test_disabled_account(db_session: AsyncSession, user: User, settings: Settings) -> None:
    user.is_active = False
    await db_session.flush()

    with pytest.raises(InvalidCredentialsError):
        await sign_in(db_session, "op1", "wrong password!", settings)
    with pytest.raises(AccountDisabledError):
        await sign_in(db_session, "op1", PASSWORD, settings)
    assert (await log(db_session))[-1] == ("login_failed", "inactive")


async def test_deleted_account_is_unknown(
    db_session: AsyncSession, user: User, settings: Settings
) -> None:
    user.is_active = False
    user.deleted_at = datetime.now(UTC)  # not T0: must not be before created_at
    await db_session.flush()
    with pytest.raises(InvalidCredentialsError):
        await sign_in(db_session, "op1", PASSWORD, settings)
    assert (await log(db_session))[-1] == ("login_failed", "unknown_user")


async def test_sign_out_ends_the_session(
    db_session: AsyncSession, user: User, settings: Settings
) -> None:
    result = await sign_in(db_session, "op1", PASSWORD, settings, now=T0)
    await sign_out(db_session, AuthContext(user=result.user, session=result.session), now=T0)

    assert result.session.revoked_reason == "logout"
    assert (await log(db_session))[-1] == ("logout", None)
    with pytest.raises(Exception, match="Sign in"):
        await authenticate_token(db_session, result.token, settings, now=T0)

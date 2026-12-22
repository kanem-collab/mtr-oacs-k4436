"""Sign-in and sign-out.

Every attempt is written to the sign-in log. The errors raised here commit the transaction, so
a failed attempt still counts towards the lockout and is still logged.

What a caller learns is limited on purpose:

- An unknown username and a wrong password give the same error, in about the same time.
- "Locked" and "disabled" are only reported to someone who gave the right password.
"""

import math
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from oacs.models.auth import Session, User
from oacs.services.auth.client import ClientInfo
from oacs.services.auth.errors import (
    AccountDisabledError,
    AccountLockedError,
    InvalidCredentialsError,
)
from oacs.services.auth.events import record_event
from oacs.services.auth.passwords import hash_password, needs_rehash, verify_password
from oacs.services.auth.sessions import AuthContext, create_session, revoke_session
from oacs.settings import Settings


@dataclass(frozen=True, slots=True)
class SignInResult:
    user: User
    session: Session
    token: str


def check_not_locked(user: User, now: datetime) -> None:
    if user.locked_until is not None and user.locked_until > now:
        raise AccountLockedError(math.ceil((user.locked_until - now).total_seconds() / 60))


async def count_failed_password(
    db: AsyncSession, user: User, settings: Settings, *, client: ClientInfo, now: datetime
) -> None:
    """Log a wrong password, and lock the account if there have been too many in a row. The
    caller must hold the user's row lock."""
    user.failed_login_count += 1
    await record_event(db, "login_failed", client=client, user_id=user.id, reason="bad_password")
    if user.failed_login_count >= settings.login_max_failed_attempts:
        # Start the count again, so one more miss after the lockout does not relock.
        user.failed_login_count = 0
        user.locked_until = now + settings.login_lockout
        await record_event(db, "account_locked", client=client, user_id=user.id)


async def sign_in(
    db: AsyncSession,
    username: str,
    password: str,
    settings: Settings,
    *,
    client: ClientInfo | None = None,
    now: datetime | None = None,
) -> SignInResult:
    now = now or datetime.now(UTC)
    client = client or ClientInfo()
    username = username.strip()

    # Lock the row so concurrent attempts count failures one at a time.
    user = await db.scalar(
        select(User)
        .where(func.lower(User.username) == username.lower(), User.deleted_at.is_(None))
        .with_for_update()
    )

    if user is None:
        await verify_password(None, password)  # same time as a real check
        await record_event(
            db, "login_failed", client=client, username_attempted=username, reason="unknown_user"
        )
        raise InvalidCredentialsError()

    password_ok = await verify_password(user.password_hash, password)

    if user.locked_until is not None and user.locked_until > now:
        await record_event(db, "login_failed", client=client, user_id=user.id, reason="locked")
        if password_ok:
            check_not_locked(user, now)
        raise InvalidCredentialsError()

    if not user.is_active:
        await record_event(db, "login_failed", client=client, user_id=user.id, reason="inactive")
        if password_ok:
            raise AccountDisabledError()
        raise InvalidCredentialsError()

    if not password_ok:
        await count_failed_password(db, user, settings, client=client, now=now)
        raise InvalidCredentialsError()

    user.failed_login_count = 0
    user.locked_until = None
    user.last_login_at = now
    if needs_rehash(user.password_hash):
        user.password_hash = await hash_password(password)
    session, token = await create_session(db, user, settings, client=client, now=now)
    await record_event(db, "login_succeeded", client=client, user_id=user.id, session_id=session.id)
    return SignInResult(user=user, session=session, token=token)


async def sign_out(
    db: AsyncSession,
    context: AuthContext,
    *,
    client: ClientInfo | None = None,
    now: datetime | None = None,
) -> None:
    await revoke_session(db, context.session, "logout", now=now)
    await record_event(
        db, "logout", client=client, user_id=context.user.id, session_id=context.session.id
    )

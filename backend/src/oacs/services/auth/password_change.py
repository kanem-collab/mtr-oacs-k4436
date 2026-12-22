"""Changing your own password."""

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from oacs.models.auth import User
from oacs.services.auth.client import ClientInfo
from oacs.services.auth.errors import WrongPasswordError
from oacs.services.auth.events import record_event
from oacs.services.auth.login import check_not_locked, count_failed_password
from oacs.services.auth.passwords import (
    WeakPasswordError,
    check_password_policy,
    hash_password,
    verify_password,
)
from oacs.services.auth.sessions import AuthContext, revoke_user_sessions
from oacs.settings import Settings


async def change_password(
    db: AsyncSession,
    context: AuthContext,
    current: str,
    new: str,
    settings: Settings,
    *,
    client: ClientInfo | None = None,
    now: datetime | None = None,
) -> None:
    """Replace the signed-in user's password, and end their sessions everywhere else.

    A wrong current password counts towards the lockout like a failed sign-in, so an unattended
    browser cannot be used to guess it.
    """
    now = now or datetime.now(UTC)
    client = client or ClientInfo()
    # Lock the row so concurrent attempts count failures one at a time.
    user = (
        await db.scalars(
            select(User)
            .where(User.id == context.user.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    ).one()
    check_not_locked(user, now)
    if not await verify_password(user.password_hash, current):
        await count_failed_password(db, user, settings, client=client, now=now)
        raise WrongPasswordError()
    check_password_policy(new)
    if new == current:
        raise WeakPasswordError("Choose a password different from the current one")

    user.password_hash = await hash_password(new)
    user.password_changed_at = now
    user.must_change_password = False
    user.failed_login_count = 0
    await db.flush()
    await revoke_user_sessions(db, user.id, "password_changed", keep=context.session.id, now=now)
    await record_event(
        db, "password_changed", client=client, user_id=user.id, session_id=context.session.id
    )

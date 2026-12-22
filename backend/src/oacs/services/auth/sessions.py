"""Sign-in sessions: create, check on every request, and revoke.

The client holds a random token in a cookie. The database stores only its SHA-256 digest, so a
copy of the database does not contain working sessions. A session ends at whichever comes
first [PS §5.2.1, §5.3.4]:

- the idle time-out, counted from ``last_seen_at``;
- the maximum age, fixed in ``expires_at`` when the session is created;
- sign-out, or revocation because the account was disabled or its password changed.
"""

import hashlib
import logging
import secrets
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from oacs.models.auth import Session, User
from oacs.services.auth.client import ClientInfo
from oacs.services.auth.errors import (
    NotAuthenticatedError,
    PasswordChangeRequiredError,
    PermissionDeniedError,
)
from oacs.services.auth.events import record_event
from oacs.services.auth.permissions import Permission
from oacs.services.auth.roles import load_access
from oacs.settings import Settings

logger = logging.getLogger(__name__)

# 32 random bytes: far beyond guessing, and short enough for a cookie.
TOKEN_BYTES = 32


@dataclass(frozen=True, slots=True)
class AuthContext:
    """The signed-in user, their session and what they may do, for the rest of the request."""

    user: User
    session: Session
    # Role code to name. Without roles a user can do nothing but see their own account.
    roles: dict[str, str] = field(default_factory=dict)
    permissions: frozenset[str] = frozenset()

    @classmethod
    async def load(cls, db: AsyncSession, user: User, session: Session) -> "AuthContext":
        access = await load_access(db, user.id)
        return cls(user=user, session=session, roles=access.roles, permissions=access.permissions)

    @property
    def must_change_password(self) -> bool:
        """Whether the user has to replace a temporary password before doing anything else.
        Not after single sign-on, where they did not use it."""
        return self.user.must_change_password and self.session.auth_method != "sso"

    def allows(self, permission: str | None) -> bool:
        return not self.must_change_password and permission in self.permissions

    def require(self, *permissions: Permission) -> None:
        """Raises a 403 error unless the user has one of these permissions, and no temporary
        password left to change."""
        if self.must_change_password:
            raise PasswordChangeRequiredError()
        if self.permissions.isdisjoint(permissions):
            logger.warning("Denied %s to user %s", " or ".join(permissions), self.user.id)
            raise PermissionDeniedError()


def hash_token(token: str) -> bytes:
    return hashlib.sha256(token.encode()).digest()


def ends_at(session: Session, settings: Settings) -> datetime:
    """When the session ends if the user does nothing more: idle or maximum age."""
    return min(session.expires_at, session.last_seen_at + settings.session_idle_timeout)


async def create_session(
    db: AsyncSession,
    user: User,
    settings: Settings,
    *,
    client: ClientInfo | None = None,
    now: datetime | None = None,
    auth_method: str = "password",
) -> tuple[Session, str]:
    """Start a session for ``user``. Returns it with the raw token for the cookie."""
    now = now or datetime.now(UTC)
    client = client or ClientInfo()
    token = secrets.token_urlsafe(TOKEN_BYTES)
    session = Session(
        user_id=user.id,
        token_hash=hash_token(token),
        created_at=now,
        last_seen_at=now,
        expires_at=now + settings.session_max_age,
        ip=client.ip,
        user_agent=client.user_agent,
        auth_method=auth_method,
    )
    db.add(session)
    await db.flush()
    return session, token


async def authenticate_token(
    db: AsyncSession,
    token: str | None,
    settings: Settings,
    *,
    client: ClientInfo | None = None,
    now: datetime | None = None,
) -> AuthContext:
    """Check the token from a request's cookie and return who it belongs to.

    Raises NotAuthenticatedError if there is no live session. A session found past its idle
    or maximum time is revoked and logged first; the error commits, so that is kept.
    """
    if not token:
        raise NotAuthenticatedError()
    now = now or datetime.now(UTC)

    row = (
        await db.execute(
            select(Session, User)
            .join(User, Session.user_id == User.id)
            .where(Session.token_hash == hash_token(token))
        )
    ).one_or_none()
    if row is None:
        raise NotAuthenticatedError()
    session, user = row
    if session.revoked_at is not None:
        raise NotAuthenticatedError()

    expired_reason = None
    if now >= session.expires_at:
        expired_reason = "max_age"
    elif now - session.last_seen_at >= settings.session_idle_timeout:
        expired_reason = "idle_timeout"
    if expired_reason is not None:
        await revoke_session(db, session, expired_reason, now=now)
        await record_event(
            db,
            "session_expired",
            client=client,
            user_id=user.id,
            session_id=session.id,
            reason=expired_reason,
        )
        raise NotAuthenticatedError(
            "Your session has ended. Sign in again.", code="session_expired"
        )

    if not user.is_active or user.deleted_at is not None:
        await revoke_session(db, session, "user_disabled", now=now)
        raise NotAuthenticatedError()

    if now - session.last_seen_at >= settings.session_touch_interval:
        session.last_seen_at = now
        await db.flush()
    return await AuthContext.load(db, user, session)


async def recheck_session(
    db: AsyncSession, session_id: uuid.UUID, settings: Settings, *, now: datetime | None = None
) -> AuthContext | None:
    """The session as it is now, or None if it has ended. Does not count as activity, so an
    open WebSocket cannot keep an idle session alive."""
    row = (
        await db.execute(
            select(Session, User)
            .join(User, Session.user_id == User.id)
            .where(
                Session.id == session_id,
                Session.revoked_at.is_(None),
                User.is_active,
                User.deleted_at.is_(None),
            )
        )
    ).one_or_none()
    if row is None or (now or datetime.now(UTC)) >= ends_at(row[0], settings):
        return None
    return await AuthContext.load(db, row[1], row[0])


async def revoke_session(
    db: AsyncSession, session: Session, reason: str, *, now: datetime | None = None
) -> None:
    if session.revoked_at is not None:
        return
    session.revoked_at = now or datetime.now(UTC)
    session.revoked_reason = reason
    await db.flush()


async def revoke_user_sessions(
    db: AsyncSession,
    user_id: uuid.UUID,
    reason: str,
    *,
    keep: uuid.UUID | None = None,
    now: datetime | None = None,
) -> int:
    """End every live session of a user, for example when they are disabled, except ``keep``.
    Returns the count."""
    query = update(Session).where(Session.user_id == user_id, Session.revoked_at.is_(None))
    if keep is not None:
        query = query.where(Session.id != keep)
    result = await db.execute(
        query.values(revoked_at=now or datetime.now(UTC), revoked_reason=reason)
        .returning(Session.id)
        .execution_options(synchronize_session="fetch")
    )
    return len(result.scalars().all())

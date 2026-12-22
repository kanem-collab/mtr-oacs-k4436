"""A signed-in browser session. The raw token lives only in the client's cookie."""

import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    LargeBinary,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import INET, UUID
from sqlalchemy.orm import Mapped, mapped_column

from oacs.core.db import Base, sql_in
from oacs.models.auth._common import USER_AGENT_MAX, IPAddress

REVOKED_REASONS = (
    "logout",
    "idle_timeout",
    "max_age",
    "password_changed",
    "user_disabled",
    "admin",
)

AUTH_METHODS = ("password", "sso")

# SHA-256 digest of the session token.
TOKEN_HASH_BYTES = 32


class Session(Base):
    __tablename__ = "sessions"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=func.gen_random_uuid(),
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT")
    )
    token_hash: Mapped[bytes] = mapped_column(LargeBinary)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_reason: Mapped[str | None] = mapped_column(Text)
    auth_method: Mapped[str] = mapped_column(Text, server_default=text("'password'"))
    ip: Mapped[IPAddress | None] = mapped_column(INET)
    user_agent: Mapped[str | None] = mapped_column(Text)

    __table_args__ = (
        UniqueConstraint("token_hash"),
        CheckConstraint(f"octet_length(token_hash) = {TOKEN_HASH_BYTES}", name="token_hash_len"),
        CheckConstraint("expires_at > created_at", name="expires_after_created"),
        CheckConstraint("last_seen_at >= created_at", name="seen_after_created"),
        CheckConstraint(
            "revoked_at IS NULL OR revoked_at >= created_at", name="revoked_after_created"
        ),
        # Both set or both null.
        CheckConstraint("(revoked_at IS NULL) = (revoked_reason IS NULL)", name="revoked_pair"),
        CheckConstraint(
            f"revoked_reason IS NULL OR {sql_in('revoked_reason', REVOKED_REASONS)}",
            name="revoked_reason",
        ),
        CheckConstraint(sql_in("auth_method", AUTH_METHODS), name="auth_method"),
        CheckConstraint(f"char_length(user_agent) <= {USER_AGENT_MAX}", name="user_agent_len"),
        # "Sign out everywhere" on password change, disable or delete.
        Index(
            "ix_sessions_user_id_active",
            "user_id",
            postgresql_where=text("revoked_at IS NULL"),
        ),
        # Nightly housekeeping of expired sessions.
        Index("ix_sessions_expires_at", "expires_at"),
    )

"""The sign-in log. Append-only; kept for 180 days [PS §5.3.3]."""

import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import INET, UUID
from sqlalchemy.orm import Mapped, mapped_column

from oacs.core.db import Base
from oacs.modules.auth.models._common import USER_AGENT_MAX, IPAddress, sql_in

EVENT_TYPES = (
    "login_succeeded",
    "login_failed",
    "account_locked",
    "logout",
    "session_expired",
    "password_changed",
)
REASONS = (
    "bad_password",
    "unknown_user",
    "locked",
    "inactive",
    "idle_timeout",
    "max_age",
)


class AuthEvent(Base):
    __tablename__ = "auth_events"

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    event_type: Mapped[str] = mapped_column(Text)
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT")
    )
    username_attempted: Mapped[str | None] = mapped_column(Text)
    # Deliberately not a foreign key: sessions are purged by housekeeping, and a foreign key
    # would need ON DELETE SET NULL, which is an UPDATE on this append-only table.
    session_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    reason: Mapped[str | None] = mapped_column(Text)
    ip: Mapped[IPAddress | None] = mapped_column(INET)
    user_agent: Mapped[str | None] = mapped_column(Text)
    request_id: Mapped[str | None] = mapped_column(Text)

    __table_args__ = (
        CheckConstraint(sql_in("event_type", EVENT_TYPES), name="event_type"),
        CheckConstraint(f"reason IS NULL OR {sql_in('reason', REASONS)}", name="reason"),
        CheckConstraint(
            "user_id IS NOT NULL OR username_attempted IS NOT NULL", name="has_subject"
        ),
        CheckConstraint("char_length(username_attempted) <= 128", name="username_attempted_len"),
        CheckConstraint(f"char_length(user_agent) <= {USER_AGENT_MAX}", name="user_agent_len"),
        CheckConstraint("char_length(request_id) <= 64", name="request_id_len"),
        # A user's sign-in history, newest first.
        Index("ix_auth_events_user_id_occurred_at", "user_id", text("occurred_at DESC")),
        # Rows arrive in time order, so BRIN is tiny and serves the 180-day purge and
        # date-range reports.
        Index("ix_auth_events_occurred_at_brin", "occurred_at", postgresql_using="brin"),
    )

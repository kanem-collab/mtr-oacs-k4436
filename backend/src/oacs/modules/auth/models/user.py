"""A person who signs in to the MMI. Soft-deleted only."""

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    FetchedValue,
    Index,
    Integer,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from oacs.core.db import Base


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=func.gen_random_uuid(),
    )
    username: Mapped[str] = mapped_column(Text)
    email: Mapped[str | None] = mapped_column(Text)
    display_name: Mapped[str] = mapped_column(Text)
    password_hash: Mapped[str] = mapped_column(Text)
    must_change_password: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    password_changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    is_active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
    failed_login_count: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), server_onupdate=FetchedValue()
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        CheckConstraint(r"username ~ '^[A-Za-z0-9._-]{3,64}$'", name="username_format"),
        CheckConstraint(
            r"email IS NULL OR (char_length(email) <= 254 "
            r"AND email ~ '^[^@\s]+@[^@\s]+\.[^@\s]+$')",
            name="email_format",
        ),
        CheckConstraint(
            "char_length(display_name) BETWEEN 1 AND 128 AND display_name = btrim(display_name)",
            name="display_name_len",
        ),
        CheckConstraint("password_hash LIKE '$argon2id$%'", name="password_hash_argon2id"),
        CheckConstraint("failed_login_count >= 0", name="failed_login_count_nonneg"),
        CheckConstraint("updated_at >= created_at", name="updated_after_created"),
        CheckConstraint(
            "deleted_at IS NULL OR deleted_at >= created_at", name="deleted_after_created"
        ),
        # A deleted user can never sign in.
        CheckConstraint("deleted_at IS NULL OR is_active = false", name="deleted_is_inactive"),
        # Usernames are never reused, even after delete, so the audit trail stays unambiguous.
        Index("uq_users_username_lower", func.lower(text("username")), unique=True),
        # An email can move to a new account once the old one is deleted.
        Index(
            "uq_users_email_lower",
            func.lower(text("email")),
            unique=True,
            postgresql_where=text("email IS NOT NULL AND deleted_at IS NULL"),
        ),
    )

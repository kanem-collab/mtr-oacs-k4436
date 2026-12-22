"""Other systems that call the API: the ML service, the OPMS connector, Data Studio."""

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
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from oacs.core.db import Base
from oacs.models.auth.session import TOKEN_HASH_BYTES


class ConnectedSystem(Base):
    __tablename__ = "connected_systems"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=func.gen_random_uuid(),
    )
    name: Mapped[str] = mapped_column(Text)
    description: Mapped[str] = mapped_column(Text, server_default=text("''"))
    is_active: Mapped[bool] = mapped_column(server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT")
    )

    __table_args__ = (
        CheckConstraint("char_length(name) BETWEEN 1 AND 64", name="name_len"),
        CheckConstraint("char_length(description) <= 500", name="description_len"),
        Index("uq_connected_systems_name_lower", text("lower(name)"), unique=True),
    )


class SystemPermission(Base):
    __tablename__ = "system_permissions"

    system_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("connected_systems.id", ondelete="CASCADE"),
        primary_key=True,
    )
    permission_code: Mapped[str] = mapped_column(
        Text, ForeignKey("permissions.code", ondelete="CASCADE"), primary_key=True
    )

    __table_args__ = (Index("ix_system_permissions_permission_code", "permission_code"),)


class SystemKey(Base):
    """An API key. Only its digest is stored; the key itself is shown once, when made."""

    __tablename__ = "system_keys"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=func.gen_random_uuid(),
    )
    system_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("connected_systems.id", ondelete="CASCADE")
    )
    key_hash: Mapped[bytes] = mapped_column(LargeBinary)
    # The key's first characters, to tell keys apart in lists and logs.
    prefix: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        UniqueConstraint("key_hash"),
        CheckConstraint(f"octet_length(key_hash) = {TOKEN_HASH_BYTES}", name="key_hash_len"),
        CheckConstraint("expires_at > created_at", name="expires_after_created"),
        Index("ix_system_keys_system_id", "system_id"),
    )

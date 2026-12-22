"""Roles, the permissions they hold, and who holds them [PS §5.2.1-5.2.2, §4.2.1.3.2]."""

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    FetchedValue,
    ForeignKey,
    Index,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from oacs.core.db import Base


class Role(Base):
    """A named set of permissions. A protected role cannot be deleted or lose permissions."""

    __tablename__ = "roles"

    code: Mapped[str] = mapped_column(Text, primary_key=True)
    name: Mapped[str] = mapped_column(Text)
    description: Mapped[str] = mapped_column(Text, server_default=text("''"))
    is_protected: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), server_onupdate=FetchedValue()
    )

    __table_args__ = (
        CheckConstraint("code ~ '^[a-z][a-z0-9_]{1,31}$'", name="code_format"),
        CheckConstraint(
            "char_length(name) BETWEEN 1 AND 64 AND name = btrim(name)", name="name_len"
        ),
        CheckConstraint("char_length(description) <= 500", name="description_len"),
        Index("uq_roles_name_lower", func.lower(text("name")), unique=True),
    )


class PermissionRecord(Base):
    """One action the code checks for. Rows match ``services/auth/permissions.py``."""

    __tablename__ = "permissions"

    code: Mapped[str] = mapped_column(Text, primary_key=True)
    description: Mapped[str] = mapped_column(Text)

    __table_args__ = (CheckConstraint(r"code ~ '^[a-z_]+\.[a-z_]+$'", name="code_format"),)


class RolePermission(Base):
    __tablename__ = "role_permissions"

    role_code: Mapped[str] = mapped_column(
        Text, ForeignKey("roles.code", ondelete="CASCADE"), primary_key=True
    )
    permission_code: Mapped[str] = mapped_column(
        Text, ForeignKey("permissions.code", ondelete="RESTRICT"), primary_key=True
    )


class UserRole(Base):
    """A user can hold several roles; their permissions add up."""

    __tablename__ = "user_roles"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), primary_key=True
    )
    # RESTRICT: a role still held by someone cannot be deleted.
    role_code: Mapped[str] = mapped_column(
        Text, ForeignKey("roles.code", ondelete="RESTRICT"), primary_key=True
    )
    granted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (Index("ix_user_roles_role_code", "role_code"),)

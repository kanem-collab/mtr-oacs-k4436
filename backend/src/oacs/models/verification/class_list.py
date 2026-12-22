"""The approved class list, versioned [architecture §9.1]. A version's classes never change."""

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from oacs.core.db import Base, sql_in
from oacs.models.verification._common import CLASS_GROUPS, SYSTEMS


class ClassList(Base):
    __tablename__ = "class_lists"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid()
    )
    version: Mapped[int] = mapped_column(Integer, unique=True)
    note: Mapped[str] = mapped_column(Text, server_default=text("''"))
    is_active: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    # Null for the list the migration made.
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    classes: Mapped[list["AlarmClass"]] = relationship(
        back_populates="class_list", order_by="AlarmClass.position"
    )

    __table_args__ = (
        CheckConstraint("version > 0", name="version_positive"),
        Index(
            "uq_class_lists_active",
            "is_active",
            unique=True,
            postgresql_where=text("is_active"),
        ),
    )


class AlarmClass(Base):
    __tablename__ = "alarm_classes"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid()
    )
    class_list_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("class_lists.id", ondelete="RESTRICT")
    )
    code: Mapped[str] = mapped_column(Text)  # the name models use, such as "excessive_spark"
    name: Mapped[str] = mapped_column(Text)
    system: Mapped[str] = mapped_column(Text)
    class_group: Mapped[str] = mapped_column(Text)
    colour: Mapped[str] = mapped_column(Text)
    # A model's result counts when its confidence is at least this.
    threshold: Mapped[float] = mapped_column(Float)
    position: Mapped[int] = mapped_column(Integer)

    class_list: Mapped[ClassList] = relationship(back_populates="classes")

    __table_args__ = (
        UniqueConstraint("class_list_id", "code", name="uq_alarm_classes_class_list_id"),
        CheckConstraint("code ~ '^[a-z][a-z0-9_]{0,63}$'", name="code"),
        CheckConstraint("char_length(name) BETWEEN 1 AND 100", name="name_len"),
        CheckConstraint(sql_in("system", SYSTEMS), name="system"),
        CheckConstraint(sql_in("class_group", CLASS_GROUPS), name="class_group"),
        CheckConstraint("colour ~ '^#[0-9A-F]{6}$'", name="colour"),
        CheckConstraint("threshold BETWEEN 0 AND 1", name="threshold"),
    )


class ClassRemap(Base):
    """A class of one version, and a class that replaces it in the next."""

    __tablename__ = "class_remaps"

    from_class_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("alarm_classes.id", ondelete="RESTRICT"), primary_key=True
    )
    to_class_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("alarm_classes.id", ondelete="RESTRICT"), primary_key=True
    )

    __table_args__ = (CheckConstraint("from_class_id <> to_class_id", name="different"),)

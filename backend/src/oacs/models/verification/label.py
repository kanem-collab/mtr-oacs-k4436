"""A person's verdict on an alarm [PS §5.4.1.2]. Never changed: a new one is added."""

import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from oacs.core.db import Base, sql_in
from oacs.models.alarms._common import CAMERAS
from oacs.models.verification._common import LABEL_SOURCES, NOTE_MAX, TAG_MAX, VERDICTS
from oacs.models.verification.class_list import AlarmClass


class Label(Base):
    __tablename__ = "labels"

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    alarm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("alarms.id", ondelete="RESTRICT")
    )
    source: Mapped[str] = mapped_column(Text)
    verdict: Mapped[str] = mapped_column(Text)
    note: Mapped[str | None] = mapped_column(Text)
    # The suggestion the person accepted as it was; null when they made their own.
    accepted_suggestion_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("suggestions.id", ondelete="RESTRICT")
    )
    # Always a person: a model or another system cannot set a verdict.
    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    classes: Mapped[list["LabelClass"]] = relationship()
    segments: Mapped[list["LabelSegment"]] = relationship(
        order_by="(LabelSegment.camera, LabelSegment.start_ms, LabelSegment.id)"
    )
    tags: Mapped[list["LabelTag"]] = relationship(order_by="LabelTag.tag")

    __table_args__ = (
        CheckConstraint(sql_in("source", LABEL_SOURCES), name="source"),
        CheckConstraint(sql_in("verdict", VERDICTS), name="verdict"),
        CheckConstraint(f"char_length(note) BETWEEN 1 AND {NOTE_MAX}", name="note_len"),
        Index("ix_labels_alarm_id_id", "alarm_id", text("id DESC")),
        Index("ix_labels_accepted_suggestion_id", "accepted_suggestion_id"),
    )


class LabelClass(Base):
    __tablename__ = "label_classes"

    label_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("labels.id", ondelete="RESTRICT"), primary_key=True
    )
    class_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("alarm_classes.id", ondelete="RESTRICT"), primary_key=True
    )

    alarm_class: Mapped[AlarmClass] = relationship()


class LabelSegment(Base):
    """The start and end of one arc, in the clip's own time."""

    __tablename__ = "label_segments"

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    label_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("labels.id", ondelete="RESTRICT"))
    camera: Mapped[str] = mapped_column(Text)
    start_ms: Mapped[int] = mapped_column(Integer)
    end_ms: Mapped[int] = mapped_column(Integer)

    __table_args__ = (
        CheckConstraint(sql_in("camera", CAMERAS), name="camera"),
        CheckConstraint("start_ms >= 0 AND end_ms > start_ms", name="times"),
        Index("ix_label_segments_label_id", "label_id"),
    )


class LabelTag(Base):
    __tablename__ = "label_tags"

    label_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("labels.id", ondelete="RESTRICT"), primary_key=True
    )
    tag: Mapped[str] = mapped_column(Text, primary_key=True)

    __table_args__ = (CheckConstraint(f"char_length(tag) BETWEEN 1 AND {TAG_MAX}", name="tag_len"),)

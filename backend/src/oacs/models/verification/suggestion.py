"""What a model said about an alarm, and what people said about each of its boxes."""

import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    Float,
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
from oacs.models.verification._common import (
    DETECTION_REASONS,
    DETECTION_VERDICTS,
    MODEL_TYPES,
    NOTE_MAX,
    SUGGESTION_SOURCES,
)
from oacs.models.verification.class_list import AlarmClass


class Suggestion(Base):
    __tablename__ = "suggestions"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid()
    )
    alarm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("alarms.id", ondelete="CASCADE")
    )
    source: Mapped[str] = mapped_column(Text)
    model_name: Mapped[str] = mapped_column(Text)
    model_version: Mapped[str] = mapped_column(Text)
    model_type: Mapped[str] = mapped_column(Text)
    # clock_timestamp: two runs saved in one transaction still have an order.
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )

    classes: Mapped[list["SuggestionClass"]] = relationship(
        order_by="SuggestionClass.confidence.desc()", passive_deletes=True
    )
    detections: Mapped[list["Detection"]] = relationship(
        order_by="(Detection.camera, Detection.frame_start, Detection.id)", passive_deletes=True
    )

    __table_args__ = (
        CheckConstraint(sql_in("source", SUGGESTION_SOURCES), name="source"),
        CheckConstraint(sql_in("model_type", MODEL_TYPES), name="model_type"),
        CheckConstraint("char_length(model_name) BETWEEN 1 AND 100", name="model_name_len"),
        CheckConstraint("char_length(model_version) BETWEEN 1 AND 100", name="model_version_len"),
        Index("ix_suggestions_alarm_id_created_at", "alarm_id", text("created_at DESC")),
    )


class SuggestionClass(Base):
    """A class the model gave the whole clip. There can be several, each with a confidence."""

    __tablename__ = "suggestion_classes"

    suggestion_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("suggestions.id", ondelete="CASCADE"), primary_key=True
    )
    class_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("alarm_classes.id", ondelete="RESTRICT"), primary_key=True
    )
    confidence: Mapped[float] = mapped_column(Float)

    alarm_class: Mapped[AlarmClass] = relationship()

    __table_args__ = (CheckConstraint("confidence BETWEEN 0 AND 1", name="confidence"),)


class Detection(Base):
    """One box. A single-frame model gives ``frame_start = frame_end``."""

    __tablename__ = "detections"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid()
    )
    suggestion_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("suggestions.id", ondelete="CASCADE")
    )
    class_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("alarm_classes.id", ondelete="RESTRICT")
    )
    camera: Mapped[str] = mapped_column(Text)
    confidence: Mapped[float] = mapped_column(Float)
    # Both ends inclusive.
    frame_start: Mapped[int] = mapped_column(Integer)
    frame_end: Mapped[int] = mapped_column(Integer)
    # The same range in the clip's own time.
    start_ms: Mapped[int] = mapped_column(Integer)
    end_ms: Mapped[int] = mapped_column(Integer)
    # The box's centre and size as fractions of the frame, as YOLO gives them.
    box_x: Mapped[float] = mapped_column(Float)
    box_y: Mapped[float] = mapped_column(Float)
    box_width: Mapped[float] = mapped_column(Float)
    box_height: Mapped[float] = mapped_column(Float)

    alarm_class: Mapped[AlarmClass] = relationship()

    __table_args__ = (
        CheckConstraint(sql_in("camera", CAMERAS), name="camera"),
        CheckConstraint("confidence BETWEEN 0 AND 1", name="confidence"),
        CheckConstraint("frame_start BETWEEN 0 AND frame_end", name="frames"),
        CheckConstraint("start_ms BETWEEN 0 AND end_ms", name="times"),
        CheckConstraint(
            "box_x BETWEEN 0 AND 1 AND box_y BETWEEN 0 AND 1 "
            "AND box_width > 0 AND box_width <= 1 AND box_height > 0 AND box_height <= 1",
            name="box",
        ),
        Index("ix_detections_suggestion_id", "suggestion_id"),
    )


class DetectionReview(Base):
    __tablename__ = "detection_reviews"

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    detection_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("detections.id", ondelete="RESTRICT")
    )
    # The label it was saved with; null when the box was reviewed by itself.
    label_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("labels.id", ondelete="RESTRICT")
    )
    verdict: Mapped[str] = mapped_column(Text)
    note: Mapped[str | None] = mapped_column(Text)
    reason: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        CheckConstraint(sql_in("verdict", DETECTION_VERDICTS), name="verdict"),
        CheckConstraint(sql_in("reason", DETECTION_REASONS), name="reason"),
        CheckConstraint("reason IS NULL OR verdict = 'incorrect'", name="reason_if_incorrect"),
        CheckConstraint(f"char_length(note) BETWEEN 1 AND {NOTE_MAX}", name="note_len"),
        Index("ix_detection_reviews_detection_id_id", "detection_id", text("id DESC")),
        Index("ix_detection_reviews_label_id", "label_id"),
    )

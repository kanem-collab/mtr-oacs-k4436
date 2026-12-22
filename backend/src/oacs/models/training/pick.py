"""What an administrator decided about a verified alarm, and its Label Studio tasks."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from oacs.core.db import Base, sql_in

# training and test are final: a clip sent or kept for testing never changes side.
PURPOSES = ("training", "test", "hold", "skip")
CAMERAS = ("left", "right")


class TrainingPick(Base):
    __tablename__ = "training_picks"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid()
    )
    alarm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("alarms.id", ondelete="RESTRICT"), unique=True
    )
    # The label the decision was made on: the alarm's classes then.
    label_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("labels.id", ondelete="RESTRICT"))
    purpose: Mapped[str] = mapped_column(Text)
    decided_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT")
    )
    decided_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    tasks: Mapped[list["TrainingTask"]] = relationship(
        order_by="TrainingTask.camera", cascade="all, delete-orphan"
    )

    __table_args__ = (CheckConstraint(sql_in("purpose", PURPOSES), name="purpose"),)


class TrainingTask(Base):
    __tablename__ = "training_tasks"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid()
    )
    pick_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("training_picks.id", ondelete="CASCADE")
    )
    media_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("media_files.id", ondelete="RESTRICT")
    )
    camera: Mapped[str] = mapped_column(Text)
    project_id: Mapped[int] = mapped_column(Integer)
    task_id: Mapped[int] = mapped_column(Integer, unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # The newest submitted annotation, as Label Studio keeps it; null until there is one.
    # An empty list is a submitted frame with no box: nothing of any class is there.
    result: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB(none_as_null=True))
    annotated_by: Mapped[str | None] = mapped_column(Text)
    annotated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        CheckConstraint(sql_in("camera", CAMERAS), name="camera"),
        UniqueConstraint("pick_id", "camera", name="uq_training_tasks_pick_id_camera"),
    )

"""A retraining run: the classes chosen, and a fixed copy of the boxed alarms it learns from."""

import uuid
from datetime import datetime
from typing import Any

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
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from oacs.core.db import Base, sql_in

# Nothing trains on the boxes yet: a run waits for the ML team, who take its snapshot.
RUN_STATUSES = ("waiting",)


class TrainingRun(Base):
    __tablename__ = "training_runs"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid()
    )
    # Run 1, Run 2… as people refer to them.
    number: Mapped[int] = mapped_column(Integer, Identity(always=True), unique=True)
    # Class codes, and "false_alarm" for false alarms with no class.
    groups: Mapped[list[str]] = mapped_column(ARRAY(Text))
    class_list_version: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(Text, server_default="waiting")
    alarms: Mapped[int] = mapped_column(Integer)
    clips: Mapped[int] = mapped_column(Integer)
    boxes: Mapped[int] = mapped_column(Integer)
    created_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    items: Mapped[list["TrainingRunItem"]] = relationship(
        order_by="TrainingRunItem.id", cascade="all, delete-orphan"
    )

    __table_args__ = (
        CheckConstraint(sql_in("status", RUN_STATUSES), name="status"),
        CheckConstraint("cardinality(groups) > 0", name="groups"),
    )


class TrainingRunItem(Base):
    """One camera's clip of one alarm, with the boxes as they were when the run started."""

    __tablename__ = "training_run_items"

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("training_runs.id", ondelete="CASCADE")
    )
    task_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("training_tasks.id", ondelete="RESTRICT")
    )
    alarm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("alarms.id", ondelete="RESTRICT")
    )
    media_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("media_files.id", ondelete="RESTRICT")
    )
    camera: Mapped[str] = mapped_column(Text)
    verdict: Mapped[str] = mapped_column(Text)
    # The alarm's classes then, as codes of the class list in use.
    classes: Mapped[list[str]] = mapped_column(ARRAY(Text))
    result: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)

    __table_args__ = (Index("ix_training_run_items_run_id", "run_id"),)

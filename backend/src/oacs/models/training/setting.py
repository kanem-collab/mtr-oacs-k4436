"""Settings of the training data module, in one row."""

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, SmallInteger, func, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from oacs.core.db import Base

# Held alarms of a class are released together once this many have built up [MTR, 15 Dec].
HOLD_THRESHOLD_MIN = 8
HOLD_THRESHOLD_MAX = 10


class TrainingSettings(Base):
    __tablename__ = "training_settings"

    id: Mapped[int] = mapped_column(SmallInteger, primary_key=True, server_default=text("1"))
    hold_threshold: Mapped[int] = mapped_column(
        Integer, server_default=text(str(HOLD_THRESHOLD_MIN))
    )
    # Null until a person changes a setting.
    updated_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT")
    )
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        CheckConstraint("id = 1", name="one_row"),
        CheckConstraint(
            f"hold_threshold BETWEEN {HOLD_THRESHOLD_MIN} AND {HOLD_THRESHOLD_MAX}",
            name="hold_threshold",
        ),
    )

"""The lines a user covers [architecture §3]."""

import uuid

from sqlalchemy import ForeignKey, Index, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from oacs.core.db import Base
from oacs.models.alarms.line import Line


class UserLine(Base):
    """Sets defaults (the queue, later follow-ups and notifications). It does not limit access:
    a user may still look at other lines, and one without lines starts with all of them."""

    __tablename__ = "user_lines"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), primary_key=True
    )
    line_code: Mapped[str] = mapped_column(
        Text, ForeignKey(Line.code, ondelete="CASCADE"), primary_key=True
    )

    # "Who covers this line", for follow-ups and notifications.
    __table_args__ = (Index("ix_user_lines_line_code", "line_code"),)

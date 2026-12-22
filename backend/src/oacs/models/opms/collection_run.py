"""One attempt to collect a line's operating day from OPMS, and how it compared."""

import uuid
from datetime import date, datetime

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Index, Integer, Text, func, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from oacs.core.db import Base, sql_in
from oacs.models.alarms.line import Line

# "incomplete": it finished, but the counts differ or some records could not be saved.
RUN_STATUSES = ("running", "complete", "incomplete", "failed")


class CollectionRun(Base):
    __tablename__ = "collection_runs"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=func.gen_random_uuid(),
    )
    line_code: Mapped[str] = mapped_column(
        Text, ForeignKey(Line.code, ondelete="RESTRICT", onupdate="CASCADE")
    )
    operating_day: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(Text, server_default=text("'running'"))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # Alarms of this operating day: what OPMS has, and what we have after the run.
    opms_count: Mapped[int | None] = mapped_column(Integer)
    saved_count: Mapped[int | None] = mapped_column(Integer)
    # Video clips we have for the day, against the daily minimum [PS §4.5.9.1]. Files arrive
    # after the run, so this is brought up to date as they do.
    clip_count: Mapped[int | None] = mapped_column(Integer)
    clip_minimum: Mapped[int] = mapped_column(Integer)
    # What went wrong, in words.
    problems: Mapped[list[str]] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))

    __table_args__ = (
        CheckConstraint(sql_in("status", RUN_STATUSES), name="status"),
        CheckConstraint("(status = 'running') = (finished_at IS NULL)", name="finished"),
        CheckConstraint("jsonb_typeof(problems) = 'array'", name="problems_array"),
        Index(
            "ix_collection_runs_line_code_operating_day",
            "line_code",
            "operating_day",
            text("started_at DESC"),
        ),
    )

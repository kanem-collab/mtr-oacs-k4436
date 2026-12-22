"""Overhead line equipment along a line's track, from MTR's equipment mapping table."""

import uuid
from decimal import Decimal

from sqlalchemy import CheckConstraint, ForeignKey, Numeric, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from oacs.core.db import Base, sql_in
from oacs.models.alarms._common import TRACKS


class Equipment(Base):
    __tablename__ = "equipment"

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True, server_default=text("gen_random_uuid()")
    )
    line_code: Mapped[str] = mapped_column(
        ForeignKey("lines.code", ondelete="CASCADE", onupdate="CASCADE")
    )
    track: Mapped[str] = mapped_column(Text)
    name: Mapped[str] = mapped_column(Text)  # MTR's equipment ID, or which overlap it is
    kind: Mapped[str] = mapped_column(Text)  # as MTR writes it, e.g. "SI" or "OCS NS"
    # Chainage in metres. The same for equipment at one point; an overlap has a length.
    begins_at: Mapped[Decimal] = mapped_column(Numeric)
    ends_at: Mapped[Decimal] = mapped_column(Numeric)
    source_file: Mapped[str] = mapped_column(Text)  # the file it was read from

    __table_args__ = (
        CheckConstraint(sql_in("track", TRACKS), name="track"),
        CheckConstraint("begins_at BETWEEN 0 AND ends_at", name="extent"),
        UniqueConstraint("line_code", "track", "name"),
    )

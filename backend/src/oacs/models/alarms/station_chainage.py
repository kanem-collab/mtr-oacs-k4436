"""Where each station is along a line's track, from MTR's equipment mapping table."""

from decimal import Decimal

from sqlalchemy import CheckConstraint, ForeignKey, Numeric, Text
from sqlalchemy.orm import Mapped, mapped_column

from oacs.core.db import Base, sql_in
from oacs.models.alarms._common import TRACKS


class StationChainage(Base):
    __tablename__ = "station_chainages"

    line_code: Mapped[str] = mapped_column(
        ForeignKey("lines.code", ondelete="CASCADE", onupdate="CASCADE"), primary_key=True
    )
    track: Mapped[str] = mapped_column(Text, primary_key=True)
    station: Mapped[str] = mapped_column(Text, primary_key=True)  # as in alarms.station
    station_code: Mapped[str] = mapped_column(Text)  # MTR's, e.g. "YUL"
    midpoint: Mapped[Decimal] = mapped_column(Numeric)  # metres
    source_file: Mapped[str] = mapped_column(Text)  # the file it was read from

    __table_args__ = (
        CheckConstraint(sql_in("track", TRACKS), name="track"),
        CheckConstraint("midpoint >= 0", name="midpoint_nonneg"),
    )

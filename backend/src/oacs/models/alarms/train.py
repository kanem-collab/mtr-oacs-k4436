"""A train fitted with OPMS. A line can have several; NANNAR asks for one per request."""

from sqlalchemy import CheckConstraint, ForeignKey, Text
from sqlalchemy.orm import Mapped, mapped_column

from oacs.core.db import Base


class Train(Base):
    __tablename__ = "trains"

    # The key is (line_code, opms_train_no), so alarms can name their train with a plain
    # foreign key that also checks the train runs on the alarm's line.
    line_code: Mapped[str] = mapped_column(
        Text,
        ForeignKey("lines.code", ondelete="RESTRICT", onupdate="CASCADE"),
        primary_key=True,
    )
    # The train number the NANNAR openAPI expects, e.g. "T27".
    opms_train_no: Mapped[str] = mapped_column(Text, primary_key=True)

    __table_args__ = (
        CheckConstraint(r"opms_train_no ~ '^[A-Za-z0-9_-]{1,32}$'", name="opms_train_no_format"),
    )

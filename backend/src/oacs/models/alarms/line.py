"""A railway line OACS covers, with the identifiers the NANNAR openAPI uses for it."""

from sqlalchemy import CheckConstraint, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from oacs.core.db import Base


class Line(Base):
    __tablename__ = "lines"

    # Our own short code, e.g. "tml". Readable in alarms.line_code and in URLs.
    code: Mapped[str] = mapped_column(Text, primary_key=True)
    name: Mapped[str] = mapped_column(Text)
    # The line number and train number the NANNAR openAPI expects, e.g. "tml2" and "T27".
    opms_line_id: Mapped[str] = mapped_column(Text)
    opms_train_no: Mapped[str] = mapped_column(Text)

    __table_args__ = (
        CheckConstraint(r"code ~ '^[a-z][a-z0-9]{1,15}$'", name="code_format"),
        CheckConstraint(
            "char_length(name) BETWEEN 1 AND 128 AND name = btrim(name)", name="name_len"
        ),
        CheckConstraint("char_length(opms_line_id) BETWEEN 1 AND 32", name="opms_line_id_len"),
        CheckConstraint("char_length(opms_train_no) BETWEEN 1 AND 32", name="opms_train_no_len"),
        UniqueConstraint("opms_line_id"),
    )

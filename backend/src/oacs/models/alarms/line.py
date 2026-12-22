"""A railway line OACS covers, with the identifiers the NANNAR openAPI uses for it."""

from datetime import time

from sqlalchemy import CheckConstraint, Text, Time, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from oacs.core.db import Base, sql_in
from oacs.models.alarms._common import SPECTRUMS


class Line(Base):
    __tablename__ = "lines"

    # Our own short code, e.g. "tml". Readable in alarms.line_code and in URLs.
    code: Mapped[str] = mapped_column(Text, primary_key=True)
    name: Mapped[str] = mapped_column(Text)
    # The line number the NANNAR openAPI expects, e.g. "tml2". Its trains are in ``trains``.
    opms_line_id: Mapped[str] = mapped_column(Text)
    # When the operating day ends, Hong Kong time: no earlier than 1 AM [PS §4.5.9.1]. Changing
    # it applies to alarms collected from then on.
    data_cutoff: Mapped[time] = mapped_column(Time, server_default=text("'01:00'"))

    # What the left and right cameras record. OPMS does not say; NANNAR has to confirm it.
    left_spectrum: Mapped[str] = mapped_column(Text, server_default=text("'visible'"))
    right_spectrum: Mapped[str] = mapped_column(Text, server_default=text("'visible'"))

    __table_args__ = (
        CheckConstraint(r"code ~ '^[a-z][a-z0-9]{1,15}$'", name="code_format"),
        CheckConstraint(
            "char_length(name) BETWEEN 1 AND 128 AND name = btrim(name)", name="name_len"
        ),
        CheckConstraint("char_length(opms_line_id) BETWEEN 1 AND 32", name="opms_line_id_len"),
        CheckConstraint("data_cutoff BETWEEN '01:00' AND '12:00'", name="data_cutoff_range"),
        CheckConstraint(sql_in("left_spectrum", SPECTRUMS), name="left_spectrum"),
        CheckConstraint(sql_in("right_spectrum", SPECTRUMS), name="right_spectrum"),
        UniqueConstraint("opms_line_id"),
    )

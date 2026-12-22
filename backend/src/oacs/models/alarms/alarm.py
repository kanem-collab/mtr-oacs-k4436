"""One OPMS alarm. Fields follow the NANNAR openAPI v1.5 alarm record."""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    FetchedValue,
    ForeignKeyConstraint,
    Index,
    Numeric,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from oacs.core.db import Base, sql_in
from oacs.models.alarms._common import SOURCES, VERIFICATION_STATUSES

if TYPE_CHECKING:
    from oacs.models.alarms.media_file import MediaFile


class Alarm(Base):
    __tablename__ = "alarms"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=func.gen_random_uuid(),
    )
    source: Mapped[str] = mapped_column(Text)
    # OPMS faultId. Kept as text: demo IDs are strings, and the API's type may change.
    source_alarm_id: Mapped[str] = mapped_column(Text)
    # The line is kept on the alarm for filtering. The foreign key below checks that the train
    # runs on this line (and so that the line exists).
    line_code: Mapped[str] = mapped_column(Text)
    train_no: Mapped[str] = mapped_column(Text)  # OPMS carId, the train number

    # Stored in UTC, shown in Hong Kong Time [architecture §11.3].
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # The operating day ends at the data cut-off (no earlier than 1 AM), not at midnight
    # [PS §4.5.9.1].
    operating_day: Mapped[date] = mapped_column(Date)

    # Location as OPMS reports it. The formats and units are not yet confirmed by NANNAR, so
    # these stay free text or plain numbers until they are.
    track: Mapped[str | None] = mapped_column(Text)  # direction
    fault_section: Mapped[str | None] = mapped_column(Text)
    station: Mapped[str | None] = mapped_column(Text)  # Previous station
    next_station: Mapped[str | None] = mapped_column(Text)  # Next station
    distance_from_last_station: Mapped[Decimal | None] = mapped_column(Numeric)
    chainage: Mapped[Decimal | None] = mapped_column(
        Numeric
    )  # metres, worked out: see services/alarms/chainage
    speed: Mapped[Decimal | None] = mapped_column(Numeric)
    # The nearest equipment on the same track, not what caused the alarm: see
    # services/alarms/equipment. The distance is in metres along the track.
    equipment_name: Mapped[str | None] = mapped_column(Text)
    equipment_kind: Mapped[str | None] = mapped_column(Text)
    equipment_distance: Mapped[Decimal | None] = mapped_column(Numeric)

    fault_item: Mapped[str | None] = mapped_column(Text)  # faulty equipment
    fault_type: Mapped[str | None] = mapped_column(Text)
    fault_value: Mapped[Decimal | None] = mapped_column(Numeric)
    fault_unit: Mapped[str | None] = mapped_column(Text)  # the unit of fault_value
    grade: Mapped[str | None] = mapped_column(Text)  # OPMS faultGrande
    opms_state: Mapped[str | None] = mapped_column(Text)

    # Demo only: the folder the clip was filed under (Overlap, Neutral Section, ...).
    context_label: Mapped[str | None] = mapped_column(Text)

    # True when all four files (left and right, image and video) are present.
    media_complete: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    verification_status: Mapped[str] = mapped_column(Text, server_default=text("'unverified'"))

    # The record exactly as the source sent it, so alarms can be rebuilt if a mapping changes.
    raw_record: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), server_onupdate=FetchedValue()
    )

    # The database deletes the files' rows with the alarm (ON DELETE CASCADE); passive_deletes
    # leaves that to it instead of loading them first.
    media: Mapped[list["MediaFile"]] = relationship(
        back_populates="alarm",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="(MediaFile.camera, MediaFile.kind)",
    )

    __table_args__ = (
        CheckConstraint(sql_in("source", SOURCES), name="source"),
        CheckConstraint(
            "char_length(source_alarm_id) BETWEEN 1 AND 64", name="source_alarm_id_len"
        ),
        CheckConstraint(
            sql_in("verification_status", VERIFICATION_STATUSES), name="verification_status"
        ),
        CheckConstraint(
            "distance_from_last_station IS NULL OR distance_from_last_station >= 0",
            name="distance_nonneg",
        ),
        CheckConstraint("speed IS NULL OR speed >= 0", name="speed_nonneg"),
        CheckConstraint("jsonb_typeof(raw_record) = 'object'", name="raw_record_object"),
        CheckConstraint("updated_at >= created_at", name="updated_after_created"),
        ForeignKeyConstraint(
            ["line_code", "train_no"],
            ["trains.line_code", "trains.opms_train_no"],
            name="fk_alarms_line_code_train_no_trains",
            ondelete="RESTRICT",
            onupdate="CASCADE",
        ),
        # Re-importing the same alarm updates it instead of adding a copy. faultId may only be
        # unique within a line, so the line is part of the key.
        UniqueConstraint(
            "source",
            "line_code",
            "source_alarm_id",
            name="uq_alarms_source_line_code_source_alarm_id",
        ),
        # The alarm queue: newest first, with keyset paging on (occurred_at, id).
        Index("ix_alarms_occurred_at_id", text("occurred_at DESC"), text("id DESC")),
        Index("ix_alarms_line_code_operating_day", "line_code", "operating_day"),
        # "Next unverified": the oldest unverified alarm.
        Index(
            "ix_alarms_unverified_occurred_at",
            "occurred_at",
            postgresql_where=text("verification_status = 'unverified'"),
        ),
    )

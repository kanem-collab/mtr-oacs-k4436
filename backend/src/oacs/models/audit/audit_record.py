"""One change, with the values before and after it [architecture §5.3, §9.1]."""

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
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from oacs.core.db import Base


class AuditRecord(Base):
    __tablename__ = "audit_records"

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    # Exactly one of these did it.
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT")
    )
    system_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("connected_systems.id", ondelete="RESTRICT")
    )
    action: Mapped[str] = mapped_column(Text)  # "alarm.labelled", "class_list.created" ...
    # Not a foreign key: the record outlives what it describes.
    entity_type: Mapped[str] = mapped_column(Text)
    entity_id: Mapped[str] = mapped_column(Text)
    before: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    after: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    request_id: Mapped[str | None] = mapped_column(Text)

    __table_args__ = (
        CheckConstraint("num_nonnulls(user_id, system_id) = 1", name="one_actor"),
        CheckConstraint("char_length(action) BETWEEN 1 AND 64", name="action_len"),
        CheckConstraint("char_length(request_id) <= 64", name="request_id_len"),
        Index("ix_audit_records_entity", "entity_type", "entity_id", text("id DESC")),
        Index("ix_audit_records_user_id_occurred_at", "user_id", text("occurred_at DESC")),
        Index("ix_audit_records_occurred_at_brin", "occurred_at", postgresql_using="brin"),
    )

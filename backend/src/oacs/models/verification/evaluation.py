"""How each model version did on the held-out test set."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, Float, Index, Integer, Text, func, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from oacs.core.db import Base, sql_in
from oacs.models.verification._common import MODEL_TYPES


class ModelEvaluation(Base):
    """One test of one model version. Testing a version again adds a row."""

    __tablename__ = "model_evaluations"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid()
    )
    model_name: Mapped[str] = mapped_column(Text)
    model_version: Mapped[str] = mapped_column(Text)
    model_type: Mapped[str] = mapped_column(Text)
    dataset_note: Mapped[str] = mapped_column(Text, server_default=text("''"))
    preliminary: Mapped[bool] = mapped_column(server_default=text("false"))
    spark_f1: Mapped[float] = mapped_column(Float)
    spark_map50: Mapped[float] = mapped_column(Float)
    ohl_f1: Mapped[float] = mapped_column(Float)
    ohl_map50: Mapped[float] = mapped_column(Float)
    target_images_per_class: Mapped[int] = mapped_column(Integer)
    # Kept as sent: a result is read whole, and keeps the class names it was tested with.
    per_class: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    right_wrong: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )

    __table_args__ = (
        CheckConstraint(sql_in("model_type", MODEL_TYPES), name="model_type"),
        CheckConstraint("char_length(model_name) BETWEEN 1 AND 100", name="model_name_len"),
        CheckConstraint("char_length(model_version) BETWEEN 1 AND 100", name="model_version_len"),
        CheckConstraint(
            "spark_f1 BETWEEN 0 AND 1 AND spark_map50 BETWEEN 0 AND 1 "
            "AND ohl_f1 BETWEEN 0 AND 1 AND ohl_map50 BETWEEN 0 AND 1",
            name="scores",
        ),
        CheckConstraint("target_images_per_class > 0", name="target_positive"),
        Index("ix_model_evaluations_created_at", text("created_at DESC")),
    )

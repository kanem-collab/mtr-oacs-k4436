"""A video clip or image of an alarm. The file lives in storage; this row records where."""

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    LargeBinary,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from oacs.core.db import Base, sql_in
from oacs.models.alarms._common import CAMERAS, MEDIA_KINDS, SHA256_BYTES, SPECTRUMS, VARIANTS

if TYPE_CHECKING:
    from oacs.models.alarms.alarm import Alarm


class MediaFile(Base):
    __tablename__ = "media_files"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=func.gen_random_uuid(),
    )
    # A file belongs to its alarm and goes with it.
    alarm_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("alarms.id", ondelete="CASCADE")
    )
    kind: Mapped[str] = mapped_column(Text)
    camera: Mapped[str] = mapped_column(Text)
    spectrum: Mapped[str] = mapped_column(Text, server_default=text("'visible'"))
    variant: Mapped[str] = mapped_column(Text, server_default=text("'original'"))

    # Path within the storage backend: relative to the data folder locally, the object key on S3.
    storage_key: Mapped[str] = mapped_column(Text)
    content_type: Mapped[str] = mapped_column(Text)
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    sha256: Mapped[bytes | None] = mapped_column(LargeBinary)

    duration_ms: Mapped[int | None] = mapped_column(Integer)  # video only
    width: Mapped[int | None] = mapped_column(Integer)
    height: Mapped[int | None] = mapped_column(Integer)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    alarm: Mapped["Alarm"] = relationship(back_populates="media")

    __table_args__ = (
        CheckConstraint(sql_in("kind", MEDIA_KINDS), name="kind"),
        CheckConstraint(sql_in("camera", CAMERAS), name="camera"),
        CheckConstraint(sql_in("spectrum", SPECTRUMS), name="spectrum"),
        CheckConstraint(sql_in("variant", VARIANTS), name="variant"),
        # No leading slash and no "..": a key can never point outside the storage root.
        CheckConstraint(
            "char_length(storage_key) BETWEEN 1 AND 1024 "
            "AND storage_key !~ '^/' AND storage_key !~ '(^|/)\\.\\.(/|$)'",
            name="storage_key_safe",
        ),
        CheckConstraint(r"content_type ~ '^(image|video)/[A-Za-z0-9.+-]+$'", name="content_type"),
        # A zero-byte file is treated as missing and gets no row.
        CheckConstraint("size_bytes > 0", name="size_bytes_pos"),
        CheckConstraint(
            f"sha256 IS NULL OR octet_length(sha256) = {SHA256_BYTES}", name="sha256_len"
        ),
        CheckConstraint("duration_ms IS NULL OR duration_ms >= 0", name="duration_nonneg"),
        CheckConstraint("duration_ms IS NULL OR kind = 'video'", name="duration_video_only"),
        CheckConstraint("width IS NULL OR width > 0", name="width_pos"),
        CheckConstraint("height IS NULL OR height > 0", name="height_pos"),
        UniqueConstraint("storage_key"),
        UniqueConstraint(
            "alarm_id",
            "kind",
            "camera",
            "spectrum",
            "variant",
            name="uq_media_files_alarm_id_kind_camera_spectrum_variant",
        ),
    )

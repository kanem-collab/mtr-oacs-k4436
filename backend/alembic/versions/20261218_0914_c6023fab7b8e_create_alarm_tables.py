"""Create the alarm tables: lines, trains, alarms and media_files.

Also attaches the shared updated_at trigger to alarms (see oacs.models.alarms). Creates tables
only: no rows are inserted.

Revision ID: c6023fab7b8e
Revises: 29e071edba18
Create Date: 2026-12-18 09:14:02.569824+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "c6023fab7b8e"
down_revision: str | None = "29e071edba18"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "lines",
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("opms_line_id", sa.Text(), nullable=False),
        sa.CheckConstraint("code ~ '^[a-z][a-z0-9]{1,15}$'", name=op.f("ck_lines_code_format")),
        sa.CheckConstraint(
            "char_length(name) BETWEEN 1 AND 128 AND name = btrim(name)",
            name=op.f("ck_lines_name_len"),
        ),
        sa.CheckConstraint(
            "char_length(opms_line_id) BETWEEN 1 AND 32", name=op.f("ck_lines_opms_line_id_len")
        ),
        sa.PrimaryKeyConstraint("code", name=op.f("pk_lines")),
        sa.UniqueConstraint("opms_line_id", name=op.f("uq_lines_opms_line_id")),
    )
    op.create_table(
        "trains",
        sa.Column("line_code", sa.Text(), nullable=False),
        sa.Column("opms_train_no", sa.Text(), nullable=False),
        sa.CheckConstraint(
            "opms_train_no ~ '^[A-Za-z0-9_-]{1,32}$'", name=op.f("ck_trains_opms_train_no_format")
        ),
        sa.ForeignKeyConstraint(
            ["line_code"],
            ["lines.code"],
            name=op.f("fk_trains_line_code_lines"),
            onupdate="CASCADE",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("line_code", "opms_train_no", name=op.f("pk_trains")),
    )
    op.create_table(
        "alarms",
        sa.Column("id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("source_alarm_id", sa.Text(), nullable=False),
        sa.Column("line_code", sa.Text(), nullable=False),
        sa.Column("train_no", sa.Text(), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("operating_day", sa.Date(), nullable=False),
        sa.Column("track", sa.Text(), nullable=True),
        sa.Column("fault_section", sa.Text(), nullable=True),
        sa.Column("distance_from_last_station", sa.Numeric(), nullable=True),
        sa.Column("speed", sa.Numeric(), nullable=True),
        sa.Column("fault_item", sa.Text(), nullable=True),
        sa.Column("fault_type", sa.Text(), nullable=True),
        sa.Column("fault_value", sa.Numeric(), nullable=True),
        sa.Column("fault_unit", sa.Text(), nullable=True),
        sa.Column("grade", sa.Text(), nullable=True),
        sa.Column("opms_state", sa.Text(), nullable=True),
        sa.Column("context_label", sa.Text(), nullable=True),
        sa.Column("media_complete", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column(
            "verification_status", sa.Text(), server_default=sa.text("'unverified'"), nullable=False
        ),
        sa.Column(
            "raw_record",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "jsonb_typeof(raw_record) = 'object'", name=op.f("ck_alarms_raw_record_object")
        ),
        sa.CheckConstraint("source IN ('opms', 'demo')", name=op.f("ck_alarms_source")),
        sa.CheckConstraint(
            "verification_status IN ('unverified', 'in_review', 'verified', 'follow_up', 'closed')",
            name=op.f("ck_alarms_verification_status"),
        ),
        sa.CheckConstraint(
            "char_length(source_alarm_id) BETWEEN 1 AND 64",
            name=op.f("ck_alarms_source_alarm_id_len"),
        ),
        sa.CheckConstraint(
            "distance_from_last_station IS NULL OR distance_from_last_station >= 0",
            name=op.f("ck_alarms_distance_nonneg"),
        ),
        sa.CheckConstraint("speed IS NULL OR speed >= 0", name=op.f("ck_alarms_speed_nonneg")),
        sa.CheckConstraint(
            "updated_at >= created_at", name=op.f("ck_alarms_updated_after_created")
        ),
        sa.ForeignKeyConstraint(
            ["line_code", "train_no"],
            ["trains.line_code", "trains.opms_train_no"],
            name="fk_alarms_line_code_train_no_trains",
            onupdate="CASCADE",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_alarms")),
        sa.UniqueConstraint(
            "source",
            "line_code",
            "source_alarm_id",
            name="uq_alarms_source_line_code_source_alarm_id",
        ),
    )
    op.create_index(
        "ix_alarms_line_code_operating_day", "alarms", ["line_code", "operating_day"], unique=False
    )
    op.create_index(
        "ix_alarms_occurred_at_id",
        "alarms",
        [sa.literal_column("occurred_at DESC"), sa.literal_column("id DESC")],
        unique=False,
    )
    op.create_index(
        "ix_alarms_unverified_occurred_at",
        "alarms",
        ["occurred_at"],
        unique=False,
        postgresql_where=sa.text("verification_status = 'unverified'"),
    )
    op.create_table(
        "media_files",
        sa.Column("id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("alarm_id", sa.UUID(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("camera", sa.Text(), nullable=False),
        sa.Column("spectrum", sa.Text(), server_default=sa.text("'visible'"), nullable=False),
        sa.Column("variant", sa.Text(), server_default=sa.text("'original'"), nullable=False),
        sa.Column("storage_key", sa.Text(), nullable=False),
        sa.Column("content_type", sa.Text(), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("sha256", sa.LargeBinary(), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("width", sa.Integer(), nullable=True),
        sa.Column("height", sa.Integer(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("camera IN ('left', 'right')", name=op.f("ck_media_files_camera")),
        sa.CheckConstraint(
            "char_length(storage_key) BETWEEN 1 AND 1024 "
            "AND storage_key !~ '^/' AND storage_key !~ '(^|/)\\.\\.(/|$)'",
            name=op.f("ck_media_files_storage_key_safe"),
        ),
        sa.CheckConstraint(
            "content_type ~ '^(image|video)/[A-Za-z0-9.+-]+$'",
            name=op.f("ck_media_files_content_type"),
        ),
        sa.CheckConstraint(
            "duration_ms IS NULL OR kind = 'video'", name=op.f("ck_media_files_duration_video_only")
        ),
        sa.CheckConstraint("kind IN ('image', 'video')", name=op.f("ck_media_files_kind")),
        sa.CheckConstraint(
            "spectrum IN ('visible', 'infrared')", name=op.f("ck_media_files_spectrum")
        ),
        sa.CheckConstraint(
            "variant IN ('original', 'browser')", name=op.f("ck_media_files_variant")
        ),
        sa.CheckConstraint(
            "duration_ms IS NULL OR duration_ms >= 0", name=op.f("ck_media_files_duration_nonneg")
        ),
        sa.CheckConstraint("height IS NULL OR height > 0", name=op.f("ck_media_files_height_pos")),
        sa.CheckConstraint(
            "sha256 IS NULL OR octet_length(sha256) = 32", name=op.f("ck_media_files_sha256_len")
        ),
        sa.CheckConstraint("size_bytes > 0", name=op.f("ck_media_files_size_bytes_pos")),
        sa.CheckConstraint("width IS NULL OR width > 0", name=op.f("ck_media_files_width_pos")),
        sa.ForeignKeyConstraint(
            ["alarm_id"],
            ["alarms.id"],
            name=op.f("fk_media_files_alarm_id_alarms"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_media_files")),
        sa.UniqueConstraint(
            "alarm_id",
            "kind",
            "camera",
            "spectrum",
            "variant",
            name="uq_media_files_alarm_id_kind_camera_spectrum_variant",
        ),
        sa.UniqueConstraint("storage_key", name=op.f("uq_media_files_storage_key")),
    )
    # oacs_set_updated_at() was created by the auth migration.
    op.execute(
        "CREATE TRIGGER alarms_set_updated_at BEFORE UPDATE ON alarms "
        "FOR EACH ROW EXECUTE FUNCTION oacs_set_updated_at()"
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER alarms_set_updated_at ON alarms")
    op.drop_table("media_files")
    op.drop_index(
        "ix_alarms_unverified_occurred_at",
        table_name="alarms",
        postgresql_where=sa.text("verification_status = 'unverified'"),
    )
    op.drop_index("ix_alarms_occurred_at_id", table_name="alarms")
    op.drop_index("ix_alarms_line_code_operating_day", table_name="alarms")
    op.drop_table("alarms")
    op.drop_table("trains")
    op.drop_table("lines")

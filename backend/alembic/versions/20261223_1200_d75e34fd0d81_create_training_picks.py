"""Create the training data tables: what administrators decide about verified alarms, and the
Label Studio tasks of those sent for training.

Revision ID: d75e34fd0d81
Revises: d6200fa27d91
Create Date: 2026-12-23 12:00:00.000000+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "d75e34fd0d81"
down_revision: str | None = "d6200fa27d91"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "training_picks",
        sa.Column("id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("alarm_id", sa.UUID(), nullable=False),
        sa.Column("label_id", sa.BigInteger(), nullable=False),
        sa.Column("purpose", sa.Text(), nullable=False),
        sa.Column("decided_by", sa.UUID(), nullable=False),
        sa.Column(
            "decided_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "purpose IN ('training', 'test', 'hold', 'skip')",
            name=op.f("ck_training_picks_purpose"),
        ),
        sa.ForeignKeyConstraint(
            ["alarm_id"],
            ["alarms.id"],
            name=op.f("fk_training_picks_alarm_id_alarms"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["label_id"],
            ["labels.id"],
            name=op.f("fk_training_picks_label_id_labels"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["decided_by"],
            ["users.id"],
            name=op.f("fk_training_picks_decided_by_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_training_picks")),
        sa.UniqueConstraint("alarm_id", name=op.f("uq_training_picks_alarm_id")),
    )
    op.create_table(
        "training_tasks",
        sa.Column("id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("pick_id", sa.UUID(), nullable=False),
        sa.Column("media_id", sa.UUID(), nullable=False),
        sa.Column("camera", sa.Text(), nullable=False),
        sa.Column("project_id", sa.Integer(), nullable=False),
        sa.Column("task_id", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "result", postgresql.JSONB(none_as_null=True, astext_type=sa.Text()), nullable=True
        ),
        sa.Column("annotated_by", sa.Text(), nullable=True),
        sa.Column("annotated_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("camera IN ('left', 'right')", name=op.f("ck_training_tasks_camera")),
        sa.ForeignKeyConstraint(
            ["pick_id"],
            ["training_picks.id"],
            name=op.f("fk_training_tasks_pick_id_training_picks"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["media_id"],
            ["media_files.id"],
            name=op.f("fk_training_tasks_media_id_media_files"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_training_tasks")),
        sa.UniqueConstraint("task_id", name=op.f("uq_training_tasks_task_id")),
        sa.UniqueConstraint("pick_id", "camera", name="uq_training_tasks_pick_id_camera"),
    )


def downgrade() -> None:
    op.drop_table("training_tasks")
    op.drop_table("training_picks")

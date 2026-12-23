"""Create the training settings: how many similar held alarms a class needs before release.

Revision ID: 55121113e4a8
Revises: ffa2ec2062c9
Create Date: 2026-12-23 18:00:00.000000+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "55121113e4a8"
down_revision: str | None = "ffa2ec2062c9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "training_settings",
        sa.Column("id", sa.SmallInteger(), server_default=sa.text("1"), nullable=False),
        sa.Column("hold_threshold", sa.Integer(), server_default=sa.text("8"), nullable=False),
        sa.Column("updated_by", sa.UUID(), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("id = 1", name=op.f("ck_training_settings_one_row")),
        sa.CheckConstraint(
            "hold_threshold BETWEEN 8 AND 10", name=op.f("ck_training_settings_hold_threshold")
        ),
        sa.ForeignKeyConstraint(
            ["updated_by"],
            ["users.id"],
            name=op.f("fk_training_settings_updated_by_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_training_settings")),
    )
    op.execute("INSERT INTO training_settings (id) VALUES (1)")


def downgrade() -> None:
    op.drop_table("training_settings")

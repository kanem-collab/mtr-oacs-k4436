"""Create equipment, and add the nearest equipment to alarms.

Revision ID: a94b6e02c7d1
Revises: 5e8c1d7f3a26
Create Date: 2026-12-22 19:00:00.000000+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a94b6e02c7d1"
down_revision: str | None = "5e8c1d7f3a26"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "equipment",
        sa.Column("id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("line_code", sa.Text(), nullable=False),
        sa.Column("track", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("begins_at", sa.Numeric(), nullable=False),
        sa.Column("ends_at", sa.Numeric(), nullable=False),
        sa.Column("source_file", sa.Text(), nullable=False),
        sa.CheckConstraint("track IN ('UP', 'DN')", name=op.f("ck_equipment_track")),
        sa.CheckConstraint("begins_at BETWEEN 0 AND ends_at", name=op.f("ck_equipment_extent")),
        sa.ForeignKeyConstraint(
            ["line_code"],
            ["lines.code"],
            name=op.f("fk_equipment_line_code_lines"),
            onupdate="CASCADE",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_equipment")),
        sa.UniqueConstraint("line_code", "track", "name", name=op.f("uq_equipment_line_code")),
    )
    op.add_column("alarms", sa.Column("equipment_name", sa.Text(), nullable=True))
    op.add_column("alarms", sa.Column("equipment_kind", sa.Text(), nullable=True))
    op.add_column("alarms", sa.Column("equipment_distance", sa.Numeric(), nullable=True))


def downgrade() -> None:
    op.drop_column("alarms", "equipment_distance")
    op.drop_column("alarms", "equipment_kind")
    op.drop_column("alarms", "equipment_name")
    op.drop_table("equipment")

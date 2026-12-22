"""Create station_chainages: where each station is along a line's track.

Revision ID: 5e8c1d7f3a26
Revises: c17a5f0e82bd
Create Date: 2026-12-22 18:00:00.000000+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "5e8c1d7f3a26"
down_revision: str | None = "c17a5f0e82bd"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "station_chainages",
        sa.Column("line_code", sa.Text(), nullable=False),
        sa.Column("track", sa.Text(), nullable=False),
        sa.Column("station", sa.Text(), nullable=False),
        sa.Column("station_code", sa.Text(), nullable=False),
        sa.Column("midpoint", sa.Numeric(), nullable=False),
        sa.Column("source_file", sa.Text(), nullable=False),
        sa.CheckConstraint("track IN ('UP', 'DN')", name=op.f("ck_station_chainages_track")),
        sa.CheckConstraint("midpoint >= 0", name=op.f("ck_station_chainages_midpoint_nonneg")),
        sa.ForeignKeyConstraint(
            ["line_code"],
            ["lines.code"],
            name=op.f("fk_station_chainages_line_code_lines"),
            onupdate="CASCADE",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("line_code", "track", "station", name=op.f("pk_station_chainages")),
    )


def downgrade() -> None:
    op.drop_table("station_chainages")

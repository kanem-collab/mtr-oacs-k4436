"""Add lines.data_cutoff: when each line's operating day ends, Hong Kong time.

Revision ID: 4d2f8a6c19e5
Revises: cf216a16ad8b
Create Date: 2026-12-22 15:00:00.000000+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "4d2f8a6c19e5"
down_revision: str | None = "cf216a16ad8b"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "lines",
        sa.Column("data_cutoff", sa.Time(), server_default=sa.text("'01:00'"), nullable=False),
    )
    op.create_check_constraint(
        op.f("ck_lines_data_cutoff_range"), "lines", "data_cutoff BETWEEN '01:00' AND '12:00'"
    )


def downgrade() -> None:
    op.drop_column("lines", "data_cutoff")

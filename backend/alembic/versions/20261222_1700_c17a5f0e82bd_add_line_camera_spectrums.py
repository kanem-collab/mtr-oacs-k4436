"""Add lines.left_spectrum and right_spectrum: what each camera on the line's trains records.

Revision ID: c17a5f0e82bd
Revises: 9b3e7d15a0c4
Create Date: 2026-12-22 17:00:00.000000+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c17a5f0e82bd"
down_revision: str | None = "9b3e7d15a0c4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

COLUMNS = ("left_spectrum", "right_spectrum")


def upgrade() -> None:
    for column in COLUMNS:
        op.add_column(
            "lines",
            sa.Column(column, sa.Text(), server_default=sa.text("'visible'"), nullable=False),
        )
        op.create_check_constraint(
            op.f(f"ck_lines_{column}"), "lines", f"{column} IN ('visible', 'infrared')"
        )


def downgrade() -> None:
    for column in COLUMNS:
        op.drop_column("lines", column)

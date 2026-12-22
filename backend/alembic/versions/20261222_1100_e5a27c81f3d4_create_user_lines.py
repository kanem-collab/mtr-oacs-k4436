"""Create user_lines: the lines each user covers.

Creates the table only. Nobody is assigned until MTR says which staff cover each line.

Revision ID: e5a27c81f3d4
Revises: c94e0d7a5b16
Create Date: 2026-12-22 11:00:00.000000+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "e5a27c81f3d4"
down_revision: str | None = "c94e0d7a5b16"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "user_lines",
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("line_code", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_user_lines_user_id_users"), ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["line_code"],
            ["lines.code"],
            name=op.f("fk_user_lines_line_code_lines"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("user_id", "line_code", name=op.f("pk_user_lines")),
    )
    op.create_index("ix_user_lines_line_code", "user_lines", ["line_code"])


def downgrade() -> None:
    op.drop_table("user_lines")

"""Add sessions.auth_method: whether the user signed in with a password or single sign-on.

Revision ID: d81c5e92f7b0
Revises: a3f86b1d5c27
Create Date: 2026-12-22 13:00:00.000000+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d81c5e92f7b0"
down_revision: str | None = "a3f86b1d5c27"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "sessions",
        sa.Column("auth_method", sa.Text(), server_default=sa.text("'password'"), nullable=False),
    )
    op.create_check_constraint(
        op.f("ck_sessions_auth_method"), "sessions", "auth_method IN ('password', 'sso')"
    )


def downgrade() -> None:
    op.drop_column("sessions", "auth_method")

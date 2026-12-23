"""add detection review reason

Revision ID: cb221ab02bd3
Revises: 43177d5d0cb4
Create Date: 2026-12-23 11:25:19.705570+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "cb221ab02bd3"
down_revision: str | None = "43177d5d0cb4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("detection_reviews", sa.Column("reason", sa.Text(), nullable=True))
    op.create_check_constraint(
        op.f("ck_detection_reviews_reason"),
        "detection_reviews",
        "reason IN ('wrong_box', 'wrong_class', 'false_positive')",
    )
    op.create_check_constraint(
        op.f("ck_detection_reviews_reason_if_incorrect"),
        "detection_reviews",
        "reason IS NULL OR verdict = 'incorrect'",
    )


def downgrade() -> None:
    op.drop_column("detection_reviews", "reason")

"""Create collection_runs: each attempt to collect a day from OPMS, and its counts.

Revision ID: 9b3e7d15a0c4
Revises: 4d2f8a6c19e5
Create Date: 2026-12-22 16:00:00.000000+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "9b3e7d15a0c4"
down_revision: str | None = "4d2f8a6c19e5"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "collection_runs",
        sa.Column("id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("line_code", sa.Text(), nullable=False),
        sa.Column("operating_day", sa.Date(), nullable=False),
        sa.Column("status", sa.Text(), server_default=sa.text("'running'"), nullable=False),
        sa.Column(
            "started_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("opms_count", sa.Integer(), nullable=True),
        sa.Column("saved_count", sa.Integer(), nullable=True),
        sa.Column("clip_count", sa.Integer(), nullable=True),
        sa.Column("clip_minimum", sa.Integer(), nullable=False),
        sa.Column(
            "problems",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('running', 'complete', 'incomplete', 'failed')",
            name=op.f("ck_collection_runs_status"),
        ),
        sa.CheckConstraint(
            "(status = 'running') = (finished_at IS NULL)", name=op.f("ck_collection_runs_finished")
        ),
        sa.CheckConstraint(
            "jsonb_typeof(problems) = 'array'", name=op.f("ck_collection_runs_problems_array")
        ),
        sa.ForeignKeyConstraint(
            ["line_code"],
            ["lines.code"],
            name=op.f("fk_collection_runs_line_code_lines"),
            onupdate="CASCADE",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_collection_runs")),
    )
    op.create_index(
        "ix_collection_runs_line_code_operating_day",
        "collection_runs",
        ["line_code", "operating_day", sa.literal_column("started_at DESC")],
    )


def downgrade() -> None:
    op.drop_table("collection_runs")

"""Create connected_systems, system_permissions and system_keys, and systems.manage.

Creates no systems: an administrator registers each one and hands over its key.

Revision ID: a3f86b1d5c27
Revises: e5a27c81f3d4
Create Date: 2026-12-22 12:00:00.000000+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a3f86b1d5c27"
down_revision: str | None = "e5a27c81f3d4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "connected_systems",
        sa.Column("id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), server_default=sa.text("''"), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("created_by", sa.UUID(), nullable=True),
        sa.CheckConstraint(
            "char_length(name) BETWEEN 1 AND 64", name=op.f("ck_connected_systems_name_len")
        ),
        sa.CheckConstraint(
            "char_length(description) <= 500", name=op.f("ck_connected_systems_description_len")
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
            name=op.f("fk_connected_systems_created_by_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_connected_systems")),
    )
    op.create_index(
        "uq_connected_systems_name_lower",
        "connected_systems",
        [sa.literal_column("lower(name)")],
        unique=True,
    )
    op.create_table(
        "system_permissions",
        sa.Column("system_id", sa.UUID(), nullable=False),
        sa.Column("permission_code", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(
            ["system_id"],
            ["connected_systems.id"],
            name=op.f("fk_system_permissions_system_id_connected_systems"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["permission_code"],
            ["permissions.code"],
            name=op.f("fk_system_permissions_permission_code_permissions"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("system_id", "permission_code", name=op.f("pk_system_permissions")),
    )
    op.create_index(
        "ix_system_permissions_permission_code", "system_permissions", ["permission_code"]
    )
    op.create_table(
        "system_keys",
        sa.Column("id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("system_id", sa.UUID(), nullable=False),
        sa.Column("key_hash", sa.LargeBinary(), nullable=False),
        sa.Column("prefix", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("octet_length(key_hash) = 32", name=op.f("ck_system_keys_key_hash_len")),
        sa.CheckConstraint(
            "expires_at > created_at", name=op.f("ck_system_keys_expires_after_created")
        ),
        sa.ForeignKeyConstraint(
            ["system_id"],
            ["connected_systems.id"],
            name=op.f("fk_system_keys_system_id_connected_systems"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_system_keys")),
        sa.UniqueConstraint("key_hash", name=op.f("uq_system_keys_key_hash")),
    )
    op.create_index("ix_system_keys_system_id", "system_keys", ["system_id"])

    op.execute(
        "INSERT INTO permissions (code, description) "
        "VALUES ('systems.manage', 'Register connected systems and their keys')"
    )
    op.execute(
        "INSERT INTO role_permissions (role_code, permission_code) "
        "SELECT code, 'systems.manage' FROM roles WHERE code IN ('superadmin', 'admin')"
    )


def downgrade() -> None:
    """Every connected system and key is lost: they stop working at once."""
    op.execute("ALTER TABLE role_permissions DISABLE TRIGGER role_permissions_protect")
    op.execute("DELETE FROM role_permissions WHERE permission_code = 'systems.manage'")
    op.execute("ALTER TABLE role_permissions ENABLE TRIGGER role_permissions_protect")
    op.execute("DELETE FROM permissions WHERE code = 'systems.manage'")
    op.drop_table("system_keys")
    op.drop_table("system_permissions")
    op.drop_table("connected_systems")

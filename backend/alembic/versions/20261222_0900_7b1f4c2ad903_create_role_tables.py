"""Create roles, permissions, role_permissions and user_roles; seed superadmin and admin.

Existing accounts become admins, so nobody loses access when permission checks start. Make the
first superadmin with ``oacs grant-role``.

Revision ID: 7b1f4c2ad903
Revises: c6023fab7b8e
Create Date: 2026-12-22 09:00:00.000000+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "7b1f4c2ad903"
down_revision: str | None = "c6023fab7b8e"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# A copy, not an import: a migration must keep doing the same thing as the code changes.
PERMISSIONS = {
    "alarms.view": "See alarms, their video and images",
    "alarms.review": "Label alarms, give verdicts and comment",
    "alarms.delete": "Delete an event and its labels",
    "dashboard.view": "See dashboards, model accuracy and activity",
    "data.export": "Export data",
    "data.import": "Upload media and import events into the alarm queue",
    "ml.view": "See AI runs, retraining status and held events",
    "ml.run": "Run AI detection",
    "ml.train": "Start and schedule retraining, and manage held events",
    "users.manage": "Create, disable and reset users, and assign roles",
    "roles.manage": "Create, change and delete roles",
    "audit.view": "See the audit log",
    "demo.maintain": "Reset, clear, reload and rescan the demo data",
}
SUPERADMIN_ONLY = {"demo.maintain"}


def upgrade() -> None:
    roles = op.create_table(
        "roles",
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), server_default=sa.text("''"), nullable=False),
        sa.Column("is_protected", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("code ~ '^[a-z][a-z0-9_]{1,31}$'", name=op.f("ck_roles_code_format")),
        sa.CheckConstraint(
            "char_length(name) BETWEEN 1 AND 64 AND name = btrim(name)",
            name=op.f("ck_roles_name_len"),
        ),
        sa.CheckConstraint(
            "char_length(description) <= 500", name=op.f("ck_roles_description_len")
        ),
        sa.PrimaryKeyConstraint("code", name=op.f("pk_roles")),
    )
    op.create_index("uq_roles_name_lower", "roles", [sa.literal_column("lower(name)")], unique=True)
    permissions = op.create_table(
        "permissions",
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.CheckConstraint(r"code ~ '^[a-z_]+\.[a-z_]+$'", name=op.f("ck_permissions_code_format")),
        sa.PrimaryKeyConstraint("code", name=op.f("pk_permissions")),
    )
    role_permissions = op.create_table(
        "role_permissions",
        sa.Column("role_code", sa.Text(), nullable=False),
        sa.Column("permission_code", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(
            ["role_code"],
            ["roles.code"],
            name=op.f("fk_role_permissions_role_code_roles"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["permission_code"],
            ["permissions.code"],
            name=op.f("fk_role_permissions_permission_code_permissions"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("role_code", "permission_code", name=op.f("pk_role_permissions")),
    )
    op.create_table(
        "user_roles",
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("role_code", sa.Text(), nullable=False),
        sa.Column(
            "granted_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_user_roles_user_id_users"), ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["role_code"],
            ["roles.code"],
            name=op.f("fk_user_roles_role_code_roles"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("user_id", "role_code", name=op.f("pk_user_roles")),
    )
    op.create_index("ix_user_roles_role_code", "user_roles", ["role_code"])

    op.bulk_insert(
        roles,
        [
            {
                "code": "superadmin",
                "name": "Superadmin",
                "description": "System owner: every permission, for support and recovery",
                "is_protected": True,
            },
            {
                "code": "admin",
                "name": "Administrator",
                "description": "Runs the platform: users, roles, data and models",
                "is_protected": False,
            },
        ],
    )
    op.bulk_insert(permissions, [{"code": c, "description": d} for c, d in PERMISSIONS.items()])
    op.bulk_insert(
        role_permissions,
        [{"role_code": "superadmin", "permission_code": c} for c in PERMISSIONS]
        + [
            {"role_code": "admin", "permission_code": c}
            for c in PERMISSIONS
            if c not in SUPERADMIN_ONLY
        ],
    )
    op.execute(
        "INSERT INTO user_roles (user_id, role_code) "
        "SELECT id, 'admin' FROM users WHERE deleted_at IS NULL"
    )

    # oacs_set_updated_at() was created by the auth migration.
    op.execute(
        "CREATE TRIGGER roles_set_updated_at BEFORE UPDATE ON roles "
        "FOR EACH ROW EXECUTE FUNCTION oacs_set_updated_at()"
    )
    op.execute(
        """
        CREATE FUNCTION roles_protect() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            IF OLD.is_protected THEN
                RAISE EXCEPTION 'role % is protected', OLD.code
                    USING ERRCODE = 'restrict_violation';
            END IF;
            RETURN CASE WHEN TG_OP = 'DELETE' THEN OLD ELSE NEW END;
        END
        $$
        """
    )
    op.execute(
        "CREATE TRIGGER roles_protect BEFORE UPDATE OR DELETE ON roles "
        "FOR EACH ROW EXECUTE FUNCTION roles_protect()"
    )
    op.execute(
        """
        CREATE FUNCTION role_permissions_protect() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            IF EXISTS (SELECT 1 FROM roles WHERE code = OLD.role_code AND is_protected) THEN
                RAISE EXCEPTION 'role % is protected', OLD.role_code
                    USING ERRCODE = 'restrict_violation';
            END IF;
            RETURN CASE WHEN TG_OP = 'DELETE' THEN OLD ELSE NEW END;
        END
        $$
        """
    )
    op.execute(
        "CREATE TRIGGER role_permissions_protect BEFORE UPDATE OR DELETE ON role_permissions "
        "FOR EACH ROW EXECUTE FUNCTION role_permissions_protect()"
    )


def downgrade() -> None:
    op.drop_table("user_roles")
    op.drop_table("role_permissions")
    op.drop_table("permissions")
    op.drop_table("roles")
    op.execute("DROP FUNCTION role_permissions_protect()")
    op.execute("DROP FUNCTION roles_protect()")

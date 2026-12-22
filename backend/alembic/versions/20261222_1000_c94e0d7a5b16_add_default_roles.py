"""Add the other default roles, and activity.view for the activity log.

The roles and what they hold follow the architecture document, section 3 and Appendix B
(a proposal until the Engineer approves it).

Revision ID: c94e0d7a5b16
Revises: 7b1f4c2ad903
Create Date: 2026-12-22 10:00:00.000000+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c94e0d7a5b16"
down_revision: str | None = "7b1f4c2ad903"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ROLES = {
    "operator": (
        "Operator",
        "Reviews and labels alarms",
        ["alarms.view", "alarms.review", "dashboard.view"],
    ),
    "maintenance_engineer": (
        "Maintenance Engineer",
        "Follows up true alarms; watches trends and locations",
        [
            "alarms.view",
            "alarms.review",
            "dashboard.view",
            "activity.view",
            "data.export",
            "ml.view",
        ],
    ),
    "ml_engineer": (
        "Data / ML Engineer",
        "Trains and runs models; imports and exports data",
        [
            "alarms.view",
            "alarms.review",
            "dashboard.view",
            "activity.view",
            "data.export",
            "data.import",
            "ml.view",
            "ml.run",
            "ml.train",
        ],
    ),
    "viewer": ("Viewer", "Sees dashboards and alarms only", ["alarms.view", "dashboard.view"]),
}

_roles = sa.table("roles", sa.column("code"), sa.column("name"), sa.column("description"))
_permissions = sa.table("permissions", sa.column("code"), sa.column("description"))
_role_permissions = sa.table(
    "role_permissions", sa.column("role_code"), sa.column("permission_code")
)


def upgrade() -> None:
    op.bulk_insert(
        _permissions, [{"code": "activity.view", "description": "See who did what, and when"}]
    )
    op.execute(
        "UPDATE permissions SET description = 'See dashboards and model accuracy' "
        "WHERE code = 'dashboard.view'"
    )
    # Administrators may have deleted the admin role; superadmin is always there.
    op.execute(
        "INSERT INTO role_permissions (role_code, permission_code) "
        "SELECT code, 'activity.view' FROM roles WHERE code IN ('superadmin', 'admin')"
    )
    op.bulk_insert(
        _roles,
        [{"code": c, "name": name, "description": d} for c, (name, d, _) in ROLES.items()],
    )
    op.bulk_insert(
        _role_permissions,
        [
            {"role_code": code, "permission_code": permission}
            for code, (_, _, held) in ROLES.items()
            for permission in held
        ],
    )


def downgrade() -> None:
    """Also takes these roles away from the users who hold them."""
    codes = ", ".join(f"'{code}'" for code in ROLES)
    op.execute(f"DELETE FROM user_roles WHERE role_code IN ({codes})")  # noqa: S608
    op.execute(f"DELETE FROM roles WHERE code IN ({codes})")  # noqa: S608
    # The trigger stops superadmin losing a permission; here the permission itself goes.
    op.execute("ALTER TABLE role_permissions DISABLE TRIGGER role_permissions_protect")
    op.execute("DELETE FROM role_permissions WHERE permission_code = 'activity.view'")
    op.execute("ALTER TABLE role_permissions ENABLE TRIGGER role_permissions_protect")
    op.execute("DELETE FROM permissions WHERE code = 'activity.view'")

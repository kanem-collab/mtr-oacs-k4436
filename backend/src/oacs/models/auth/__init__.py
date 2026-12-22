"""Tables owned by the auth module, one model per file.

The database enforces the rules that protect the audit trail, so they hold whatever code
writes to these tables:

- ``users`` rows are never deleted. "Delete" sets ``deleted_at``; a trigger rejects DELETE.
- ``auth_events`` is append-only. A trigger rejects UPDATE, and rejects DELETE of rows
  younger than the 180-day retention period.
- A protected role (``superadmin``) cannot be changed, deleted or lose a permission.
- ``users.updated_at`` and ``roles.updated_at`` are maintained by triggers.

The triggers live in the migration, not in the models: SQLAlchemy cannot declare them.
"""

from oacs.models.auth.auth_event import AuthEvent
from oacs.models.auth.connected_system import ConnectedSystem, SystemKey, SystemPermission
from oacs.models.auth.role import PermissionRecord, Role, RolePermission, UserRole
from oacs.models.auth.session import Session
from oacs.models.auth.user import User
from oacs.models.auth.user_line import UserLine

__all__ = [
    "AuthEvent",
    "ConnectedSystem",
    "PermissionRecord",
    "Role",
    "RolePermission",
    "Session",
    "SystemKey",
    "SystemPermission",
    "User",
    "UserLine",
    "UserRole",
]

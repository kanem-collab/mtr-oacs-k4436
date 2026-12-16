"""Tables owned by the auth module, one model per file.

The database enforces the rules that protect the audit trail, so they hold whatever code
writes to these tables:

- ``users`` rows are never deleted. "Delete" sets ``deleted_at``; a trigger rejects DELETE.
- ``auth_events`` is append-only. A trigger rejects UPDATE, and rejects DELETE of rows
  younger than the 180-day retention period.
- ``users.updated_at`` is maintained by a trigger.

The triggers live in the migration, not in the models: SQLAlchemy cannot declare them.
"""

from oacs.modules.auth.models.auth_event import AuthEvent
from oacs.modules.auth.models.session import Session
from oacs.modules.auth.models.user import User

__all__ = ["AuthEvent", "Session", "User"]

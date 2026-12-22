"""The permissions the code checks for. A role is a set of these, stored in the database.

Check a permission, never a role name, so roles can be added or changed without touching the
routes. Adding one here also needs a migration that inserts it into ``permissions`` and grants
it to ``superadmin``; a test fails until the two match.
"""

from enum import StrEnum


class Permission(StrEnum):
    ALARMS_VIEW = "alarms.view"
    ALARMS_REVIEW = "alarms.review"
    ALARMS_DELETE = "alarms.delete"
    DASHBOARD_VIEW = "dashboard.view"
    DATA_EXPORT = "data.export"
    DATA_IMPORT = "data.import"
    ML_VIEW = "ml.view"
    ML_RUN = "ml.run"
    ML_TRAIN = "ml.train"
    # For the user, role and audit log screens; no route uses these yet.
    USERS_MANAGE = "users.manage"
    ROLES_MANAGE = "roles.manage"
    AUDIT_VIEW = "audit.view"
    # Rebuild or wipe the demo data.
    DEMO_MAINTAIN = "demo.maintain"


# Who may receive a real-time event, by the first part of its type ("alarm.labelled").
_EVENT_PERMISSIONS = {
    "alarm": Permission.ALARMS_VIEW,
    "job": Permission.ML_VIEW,
    "examples": Permission.DEMO_MAINTAIN,
}


def event_permission(event_type: str) -> Permission | None:
    """The permission needed to receive this event. None if unlisted: nobody receives it."""
    return _EVENT_PERMISSIONS.get(event_type.split(".", 1)[0])

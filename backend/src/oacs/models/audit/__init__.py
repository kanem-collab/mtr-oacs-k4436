"""The activity log: who changed what, and when. Append-only, kept for 180 days."""

from oacs.models.audit.audit_record import AuditRecord

__all__ = ["AuditRecord"]

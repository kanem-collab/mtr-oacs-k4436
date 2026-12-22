import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from oacs.models.auth import SystemKey
from oacs.services.auth.systems import DEFAULT_KEY_DAYS, MAX_KEY_DAYS, SystemDetails


class SystemKeyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    prefix: str
    created_at: datetime
    expires_at: datetime
    revoked_at: datetime | None
    last_used_at: datetime | None


class NewSystemKey(SystemKeyOut):
    # Shown only here. OACS keeps a digest and cannot show it again.
    key: str

    @classmethod
    def build(cls, record: SystemKey, key: str) -> "NewSystemKey":
        return cls(**SystemKeyOut.model_validate(record).model_dump(), key=key)


class SystemOut(BaseModel):
    id: uuid.UUID
    name: str
    description: str
    is_active: bool
    created_at: datetime
    permissions: list[str]
    keys: list[SystemKeyOut]

    @classmethod
    def build(cls, details: SystemDetails) -> "SystemOut":
        system = details.system
        return cls(
            id=system.id,
            name=system.name,
            description=system.description,
            is_active=system.is_active,
            created_at=system.created_at,
            permissions=sorted(details.permissions),
            keys=[SystemKeyOut.model_validate(k) for k in details.keys],
        )


class SystemCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    description: str = ""
    permissions: list[str] = []


class SystemUpdate(BaseModel):
    """Leave out a field to keep it. ``permissions`` replaces the whole list."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = None
    description: str | None = None
    is_active: bool | None = None
    permissions: list[str] | None = None


class SystemKeyCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    days: int = Field(default=DEFAULT_KEY_DAYS, ge=1, le=MAX_KEY_DAYS)

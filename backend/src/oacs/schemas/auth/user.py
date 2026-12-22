import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from oacs.schemas.auth.me import RoleOut
from oacs.services.auth.user_admin import UserDetails


class UserDetailsOut(BaseModel):
    id: uuid.UUID
    username: str
    display_name: str
    email: str | None
    is_active: bool
    must_change_password: bool
    # In the future: locked after failed sign-ins until then.
    locked_until: datetime | None
    last_login_at: datetime | None
    created_at: datetime
    roles: list[RoleOut]
    lines: list[str]

    @classmethod
    def build(cls, details: UserDetails) -> "UserDetailsOut":
        user = details.user
        return cls(
            id=user.id,
            username=user.username,
            display_name=user.display_name,
            email=user.email,
            is_active=user.is_active,
            must_change_password=user.must_change_password,
            locked_until=user.locked_until,
            last_login_at=user.last_login_at,
            created_at=user.created_at,
            roles=[RoleOut(code=code, name=name) for code, name in details.roles],
            lines=details.lines,
        )


class UserPage(BaseModel):
    items: list[UserDetailsOut]
    total: int


class UserCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: str
    display_name: str
    email: str | None = None
    # Temporary: the user must change it.
    password: str = Field(max_length=256, repr=False)
    roles: list[str] = []
    lines: list[str] = []


class UserUpdate(BaseModel):
    """Leave out a field to keep it; an empty ``email`` removes it."""

    model_config = ConfigDict(extra="forbid")

    display_name: str | None = None
    email: str | None = None
    is_active: bool | None = None


class UserRoles(BaseModel):
    model_config = ConfigDict(extra="forbid")

    roles: list[str]


class UserLines(BaseModel):
    model_config = ConfigDict(extra="forbid")

    lines: list[str]


class PasswordReset(BaseModel):
    model_config = ConfigDict(extra="forbid")

    password: str = Field(max_length=256, repr=False)

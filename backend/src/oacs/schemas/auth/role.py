from typing import TYPE_CHECKING

from pydantic import BaseModel, ConfigDict

if TYPE_CHECKING:
    from oacs.services.auth.role_admin import RoleDetails


class PermissionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code: str
    description: str


class RoleDetailsOut(BaseModel):
    code: str
    name: str
    description: str
    permissions: list[str]
    user_count: int
    # Default roles cannot be deleted; a protected one (superadmin) cannot be changed either.
    is_default: bool
    is_protected: bool

    @classmethod
    def build(cls, details: "RoleDetails") -> "RoleDetailsOut":
        role = details.role
        return cls(
            code=role.code,
            name=role.name,
            description=role.description,
            permissions=sorted(details.permissions),
            user_count=details.user_count,
            is_default=details.is_default,
            is_protected=role.is_protected,
        )


class RoleCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str
    name: str
    description: str = ""
    permissions: list[str] = []


class RoleUpdate(BaseModel):
    """Leave out a field to keep it. ``permissions`` replaces the whole list."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = None
    description: str | None = None
    permissions: list[str] | None = None

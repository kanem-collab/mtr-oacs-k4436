"""/roles and /permissions: the roles, and what each allows."""

from fastapi import APIRouter, status

from oacs.api.deps import CurrentAuth, DbSession, require_permission
from oacs.core.errors import ErrorResponse
from oacs.schemas.auth.role import PermissionOut, RoleCreate, RoleDetailsOut, RoleUpdate
from oacs.services.auth import role_admin
from oacs.services.auth.permissions import Permission

router = APIRouter(
    responses={403: {"model": ErrorResponse}, 409: {"model": ErrorResponse}},
)

# Those who assign roles need to see them too.
can_read = require_permission(Permission.ROLES_MANAGE, Permission.USERS_MANAGE)
can_change = require_permission(Permission.ROLES_MANAGE)


@router.get(
    "/permissions",
    dependencies=[
        require_permission(
            Permission.ROLES_MANAGE, Permission.USERS_MANAGE, Permission.SYSTEMS_MANAGE
        )
    ],
)
async def permissions(db: DbSession) -> list[PermissionOut]:
    """Everything a role can allow. A connected system can have some of them."""
    return [PermissionOut.model_validate(p) for p in await role_admin.list_permissions(db)]


@router.get("/roles", dependencies=[can_read])
async def roles(db: DbSession) -> list[RoleDetailsOut]:
    return [RoleDetailsOut.build(r) for r in await role_admin.list_roles(db)]


@router.get("/roles/{code}", dependencies=[can_read])
async def role(code: str, db: DbSession) -> RoleDetailsOut:
    return RoleDetailsOut.build(await role_admin.get_role(db, code))


@router.post("/roles", status_code=status.HTTP_201_CREATED, dependencies=[can_change])
async def create_role(body: RoleCreate, auth: CurrentAuth, db: DbSession) -> RoleDetailsOut:
    """Create a role. You can only include permissions you have yourself."""
    return RoleDetailsOut.build(await role_admin.create_role(db, auth, **body.model_dump()))


@router.patch("/roles/{code}", dependencies=[can_change])
async def update_role(
    code: str, body: RoleUpdate, auth: CurrentAuth, db: DbSession
) -> RoleDetailsOut:
    """Change a role. It applies from its users' next request."""
    return RoleDetailsOut.build(await role_admin.update_role(db, auth, code, **body.model_dump()))


@router.delete("/roles/{code}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[can_change])
async def delete_role(code: str, auth: CurrentAuth, db: DbSession) -> None:
    """Delete a role nobody holds. Default roles cannot be deleted."""
    await role_admin.delete_role(db, auth, code)

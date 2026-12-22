"""GET /classes and POST /classes/versions."""

from http import HTTPStatus

from fastapi import APIRouter

from oacs.api.deps import CurrentAuth, DbSession, require_permission
from oacs.core.errors import ErrorResponse
from oacs.schemas.verification.class_list import ClassListCreate, ClassListOut
from oacs.services.audit.record import Actor
from oacs.services.auth.permissions import Permission
from oacs.services.verification.classes import active_list, create_version

router = APIRouter(prefix="/classes")


@router.get("", dependencies=[require_permission(Permission.ALARMS_VIEW)])
async def class_list(db: DbSession) -> ClassListOut:
    """The class list in use, in order."""
    return ClassListOut.build(await active_list(db))


@router.post(
    "/versions",
    status_code=HTTPStatus.CREATED,
    dependencies=[require_permission(Permission.CLASSES_MANAGE)],
    responses={409: {"model": ErrorResponse}},
)
async def new_version(body: ClassListCreate, db: DbSession, auth: CurrentAuth) -> ClassListOut:
    """Replace the class list with a new version, sent whole.

    Every class of the current version must keep its code, be named in a class's ``replaces``,
    or be in ``retired``. Labels already made keep the class they were given.
    """
    created = await create_version(
        db,
        Actor.of(auth),
        based_on=body.based_on,
        classes=[c.to_new() for c in body.classes],
        retired=body.retired,
        note=body.note,
    )
    await db.refresh(created, ["created_at"])
    return ClassListOut.build(created)

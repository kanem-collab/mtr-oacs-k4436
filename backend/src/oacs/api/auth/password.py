"""PUT /auth/password: change your own password."""

from fastapi import APIRouter, Response

from oacs.api.deps import AppSettings, Client, CurrentAuth, DbSession
from oacs.core.errors import ErrorResponse
from oacs.schemas.auth.me import MeResponse
from oacs.schemas.auth.password import PasswordChange
from oacs.services.auth.lines import user_lines
from oacs.services.auth.password_change import change_password

router = APIRouter()


@router.put(
    "/password",
    responses={
        400: {"model": ErrorResponse, "description": "Wrong current password, or a weak new one"},
        423: {"model": ErrorResponse, "description": "Account locked after failed attempts"},
    },
)
async def password(
    body: PasswordChange,
    auth: CurrentAuth,
    response: Response,
    db: DbSession,
    settings: AppSettings,
    client: Client,
) -> MeResponse:
    """Change your own password. Someone with a temporary password can use nothing else until
    they do."""
    await change_password(
        db, auth, body.current_password, body.new_password, settings, client=client
    )
    response.headers["Cache-Control"] = "no-store"
    return MeResponse.build(auth, settings, await user_lines(db, auth.user.id))

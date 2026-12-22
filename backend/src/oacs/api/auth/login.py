"""POST /auth/login (public) and POST /auth/logout."""

from fastapi import APIRouter, Response, status

from oacs.api.deps import AppSettings, Client, CurrentAuth, DbSession
from oacs.core.errors import ErrorResponse
from oacs.schemas.auth.login import LoginRequest
from oacs.schemas.auth.me import MeResponse
from oacs.services.auth.lines import user_lines
from oacs.services.auth.login import sign_in, sign_out
from oacs.services.auth.sessions import AuthContext
from oacs.settings import Settings

public_router = APIRouter()
router = APIRouter()

# The cookie is sent only to the API, never readable by page scripts, and never on requests
# started by another site.
COOKIE_PATH = "/api"


def _set_session_cookie(response: Response, token: str, settings: Settings) -> None:
    response.set_cookie(
        settings.session_cookie_name,
        token,
        max_age=int(settings.session_max_age.total_seconds()),
        path=COOKIE_PATH,
        secure=settings.cookie_secure,
        httponly=True,
        samesite="strict",
    )


def _clear_session_cookie(response: Response, settings: Settings) -> None:
    response.delete_cookie(
        settings.session_cookie_name,
        path=COOKIE_PATH,
        secure=settings.cookie_secure,
        httponly=True,
        samesite="strict",
    )


@public_router.post(
    "/login",
    responses={
        401: {"model": ErrorResponse, "description": "Incorrect username or password"},
        403: {"model": ErrorResponse, "description": "Account disabled"},
        423: {"model": ErrorResponse, "description": "Account locked after failed sign-ins"},
    },
)
async def login(
    body: LoginRequest,
    response: Response,
    db: DbSession,
    settings: AppSettings,
    client: Client,
) -> MeResponse:
    """Sign in. Sets the session cookie and returns the user and when the session ends."""
    result = await sign_in(db, body.username, body.password, settings, client=client)
    _set_session_cookie(response, result.token, settings)
    response.headers["Cache-Control"] = "no-store"
    context = await AuthContext.load(db, result.user, result.session)
    return MeResponse.build(context, settings, await user_lines(db, result.user.id))


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    auth: CurrentAuth, response: Response, db: DbSession, settings: AppSettings, client: Client
) -> None:
    """Sign out: end this session and clear the cookie."""
    await sign_out(db, auth, client=client)
    _clear_session_cookie(response, settings)

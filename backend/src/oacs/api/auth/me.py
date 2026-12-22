"""GET /auth/me."""

from fastapi import APIRouter, Response

from oacs.api.deps import AppSettings, CurrentAuth, DbSession
from oacs.schemas.auth.me import MeResponse
from oacs.services.auth.lines import user_lines

router = APIRouter()


@router.get("/me")
async def me(
    auth: CurrentAuth, response: Response, db: DbSession, settings: AppSettings
) -> MeResponse:
    """The signed-in user and when their session ends.

    Like every authenticated call, this counts as activity and pushes back the idle time-out.
    The MMI should call it when it loads and count down from ``session.ends_at`` itself, not
    poll it, or the idle time-out would never fire.
    """
    response.headers["Cache-Control"] = "no-store"
    return MeResponse.build(auth, settings, await user_lines(db, auth.user.id))

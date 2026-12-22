"""/auth/sso: optional single sign-on. Public: this is how people get a session.

The browser goes to /auth/sso/login, then to the provider, then back to /auth/sso/callback,
which sets the session cookie and opens the web client. A failure also ends at the web client,
with ``?sso_error=<code>`` for the sign-in page to explain.
"""

import logging
from typing import Annotated
from urllib.parse import urlencode

from fastapi import APIRouter, Query, Request, status
from fastapi.responses import RedirectResponse

from oacs.api.auth.login import set_session_cookie
from oacs.api.deps import AppSettings, Client, DbSession
from oacs.core.errors import NotFoundError
from oacs.schemas.auth.sso import SsoOut
from oacs.services.auth.sso import SsoAttempt, SsoClient, SsoError, sign_in_with_sso
from oacs.settings import Settings

logger = logging.getLogger(__name__)

public_router = APIRouter(prefix="/sso")

ATTEMPT_COOKIE = "oacs_sso"
ATTEMPT_PATH = "/api/v1/auth/sso"
ATTEMPT_SECONDS = 600


def _client(request: Request) -> SsoClient:
    client: SsoClient = request.app.state.sso
    if not client.enabled:
        raise NotFoundError("Single sign-on is not set up")
    return client


def _redirect(url: str) -> RedirectResponse:
    return RedirectResponse(
        url, status_code=status.HTTP_303_SEE_OTHER, headers={"Cache-Control": "no-store"}
    )


def _failed(settings: Settings, error: SsoError) -> RedirectResponse:
    logger.warning("Single sign-on failed (%s): %s", error.code, error)
    url = settings.sso_return_url
    return _redirect(f"{url}{'&' if '?' in url else '?'}{urlencode({'sso_error': error.code})}")


@public_router.get("")
async def sso(settings: AppSettings) -> SsoOut:
    """Whether the sign-in page should offer single sign-on."""
    return SsoOut(enabled=bool(settings.sso_issuer), name=settings.sso_name)


@public_router.get("/login", response_class=RedirectResponse, status_code=303)
async def sso_login(request: Request, settings: AppSettings) -> RedirectResponse:
    """Send the browser to the provider."""
    client = _client(request)
    attempt = SsoAttempt.new()
    try:
        response = _redirect(await client.sign_in_url(attempt))
    except SsoError as error:
        return _failed(settings, error)
    response.set_cookie(
        ATTEMPT_COOKIE,
        attempt.to_cookie(),
        max_age=ATTEMPT_SECONDS,
        path=ATTEMPT_PATH,
        secure=settings.cookie_secure,
        httponly=True,
        # Not "strict": the browser returns from the provider's site.
        samesite="lax",
    )
    return response


@public_router.get("/callback", response_class=RedirectResponse, status_code=303)
async def sso_callback(
    request: Request,
    db: DbSession,
    settings: AppSettings,
    client_info: Client,
    code: Annotated[str | None, Query(max_length=4096)] = None,
    state: Annotated[str | None, Query(max_length=256)] = None,
    error: Annotated[str | None, Query(max_length=256)] = None,
) -> RedirectResponse:
    """The provider sends the browser back here."""
    client = _client(request)
    attempt = SsoAttempt.from_cookie(request.cookies.get(ATTEMPT_COOKIE))
    try:
        if not code:
            cancelled = error == "access_denied"
            raise SsoError(
                "cancelled" if cancelled else "failed", f"The provider sent no code: {error!r}"
            )
        identity = await client.identify(attempt, state, code)
        result = await sign_in_with_sso(db, identity, settings, client=client_info)
    except SsoError as failure:
        response = _failed(settings, failure)
    else:
        response = _redirect(settings.sso_return_url)
        set_session_cookie(response, result.token, settings)
    # One attempt, one use.
    response.delete_cookie(ATTEMPT_COOKIE, path=ATTEMPT_PATH)
    return response

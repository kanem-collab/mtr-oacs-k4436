"""Shared FastAPI dependencies."""

from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, Request
from fastapi.params import Depends as DependsParam
from sqlalchemy.ext.asyncio import AsyncSession

from oacs.core.db import session_scope
from oacs.core.signed_links import LinkSigner
from oacs.core.storage import Storage
from oacs.schemas.alarms.media import MediaLinks
from oacs.services.auth.client import ClientInfo
from oacs.services.auth.errors import PeopleOnlyError
from oacs.services.auth.permissions import Permission
from oacs.services.auth.sessions import AuthContext, authenticate_token
from oacs.services.auth.systems import SystemContext, authenticate_key
from oacs.settings import Settings


async def get_db(request: Request) -> AsyncIterator[AsyncSession]:
    # FastAPI throws the request's exception in at this yield; session_scope sees it.
    async with session_scope(request.app.state.session_factory) as session:
        yield session


DbSession = Annotated[AsyncSession, Depends(get_db)]


def get_app_settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


AppSettings = Annotated[Settings, Depends(get_app_settings)]


def get_storage(request: Request) -> Storage:
    storage: Storage = request.app.state.storage
    return storage


MediaStorage = Annotated[Storage, Depends(get_storage)]


def get_media_links(request: Request, settings: AppSettings) -> MediaLinks:
    signer: LinkSigner = request.app.state.link_signer
    return MediaLinks(signer, settings.media_link_lifetime)


# For responses that link to media. Only in routes that check ``alarms.view``.
Links = Annotated[MediaLinks, Depends(get_media_links)]


def get_client(request: Request) -> ClientInfo:
    # Behind the load balancer, run uvicorn with --proxy-headers and --forwarded-allow-ips so
    # request.client is the real caller, not the balancer.
    host = request.client.host if request.client else None
    return ClientInfo.from_values(host, request.headers.get("user-agent"))


Client = Annotated[ClientInfo, Depends(get_client)]


async def get_caller(
    request: Request, db: DbSession, settings: AppSettings, client: Client
) -> AuthContext | SystemContext:
    """Who is calling: a connected system, if there is an ``Authorization: Bearer`` key, or
    else the signed-in user, from the session cookie. 401 without either."""
    scheme, _, key = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() == "bearer":
        return await authenticate_key(db, key.strip())
    token = request.cookies.get(settings.session_cookie_name)
    return await authenticate_token(db, token, settings, client=client)


Caller = Annotated[AuthContext | SystemContext, Depends(get_caller)]


async def get_auth(caller: Caller) -> AuthContext:
    """The signed-in user. 403 for a connected system."""
    if isinstance(caller, SystemContext):
        raise PeopleOnlyError()
    return caller


# Use in a route that needs to know who is signed in. Routers mounted behind
# ``require_auth`` already reject anonymous requests; FastAPI checks the caller once per
# request however many times this appears.
CurrentAuth = Annotated[AuthContext, Depends(get_auth)]

# Router-level guard: ``APIRouter(dependencies=[require_auth])``.
require_auth = Depends(get_caller)


class PermissionCheck:
    """A dependency that rejects callers with none of ``permissions`` (403)."""

    def __init__(self, *permissions: Permission) -> None:
        self.permissions = permissions

    async def __call__(self, caller: Caller) -> None:
        caller.require(*self.permissions)


def require_permission(*permissions: Permission) -> DependsParam:
    """Guard a route or a router: ``dependencies=[require_permission(Permission.ML_RUN)]``.
    With several permissions, any one of them is enough.

    Every route on ``protected`` needs one; ``tests/test_permissions.py`` fails without it.
    """
    check: DependsParam = Depends(PermissionCheck(*permissions))
    return check

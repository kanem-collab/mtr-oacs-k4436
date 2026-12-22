"""Who may read a media file: the holder of a signed link to it, or someone who may view
alarms."""

from fastapi import Request

from oacs.api.deps import get_caller
from oacs.core.db import session_scope
from oacs.core.signed_links import LinkSigner
from oacs.services.auth.client import ClientInfo
from oacs.services.auth.permissions import Permission
from oacs.settings import Settings


async def check_media_access(
    request: Request, settings: Settings, client: ClientInfo, subject: str
) -> bool:
    """Pass with a live signed link to ``subject``. Otherwise check the session or system key
    as every other route does: 401 without one, 403 without ``alarms.view``.

    So a page left open past its links' expiry keeps playing, for as long as its user is
    still allowed to.

    Returns whether a signed link opened it.
    """
    signer: LinkSigner = request.app.state.link_signer
    if signer.allows(subject, request.query_params):
        return True
    async with session_scope(request.app.state.session_factory) as db:
        caller = await get_caller(request, db, settings, client)
    caller.require(Permission.ALARMS_VIEW)
    return False

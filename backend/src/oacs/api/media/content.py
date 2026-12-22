"""GET /media/{media_id}/content."""

import logging
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Request, Response
from fastapi.responses import StreamingResponse

from oacs.api.deps import AppSettings, Client, DbSession, MediaStorage
from oacs.api.media.access import check_media_access
from oacs.core.byte_range import RangeNotSatisfiableError, parse_range
from oacs.core.errors import ErrorResponse
from oacs.core.storage import MediaNotFoundError
from oacs.schemas.alarms.media import media_subject
from oacs.services.alarms.queries import get_media_file

logger = logging.getLogger(__name__)

router = APIRouter()

# Files never change once stored, but reading them needs a session or a link, so only the
# browser may cache them, and only briefly.
CACHE_CONTROL = "private, max-age=300"


async def content_access(
    media_id: uuid.UUID, request: Request, settings: AppSettings, client: Client
) -> None:
    # Label Studio, on another origin, downloads the clips it is sent with a script.
    request.state.signed_link = await check_media_access(
        request, settings, client, media_subject(media_id)
    )


@router.get(
    "/{media_id}/content",
    dependencies=[Depends(content_access)],
    response_class=StreamingResponse,
    responses={
        200: {"content": {"video/mp4": {}, "image/jpeg": {}}, "description": "The whole file"},
        206: {"description": "The requested byte range"},
        404: {"model": ErrorResponse},
        416: {"model": ErrorResponse},
    },
)
async def media_content(
    media_id: uuid.UUID,
    request: Request,
    db: DbSession,
    storage: MediaStorage,
    range_header: Annotated[str | None, Header(alias="Range")] = None,
) -> Response:
    """Stream a video clip or image. Send ``Range: bytes=start-end`` to get part of it; this is
    what lets a ``<video>`` element seek and step through frames."""
    media = await get_media_file(db, media_id)
    try:
        size = await storage.size(media.storage_key)
    except MediaNotFoundError:
        logger.warning("Media file %s is recorded but missing from storage", media.id)
        raise

    headers = {"Accept-Ranges": "bytes", "Cache-Control": CACHE_CONTROL}
    if getattr(request.state, "signed_link", False):
        # The link is what grants access, so any page holding it may read the file, as with S3's
        # presigned links. Never with a session: those answers stay for this app's origins.
        headers["Access-Control-Allow-Origin"] = "*"
        headers["Access-Control-Expose-Headers"] = "Accept-Ranges, Content-Length, Content-Range"
    try:
        wanted = parse_range(range_header, size)
    except RangeNotSatisfiableError:
        # The 416 must say how big the file is, so the client can ask again correctly.
        return Response(status_code=416, headers=headers | {"Content-Range": f"bytes */{size}"})
    if wanted is None:
        start, end, status = 0, size - 1, 200
    else:
        start, end, status = wanted.start, wanted.end, 206
        headers["Content-Range"] = wanted.content_range(size)
    headers["Content-Length"] = str(max(end - start + 1, 0))
    body = storage.read_range(media.storage_key, start, end) if size else iter(())
    return StreamingResponse(
        body, status_code=status, headers=headers, media_type=media.content_type
    )

"""GET /media?path=...: demo video and images by repo-relative path, with byte ranges.

Needs a session, or ``token`` equal to the configured media token: Label Studio fetches clips
through this URL from another origin, without a session.
"""

import logging
import os
import re
import secrets
from collections.abc import AsyncIterator

import anyio
from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import StreamingResponse

from oacs.api.demo._http import Media, Paths
from oacs.api.deps import AppSettings, Client
from oacs.core.db import session_scope
from oacs.services.auth.permissions import Permission
from oacs.services.auth.sessions import authenticate_token
from oacs.services.demo.media import content_type, resolve_safe

logger = logging.getLogger(__name__)

router = APIRouter()

CHUNK_BYTES = 64 * 1024
_RANGE = re.compile(r"bytes=(\d*)-(\d*)")
_HTML = "text/html; charset=utf-8"


async def media_access(request: Request, settings: AppSettings, client: Client) -> None:
    """A valid ``token`` query parameter, or else a signed-in session (401 without one)
    whose user may view alarms (403 otherwise)."""
    expected = settings.media_token.get_secret_value()
    given = request.query_params.get("token")
    if expected and given and secrets.compare_digest(given.encode(), expected.encode()):
        return
    token = request.cookies.get(settings.session_cookie_name)
    async with session_scope(request.app.state.session_factory) as db:
        context = await authenticate_token(db, token, settings, client=client)
    context.require(Permission.ALARMS_VIEW)


def _file_size(path: str) -> int | None:
    """The size of a regular file, or None if there is none."""
    return os.stat(path).st_size if os.path.isfile(path) else None


def _text(status_code: int, text: str) -> Response:
    return Response(content=text, status_code=status_code, media_type=_HTML)


async def _read(path: str, start: int, end: int) -> AsyncIterator[bytes]:
    async with await anyio.open_file(path, "rb") as f:
        await f.seek(start)
        remaining = end - start + 1
        while remaining > 0:
            chunk = await f.read(min(CHUNK_BYTES, remaining))
            if not chunk:
                break
            remaining -= len(chunk)
            yield chunk


@router.get("/media", dependencies=[Depends(media_access)])
async def media(request: Request, paths: Paths, browser_safe: Media) -> Response:
    """Stream a file under data/ or ai/models/demos. ``Range: bytes=start-end`` gets part of
    it. An MP4 is served as its browser-safe copy, made on first request if needed."""
    rel = request.query_params.get("path")
    if not rel:
        return _text(400, "path required")
    original = resolve_safe(paths, rel)
    original_size = None if original is None else _file_size(original)
    if original is None or original_size is None:
        return _text(404, "not found")
    if original_size == 0:
        return _text(409, "zero-byte file")

    path = original
    try:
        path = await browser_safe.path_for(original)
    except Exception as exc:
        logger.warning("Could not normalise %s: %s", original, exc)
    size = _file_size(path) or 0
    if size == 0:
        return _text(409, "zero-byte file")

    mime = content_type(path)
    range_header = request.headers.get("range")
    if range_header:
        # As the Node server read it: the first bytes=a-b anywhere in the header; an empty
        # start means 0 (not the last N bytes), an end past the file means its last byte.
        match = _RANGE.search(range_header)
        start = int(match.group(1)) if match and match.group(1) else 0
        end = int(match.group(2)) if match and match.group(2) else size - 1
        end = min(end, size - 1)
        if start > end or start >= size:
            return Response(status_code=416, headers={"Content-Range": f"bytes */{size}"})
        headers = {
            "Content-Range": f"bytes {start}-{end}/{size}",
            "Accept-Ranges": "bytes",
            "Content-Length": str(end - start + 1),
            "Cache-Control": "no-store",
        }
        return StreamingResponse(_read(path, start, end), 206, headers, media_type=mime)
    headers = {
        "Content-Length": str(size),
        "Accept-Ranges": "bytes",
        "Cache-Control": "no-store",
    }
    return StreamingResponse(_read(path, 0, size - 1), 200, headers, media_type=mime)

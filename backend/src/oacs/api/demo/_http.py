"""HTTP in and out for the demo routes, the way the Node demo server spoke it.

Responses are ``JSON.stringify`` text and errors are ``{"error": "..."}``, not the backend's
usual error format, because the web client's demo pages were written against those.
"""

from typing import Annotated, Any

from fastapi import Depends, Request, Response

from oacs.api.deps import Caller
from oacs.services.auth.systems import SystemContext
from oacs.services.demo import js
from oacs.services.demo.ai_jobs import DemoAi
from oacs.services.demo.media import BrowserSafeMedia
from oacs.services.demo.paths import DemoPaths
from oacs.services.demo.store import DemoStore

JSON_TYPE = "application/json; charset=utf-8"
# express.json({ limit: "2mb" })
MAX_BODY_BYTES = 2 * 1024 * 1024


def get_demo_store(request: Request) -> DemoStore:
    store: DemoStore = request.app.state.demo_store
    return store


def get_demo_media(request: Request) -> BrowserSafeMedia:
    media: BrowserSafeMedia = request.app.state.demo_media
    return media


def get_demo_ai(request: Request) -> DemoAi:
    ai: DemoAi = request.app.state.demo_ai
    return ai


Store = Annotated[DemoStore, Depends(get_demo_store)]
Ai = Annotated[DemoAi, Depends(get_demo_ai)]
Media = Annotated[BrowserSafeMedia, Depends(get_demo_media)]


def get_demo_paths(store: Store) -> DemoPaths:
    return store.paths


Paths = Annotated[DemoPaths, Depends(get_demo_paths)]


def get_actor(caller: Caller) -> str:
    """Who to record against a verdict or in the activity log: the signed-in user's username,
    or the connected system's name. A name in the request is ignored."""
    if isinstance(caller, SystemContext):
        return caller.system.name
    return caller.user.username


Actor = Annotated[str, Depends(get_actor)]


def js_json(value: Any, status_code: int = 200) -> Response:
    """``res.status(status_code).json(value)``."""
    return Response(
        content=js.stringify(value).encode("utf-8"), status_code=status_code, media_type=JSON_TYPE
    )


def error(status_code: int, message: str) -> Response:
    return js_json({"error": message}, status_code)


NOT_FOUND = "not found"


def query(request: Request) -> dict[str, Any]:
    """Query parameters as Express gave them: a string, or a list when repeated."""
    out: dict[str, Any] = {}
    for key, value in request.query_params.multi_items():
        if key in out:
            prev = out[key]
            out[key] = [*prev, value] if isinstance(prev, list) else [prev, value]
        else:
            out[key] = value
    return out


Query = Annotated[dict[str, Any], Depends(query)]


class BodyError(Exception):
    def __init__(self, status_code: int, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.message = message


async def read_body(request: Request) -> Any:
    """``req.body`` after ``express.json()``: {} unless the request sent JSON."""
    media_type = request.headers.get("content-type", "").split(";")[0].strip().lower()
    if media_type != "application/json":
        return {}
    raw = await request.body()
    if len(raw) > MAX_BODY_BYTES:
        raise BodyError(413, "request entity too large")
    text = raw.decode("utf-8", "replace")
    if not js.trim(text):
        return {}
    # body-parser's strict mode: only an object or an array.
    if js.trim(text)[0] not in "{[":
        raise BodyError(400, "invalid JSON body")
    try:
        return js.parse(text)
    except ValueError as exc:
        raise BodyError(400, "invalid JSON body") from exc

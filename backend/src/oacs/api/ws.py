"""WebSocket endpoint: pushes events to the Web MMI as they happen."""

import asyncio
import contextlib
import logging
import time
from datetime import UTC, datetime

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, status

from oacs.core.db import session_scope
from oacs.services.auth.client import ClientInfo
from oacs.services.auth.errors import NotAuthenticatedError
from oacs.services.auth.permissions import event_permission
from oacs.services.auth.sessions import AuthContext, authenticate_token, recheck_session
from oacs.settings import Settings

logger = logging.getLogger(__name__)
router = APIRouter()

# How soon an open connection notices that its session ended or its user's roles changed.
RECHECK_SECONDS = 60.0


async def _authenticate(websocket: WebSocket) -> AuthContext:
    """Check the session cookie sent with the handshake. Raises NotAuthenticatedError."""
    settings: Settings = websocket.app.state.settings
    host = websocket.client.host if websocket.client else None
    client = ClientInfo.from_values(host, websocket.headers.get("user-agent"))
    async with session_scope(websocket.app.state.session_factory) as db:
        return await authenticate_token(
            db, websocket.cookies.get(settings.session_cookie_name), settings, client=client
        )


async def _recheck(websocket: WebSocket, context: AuthContext) -> AuthContext | None:
    async with session_scope(websocket.app.state.session_factory) as db:
        return await recheck_session(db, context.session.id, websocket.app.state.settings)


@router.websocket("/ws")
async def events(websocket: WebSocket) -> None:
    # Browsers send cookies with WebSocket handshakes from any site, so check the
    # Origin header to block cross-site WebSocket hijacking.
    allowed = websocket.app.state.settings.cors_origins
    origin = websocket.headers.get("origin")
    if origin is not None and origin not in allowed:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    try:
        context = await _authenticate(websocket)
    except NotAuthenticatedError:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    # Reads ``context`` as it is at the time of each event: the loop below keeps it current.
    def can_receive(event_type: str) -> bool:
        return context.allows(event_permission(event_type))

    checked_at = time.monotonic()

    def next_check() -> float:
        return max(0.0, checked_at + RECHECK_SECONDS - time.monotonic())

    manager = websocket.app.state.ws_manager
    await websocket.accept()
    manager.add(websocket, can_receive)
    try:
        while True:
            # Close at the session's maximum age, or at the next recheck once it has ended any
            # other way: signed out, idle, account disabled or password changed.
            remaining = (context.session.expires_at - datetime.now(UTC)).total_seconds()
            if remaining <= 0:
                await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
                return
            with contextlib.suppress(TimeoutError):
                # Messages from the client are not used yet; reading keeps the connection
                # open and detects disconnects. Uvicorn sends keep-alive pings.
                await asyncio.wait_for(websocket.receive_text(), min(remaining, next_check()))
            if next_check() <= 0:
                current = await _recheck(websocket, context)
                if current is None:
                    await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
                    return
                context = current
                checked_at = time.monotonic()
    except WebSocketDisconnect:
        pass
    finally:
        manager.remove(websocket)

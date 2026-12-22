"""WebSocket endpoint: pushes events to the Web MMI as they happen."""

import asyncio
import logging
from datetime import UTC, datetime

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, status

from oacs.core.db import session_scope
from oacs.services.auth.client import ClientInfo
from oacs.services.auth.errors import NotAuthenticatedError
from oacs.services.auth.permissions import event_permission
from oacs.services.auth.sessions import AuthContext, authenticate_token
from oacs.settings import Settings

logger = logging.getLogger(__name__)
router = APIRouter()


async def _authenticate(websocket: WebSocket) -> AuthContext:
    """Check the session cookie sent with the handshake. Raises NotAuthenticatedError."""
    settings: Settings = websocket.app.state.settings
    host = websocket.client.host if websocket.client else None
    client = ClientInfo.from_values(host, websocket.headers.get("user-agent"))
    async with session_scope(websocket.app.state.session_factory) as db:
        return await authenticate_token(
            db, websocket.cookies.get(settings.session_cookie_name), settings, client=client
        )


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

    # Permissions are read at the handshake, so a role change reaches an open connection when it
    # reconnects (at the session's maximum age at the latest). Events carry IDs only.
    def can_receive(event_type: str) -> bool:
        return event_permission(event_type) in context.permissions

    manager = websocket.app.state.ws_manager
    await websocket.accept()
    manager.add(websocket, can_receive)
    try:
        while True:
            # Close at the session's maximum age. The idle time-out is enforced on the HTTP
            # calls the MMI makes; when they start failing it reconnects after signing in.
            remaining = (context.session.expires_at - datetime.now(UTC)).total_seconds()
            if remaining <= 0:
                await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
                return
            try:
                # Messages from the client are not used yet; reading keeps the connection
                # open and detects disconnects. Uvicorn sends keep-alive pings.
                await asyncio.wait_for(websocket.receive_text(), timeout=remaining)
            except TimeoutError:
                continue
    except WebSocketDisconnect:
        pass
    finally:
        manager.remove(websocket)

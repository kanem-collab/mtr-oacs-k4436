"""WebSocket endpoint: pushes events to the Web MMI as they happen."""

import logging

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, status

logger = logging.getLogger(__name__)
router = APIRouter()


@router.websocket("/ws")
async def events(websocket: WebSocket) -> None:
    # Browsers send cookies with WebSocket handshakes from any site, so check the
    # Origin header to block cross-site WebSocket hijacking.
    allowed = websocket.app.state.settings.cors_origins
    origin = websocket.headers.get("origin")
    if origin is not None and origin not in allowed:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    # TODO(security module): authenticate the session here and send each user
    # only the events their permissions allow.
    manager = websocket.app.state.ws_manager
    await websocket.accept()
    manager.add(websocket)
    try:
        while True:
            # Messages from the client are not used yet; reading keeps the
            # connection open and detects disconnects. Uvicorn sends keep-alive pings.
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        manager.remove(websocket)

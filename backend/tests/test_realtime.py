from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from oacs.core.events import Event, publish
from oacs.core.realtime import ConnectionManager


def test_websocket_receives_broadcast(app: FastAPI) -> None:
    with TestClient(app) as client, client.websocket_connect("/api/v1/ws") as ws:
        manager: ConnectionManager = app.state.ws_manager
        assert manager.count == 1
        client.portal.call(manager.broadcast, '{"type": "test"}')  # type: ignore[union-attr]
        assert ws.receive_json() == {"type": "test"}


def test_websocket_rejects_unknown_origin(app: FastAPI) -> None:
    with (
        TestClient(app) as client,
        pytest.raises(WebSocketDisconnect) as exc,
        client.websocket_connect("/api/v1/ws", headers={"origin": "https://evil.example"}),
    ):
        pass
    assert exc.value.code == 1008


async def test_broadcast_drops_broken_clients() -> None:
    manager = ConnectionManager()
    good, broken = AsyncMock(), AsyncMock()
    broken.send_text.side_effect = RuntimeError("gone")
    manager.add(good)
    manager.add(broken)

    await manager.broadcast("hi")

    good.send_text.assert_awaited_once_with("hi")
    assert manager.count == 1


async def test_publish_rejects_oversized_events() -> None:
    session = AsyncMock()
    with pytest.raises(ValueError, match="too large"):
        await publish(session, Event(type="big", data={"blob": "x" * 9000}))
    session.execute.assert_not_awaited()

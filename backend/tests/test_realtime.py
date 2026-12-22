from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from oacs.core.events import Event, publish
from oacs.core.realtime import ConnectionManager
from oacs.services.auth.sessions import AuthContext


def _signed_in(monkeypatch: pytest.MonkeyPatch, expires_in: timedelta = timedelta(hours=1)) -> None:
    """Stand in for a valid session cookie, so these tests need no database."""
    session = MagicMock(expires_at=datetime.now(UTC) + expires_in)
    context = AuthContext(
        user=MagicMock(must_change_password=False),
        session=session,
        permissions=frozenset({"alarms.view"}),
    )
    monkeypatch.setattr("oacs.api.ws._authenticate", AsyncMock(return_value=context))


def test_websocket_receives_broadcast(app: FastAPI, monkeypatch: pytest.MonkeyPatch) -> None:
    _signed_in(monkeypatch)
    with TestClient(app) as client, client.websocket_connect("/api/v1/ws") as ws:
        manager: ConnectionManager = app.state.ws_manager
        assert manager.count == 1
        # Not allowed (needs ml.view), then unlisted, then allowed: only the last one arrives.
        for event_type in ("job.finished", "unlisted.event", "alarm.labelled"):
            message = f'{{"type": "{event_type}"}}'
            client.portal.call(manager.broadcast, message)  # type: ignore[union-attr]
        assert ws.receive_json() == {"type": "alarm.labelled"}


def test_websocket_rejects_unknown_origin(app: FastAPI) -> None:
    with (
        TestClient(app) as client,
        pytest.raises(WebSocketDisconnect) as exc,
        client.websocket_connect("/api/v1/ws", headers={"origin": "https://evil.example"}),
    ):
        pass
    assert exc.value.code == 1008


def test_websocket_rejects_missing_session(app: FastAPI) -> None:
    with (
        TestClient(app) as client,
        pytest.raises(WebSocketDisconnect) as exc,
        client.websocket_connect("/api/v1/ws"),
    ):
        pass
    assert exc.value.code == 1008


def test_websocket_closes_at_session_max_age(app: FastAPI, monkeypatch: pytest.MonkeyPatch) -> None:
    _signed_in(monkeypatch, expires_in=timedelta(milliseconds=200))
    with (
        TestClient(app) as client,
        client.websocket_connect("/api/v1/ws") as ws,
        pytest.raises(WebSocketDisconnect) as exc,
    ):
        ws.receive_text()
    assert exc.value.code == 1008


async def test_broadcast_drops_broken_clients() -> None:
    manager = ConnectionManager()
    good, broken = AsyncMock(), AsyncMock()
    broken.send_text.side_effect = RuntimeError("gone")
    manager.add(good, lambda _: True)
    manager.add(broken, lambda _: True)

    await manager.broadcast('{"type": "hi"}')

    good.send_text.assert_awaited_once_with('{"type": "hi"}')
    assert manager.count == 1


async def test_publish_rejects_oversized_events() -> None:
    session = AsyncMock()
    with pytest.raises(ValueError, match="too large"):
        await publish(session, Event(type="big", data={"blob": "x" * 9000}))
    session.execute.assert_not_awaited()

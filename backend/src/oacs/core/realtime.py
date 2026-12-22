"""Relay events from Postgres to the WebSocket clients connected to this process.

Each API process holds one LISTEN connection. Any process (API or worker) can publish
with ``oacs.core.events.publish``; every API process receives it and forwards it to its
own clients. This scales to several API copies without a separate message broker.
"""

# asyncpg's Connection is generic only in its type stubs.
from __future__ import annotations

import asyncio
import contextlib
import json
import logging
from collections.abc import Callable
from typing import Any

import asyncpg
from asyncpg.pool import PoolConnectionProxy
from fastapi import WebSocket

from oacs.core.events import EVENTS_CHANNEL

logger = logging.getLogger(__name__)

SEND_TIMEOUT_SECONDS = 5


class ConnectionManager:
    """The WebSocket clients connected to this process."""

    def __init__(self) -> None:
        # Each client with a function saying whether it may receive an event of a given type.
        self._clients: dict[WebSocket, Callable[[str], bool]] = {}

    @property
    def count(self) -> int:
        return len(self._clients)

    def add(self, websocket: WebSocket, can_receive: Callable[[str], bool]) -> None:
        self._clients[websocket] = can_receive

    def remove(self, websocket: WebSocket) -> None:
        self._clients.pop(websocket, None)

    async def broadcast(self, message: str) -> None:
        """Send an event (JSON with a ``type``) to the clients allowed to receive it."""
        event_type = str(json.loads(message)["type"])
        clients = [ws for ws, allowed in self._clients.items() if allowed(event_type)]
        results = await asyncio.gather(
            *(asyncio.wait_for(ws.send_text(message), SEND_TIMEOUT_SECONDS) for ws in clients),
            return_exceptions=True,
        )
        # A slow or broken client is dropped, so it cannot hold up everyone else.
        for ws, result in zip(clients, results, strict=True):
            if isinstance(result, BaseException):
                self.remove(ws)
                with contextlib.suppress(Exception):
                    await ws.close()


class PostgresEventListener:
    """LISTENs on the events channel and reconnects with backoff if the connection drops."""

    def __init__(self, dsn: str, manager: ConnectionManager) -> None:
        self._dsn = dsn
        self._manager = manager
        self._task: asyncio.Task[None] | None = None
        self._pending: set[asyncio.Task[None]] = set()

    def start(self) -> None:
        self._task = asyncio.create_task(self._run(), name="postgres-event-listener")

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task

    def _on_notify(
        self,
        _conn: asyncpg.Connection[Any] | PoolConnectionProxy[Any],
        _pid: int,
        _channel: str,
        payload: object,
    ) -> None:
        task = asyncio.create_task(self._manager.broadcast(str(payload)))
        self._pending.add(task)
        task.add_done_callback(self._pending.discard)

    async def _run(self) -> None:
        delay = 1.0
        while True:
            try:
                await self._listen_until_disconnected()
                delay = 1.0
                logger.warning("Event listener connection lost; reconnecting")
            except (OSError, asyncpg.PostgresError) as exc:
                logger.warning("Event listener cannot connect (%s); retrying in %.0fs", exc, delay)
                await asyncio.sleep(delay)
                delay = min(delay * 2, 30.0)

    async def _listen_until_disconnected(self) -> None:
        conn = await asyncpg.connect(self._dsn)
        closed = asyncio.Event()
        try:
            conn.add_termination_listener(lambda _conn: closed.set())
            await conn.add_listener(EVENTS_CHANNEL, self._on_notify)
            logger.info("Listening for events on %r", EVENTS_CHANNEL)
            await closed.wait()
        finally:
            if not conn.is_closed():
                await conn.close()

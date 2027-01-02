"""WebSocket hub broadcasting scan, watcher, player, and library events."""

from __future__ import annotations

import asyncio
import threading
from datetime import datetime, timezone
from typing import Any

from fastapi import WebSocket

from ..utils.logger import get_logger

logger = get_logger("api.websocket")


class WebSocketManager:
    """Thread-safe WebSocket connection registry bridging background threads to FastAPI's event loop."""

    def __init__(self) -> None:
        self._connections: set[WebSocket] = set()
        self._lock = threading.RLock()
        self._loop: asyncio.AbstractEventLoop | None = None

    def bind_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()
        with self._lock:
            self._connections.add(websocket)
        logger.debug("Client WebSocket connecté (%d actifs).", len(self._connections))

    def disconnect(self, websocket: WebSocket) -> None:
        with self._lock:
            self._connections.discard(websocket)
        logger.debug("Client WebSocket déconnecté (%d actifs).", len(self._connections))

    async def broadcast(self, event_type: str, data: dict[str, Any]) -> None:
        message = {
            "event": event_type,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "data": data,
        }
        with self._lock:
            targets = list(self._connections)
        if not targets:
            return

        # All at once: a phone whose screen is off must not delay the window of the computer.
        results = await asyncio.gather(*(ws.send_json(message) for ws in targets), return_exceptions=True)
        stale = [ws for ws, result in zip(targets, results) if isinstance(result, Exception)]
        if stale:
            with self._lock:
                for ws in stale:
                    self._connections.discard(ws)

    def broadcast_threadsafe(self, event_type: str, data: dict[str, Any]) -> None:
        """Schedule a broadcast safely from scanner/watcher/player worker threads."""
        loop = self._loop
        if loop is None or loop.is_closed():
            return
        try:
            asyncio.run_coroutine_threadsafe(self.broadcast(event_type, data), loop)
        except RuntimeError:
            pass

    @property
    def active_count(self) -> int:
        with self._lock:
            return len(self._connections)

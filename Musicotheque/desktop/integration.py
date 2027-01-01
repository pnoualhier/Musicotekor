"""Desktop integration for the PySide6 window: single instance, tray icon, track notifications.

Everything here *drives* the existing Core player through the local HTTP API
(``/api/player/...``): no audio is played by the desktop process.
"""

from __future__ import annotations

import asyncio
import fcntl
import json
import os
import threading
from pathlib import Path
from typing import Any, Callable

# ---------------------------------------------------------------------------
# Desktop preferences (~/.config/musicotekor/desktop.json)
# ---------------------------------------------------------------------------

DEFAULT_PREFS: dict[str, Any] = {"close_to_tray": False, "notifications": True}


def prefs_path() -> Path:
    from backend.utils.paths import get_config_dir

    return get_config_dir() / "desktop.json"


def load_prefs(path: Path | None = None) -> dict[str, Any]:
    target = path or prefs_path()
    prefs = dict(DEFAULT_PREFS)
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            for key, default in DEFAULT_PREFS.items():
                if isinstance(raw.get(key), type(default)):
                    prefs[key] = raw[key]
    except (OSError, ValueError):
        pass
    return prefs


def save_prefs(prefs: dict[str, Any], path: Path | None = None) -> None:
    """Atomic write; only known keys are stored."""
    target = path or prefs_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    data = {k: prefs.get(k, v) for k, v in DEFAULT_PREFS.items()}
    tmp = target.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, target)


# ---------------------------------------------------------------------------
# Single instance
# ---------------------------------------------------------------------------


def _runtime_dir() -> Path:
    raw = os.environ.get("XDG_RUNTIME_DIR", "").strip()
    if raw and Path(raw).is_dir():
        return Path(raw)
    from backend.utils.paths import get_cache_dir

    return get_cache_dir()


def instance_socket_path() -> str:
    return str(_runtime_dir() / "musicotekor-desktop.sock")


class DesktopInstanceGuard:
    """Primary/secondary election with ``flock`` (crash-safe), activation with ``QLocalServer``.

    The primary holds an exclusive ``flock``: the kernel releases it if the process dies,
    so a crash never leaves the application unstartable. Only the primary (re)creates the
    socket, which removes any stale socket left by a crash without racing a live instance.
    """

    def __init__(self) -> None:
        self.socket_path = instance_socket_path()
        self._lock_path = self.socket_path + ".lock"
        self._fd: int | None = None
        self._server: Any = None

    def try_become_primary(self) -> bool:
        fd = os.open(self._lock_path, os.O_RDWR | os.O_CREAT, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            os.close(fd)
            return False
        self._fd = fd
        return True

    def listen(self, on_activate: Callable[[], None]) -> None:
        from PySide6.QtNetwork import QLocalServer

        QLocalServer.removeServer(self.socket_path)  # safe: we hold the primary lock
        server = QLocalServer()
        server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        if not server.listen(self.socket_path):
            return  # activation unavailable, the instance still works

        def _on_connection() -> None:
            while server.hasPendingConnections():
                conn = server.nextPendingConnection()
                conn.readyRead.connect(lambda c=conn: (c.readAll(), on_activate(), c.disconnectFromServer()))

        server.newConnection.connect(_on_connection)
        self._server = server

    @staticmethod
    def activate_primary(socket_path: str, timeout_s: float = 6.0) -> bool:
        """Ask the running instance to come to the front (retries while it is still starting)."""
        import time

        from PySide6.QtNetwork import QLocalSocket

        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            sock = QLocalSocket()
            sock.connectToServer(socket_path)
            if sock.waitForConnected(500):
                sock.write(b"activate\n")
                sock.waitForBytesWritten(500)
                sock.disconnectFromServer()
                return True
            time.sleep(0.3)
        return False

    def release(self) -> None:
        if self._server is not None:
            self._server.close()
            self._server = None
        if self._fd is not None:
            os.close(self._fd)
            self._fd = None


# ---------------------------------------------------------------------------
# Notifications (org.freedesktop.Notifications)
# ---------------------------------------------------------------------------


def notification_text(track: dict[str, Any]) -> tuple[str, str]:
    title = str(track.get("title") or track.get("filename") or "Lecture en cours")
    parts = [str(p) for p in (track.get("artist"), track.get("album")) if p]
    return title, " — ".join(parts)


class TrackNotifier:
    """Sends one replaceable desktop notification per track change, in a background thread."""

    def __init__(self, app_icon: str = "musicotekor") -> None:
        self._app_icon = app_icon
        self._replaces_id = 0
        self._lock = threading.Lock()

    @staticmethod
    def available() -> bool:
        try:
            import dbus_fast  # noqa: F401
        except ImportError:
            return False
        return True

    def notify(self, summary: str, body: str, *, wait: bool = False) -> None:
        thread = threading.Thread(target=self._send, args=(summary, body), daemon=True)
        thread.start()
        if wait:
            thread.join(timeout=5)

    def _send(self, summary: str, body: str) -> None:
        try:
            asyncio.run(self._send_async(summary, body))
        except Exception:
            pass  # no notification daemon: silently ignored, playback is unaffected

    async def _send_async(self, summary: str, body: str) -> None:
        from dbus_fast import BusType, Message, MessageType, Variant
        from dbus_fast.aio import MessageBus

        bus = await MessageBus(bus_type=BusType.SESSION).connect()
        try:
            with self._lock:
                replaces = self._replaces_id
            reply = await bus.call(
                Message(
                    destination="org.freedesktop.Notifications",
                    path="/org/freedesktop/Notifications",
                    interface="org.freedesktop.Notifications",
                    member="Notify",
                    signature="susssasa{sv}i",
                    body=[
                        "Musicotekor",
                        replaces,
                        self._app_icon,
                        summary,
                        body,
                        [],
                        {"desktop-entry": Variant("s", "musicotekor"), "category": Variant("s", "x-musicotekor.track")},
                        5000,
                    ],
                )
            )
            if reply is not None and reply.message_type == MessageType.METHOD_RETURN and reply.body:
                with self._lock:
                    self._replaces_id = int(reply.body[0])
        finally:
            bus.disconnect()


def is_external_web_link(url: str) -> bool:
    """True for an ``https://`` link the user may open in the system browser.

    The embedded window itself never leaves the local backend; a clicked https link
    (e.g. « Voir la version sur GitHub ») is handed to the desktop's default browser.
    """
    from urllib.parse import urlsplit

    try:
        parts = urlsplit(url.strip())
    except ValueError:
        return False
    return parts.scheme.lower() == "https" and bool(parts.hostname) and not parts.username and not parts.password

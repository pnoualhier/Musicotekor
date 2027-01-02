"""The door phones come through: a second ASGI entry in front of the application.

The application itself keeps listening on 127.0.0.1 only and knows nothing of the network. This door
lets through a closed list of actions, for devices the user has paired, and only from private addresses.
Everything that is not listed is refused, so that a route added later stays closed until it is opened here.
"""

from __future__ import annotations

import asyncio
import ipaddress
import json
import re
from http.cookies import CookieError, SimpleCookie
from typing import Any, Awaitable, Callable

from ..utils.logger import get_logger
from .devices import Device, DeviceStore

logger = get_logger("remote.gate")

COOKIE = "musicotekor_device"
COOKIE_SECONDS = 365 * 24 * 3600
DEVICE_KEY = "musicotekor.device"  # in the ASGI scope: set here only
MAX_PAIR_BODY = 1024

PAIR_PATH = "/api/remote/pair"

NOT_PAIRED = "Ce téléphone n'est pas autorisé."
WRONG_CODE = "Code faux ou expiré. Affichez un nouveau code sur l'ordinateur."
COMPUTER_ONLY = "Cette action se fait sur l'ordinateur."
TOO_MANY = "Trop d'appareils autorisés : retirez-en un sur l'ordinateur."

_ID = r"\d+"
_LIBRARY_READ = (
    rf"tracks|track-ids|tracks/{_ID}(/(lyrics|stream|replaygain))?|albums|albums/{_ID}(/(cover|replaygain))?"
    rf"|artists|artists/{_ID}/image|genres|favorites|stats"
)
ALLOWED: dict[str, re.Pattern[str]] = {
    "GET": re.compile(
        rf"/api/(health|settings|library/({_LIBRARY_READ})|player/(status|queue)|playlists(/{_ID})?"
        r"|scanner/status|culture/.+|discovery/.+)"
    ),
    "HEAD": re.compile(rf"/api/library/tracks/{_ID}/stream"),
    "POST": re.compile(
        r"/api/(player/(play|pause|stop|next|previous|seek|volume|mute|shuffle|repeat|queue/add|queue/clear"
        r"|browser/report|browser/release|output/computer)|remote/listen"
        rf"|library/tracks/{_ID}/favorite|discovery/(tracks/prefs|radios|radios/{_ID}/exclude"
        r"|games/(blind-test/check|covers/check|years/check|sessions)))"
    ),
    "PUT": re.compile(rf"/api/(player/queue|discovery/tracks/{_ID}/prefs)"),
    "DELETE": re.compile(rf"/api/player/queue/{_ID}"),
}


def is_allowed(method: str, path: str) -> bool:
    pattern = ALLOWED.get(method)
    return pattern is not None and pattern.fullmatch(path) is not None


def _is_private(address: str) -> bool:
    try:
        return ipaddress.ip_address(address).is_private
    except ValueError:
        return False


Scope = dict[str, Any]
Receive = Callable[[], Awaitable[dict[str, Any]]]
Send = Callable[[dict[str, Any]], Awaitable[None]]


class RemoteGate:
    def __init__(
        self, app: Callable[..., Awaitable[None]], devices: DeviceStore, is_local: Callable[[str], bool]
    ) -> None:
        self._app = app
        self._is_local = is_local
        self._devices = devices
        self._running: dict[str, set[asyncio.Task[Any]]] = {}
        self._cut: set[asyncio.Task[Any]] = set()
        self._open_pages: dict[str, int] = {}

    def is_connected(self, device_id: str) -> bool:
        return self._open_pages.get(device_id, 0) > 0

    def disconnect(self, device_id: str | None = None) -> None:
        """Cuts what this device (or every device) is receiving, a track being streamed included."""
        for key, tasks in self._running.items():
            if device_id in (None, key):
                for task in tasks:
                    self._cut.add(task)
                    task.cancel()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in ("http", "websocket"):
            return
        headers = {name.decode("latin-1").lower(): value.decode("latin-1") for name, value in scope["headers"]}
        is_socket = scope["type"] == "websocket"
        method, path = scope.get("method", "GET"), scope["path"]

        # The address typed must be the one of this computer: a foreign site name pointing here is refused.
        address, port = scope.get("server") or ("", 0)
        host = f"{address}:{port}"
        client = (scope.get("client") or ("", 0))[0]
        if not _is_private(client) or not self._is_local(address) or headers.get("host") != host:
            return await self._refuse(scope, send, 403, "Hôte non autorisé.")
        origin = headers.get("origin")
        if origin != f"http://{host}" and (origin is not None or is_socket or method not in ("GET", "HEAD")):
            return await self._refuse(scope, send, 403, "Origine externe refusée.")

        if path == PAIR_PATH and method == "POST" and not is_socket:
            return await self._pair(receive, send)
        if not is_socket and path != "/ws" and not path.startswith("/api"):
            # The interface itself holds nothing personal: it is what asks for the code.
            if method not in ("GET", "HEAD") or path.startswith(("/docs", "/redoc", "/openapi")):
                return await self._refuse(scope, send, 404, "Ressource introuvable.")
            return await self._app(self._inner(scope, None), receive, send)

        device = self._device(headers.get("cookie", ""))
        if device is None:
            return await self._refuse(scope, send, 401, NOT_PAIRED)
        if path != "/ws" if is_socket else not is_allowed(method, path):
            return await self._refuse(scope, send, 403, COMPUTER_ONLY)
        await self._serve(device, scope, receive, send)

    async def _serve(self, device: Device, scope: Scope, receive: Receive, send: Send) -> None:
        task = asyncio.current_task()
        assert task is not None
        is_socket = scope["type"] == "websocket"
        self._running.setdefault(device.id, set()).add(task)
        if is_socket:
            self._open_pages[device.id] = self._open_pages.get(device.id, 0) + 1
        try:
            await self._app(self._inner(scope, device), receive, send)
        except asyncio.CancelledError:
            if task not in self._cut:
                raise
            task.uncancel()
            if is_socket:
                try:
                    await send({"type": "websocket.close", "code": 1008})
                except Exception as exc:  # already closed by the other side
                    logger.debug("Connexion déjà fermée : %s", exc)
        finally:
            self._cut.discard(task)
            self._running[device.id].discard(task)
            if is_socket:
                self._open_pages[device.id] -= 1

    @staticmethod
    def _inner(scope: Scope, device: Device | None) -> Scope:
        """What the application sees: a local request (host and origin have been checked here)."""
        kept = [(n, v) for n, v in scope["headers"] if n.lower() not in (b"host", b"origin", b"cookie")]
        return {**scope, "headers": [(b"host", b"127.0.0.1"), *kept], DEVICE_KEY: device}

    def _device(self, cookie: str) -> Device | None:
        try:
            morsel = SimpleCookie(cookie).get(COOKIE)
        except CookieError:
            return None
        return self._devices.recognise(morsel.value) if morsel else None

    async def _pair(self, receive: Receive, send: Send) -> None:
        body = b""
        while True:
            message = await receive()
            if message["type"] != "http.request":
                return
            body += message.get("body", b"")
            if len(body) > MAX_PAIR_BODY:
                return await self._answer(send, 413, {"detail": WRONG_CODE})
            if not message.get("more_body"):
                break
        try:
            asked = json.loads(body)
            code = str(asked["code"])
        except (ValueError, KeyError, TypeError):
            return await self._answer(send, 400, {"detail": WRONG_CODE})
        if self._devices.full:
            return await self._answer(send, 409, {"detail": TOO_MANY})
        paired = self._devices.pair("".join(code.split()), asked.get("name"))
        if paired is None:
            return await self._answer(send, 403, {"detail": WRONG_CODE})
        device, secret = paired
        cookie = f"{COOKIE}={device.id}.{secret}; Path=/; Max-Age={COOKIE_SECONDS}; HttpOnly; SameSite=Strict"
        await self._answer(send, 200, {"name": device.name}, [(b"set-cookie", cookie.encode())])

    async def _refuse(self, scope: Scope, send: Send, status: int, detail: str) -> None:
        if scope["type"] == "websocket":
            await send({"type": "websocket.close", "code": 1008})
        else:
            await self._answer(send, status, {"detail": detail})

    @staticmethod
    async def _answer(send: Send, status: int, body: dict[str, Any], extra: list[tuple[bytes, bytes]] | None = None) -> None:
        content = json.dumps(body, ensure_ascii=False).encode()
        headers = [
            (b"content-type", b"application/json"), (b"content-length", str(len(content)).encode()),
            (b"cache-control", b"no-store"), (b"x-content-type-options", b"nosniff"), *(extra or []),
        ]
        await send({"type": "http.response.start", "status": status, "headers": headers})
        await send({"type": "http.response.body", "body": content})

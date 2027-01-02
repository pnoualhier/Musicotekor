"""Opens and closes the door for phones while the application runs (see gate.py)."""

from __future__ import annotations

import asyncio
import contextlib
import fcntl
import ipaddress
import socket
import struct
import time
from pathlib import Path
from typing import Any, Iterator

import uvicorn

from ..utils.config import ConfigManager
from ..utils.logger import get_logger
from .devices import DeviceStore
from .gate import RemoteGate

logger = get_logger("remote.access")

DEFAULT_PORT = 8766
_SIOCGIFADDR = 0x8915
_NET = Path("/sys/class/net")
# Networks made by software on this computer (VPN, containers, virtual machines): no phone is there.
_VIRTUAL = ("lo", "docker", "br-", "veth", "virbr", "vnet", "vmnet", "vboxnet", "tun", "tap", "wg")
_ETHERNET = "1"  # Wi-Fi included
_REFRESH_SECONDS = 5.0


def _interfaces() -> list[str]:
    """Real network cards. Without any (inside a container), whatever looks like one."""
    names = [name for _, name in socket.if_nameindex()]
    real = [name for name in names if (_NET / name / "device").exists()]
    if real:
        return real
    likely = []
    for name in names:
        try:
            kind = (_NET / name / "type").read_text().strip()
        except OSError:
            kind = _ETHERNET
        if kind == _ETHERNET and not name.startswith(_VIRTUAL):
            likely.append(name)
    return likely


def local_addresses() -> list[str]:
    """IPv4 addresses a phone of the same network can use."""
    found: list[str] = []
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        for name in _interfaces():
            try:
                answer = fcntl.ioctl(probe.fileno(), _SIOCGIFADDR, struct.pack("256s", name.encode()[:15]))
            except OSError:
                continue  # no IPv4 address
            address = ipaddress.IPv4Address(answer[20:24])
            if address.is_private and not address.is_loopback and not address.is_link_local:
                found.append(str(address))
    return found


class _Server(uvicorn.Server):
    """Runs inside the application: the signals stay with the main server."""

    @contextlib.contextmanager
    def capture_signals(self) -> Iterator[None]:
        yield

    def install_signal_handlers(self) -> None:
        return


class RemoteAccess:
    """Used from the event loop only."""

    def __init__(self, config: ConfigManager, app: Any) -> None:
        self._config = config
        self.devices = DeviceStore(config.path.with_name("remote_devices.json"))
        self.gate = RemoteGate(app, self.devices, self._is_local)
        self._addresses: tuple[float, list[str]] = (0.0, [])
        self._server: _Server | None = None
        self._task: asyncio.Task[None] | None = None
        self._error: str | None = None

    def _is_local(self, address: str) -> bool:
        """Is this address of the computer the one of a real network? (the door listens on all of them)"""
        read_at, known = self._addresses
        if time.monotonic() - read_at > _REFRESH_SECONDS:
            known = local_addresses()
            self._addresses = (time.monotonic(), known)
        return address in known or ipaddress.ip_address(address).is_loopback

    @property
    def port(self) -> int:
        port = self._config.get("remote", {}).get("port")
        return port if isinstance(port, int) and 1024 <= port <= 65535 else DEFAULT_PORT

    @property
    def enabled(self) -> bool:
        return self._config.get("remote", {}).get("enabled") is True

    async def start(self) -> None:
        if self._task is not None and not self._task.done():
            return
        self._error = None
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            listener.bind(("0.0.0.0", self.port))
        except OSError as exc:
            listener.close()
            self._error = f"Le port {self.port} est déjà utilisé par un autre programme."
            logger.warning("Accès depuis le téléphone impossible : %s", exc)
            return
        self._server = _Server(
            uvicorn.Config(
                self.gate, lifespan="off", log_config=None, access_log=False, proxy_headers=False,
                server_header=False, limit_concurrency=64,
            )
        )
        self._task = asyncio.create_task(self._server.serve(sockets=[listener]))
        while not self._server.started and not self._task.done():
            await asyncio.sleep(0.01)
        logger.info("Accès depuis le téléphone ouvert sur le port %d.", self.port)

    async def stop(self) -> None:
        self.devices.cancel_code()
        server, task, self._server, self._task = self._server, self._task, None, None
        self._error = None
        if server is None or task is None:
            return
        server.should_exit = server.force_exit = True
        self.gate.disconnect()
        with contextlib.suppress(asyncio.TimeoutError):
            await asyncio.wait_for(task, timeout=5)
        logger.info("Accès depuis le téléphone fermé.")

    async def set_enabled(self, enabled: bool) -> None:
        self._config.update({"remote": {"enabled": enabled}})
        await (self.start() if enabled else self.stop())

    def status(self) -> dict[str, Any]:
        running = self._task is not None and not self._task.done()
        code = self.devices.current_code() if running else None
        return {
            "enabled": self.enabled,
            "running": running,
            "error": self._error,
            "port": self.port,
            "urls": [f"http://{address}:{self.port}" for address in local_addresses()],
            "code": {"value": code[0], "expires_in": code[1]} if code else None,
            "devices": [
                {
                    "id": d.id, "name": d.name, "paired_at": d.paired_at, "last_seen": d.last_seen,
                    "connected": self.gate.is_connected(d.id),
                }
                for d in self.devices.all()
            ],
        }

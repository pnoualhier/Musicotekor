"""Phones allowed by the user, and the short-lived code that lets a new one in."""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import tempfile
import time
from dataclasses import asdict, dataclass
from pathlib import Path

from ..utils.logger import get_logger

logger = get_logger("remote.devices")

MAX_DEVICES = 20
MAX_NAME_LENGTH = 40
CODE_LIFETIME_SECONDS = 300.0
MAX_WRONG_CODES = 5
# « Last seen » is shown in the settings: no need to write the file at every request.
SAVE_SEEN_EVERY_SECONDS = 600.0


@dataclass
class Device:
    id: str
    name: str
    secret_hash: str
    paired_at: float
    last_seen: float


def _hash(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()  # 256 random bits: no need for a slow hash


def clean_name(raw: object) -> str:
    text = "".join(c for c in str(raw or "") if c.isprintable())
    return " ".join(text.split())[:MAX_NAME_LENGTH] or "Mobile"


class DeviceStore:
    """Used from the event loop only. The file holds fingerprints, never the secrets themselves."""

    def __init__(self, path: Path) -> None:
        self._path = path
        self._devices: dict[str, Device] = {}
        self._code: tuple[str, float] | None = None  # value, expiry (monotonic)
        self._wrong = 0
        self._saved_seen: dict[str, float] = {}
        self._read()

    def _read(self) -> None:
        try:
            raw = json.loads(self._path.read_text(encoding="utf-8"))
            self._devices = {d["id"]: Device(**d) for d in raw["devices"]}
        except FileNotFoundError:
            pass
        except (OSError, ValueError, KeyError, TypeError) as exc:  # nobody gets in on a damaged file
            logger.warning("Liste des téléphones autorisés illisible, à associer de nouveau : %s", exc)

    def _write(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=".remote_devices.", dir=self._path.parent)  # readable by the user only
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as file:
                json.dump({"devices": [asdict(d) for d in self._devices.values()]}, file, indent=2, ensure_ascii=False)
            os.replace(tmp, self._path)
        except OSError:
            Path(tmp).unlink(missing_ok=True)
            raise
        self._saved_seen = {d.id: d.last_seen for d in self._devices.values()}

    def all(self) -> list[Device]:
        return sorted(self._devices.values(), key=lambda d: d.paired_at)

    # ---- pairing ------------------------------------------------------------------------------------
    def new_code(self) -> str:
        self._code = (f"{secrets.randbelow(1_000_000):06d}", time.monotonic() + CODE_LIFETIME_SECONDS)
        self._wrong = 0
        return self._code[0]

    def current_code(self) -> tuple[str, int] | None:
        if self._code is None or time.monotonic() >= self._code[1]:
            self._code = None
            return None
        return self._code[0], int(self._code[1] - time.monotonic())

    def cancel_code(self) -> None:
        self._code = None

    def pair(self, code: str, name: object) -> tuple[Device, str] | None:
        """The new device and its secret, or None when the code is not (or no longer) the right one."""
        current = self.current_code()
        if current is None:
            return None
        if not secrets.compare_digest(code.encode(), current[0].encode()):
            self._wrong += 1
            if self._wrong >= MAX_WRONG_CODES:
                logger.warning("Code d'association annulé après %d essais faux.", self._wrong)
                self._code = None
            return None
        self._code = None  # one phone per code
        label, taken = clean_name(name), {d.name for d in self._devices.values()}
        if label in taken:
            label = next(f"{label[:MAX_NAME_LENGTH - 4]} {n}" for n in range(2, 1000) if f"{label[:MAX_NAME_LENGTH - 4]} {n}" not in taken)
        secret, now = secrets.token_urlsafe(32), time.time()
        device = Device(id=secrets.token_hex(8), name=label, secret_hash=_hash(secret), paired_at=now, last_seen=now)
        self._devices[device.id] = device
        self._write()
        logger.info("Téléphone autorisé : %s", device.name)
        return device, secret

    @property
    def full(self) -> bool:
        return len(self._devices) >= MAX_DEVICES

    def recognise(self, token: str) -> Device | None:
        device_id, _, secret = token.partition(".")
        device = self._devices.get(device_id)
        if device is None or not secrets.compare_digest(device.secret_hash, _hash(secret)):
            return None
        device.last_seen = time.time()
        if device.last_seen - self._saved_seen.get(device.id, 0.0) > SAVE_SEEN_EVERY_SECONDS:
            try:
                self._write()
            except OSError as exc:
                logger.debug("Dernière visite non enregistrée : %s", exc)
                self._saved_seen[device.id] = device.last_seen
        return device

    def forget(self, device_id: str) -> Device | None:
        device = self._devices.pop(device_id, None)
        if device is not None:
            self._write()
            logger.info("Téléphone retiré : %s", device.name)
        return device

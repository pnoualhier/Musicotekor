"""Manual update check against the project's GitHub releases.

Musicotekor works offline: this module never runs on its own. It is only called
when the user clicks « Vérifier les mises à jour ». It reads public release
metadata (version, date, link); it never downloads nor installs anything.
The request carries no personal data: only a generic User-Agent.
"""

from __future__ import annotations

import json
import os
import re
import tempfile
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .. import __version__
from .paths import get_state_dir

RELEASES_PAGE_URL = "https://github.com/pnoualhier/Musicotekor/releases"
LATEST_RELEASE_API_URL = "https://api.github.com/repos/pnoualhier/Musicotekor/releases/latest"
REQUEST_TIMEOUT_SECONDS = 10
STATE_FILE_NAME = "update_check.json"
MAX_RESPONSE_BYTES = 2 * 1024 * 1024


def state_file() -> Path:
    return get_state_dir() / STATE_FILE_NAME


def version_key(version: str) -> tuple:
    """Comparable key: ``v1.0.10`` > ``1.0.9`` ; ``1.0.1~rc1`` / ``1.0.1-rc1`` < ``1.0.1``."""
    text = version.strip().lower().lstrip("v")
    match = re.search(r"[~-]", text)
    main, pre = (text[: match.start()], text[match.end():]) if match else (text, None)
    numbers = tuple(int(n) for n in re.findall(r"\d+", main))
    numbers = numbers + (0,) * (3 - len(numbers))  # « 1.1 » == « 1.1.0 »
    # A release without pre-release suffix sorts after its pre-releases.
    return numbers, (1, "") if pre is None else (0, pre)


def load_last_check() -> dict[str, Any] | None:
    path = state_file()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _save_last_check(record: dict[str, Any]) -> None:
    path = state_file()
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".update_check.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(record, fh, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
    except OSError:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def fetch_latest_release(url: str | None = None, timeout: float = REQUEST_TIMEOUT_SECONDS) -> dict[str, Any]:
    """Return ``{version, tag, published_at, url, deb_asset}`` of the latest published release."""
    request = urllib.request.Request(
        url or LATEST_RELEASE_API_URL,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": f"Musicotekor/{__version__} (update check)",
        },
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310 - fixed https URL
        raw = response.read(MAX_RESPONSE_BYTES + 1)
    if len(raw) > MAX_RESPONSE_BYTES:
        raise ValueError("Réponse trop volumineuse.")
    payload = json.loads(raw.decode("utf-8"))
    tag = str(payload.get("tag_name") or "").strip()
    if not tag:
        raise ValueError("Réponse sans numéro de version.")
    deb = next(
        (a for a in payload.get("assets") or [] if str(a.get("name", "")).endswith(".deb")),
        None,
    )
    html_url = str(payload.get("html_url") or "")
    return {
        "version": tag.lstrip("vV"),
        "tag": tag,
        "published_at": payload.get("published_at"),
        "url": html_url if html_url.startswith("https://github.com/") else RELEASES_PAGE_URL,
        "deb_asset": deb.get("name") if deb else None,
    }


def _describe_error(exc: Exception) -> str:
    if isinstance(exc, urllib.error.HTTPError):
        if exc.code == 404:
            return "Aucune version publiée n'a été trouvée."
        if exc.code in (403, 429):
            return "GitHub limite temporairement les requêtes : réessayez plus tard."
        return f"Le serveur de GitHub a répondu par une erreur ({exc.code})."
    if isinstance(exc, (urllib.error.URLError, TimeoutError, OSError)):
        return "Impossible de joindre GitHub : vérifiez la connexion Internet."
    return "La réponse de GitHub n'a pas pu être lue."


def check_for_updates(current_version: str = __version__, url: str | None = None) -> dict[str, Any]:
    """Query the latest release, remember the result and return it (never raises on network errors)."""
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    previous = load_last_check() or {}
    record: dict[str, Any] = {
        "checked_at": now,
        "current_version": current_version,
        "last_success_at": previous.get("last_success_at"),
    }
    try:
        latest = fetch_latest_release(url)
    except Exception as exc:  # network, HTTP, JSON: reported to the user, never fatal
        record.update(
            status="error",
            message=_describe_error(exc),
            latest_version=previous.get("latest_version"),
            latest_published_at=previous.get("latest_published_at"),
            release_url=previous.get("release_url") or RELEASES_PAGE_URL,
            deb_asset=previous.get("deb_asset"),
        )
    else:
        newer = version_key(latest["version"]) > version_key(current_version)
        record.update(
            status="update_available" if newer else "up_to_date",
            message=(
                f"La version {latest['version']} est disponible."
                if newer
                else "Vous utilisez la dernière version publiée."
            ),
            latest_version=latest["version"],
            latest_published_at=latest["published_at"],
            release_url=latest["url"],
            deb_asset=latest["deb_asset"],
            last_success_at=now,
        )
    try:
        _save_last_check(record)
    except OSError:
        pass  # the result is still returned; only the « last check » memory is lost
    return record

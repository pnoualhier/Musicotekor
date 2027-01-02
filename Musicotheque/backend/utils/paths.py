"""XDG-compliant path resolution for Musicotekor (Musicothèque) on Debian Linux.

Directory names: ``musicotekor`` (name of the Debian package and command). Folders created
by earlier versions under the former name ``musicotheque`` are **reused in place** when
the new folder does not exist yet: nothing is ever moved, copied or deleted.
Each XDG base (config, data, cache, state) is resolved independently.
"""

from __future__ import annotations

import os
from pathlib import Path

APP_NAME = "musicotekor"
LEGACY_APP_NAME = "musicotheque"

# Repository root: Musicotheque/
PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG_TEMPLATE = PROJECT_ROOT / "config" / "config.json"


def _xdg_base(env_var: str, fallback_relative: str) -> Path:
    raw = os.environ.get(env_var, "").strip()
    if raw:
        candidate = Path(raw).expanduser()
        if candidate.is_absolute():
            return candidate
    return Path.home() / fallback_relative


def _app_dir(base: Path) -> Path:
    """Return ``base/musicotekor``, or the legacy ``base/musicotheque`` folder if only it exists."""
    current = base / APP_NAME
    legacy = base / LEGACY_APP_NAME
    if not current.exists() and legacy.is_dir():
        return legacy
    return current


def get_config_dir() -> Path:
    """Return XDG config directory (~/.config/musicotekor or override)."""
    override = os.environ.get("MUSICOTHEQUE_CONFIG_DIR", "").strip()
    path = Path(override).expanduser() if override else _app_dir(_xdg_base("XDG_CONFIG_HOME", ".config"))
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_data_dir() -> Path:
    """Return XDG data directory (~/.local/share/musicotekor or override)."""
    override = os.environ.get("MUSICOTHEQUE_DATA_DIR", "").strip()
    path = Path(override).expanduser() if override else _app_dir(_xdg_base("XDG_DATA_HOME", ".local/share"))
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_log_dir() -> Path:
    """Return XDG state/log directory (~/.local/state/musicotekor/logs or override)."""
    override = os.environ.get("MUSICOTHEQUE_LOG_DIR", "").strip()
    if override:
        path = Path(override).expanduser()
    else:
        path = _app_dir(_xdg_base("XDG_STATE_HOME", ".local/state")) / "logs"
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_config_file() -> Path:
    """Return path to active config.json."""
    override = os.environ.get("MUSICOTHEQUE_CONFIG_FILE", "").strip()
    if override:
        path = Path(override).expanduser()
        path.parent.mkdir(parents=True, exist_ok=True)
        return path
    return get_config_dir() / "config.json"


def get_database_path() -> Path:
    """Return path to SQLite database file."""
    override = os.environ.get("MUSICOTHEQUE_DB_PATH", "").strip()
    if override:
        path = Path(override).expanduser()
        path.parent.mkdir(parents=True, exist_ok=True)
        return path
    return get_data_dir() / "musicotheque.db"


def get_cache_dir() -> Path:
    """Return XDG cache directory (~/.cache/musicotekor or override)."""
    override = os.environ.get("MUSICOTHEQUE_CACHE_DIR", "").strip()
    path = Path(override).expanduser() if override else _app_dir(_xdg_base("XDG_CACHE_HOME", ".cache"))
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_cover_cache_dir() -> Path:
    """Return local cover art cache directory."""
    path = get_cache_dir() / "covers"
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_backups_dir() -> Path:
    """Return dedicated directory for SQLite backups."""
    override = os.environ.get("MUSICOTHEQUE_BACKUPS_DIR", "").strip()
    path = Path(override).expanduser() if override else get_data_dir() / "backups"
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_state_dir() -> Path:
    """Return XDG state directory (~/.local/state/musicotekor or override)."""
    override = os.environ.get("MUSICOTEKOR_STATE_DIR", "").strip()
    path = Path(override).expanduser() if override else _app_dir(_xdg_base("XDG_STATE_HOME", ".local/state"))
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_log_file() -> Path:
    """Return path to rotating application log file."""
    return get_log_dir() / "musicotheque.log"



def describe_paths() -> dict[str, str]:
    """Resolved locations of every user file, **without creating anything**.

    Used by ``musicotekor --paths`` and the documentation. Mirrors the get_* functions.
    """

    def env(name: str) -> Path | None:
        raw = os.environ.get(name, "").strip()
        return Path(raw).expanduser() if raw else None

    config_dir = env("MUSICOTHEQUE_CONFIG_DIR") or _app_dir(_xdg_base("XDG_CONFIG_HOME", ".config"))
    data_dir = env("MUSICOTHEQUE_DATA_DIR") or _app_dir(_xdg_base("XDG_DATA_HOME", ".local/share"))
    return {
        "config_file": str(env("MUSICOTHEQUE_CONFIG_FILE") or config_dir / "config.json"),
        "database": str(env("MUSICOTHEQUE_DB_PATH") or data_dir / "musicotheque.db"),
        "backups": str(env("MUSICOTHEQUE_BACKUPS_DIR") or data_dir / "backups"),
        "cache": str(env("MUSICOTHEQUE_CACHE_DIR") or _app_dir(_xdg_base("XDG_CACHE_HOME", ".cache"))),
        "logs": str(env("MUSICOTHEQUE_LOG_DIR") or _app_dir(_xdg_base("XDG_STATE_HOME", ".local/state")) / "logs"),
    }


def desktop_socket_path() -> str:
    """Where the desktop window listens for « come to the front » (second launch, MPRIS Raise)."""
    raw = os.environ.get("XDG_RUNTIME_DIR", "").strip()
    folder = Path(raw) if raw and Path(raw).is_dir() else get_cache_dir()
    return str(folder / "musicotekor-desktop.sock")

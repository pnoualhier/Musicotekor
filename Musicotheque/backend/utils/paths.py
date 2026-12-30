"""XDG-compliant path resolution for Musicotheque on Debian Linux."""

from __future__ import annotations

import os
from pathlib import Path

APP_NAME = "musicotheque"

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


def get_config_dir() -> Path:
    """Return XDG config directory (~/.config/musicotheque or override)."""
    override = os.environ.get("MUSICOTHEQUE_CONFIG_DIR", "").strip()
    path = Path(override).expanduser() if override else _xdg_base("XDG_CONFIG_HOME", ".config") / APP_NAME
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_data_dir() -> Path:
    """Return XDG data directory (~/.local/share/musicotheque or override)."""
    override = os.environ.get("MUSICOTHEQUE_DATA_DIR", "").strip()
    path = Path(override).expanduser() if override else _xdg_base("XDG_DATA_HOME", ".local/share") / APP_NAME
    path.mkdir(parents=True, exist_ok=True)
    return path


def get_log_dir() -> Path:
    """Return XDG state/log directory (~/.local/state/musicotheque/logs or override)."""
    override = os.environ.get("MUSICOTHEQUE_LOG_DIR", "").strip()
    if override:
        path = Path(override).expanduser()
    else:
        path = _xdg_base("XDG_STATE_HOME", ".local/state") / APP_NAME / "logs"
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
    """Return XDG cache directory (~/.cache/musicotheque or override)."""
    override = os.environ.get("MUSICOTHEQUE_CACHE_DIR", "").strip()
    path = Path(override).expanduser() if override else _xdg_base("XDG_CACHE_HOME", ".cache") / APP_NAME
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


def get_log_file() -> Path:
    """Return path to rotating application log file."""
    return get_log_dir() / "musicotheque.log"


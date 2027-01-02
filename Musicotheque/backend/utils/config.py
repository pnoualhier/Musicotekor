"""Persistent JSON configuration manager backed by XDG config directory."""

from __future__ import annotations

import copy
import json
import math
import os
import tempfile
import threading
from pathlib import Path
from typing import Any

from ..player.equalizer import FLAT, clean_bands, clean_profiles
from .appearance import clean_appearance, clean_language
from .logger import get_logger
from .paths import DEFAULT_CONFIG_TEMPLATE, get_config_file

logger = get_logger("config")

DEFAULT_CONFIG: dict[str, Any] = {
    "locations": [],
    "supported_extensions": [
        ".mp3",
        ".flac",
        ".ogg",
        ".oga",
        ".wav",
        ".m4a",
        ".aac",
        ".opus",
        ".wma",
    ],
    "excluded_directories": [
        ".git",
        ".svn",
        ".hg",
        ".Trash",
        ".Trash-1000",
        "__pycache__",
        "node_modules",
        "lost+found",
        "$RECYCLE.BIN",
        "System Volume Information",
    ],
    "exclude_hidden_files": True,
    "follow_symlinks": False,
    "watcher": {
        "enabled": True,
        "debounce_seconds": 1.0,
        "file_stability_interval_seconds": 0.4,
        "file_stability_checks": 2,
        "file_stability_timeout_seconds": 30.0,
        "resync_interval_seconds": 300,
        "disconnect_check_interval_seconds": 10,
        "restart_max_retries": 5,
        "restart_backoff_seconds": 5.0,
    },
    "player": {
        "preferred_engine": "auto",
        "volume": 80,
        "repeat_mode": "off",
        "shuffle": False,
        "restore_queue": False,
        "gapless": True,
        "crossfade_enabled": False,
        "crossfade_seconds": 4.0,
        "normalization": "off",
        "preamp_db": 0.0,
        "prevent_clipping": True,
        "eq_enabled": False,
        "eq_profile": "flat",
        "eq_bands": [0.0] * 10,
        "eq_profiles": [],
    },
    "server": {
        "host": "127.0.0.1",
        "port": 8765,
        "allowed_origins": [
            "http://127.0.0.1:5173",
            "http://localhost:5173",
            "http://127.0.0.1:3000",
            "http://localhost:3000",
            "http://127.0.0.1:8765",
            "http://localhost:8765",
        ],
    },
    # Access from a phone of the same network: changed by its own route only, from this computer.
    "remote": {"enabled": False, "port": 8766},
    "general": {
        "language": "fr",
        "log_level": "INFO",
        "page_size_default": 50,
        "page_size_max": 500,
    },
    "appearance": clean_appearance(None),
}


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    merged = copy.deepcopy(base)
    for key, value in override.items():
        if key in merged and isinstance(merged[key], dict) and isinstance(value, dict):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = copy.deepcopy(value)
    return merged


def _bounded(value: Any, low: float, high: float, fallback: float) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return fallback
    return max(low, min(high, number)) if math.isfinite(number) else fallback


def normalize_extensions(exts: list[str]) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for ext in exts:
        cleaned = str(ext).strip().lower()
        if not cleaned:
            continue
        if not cleaned.startswith("."):
            cleaned = f".{cleaned}"
        if cleaned not in seen:
            seen.add(cleaned)
            result.append(cleaned)
    return result


def _clean_general(raw: Any) -> dict[str, Any]:
    general = {**DEFAULT_CONFIG["general"], **(raw if isinstance(raw, dict) else {})}
    general["language"] = clean_language(general["language"])
    return general


class ConfigManager:
    """Thread-safe JSON configuration loader and atomic writer."""

    def __init__(self, config_path: Path | None = None) -> None:
        self._path = config_path or get_config_file()
        self._lock = threading.RLock()
        self._data: dict[str, Any] = copy.deepcopy(DEFAULT_CONFIG)
        self.load()

    @property
    def path(self) -> Path:
        return self._path

    def _seed_defaults(self) -> dict[str, Any]:
        if DEFAULT_CONFIG_TEMPLATE.exists():
            try:
                loaded = json.loads(DEFAULT_CONFIG_TEMPLATE.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    return _deep_merge(DEFAULT_CONFIG, loaded)
            except (OSError, json.JSONDecodeError) as exc:
                logger.warning("Modèle de configuration illisible (%s) : %s", DEFAULT_CONFIG_TEMPLATE, exc)
        return copy.deepcopy(DEFAULT_CONFIG)

    def load(self) -> dict[str, Any]:
        with self._lock:
            defaults = self._seed_defaults()
            if not self._path.exists():
                self._data = defaults
                self._write_atomic(self._data)
                return copy.deepcopy(self._data)
            try:
                loaded = json.loads(self._path.read_text(encoding="utf-8"))
                if not isinstance(loaded, dict):
                    raise ValueError("La configuration JSON doit être un objet.")
                merged = _deep_merge(defaults, loaded)
                merged["supported_extensions"] = normalize_extensions(merged.get("supported_extensions", []))
                # Hard rule: never silently enable recursive symlink traversal unless explicitly set.
                merged["follow_symlinks"] = bool(merged.get("follow_symlinks", False))
                merged["appearance"] = clean_appearance(merged.get("appearance"))
                merged["general"] = _clean_general(merged.get("general"))
                self._data = merged
            except (OSError, json.JSONDecodeError, ValueError) as exc:
                logger.error("Erreur lecture configuration %s : %s. Utilisation des valeurs par défaut.", self._path, exc)
                self._data = defaults
            return copy.deepcopy(self._data)

    def _write_atomic(self, payload: dict[str, Any]) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(prefix=".config-", suffix=".tmp", dir=str(self._path.parent))
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as tmp_file:
                json.dump(payload, tmp_file, indent=2, ensure_ascii=False)
                tmp_file.write("\n")
                tmp_file.flush()
                os.fsync(tmp_file.fileno())
            os.replace(tmp_name, self._path)
        except Exception:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
            raise

    def get_all(self) -> dict[str, Any]:
        with self._lock:
            return copy.deepcopy(self._data)

    def get(self, key: str, default: Any = None) -> Any:
        with self._lock:
            return copy.deepcopy(self._data.get(key, default))

    def update(self, patch: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            merged = _deep_merge(self._data, patch)
            if "supported_extensions" in merged:
                merged["supported_extensions"] = normalize_extensions(merged["supported_extensions"])
            if "watcher" in merged:
                w = merged["watcher"]
                w["debounce_seconds"] = max(0.1, min(float(w.get("debounce_seconds", 1.0)), 30.0))
                w["resync_interval_seconds"] = max(0, int(w.get("resync_interval_seconds", 300)))
                w["disconnect_check_interval_seconds"] = max(
                    2, int(w.get("disconnect_check_interval_seconds", 10))
                )
            if "player" in merged:
                p = merged["player"]
                p["volume"] = max(0, min(int(p.get("volume", 80)), 100))
                if p.get("repeat_mode") not in {"off", "one", "all"}:
                    p["repeat_mode"] = "off"
                if p.get("normalization") not in {"off", "track", "album"}:
                    p["normalization"] = "off"
                p["crossfade_seconds"] = _bounded(p.get("crossfade_seconds"), 1.0, 12.0, 4.0)
                p["preamp_db"] = _bounded(p.get("preamp_db"), -12.0, 12.0, 0.0)
                for key, fallback in (("gapless", True), ("crossfade_enabled", False), ("prevent_clipping", True), ("eq_enabled", False)):
                    p[key] = p[key] if isinstance(p.get(key), bool) else fallback
                p["eq_bands"] = list(clean_bands(p.get("eq_bands")) or FLAT)
                p["eq_profiles"] = clean_profiles(p.get("eq_profiles"))
                p["eq_profile"] = str(p.get("eq_profile") or "custom")[:80]
            merged["appearance"] = clean_appearance(merged.get("appearance"))
            merged["general"] = _clean_general(merged.get("general"))
            # Strip wildcard CORS origins if someone tries to inject "*".
            if "server" in merged and isinstance(merged["server"].get("allowed_origins"), list):
                merged["server"]["allowed_origins"] = [
                    o for o in merged["server"]["allowed_origins"] if isinstance(o, str) and o.strip() and o.strip() != "*"
                ]
            self._data = merged
            self._write_atomic(self._data)
            return copy.deepcopy(self._data)

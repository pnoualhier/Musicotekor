"""Display preferences. Stored with the configuration: the desktop window keeps no browser storage."""

from __future__ import annotations

from typing import Any

CHOICES: dict[str, tuple[str, ...]] = {
    "accent": ("teal", "blue", "violet"),
    "text_size": ("normal", "large", "xlarge"),
    "density": ("normal", "compact"),
    "thumbnails": ("small", "normal", "large"),
}
LANGUAGES = ("fr", "en", "system")
THEMES = ("dark", "light", "system")
COLUMNS = ("artist", "album", "genre", "year", "rating", "play_count", "duration_seconds", "file_format")
DEFAULT_APPEARANCE: dict[str, Any] = {
    "theme": None,  # never chosen: the interface keeps its own default, or the choice made before version 1.1
    "accent": "teal",
    "text_size": "normal",
    "density": "normal",
    "thumbnails": "normal",
    "covers_in_lists": False,
    "columns": ["artist", "album", "genre", "rating", "duration_seconds", "file_format"],
}


def clean_language(raw: Any) -> str:
    return raw if raw in LANGUAGES else "fr"


def clean_appearance(raw: Any) -> dict[str, Any]:
    """Known preferences with valid values only; anything else falls back to the default."""
    given = raw if isinstance(raw, dict) else {}
    out = {**DEFAULT_APPEARANCE, "columns": list(DEFAULT_APPEARANCE["columns"])}
    if given.get("theme") in THEMES:
        out["theme"] = given["theme"]
    for key, allowed in CHOICES.items():
        if given.get(key) in allowed:
            out[key] = given[key]
    if isinstance(given.get("covers_in_lists"), bool):
        out["covers_in_lists"] = given["covers_in_lists"]
    if isinstance(given.get("columns"), list):
        out["columns"] = [name for name in COLUMNS if name in given["columns"]]
    return out

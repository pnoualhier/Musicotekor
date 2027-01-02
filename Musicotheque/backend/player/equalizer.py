"""Ten-band equalizer: bands, built-in profiles, validation. The engines apply it, nothing here plays sound."""

from __future__ import annotations

import math
from typing import Any

BANDS_HZ: tuple[float, ...] = (31.25, 62.5, 125.0, 250.0, 500.0, 1000.0, 2000.0, 4000.0, 8000.0, 16000.0)
GAIN_LIMIT_DB = 12.0
MAX_COMPENSATION_DB = 8.0  # libVLC cannot preamplify more, once its own 12 dB loss is made up for
MAX_PROFILES = 50
MAX_NAME_LENGTH = 60
FLAT: tuple[float, ...] = (0.0,) * len(BANDS_HZ)

Bands = tuple[float, ...]

# id -> (name, gains in dB). Starting points only: every user profile is stored separately.
PRESETS: dict[str, tuple[str, Bands]] = {
    "flat": ("Neutre", FLAT),
    "bass": ("Basses renforcées", (6.0, 5.5, 4.5, 2.5, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)),
    "treble": ("Aigus renforcés", (0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 1.5, 3.5, 5.0, 6.0)),
    "voice": ("Voix", (-4.0, -3.0, -1.5, 0.0, 2.0, 3.5, 3.5, 2.0, 0.0, -1.5)),
    "classical": ("Classique", (0.0, 0.0, 0.0, 0.0, 0.0, 0.0, -1.0, -1.0, 1.5, 2.5)),
    "jazz": ("Jazz", (2.5, 2.0, 1.0, 1.5, -1.0, -1.0, 0.0, 1.0, 2.0, 2.5)),
    "rock": ("Rock", (4.0, 3.0, 2.0, 0.0, -1.0, -0.5, 1.0, 2.5, 3.5, 3.5)),
    "pop": ("Pop", (-1.0, 0.0, 1.5, 2.5, 3.0, 2.5, 1.0, 0.0, -0.5, -1.0)),
}


def clean_bands(value: Any) -> Bands | None:
    """Ten finite gains within the limits, or None when the value is not usable."""
    if not isinstance(value, (list, tuple)) or len(value) != len(BANDS_HZ):
        return None
    gains: list[float] = []
    for item in value:
        if isinstance(item, bool) or not isinstance(item, (int, float)) or not math.isfinite(item):
            return None
        gains.append(round(max(-GAIN_LIMIT_DB, min(GAIN_LIMIT_DB, float(item))), 1))
    return tuple(gains)


def clean_profiles(value: Any) -> list[dict[str, Any]]:
    """User profiles read from the configuration file; unusable entries are ignored."""
    result: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in value if isinstance(value, list) else []:
        name = " ".join(str(item.get("name") or "").split())[:MAX_NAME_LENGTH] if isinstance(item, dict) else ""
        bands = clean_bands(item.get("bands")) if name else None
        if bands is None or name.casefold() in seen:
            continue
        seen.add(name.casefold())
        result.append({"name": name, "bands": list(bands)})
    return result[:MAX_PROFILES]


def compensation_db(bands: Bands) -> float:
    """Level correction keeping the overall loudness close to the original (mean power of the bands)."""
    level = -10 * math.log10(sum(10 ** (g / 10) for g in bands) / len(bands))
    return round(min(level, MAX_COMPENSATION_DB), 2) + 0.0


def active_bands(settings: dict[str, Any]) -> Bands | None:
    """Gains to apply, or None: off, or flat (the sound must then be strictly untouched)."""
    bands = clean_bands(settings.get("eq_bands")) if settings.get("eq_enabled") is True else None
    return bands if bands and any(bands) else None


def mpv_filter(bands: Bands) -> str:
    """Peaking filters: no internal delay, so that mpv keeps chaining tracks without a gap."""
    peaks = ",".join(f"equalizer=f={f:g}:t=o:w=1:g={g:g}" for f, g in zip(BANDS_HZ, bands) if g)
    return f"lavfi=[volume={compensation_db(bands):.2f}dB,{peaks}]"


def ffplay_filter(bands: Bands) -> str:
    """FFplay accepts ``equalizer`` but it has no effect there (measured); ``firequalizer`` works.

    Its internal delay would put 0.2 s of silence between two tracks with mpv (measured), which
    does not matter here: FFplay does not chain tracks.
    """
    level = compensation_db(bands)
    entries = ";".join(f"entry({f:g},{g + level:.2f})" for f, g in zip(BANDS_HZ, bands))
    # A longer impulse response is needed for the lowest band (31 Hz).
    return f"firequalizer=gain='cubic_interpolate(f)':gain_entry='{entries}':delay=0.1"

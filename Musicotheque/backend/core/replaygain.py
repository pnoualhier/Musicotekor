"""ReplayGain: read-only tag reading, and the gain decision used by the player.

Tags are only read. The values are remembered in SQLite (table ``track_replaygain``), keyed by
the file's size and modification time, and read again when the file changes.
"""

from __future__ import annotations

import math
import os
import re
from dataclasses import asdict, dataclass
from typing import Any

from mutagen import File as MutagenFile
from mutagen import MutagenError
from sqlalchemy import select

from ..database.database import DatabaseManager
from ..database.models import FileAvailability, Track, TrackReplayGain
from ..utils.logger import get_logger

logger = get_logger("core.replaygain")

MODES = ("off", "track", "album")
MIN_GAIN_DB, MAX_GAIN_DB = -24.0, 12.0
MAX_PREAMP_DB = 12.0
ALBUM_GAIN_TOLERANCE_DB = 0.1
# Opus R128 tags target -23 LUFS, ReplayGain 2 targets -18 LUFS.
R128_TO_REPLAYGAIN_DB = 5.0
_NUMBER_RE = re.compile(r"^\s*([+-]?\d+(?:[.,]\d+)?)\s*(?:dB)?\s*$", re.IGNORECASE)
_FIELDS = ("track_gain_db", "track_peak", "album_gain_db", "album_peak")


@dataclass(slots=True)
class ReplayGain:
    track_gain_db: float | None = None
    track_peak: float | None = None
    album_gain_db: float | None = None
    album_peak: float | None = None

    @property
    def empty(self) -> bool:
        return all(getattr(self, name) is None for name in _FIELDS)


def _number(raw: Any) -> float | None:
    if isinstance(raw, (list, tuple)):
        raw = raw[0] if raw else None
    if hasattr(raw, "text"):
        raw = raw.text[0] if raw.text else None
    if hasattr(raw, "value") and not isinstance(raw, (bytes, str)):
        raw = raw.value
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8", errors="replace")
    match = _NUMBER_RE.match(str(raw)) if raw is not None else None
    return float(match.group(1).replace(",", ".")) if match else None


def _gain(raw: Any) -> float | None:
    value = _number(raw)
    return round(value, 2) if value is not None and abs(value) <= 51.0 else None


def _peak(raw: Any) -> float | None:
    value = _number(raw)
    return round(value, 6) if value is not None and 0.0 < value <= 16.0 else None


def read_replaygain(file_path: str) -> ReplayGain:
    """Read Track/Album gain and peak from any supported container. Never writes."""
    result = ReplayGain()
    flat: dict[str, Any] = {}
    try:
        with open(file_path, "rb") as fh:
            audio = MutagenFile(fh, easy=False)
            tags = getattr(audio, "tags", None)
            if tags:
                for key, value in tags.items():
                    flat.setdefault(str(key).lower().removeprefix("txxx:").removeprefix("----:com.apple.itunes:"), value)
            if file_path.lower().endswith(".mp3"):  # mp3gain writes an APEv2 tag beside ID3
                from mutagen.apev2 import APENoHeaderError, APEv2

                try:
                    fh.seek(0)
                    for key, value in APEv2(fh).items():
                        flat.setdefault(str(key).lower(), str(value))
                except APENoHeaderError:
                    pass
    except (MutagenError, OSError, EOFError, ValueError) as exc:
        logger.debug("ReplayGain illisible (%s) : %s", file_path, exc)
        return result

    result.track_gain_db = _gain(flat.get("replaygain_track_gain"))
    result.track_peak = _peak(flat.get("replaygain_track_peak"))
    result.album_gain_db = _gain(flat.get("replaygain_album_gain"))
    result.album_peak = _peak(flat.get("replaygain_album_peak"))
    for scope in ("track", "album"):
        if getattr(result, f"{scope}_gain_db") is not None:
            continue
        frame = flat.get(f"rva2:{scope}")
        if frame is not None and hasattr(frame, "gain"):
            setattr(result, f"{scope}_gain_db", _gain(f"{float(frame.gain):.4f}"))
            setattr(result, f"{scope}_peak", _peak(f"{float(frame.peak):.6f}"))
            continue
        r128 = _number(flat.get(f"r128_{scope}_gain"))  # Q7.8 fixed point
        if r128 is not None and abs(r128) <= 32768:
            setattr(result, f"{scope}_gain_db", _gain(f"{r128 / 256.0 + R128_TO_REPLAYGAIN_DB:.4f}"))
    return result


@dataclass(slots=True)
class GainDecision:
    """What the player applies to one track, and why (shown to the user)."""

    mode: str = "off"
    gain_db: float = 0.0
    applied: bool = False
    limited: bool = False
    reason: str = "off"


def decide_gain(
    mode: str, values: ReplayGain, *, preamp_db: float = 0.0, prevent_clipping: bool = True, album_coherent: bool = False
) -> GainDecision:
    """Pure decision: no usable information means no gain at all, never a guess."""
    if mode not in ("track", "album"):
        return GainDecision()
    if mode == "album" and not album_coherent:
        return GainDecision(mode=mode, reason="album_incoherent")
    gain = values.album_gain_db if mode == "album" else values.track_gain_db
    peak = values.album_peak if mode == "album" else values.track_peak
    if gain is None:
        return GainDecision(mode=mode, reason="no_tag")
    wanted = max(MIN_GAIN_DB, min(MAX_GAIN_DB, gain + preamp_db))
    final = wanted
    if prevent_clipping:
        # Without a known peak, amplifying could clip: only attenuation is then allowed.
        headroom = -20.0 * math.log10(peak) if peak else 0.0
        final = min(wanted, headroom)
    final = max(MIN_GAIN_DB, final)
    return GainDecision(
        mode=mode, gain_db=round(final, 2), applied=True, limited=final < wanted - 0.005, reason="applied"
    )


class ReplayGainService:
    """Cached ReplayGain values of library tracks and album coherence."""

    def __init__(self, db: DatabaseManager, is_authorized: Any) -> None:
        self._db = db
        self._is_authorized = is_authorized

    def _values_for(self, rows: list[tuple[int, str]]) -> dict[int, ReplayGain]:
        """Return values for (track id, path) pairs, reading only files never read or changed since."""
        results: dict[int, ReplayGain] = {}
        fresh: list[dict[str, Any]] = []
        with self._db.session() as session:
            cached = {
                r.track_id: r
                for r in session.execute(
                    select(TrackReplayGain).where(TrackReplayGain.track_id.in_([tid for tid, _ in rows]))
                ).scalars()
            }
        for track_id, path in rows:
            row = cached.get(track_id)
            try:
                st = os.stat(path)
            except OSError:
                st = None
            unchanged = st is not None and row is not None and (row.file_size, row.file_mtime) == (st.st_size, st.st_mtime)
            if row is not None and (st is None or unchanged):
                results[track_id] = ReplayGain(**{f: getattr(row, f) for f in _FIELDS})
                continue
            if st is None or not self._is_authorized(path):
                results[track_id] = ReplayGain()
                continue
            values = read_replaygain(path)
            results[track_id] = values
            fresh.append({"track_id": track_id, "file_size": st.st_size, "file_mtime": st.st_mtime, **asdict(values)})
        if fresh:
            with self._db.session(write=True) as session:
                for data in fresh:
                    if session.get(Track, data["track_id"]) is not None:
                        session.merge(TrackReplayGain(**data))
        return results

    def for_track(self, track_id: int) -> ReplayGain | None:
        with self._db.session() as session:
            path = session.execute(select(Track.file_path).where(Track.id == track_id)).scalar_one_or_none()
        return None if path is None else self._values_for([(track_id, path)])[track_id]

    def for_album(self, album_id: int) -> dict[str, Any]:
        """Album summary. Coherent: every present track carries the same album gain."""
        with self._db.session() as session:
            rows = [
                (int(r[0]), str(r[1]))
                for r in session.execute(
                    select(Track.id, Track.file_path).where(
                        Track.album_id == album_id, Track.availability == FileAvailability.PRESENT.value
                    )
                )
            ]
        values = list(self._values_for(rows).values())
        gains = [v.album_gain_db for v in values if v.album_gain_db is not None]
        coherent = bool(rows) and len(gains) == len(rows) and max(gains) - min(gains) <= ALBUM_GAIN_TOLERANCE_DB
        peaks = [v.album_peak for v in values if v.album_peak is not None]
        return {
            "album_id": album_id,
            "coherent": coherent,
            "album_gain_db": gains[0] if coherent else None,
            "album_peak": max(peaks) if coherent and len(peaks) == len(rows) else None,
            "tracks": len(rows),
            "tracks_with_track_gain": sum(1 for v in values if v.track_gain_db is not None),
            "tracks_with_album_gain": len(gains),
        }

    def decide(self, track: dict[str, Any], settings: dict[str, Any]) -> GainDecision:
        mode = str(settings.get("normalization", "off"))
        if mode not in ("track", "album"):
            return GainDecision()
        values = self._values_for([(int(track["id"]), str(track["file_path"]))])[int(track["id"])]
        coherent = False
        if mode == "album" and track.get("album_id") and values.album_gain_db is not None:
            album = self.for_album(int(track["album_id"]))
            coherent = album["coherent"]
            if coherent:
                values = ReplayGain(values.track_gain_db, values.track_peak, album["album_gain_db"], album["album_peak"])
        return decide_gain(
            mode,
            values,
            preamp_db=float(settings.get("preamp_db", 0.0)),
            prevent_clipping=bool(settings.get("prevent_clipping", True)),
            album_coherent=coherent,
        )

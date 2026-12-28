"""Read-only audio metadata extraction powered by Mutagen."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from mutagen import File as MutagenFile
from mutagen import MutagenError

from ..utils.logger import get_logger

logger = get_logger("core.metadata")

YEAR_RE = re.compile(r"(\d{4})")
NUMBER_RE = re.compile(r"^\s*(\d+)")

SUPPORTED_EXTENSIONS_DEFAULT = (
    ".mp3",
    ".flac",
    ".ogg",
    ".oga",
    ".wav",
    ".m4a",
    ".aac",
    ".opus",
    ".wma",
)


@dataclass(slots=True)
class TrackMetadata:
    """Extracted metadata for a single audio file."""

    file_path: str
    filename: str
    file_format: str
    file_size: int
    file_mtime: float
    title: str
    artist: str | None = None
    album: str | None = None
    album_artist: str | None = None
    genre: str | None = None
    year: int | None = None
    track_number: int | None = None
    disc_number: int | None = None
    duration_seconds: float | None = None
    bitrate_kbps: int | None = None
    sample_rate_hz: int | None = None
    channels: int | None = None
    metadata_error: str | None = None


def _clean_text(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, (list, tuple)):
        if not value:
            return None
        value = value[0]
    if hasattr(value, "text"):
        # ID3 text frame
        text_val = getattr(value, "text", None)
        if isinstance(text_val, list):
            value = text_val[0] if text_val else None
        else:
            value = text_val
    if value is None:
        return None
    if isinstance(value, bytes):
        try:
            value = value.decode("utf-8", errors="replace")
        except Exception:
            return None
    text = str(value).strip().replace("\x00", "")
    return text or None


def _extract_first(tags: Any, keys: tuple[str, ...]) -> str | None:
    if not tags:
        return None
    # Build lowercase map for case-insensitive Vorbis/APE/ASF lookups without mutating tags.
    try:
        tag_items = list(tags.items())
    except Exception:
        tag_items = []
    lower_map: dict[str, Any] = {}
    for k, v in tag_items:
        lower_key = str(k).lower()
        if lower_key not in lower_map:
            lower_map[lower_key] = v

    for key in keys:
        try:
            if key in tags:
                cleaned = _clean_text(tags.get(key))
                if cleaned:
                    return cleaned
        except (ValueError, KeyError, TypeError):
            pass
        cleaned = _clean_text(lower_map.get(key.lower()))
        if cleaned:
            return cleaned
    return None


def _parse_int_prefix(raw: Any) -> int | None:
    if raw is None:
        return None
    if isinstance(raw, (list, tuple)):
        if not raw:
            return None
        raw = raw[0]
    if isinstance(raw, tuple) and len(raw) >= 1:
        raw = raw[0]
    if isinstance(raw, int):
        return raw if raw >= 0 else None
    text = _clean_text(raw)
    if not text:
        return None
    match = NUMBER_RE.match(text)
    if not match:
        return None
    try:
        return int(match.group(1))
    except ValueError:
        return None


def _parse_year(raw: str | None) -> int | None:
    if not raw:
        return None
    match = YEAR_RE.search(raw)
    if not match:
        return None
    try:
        year = int(match.group(1))
        if 1000 <= year <= 2999:
            return year
    except ValueError:
        pass
    return None


def _parse_mp4_tuple(tags: Any, key: str) -> int | None:
    try:
        val = tags.get(key)
        if not val:
            return None
        first = val[0]
        if isinstance(first, tuple) and first:
            num = int(first[0])
            return num if num > 0 else None
        return _parse_int_prefix(first)
    except Exception:
        return None


def _normalize_format(path: Path, audio: Any | None) -> str:
    ext = path.suffix.lower().lstrip(".")
    if ext:
        return ext
    if audio is not None and audio.mime:
        return str(audio.mime[0]).split("/")[-1].lower()
    return "unknown"


def extract_metadata(file_path: str | os.PathLike[str], stat_result: os.stat_result | None = None) -> TrackMetadata:
    """Extract read-only tags and technical audio attributes from a file.

    Never writes to or modifies the source file.
    """
    resolved = Path(os.path.realpath(str(file_path)))
    st = stat_result if stat_result is not None else os.stat(resolved)

    fallback_title = resolved.stem.replace("_", " ").strip() or resolved.name
    meta = TrackMetadata(
        file_path=str(resolved),
        filename=resolved.name,
        file_format=resolved.suffix.lower().lstrip(".") or "unknown",
        file_size=int(st.st_size),
        file_mtime=float(st.st_mtime),
        title=fallback_title,
    )

    try:
        # Open explicitly in read-only mode to guarantee zero modification of source files.
        with open(resolved, "rb") as fileobj:
            audio = MutagenFile(fileobj, easy=False)
    except PermissionError as exc:
        meta.metadata_error = f"Permission refusée : {exc}"
        return meta
    except (MutagenError, OSError, EOFError, ValueError) as exc:
        meta.metadata_error = f"Lecture métadonnées impossible : {exc}"
        return meta

    if audio is None:
        meta.metadata_error = "Format audio non reconnu par Mutagen"
        return meta

    meta.file_format = _normalize_format(resolved, audio)

    # Technical stream properties
    info = getattr(audio, "info", None)
    if info is not None:
        length = getattr(info, "length", None)
        if length is not None:
            try:
                val = float(length)
                if val >= 0:
                    meta.duration_seconds = round(val, 3)
            except (TypeError, ValueError):
                pass

        bitrate = getattr(info, "bitrate", None)
        if bitrate:
            try:
                # Mutagen returns bps across formats.
                meta.bitrate_kbps = int(round(float(bitrate) / 1000.0))
            except (TypeError, ValueError):
                pass

        sample_rate = getattr(info, "sample_rate", None)
        if sample_rate:
            try:
                meta.sample_rate_hz = int(sample_rate)
            except (TypeError, ValueError):
                pass

        channels = getattr(info, "channels", None)
        if channels:
            try:
                meta.channels = int(channels)
            except (TypeError, ValueError):
                pass

    tags = getattr(audio, "tags", None)
    if not tags:
        return meta

    # Title
    title = _extract_first(tags, ("TIT2", "title", "\xa9nam", "Title"))
    if title:
        meta.title = title

    # Artist
    meta.artist = _extract_first(tags, ("TPE1", "artist", "\xa9ART", "Author", "WM/Artist"))

    # Album
    meta.album = _extract_first(tags, ("TALB", "album", "\xa9alb", "WM/AlbumTitle"))

    # Album Artist
    meta.album_artist = _extract_first(
        tags,
        ("TPE2", "albumartist", "album artist", "aART", "WM/AlbumArtist"),
    )

    # Genre
    meta.genre = _extract_first(tags, ("TCON", "genre", "\xa9gen", "WM/Genre"))

    # Year / Date
    raw_year = _extract_first(
        tags,
        ("TDRC", "TYER", "TDOR", "date", "year", "\xa9day", "WM/Year"),
    )
    meta.year = _parse_year(raw_year)

    # Track number (supports ID3 TRCK, Vorbis tracknumber, MP4 trkn, ASF WM/TrackNumber)
    mp4_track = _parse_mp4_tuple(tags, "trkn")
    if mp4_track is not None:
        meta.track_number = mp4_track
    else:
        meta.track_number = _parse_int_prefix(
            _extract_first(tags, ("TRCK", "tracknumber", "track", "WM/TrackNumber"))
        )

    # Disc number (supports ID3 TPOS, Vorbis discnumber, MP4 disk, ASF WM/PartOfSet)
    mp4_disc = _parse_mp4_tuple(tags, "disk")
    if mp4_disc is not None:
        meta.disc_number = mp4_disc
    else:
        meta.disc_number = _parse_int_prefix(
            _extract_first(tags, ("TPOS", "discnumber", "disc", "WM/PartOfSet"))
        )

    return meta


def extract_embedded_cover(file_path: str | os.PathLike[str]) -> tuple[bytes, str] | None:
    """Extract embedded cover art strictly read-only from a local audio file.

    Returns (image_bytes, mime_type) or None if no embedded image is present.
    """
    import base64

    resolved = Path(os.path.realpath(str(file_path)))
    if not resolved.is_file():
        return None
    try:
        with open(resolved, "rb") as fileobj:
            audio = MutagenFile(fileobj, easy=False)
    except Exception:
        return None
    if audio is None:
        return None

    # FLAC embedded pictures
    pictures = getattr(audio, "pictures", None)
    if pictures:
        pic = pictures[0]
        if getattr(pic, "data", None):
            mime = getattr(pic, "mime", None) or "image/jpeg"
            return bytes(pic.data), str(mime)

    tags = getattr(audio, "tags", None)
    if not tags:
        return None

    # ID3 APIC frames (MP3, WAV, AIFF)
    try:
        for key, value in tags.items():
            if str(key).startswith("APIC") and getattr(value, "data", None):
                mime = getattr(value, "mime", None) or "image/jpeg"
                return bytes(value.data), str(mime)
    except Exception:
        pass

    # MP4 / M4A covr atom
    try:
        covr = tags.get("covr")
        if covr:
            item = covr[0]
            data = bytes(item)
            imageformat = getattr(item, "imageformat", None)
            mime = "image/png" if str(imageformat).endswith("PNG") else "image/jpeg"
            if data:
                return data, mime
    except Exception:
        pass

    # OGG / Opus Vorbis METADATA_BLOCK_PICTURE
    try:
        from mutagen.flac import Picture

        for key, val in tags.items():
            if str(key).lower() == "metadata_block_picture" and val:
                raw_b64 = val[0] if isinstance(val, (list, tuple)) else val
                pic = Picture(base64.b64decode(raw_b64))
                if pic.data:
                    return bytes(pic.data), str(pic.mime or "image/jpeg")
    except Exception:
        pass

    return None


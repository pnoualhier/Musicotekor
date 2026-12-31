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
    track_total: int | None = None
    disc_number: int | None = None
    composer: str | None = None
    author: str | None = None
    comment: str | None = None
    musicbrainz_track_id: str | None = None
    musicbrainz_album_id: str | None = None
    musicbrainz_artist_id: str | None = None
    isrc: str | None = None
    has_cover: bool = False
    cover_source: str | None = None
    duration_seconds: float | None = None
    bitrate_kbps: int | None = None
    sample_rate_hz: int | None = None
    channels: int | None = None
    metadata_error: str | None = None


FOLDER_COVER_NAMES = ("cover", "folder", "front", "album")
FOLDER_COVER_EXTS = (".jpg", ".jpeg", ".png", ".webp")
MAX_FOLDER_COVER_BYTES = 12 * 1024 * 1024  # 12 MiB safety cap

WRITABLE_TAG_FIELDS = (
    "title",
    "artist",
    "album",
    "album_artist",
    "genre",
    "year",
    "track_number",
    "disc_number",
    "composer",
    "author",
    "comment",
)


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


def _parse_int_pair(raw: str | None) -> tuple[int | None, int | None]:
    """Parse values like '3/12' into (3, 12)."""
    if not raw:
        return None, None
    parts = str(raw).split("/", 1)
    first = _parse_int_prefix(parts[0])
    total = _parse_int_prefix(parts[1]) if len(parts) > 1 else None
    return first, total if (total is not None and total > 0) else None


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


def _parse_mp4_tuple(tags: Any, key: str) -> tuple[int | None, int | None]:
    try:
        val = tags.get(key)
        if not val:
            return None, None
        first = val[0]
        if isinstance(first, tuple) and first:
            num = int(first[0]) if first[0] else None
            total = int(first[1]) if len(first) > 1 and first[1] else None
            return (num if num and num > 0 else None), (total if total and total > 0 else None)
        return _parse_int_prefix(first), None
    except Exception:
        return None, None


def _normalize_format(path: Path, audio: Any | None) -> str:
    ext = path.suffix.lower().lstrip(".")
    if ext:
        return ext
    if audio is not None and audio.mime:
        return str(audio.mime[0]).split("/")[-1].lower()
    return "unknown"


def _detect_embedded_cover(audio: Any) -> bool:
    """Quickly detect whether Mutagen audio object contains embedded cover art."""
    if getattr(audio, "pictures", None):
        return True
    tags = getattr(audio, "tags", None)
    if not tags:
        return False
    try:
        for key in tags.keys():
            lk = str(key).lower()
            if str(key).startswith("APIC") or lk in ("covr", "metadata_block_picture"):
                return True
    except Exception:
        return False
    return False


def find_folder_cover(file_path: str | os.PathLike[str]) -> tuple[Path, str] | None:
    """Locate an authentic cover image adjacent to an audio file (cover/folder/front/album)."""
    resolved = Path(os.path.realpath(str(file_path)))
    parent = resolved.parent
    if not parent.is_dir():
        return None

    mime_map = {
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".png": "image/png",
        ".webp": "image/webp",
    }
    try:
        entries = list(os.scandir(parent))
    except OSError:
        return None

    by_lower: dict[str, Path] = {}
    for entry in entries:
        try:
            if not entry.is_file(follow_symlinks=False):
                continue
            by_lower[entry.name.lower()] = Path(entry.path)
        except OSError:
            continue

    for base_name in FOLDER_COVER_NAMES:
        for ext in FOLDER_COVER_EXTS:
            candidate = by_lower.get(f"{base_name}{ext}")
            if candidate is None:
                continue
            try:
                size = candidate.stat().st_size
                if 0 < size <= MAX_FOLDER_COVER_BYTES:
                    return candidate, mime_map[ext]
            except OSError:
                continue
    return None


def _extract_id3_ufid_or_txxx(tags: Any, desc_keys: tuple[str, ...]) -> str | None:
    lower_targets = {d.lower() for d in desc_keys}
    try:
        for key, value in tags.items():
            key_str = str(key)
            if key_str.startswith("TXXX:"):
                desc = key_str[5:].strip().lower()
                if desc in lower_targets:
                    return _clean_text(value)
    except Exception:
        return None
    return None


def _extract_id3_comment(tags: Any) -> str | None:
    try:
        for key, value in tags.items():
            if str(key).startswith("COMM"):
                cleaned = _clean_text(value)
                if cleaned:
                    return cleaned
    except Exception:
        return None
    return None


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

    # Detect cover availability strictly read-only.
    if _detect_embedded_cover(audio):
        meta.has_cover = True
        meta.cover_source = "embedded"
    elif find_folder_cover(resolved) is not None:
        meta.has_cover = True
        meta.cover_source = "folder"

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

    # Track number & total (supports ID3 TRCK '3/12', Vorbis tracknumber/tracktotal, MP4 trkn, ASF)
    mp4_track, mp4_total = _parse_mp4_tuple(tags, "trkn")
    if mp4_track is not None:
        meta.track_number = mp4_track
        meta.track_total = mp4_total
    else:
        tr_num, tr_tot = _parse_int_pair(
            _extract_first(tags, ("TRCK", "tracknumber", "track", "WM/TrackNumber"))
        )
        meta.track_number = tr_num
        if tr_tot is not None:
            meta.track_total = tr_tot
        else:
            meta.track_total = _parse_int_prefix(
                _extract_first(tags, ("tracktotal", "totaltracks"))
            )

    # Disc number (supports ID3 TPOS, Vorbis discnumber, MP4 disk, ASF WM/PartOfSet)
    mp4_disc, _ = _parse_mp4_tuple(tags, "disk")
    if mp4_disc is not None:
        meta.disc_number = mp4_disc
    else:
        meta.disc_number = _parse_int_prefix(
            _extract_first(tags, ("TPOS", "discnumber", "disc", "WM/PartOfSet"))
        )

    # Extended editorial/technical tags (strictly local file tags, distinct from Culture catalog).
    meta.composer = _extract_first(tags, ("TCOM", "composer", "\xa9wrt", "WM/Composer"))
    meta.author = _extract_first(tags, ("TEXT", "lyricist", "author", "writer", "WM/Writer"))
    meta.comment = _extract_first(tags, ("comment", "description", "\xa9cmt")) or _extract_id3_comment(tags)
    meta.isrc = _extract_first(
        tags,
        ("TSRC", "isrc", "WM/ISRC", "----:com.apple.iTunes:ISRC"),
    ) or _extract_id3_ufid_or_txxx(tags, ("isrc",))
    if meta.isrc:
        meta.isrc = meta.isrc.strip().upper()[:32]

    meta.musicbrainz_track_id = (
        _extract_first(
            tags,
            (
                "musicbrainz_trackid",
                "musicbrainz_recordingid",
                "----:com.apple.iTunes:MusicBrainz Track Id",
            ),
        )
        or _extract_id3_ufid_or_txxx(tags, ("musicbrainz track id", "musicbrainz_trackid"))
    )
    meta.musicbrainz_album_id = (
        _extract_first(
            tags,
            (
                "musicbrainz_albumid",
                "----:com.apple.iTunes:MusicBrainz Album Id",
            ),
        )
        or _extract_id3_ufid_or_txxx(tags, ("musicbrainz album id", "musicbrainz_albumid"))
    )
    meta.musicbrainz_artist_id = (
        _extract_first(
            tags,
            (
                "musicbrainz_artistid",
                "----:com.apple.iTunes:MusicBrainz Artist Id",
            ),
        )
        or _extract_id3_ufid_or_txxx(tags, ("musicbrainz artist id", "musicbrainz_artistid"))
    )

    # Normalize UUID lengths to prevent oversized DB fields.
    if meta.musicbrainz_track_id:
        meta.musicbrainz_track_id = meta.musicbrainz_track_id.strip()[:64]
    if meta.musicbrainz_album_id:
        meta.musicbrainz_album_id = meta.musicbrainz_album_id.strip()[:64]
    if meta.musicbrainz_artist_id:
        meta.musicbrainz_artist_id = meta.musicbrainz_artist_id.strip()[:64]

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


class TagWriteError(RuntimeError):
    """Raised when tags could not be written to disk (I/O or Mutagen failure)."""


def _with_existing_total(new_value: Any, existing: Any) -> str:
    """Keep an existing "n/total" total when the user only changes the number."""
    new_text = str(new_value).strip()
    if "/" in new_text:
        return new_text
    old_text = str(existing[0] if isinstance(existing, (list, tuple)) and existing else existing or "").strip()
    if "/" in old_text:
        total = old_text.split("/", 1)[1].strip()
        if total:
            return f"{new_text}/{total}"
    return new_text


def write_track_tags(
    file_path: str | os.PathLike[str],
    patch: dict[str, Any],
    *,
    confirm_write: bool = False,
) -> list[str]:
    """Explicit opt-in tag writer. NEVER invoked during scan or indexing.

    Raises ValueError unless confirm_write is strictly True.
    Returns the list of field names actually written.
    """
    if confirm_write is not True:
        raise ValueError("Confirmation explicite requise avant de modifier les tags d'un fichier audio.")

    resolved = Path(os.path.realpath(str(file_path)))
    if not resolved.is_file():
        raise FileNotFoundError("Fichier audio introuvable sur le disque.")

    filtered = {k: v for k, v in patch.items() if k in WRITABLE_TAG_FIELDS}
    if not filtered:
        raise ValueError("Aucun tag modifiable fourni.")

    if not os.access(resolved, os.W_OK):
        raise PermissionError(
            "Fichier protégé en écriture : les tags n'ont pas été modifiés "
            "(vérifiez les droits du fichier ou un montage en lecture seule)."
        )

    try:
        audio = MutagenFile(str(resolved), easy=False)
    except MutagenError as exc:
        raise ValueError(f"Fichier audio illisible : {exc}") from exc
    if audio is None:
        raise ValueError("Format audio non reconnu ou non modifiable.")

    if getattr(audio, "tags", None) is None:
        try:
            audio.add_tags()
        except Exception as exc:
            raise ValueError(f"Impossible d'initialiser les tags pour ce fichier : {exc}") from exc

    tags = audio.tags
    ext = resolved.suffix.lower()
    written: list[str] = []

    if ext in (".mp3", ".wav", ".aiff", ".aif"):
        from mutagen.id3 import COMM, TALB, TCOM, TCON, TDRC, TEXT, TIT2, TPE1, TPE2, TPOS, TRCK

        frame_map = {
            "title": ("TIT2", TIT2),
            "artist": ("TPE1", TPE1),
            "album": ("TALB", TALB),
            "album_artist": ("TPE2", TPE2),
            "genre": ("TCON", TCON),
            "year": ("TDRC", TDRC),
            "track_number": ("TRCK", TRCK),
            "disc_number": ("TPOS", TPOS),
            "composer": ("TCOM", TCOM),
            "author": ("TEXT", TEXT),
        }
        for field, value in filtered.items():
            if field == "comment":
                tags.delall("COMM")
                if value not in (None, ""):
                    tags.add(COMM(encoding=3, lang="eng", desc="", text=[str(value).strip()]))
                written.append(field)
                continue
            frame_id, frame_cls = frame_map[field]
            text_value = str(value).strip() if value not in (None, "") else None
            if text_value is not None and field in ("track_number", "disc_number"):
                existing = tags.get(frame_id)
                text_value = _with_existing_total(text_value, existing.text if existing else None)
            tags.delall(frame_id)
            if text_value is not None:
                tags.add(frame_cls(encoding=3, text=[text_value]))
            written.append(field)

    elif ext in (".flac", ".ogg", ".oga", ".opus"):
        vorbis_map = {
            "title": "title",
            "artist": "artist",
            "album": "album",
            "album_artist": "albumartist",
            "genre": "genre",
            "year": "date",
            "track_number": "tracknumber",
            "disc_number": "discnumber",
            "composer": "composer",
            "author": "lyricist",
            "comment": "comment",
        }
        for field, value in filtered.items():
            key = vorbis_map[field]
            if value in (None, ""):
                if key in tags:
                    del tags[key]
            else:
                text_value = str(value).strip()
                if field in ("track_number", "disc_number"):
                    text_value = _with_existing_total(text_value, tags.get(key))
                tags[key] = [text_value]
            written.append(field)

    elif ext in (".m4a", ".mp4", ".aac"):
        mp4_text_map = {
            "title": "\xa9nam",
            "artist": "\xa9ART",
            "album": "\xa9alb",
            "album_artist": "aART",
            "genre": "\xa9gen",
            "year": "\xa9day",
            "composer": "\xa9wrt",
            "comment": "\xa9cmt",
            "author": "\xa9aut",
        }
        for field, value in filtered.items():
            if field == "track_number":
                if value in (None, ""):
                    tags.pop("trkn", None)
                else:
                    old = tags.get("trkn")
                    total = int(old[0][1]) if old and len(old[0]) > 1 and old[0][1] else 0
                    tags["trkn"] = [(int(value), total)]
                written.append(field)
            elif field == "disc_number":
                if value in (None, ""):
                    tags.pop("disk", None)
                else:
                    old = tags.get("disk")
                    total = int(old[0][1]) if old and len(old[0]) > 1 and old[0][1] else 0
                    tags["disk"] = [(int(value), total)]
                written.append(field)
            else:
                atom = mp4_text_map[field]
                if value in (None, ""):
                    tags.pop(atom, None)
                else:
                    tags[atom] = [str(value).strip()]
                written.append(field)
    else:
        raise ValueError(f"Écriture des tags non supportée pour le format '{ext}'.")

    try:
        audio.save()
    except MutagenError as exc:
        cause = exc.__cause__ or exc.__context__
        if isinstance(cause, PermissionError) or "Permission denied" in str(exc):
            raise PermissionError(
                "Fichier protégé en écriture : les tags n'ont pas été modifiés."
            ) from exc
        raise TagWriteError(f"Échec de l'écriture des tags : {exc}") from exc
    except OSError as exc:
        raise TagWriteError(f"Échec de l'écriture des tags : {exc}") from exc
    return written



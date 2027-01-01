"""Pure M3U / M3U8 reader and writer.

Playlist content is untrusted input: this module only turns bytes into text entries (and back).
It never opens, resolves nor executes anything a playlist refers to.
"""

from __future__ import annotations

import os
import re
import unicodedata
from dataclasses import dataclass, field
from urllib.parse import unquote, urlparse

from ..utils.textfile import BinaryContentError, decode_text

MAX_PLAYLIST_BYTES = 5 * 1024 * 1024
MAX_PLAYLIST_ENTRIES = 20_000
MAX_ENTRY_LENGTH = 4096
M3U_EXTENSIONS = (".m3u", ".m3u8")

_EXTINF_RE = re.compile(r"^#EXTINF:\s*(-?\d+(?:\.\d+)?)?((?:\s+[\w-]+=(?:\"[^\"]*\"|[^\s,]+))*)\s*,?(.*)$", re.IGNORECASE)
_WINDOWS_DRIVE_RE = re.compile(r"^[A-Za-z]:[\\/]")
_SCHEME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*://")


class PlaylistFormatError(ValueError):
    """The submitted content cannot be read as a music playlist."""


@dataclass(slots=True)
class M3uEntry:
    line: int
    raw: str
    path: str = ""
    duration: float | None = None
    artist: str | None = None
    title: str | None = None
    problem: str | None = None  # "remote" or "invalid": entry kept for the report, never matched


@dataclass(slots=True)
class M3uDocument:
    entries: list[M3uEntry] = field(default_factory=list)
    name: str | None = None
    encoding: str = "utf-8"
    warnings: list[str] = field(default_factory=list)


def decode_playlist(data: bytes) -> tuple[str, str, list[str]]:
    """Decode playlist bytes; old .m3u files are often in Windows-1252."""
    try:
        text, encoding = decode_text(data)
    except BinaryContentError as exc:
        raise PlaylistFormatError(f"{exc} Ce n'est pas une playlist M3U.") from exc
    warnings = [] if encoding != "windows-1252" else [
        "Le fichier n'est pas en UTF-8 : il a été lu en Windows-1252. Vérifiez les caractères accentués."
    ]
    return text, encoding, warnings


def _split_artist_title(label: str) -> tuple[str | None, str | None]:
    label = label.strip()
    if not label:
        return None, None
    artist, sep, title = label.partition(" - ")
    if sep and artist.strip() and title.strip():
        return artist.strip(), title.strip()
    return None, label


def normalize_entry_path(raw: str) -> tuple[str, str | None]:
    """Turn a playlist location into a POSIX-style path string; returns (path, problem)."""
    value = raw.strip()
    if "\x00" in value or len(value) > MAX_ENTRY_LENGTH:
        return "", "invalid"
    if _SCHEME_RE.match(value):
        if not value.lower().startswith("file://"):
            return value, "remote"
        try:
            parsed = urlparse(value)
        except ValueError:
            return "", "invalid"
        if parsed.netloc not in ("", "localhost"):
            return value, "remote"
        # '?' and '#' are legal in Linux file names and often left unescaped by other players.
        value = unquote(value[len("file://") + len(parsed.netloc):])
        if "\x00" in value:
            return "", "invalid"
        if re.match(r"^/[A-Za-z]:[\\/]", value):
            value = value[1:]
    if _WINDOWS_DRIVE_RE.match(value) or ("\\" in value and "/" not in value):
        value = value.replace("\\", "/")
    return (value, None) if value else ("", "invalid")


def parse_m3u(data: bytes) -> M3uDocument:
    """Parse playlist bytes, keeping entry order and every duplicate."""
    if len(data) > MAX_PLAYLIST_BYTES:
        raise PlaylistFormatError(f"Playlist trop volumineuse (maximum {MAX_PLAYLIST_BYTES // (1024 * 1024)} Mo).")
    text, encoding, warnings = decode_playlist(data)
    doc = M3uDocument(encoding=encoding, warnings=warnings)

    pending: tuple[float | None, str | None, str | None] = (None, None, None)
    for number, line in enumerate(re.split(r"\r\n|\r|\n", text), start=1):
        stripped = line.strip().lstrip("\ufeff")
        if not stripped:
            continue
        if stripped.startswith("#"):
            upper = stripped.upper()
            if upper.startswith("#EXT-X-"):
                raise PlaylistFormatError("Ce fichier décrit un flux de diffusion (HLS), pas une liste de morceaux.")
            if upper.startswith("#EXTINF:"):
                match = _EXTINF_RE.match(stripped)
                if match:
                    seconds = float(match.group(1)) if match.group(1) else None
                    artist, title = _split_artist_title(match.group(3) or "")
                    pending = (seconds if seconds and seconds > 0 else None, artist, title)
                else:
                    doc.warnings.append(f"Ligne {number} : information EXTINF illisible, ignorée.")
            elif upper.startswith("#PLAYLIST:"):
                doc.name = stripped[len("#PLAYLIST:"):].strip()[:256] or None
            continue  # every other '#' line is a comment

        if len(doc.entries) >= MAX_PLAYLIST_ENTRIES:
            raise PlaylistFormatError(f"Playlist trop longue (maximum {MAX_PLAYLIST_ENTRIES} morceaux).")
        path, problem = normalize_entry_path(stripped)
        duration, artist, title = pending
        pending = (None, None, None)
        doc.entries.append(
            M3uEntry(
                line=number, raw=stripped[:MAX_ENTRY_LENGTH], path=path,
                duration=duration, artist=artist, title=title, problem=problem,
            )
        )
    return doc


def path_key(path: str) -> str:
    """Comparison key: '.' and '..' resolved textually, Unicode composed (NFC vs NFD file names)."""
    return unicodedata.normalize("NFC", os.path.normpath(path))


def _one_line(value: str | None) -> str:
    return " ".join((value or "").split())


def render_m3u(
    name: str,
    tracks: list[dict],
    *,
    extension: str = ".m3u8",
    relative_to: str | None = None,
) -> tuple[bytes, list[dict]]:
    """Serialize tracks in order; returns (UTF-8 bytes, tracks that M3U cannot represent)."""
    lines = ["#EXTM3U"]
    if extension == ".m3u":
        lines.append("#EXTENC:UTF-8")
    if _one_line(name):
        lines.append(f"#PLAYLIST:{_one_line(name)}")
    skipped: list[dict] = []
    for track in tracks:
        path = str(track.get("file_path") or "")
        if relative_to and path:
            path = os.path.relpath(path, relative_to)
            if path.startswith("#"):
                path = f"./{path}"
        try:
            path.encode("utf-8")
        except UnicodeEncodeError:
            path = ""
        # One entry is one line: a file name holding a line break would inject other entries.
        if not path or path != path.strip() or any(c in path for c in "\r\n"):
            skipped.append(track)
            continue
        duration = track.get("duration_seconds")
        seconds = int(round(float(duration))) if duration else -1
        artist, title = _one_line(track.get("artist")), _one_line(track.get("title"))
        lines.append(f"#EXTINF:{seconds},{f'{artist} - {title}' if artist else title}")
        lines.append(path)
    return ("\n".join(lines) + "\n").encode("utf-8", errors="replace"), skipped

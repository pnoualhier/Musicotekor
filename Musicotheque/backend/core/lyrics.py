"""Local lyrics: .lrc and .txt files beside the audio file, and lyrics tags. Strictly read-only."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from typing import Any, Callable

from mutagen import File as MutagenFile
from mutagen import MutagenError

from ..utils.logger import get_logger
from ..utils.textfile import BinaryContentError, decode_text

logger = get_logger("core.lyrics")

MAX_LYRICS_BYTES = 1024 * 1024
MAX_LINES = 10_000
_STAMP_RE = re.compile(r"\[(\d{1,3}):(\d{1,2})(?:[.:](\d{1,3}))?\]")
_STAMP_LIKE_RE = re.compile(r"^\[[\d\s:.,-]+\]")
_META_RE = re.compile(r"^\[([A-Za-z#][\w-]*):(.*)\]\s*$")
_WORD_STAMP_RE = re.compile(r"<\d{1,3}:\d{1,2}(?:[.:]\d{1,3})?>\s?")
_TAG_KEYS = ("lyrics", "unsyncedlyrics", "unsynced lyrics", "syncedlyrics", "\xa9lyr", "wm/lyrics", "wm/lyrics_synchronised")


@dataclass(slots=True)
class Lyrics:
    source: str = ""
    synced: bool = False
    lines: list[dict[str, Any]] = field(default_factory=list)  # {"time": seconds | None, "text": str}
    metadata: dict[str, str] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    encoding: str | None = None


def parse_lrc(text: str) -> Lyrics:
    """Parse LRC text. Without any valid timestamp the result is plain, unsynced text."""
    result = Lyrics()
    timed: list[tuple[float, int, str]] = []
    plain: list[str] = []
    invalid: list[int] = []
    offset = 0.0
    for number, raw in enumerate(text.splitlines()[:MAX_LINES], start=1):
        line = raw.strip().lstrip("\ufeff")
        stamps: list[float] = []
        bad = False
        pos = 0
        while match := _STAMP_RE.match(line, pos):
            minutes, seconds, fraction = match.groups()
            if int(seconds) < 60:
                stamps.append(int(minutes) * 60 + int(seconds) + (int(fraction) / 10 ** len(fraction) if fraction else 0.0))
            else:
                bad = True
            pos = match.end()
            while pos < len(line) and line[pos] == " " and line[pos + 1 : pos + 2] == "[":
                pos += 1
        rest = line[pos:]
        meta = _META_RE.match(rest) if pos == 0 else None
        if meta:
            key, value = meta.group(1).lower(), meta.group(2).strip()
            if key == "offset":
                try:
                    offset = float(value) / 1000.0
                except ValueError:
                    invalid.append(number)
            elif value:
                result.metadata[key] = value[:512]
            continue
        like = _STAMP_LIKE_RE.match(rest)
        if like:
            bad = True
            rest = rest[like.end():]
        if bad:
            invalid.append(number)
        content = _WORD_STAMP_RE.sub("", rest).strip()
        if stamps:
            timed.extend((stamp, number, content) for stamp in stamps)
        elif content or plain:
            plain.append(content)

    if invalid:
        shown = ", ".join(str(n) for n in invalid[:5]) + ("…" if len(invalid) > 5 else "")
        result.warnings.append(f"Horodatage invalide ignoré (ligne(s) {shown}).")
    if timed:
        timed.sort(key=lambda item: (item[0], item[1]))
        result.synced = True
        # A positive offset means the lyrics must appear sooner.
        result.lines = [{"time": round(max(0.0, t - offset), 3), "text": s} for t, _, s in timed[:MAX_LINES]]
        if any(plain):
            result.warnings.append("Les lignes sans horodatage ont été ignorées.")
    else:
        while plain and not plain[-1]:
            plain.pop()
        result.lines = [{"time": None, "text": s} for s in plain]
    return result


def list_sidecars(folder: str) -> list[tuple[str, str, str]]:
    """(folded base name, lower-case extension, path) of each possible lyrics file of a folder."""
    found: list[tuple[str, str, str]] = []
    try:
        with os.scandir(folder) as entries:
            for entry in entries:
                base, ext = os.path.splitext(entry.name)
                if ext.lower() in (".lrc", ".txt"):
                    found.append((base.casefold(), ext.lower(), entry.path))
    except OSError:
        pass
    return found


def _match_sidecars(audio_path: str, candidates: list[tuple[str, str, str]]) -> dict[str, str]:
    """Files sharing the audio file's name, by lower-case extension."""
    name = os.path.basename(audio_path)
    names = (os.path.splitext(name)[0].casefold(), name.casefold())
    found: dict[str, str] = {}
    for base, ext, path in candidates:
        if base in names:
            found.setdefault(ext, path)
    return found


def _sidecars(audio_path: str) -> dict[str, str]:
    return _match_sidecars(audio_path, list_sidecars(os.path.dirname(audio_path)))


def sidecars_of(audio_path: str, candidates: list[tuple[str, str, str]]) -> list[str]:
    return sorted(_match_sidecars(audio_path, candidates).values()) if candidates else []


def sidecar_stamp(paths: list[str]) -> str | None:
    """Changes when a lyrics file is added, removed or modified."""
    parts = []
    for path in paths:
        try:
            st = os.stat(path)
        except OSError:
            continue
        parts.append(f"{st.st_size}:{st.st_mtime_ns}")
    return "|".join(parts) or None


def is_lyrics_file(path: str, is_authorized: Callable[[str], bool]) -> bool:
    return _read_sidecar(path, is_authorized)[0] is not None


def has_tag_lyrics(audio_path: str) -> bool:
    return bool(_tag_lyrics(audio_path))


def _read_sidecar(path: str, is_authorized: Callable[[str], bool]) -> tuple[Lyrics | None, str | None]:
    """Return (lyrics, warning). The resolved file must stay inside the authorised folders."""
    name = os.path.basename(path)
    if not is_authorized(path) or not os.path.isfile(path):
        return None, f"« {name} » ignoré : fichier hors des dossiers autorisés."
    try:
        with open(path, "rb") as fh:
            data = fh.read(MAX_LYRICS_BYTES + 1)
    except OSError as exc:
        return None, f"« {name} » illisible : {exc.strerror or exc}."
    if len(data) > MAX_LYRICS_BYTES:
        return None, f"« {name} » ignoré : fichier trop volumineux pour des paroles."
    try:
        text, encoding = decode_text(data)
    except BinaryContentError as exc:
        return None, f"« {name} » ignoré : {exc}"
    lyrics = parse_lrc(text)
    lyrics.encoding = encoding
    lyrics.source = "lrc" if path.lower().endswith(".lrc") else "txt"
    return (lyrics if lyrics.lines else None), None


def _tag_lyrics(audio_path: str) -> list[Lyrics]:
    found: list[Lyrics] = []
    try:
        with open(audio_path, "rb") as fh:
            audio = MutagenFile(fh, easy=False)
        items = list((getattr(audio, "tags", None) or {}).items())
    except (MutagenError, OSError, EOFError, ValueError) as exc:
        logger.debug("Tags de paroles illisibles (%s) : %s", audio_path, exc)
        return found
    for key, value in items:
        name = str(key)
        if name.startswith("SYLT") and getattr(value, "format", 0) == 2:  # milliseconds
            lines = [
                {"time": round(ms / 1000.0, 3), "text": str(text).strip()} for text, ms in getattr(value, "text", [])
            ]
            if lines:
                lines.sort(key=lambda item: item["time"])
                found.append(Lyrics(source="tag_synced", synced=True, lines=lines[:MAX_LINES]))
            continue
        text: Any = None
        if name.startswith("USLT"):
            text = getattr(value, "text", None)
        elif name.lower().removeprefix("txxx:") in _TAG_KEYS:
            text = getattr(value, "text", value)
        if isinstance(text, (list, tuple)):
            text = "\n".join(str(part) for part in text)
        if text is None or not str(text).strip():
            continue
        lyrics = parse_lrc(str(text)[:MAX_LYRICS_BYTES].replace("\r\n", "\n").replace("\r", "\n"))
        lyrics.source = "tag_synced" if lyrics.synced else "tag"
        if lyrics.lines:
            found.append(lyrics)
    return found


def find_lyrics(audio_path: str, is_authorized: Callable[[str], bool]) -> dict[str, Any]:
    """Best local lyrics for a track: synced before plain; files before tags at equal quality."""
    candidates: list[Lyrics] = []
    warnings: list[str] = []
    sidecars = _sidecars(audio_path)

    def add_file(path: str | None) -> None:
        if path is None:
            return
        lyrics, warning = _read_sidecar(path, is_authorized)
        if warning:
            warnings.append(warning)
        if lyrics:
            candidates.append(lyrics)

    add_file(sidecars.get(".lrc"))
    if not any(c.synced for c in candidates):
        candidates.extend(_tag_lyrics(audio_path))
    if not candidates:
        add_file(sidecars.get(".txt"))
    best = next((c for c in candidates if c.synced), candidates[0] if candidates else None)
    if best is None:
        return {"found": False, "synced": False, "source": None, "lines": [], "metadata": {}, "warnings": warnings}
    return {
        "found": True, "synced": best.synced, "source": best.source, "encoding": best.encoding,
        "lines": best.lines, "metadata": best.metadata, "warnings": warnings + best.warnings,
    }

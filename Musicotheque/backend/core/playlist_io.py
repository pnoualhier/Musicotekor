"""Import and export of Core playlists as M3U / M3U8 files.

Import only compares playlist text with the paths already indexed in SQLite. A path read in a
playlist is never opened, listed, created nor executed, and no file is added to the library.
"""

from __future__ import annotations

import os
import re
import tempfile
import unicodedata
from collections import defaultdict
from pathlib import Path
from typing import Any

from sqlalchemy import asc, func, insert, select

from ..database.database import DatabaseManager
from ..database.models import Artist, FileAvailability, Playlist, PlaylistTrack, ScanLocation, Track
from ..utils.logger import get_logger
from ..utils.security import SecurityValidationError, validate_scan_location_path
from .m3u import (
    M3U_EXTENSIONS,
    MAX_PLAYLIST_BYTES,
    M3uEntry,
    PlaylistFormatError,
    parse_m3u,
    path_key,
    render_m3u,
)

logger = get_logger("core.playlist_io")

REPORT_LIMIT = 500
DURATION_TOLERANCE_SECONDS = 3.0
NAME_MAX_LENGTH = 256


class PlaylistExportError(RuntimeError):
    """The playlist file could not be written; the message is meant for the user."""


def _fold(value: str | None) -> str:
    return " ".join(unicodedata.normalize("NFC", value or "").casefold().split())


class _LibraryIndex:
    """In-memory view of the indexed paths, built once per import."""

    def __init__(self, db: DatabaseManager) -> None:
        self.by_path: dict[str, int] = {}
        self.by_filename: dict[str, list[int]] = defaultdict(list)
        self.by_tags: dict[tuple[str, str], list[int]] = defaultdict(list)
        self.info: dict[int, tuple[str, float | None, str]] = {}
        with db.session() as session:
            self.roots = [path_key(p) for p in session.execute(select(ScanLocation.path)).scalars()]
            rows = session.execute(
                select(Track.id, Track.file_path, Track.title, Track.duration_seconds, Track.availability, Artist.name)
                .outerjoin(Artist, Track.artist_id == Artist.id)
                .order_by(Track.id)
            )
            for tid, file_path, title, duration, availability, artist in rows:
                key = path_key(file_path)
                self.by_path.setdefault(key, tid)
                self.by_filename[os.path.basename(key).casefold()].append(tid)
                if artist and title:
                    self.by_tags[(_fold(artist), _fold(title))].append(tid)
                self.info[tid] = (key, duration, availability)

    def _close_in_duration(self, ids: list[int], expected: float | None) -> list[int]:
        if expected is None:
            return ids
        return [
            i for i in ids
            if self.info[i][1] is not None and abs(float(self.info[i][1] or 0) - expected) <= DURATION_TOLERANCE_SECONDS
        ]

    def match(self, entry: M3uEntry, base_dir: str | None) -> tuple[int | None, str]:
        """Return (track id, method), or (None, reason) when nothing is certain enough."""
        path = entry.path
        if os.path.isabs(path):
            found = self.by_path.get(path_key(path))
            if found is not None:
                return found, "absolute"
        else:
            for root in ([path_key(base_dir)] if base_dir else []) + self.roots:
                found = self.by_path.get(path_key(os.path.join(root, path)))
                if found is not None:
                    return found, "relative"

        # The music may have been moved, or the playlist written on another computer:
        # compare the end of the paths, and accept only one single best candidate.
        parts = [p for p in path_key(path).split("/") if p not in ("", "..", ".")]
        candidates = self.by_filename.get(parts[-1].casefold(), []) if parts else []
        if candidates:
            wanted = [p.casefold() for p in reversed(parts)]
            scores: dict[int, int] = {}
            for tid in candidates:
                have = [p.casefold() for p in reversed(self.info[tid][0].split("/"))]
                common = 0
                for a, b in zip(wanted, have):
                    if a != b:
                        break
                    common += 1
                scores[tid] = common
            best = max(scores.values())
            finalists = [tid for tid, score in scores.items() if score == best]
            if best == 1:  # same file name only: the announced duration must agree when known
                finalists = self._close_in_duration(finalists, entry.duration)
            if len(finalists) == 1:
                return finalists[0], "similar_path"
            if len(finalists) > 1:
                return None, "ambiguous"

        if entry.artist and entry.title:
            tagged = self._close_in_duration(self.by_tags.get((_fold(entry.artist), _fold(entry.title)), []), entry.duration)
            if len(tagged) == 1:
                return tagged[0], "tags"
            if len(tagged) > 1:
                return None, "ambiguous"
        return None, "not_found"


def _unique_name(session: Any, wanted: str) -> str:
    wanted = " ".join(wanted.split())[:NAME_MAX_LENGTH].strip() or "Playlist importée"
    taken = set(session.execute(select(Playlist.name)).scalars())
    if wanted not in taken:
        return wanted
    for i in range(2, 10_000):
        suffix = f" ({i})"
        candidate = wanted[: NAME_MAX_LENGTH - len(suffix)] + suffix
        if candidate not in taken:
            return candidate
    raise PlaylistFormatError("Trop de playlists portent déjà ce nom.")


def read_playlist_file(raw_path: str) -> tuple[bytes, Path]:
    """Read a playlist chosen by the user on this computer (regular .m3u/.m3u8 file only)."""
    if not raw_path or "\x00" in raw_path:
        raise PlaylistFormatError("Chemin de playlist invalide.")
    path = Path(raw_path).expanduser()
    if not path.is_absolute():
        raise PlaylistFormatError("Indiquez le chemin complet de la playlist.")
    path = Path(os.path.realpath(path))
    if path.suffix.lower() not in M3U_EXTENSIONS:
        raise PlaylistFormatError("Seuls les fichiers .m3u et .m3u8 peuvent être importés.")
    if not path.is_file():
        raise FileNotFoundError(f"Playlist introuvable : {path}")
    try:
        with open(path, "rb") as fh:
            return fh.read(MAX_PLAYLIST_BYTES + 1), path
    except PermissionError as exc:
        raise PermissionError(f"Lecture refusée : {path}") from exc
    except OSError as exc:
        raise PlaylistFormatError(f"Lecture impossible : {exc.strerror or exc}") from exc


def import_playlist(
    db: DatabaseManager,
    data: bytes,
    *,
    filename: str = "",
    name: str | None = None,
    base_dir: str | None = None,
    keep_duplicates: bool = False,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Match a playlist against the library and, unless dry_run, create a Core playlist."""
    base = filename.replace("\\", "/").rsplit("/", 1)[-1]
    stem, ext = os.path.splitext(base)
    if base and ext.lower() not in M3U_EXTENSIONS:
        raise PlaylistFormatError("Seuls les fichiers .m3u et .m3u8 peuvent être importés.")
    if base_dir is not None and (not os.path.isabs(base_dir) or "\x00" in base_dir):
        raise PlaylistFormatError("Le dossier d'origine de la playlist doit être un chemin complet.")

    doc = parse_m3u(data)
    index = _LibraryIndex(db)
    track_ids: list[int] = []
    seen: set[int] = set()
    methods: dict[str, int] = defaultdict(int)
    unmatched: list[dict[str, Any]] = []
    counts: dict[str, int] = defaultdict(int)
    duplicates = unavailable = 0

    for entry in doc.entries:
        track_id, method = (None, entry.problem) if entry.problem else index.match(entry, base_dir)
        if track_id is None:
            counts[str(method)] += 1
            if len(unmatched) < REPORT_LIMIT:
                label = " - ".join(p for p in (entry.artist, entry.title) if p) or None
                unmatched.append({"line": entry.line, "path": entry.raw, "label": label, "reason": method})
            continue
        if track_id in seen:
            duplicates += 1
            if not keep_duplicates:
                continue
        seen.add(track_id)
        methods[method] += 1
        if index.info[track_id][2] != FileAvailability.PRESENT.value:
            unavailable += 1
        track_ids.append(track_id)

    warnings = list(doc.warnings)
    if not doc.entries:
        warnings.append("Cette playlist est vide : elle ne contient aucun morceau.")
    elif not track_ids:
        warnings.append("Aucun morceau de cette playlist n'a été trouvé dans la bibliothèque.")

    report: dict[str, Any] = {
        "dry_run": dry_run,
        "playlist": None,
        "name": (name or "").strip() or doc.name or stem.strip() or "Playlist importée",
        "encoding": doc.encoding,
        "total_entries": len(doc.entries),
        "matched": len(track_ids),
        "duplicates": duplicates,
        "duplicates_kept": keep_duplicates,
        "unavailable": unavailable,
        "unmatched_count": sum(counts.values()),
        "unmatched_by_reason": dict(counts),
        "unmatched": unmatched,
        "matched_by": dict(methods),
        "warnings": warnings,
    }
    if dry_run:
        with db.session() as session:
            report["name"] = _unique_name(session, report["name"])
        return report
    if not track_ids:
        raise PlaylistFormatError(warnings[-1] + " Aucune playlist n'a été créée.")

    with db.session(write=True) as session:
        final_name = _unique_name(session, report["name"])
        playlist = Playlist(name=final_name, description=f"Importée depuis {base}"[:1024] if base else None)
        session.add(playlist)
        session.flush()
        session.execute(
            insert(PlaylistTrack),
            [{"playlist_id": playlist.id, "track_id": tid, "position": i} for i, tid in enumerate(track_ids)],
        )
        report["name"] = final_name
        report["playlist"] = {
            "id": playlist.id, "name": final_name, "description": playlist.description, "track_count": len(track_ids),
        }
    logger.info("Playlist importée : %d morceau(x), %d non trouvé(s).", len(track_ids), report["unmatched_count"])
    return report


def safe_playlist_filename(name: str, extension: str) -> str:
    cleaned = re.sub(r"[\x00-\x1f/\\:*?\"<>|]+", "_", name).strip(" .")
    encoded = cleaned.encode("utf-8", errors="ignore")[: 240 - len(extension)]
    return (encoded.decode("utf-8", errors="ignore").strip() or "playlist") + extension


def _load_playlist_tracks(db: DatabaseManager, playlist_id: int) -> tuple[str, list[dict[str, Any]]]:
    with db.session() as session:
        playlist = session.get(Playlist, playlist_id)
        if playlist is None:
            raise LookupError("Playlist introuvable.")
        rows = session.execute(
            select(Track.id, Track.file_path, Track.title, Track.duration_seconds, Track.availability, Artist.name)
            .join(PlaylistTrack, PlaylistTrack.track_id == Track.id)
            .outerjoin(Artist, Track.artist_id == Artist.id)
            .where(PlaylistTrack.playlist_id == playlist_id)
            .order_by(asc(PlaylistTrack.position))
        ).all()
        return playlist.name, [
            {"id": r[0], "file_path": r[1], "title": r[2], "duration_seconds": r[3], "availability": r[4], "artist": r[5]}
            for r in rows
        ]


def export_playlist_bytes(
    db: DatabaseManager, playlist_id: int, *, extension: str = ".m3u8", relative_to: str | None = None
) -> dict[str, Any]:
    if extension not in M3U_EXTENSIONS:
        raise PlaylistFormatError("Format d'export inconnu : choisissez m3u ou m3u8.")
    name, tracks = _load_playlist_tracks(db, playlist_id)
    content, skipped = render_m3u(name, tracks, extension=extension, relative_to=relative_to)
    return {
        "filename": safe_playlist_filename(name, extension),
        "content": content,
        "exported": len(tracks) - len(skipped),
        "unavailable": sum(1 for t in tracks if t["availability"] != FileAvailability.PRESENT.value),
        "skipped": [{"id": t["id"], "title": t["title"]} for t in skipped],
    }


def export_playlist_to_directory(
    db: DatabaseManager,
    playlist_id: int,
    directory: str,
    *,
    extension: str = ".m3u8",
    relative_paths: bool = False,
    overwrite: bool = False,
) -> dict[str, Any]:
    """Write the playlist file in a directory chosen by the user (atomic, never overwrites silently)."""
    try:
        target_dir = validate_scan_location_path(directory.strip())
    except SecurityValidationError as exc:
        raise PlaylistExportError(f"Dossier de destination refusé : {exc}") from exc
    if not target_dir.is_dir():
        raise PlaylistExportError(f"Le dossier de destination n'existe pas : {target_dir}")

    result = export_playlist_bytes(
        db, playlist_id, extension=extension, relative_to=str(target_dir) if relative_paths else None
    )
    target = target_dir / result["filename"]
    if target.is_symlink() or (target.exists() and not target.is_file()):
        raise PlaylistExportError(f"« {target.name} » existe déjà et n'est pas un fichier ordinaire.")
    if target.exists() and not overwrite:
        raise FileExistsError(f"« {target.name} » existe déjà dans ce dossier.")

    tmp_name: str | None = None
    try:
        fd, tmp_name = tempfile.mkstemp(prefix=".musicotekor-", suffix=".tmp", dir=str(target_dir))
        with os.fdopen(fd, "wb") as fh:
            fh.write(result["content"])
        os.chmod(tmp_name, 0o644)
        if overwrite:
            os.replace(tmp_name, target)
        else:
            os.link(tmp_name, target)  # fails if the file appeared meanwhile
            os.unlink(tmp_name)
        tmp_name = None
    except FileExistsError:
        raise FileExistsError(f"« {target.name} » existe déjà dans ce dossier.") from None
    except OSError as exc:
        if not overwrite and tmp_name and exc.errno in (1, 38, 95):  # no hard links (FAT, exFAT, network share)
            os.replace(tmp_name, target)
            tmp_name = None
        else:
            raise PlaylistExportError(f"Écriture impossible dans {target_dir} : {exc.strerror or exc}") from exc
    finally:
        if tmp_name:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
    result.pop("content")
    return {**result, "path": str(target)}


def playlist_track_counts(session: Any) -> dict[int, int]:
    rows = session.execute(
        select(PlaylistTrack.playlist_id, func.count(PlaylistTrack.id)).group_by(PlaylistTrack.playlist_id)
    )
    return {int(pid): int(n) for pid, n in rows}

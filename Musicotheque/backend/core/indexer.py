"""Persistent incremental music library indexer backed by SQLite."""

from __future__ import annotations

import os
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database.database import DatabaseManager
from ..database.models import (
    Album,
    Artist,
    FileAvailability,
    Genre,
    ScanHistory,
    ScanLocation,
    Track,
    utcnow,
)
from ..utils.logger import get_logger
from ..utils.security import find_mount_point, get_device_id
from .metadata import TrackMetadata, extract_metadata
from .scanner import DiscoveredFile, MusicScanner

logger = get_logger("core.indexer")

# Tolerance for floating-point mtime comparisons across Linux filesystems.
MTIME_EPSILON = 1e-4


def normalize_key(value: str | None) -> str:
    return " ".join((value or "").strip().lower().split())


def _compute_relative_path(file_path: str, root_path: str | None) -> str | None:
    if not root_path:
        return None
    try:
        rel = os.path.relpath(file_path, root_path)
        if rel.startswith(".."):
            return None
        return rel
    except ValueError:
        return None


@dataclass(slots=True)
class IndexSummary:
    location_id: int
    scan_type: str
    status: str = "completed"
    files_discovered: int = 0
    files_added: int = 0
    files_updated: int = 0
    files_unchanged: int = 0
    files_missing: int = 0
    files_skipped: int = 0
    duration_seconds: float = 0.0
    errors_count: int = 0
    errors: list[str] = field(default_factory=list)


def assess_location_status(location: ScanLocation) -> tuple[str, str | None, int | None]:
    """Determine whether a configured location is present, disconnected, or inaccessible.

    Distinguishes:
    - present: directory exists and can be listed.
    - disconnected: path or mount point is missing / device changed unexpectedly.
    - inaccessible: exists, but permission denied or I/O error.
    """
    path = Path(location.path)
    if not path.exists():
        # If the directory disappeared (e.g. USB drive unmounted), classify as disconnected.
        return FileAvailability.DISCONNECTED.value, "Emplacement absent ou disque déconnecté.", None

    if not path.is_dir():
        return FileAvailability.INACCESSIBLE.value, "Le chemin configuré n'est pas un répertoire.", None

    current_dev = get_device_id(path)
    current_mount = find_mount_point(path)

    # Check if directory is readable.
    try:
        with os.scandir(path) as it:
            next(it, None)
    except PermissionError as exc:
        return FileAvailability.INACCESSIBLE.value, f"Permission refusée : {exc}", current_dev
    except OSError as exc:
        return FileAvailability.INACCESSIBLE.value, f"Erreur d'accès : {exc}", current_dev

    # If this location previously lived on a dedicated mount point that fell back to '/',
    # it means the removable drive is unmounted and we are seeing an empty mount directory!
    if (
        location.is_removable
        and location.mount_point
        and location.mount_point != "/"
        and current_mount == "/"
        and location.device_id is not None
        and current_dev != location.device_id
    ):
        return (
            FileAvailability.DISCONNECTED.value,
            f"Disque amovible non monté ({location.mount_point}).",
            current_dev,
        )

    return FileAvailability.PRESENT.value, None, current_dev


class LibraryIndexer:
    """Performs initial, incremental, single-file, and full-rebuild indexing."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def _get_or_create_artist(self, session: Session, name: str | None) -> Artist | None:
        if not name:
            return None
        cleaned = name.strip()
        norm = normalize_key(cleaned)
        if not norm:
            return None
        artist = session.execute(select(Artist).where(Artist.normalized_name == norm)).scalar_one_or_none()
        if artist is None:
            artist = Artist(name=cleaned, normalized_name=norm)
            session.add(artist)
            session.flush()
        return artist

    def _get_or_create_album(
        self,
        session: Session,
        title: str | None,
        artist_id: int | None,
        year: int | None,
    ) -> Album | None:
        if not title:
            return None
        cleaned = title.strip()
        norm = normalize_key(cleaned)
        if not norm:
            return None
        stmt = select(Album).where(Album.normalized_title == norm)
        if artist_id is None:
            stmt = stmt.where(Album.artist_id.is_(None))
        else:
            stmt = stmt.where(Album.artist_id == artist_id)
        album = session.execute(stmt).scalar_one_or_none()
        if album is None:
            album = Album(title=cleaned, normalized_title=norm, artist_id=artist_id, year=year)
            session.add(album)
            session.flush()
        elif album.year is None and year is not None:
            album.year = year
        return album

    def _get_or_create_genre(self, session: Session, name: str | None) -> Genre | None:
        if not name:
            return None
        cleaned = name.strip()
        norm = normalize_key(cleaned)
        if not norm:
            return None
        genre = session.execute(select(Genre).where(Genre.normalized_name == norm)).scalar_one_or_none()
        if genre is None:
            genre = Genre(name=cleaned, normalized_name=norm)
            session.add(genre)
            session.flush()
        return genre

    def _apply_metadata_to_track(
        self,
        session: Session,
        track: Track,
        meta: TrackMetadata,
        *,
        location_root: str | None = None,
    ) -> None:
        artist = self._get_or_create_artist(session, meta.artist)
        album_artist = self._get_or_create_artist(session, meta.album_artist) if meta.album_artist else artist
        album = self._get_or_create_album(
            session,
            meta.album,
            album_artist.id if album_artist else None,
            meta.year,
        )
        genre = self._get_or_create_genre(session, meta.genre)

        track.filename = meta.filename
        if location_root is not None:
            track.relative_path = _compute_relative_path(meta.file_path, location_root)
        track.file_format = meta.file_format
        track.file_size = meta.file_size
        track.file_mtime = meta.file_mtime
        track.title = meta.title
        track.artist_id = artist.id if artist else None
        track.album_artist_id = album_artist.id if album_artist else None
        track.album_id = album.id if album else None
        track.genre_id = genre.id if genre else None
        track.year = meta.year
        track.track_number = meta.track_number
        track.track_total = meta.track_total
        track.disc_number = meta.disc_number
        track.composer = meta.composer
        track.author = meta.author
        track.comment = meta.comment
        track.musicbrainz_track_id = meta.musicbrainz_track_id
        track.musicbrainz_album_id = meta.musicbrainz_album_id
        track.musicbrainz_artist_id = meta.musicbrainz_artist_id
        track.isrc = meta.isrc
        track.has_cover = bool(meta.has_cover)
        track.cover_source = meta.cover_source
        track.duration_seconds = meta.duration_seconds
        track.bitrate_kbps = meta.bitrate_kbps
        track.sample_rate_hz = meta.sample_rate_hz
        track.channels = meta.channels
        track.metadata_error = meta.metadata_error
        track.availability = FileAvailability.PRESENT.value
        track.missing_since = None
        track.updated_at = utcnow()

    def mark_location_status(
        self,
        location_id: int,
        new_status: str,
        *,
        error_message: str | None = None,
        device_id: int | None = None,
    ) -> int:
        """Update a location's status and cascade availability on its tracks without deleting them."""
        now = utcnow()
        affected_tracks = 0
        with self.db.session(write=True) as session:
            location = session.get(ScanLocation, location_id)
            if location is None:
                return 0
            location.status = new_status
            location.last_error = error_message
            if new_status == FileAvailability.PRESENT.value:
                location.last_seen_at = now
                if device_id is not None:
                    location.device_id = device_id
            location.updated_at = now

            if new_status in (FileAvailability.DISCONNECTED.value, FileAvailability.INACCESSIBLE.value):
                tracks = session.execute(
                    select(Track).where(Track.location_id == location_id)
                ).scalars().all()
                for track in tracks:
                    if track.availability != new_status:
                        track.availability = new_status
                        if track.missing_since is None:
                            track.missing_since = now
                        track.updated_at = now
                        affected_tracks += 1
        return affected_tracks

    def index_single_file(self, location_id: int, file_path: str, *, force: bool = False) -> str:
        """Index or refresh a single file path (used by watcher events).

        Returns one of: 'added', 'updated', 'unchanged', 'missing', 'inaccessible', 'error'.
        """
        resolved = os.path.realpath(file_path)
        if not os.path.exists(resolved):
            self.mark_file_missing(resolved)
            return "missing"

        try:
            st = os.stat(resolved)
        except PermissionError:
            self._set_track_availability(resolved, FileAvailability.INACCESSIBLE.value)
            return "inaccessible"
        except OSError:
            self.mark_file_missing(resolved)
            return "missing"

        # Fast incremental check before touching Mutagen.
        if not force:
            with self.db.session() as session:
                existing = session.execute(
                    select(Track.id, Track.file_size, Track.file_mtime, Track.availability)
                    .where(Track.file_path == resolved)
                ).first()
                if existing is not None:
                    _, old_size, old_mtime, old_avail = existing
                    if (
                        old_size == int(st.st_size)
                        and abs(float(old_mtime) - float(st.st_mtime)) <= MTIME_EPSILON
                        and old_avail == FileAvailability.PRESENT.value
                    ):
                        return "unchanged"

        meta = extract_metadata(resolved, stat_result=st)
        with self.db.session(write=True) as session:
            location = session.get(ScanLocation, location_id)
            if location is None:
                return "error"

            track = session.execute(
                select(Track).where(Track.file_path == resolved)
            ).scalar_one_or_none()
            if track is None:
                track = Track(
                    location_id=location_id,
                    file_path=resolved,
                    filename=meta.filename,
                    file_format=meta.file_format,
                    file_size=meta.file_size,
                    file_mtime=meta.file_mtime,
                    title=meta.title,
                    indexed_at=utcnow(),
                )
                self._apply_metadata_to_track(session, track, meta, location_root=location.path)
                session.add(track)
                return "added"

            track.location_id = location_id
            self._apply_metadata_to_track(session, track, meta, location_root=location.path)
            return "updated"

    def _set_track_availability(self, file_path: str, status: str) -> bool:
        resolved = os.path.realpath(file_path)
        now = utcnow()
        with self.db.session(write=True) as session:
            track = session.execute(
                select(Track).where(Track.file_path == resolved)
            ).scalar_one_or_none()
            if track is None:
                return False
            track.availability = status
            track.missing_since = None if status == FileAvailability.PRESENT.value else (track.missing_since or now)
            track.updated_at = now
            return True

    def mark_file_missing(self, file_path: str) -> bool:
        """Mark a single track as missing while preserving its indexed record."""
        return self._set_track_availability(file_path, FileAvailability.MISSING.value)

    def handle_file_moved(self, location_id: int, src_path: str, dest_path: str) -> str:
        """Update an indexed track's path in place when moved/renamed within watched locations."""
        resolved_src = os.path.realpath(src_path)
        resolved_dest = os.path.realpath(dest_path)

        if not os.path.exists(resolved_dest):
            self.mark_file_missing(resolved_src)
            return "missing"

        try:
            st = os.stat(resolved_dest)
        except OSError:
            self.mark_file_missing(resolved_src)
            return "missing"

        meta = extract_metadata(resolved_dest, stat_result=st)
        with self.db.session(write=True) as session:
            dest_existing = session.execute(
                select(Track).where(Track.file_path == resolved_dest)
            ).scalar_one_or_none()
            src_track = session.execute(
                select(Track).where(Track.file_path == resolved_src)
            ).scalar_one_or_none()

            location = session.get(ScanLocation, location_id)
            loc_root = location.path if location is not None else None
            if src_track is not None and dest_existing is None:
                src_track.location_id = location_id
                src_track.file_path = resolved_dest
                self._apply_metadata_to_track(session, src_track, meta, location_root=loc_root)
                return "moved"

            if src_track is not None and dest_existing is not None:
                # Destination already indexed; preserve play_count if needed and mark source missing.
                src_track.availability = FileAvailability.MISSING.value
                src_track.missing_since = utcnow()
                src_track.updated_at = utcnow()
                dest_existing.location_id = location_id
                self._apply_metadata_to_track(session, dest_existing, meta, location_root=loc_root)
                return "updated"

            if dest_existing is not None:
                dest_existing.location_id = location_id
                self._apply_metadata_to_track(session, dest_existing, meta, location_root=loc_root)
                return "updated"

            # Source wasn't indexed yet — index destination as new.
            new_track = Track(
                location_id=location_id,
                file_path=resolved_dest,
                filename=meta.filename,
                file_format=meta.file_format,
                file_size=meta.file_size,
                file_mtime=meta.file_mtime,
                title=meta.title,
                indexed_at=utcnow(),
            )
            self._apply_metadata_to_track(session, new_track, meta, location_root=loc_root)
            session.add(new_track)
            return "added"

    def scan_location(
        self,
        location_id: int,
        scanner: MusicScanner,
        *,
        full_rebuild: bool = False,
        cancel_event: threading.Event | None = None,
        progress_callback: Callable[[dict[str, Any]], None] | None = None,
    ) -> IndexSummary:
        """Scan and incrementally index (or rebuild) a single ScanLocation."""
        scan_type = "full_rebuild" if full_rebuild else "incremental"
        summary = IndexSummary(location_id=location_id, scan_type=scan_type)

        with self.db.session(write=True) as session:
            location = session.get(ScanLocation, location_id)
            if location is None:
                summary.status = "failed"
                summary.errors_count = 1
                summary.errors.append(f"Emplacement introuvable (id={location_id}).")
                return summary

            status, error_msg, current_dev = assess_location_status(location)
            if status != FileAvailability.PRESENT.value:
                location.status = status
                location.last_error = error_msg
                location.updated_at = utcnow()
                # Mark existing tracks with location status without deleting them.
                tracks = session.execute(
                    select(Track).where(Track.location_id == location_id)
                ).scalars().all()
                now = utcnow()
                for tr in tracks:
                    tr.availability = status
                    if tr.missing_since is None:
                        tr.missing_since = now
                    tr.updated_at = now

                history = ScanHistory(
                    location_id=location_id,
                    scan_type=scan_type,
                    status="skipped_unavailable",
                    started_at=now,
                    finished_at=now,
                    errors_count=1,
                    error_summary=error_msg,
                )
                session.add(history)
                summary.status = status
                summary.errors_count = 1
                if error_msg:
                    summary.errors.append(error_msg)
                return summary

            location.status = FileAvailability.PRESENT.value
            location.last_error = None
            location.last_seen_at = utcnow()
            location.device_id = current_dev
            location.mount_point = find_mount_point(location.path)
            root_path = location.path

            history = ScanHistory(
                location_id=location_id,
                scan_type=scan_type,
                status="running",
                started_at=utcnow(),
            )
            session.add(history)
            session.flush()
            history_id = history.id

        def _on_discover(count: int, path: str) -> None:
            if progress_callback is not None:
                progress_callback(
                    {
                        "phase": "discovering",
                        "location_id": location_id,
                        "discovered": count,
                        "processed": 0,
                        "current_path": path,
                    }
                )

        t_start = time.monotonic()
        scan_result = scanner.scan_directory(
            root_path,
            cancel_event=cancel_event,
            progress_callback=_on_discover,
        )
        summary.files_discovered = len(scan_result.files)
        summary.files_skipped = int(scan_result.files_skipped)
        summary.errors_count += len(scan_result.errors)
        summary.errors.extend(f"{e.path}: {e.message}" for e in scan_result.errors[:50])

        if scan_result.cancelled:
            summary.status = "cancelled"
            summary.duration_seconds = round(time.monotonic() - t_start, 3)
            self._finalize_history(history_id, summary)
            return summary

        # Load existing index state for this location (path -> (id, size, mtime, availability)).
        with self.db.session() as session:
            rows = session.execute(
                select(Track.id, Track.file_path, Track.file_size, Track.file_mtime, Track.availability)
                .where(Track.location_id == location_id)
            ).all()
            existing_map: dict[str, tuple[int, int, float, str]] = {
                row.file_path: (row.id, row.file_size, row.file_mtime, row.availability)
                for row in rows
            }

        seen_paths: set[str] = set()
        to_extract: list[tuple[DiscoveredFile, bool]] = []  # (file, is_new)

        for discovered in scan_result.files:
            seen_paths.add(discovered.path)
            existing = existing_map.get(discovered.path)
            if existing is None:
                to_extract.append((discovered, True))
                continue

            _, old_size, old_mtime, old_avail = existing
            if (
                not full_rebuild
                and old_size == discovered.size
                and abs(float(old_mtime) - float(discovered.mtime)) <= MTIME_EPSILON
            ):
                if old_avail != FileAvailability.PRESENT.value:
                    self._set_track_availability(discovered.path, FileAvailability.PRESENT.value)
                    summary.files_updated += 1
                else:
                    summary.files_unchanged += 1
            else:
                to_extract.append((discovered, False))

        # Extract metadata in batches and write transactionally.
        total_to_process = len(to_extract)
        batch_size = 50
        for start in range(0, total_to_process, batch_size):
            if cancel_event is not None and cancel_event.is_set():
                summary.status = "cancelled"
                self._finalize_history(history_id, summary)
                return summary

            batch = to_extract[start : start + batch_size]
            extracted: list[tuple[TrackMetadata, bool]] = []
            for discovered, is_new in batch:
                if cancel_event is not None and cancel_event.is_set():
                    summary.status = "cancelled"
                    self._finalize_history(history_id, summary)
                    return summary
                try:
                    meta = extract_metadata(discovered.path, stat_result=discovered.stat_result)
                    extracted.append((meta, is_new))
                except Exception as exc:
                    summary.errors_count += 1
                    summary.errors.append(f"{discovered.path}: {exc}")
                    logger.warning("Erreur extraction métadonnées %s : %s", discovered.path, exc)

            with self.db.session(write=True) as session:
                for meta, is_new in extracted:
                    track = session.execute(
                        select(Track).where(Track.file_path == meta.file_path)
                    ).scalar_one_or_none()
                    if track is None:
                        track = Track(
                            location_id=location_id,
                            file_path=meta.file_path,
                            filename=meta.filename,
                            file_format=meta.file_format,
                            file_size=meta.file_size,
                            file_mtime=meta.file_mtime,
                            title=meta.title,
                            indexed_at=utcnow(),
                        )
                        self._apply_metadata_to_track(session, track, meta, location_root=root_path)
                        session.add(track)
                        summary.files_added += 1
                    else:
                        track.location_id = location_id
                        self._apply_metadata_to_track(session, track, meta, location_root=root_path)
                        if is_new:
                            summary.files_added += 1
                        else:
                            summary.files_updated += 1

            processed = min(start + batch_size, total_to_process)
            if progress_callback is not None:
                progress_callback(
                    {
                        "phase": "indexing",
                        "location_id": location_id,
                        "discovered": summary.files_discovered,
                        "processed": processed,
                        "total_to_process": total_to_process,
                        "added": summary.files_added,
                        "updated": summary.files_updated,
                        "unchanged": summary.files_unchanged,
                        "current_path": batch[-1][0].path if batch else "",
                    }
                )

        # Mark missing files (present in index for this location, not seen during scan).
        now = utcnow()
        missing_paths = [p for p in existing_map if p not in seen_paths]
        if missing_paths:
            with self.db.session(write=True) as session:
                for path in missing_paths:
                    track = session.execute(
                        select(Track).where(Track.file_path == path)
                    ).scalar_one_or_none()
                    if track is not None and track.availability != FileAvailability.MISSING.value:
                        track.availability = FileAvailability.MISSING.value
                        track.missing_since = track.missing_since or now
                        track.updated_at = now
                        summary.files_missing += 1

        with self.db.session(write=True) as session:
            location = session.get(ScanLocation, location_id)
            if location is not None:
                location.last_scanned_at = utcnow()
                location.last_seen_at = utcnow()
                location.status = FileAvailability.PRESENT.value
                location.last_error = None

        summary.duration_seconds = round(time.monotonic() - t_start, 3)
        self._finalize_history(history_id, summary)
        logger.info(
            "Scan %s terminé (location=%d, %.2fs) : %d découverts, %d ajoutés, %d maj, %d inchangés, %d ignorés, %d absents, %d erreurs.",
            scan_type,
            location_id,
            summary.duration_seconds,
            summary.files_discovered,
            summary.files_added,
            summary.files_updated,
            summary.files_unchanged,
            summary.files_skipped,
            summary.files_missing,
            summary.errors_count,
        )
        return summary

    def _finalize_history(self, history_id: int, summary: IndexSummary) -> None:
        with self.db.session(write=True) as session:
            history = session.get(ScanHistory, history_id)
            if history is None:
                return
            history.status = summary.status
            history.finished_at = utcnow()
            history.files_discovered = summary.files_discovered
            history.files_added = summary.files_added
            history.files_updated = summary.files_updated
            history.files_unchanged = summary.files_unchanged
            history.files_missing = summary.files_missing
            history.files_skipped = summary.files_skipped
            history.duration_seconds = summary.duration_seconds
            history.errors_count = summary.errors_count
            history.error_summary = "\n".join(summary.errors[:20]) if summary.errors else None

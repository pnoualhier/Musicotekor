"""High-level coordinator for library locations, scanning, indexing, watching, and queries."""

from __future__ import annotations

import threading
from datetime import datetime, timezone
from typing import Any, Callable

from sqlalchemy import asc, desc, func, or_, select
from sqlalchemy.orm import joinedload

from ..database.database import DatabaseManager
from ..database.models import (
    Album,
    ApplicationSetting,
    Artist,
    FileAvailability,
    Genre,
    Playlist,
    ScanHistory,
    ScanLocation,
    Track,
    TrackDiscoveryPref,
    utcnow,
)
from ..utils.config import ConfigManager
from ..utils.logger import get_logger
from ..utils.text_fold import fold_text
from ..utils.security import (
    SecurityValidationError,
    find_mount_point,
    get_device_id,
    is_path_in_allowed_locations,
    validate_scan_location_path,
)
from .artist_images import ArtistImages
from .cover_cache import CoverCache
from .duplicate_detector import DuplicateDetector
from .indexer import IndexSummary, LibraryIndexer, assess_location_status
from .lyrics import find_lyrics
from .metadata import write_track_tags
from .missing_tracks import list_missing, preview_purge, purge_missing
from . import search_index
from .search_index import FTS, build_match
from .file_facts import FileFacts
from .personal import has_tag, parse_tags
from .replaygain import GainDecision, ReplayGainService
from .scanner import MusicScanner
from .watcher import LibraryWatcher

logger = get_logger("core.library_manager")

ALLOWED_TRACK_SORT_COLUMNS = {
    "title": Track.title,
    "filename": Track.filename,
    "year": Track.year,
    "duration_seconds": Track.duration_seconds,
    "file_format": Track.file_format,
    "file_size": Track.file_size,
    "indexed_at": Track.indexed_at,
    "last_played_at": Track.last_played_at,
    "track_number": Track.track_number,
    "play_count": Track.play_count,
}


def serialize_track(track: Track) -> dict[str, Any]:
    pref = track.pref
    return {
        "id": track.id,
        "location_id": track.location_id,
        "file_path": track.file_path,
        "relative_path": track.relative_path,
        "filename": track.filename,
        "file_format": track.file_format,
        "file_size": track.file_size,
        "file_mtime": track.file_mtime,
        "title": track.title,
        "artist_id": track.artist_id,
        "artist": track.artist.name if track.artist else None,
        "album_artist_id": track.album_artist_id,
        "album_artist": track.album_artist.name if track.album_artist else None,
        "album_id": track.album_id,
        "album": track.album.title if track.album else None,
        "genre_id": track.genre_id,
        "genre": track.genre.name if track.genre else None,
        "year": track.year,
        "track_number": track.track_number,
        "track_total": track.track_total,
        "disc_number": track.disc_number,
        "composer": track.composer,
        "author": track.author,
        "comment": track.comment,
        "musicbrainz_track_id": track.musicbrainz_track_id,
        "musicbrainz_album_id": track.musicbrainz_album_id,
        "musicbrainz_artist_id": track.musicbrainz_artist_id,
        "isrc": track.isrc,
        "has_cover": bool(track.has_cover) if track.has_cover is not None else None,
        "cover_source": track.cover_source,
        "duration_seconds": track.duration_seconds,
        "bitrate_kbps": track.bitrate_kbps,
        "sample_rate_hz": track.sample_rate_hz,
        "channels": track.channels,
        "metadata_error": track.metadata_error,
        "availability": track.availability,
        "is_favorite": bool(track.is_favorite),
        "play_count": track.play_count,
        "last_played_at": track.last_played_at.isoformat() if track.last_played_at else None,
        "indexed_at": track.indexed_at.isoformat() if track.indexed_at else None,
        "updated_at": track.updated_at.isoformat() if track.updated_at else None,
        "missing_since": track.missing_since.isoformat() if track.missing_since else None,
        "rating": pref.rating if pref else None,
        "personal_tags": parse_tags(pref.mood_tags_json) if pref else [],
        "has_note": bool(pref and pref.notes),
    }


def serialize_location(loc: ScanLocation, track_counts: dict[int, int] | None = None) -> dict[str, Any]:
    return {
        "id": loc.id,
        "path": loc.path,
        "label": loc.label,
        "enabled": loc.enabled,
        "watch_enabled": loc.watch_enabled,
        "status": loc.status,
        "mount_point": loc.mount_point,
        "device_id": loc.device_id,
        "is_removable": loc.is_removable,
        "last_error": loc.last_error,
        "last_scanned_at": loc.last_scanned_at.isoformat() if loc.last_scanned_at else None,
        "last_seen_at": loc.last_seen_at.isoformat() if loc.last_seen_at else None,
        "created_at": loc.created_at.isoformat() if loc.created_at else None,
        "updated_at": loc.updated_at.isoformat() if loc.updated_at else None,
        "track_count": (track_counts or {}).get(loc.id, 0),
    }


class LibraryManager:
    """Facade combining SQLite storage, scanner, indexer, watcher, duplicates, and settings."""

    def __init__(
        self,
        config: ConfigManager,
        db: DatabaseManager,
        event_callback: Callable[[str, dict[str, Any]], None] | None = None,
    ) -> None:
        self.config = config
        self.db = db
        self._event_callback = event_callback
        self.indexer = LibraryIndexer(db)
        self.duplicates = DuplicateDetector(db)
        self.cover_cache = CoverCache()
        self.replaygain = ReplayGainService(db, self.is_track_path_authorized)
        self.file_facts = FileFacts(
            db, self.replaygain, self.is_track_path_authorized,
            on_change=lambda: self._emit("library_notification", {"action": "file_facts_ready"}),
        )
        self.artist_images = ArtistImages(
            db, is_authorized=self.is_track_path_authorized, album_cover=self.get_album_cover
        )

        self._scan_lock = threading.RLock()
        self._scan_thread: threading.Thread | None = None
        self._cancel_event = threading.Event()
        self._scan_state: dict[str, Any] = {
            "running": False,
            "scan_type": None,
            "phase": "idle",
            "location_id": None,
            "locations_total": 0,
            "locations_completed": 0,
            "discovered": 0,
            "processed": 0,
            "added": 0,
            "updated": 0,
            "unchanged": 0,
            "missing": 0,
            "skipped": 0,
            "duration_seconds": 0.0,
            "errors_count": 0,
            "current_path": "",
            "started_at": None,
            "finished_at": None,
        }

        self.watcher = LibraryWatcher(
            db=db,
            indexer=self.indexer,
            config_getter=self.config.get_all,
            event_callback=self._emit,
            resync_callback=self._watcher_resync_callback,
        )

    def _emit(self, event_name: str, payload: dict[str, Any]) -> None:
        changed = (
            any(payload.get(k) for k in ("added", "updated", "missing"))
            if event_name == "scan_completed"
            else payload.get("type") in ("created", "modified", "moved", "deleted", "batch")
            if event_name == "watcher_event"
            else payload.get("action") in ("track_metadata_updated", "missing_tracks_purged", "location_removed")
        )
        if changed:
            self.file_facts.refresh_soon()
            try:
                self.artist_images.forget_deduced()
            except Exception as exc:  # a cache must never break indexing
                logger.warning("Cache des images d'artistes non actualisé : %s", exc)
        if self._event_callback is not None:
            try:
                self._event_callback(event_name, payload)
            except Exception as exc:
                logger.debug("Erreur émission événement %s : %s", event_name, exc)

    def notify(self, action: str, **payload: Any) -> None:
        """Tell every connected client that library data changed."""
        self._emit("library_notification", {"action": action, **payload})

    def _watcher_resync_callback(self, location_id: int, reason: str) -> None:
        logger.info("Resynchronisation demandée par le watcher (location=%d, raison=%s).", location_id, reason)
        self.start_scan(location_ids=[location_id], full_rebuild=False)

    def startup(self, *, start_watcher: bool = True) -> None:
        """Synchronize configured locations from config.json into SQLite and restore watchers."""
        self.db.initialize()
        self._sync_config_locations_to_db()
        if start_watcher:
            self.watcher.start()

    def shutdown(self) -> None:
        """Gracefully cancel any running scan and stop watchers."""
        self.stop_scan()
        self.watcher.stop()
        self.file_facts.close()
        self.db.dispose()

    def _sync_config_locations_to_db(self) -> None:
        configured = self.config.get("locations", []) or []
        for entry in configured:
            raw_path = entry.get("path") if isinstance(entry, dict) else str(entry)
            if not raw_path:
                continue
            try:
                self.add_location(
                    raw_path,
                    label=entry.get("label") if isinstance(entry, dict) else None,
                    watch_enabled=bool(entry.get("watch_enabled", True)) if isinstance(entry, dict) else True,
                    is_removable=bool(entry.get("is_removable", False)) if isinstance(entry, dict) else False,
                    persist_config=False,
                    start_watch=False,
                )
            except SecurityValidationError as exc:
                logger.warning("Emplacement ignoré depuis config.json (%s) : %s", raw_path, exc)
            except ValueError:
                # Already exists in DB.
                continue

    def _persist_locations_to_config(self) -> None:
        with self.db.session() as session:
            locs = session.execute(select(ScanLocation).order_by(ScanLocation.id)).scalars().all()
            payload = [
                {
                    "path": loc.path,
                    "label": loc.label,
                    "enabled": loc.enabled,
                    "watch_enabled": loc.watch_enabled,
                    "is_removable": loc.is_removable,
                }
                for loc in locs
            ]
        self.config.update({"locations": payload})

    def build_scanner(self) -> MusicScanner:
        cfg = self.config.get_all()
        return MusicScanner(
            supported_extensions=cfg.get("supported_extensions", []),
            excluded_directories=cfg.get("excluded_directories", []),
            exclude_hidden=bool(cfg.get("exclude_hidden_files", True)),
            follow_symlinks=bool(cfg.get("follow_symlinks", False)),
        )

    # ------------------------------------------------------------------
    # Locations CRUD & security allowlist
    # ------------------------------------------------------------------

    def get_allowed_location_paths(self) -> list[str]:
        with self.db.session() as session:
            return list(
                session.execute(
                    select(ScanLocation.path).where(ScanLocation.enabled.is_(True))
                ).scalars().all()
            )

    def is_track_path_authorized(self, file_path: str) -> bool:
        return is_path_in_allowed_locations(file_path, self.get_allowed_location_paths())

    def list_locations(self) -> list[dict[str, Any]]:
        with self.db.session() as session:
            locs = session.execute(select(ScanLocation).order_by(ScanLocation.id)).scalars().all()
            counts_rows = session.execute(
                select(Track.location_id, func.count(Track.id)).group_by(Track.location_id)
            ).all()
            counts = {int(loc_id): int(cnt) for loc_id, cnt in counts_rows}
            return [serialize_location(loc, counts) for loc in locs]

    def add_location(
        self,
        raw_path: str,
        *,
        label: str | None = None,
        watch_enabled: bool = True,
        is_removable: bool = False,
        persist_config: bool = True,
        start_watch: bool = True,
    ) -> dict[str, Any]:
        resolved = validate_scan_location_path(raw_path)
        resolved_str = str(resolved)
        auto_removable = is_removable or resolved_str.startswith(("/media/", "/mnt/", "/run/media/"))

        with self.db.session(write=True) as session:
            existing = session.execute(
                select(ScanLocation).where(ScanLocation.path == resolved_str)
            ).scalar_one_or_none()
            if existing is not None:
                raise ValueError(f"L'emplacement '{resolved_str}' est déjà configuré.")

            loc = ScanLocation(
                path=resolved_str,
                label=(label.strip() if label else resolved.name or resolved_str),
                enabled=True,
                watch_enabled=watch_enabled,
                is_removable=auto_removable,
                mount_point=find_mount_point(resolved),
                device_id=get_device_id(resolved),
            )
            status, error_msg, dev_id = assess_location_status(loc)
            loc.status = status
            loc.last_error = error_msg
            loc.device_id = dev_id
            if status == FileAvailability.PRESENT.value:
                loc.last_seen_at = utcnow()
            session.add(loc)
            session.flush()
            result = serialize_location(loc, {loc.id: 0})
            loc_id = loc.id

        if persist_config:
            self._persist_locations_to_config()
        if start_watch and watch_enabled:
            self.watcher.watch_location(loc_id)
        self._emit("library_notification", {"action": "location_added", "location": result})
        return result

    def update_location(self, location_id: int, patch: dict[str, Any]) -> dict[str, Any] | None:
        with self.db.session(write=True) as session:
            loc = session.get(ScanLocation, location_id)
            if loc is None:
                return None
            if "label" in patch and patch["label"] is not None:
                loc.label = str(patch["label"]).strip() or loc.path
            if "enabled" in patch and patch["enabled"] is not None:
                loc.enabled = bool(patch["enabled"])
            if "watch_enabled" in patch and patch["watch_enabled"] is not None:
                loc.watch_enabled = bool(patch["watch_enabled"])
            if "is_removable" in patch and patch["is_removable"] is not None:
                loc.is_removable = bool(patch["is_removable"])
            loc.updated_at = utcnow()
            enabled = loc.enabled
            watch_enabled = loc.watch_enabled
            count = session.execute(
                select(func.count(Track.id)).where(Track.location_id == location_id)
            ).scalar_one()
            result = serialize_location(loc, {location_id: int(count)})

        self._persist_locations_to_config()
        if enabled and watch_enabled:
            self.watcher.watch_location(location_id)
        else:
            self.watcher.unwatch_location(location_id)
        self._emit("library_notification", {"action": "location_updated", "location": result})
        return result

    def delete_location(self, location_id: int) -> bool:
        """Remove a location and its index rows only. Never deletes files on disk."""
        self.watcher.unwatch_location(location_id)
        with self.db.session(write=True) as session:
            loc = session.get(ScanLocation, location_id)
            if loc is None:
                return False
            removed_path = loc.path
            session.delete(loc)
        self._persist_locations_to_config()
        self._emit(
            "library_notification",
            {"action": "location_removed", "location_id": location_id, "path": removed_path},
        )
        return True

    def relink_location(self, location_id: int, new_path: str) -> dict[str, Any] | None:
        """Remap a moved/remounted drive to a new absolute path while preserving all track IDs and relations."""
        import os

        resolved_new = validate_scan_location_path(new_path)
        new_root = str(resolved_new)

        self.watcher.unwatch_location(location_id)
        with self.db.session(write=True) as session:
            loc = session.get(ScanLocation, location_id)
            if loc is None:
                return None

            conflict = session.execute(
                select(ScanLocation).where(ScanLocation.path == new_root, ScanLocation.id != location_id)
            ).scalar_one_or_none()
            if conflict is not None:
                raise ValueError(f"Le chemin '{new_root}' est déjà utilisé par un autre emplacement.")

            old_root = loc.path.rstrip(os.sep)
            loc.path = new_root
            loc.mount_point = find_mount_point(resolved_new)
            loc.device_id = get_device_id(resolved_new)
            loc.is_removable = loc.is_removable or new_root.startswith(("/media/", "/mnt/", "/run/media/"))
            status, error_msg, dev_id = assess_location_status(loc)
            loc.status = status
            loc.last_error = error_msg
            loc.device_id = dev_id
            if status == FileAvailability.PRESENT.value:
                loc.last_seen_at = utcnow()
            loc.updated_at = utcnow()

            tracks = session.execute(
                select(Track).where(Track.location_id == location_id)
            ).scalars().all()

            remapped = 0
            present_count = 0
            for tr in tracks:
                rel = tr.relative_path
                if not rel and old_root and tr.file_path.startswith(old_root + os.sep):
                    rel = tr.file_path[len(old_root) + 1 :]
                if not rel:
                    continue
                candidate = os.path.normpath(os.path.join(new_root, rel))
                if not candidate.startswith(new_root + os.sep):
                    continue
                tr.file_path = candidate
                tr.relative_path = rel
                if os.path.isfile(candidate):
                    tr.availability = FileAvailability.PRESENT.value
                    tr.missing_since = None
                    present_count += 1
                else:
                    tr.availability = (
                        FileAvailability.MISSING.value
                        if status == FileAvailability.PRESENT.value
                        else status
                    )
                tr.updated_at = utcnow()
                remapped += 1

            result = serialize_location(loc, {location_id: len(tracks)})
            result["tracks_remapped"] = remapped
            result["tracks_present_after_relink"] = present_count
            watch_enabled = loc.enabled and loc.watch_enabled

        self._persist_locations_to_config()
        if watch_enabled:
            self.watcher.watch_location(location_id)
        self._emit("library_notification", {"action": "location_relinked", "location": result})
        return result

    # ------------------------------------------------------------------
    # Scanning orchestration (async thread + cancellation + history)
    # ------------------------------------------------------------------

    def get_scan_status(self) -> dict[str, Any]:
        with self._scan_lock:
            return dict(self._scan_state)

    def start_scan(
        self,
        *,
        location_ids: list[int] | None = None,
        full_rebuild: bool = False,
        blocking: bool = False,
    ) -> dict[str, Any]:
        """Start an incremental or full-rebuild scan across selected or all enabled locations."""
        with self._scan_lock:
            if self._scan_state["running"]:
                return {"started": False, "reason": "Un scan est déjà en cours.", "status": dict(self._scan_state)}

            with self.db.session() as session:
                stmt = select(ScanLocation.id).where(ScanLocation.enabled.is_(True))
                if location_ids:
                    stmt = stmt.where(ScanLocation.id.in_(location_ids))
                target_ids = list(session.execute(stmt.order_by(ScanLocation.id)).scalars().all())

            if not target_ids:
                return {"started": False, "reason": "Aucun emplacement actif à analyser.", "status": dict(self._scan_state)}

            self._cancel_event.clear()
            scan_type = "full_rebuild" if full_rebuild else "incremental"
            self._scan_state = {
                "running": True,
                "scan_type": scan_type,
                "phase": "starting",
                "location_id": target_ids[0],
                "locations_total": len(target_ids),
                "locations_completed": 0,
                "discovered": 0,
                "processed": 0,
                "added": 0,
                "updated": 0,
                "unchanged": 0,
                "missing": 0,
                "skipped": 0,
                "duration_seconds": 0.0,
                "errors_count": 0,
                "current_path": "",
                "started_at": datetime.now(timezone.utc).isoformat(),
                "finished_at": None,
            }

            if blocking:
                self._run_scan_worker(target_ids, full_rebuild=full_rebuild)
                return {"started": True, "status": dict(self._scan_state)}

            self._scan_thread = threading.Thread(
                target=self._run_scan_worker,
                args=(target_ids, full_rebuild),
                name="musicotheque-scanner",
                daemon=True,
            )
            self._scan_thread.start()
            return {"started": True, "status": dict(self._scan_state)}

    def stop_scan(self) -> dict[str, Any]:
        with self._scan_lock:
            if not self._scan_state["running"]:
                return {"stopped": False, "reason": "Aucun scan en cours."}
            self._cancel_event.set()
            thread = self._scan_thread
        if thread is not None and thread.is_alive() and thread is not threading.current_thread():
            thread.join(timeout=5.0)
        return {"stopped": True, "status": self.get_scan_status()}

    def _run_scan_worker(self, target_ids: list[int], full_rebuild: bool) -> list[IndexSummary]:
        scanner = self.build_scanner()
        summaries: list[IndexSummary] = []

        try:
            for idx, loc_id in enumerate(target_ids):
                if self._cancel_event.is_set():
                    break

                with self._scan_lock:
                    self._scan_state["location_id"] = loc_id
                    self._scan_state["locations_completed"] = idx
                    self._scan_state["phase"] = "scanning"

                def _progress(info: dict[str, Any]) -> None:
                    with self._scan_lock:
                        self._scan_state["phase"] = info.get("phase", "scanning")
                        self._scan_state["current_path"] = info.get("current_path", "")
                        if "discovered" in info:
                            self._scan_state["discovered"] = int(info["discovered"])
                        if "processed" in info:
                            self._scan_state["processed"] = int(info["processed"])
                        snapshot = dict(self._scan_state)
                    self._emit("scan_progress", snapshot)

                summary = self.indexer.scan_location(
                    loc_id,
                    scanner,
                    full_rebuild=full_rebuild,
                    cancel_event=self._cancel_event,
                    progress_callback=_progress,
                )
                summaries.append(summary)

                with self._scan_lock:
                    self._scan_state["locations_completed"] = idx + 1
                    self._scan_state["added"] += summary.files_added
                    self._scan_state["updated"] += summary.files_updated
                    self._scan_state["unchanged"] += summary.files_unchanged
                    self._scan_state["missing"] += summary.files_missing
                    self._scan_state["skipped"] += summary.files_skipped
                    self._scan_state["duration_seconds"] = round(
                        float(self._scan_state.get("duration_seconds", 0.0)) + summary.duration_seconds, 3
                    )
                    self._scan_state["errors_count"] += summary.errors_count
        except Exception as exc:
            logger.exception("Erreur fatale lors du scan : %s", exc)
            with self._scan_lock:
                self._scan_state["errors_count"] += 1
        finally:
            final_phase = "cancelled" if self._cancel_event.is_set() else "completed"
            with self._scan_lock:
                self._scan_state["running"] = False
                self._scan_state["phase"] = final_phase
                self._scan_state["finished_at"] = datetime.now(timezone.utc).isoformat()
                final_snapshot = dict(self._scan_state)
            self._emit("scan_completed", final_snapshot)
            self._emit("library_notification", {"action": "scan_completed", **final_snapshot})
        return summaries

    def get_scan_history(self, limit: int = 50) -> list[dict[str, Any]]:
        safe_limit = max(1, min(int(limit), 200))
        with self.db.session() as session:
            rows = session.execute(
                select(ScanHistory).order_by(desc(ScanHistory.id)).limit(safe_limit)
            ).scalars().all()
            return [
                {
                    "id": row.id,
                    "location_id": row.location_id,
                    "scan_type": row.scan_type,
                    "status": row.status,
                    "started_at": row.started_at.isoformat() if row.started_at else None,
                    "finished_at": row.finished_at.isoformat() if row.finished_at else None,
                    "files_discovered": row.files_discovered,
                    "files_added": row.files_added,
                    "files_updated": row.files_updated,
                    "files_unchanged": row.files_unchanged,
                    "files_missing": row.files_missing,
                    "files_skipped": int(row.files_skipped or 0),
                    "duration_seconds": row.duration_seconds,
                    "errors_count": row.errors_count,
                    "error_summary": row.error_summary,
                }
                for row in rows
            ]

    # ------------------------------------------------------------------
    # Library queries (parameterized ORM queries only)
    # ------------------------------------------------------------------

    def _search_filter(self, search: str) -> tuple[Any, bool]:
        """Return (SQL condition, True when it is a full-text one that can be ranked)."""
        if self.db.fts_ready and (match := build_match(search)):
            condition = Track.id.in_(select(FTS.c.rowid).where(FTS.c.tracks_fts.op("MATCH")(match)))
            with self.db.session() as session:
                if session.execute(select(Track.id).where(condition).limit(1)).first() is not None:
                    return condition, True
        # No FTS5, only punctuation, or nothing starts with these letters: look inside words.
        term = "%" + search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        return (
            or_(
                Track.title.ilike(term, escape="\\"),
                Track.filename.ilike(term, escape="\\"),
                Track.artist_id.in_(select(Artist.id).where(Artist.name.ilike(term, escape="\\"))),
                Track.album_id.in_(select(Album.id).where(Album.title.ilike(term, escape="\\"))),
                Track.genre_id.in_(select(Genre.id).where(Genre.name.ilike(term, escape="\\"))),
            ),
            False,
        )

    def _track_query(
        self,
        *,
        search: str | None = None,
        artist_id: int | None = None,
        album_id: int | None = None,
        genre_id: int | None = None,
        location_id: int | None = None,
        availability: str | None = None,
        file_format: str | None = None,
        year_min: int | None = None,
        year_max: int | None = None,
        duration_min: float | None = None,
        duration_max: float | None = None,
        has_cover: bool | None = None,
        favorite_only: bool = False,
        played_only: bool = False,
        rating_min: int | None = None,
        unrated: bool = False,
        personal_tag: str | None = None,
        sort_by: str = "title",
        sort_dir: str = "asc",
    ) -> tuple[Any, Any]:
        """Return (ordered statement giving track ids, statement counting them)."""
        filters = []
        if artist_id is not None:
            filters.append(Track.artist_id == artist_id)
        if album_id is not None:
            filters.append(Track.album_id == album_id)
        if genre_id is not None:
            filters.append(Track.genre_id == genre_id)
        if location_id is not None:
            filters.append(Track.location_id == location_id)
        if availability:
            filters.append(Track.availability == availability)
        if file_format:
            filters.append(Track.file_format == file_format.lower().lstrip("."))
        if year_min is not None:
            filters.append(Track.year >= int(year_min))
        if year_max is not None:
            filters.append(Track.year <= int(year_max))
        if duration_min is not None:
            filters.append(Track.duration_seconds >= float(duration_min))
        if duration_max is not None:
            filters.append(Track.duration_seconds <= float(duration_max))
        if has_cover is True:
            filters.append(Track.has_cover.is_(True))
        elif has_cover is False:
            filters.append(or_(Track.has_cover.is_(False), Track.has_cover.is_(None)))
        if favorite_only:
            filters.append(Track.is_favorite.is_(True))
        if played_only:
            filters.append(Track.last_played_at.is_not(None))
        if rating_min is not None:
            filters.append(Track.id.in_(select(TrackDiscoveryPref.track_id).where(TrackDiscoveryPref.rating >= int(rating_min))))
        if unrated:
            filters.append(Track.id.not_in(select(TrackDiscoveryPref.track_id).where(TrackDiscoveryPref.rating.is_not(None))))
        if personal_tag:
            wanted = fold_text(personal_tag.strip())
            filters.append(has_tag(lambda tag: func.mq_fold(tag) == wanted))

        ranked = False
        if search and search.strip():
            condition, ranked = self._search_filter(search.strip())
            filters.append(condition)

        ids = select(Track.id).where(*filters)
        count = select(func.count(Track.id)).where(*filters)
        if sort_by == "relevance" and ranked:
            ids = (
                ids.join(FTS, FTS.c.rowid == Track.id)
                .where(FTS.c.tracks_fts.op("MATCH")(build_match(search.strip())))
                .order_by(FTS.c.rank, asc(Track.title), asc(Track.id))
            )
        elif sort_by == "rating":  # not rated: always last
            rating = TrackDiscoveryPref.rating
            ids = ids.outerjoin(TrackDiscoveryPref, TrackDiscoveryPref.track_id == Track.id).order_by(
                rating.is_(None), desc(rating) if sort_dir.lower() == "desc" else asc(rating), asc(Track.title), asc(Track.id)
            )
        else:
            sort_col = ALLOWED_TRACK_SORT_COLUMNS.get(sort_by, Track.title)
            ids = ids.order_by(desc(sort_col) if sort_dir.lower() == "desc" else asc(sort_col), asc(Track.id))
        return ids, count

    def get_tracks(self, *, offset: int = 0, limit: int = 50, **query: Any) -> dict[str, Any]:
        """One page of tracks. Filters and sorts: see ``_track_query``."""
        page_max = int(self.config.get("general", {}).get("page_size_max", 500))
        safe_limit = max(1, min(int(limit), page_max))
        safe_offset = max(0, int(offset))
        ids_stmt, count_stmt = self._track_query(**query)
        with self.db.session() as session:
            total = int(session.execute(count_stmt).scalar_one())
            # Ids first (index only), then the rows of this page: far pages stay fast.
            ids = list(session.execute(ids_stmt.offset(safe_offset).limit(safe_limit)).scalars())
        return {"items": self.get_tracks_by_ids(ids), "total": total, "offset": safe_offset, "limit": safe_limit}

    def get_track_ids(self, **query: Any) -> list[int]:
        """Ids of every matching track, in order (to play or select a whole list)."""
        ids_stmt, _ = self._track_query(**query)
        with self.db.session() as session:
            return [int(i) for i in session.execute(ids_stmt).scalars()]

    def rebuild_search_index(self) -> dict[str, Any]:
        return {"indexed": search_index.rebuild(self.db)}

    def _ids_matching(self, search: str, columns: str, target: Any) -> Any:
        """Artists or albums of the tracks whose given columns match (accents ignored)."""
        match = build_match(search, only=columns) if self.db.fts_ready else None
        if match is None:
            return None
        return select(target).where(
            target.is_not(None), Track.id.in_(select(FTS.c.rowid).where(FTS.c.tracks_fts.op("MATCH")(match)))
        )

    def get_track(self, track_id: int) -> dict[str, Any] | None:
        with self.db.session() as session:
            tr = session.execute(
                select(Track)
                .options(
                    joinedload(Track.artist),
                    joinedload(Track.album_artist),
                    joinedload(Track.album),
                    joinedload(Track.genre),
                    joinedload(Track.pref),
                )
                .where(Track.id == track_id)
            ).scalar_one_or_none()
            return serialize_track(tr) if tr else None

    def get_tracks_by_ids(self, track_ids: list[int]) -> list[dict[str, Any]]:
        if not track_ids:
            return []
        unique_ids = list({int(tid) for tid in track_ids})
        mapping: dict[int, dict[str, Any]] = {}
        with self.db.session() as session:
            for start in range(0, len(unique_ids), 1000):  # SQLite limits the number of parameters
                rows = session.execute(
                    select(Track)
                    .options(
                        joinedload(Track.artist),
                        joinedload(Track.album_artist),
                        joinedload(Track.album),
                        joinedload(Track.genre),
                        joinedload(Track.pref),
                    )
                    .where(Track.id.in_(unique_ids[start : start + 1000]))
                ).scalars().unique()
                mapping.update((tr.id, serialize_track(tr)) for tr in rows)
        return [mapping[tid] for tid in track_ids if tid in mapping]

    def set_track_favorite(self, track_id: int, is_favorite: bool | None = None) -> dict[str, Any] | None:
        with self.db.session(write=True) as session:
            tr = session.execute(
                select(Track)
                .options(
                    joinedload(Track.artist),
                    joinedload(Track.album_artist),
                    joinedload(Track.album),
                    joinedload(Track.genre),
                    joinedload(Track.pref),
                )
                .where(Track.id == track_id)
            ).scalar_one_or_none()
            if tr is None:
                return None
            tr.is_favorite = (not bool(tr.is_favorite)) if is_favorite is None else bool(is_favorite)
            tr.updated_at = utcnow()
            result = serialize_track(tr)
        self._emit(
            "library_notification",
            {
                "action": "favorite_updated",
                "track_id": track_id,
                "is_favorite": result["is_favorite"],
            },
        )
        return result

    def get_artists(self, *, search: str | None = None, offset: int = 0, limit: int = 100) -> dict[str, Any]:
        safe_limit = max(1, min(int(limit), 500))
        safe_offset = max(0, int(offset))
        stmt = (
            select(
                Artist.id,
                Artist.name,
                func.count(func.distinct(Track.id)).label("track_count"),
                func.count(func.distinct(Track.album_id)).label("album_count"),
            )
            .outerjoin(Track, Track.artist_id == Artist.id)
            .group_by(Artist.id)
        )
        count_stmt = select(func.count(Artist.id))
        if search and search.strip():
            term = f"%{search.strip()}%"
            condition = Artist.name.ilike(term)
            by_track = [self._ids_matching(search, "artist", Track.artist_id),
                        self._ids_matching(search, "album_artist", Track.album_artist_id)]
            condition = or_(condition, *(Artist.id.in_(ids) for ids in by_track if ids is not None))
            stmt = stmt.where(condition)
            count_stmt = count_stmt.where(condition)
        with self.db.session() as session:
            total = int(session.execute(count_stmt).scalar_one())
            rows = session.execute(
                stmt.order_by(asc(Artist.normalized_name)).offset(safe_offset).limit(safe_limit)
            ).all()
            return {
                "items": [
                    {
                        "id": r.id,
                        "name": r.name,
                        "track_count": int(r.track_count),
                        "album_count": int(r.album_count),
                    }
                    for r in rows
                ],
                "total": total,
                "offset": safe_offset,
                "limit": safe_limit,
            }

    def get_albums(
        self,
        *,
        search: str | None = None,
        artist_id: int | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> dict[str, Any]:
        safe_limit = max(1, min(int(limit), 500))
        safe_offset = max(0, int(offset))
        stmt = (
            select(
                Album.id,
                Album.title,
                Album.year,
                Album.artist_id,
                Artist.name.label("artist_name"),
                func.count(Track.id).label("track_count"),
            )
            .outerjoin(Artist, Album.artist_id == Artist.id)
            .outerjoin(Track, Track.album_id == Album.id)
            .group_by(Album.id)
        )
        count_stmt = select(func.count(Album.id))
        filters = []
        if artist_id is not None:
            filters.append(Album.artist_id == artist_id)
        if search and search.strip():
            term = f"%{search.strip()}%"
            by_track = self._ids_matching(search, "album", Track.album_id)
            condition = Album.title.ilike(term)
            filters.append(condition if by_track is None else or_(condition, Album.id.in_(by_track)))
        if filters:
            stmt = stmt.where(*filters)
            count_stmt = count_stmt.where(*filters)

        with self.db.session() as session:
            total = int(session.execute(count_stmt).scalar_one())
            rows = session.execute(
                stmt.order_by(asc(Album.normalized_title)).offset(safe_offset).limit(safe_limit)
            ).all()
            return {
                "items": [
                    {
                        "id": r.id,
                        "title": r.title,
                        "year": r.year,
                        "artist_id": r.artist_id,
                        "artist": r.artist_name,
                        "track_count": int(r.track_count),
                    }
                    for r in rows
                ],
                "total": total,
                "offset": safe_offset,
                "limit": safe_limit,
            }

    def get_album_detail(self, album_id: int) -> dict[str, Any] | None:
        with self.db.session() as session:
            row = session.execute(
                select(
                    Album.id,
                    Album.title,
                    Album.year,
                    Album.artist_id,
                    Artist.name.label("artist_name"),
                )
                .outerjoin(Artist, Album.artist_id == Artist.id)
                .where(Album.id == album_id)
            ).first()
            if row is None:
                return None
            tracks = session.execute(
                select(Track)
                .options(
                    joinedload(Track.artist),
                    joinedload(Track.album_artist),
                    joinedload(Track.album),
                    joinedload(Track.genre),
                    joinedload(Track.pref),
                )
                .where(Track.album_id == album_id)
                .order_by(asc(Track.disc_number), asc(Track.track_number), asc(Track.title))
            ).scalars().unique().all()
            return {
                "id": row.id,
                "title": row.title,
                "year": row.year,
                "artist_id": row.artist_id,
                "artist": row.artist_name,
                "track_count": len(tracks),
                "tracks": [serialize_track(tr) for tr in tracks],
            }

    def get_album_cover(self, album_id: int) -> tuple[bytes, str, str] | None:
        """Resolve authentic album cover with cache -> embedded -> folder -> None priority."""
        with self.db.session() as session:
            paths = list(
                session.execute(
                    select(Track.file_path)
                    .where(
                        Track.album_id == album_id,
                        Track.availability == FileAvailability.PRESENT.value,
                    )
                    .order_by(asc(Track.disc_number), asc(Track.track_number), asc(Track.id))
                    .limit(5)
                ).scalars().all()
            )
        return self.cover_cache.resolve_and_cache(
            album_id,
            paths,
            is_authorized=self.is_track_path_authorized,
        )

    # ------------------------------------------------------------------
    # Missing files: listing and manual purge (database rows only)
    # ------------------------------------------------------------------

    def get_missing_tracks(self, **query: Any) -> dict[str, Any]:
        return list_missing(self.db, serialize_track, **query)

    def preview_missing_purge(self, track_ids: list[int], *, include_in_playlists: bool) -> dict[str, Any]:
        return preview_purge(self.db, track_ids, include_in_playlists=include_in_playlists)

    def purge_missing_tracks(
        self, track_ids: list[int], *, confirm: bool, include_in_playlists: bool
    ) -> dict[str, Any]:
        from ..discovery.history import invalidate_discovery_cache

        result = purge_missing(
            self.db,
            track_ids,
            confirm=confirm,
            include_in_playlists=include_in_playlists,
            restore_found=lambda location_id, path: self.indexer.index_single_file(location_id, path, force=True),
        )
        if result["purged"]:
            invalidate_discovery_cache(self.db)
        if result["purged"] or result["recovered"]:
            self.notify("missing_tracks_purged", purged=result["purged"], recovered=result["recovered"])
        return result

    def get_lyrics(self, track_id: int) -> dict[str, Any]:
        """Local lyrics of a track (files beside it, tags). Raises LookupError / PermissionError."""
        with self.db.session() as session:
            path = session.execute(select(Track.file_path).where(Track.id == track_id)).scalar_one_or_none()
        if path is None:
            raise LookupError("Piste introuvable.")
        if not self.is_track_path_authorized(path):
            raise PermissionError("Accès refusé : chemin hors des emplacements autorisés.")
        return {"track_id": track_id, **find_lyrics(path, self.is_track_path_authorized)}

    def decide_gain(self, track: dict[str, Any]) -> GainDecision:
        """Normalisation gain of a track according to the current settings."""
        return self.replaygain.decide(track, self.config.get("player", {}) or {})

    def get_cover_cache_stats(self) -> dict[str, Any]:
        return self.cover_cache.get_stats()

    def purge_cover_cache(self, *, remove_all: bool = False) -> dict[str, Any]:
        valid_ids: set[int] | None = None
        if not remove_all:
            with self.db.session() as session:
                valid_ids = {int(aid) for aid in session.execute(select(Album.id)).scalars().all()}
        return self.cover_cache.purge(valid_album_ids=valid_ids, remove_all=remove_all)

    def update_track_metadata(
        self,
        track_id: int,
        patch: dict[str, Any],
        *,
        confirm_write: bool = False,
    ) -> dict[str, Any]:
        """Explicit opt-in tag editor: strictly requires confirm_write=True and authorized path."""
        if confirm_write is not True:
            raise ValueError("Confirmation explicite requise avant de modifier les tags d'un fichier audio.")

        with self.db.session() as session:
            track = session.get(Track, track_id)
            if track is None:
                raise LookupError("Piste introuvable.")
            file_path = track.file_path
            location_id = track.location_id
            old_album_id = track.album_id

        if not self.is_track_path_authorized(file_path):
            raise PermissionError("Accès refusé : fichier hors des emplacements autorisés.")

        written_fields = write_track_tags(file_path, patch, confirm_write=True)
        # Re-index strictly from disk so DB remains faithful to actual file tags.
        self.indexer.index_single_file(location_id, file_path, force=True)
        if old_album_id is not None:
            self.cover_cache.invalidate(old_album_id)
        updated = self.get_track(track_id)
        self._emit(
            "library_notification",
            {"action": "track_metadata_updated", "track_id": track_id, "fields": written_fields},
        )
        return {"track": updated, "written_fields": written_fields}

    def get_genres(self) -> list[dict[str, Any]]:
        with self.db.session() as session:
            rows = session.execute(
                select(Genre.id, Genre.name, func.count(Track.id).label("track_count"))
                .outerjoin(Track, Track.genre_id == Genre.id)
                .group_by(Genre.id)
                .order_by(asc(Genre.normalized_name))
            ).all()
            return [
                {"id": r.id, "name": r.name, "track_count": int(r.track_count)} for r in rows
            ]

    def get_stats(self) -> dict[str, Any]:
        with self.db.session() as session:
            total_tracks = int(session.execute(select(func.count(Track.id))).scalar_one())
            total_artists = int(session.execute(select(func.count(Artist.id))).scalar_one())
            total_albums = int(session.execute(select(func.count(Album.id))).scalar_one())
            total_genres = int(session.execute(select(func.count(Genre.id))).scalar_one())
            total_locations = int(session.execute(select(func.count(ScanLocation.id))).scalar_one())
            total_favorites = int(
                session.execute(
                    select(func.count(Track.id)).where(Track.is_favorite.is_(True))
                ).scalar_one()
            )
            total_playlists = int(session.execute(select(func.count(Playlist.id))).scalar_one())
            total_duration = float(
                session.execute(select(func.coalesce(func.sum(Track.duration_seconds), 0.0))).scalar_one()
            )
            total_size = int(
                session.execute(select(func.coalesce(func.sum(Track.file_size), 0))).scalar_one()
            )
            avail_rows = session.execute(
                select(Track.availability, func.count(Track.id)).group_by(Track.availability)
            ).all()
            format_rows = session.execute(
                select(Track.file_format, func.count(Track.id)).group_by(Track.file_format)
            ).all()
            return {
                "total_tracks": total_tracks,
                "total_artists": total_artists,
                "total_albums": total_albums,
                "total_genres": total_genres,
                "total_locations": total_locations,
                "total_favorites": total_favorites,
                "total_playlists": total_playlists,
                "total_duration_seconds": round(total_duration, 2),
                "total_size_bytes": total_size,
                "availability": {str(k): int(v) for k, v in avail_rows},
                "formats": {str(k): int(v) for k, v in format_rows},
                "watcher": self.watcher.get_status(),
            }

    def record_play(self, track_id: int) -> None:
        with self.db.session(write=True) as session:
            track = session.get(Track, track_id)
            if track is not None:
                track.play_count += 1
                track.last_played_at = utcnow()
        # A separate, light event: a listen must not reload the whole library on screen.
        self._emit("track_played", {"track_id": track_id})

    def sync_setting_to_db(self, key: str, value: Any, description: str | None = None) -> None:
        import json

        with self.db.session(write=True) as session:
            row = session.get(ApplicationSetting, key)
            serialized = json.dumps(value, ensure_ascii=False)
            if row is None:
                session.add(ApplicationSetting(key=key, value_json=serialized, description=description))
            else:
                row.value_json = serialized
                if description is not None:
                    row.description = description
                row.updated_at = utcnow()

    def load_setting_from_db(self, key: str, default: Any = None) -> Any:
        import json

        with self.db.session() as session:
            row = session.get(ApplicationSetting, key)
            if row is None:
                return default
            try:
                return json.loads(row.value_json)
            except (json.JSONDecodeError, TypeError):
                return default


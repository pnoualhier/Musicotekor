"""Manual purge of library entries whose audio file no longer exists.

Only SQLite rows are ever deleted here, on an explicit user request. No file is removed, and
nothing in the application calls the purge by itself.
"""

from __future__ import annotations

import os
from typing import Any, Callable, Iterable

from sqlalchemy import asc, delete, desc, func, or_, select
from sqlalchemy.orm import joinedload

from ..database.backup import backup_sqlite_file
from ..database.database import DatabaseManager
from ..database.models import (
    Artist,
    CultureTrackLink,
    FileAvailability,
    ListeningHistory,
    Playlist,
    PlaylistTrack,
    ScanLocation,
    Track,
    TrackDiscoveryPref,
)
from ..utils.logger import get_logger
from .indexer import assess_location_status

logger = get_logger("core.missing_tracks")

MISSING = FileAvailability.MISSING.value
PRESENT = FileAvailability.PRESENT.value
MAX_PURGE = 100_000
_CHUNK = 500


def _chunks(ids: list[int]) -> Iterable[list[int]]:
    for i in range(0, len(ids), _CHUNK):
        yield ids[i : i + _CHUNK]


def _count_by_track(session: Any, column: Any, ids: list[int]) -> dict[int, int]:
    counts: dict[int, int] = {}
    for chunk in _chunks(ids):
        for tid, n in session.execute(select(column, func.count()).where(column.in_(chunk)).group_by(column)):
            counts[int(tid)] = int(n)
    return counts


def list_missing(
    db: DatabaseManager,
    serialize: Callable[[Track], dict[str, Any]],
    *,
    search: str | None = None,
    location_id: int | None = None,
    playlist_filter: str = "all",
    offset: int = 0,
    limit: int = 100,
) -> dict[str, Any]:
    """List purgeable entries, and count the merely unreachable ones (unplugged drive, no access)."""
    in_playlist = select(PlaylistTrack.track_id)
    filters = [Track.availability == MISSING]
    if location_id is not None:
        filters.append(Track.location_id == location_id)
    if playlist_filter == "in_playlist":
        filters.append(Track.id.in_(in_playlist))
    elif playlist_filter == "not_in_playlist":
        filters.append(Track.id.not_in(in_playlist))
    if search and search.strip():
        escaped = search.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        term = f"%{escaped}%"
        filters.append(
            or_(
                Track.title.ilike(term, escape="\\"),
                Track.file_path.ilike(term, escape="\\"),
                Track.artist_id.in_(select(Artist.id).where(Artist.name.ilike(term, escape="\\"))),
            )
        )
    with db.session() as session:
        total = int(session.execute(select(func.count(Track.id)).where(*filters)).scalar_one())
        tracks = session.execute(
            select(Track)
            .options(
                joinedload(Track.artist), joinedload(Track.album_artist),
                joinedload(Track.album), joinedload(Track.genre), joinedload(Track.pref),
            )
            .where(*filters)
            .order_by(desc(Track.missing_since), asc(Track.file_path))
            .offset(max(0, offset))
            .limit(max(1, min(limit, 500)))
        ).scalars().unique().all()
        ids = [t.id for t in tracks]
        playlists = _count_by_track(session, PlaylistTrack.track_id, ids)
        listens = _count_by_track(session, ListeningHistory.track_id, ids)
        by_status = dict(
            session.execute(select(Track.availability, func.count(Track.id)).group_by(Track.availability)).all()
        )
        return {
            "items": [
                {**serialize(t), "playlist_entries": playlists.get(t.id, 0), "history_entries": listens.get(t.id, 0)}
                for t in tracks
            ],
            "total": total,
            "offset": max(0, offset),
            "limit": max(1, min(limit, 500)),
            "missing_total": int(by_status.get(MISSING, 0)),
            "unreachable_total": sum(
                int(by_status.get(s, 0))
                for s in (FileAvailability.DISCONNECTED.value, FileAvailability.INACCESSIBLE.value)
            ),
        }


def _classify(db: DatabaseManager, track_ids: list[int], include_in_playlists: bool) -> dict[str, Any]:
    """Re-check each requested entry against the database and the disk, right now."""
    groups: dict[str, Any] = {"purgeable": [], "found_again": [], "in_playlists": [], "refused": []}
    with db.session() as session:
        online: dict[int, bool] = {}
        rows: dict[int, tuple[str, int, str]] = {}
        for chunk in _chunks(track_ids):
            for tid, path, loc, status in session.execute(
                select(Track.id, Track.file_path, Track.location_id, Track.availability).where(Track.id.in_(chunk))
            ):
                rows[int(tid)] = (path, loc, status)
        in_playlists = _count_by_track(session, PlaylistTrack.track_id, list(rows))
        for tid in track_ids:
            row = rows.get(tid)
            if row is None or row[2] != MISSING:
                groups["refused"].append(tid)
                continue
            path, loc_id, _ = row
            if loc_id not in online:
                location = session.get(ScanLocation, loc_id)
                online[loc_id] = location is not None and assess_location_status(location)[0] == PRESENT
            if not online[loc_id]:
                groups["refused"].append(tid)  # the whole drive is away: a temporary absence
            elif os.path.lexists(path):
                groups["found_again"].append((tid, loc_id, path))
            elif tid in in_playlists and not include_in_playlists:
                groups["in_playlists"].append(tid)
            else:
                groups["purgeable"].append(tid)
    return groups


def _consequences(session: Any, ids: list[int]) -> dict[str, Any]:
    playlist_entries = history = culture_links = favorites = personal = 0
    names: set[str] = set()
    for chunk in _chunks(ids):
        playlist_entries += int(
            session.execute(select(func.count(PlaylistTrack.id)).where(PlaylistTrack.track_id.in_(chunk))).scalar_one()
        )
        names.update(
            session.execute(
                select(Playlist.name).join(PlaylistTrack, PlaylistTrack.playlist_id == Playlist.id)
                .where(PlaylistTrack.track_id.in_(chunk)).distinct()
            ).scalars()
        )
        history += int(
            session.execute(
                select(func.count(ListeningHistory.id)).where(ListeningHistory.track_id.in_(chunk))
            ).scalar_one()
        )
        culture_links += int(
            session.execute(
                select(func.count(CultureTrackLink.id)).where(CultureTrackLink.track_id.in_(chunk))
            ).scalar_one()
        )
        favorites += int(
            session.execute(
                select(func.count(Track.id)).where(Track.id.in_(chunk), Track.is_favorite.is_(True))
            ).scalar_one()
        )
        personal += int(
            session.execute(
                select(func.count(TrackDiscoveryPref.track_id)).where(
                    TrackDiscoveryPref.track_id.in_(chunk),
                    or_(
                        TrackDiscoveryPref.rating.is_not(None),
                        TrackDiscoveryPref.notes.is_not(None),
                        func.coalesce(TrackDiscoveryPref.mood_tags_json, "[]") != "[]",
                    ),
                )
            ).scalar_one()
        )
    return {
        "playlist_entries": playlist_entries,
        "playlists": sorted(names),
        "history_entries": history,
        "culture_links": culture_links,
        "favorites": favorites,
        "personal": personal,
    }


def preview_purge(db: DatabaseManager, track_ids: list[int], *, include_in_playlists: bool = False) -> dict[str, Any]:
    """Say exactly what a purge would do, without changing anything."""
    ids = list(dict.fromkeys(int(t) for t in track_ids))[:MAX_PURGE]
    groups = _classify(db, ids, include_in_playlists)
    with db.session() as session:
        consequences = _consequences(session, groups["purgeable"])
    return {
        "requested": len(ids),
        "purgeable": len(groups["purgeable"]),
        "found_again": len(groups["found_again"]),
        "kept_in_playlists": len(groups["in_playlists"]),
        "refused": len(groups["refused"]),
        "consequences": consequences,
    }


def purge_missing(
    db: DatabaseManager,
    track_ids: list[int],
    *,
    confirm: bool = False,
    include_in_playlists: bool = False,
    restore_found: Callable[[int, str], Any] | None = None,
) -> dict[str, Any]:
    """Delete the selected missing entries from SQLite, after a safety backup. Never touches files."""
    if confirm is not True:
        raise ValueError("Confirmation explicite requise avant de retirer des morceaux de la bibliothèque.")
    ids = list(dict.fromkeys(int(t) for t in track_ids))[:MAX_PURGE]
    groups = _classify(db, ids, include_in_playlists)

    # A file that came back is not purged: its entry simply becomes available again.
    recovered = 0
    for _tid, location_id, path in groups["found_again"]:
        if restore_found is not None and restore_found(location_id, path) in ("added", "updated", "unchanged"):
            recovered += 1

    purged: list[int] = []
    consequences: dict[str, Any] = {}
    backup: dict[str, Any] | None = None
    if groups["purgeable"]:
        backup = backup_sqlite_file(db.db_path, label="pre-purge")
        with db.session(write=True) as session:
            consequences = _consequences(session, groups["purgeable"])
            for chunk in _chunks(groups["purgeable"]):
                # The status is part of the DELETE: an entry restored by a scan meanwhile is kept.
                purged.extend(
                    session.execute(
                        delete(Track).where(Track.id.in_(chunk), Track.availability == MISSING).returning(Track.id)
                    ).scalars()
                )
        logger.info("Purge manuelle : %d entrée(s) retirée(s) de la base, aucun fichier supprimé.", len(purged))
    return {
        "purged": len(purged),
        "purged_ids": purged,
        "recovered": recovered,
        "kept_in_playlists": len(groups["in_playlists"]),
        "refused": len(groups["refused"]),
        "consequences": consequences,
        "backup": backup["filename"] if backup else None,
        "files_deleted": 0,
    }

"""Reliable local listening history and per-track discovery preferences."""

from __future__ import annotations

import json
from datetime import date, datetime, timezone
from typing import Any, Iterator

from sqlalchemy import func, or_, select
from sqlalchemy.orm import joinedload

from ..core.personal import MAX_NOTE_LENGTH, clean_tags, parse_tags
from ..database.database import DatabaseManager
from ..database.models import (
    Album,
    Artist,
    DiscoveryCache,
    ListeningHistory,
    Track,
    TrackDiscoveryPref,
    utcnow,
)
from ..utils.text_fold import fold_text
from .periods import resolve

SIGNIFICANT_SECONDS = 30.0
SIGNIFICANT_RATIO = 0.5
COMPLETED_RATIO = 0.85


def compute_session_flags(
    listened_seconds: float,
    duration_seconds: float | None,
    requested_status: str | None = None,
) -> tuple[bool, str]:
    """Distinguish a meaningful listen from a brief start/skip."""
    listened = max(0.0, float(listened_seconds or 0.0))
    dur = float(duration_seconds) if duration_seconds and duration_seconds > 0 else None

    if requested_status == "completed" or (dur is not None and listened >= dur * COMPLETED_RATIO):
        status = "completed"
    elif listened < 5.0:
        status = "skipped"
    else:
        status = "interrupted"

    is_significant = bool(
        listened >= SIGNIFICANT_SECONDS or (dur is not None and listened >= dur * SIGNIFICANT_RATIO and listened >= 3.0)
    )
    if status == "completed" and listened > 0:
        is_significant = True
    return is_significant, status


def invalidate_discovery_cache(db: DatabaseManager, prefix: str | None = None) -> None:
    """Clear cached stats/recommendations after data changes."""
    with db.session(write=True) as session:
        if prefix:
            rows = session.execute(
                select(DiscoveryCache).where(DiscoveryCache.cache_key.like(f"{prefix}%"))
            ).scalars().all()
            for r in rows:
                session.delete(r)
        else:
            for r in session.execute(select(DiscoveryCache)).scalars().all():
                session.delete(r)


def serialize_track_compact(track: Track | None) -> dict[str, Any] | None:
    if track is None:
        return None
    return {
        "id": track.id,
        "location_id": track.location_id,
        "file_path": track.file_path,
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
        "disc_number": track.disc_number,
        "duration_seconds": track.duration_seconds,
        "bitrate_kbps": track.bitrate_kbps,
        "sample_rate_hz": track.sample_rate_hz,
        "channels": track.channels,
        "metadata_error": track.metadata_error,
        "availability": track.availability,
        "is_favorite": track.is_favorite,
        "play_count": track.play_count,
        "last_played_at": track.last_played_at.isoformat() if track.last_played_at else None,
        "indexed_at": track.indexed_at.isoformat() if track.indexed_at else None,
        "updated_at": track.updated_at.isoformat() if track.updated_at else None,
        "missing_since": track.missing_since.isoformat() if track.missing_since else None,
    }


def record_listening_session(
    db: DatabaseManager,
    *,
    track_id: int,
    listened_seconds: float,
    end_position_seconds: float = 0.0,
    source: str = "library",
    status: str | None = None,
    started_at: datetime | None = None,
    ended_at: datetime | None = None,
    duration_seconds: float | None = None,
) -> dict[str, Any] | None:
    """Persist a finished playback session and update play counters when meaningful."""
    clean_source = (source or "library").strip()[:64]
    now = utcnow()
    s_at = started_at or now
    e_at = ended_at or now

    with db.session(write=True) as session:
        track = session.get(Track, track_id)
        if track is None:
            return None

        dur = duration_seconds if duration_seconds and duration_seconds > 0 else track.duration_seconds
        pref = session.get(TrackDiscoveryPref, track_id)
        excluded = bool(pref.exclude_from_stats) if pref else False
        is_sig, final_status = compute_session_flags(listened_seconds, dur, status)

        entry = ListeningHistory(
            track_id=track_id,
            started_at=s_at,
            ended_at=e_at,
            listened_seconds=round(max(0.0, float(listened_seconds or 0.0)), 2),
            duration_seconds=round(float(dur), 2) if dur else None,
            end_position_seconds=round(max(0.0, float(end_position_seconds or 0.0)), 2),
            source=clean_source,
            status=final_status,
            is_significant=is_sig,
            excluded_from_stats=excluded,
        )
        session.add(entry)
        session.flush()

        # Update last_played_at only if meaningful or not yet set.
        if is_sig:
            track.last_played_at = e_at

        result = {
            "id": entry.id,
            "track_id": entry.track_id,
            "started_at": entry.started_at.isoformat(),
            "ended_at": entry.ended_at.isoformat() if entry.ended_at else None,
            "listened_seconds": entry.listened_seconds,
            "duration_seconds": entry.duration_seconds,
            "end_position_seconds": entry.end_position_seconds,
            "source": entry.source,
            "status": entry.status,
            "is_significant": entry.is_significant,
            "excluded_from_stats": entry.excluded_from_stats,
        }

    invalidate_discovery_cache(db)
    return result


SORTS = ("started_at", "title", "artist", "listened_seconds", "source")


def _entry(row: ListeningHistory) -> dict[str, Any]:
    return {
        "id": row.id,
        "track_id": row.track_id,
        "started_at": row.started_at.isoformat(),
        "ended_at": row.ended_at.isoformat() if row.ended_at else None,
        "listened_seconds": row.listened_seconds,
        "duration_seconds": row.duration_seconds,
        "end_position_seconds": row.end_position_seconds,
        "source": row.source,
        "status": row.status,
        "is_significant": row.is_significant,
        "excluded_from_stats": row.excluded_from_stats,
    }


def _history_conditions(
    *,
    artist_id: int | None = None,
    album_id: int | None = None,
    source: str | None = None,
    status: str | None = None,
    search: str | None = None,
    period: str | None = None,
    start: date | None = None,
    end: date | None = None,
    significant_only: bool = False,
) -> list[Any]:
    conditions: list[Any] = []
    if artist_id is not None:
        conditions.append(Track.artist_id == artist_id)
    if album_id is not None:
        conditions.append(Track.album_id == album_id)
    if source:
        conditions.append(ListeningHistory.source == source)
    if status:
        conditions.append(ListeningHistory.status == status)
    if significant_only:
        conditions.append(ListeningHistory.is_significant.is_(True))
    bounds = resolve(period, start, end)
    if bounds.start is not None:
        conditions.append(ListeningHistory.started_at >= bounds.start)
    if bounds.end is not None:
        conditions.append(ListeningHistory.started_at < bounds.end)
    for word in fold_text(search).split()[:10]:  # every word, in the title, the artist or the album
        conditions.append(
            or_(*(func.instr(func.mq_fold(column), word) > 0 for column in (Track.title, Artist.name, Album.title)))
        )
    return conditions


def _history_query(conditions: list[Any], *columns: Any) -> Any:
    return (
        select(*columns)
        .join(Track, ListeningHistory.track_id == Track.id)
        .outerjoin(Artist, Track.artist_id == Artist.id)
        .outerjoin(Album, Track.album_id == Album.id)
        .where(*conditions)
    )


def _history_order(sort_by: str, sort_dir: str) -> list[Any]:
    column = {
        "title": func.mq_fold(Track.title),
        "artist": func.mq_fold(Artist.name),
        "listened_seconds": ListeningHistory.listened_seconds,
        "source": ListeningHistory.source,
    }.get(sort_by, ListeningHistory.started_at)
    order = [column.asc() if sort_dir == "asc" else column.desc()]
    if sort_by in SORTS[1:]:
        order.append(ListeningHistory.started_at.desc())
    return [*order, ListeningHistory.id.asc() if sort_by == "started_at" and sort_dir == "asc" else ListeningHistory.id.desc()]


def list_history(
    db: DatabaseManager,
    *,
    sort_by: str = "started_at",
    sort_dir: str = "desc",
    offset: int = 0,
    limit: int = 50,
    **filters: Any,
) -> dict[str, Any]:
    """One page of the history. Raises ``PeriodError`` for impossible dates."""
    conditions = _history_conditions(**filters)
    with db.session() as session:
        total = int(session.execute(_history_query(conditions, func.count(ListeningHistory.id))).scalar_one() or 0)
        rows = (
            session.execute(
                _history_query(conditions, ListeningHistory)
                .options(
                    joinedload(ListeningHistory.track).joinedload(Track.artist),
                    joinedload(ListeningHistory.track).joinedload(Track.album),
                    joinedload(ListeningHistory.track).joinedload(Track.genre),
                    joinedload(ListeningHistory.track).joinedload(Track.album_artist),
                )
                .order_by(*_history_order(sort_by, sort_dir))
                .offset(max(0, offset))
                .limit(max(1, min(limit, 200)))
            )
            .scalars()
            .unique()
            .all()
        )
        items = [{**_entry(row), "track": serialize_track_compact(row.track)} for row in rows]
        return {"items": items, "total": total, "offset": offset, "limit": limit}


def iter_history(db: DatabaseManager, **filters: Any) -> Iterator[dict[str, Any]]:
    """Every matching session, oldest first, for the export: never held in memory as a whole."""
    conditions = _history_conditions(**filters)
    with db.session() as session:
        query = _history_query(
            conditions,
            ListeningHistory.started_at, Track.title, Artist.name.label("artist"), Album.title.label("album"),
            ListeningHistory.listened_seconds, ListeningHistory.duration_seconds, ListeningHistory.source,
            ListeningHistory.status, ListeningHistory.is_significant, ListeningHistory.excluded_from_stats,
        ).order_by(ListeningHistory.started_at, ListeningHistory.id)
        for row in session.execute(query.execution_options(yield_per=1000)).mappings():
            started = row["started_at"]
            started = started if started.tzinfo else started.replace(tzinfo=timezone.utc)
            yield {
                "started_at": started.astimezone().isoformat(timespec="seconds"),
                **{key: value for key, value in row.items() if key != "started_at"},
            }


def delete_history_entry(db: DatabaseManager, entry_id: int) -> bool:
    with db.session(write=True) as session:
        row = session.get(ListeningHistory, entry_id)
        if row is None:
            return False
        session.delete(row)
    invalidate_discovery_cache(db)
    return True


def set_history_excluded(db: DatabaseManager, entry_id: int, excluded: bool) -> dict[str, Any] | None:
    with db.session(write=True) as session:
        row = session.get(ListeningHistory, entry_id)
        if row is None:
            return None
        row.excluded_from_stats = bool(excluded)
        out = {"id": row.id, "excluded_from_stats": row.excluded_from_stats}
    invalidate_discovery_cache(db)
    return out


def get_track_pref(db: DatabaseManager, track_id: int) -> dict[str, Any]:
    with db.session() as session:
        pref = session.get(TrackDiscoveryPref, track_id)
        if pref is None:
            return {
                "track_id": track_id,
                "rating": None,
                "mood_tags": [],
                "radio_excluded": False,
                "exclude_from_stats": False,
                "notes": None,
            }
        return {
            "track_id": pref.track_id,
            "rating": pref.rating,
            "mood_tags": parse_tags(pref.mood_tags_json),
            "radio_excluded": pref.radio_excluded,
            "exclude_from_stats": pref.exclude_from_stats,
            "notes": pref.notes,
        }


def update_track_pref(
    db: DatabaseManager,
    track_id: int,
    *,
    rating: int | None = None,
    mood_tags: list[str] | None = None,
    radio_excluded: bool | None = None,
    exclude_from_stats: bool | None = None,
    notes: str | None = None,
    clear_rating: bool = False,
) -> dict[str, Any] | None:
    with db.session(write=True) as session:
        if session.get(Track, track_id) is None:
            return None
        pref = session.get(TrackDiscoveryPref, track_id)
        if pref is None:
            pref = TrackDiscoveryPref(track_id=track_id, updated_at=utcnow())
            session.add(pref)

        if clear_rating:
            pref.rating = None
        elif rating is not None:
            pref.rating = max(1, min(int(rating), 5))
        if mood_tags is not None:
            pref.mood_tags_json = json.dumps(clean_tags(mood_tags), ensure_ascii=False)
        if radio_excluded is not None:
            pref.radio_excluded = bool(radio_excluded)
        if exclude_from_stats is not None:
            pref.exclude_from_stats = bool(exclude_from_stats)
            # Propagate exclusion flag to existing history rows for this track.
            hist_rows = session.execute(
                select(ListeningHistory).where(ListeningHistory.track_id == track_id)
            ).scalars().all()
            for h in hist_rows:
                h.excluded_from_stats = bool(exclude_from_stats)
        if notes is not None:
            pref.notes = notes.strip()[:MAX_NOTE_LENGTH] or None
        pref.updated_at = utcnow()
        session.flush()

        out = {
            "track_id": pref.track_id,
            "rating": pref.rating,
            "mood_tags": parse_tags(pref.mood_tags_json),
            "radio_excluded": pref.radio_excluded,
            "exclude_from_stats": pref.exclude_from_stats,
            "notes": pref.notes,
        }
    invalidate_discovery_cache(db)
    return out

"""Real-data musical statistics with lightweight SQLite caching."""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import joinedload

from ..database.database import DatabaseManager
from ..database.models import (
    Album,
    Artist,
    CultureSong,
    CultureTrackLink,
    DiscoveryCache,
    Genre,
    ListeningHistory,
    Track,
    TrackDiscoveryPref,
    utcnow,
)

CACHE_TTL_SECONDS = 30.0


def _cutoff_for_period(period: str) -> datetime | None:
    now = datetime.now(timezone.utc)
    if period == "day":
        return now - timedelta(days=1)
    if period == "week":
        return now - timedelta(days=7)
    if period == "month":
        return now - timedelta(days=30)
    if period == "year":
        return now - timedelta(days=365)
    return None


def _read_cache(db: DatabaseManager, key: str) -> dict[str, Any] | None:
    with db.session() as session:
        row = session.get(DiscoveryCache, key)
        if row is None:
            return None
        ts = row.computed_at
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
        if (datetime.now(timezone.utc) - ts).total_seconds() > CACHE_TTL_SECONDS:
            return None
        try:
            return json.loads(row.payload_json)
        except Exception:
            return None


def _write_cache(db: DatabaseManager, key: str, payload: dict[str, Any]) -> None:
    with db.session(write=True) as session:
        row = session.get(DiscoveryCache, key)
        encoded = json.dumps(payload, ensure_ascii=False)
        if row is None:
            session.add(DiscoveryCache(cache_key=key, payload_json=encoded, computed_at=utcnow()))
        else:
            row.payload_json = encoded
            row.computed_at = utcnow()


def compute_discovery_stats(db: DatabaseManager, *, period: str = "all", use_cache: bool = True) -> dict[str, Any]:
    """Compute general, listening, and discovery statistics strictly from local SQLite records."""
    clean_period = period if period in {"day", "week", "month", "year", "all"} else "all"
    cache_key = f"stats:{clean_period}"
    if use_cache:
        cached = _read_cache(db, cache_key)
        if cached is not None:
            return cached

    cutoff = _cutoff_for_period(clean_period)
    now = datetime.now(timezone.utc)
    discovery_cutoff = now - timedelta(days=30)

    with db.session() as session:
        # General library totals
        total_tracks = int(session.execute(select(func.count(Track.id))).scalar_one() or 0)
        present_tracks = int(
            session.execute(
                select(func.count(Track.id)).where(Track.availability == "present")
            ).scalar_one()
            or 0
        )
        total_artists = int(session.execute(select(func.count(Artist.id))).scalar_one() or 0)
        total_albums = int(session.execute(select(func.count(Album.id))).scalar_one() or 0)
        total_genres = int(session.execute(select(func.count(Genre.id))).scalar_one() or 0)
        total_duration = float(
            session.execute(select(func.coalesce(func.sum(Track.duration_seconds), 0.0))).scalar_one() or 0.0
        )
        total_size_bytes = int(
            session.execute(select(func.coalesce(func.sum(Track.file_size), 0))).scalar_one() or 0
        )

        # Excluded tracks
        excluded_track_ids = {
            r[0]
            for r in session.execute(
                select(TrackDiscoveryPref.track_id).where(TrackDiscoveryPref.exclude_from_stats.is_(True))
            ).all()
        }

        # History rows for requested period (significant & not excluded)
        hist_stmt = (
            select(ListeningHistory)
            .join(Track, ListeningHistory.track_id == Track.id)
            .options(
                joinedload(ListeningHistory.track).joinedload(Track.artist),
                joinedload(ListeningHistory.track).joinedload(Track.album),
                joinedload(ListeningHistory.track).joinedload(Track.genre),
                joinedload(ListeningHistory.track).joinedload(Track.album_artist),
            )
            .where(
                ListeningHistory.is_significant.is_(True),
                ListeningHistory.excluded_from_stats.is_(False),
            )
        )
        if cutoff is not None:
            hist_stmt = hist_stmt.where(ListeningHistory.started_at >= cutoff)
        history_rows = session.execute(hist_stmt).scalars().unique().all()

        # Also all-time history summary for discovery progress
        all_listened_ids = {
            r[0]
            for r in session.execute(
                select(ListeningHistory.track_id)
                .where(
                    ListeningHistory.is_significant.is_(True),
                    ListeningHistory.excluded_from_stats.is_(False),
                )
                .distinct()
            ).all()
        }
        # Fallback: also consider tracks with play_count > 0 from before Migration 004
        playcount_ids = {
            r[0]
            for r in session.execute(
                select(Track.id).where(Track.play_count > 0)
            ).all()
        }
        ever_listened_ids = (all_listened_ids | playcount_ids) - excluded_track_ids

        # Aggregate listening metrics
        total_listened_seconds = 0.0
        artist_seconds: dict[int, float] = defaultdict(float)
        artist_plays: Counter[int] = Counter()
        artist_names: dict[int, str] = {}

        album_seconds: dict[int, float] = defaultdict(float)
        album_plays: Counter[int] = Counter()
        album_meta: dict[int, dict[str, Any]] = {}

        track_seconds: dict[int, float] = defaultdict(float)
        track_plays: Counter[int] = Counter()
        track_meta: dict[int, dict[str, Any]] = {}

        genre_seconds: dict[str, float] = defaultdict(float)
        genre_plays: Counter[str] = Counter()

        decade_seconds: dict[str, float] = defaultdict(float)
        decade_plays: Counter[str] = Counter()

        timeline_buckets: dict[str, float] = defaultdict(float)
        timeline_counts: Counter[str] = Counter()

        recent_discovery_track_ids: set[int] = set()
        recent_styles: set[str] = set()

        for row in history_rows:
            if row.track_id in excluded_track_ids or row.track is None:
                continue
            tr = row.track
            secs = float(row.listened_seconds or 0.0)
            total_listened_seconds += secs

            track_seconds[tr.id] += secs
            track_plays[tr.id] += 1
            if tr.id not in track_meta:
                track_meta[tr.id] = {
                    "id": tr.id,
                    "title": tr.title,
                    "artist": tr.artist.name if tr.artist else None,
                    "album": tr.album.title if tr.album else None,
                    "year": tr.year,
                    "is_favorite": tr.is_favorite,
                }

            if tr.artist_id and tr.artist:
                artist_seconds[tr.artist_id] += secs
                artist_plays[tr.artist_id] += 1
                artist_names[tr.artist_id] = tr.artist.name

            if tr.album_id and tr.album:
                album_seconds[tr.album_id] += secs
                album_plays[tr.album_id] += 1
                if tr.album_id not in album_meta:
                    album_meta[tr.album_id] = {
                        "id": tr.album_id,
                        "title": tr.album.title,
                        "artist": tr.artist.name if tr.artist else None,
                        "year": tr.album.year,
                    }

            if tr.genre and tr.genre.name:
                genre_seconds[tr.genre.name] += secs
                genre_plays[tr.genre.name] += 1

            if tr.year and 1900 <= tr.year <= 2100:
                dec = f"{(tr.year // 10) * 10}s"
                decade_seconds[dec] += secs
                decade_plays[dec] += 1

            started = row.started_at
            if started.tzinfo is None:
                started = started.replace(tzinfo=timezone.utc)
            if clean_period == "day":
                bucket = started.strftime("%Y-%m-%d %Hh")
            elif clean_period in {"week", "month"}:
                bucket = started.strftime("%Y-%m-%d")
            else:
                bucket = started.strftime("%Y-%m")
            timeline_buckets[bucket] += secs
            timeline_counts[bucket] += 1

            if started >= discovery_cutoff:
                recent_discovery_track_ids.add(tr.id)
                if tr.genre and tr.genre.name:
                    recent_styles.add(tr.genre.name)

        # Cultural styles for listened tracks
        if recent_discovery_track_ids:
            cs_styles = session.execute(
                select(CultureSong.style)
                .join(CultureTrackLink, CultureTrackLink.culture_song_id == CultureSong.id)
                .where(
                    CultureTrackLink.track_id.in_(recent_discovery_track_ids),
                    CultureTrackLink.confidence_level.in_(("certain", "probable", "manual_confirmed")),
                    CultureSong.style.is_not(None),
                )
                .distinct()
            ).all()
            for (st,) in cs_styles:
                if st:
                    recent_styles.add(st)

        # Discovery coverage
        listened_artist_ids = {
            r[0]
            for r in session.execute(
                select(Track.artist_id)
                .where(Track.id.in_(ever_listened_ids), Track.artist_id.is_not(None))
                .distinct()
            ).all()
        } if ever_listened_ids else set()
        listened_album_ids = {
            r[0]
            for r in session.execute(
                select(Track.album_id)
                .where(Track.id.in_(ever_listened_ids), Track.album_id.is_not(None))
                .distinct()
            ).all()
        } if ever_listened_ids else set()

        unexplored_artists = max(0, total_artists - len(listened_artist_ids))
        unexplored_albums = max(0, total_albums - len(listened_album_ids))
        explored_pct = round((len(ever_listened_ids) / total_tracks) * 100.0, 1) if total_tracks > 0 else 0.0

        # Library decade distribution (even before listening)
        lib_decades: Counter[str] = Counter()
        for (yr,) in session.execute(select(Track.year).where(Track.year.is_not(None))).all():
            if yr and 1900 <= yr <= 2100:
                lib_decades[f"{(yr // 10) * 10}s"] += 1

        # Top lists
        top_artists = [
            {
                "id": aid,
                "name": artist_names[aid],
                "plays": artist_plays[aid],
                "listened_seconds": round(secs, 1),
            }
            for aid, secs in sorted(artist_seconds.items(), key=lambda x: (-artist_plays[x[0]], -x[1]))[:10]
        ]
        top_albums = [
            {
                **album_meta[alid],
                "plays": album_plays[alid],
                "listened_seconds": round(secs, 1),
            }
            for alid, secs in sorted(album_seconds.items(), key=lambda x: (-album_plays[x[0]], -x[1]))[:10]
        ]
        top_tracks = [
            {
                **track_meta[tid],
                "plays": track_plays[tid],
                "listened_seconds": round(secs, 1),
            }
            for tid, secs in sorted(track_seconds.items(), key=lambda x: (-track_plays[x[0]], -x[1]))[:10]
        ]
        top_genres = [
            {
                "name": name,
                "plays": genre_plays[name],
                "listened_seconds": round(secs, 1),
            }
            for name, secs in sorted(genre_seconds.items(), key=lambda x: (-genre_plays[x[0]], -x[1]))[:10]
        ]
        top_decades = [
            {
                "decade": dec,
                "plays": decade_plays[dec],
                "listened_seconds": round(secs, 1),
                "library_tracks": lib_decades.get(dec, 0),
            }
            for dec, secs in sorted(decade_seconds.items(), key=lambda x: x[0])
        ]
        activity = [
            {
                "bucket": b,
                "listened_seconds": round(timeline_buckets[b], 1),
                "plays": timeline_counts[b],
            }
            for b in sorted(timeline_buckets.keys())
        ]

        payload: dict[str, Any] = {
            "period": clean_period,
            "general": {
                "total_tracks": total_tracks,
                "present_tracks": present_tracks,
                "total_artists": total_artists,
                "total_albums": total_albums,
                "total_genres": total_genres,
                "total_duration_seconds": round(total_duration, 1),
                "total_size_bytes": total_size_bytes,
                "listened_tracks_count": len(ever_listened_ids),
                "total_listened_seconds": round(total_listened_seconds, 1),
                "significant_sessions": len(history_rows),
            },
            "listening": {
                "top_artists": top_artists,
                "top_albums": top_albums,
                "top_tracks": top_tracks,
                "top_genres": top_genres,
                "top_decades": top_decades,
                "activity": activity,
            },
            "discovery": {
                "explored_tracks": len(ever_listened_ids),
                "unexplored_tracks": max(0, total_tracks - len(ever_listened_ids)),
                "explored_percentage": explored_pct,
                "unexplored_artists": unexplored_artists,
                "unexplored_albums": unexplored_albums,
                "recently_discovered_tracks": len(recent_discovery_track_ids),
                "recent_styles_explored": sorted(recent_styles)[:12],
                "library_decades": [
                    {"decade": dec, "track_count": cnt}
                    for dec, cnt in sorted(lib_decades.items())
                ],
            },
        }

    if use_cache:
        _write_cache(db, cache_key, payload)
    return payload

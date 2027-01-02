"""Listening statistics, computed by SQLite from the recorded sessions, with a short cache.

A session counts when it is significant (see ``history.compute_session_flags``) and when neither it nor its
track was excluded by the user. Nothing is estimated: without any listen, every figure is zero.
"""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone
from typing import Any

from sqlalchemy import Integer, and_, func, or_, select
from sqlalchemy.orm import Session

from ..core.personal import list_tags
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
from . import periods

CACHE_TTL_SECONDS = 30.0
TOP = 10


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


def _utc(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def counted_sessions() -> list[Any]:
    """Conditions making a session count in the statistics (the query must join nothing for this)."""
    hidden = select(TrackDiscoveryPref.track_id).where(TrackDiscoveryPref.exclude_from_stats.is_(True))
    return [
        ListeningHistory.is_significant.is_(True),
        ListeningHistory.excluded_from_stats.is_(False),
        ListeningHistory.track_id.not_in(hidden),
    ]


def _within(period: periods.Period) -> list[Any]:
    out = []
    if period.start is not None:
        out.append(ListeningHistory.started_at >= period.start)
    if period.end is not None:
        out.append(ListeningHistory.started_at < period.end)
    return out


def _activity(session: Session, where: list[Any], period: periods.Period) -> dict[str, Any]:
    first, last = session.execute(
        select(func.min(ListeningHistory.started_at), func.max(ListeningHistory.started_at)).where(*where)
    ).one()
    if first is None:
        return {"unit": None, "items": []}
    now = utcnow()
    begin = period.start or _utc(first)
    finish = min(period.end - timedelta(seconds=1), now) if period.end else now
    finish = max(finish, _utc(last))  # a clock set back must not hide a session
    unit = periods.bucket_unit(begin, finish)
    key = func.strftime(periods.bucket_format(unit), ListeningHistory.started_at, "localtime")
    found = {
        name: (plays, seconds)
        for name, plays, seconds in session.execute(
            select(key, func.count(), func.sum(ListeningHistory.listened_seconds)).where(*where).group_by(key)
        )
    }
    return {
        "unit": unit,
        "items": [
            {"bucket": name, "plays": found.get(name, (0, 0.0))[0], "listened_seconds": round(found.get(name, (0, 0.0))[1], 1)}
            for name in periods.bucket_names(begin, finish, unit)
        ],
    }


def _library_totals(session: Session) -> dict[str, Any]:
    total, present, duration, size = session.execute(
        select(
            func.count(Track.id),
            func.count(Track.id).filter(Track.availability == "present"),
            func.coalesce(func.sum(Track.duration_seconds), 0.0),
            func.coalesce(func.sum(Track.file_size), 0),
        )
    ).one()
    return {
        "total_tracks": total,
        "present_tracks": present,
        "total_artists": session.scalar(select(func.count(Artist.id))) or 0,
        "total_albums": session.scalar(select(func.count(Album.id))) or 0,
        "total_genres": session.scalar(select(func.count(Genre.id))) or 0,
        "total_duration_seconds": round(float(duration), 1),
        "total_size_bytes": int(size),
    }


def _progress(session: Session, general: dict[str, Any]) -> dict[str, Any]:
    """How much of the library was ever listened to. ``play_count`` covers plays older than the history."""
    hidden = select(TrackDiscoveryPref.track_id).where(TrackDiscoveryPref.exclude_from_stats.is_(True))
    played = and_(
        or_(Track.play_count > 0, Track.id.in_(select(ListeningHistory.track_id).where(*counted_sessions()))),
        Track.id.not_in(hidden),
    )
    explored, artists, albums = session.execute(
        select(func.count(Track.id), func.count(Track.artist_id.distinct()), func.count(Track.album_id.distinct())).where(played)
    ).one()
    recent = utcnow() - timedelta(days=30)
    recent_ids = select(ListeningHistory.track_id).where(*counted_sessions(), ListeningHistory.started_at >= recent)
    styles = {
        name
        for name in session.execute(
            select(Genre.name).join(Track, Track.genre_id == Genre.id).where(Track.id.in_(recent_ids)).distinct()
        ).scalars()
        if name
    } | {
        name
        for name in session.execute(
            select(CultureSong.style)
            .join(CultureTrackLink, CultureTrackLink.culture_song_id == CultureSong.id)
            .where(
                CultureTrackLink.track_id.in_(recent_ids),
                CultureTrackLink.confidence_level.in_(("certain", "probable", "manual_confirmed")),
            )
            .distinct()
        ).scalars()
        if name
    }
    decade = (Track.year / 10).cast(Integer) * 10
    decades = session.execute(
        select(decade, func.count()).where(Track.year.between(1900, 2100)).group_by(decade).order_by(decade)
    ).all()
    total = general["total_tracks"]
    return {
        "explored_tracks": explored,
        "unexplored_tracks": max(0, total - explored),
        "explored_percentage": round(explored / total * 100.0, 1) if total else 0.0,
        "unexplored_artists": max(0, general["total_artists"] - artists),
        "unexplored_albums": max(0, general["total_albums"] - albums),
        "recently_discovered_tracks": _new_tracks(session, periods.Period("custom", recent, None)),
        "recent_styles_explored": sorted(styles)[:12],
        "library_decades": [{"decade": f"{d}s", "track_count": n} for d, n in decades],
    }


def _new_tracks(session: Session, period: periods.Period) -> int:
    """Tracks listened to in the period and never before it."""
    query = select(func.count(ListeningHistory.track_id.distinct())).where(*counted_sessions(), *_within(period))
    if period.start is not None:
        # A list computed once: a correlated EXISTS took 18 s on 200,000 sessions.
        known = select(ListeningHistory.track_id).where(*counted_sessions(), ListeningHistory.started_at < period.start)
        query = query.where(ListeningHistory.track_id.not_in(known))
    return session.scalar(query) or 0


def _personal(db: DatabaseManager, session: Session, total_tracks: int) -> dict[str, Any]:
    counts = dict(
        session.execute(
            select(TrackDiscoveryPref.rating, func.count())
            .where(TrackDiscoveryPref.rating.is_not(None))
            .group_by(TrackDiscoveryPref.rating)
        ).all()
    )
    rated = sum(counts.values())
    return {
        "ratings": [{"rating": n, "track_count": counts.get(n, 0)} for n in (5, 4, 3, 2, 1)],
        "rated_tracks": rated,
        "unrated_tracks": max(0, total_tracks - rated),
        "average_rating": round(sum(r * n for r, n in counts.items()) / rated, 1) if rated else None,
        "top_tags": list_tags(db)["items"][:TOP],
    }


def compute_discovery_stats(
    db: DatabaseManager,
    *,
    period: str = "all",
    start: date | None = None,
    end: date | None = None,
    use_cache: bool = True,
) -> dict[str, Any]:
    """Everything the statistics screen shows. Raises ``PeriodError`` for impossible dates."""
    bounds = periods.resolve(period, start, end)
    cache_key = f"stats:{bounds.name}"
    use_cache = use_cache and bounds.name != "custom"  # any pair of dates: not worth keeping
    if use_cache:
        cached = _read_cache(db, cache_key)
        if cached is not None and "personal" in cached:  # not a cache left by an older version
            return cached

    where = [*counted_sessions(), *_within(bounds)]
    with db.session() as session:
        general = _library_totals(session)
        per_track = (
            select(
                ListeningHistory.track_id.label("track_id"),
                func.count().label("plays"),
                func.sum(ListeningHistory.listened_seconds).label("seconds"),
            )
            .where(*where)
            .group_by(ListeningHistory.track_id)
            .subquery()
        )
        sessions, seconds, distinct, replayed = session.execute(
            select(
                func.coalesce(func.sum(per_track.c.plays), 0),
                func.coalesce(func.sum(per_track.c.seconds), 0.0),
                func.count(),
                func.count().filter(per_track.c.plays > 1),
            )
        ).one()
        plays_sum, seconds_sum = func.sum(per_track.c.plays), func.sum(per_track.c.seconds)

        def top(*columns: Any, join: Any, group: Any, limit: int | None = TOP) -> list[dict[str, Any]]:
            query = (
                select(*columns, plays_sum.label("plays"), seconds_sum.label("listened_seconds"))
                .select_from(per_track)
                .join(Track, Track.id == per_track.c.track_id)
            )
            for target, condition, outer in join:
                query = query.join(target, condition, isouter=outer)
            query = query.group_by(group).order_by(plays_sum.desc(), seconds_sum.desc(), group).limit(limit)
            return [{**row, "listened_seconds": round(row["listened_seconds"], 1)} for row in session.execute(query).mappings()]

        by_artist = (Artist, Track.artist_id == Artist.id, False)
        maybe_artist = (Artist, Track.artist_id == Artist.id, True)
        top_artists = top(Artist.id, Artist.name, join=[by_artist], group=Artist.id)
        top_albums = top(
            Album.id, Album.title, func.min(Artist.name).label("artist"), Album.year,
            join=[(Album, Track.album_id == Album.id, False), maybe_artist], group=Album.id,
        )
        top_tracks = top(
            Track.id, Track.title, Artist.name.label("artist"), Album.title.label("album"), Track.year, Track.is_favorite,
            join=[maybe_artist, (Album, Track.album_id == Album.id, True)], group=Track.id,
        )
        top_genres = top(Genre.name, join=[(Genre, Track.genre_id == Genre.id, False)], group=Genre.name)
        decade = (Track.year / 10).cast(Integer) * 10
        heard_decades = top(
            decade.label("decade"), join=[], group=decade, limit=None
        )
        progress = _progress(session, general)
        owned = {d["decade"]: d["track_count"] for d in progress["library_decades"]}
        payload: dict[str, Any] = {
            "period": bounds.name,
            "start": start.isoformat() if bounds.name == "custom" and start else None,
            "end": end.isoformat() if bounds.name == "custom" and end else None,
            "general": {
                **general,
                "listened_tracks_count": progress["explored_tracks"],
                "total_listened_seconds": round(seconds, 1),
                "significant_sessions": sessions,
            },
            "listening": {
                "distinct_tracks": distinct,
                "replayed_tracks": replayed,
                "new_tracks": _new_tracks(session, bounds),
                "top_artists": top_artists,
                "top_albums": top_albums,
                "top_tracks": top_tracks,
                "top_genres": top_genres,
                "top_decades": [
                    {**row, "decade": f"{row['decade']}s", "library_tracks": owned.get(f"{row['decade']}s", 0)}
                    for row in sorted((r for r in heard_decades if r["decade"]), key=lambda r: r["decade"])
                    if 1900 <= row["decade"] <= 2100
                ],
                "activity": _activity(session, where, bounds),
            },
            "discovery": progress,
            "personal": _personal(db, session, general["total_tracks"]),
        }

    if use_cache:
        _write_cache(db, cache_key, payload)
    return payload

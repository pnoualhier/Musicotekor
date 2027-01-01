"""Dynamic rule-based smart playlists (zero physical file duplication)."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import joinedload

from ..database.database import DatabaseManager
from ..database.models import (
    CultureSong,
    CultureTrackLink,
    SmartPlaylist,
    Track,
    TrackDiscoveryPref,
    utcnow,
)
from .history import serialize_track_compact

PRESET_SMART_PLAYLISTS: list[dict[str, Any]] = [
    {
        "name": "Mes titres les plus écoutés",
        "description": "Vos morceaux les plus lancés dans la bibliothèque.",
        "icon": "trending-up",
        "rules": {"play_count_min": 1},
        "sort_by": "play_count",
        "sort_dir": "desc",
        "limit_count": 50,
    },
    {
        "name": "Mes découvertes récentes",
        "description": "Morceaux écoutés pour la première fois ou ajoutés récemment.",
        "icon": "sparkles",
        "rules": {"added_within_days": 30},
        "sort_by": "indexed_at",
        "sort_dir": "desc",
        "limit_count": 50,
    },
    {
        "name": "Mes titres jamais écoutés",
        "description": "Morceaux présents sur vos disques mais encore inexplorés.",
        "icon": "compass",
        "rules": {"never_played": True},
        "sort_by": "indexed_at",
        "sort_dir": "desc",
        "limit_count": 80,
    },
    {
        "name": "Mes titres oubliés depuis longtemps",
        "description": "Morceaux déjà écoutés mais laissés de côté depuis plus de 90 jours.",
        "icon": "clock",
        "rules": {"play_count_min": 1, "last_played_before_days": 90},
        "sort_by": "last_played_at",
        "sort_dir": "asc",
        "limit_count": 60,
    },
    {
        "name": "Mes favoris",
        "description": "Tous vos titres marqués d'un cœur.",
        "icon": "heart",
        "rules": {"is_favorite": True},
        "sort_by": "title",
        "sort_dir": "asc",
        "limit_count": 200,
    },
    {
        "name": "Mes titres bien notés",
        "description": "Morceaux ayant reçu une note de 4 ou 5 étoiles.",
        "icon": "star",
        "rules": {"rating_min": 4},
        "sort_by": "rating",
        "sort_dir": "desc",
        "limit_count": 100,
    },
    {
        "name": "Mes titres des années 1980",
        "description": "Sélection dynamique des morceaux parus entre 1980 et 1989.",
        "icon": "calendar",
        "rules": {"year_min": 1980, "year_max": 1989},
        "sort_by": "year",
        "sort_dir": "asc",
        "limit_count": 100,
    },
    {
        "name": "Mes morceaux courts",
        "description": "Titres de moins de 3 minutes.",
        "icon": "zap",
        "rules": {"duration_max": 180},
        "sort_by": "duration_seconds",
        "sort_dir": "asc",
        "limit_count": 80,
    },
    {
        "name": "Mes morceaux longs",
        "description": "Titres immersifs de plus de 6 minutes.",
        "icon": "disc",
        "rules": {"duration_min": 360},
        "sort_by": "duration_seconds",
        "sort_dir": "desc",
        "limit_count": 80,
    },
    {
        "name": "Mes titres instrumentaux",
        "description": "Titres étiquetés instrumental (genre, mood ou titre).",
        "icon": "music",
        "rules": {"mood": "instrumental"},
        "sort_by": "title",
        "sort_dir": "asc",
        "limit_count": 80,
    },
    {
        "name": "Titres reliés au catalogue Culture",
        "description": "Morceaux locaux enrichis par une fiche Chansonor.",
        "icon": "book-open",
        "rules": {"has_culture": True},
        "sort_by": "year",
        "sort_dir": "asc",
        "limit_count": 120,
    },
    {
        "name": "Mes nouveautés dans la bibliothèque",
        "description": "Derniers fichiers indexés sur vos disques locaux.",
        "icon": "plus-circle",
        "rules": {},
        "sort_by": "indexed_at",
        "sort_dir": "desc",
        "limit_count": 50,
    },
]


def ensure_preset_smart_playlists(db: DatabaseManager) -> None:
    """Seed built-in smart playlist definitions idempotently."""
    now = utcnow()
    with db.session(write=True) as session:
        existing_names = {
            r[0] for r in session.execute(select(SmartPlaylist.name)).all()
        }
        for preset in PRESET_SMART_PLAYLISTS:
            if preset["name"] in existing_names:
                continue
            session.add(
                SmartPlaylist(
                    name=preset["name"],
                    description=preset["description"],
                    icon=preset["icon"],
                    is_preset=True,
                    rules_json=json.dumps(preset["rules"], ensure_ascii=False),
                    sort_by=preset["sort_by"],
                    sort_dir=preset["sort_dir"],
                    limit_count=preset["limit_count"],
                    created_at=now,
                    updated_at=now,
                )
            )


def _normalize_dt(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def evaluate_smart_playlist_rules(
    db: DatabaseManager,
    rules: dict[str, Any],
    *,
    sort_by: str = "title",
    sort_dir: str = "asc",
    limit_count: int = 100,
) -> list[dict[str, Any]]:
    """Evaluate combinable rules dynamically against indexed local tracks and Culture metadata."""
    now = datetime.now(timezone.utc)

    with db.session() as session:
        tracks = (
            session.execute(
                select(Track)
                .options(
                    joinedload(Track.artist),
                    joinedload(Track.album),
                    joinedload(Track.genre),
                    joinedload(Track.album_artist),
                )
                .where(Track.availability == "present")
            )
            .scalars()
            .unique()
            .all()
        )
        prefs = {
            p.track_id: p
            for p in session.execute(select(TrackDiscoveryPref)).scalars().all()
        }
        # Map track_id -> cultural styles
        culture_rows = session.execute(
            select(CultureTrackLink.track_id, CultureSong.style)
            .join(CultureSong, CultureTrackLink.culture_song_id == CultureSong.id)
            .where(CultureTrackLink.confidence_level.in_(("certain", "probable", "manual_confirmed")))
        ).all()
        culture_track_ids: set[int] = set()
        culture_styles_by_track: dict[int, set[str]] = {}
        for tid, st in culture_rows:
            culture_track_ids.add(tid)
            if st:
                culture_styles_by_track.setdefault(tid, set()).add(st.lower())

        artist_filter = str(rules.get("artist") or "").strip().lower()
        album_filter = str(rules.get("album") or "").strip().lower()
        genre_filter = str(rules.get("genre") or "").strip().lower()
        style_filter = str(rules.get("style") or "").strip().lower()
        folder_filter = str(rules.get("folder") or "").strip().lower()
        format_filter = str(rules.get("file_format") or "").strip().lower().lstrip(".")
        mood_filter = str(rules.get("mood") or "").strip().lower()

        year_min = int(rules["year_min"]) if rules.get("year_min") is not None else None
        year_max = int(rules["year_max"]) if rules.get("year_max") is not None else None
        dur_min = float(rules["duration_min"]) if rules.get("duration_min") is not None else None
        dur_max = float(rules["duration_max"]) if rules.get("duration_max") is not None else None
        pc_min = int(rules["play_count_min"]) if rules.get("play_count_min") is not None else None
        pc_max = int(rules["play_count_max"]) if rules.get("play_count_max") is not None else None
        rating_min = int(rules["rating_min"]) if rules.get("rating_min") is not None else None
        never_played = bool(rules.get("never_played")) if rules.get("never_played") is not None else None
        is_fav = rules.get("is_favorite")
        has_culture = rules.get("has_culture")
        lp_before_days = (
            int(rules["last_played_before_days"])
            if rules.get("last_played_before_days") is not None
            else None
        )
        added_within_days = (
            int(rules["added_within_days"])
            if rules.get("added_within_days") is not None
            else None
        )

        lp_cutoff = now - timedelta(days=lp_before_days) if lp_before_days is not None else None
        added_cutoff = now - timedelta(days=added_within_days) if added_within_days is not None else None

        matched: list[tuple[Track, int | None]] = []
        for tr in tracks:
            pref = prefs.get(tr.id)
            mood_tags: set[str] = set()
            if pref and pref.mood_tags_json:
                try:
                    parsed = json.loads(pref.mood_tags_json)
                    if isinstance(parsed, list):
                        mood_tags = {str(x).lower() for x in parsed}
                except Exception:
                    mood_tags = set()

            artist_name = (tr.artist.name if tr.artist else "").lower()
            album_title = (tr.album.title if tr.album else "").lower()
            genre_name = (tr.genre.name if tr.genre else "").lower()
            c_styles = culture_styles_by_track.get(tr.id, set())

            if artist_filter and artist_filter not in artist_name:
                continue
            if album_filter and album_filter not in album_title:
                continue
            if genre_filter and genre_filter not in genre_name:
                continue
            if style_filter and not (style_filter in genre_name or any(style_filter in s for s in c_styles)):
                continue
            if folder_filter and folder_filter not in tr.file_path.lower():
                continue
            if format_filter and tr.file_format.lower().lstrip(".") != format_filter:
                continue
            if year_min is not None and (tr.year is None or tr.year < year_min):
                continue
            if year_max is not None and (tr.year is None or tr.year > year_max):
                continue
            if dur_min is not None and (tr.duration_seconds is None or tr.duration_seconds < dur_min):
                continue
            if dur_max is not None and (tr.duration_seconds is None or tr.duration_seconds > dur_max):
                continue
            if pc_min is not None and tr.play_count < pc_min:
                continue
            if pc_max is not None and tr.play_count > pc_max:
                continue
            if never_played is True and tr.play_count > 0:
                continue
            if is_fav is True and not tr.is_favorite:
                continue
            if is_fav is False and tr.is_favorite:
                continue
            if rating_min is not None and (pref is None or pref.rating is None or pref.rating < rating_min):
                continue
            if has_culture is True and tr.id not in culture_track_ids:
                continue
            if has_culture is False and tr.id in culture_track_ids:
                continue
            if lp_cutoff is not None:
                lp = _normalize_dt(tr.last_played_at)
                if lp is None or lp > lp_cutoff:
                    continue
            if added_cutoff is not None:
                idx_dt = _normalize_dt(tr.indexed_at)
                if idx_dt is None or idx_dt < added_cutoff:
                    continue
            if mood_filter:
                # Strict evidence-based matching: user mood tags, genre, culture style, or explicit title keyword.
                has_mood = (
                    mood_filter in mood_tags
                    or mood_filter in genre_name
                    or any(mood_filter in s for s in c_styles)
                    or (mood_filter == "instrumental" and "instrumental" in tr.title.lower())
                    or (mood_filter == "acoustique" and ("acoust" in tr.title.lower() or "unplugged" in tr.title.lower()))
                )
                if not has_mood:
                    continue

            matched.append((tr, pref.rating if pref else None))

        # Sorting
        reverse = sort_dir.lower() == "desc"

        def _sort_key(item: tuple[Track, int | None]):
            tr, rating = item
            if sort_by == "play_count":
                return (tr.play_count, tr.title.lower())
            if sort_by == "year":
                return (tr.year if tr.year is not None else (0 if reverse else 9999), tr.title.lower())
            if sort_by == "duration_seconds":
                return (tr.duration_seconds or 0.0, tr.title.lower())
            if sort_by == "last_played_at":
                dt = _normalize_dt(tr.last_played_at)
                return (dt.timestamp() if dt else 0.0, tr.title.lower())
            if sort_by == "indexed_at":
                dt = _normalize_dt(tr.indexed_at)
                return (dt.timestamp() if dt else 0.0, tr.title.lower())
            if sort_by == "rating":
                return (rating or 0, tr.title.lower())
            if sort_by == "artist":
                return ((tr.artist.name if tr.artist else "").lower(), tr.title.lower())
            return (tr.title.lower(), tr.id)

        matched.sort(key=_sort_key, reverse=reverse)
        sliced = matched[: max(1, min(limit_count, 500))]
        return [
            {
                **serialize_track_compact(tr),  # type: ignore[arg-type]
                "rating": rating,
            }
            for tr, rating in sliced
        ]


def list_smart_playlists(db: DatabaseManager) -> list[dict[str, Any]]:
    ensure_preset_smart_playlists(db)
    with db.session() as session:
        rows = (
            session.execute(
                select(SmartPlaylist).order_by(SmartPlaylist.is_preset.desc(), SmartPlaylist.name.asc())
            )
            .scalars()
            .all()
        )
        items = []
        for row in rows:
            try:
                rules = json.loads(row.rules_json)
            except Exception:
                rules = {}
            matched = evaluate_smart_playlist_rules(
                db,
                rules,
                sort_by=row.sort_by,
                sort_dir=row.sort_dir,
                limit_count=row.limit_count,
            )
            items.append(
                {
                    "id": row.id,
                    "name": row.name,
                    "description": row.description,
                    "icon": row.icon,
                    "is_preset": row.is_preset,
                    "rules": rules,
                    "sort_by": row.sort_by,
                    "sort_dir": row.sort_dir,
                    "limit_count": row.limit_count,
                    "track_count": len(matched),
                    "created_at": row.created_at.isoformat(),
                    "updated_at": row.updated_at.isoformat(),
                }
            )
        return items


def get_smart_playlist_detail(db: DatabaseManager, playlist_id: int) -> dict[str, Any] | None:
    with db.session() as session:
        row = session.get(SmartPlaylist, playlist_id)
        if row is None:
            return None
        try:
            rules = json.loads(row.rules_json)
        except Exception:
            rules = {}
        tracks = evaluate_smart_playlist_rules(
            db,
            rules,
            sort_by=row.sort_by,
            sort_dir=row.sort_dir,
            limit_count=row.limit_count,
        )
        return {
            "id": row.id,
            "name": row.name,
            "description": row.description,
            "icon": row.icon,
            "is_preset": row.is_preset,
            "rules": rules,
            "sort_by": row.sort_by,
            "sort_dir": row.sort_dir,
            "limit_count": row.limit_count,
            "track_count": len(tracks),
            "tracks": tracks,
            "created_at": row.created_at.isoformat(),
            "updated_at": row.updated_at.isoformat(),
        }


def create_smart_playlist(
    db: DatabaseManager,
    *,
    name: str,
    description: str | None,
    rules: dict[str, Any],
    sort_by: str = "title",
    sort_dir: str = "asc",
    limit_count: int = 100,
    icon: str | None = None,
) -> dict[str, Any]:
    clean_name = name.strip()
    if not clean_name:
        raise ValueError("Le nom de la playlist intelligente est requis.")
    now = utcnow()
    with db.session(write=True) as session:
        existing = session.execute(
            select(SmartPlaylist).where(SmartPlaylist.name == clean_name)
        ).scalar_one_or_none()
        if existing is not None:
            raise ValueError(f"Une playlist intelligente nommée « {clean_name} » existe déjà.")
        row = SmartPlaylist(
            name=clean_name[:256],
            description=(description or "").strip() or None,
            icon=icon or "sparkles",
            is_preset=False,
            rules_json=json.dumps(rules, ensure_ascii=False),
            sort_by=sort_by,
            sort_dir="desc" if sort_dir.lower() == "desc" else "asc",
            limit_count=max(1, min(int(limit_count), 500)),
            created_at=now,
            updated_at=now,
        )
        session.add(row)
        session.flush()
        pid = row.id
    return get_smart_playlist_detail(db, pid)  # type: ignore[return-value]


def update_smart_playlist(
    db: DatabaseManager,
    playlist_id: int,
    *,
    name: str | None = None,
    description: str | None = None,
    rules: dict[str, Any] | None = None,
    sort_by: str | None = None,
    sort_dir: str | None = None,
    limit_count: int | None = None,
) -> dict[str, Any] | None:
    with db.session(write=True) as session:
        row = session.get(SmartPlaylist, playlist_id)
        if row is None:
            return None
        if name is not None and name.strip():
            row.name = name.strip()[:256]
        if description is not None:
            row.description = description.strip() or None
        if rules is not None:
            row.rules_json = json.dumps(rules, ensure_ascii=False)
        if sort_by is not None:
            row.sort_by = sort_by
        if sort_dir is not None:
            row.sort_dir = "desc" if sort_dir.lower() == "desc" else "asc"
        if limit_count is not None:
            row.limit_count = max(1, min(int(limit_count), 500))
        row.updated_at = utcnow()
    return get_smart_playlist_detail(db, playlist_id)


def delete_smart_playlist(db: DatabaseManager, playlist_id: int) -> bool:
    with db.session(write=True) as session:
        row = session.get(SmartPlaylist, playlist_id)
        if row is None:
            return False
        session.delete(row)
    return True

"""Smart playlists: saved rules, evaluated on the indexed library each time they are opened."""

from __future__ import annotations

import json
from datetime import date, datetime, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from ..core.file_facts import FileFacts

from ..database.database import DatabaseManager
from ..database.models import (
    Album,
    Artist,
    FileAvailability,
    SmartPlaylist,
    Track,
    TrackDiscoveryPref,
    utcnow,
)
from .history import serialize_track_compact
from .smart_rules import LISTENING_FIELDS, RuleError, fields_used, normalize_rules, to_sql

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
    wanted = {preset["name"] for preset in PRESET_SMART_PLAYLISTS}
    with db.session() as session:  # called often: nothing to write once they exist
        if wanted <= set(session.execute(select(SmartPlaylist.name).where(SmartPlaylist.name.in_(wanted))).scalars()):
            return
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


SORTS = ("title", "artist", "album", "year", "play_count", "duration_seconds", "last_played_at", "indexed_at", "rating", "random")
MAX_TRACKS = 5000


def _parse_rules(row: SmartPlaylist) -> tuple[dict[str, Any], dict[str, Any] | None, str | None]:
    """(rules as stored, normalized rules, error). Unreadable rules select nothing, never everything."""
    try:
        stored = json.loads(row.rules_json)
        return stored, normalize_rules(stored), None
    except RuleError as exc:
        return stored if isinstance(stored, dict) else {}, None, str(exc)
    except ValueError:
        return {}, None, "Les règles enregistrées sont illisibles."


def _where(rules: dict[str, Any], now: datetime) -> list[Any]:
    # Only playable tracks, as everywhere in Discovery, unless the rules themselves are about availability.
    scope = [] if "availability" in fields_used(rules) else [Track.availability == FileAvailability.PRESENT.value]
    return [*scope, to_sql(rules, now)]


def _order(sort_by: str, sort_dir: str, seed: int) -> list[Any]:
    title = func.mq_fold(Track.title)
    if sort_by == "random":
        return [func.mq_shuffle(Track.id, seed), Track.id]
    descending = sort_dir.lower() == "desc"

    def way(expr: Any) -> Any:
        return expr.desc() if descending else expr.asc()

    key = {
        "artist": [way(func.mq_fold(Artist.name))],
        "album": [way(func.mq_fold(Album.title)), func.coalesce(Track.disc_number, 1), func.coalesce(Track.track_number, 9999)],
        "year": [Track.year.is_(None), way(Track.year)],  # unknown years come last either way
        "play_count": [way(Track.play_count)],
        "duration_seconds": [way(func.coalesce(Track.duration_seconds, 0.0))],
        "last_played_at": [way(Track.last_played_at)],  # never played: before the oldest listen
        "indexed_at": [way(Track.indexed_at)],
        "rating": [way(func.coalesce(TrackDiscoveryPref.rating, 0))],
    }.get(sort_by, [way(title)])
    return [*key, title, Track.id]


def count_tracks(session: Session, rules: dict[str, Any], now: datetime | None = None) -> int:
    now = now or datetime.now(timezone.utc)
    return int(session.execute(select(func.count(Track.id)).where(*_where(rules, now))).scalar_one())


def select_tracks(
    session: Session, rules: dict[str, Any], *, sort_by: str, sort_dir: str, limit_count: int, seed: int | None = None
) -> list[dict[str, Any]]:
    """Tracks matching normalized rules, in order. SQLite selects and sorts; only the kept tracks are loaded."""
    now = datetime.now(timezone.utc)
    seed = date.today().toordinal() if seed is None else seed
    ids = list(
        session.execute(
            select(Track.id)
            .outerjoin(Artist, Track.artist_id == Artist.id)
            .outerjoin(Album, Track.album_id == Album.id)
            .outerjoin(TrackDiscoveryPref, TrackDiscoveryPref.track_id == Track.id)
            .where(*_where(rules, now))
            .order_by(*_order(sort_by, sort_dir, seed))
            .limit(max(1, min(int(limit_count), MAX_TRACKS)))
        ).scalars()
    )
    loaded: dict[int, dict[str, Any]] = {}
    for start in range(0, len(ids), 500):
        chunk = ids[start : start + 500]
        for track, rating in session.execute(
            select(Track, TrackDiscoveryPref.rating)
            .outerjoin(TrackDiscoveryPref, TrackDiscoveryPref.track_id == Track.id)
            .options(joinedload(Track.artist), joinedload(Track.album), joinedload(Track.genre), joinedload(Track.album_artist))
            .where(Track.id.in_(chunk))
        ):
            loaded[track.id] = {**(serialize_track_compact(track) or {}), "rating": rating}
    return [loaded[i] for i in ids if i in loaded]


def evaluate_smart_playlist_rules(
    db: DatabaseManager,
    rules: dict[str, Any],
    *,
    sort_by: str = "title",
    sort_dir: str = "asc",
    limit_count: int = 100,
    seed: int | None = None,
) -> list[dict[str, Any]]:
    """Evaluate rules (current or 1.0 format) against the indexed library."""
    clean = normalize_rules(rules)
    with db.session() as session:
        return select_tracks(session, clean, sort_by=sort_by, sort_dir=sort_dir, limit_count=limit_count, seed=seed)


def _describe(row: SmartPlaylist, rules: dict[str, Any], clean: dict[str, Any] | None, error: str | None) -> dict[str, Any]:
    used = fields_used(clean) if clean else set()
    return {
        "id": row.id,
        "name": row.name,
        "description": row.description,
        "icon": row.icon,
        "is_preset": row.is_preset,
        "rules": rules,
        "normalized_rules": clean or {"match": "all", "conditions": []},
        "error": error,
        "depends_on_listening": bool(used & LISTENING_FIELDS) or row.sort_by in ("play_count", "last_played_at"),
        "sort_by": row.sort_by,
        "sort_dir": row.sort_dir,
        "limit_count": row.limit_count,
        "created_at": row.created_at.isoformat(),
        "updated_at": row.updated_at.isoformat(),
    }


def list_smart_playlists(db: DatabaseManager) -> list[dict[str, Any]]:
    ensure_preset_smart_playlists(db)
    now = datetime.now(timezone.utc)
    items = []
    with db.session() as session:
        rows = session.execute(
            select(SmartPlaylist).order_by(SmartPlaylist.is_preset.desc(), SmartPlaylist.name.asc())
        ).scalars()
        for row in rows.all():
            rules, clean, error = _parse_rules(row)
            total = count_tracks(session, clean, now) if clean is not None else 0
            items.append({
                **_describe(row, rules, clean, error), "total_matching": total, "track_count": min(total, row.limit_count)
            })
    return items


def get_smart_playlist_detail(
    db: DatabaseManager, playlist_id: int, *, seed: int | None = None, facts: FileFacts | None = None
) -> dict[str, Any] | None:
    with db.session() as session:
        row = session.get(SmartPlaylist, playlist_id)
        if row is None:
            return None
        rules, clean, error = _parse_rules(row)
        tracks: list[dict[str, Any]] = []
        total = 0
        if clean is not None:
            total = count_tracks(session, clean)
            tracks = select_tracks(
                session, clean, sort_by=row.sort_by, sort_dir=row.sort_dir, limit_count=row.limit_count, seed=seed
            )
        detail = {
            **_describe(row, rules, clean, error), "total_matching": total, "track_count": len(tracks), "tracks": tracks
        }
    detail["reading_files"] = facts.ensure(fields_used(clean)) if facts and clean else None
    return detail


def preview_smart_playlist(
    db: DatabaseManager,
    rules: dict[str, Any],
    *,
    sort_by: str,
    sort_dir: str,
    limit_count: int,
    facts: FileFacts | None = None,
) -> dict[str, Any]:
    """What these rules would select now: total and first tracks. Nothing is saved."""
    clean = normalize_rules(rules)
    with db.session() as session:
        total = count_tracks(session, clean)
        tracks = select_tracks(session, clean, sort_by=sort_by, sort_dir=sort_dir, limit_count=min(limit_count, 8))
    return {
        "total_matching": total,
        "track_count": min(total, limit_count),
        "tracks": tracks,
        "reading_files": facts.ensure(fields_used(clean)) if facts else None,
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
    normalize_rules(rules)  # refuses what could not be evaluated later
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
            limit_count=max(1, min(int(limit_count), MAX_TRACKS)),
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
    if rules is not None:
        normalize_rules(rules)
    with db.session(write=True) as session:
        row = session.get(SmartPlaylist, playlist_id)
        if row is None:
            return None
        if name is not None and name.strip():
            clean_name = name.strip()[:256]
            taken = session.execute(
                select(SmartPlaylist.id).where(SmartPlaylist.name == clean_name, SmartPlaylist.id != playlist_id)
            ).first()
            if taken is not None:
                raise ValueError(f"Une playlist intelligente nommée « {clean_name} » existe déjà.")
            row.name = clean_name
        if description is not None:
            row.description = description.strip() or None
        if rules is not None:
            row.rules_json = json.dumps(rules, ensure_ascii=False)
        if sort_by is not None:
            row.sort_by = sort_by
        if sort_dir is not None:
            row.sort_dir = "desc" if sort_dir.lower() == "desc" else "asc"
        if limit_count is not None:
            row.limit_count = max(1, min(int(limit_count), MAX_TRACKS))
        row.updated_at = utcnow()
    return get_smart_playlist_detail(db, playlist_id)


def delete_smart_playlist(db: DatabaseManager, playlist_id: int) -> bool:
    with db.session(write=True) as session:
        row = session.get(SmartPlaylist, playlist_id)
        if row is None:
            return False
        session.delete(row)
    return True

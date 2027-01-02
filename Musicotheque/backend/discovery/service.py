"""High-level DiscoveryService facade for dashboard, history, stats, smart playlists, radios, recommendations, and games."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import desc, select
from sqlalchemy.orm import joinedload

from ..core.file_facts import FileFacts
from ..database.database import DatabaseManager
from ..database.models import (
    Album,
    Artist,
    CultureSong,
    CultureTrackLink,
    ListeningHistory,
    Track,
)
from .games import (
    check_blind_test_answer,
    check_cover_answer,
    check_years_answer,
    generate_blind_test,
    generate_cover_game,
    generate_culture_quiz,
    generate_years_game,
    get_games_summary,
    save_game_session,
)
from .history import (
    delete_history_entry,
    get_track_pref,
    list_history,
    record_listening_session,
    serialize_track_compact,
    set_history_excluded,
    update_track_pref,
)
from .radios import (
    create_radio_session,
    exclude_track_from_radio,
    get_active_radio,
    get_radio_facets,
    list_radio_sessions,
)
from .recommendations import compute_recommendations
from .smart_playlists import (
    create_smart_playlist,
    delete_smart_playlist,
    ensure_preset_smart_playlists,
    get_smart_playlist_detail,
    list_smart_playlists,
    preview_smart_playlist,
    update_smart_playlist,
)
from .stats import compute_discovery_stats


class DiscoveryService:
    def __init__(self, db: DatabaseManager, file_facts: FileFacts | None = None) -> None:
        self.db = db
        self.file_facts = file_facts

    def get_home_dashboard(self) -> dict[str, Any]:
        """Return real-data personalized Discovery overview (never fake suggestions)."""
        ensure_preset_smart_playlists(self.db)
        now = datetime.now(timezone.utc)
        forgotten_cutoff = now - timedelta(days=60)

        with self.db.session() as session:
            # 1. Resume listening (most recent history entry or last played track)
            recent_hist = (
                session.execute(
                    select(ListeningHistory)
                    .join(Track, ListeningHistory.track_id == Track.id)
                    .options(
                        joinedload(ListeningHistory.track).joinedload(Track.artist),
                        joinedload(ListeningHistory.track).joinedload(Track.album),
                        joinedload(ListeningHistory.track).joinedload(Track.genre),
                        joinedload(ListeningHistory.track).joinedload(Track.album_artist),
                    )
                    .where(Track.availability == "present")
                    .order_by(desc(ListeningHistory.started_at))
                    .limit(12)
                )
                .scalars()
                .unique()
                .all()
            )
            resume_items = []
            seen_resume: set[int] = set()
            for h in recent_hist:
                if h.track_id in seen_resume or h.track is None:
                    continue
                seen_resume.add(h.track_id)
                resume_items.append(serialize_track_compact(h.track))
                if len(resume_items) >= 6:
                    break

            # 2. Latest discoveries (recently indexed)
            latest_added = (
                session.execute(
                    select(Track)
                    .options(joinedload(Track.artist), joinedload(Track.album), joinedload(Track.genre), joinedload(Track.album_artist))
                    .where(Track.availability == "present")
                    .order_by(desc(Track.indexed_at))
                    .limit(8)
                )
                .scalars()
                .unique()
                .all()
            )

            # 3. Often played
            often_played = (
                session.execute(
                    select(Track)
                    .options(joinedload(Track.artist), joinedload(Track.album), joinedload(Track.genre), joinedload(Track.album_artist))
                    .where(Track.availability == "present", Track.play_count > 0)
                    .order_by(desc(Track.play_count), desc(Track.last_played_at))
                    .limit(8)
                )
                .scalars()
                .unique()
                .all()
            )

            # 4. Rediscover (never played, or not played in >60 days)
            rediscover = (
                session.execute(
                    select(Track)
                    .options(joinedload(Track.artist), joinedload(Track.album), joinedload(Track.genre), joinedload(Track.album_artist))
                    .where(
                        Track.availability == "present",
                        (Track.play_count == 0) | (Track.last_played_at < forgotten_cutoff),
                    )
                    .order_by(Track.play_count.asc(), Track.indexed_at.asc())
                    .limit(8)
                )
                .scalars()
                .unique()
                .all()
            )

            # 5. Recently listened artists & albums
            recent_artists_map: dict[int, dict[str, Any]] = {}
            recent_albums_map: dict[int, dict[str, Any]] = {}
            for h in recent_hist:
                tr = h.track
                if tr is None:
                    continue
                if tr.artist_id and tr.artist and tr.artist_id not in recent_artists_map:
                    recent_artists_map[tr.artist_id] = {"id": tr.artist_id, "name": tr.artist.name}
                if tr.album_id and tr.album and tr.album_id not in recent_albums_map:
                    recent_albums_map[tr.album_id] = {
                        "id": tr.album_id,
                        "title": tr.album.title,
                        "artist": tr.artist.name if tr.artist else None,
                        "year": tr.album.year,
                    }

            # 6. Culture discoveries linked to local files (real links first)
            culture_local_rows = session.execute(
                select(CultureSong, Track)
                .join(CultureTrackLink, CultureTrackLink.culture_song_id == CultureSong.id)
                .join(Track, CultureTrackLink.track_id == Track.id)
                .options(joinedload(Track.artist), joinedload(Track.album), joinedload(Track.genre), joinedload(Track.album_artist))
                .where(
                    CultureTrackLink.confidence_level.in_(("certain", "probable", "manual_confirmed")),
                    Track.availability == "present",
                )
                .order_by(CultureSong.has_analysis.desc(), Track.play_count.asc())
                .limit(8)
            ).all()
            culture_picks = [
                {
                    "culture_song_id": cs.id,
                    "title": cs.title,
                    "artist_name": cs.artist_name,
                    "year": cs.year,
                    "style": cs.style,
                    "has_analysis": cs.has_analysis,
                    "track": serialize_track_compact(tr),
                }
                for cs, tr in culture_local_rows
            ]

        recs = compute_recommendations(self.db, limit=8)
        facets = get_radio_facets(self.db)
        active_radio = get_active_radio(self.db)
        stats_summary = compute_discovery_stats(self.db, period="all")

        return {
            "stats_summary": stats_summary["general"],
            "discovery_progress": stats_summary["discovery"],
            "active_radio": active_radio,
            "resume_listening": resume_items,
            "latest_discoveries": [serialize_track_compact(t) for t in latest_added],
            "recent_artists": list(recent_artists_map.values())[:6],
            "recent_albums": list(recent_albums_map.values())[:6],
            "often_played": [serialize_track_compact(t) for t in often_played],
            "rediscover": [serialize_track_compact(t) for t in rediscover],
            "favorite_suggestions": recs["tracks"],
            "culture_picks": culture_picks,
            "culture_artist_discoveries": recs["culture_discoveries"][:6],
            "facets": {
                "decades": facets["decades"][:8],
                "styles": facets["styles"][:10],
                "moods": facets["moods"],
            },
        }

    # Listening history & track preferences
    def record_session(self, **kwargs: Any) -> dict[str, Any] | None:
        return record_listening_session(self.db, **kwargs)

    def get_history(self, **kwargs: Any) -> dict[str, Any]:
        return list_history(self.db, **kwargs)

    def delete_history(self, entry_id: int) -> bool:
        return delete_history_entry(self.db, entry_id)

    def set_history_excluded(self, entry_id: int, excluded: bool) -> dict[str, Any] | None:
        return set_history_excluded(self.db, entry_id, excluded)

    def get_track_pref(self, track_id: int) -> dict[str, Any]:
        return get_track_pref(self.db, track_id)

    def update_track_pref(self, track_id: int, **kwargs: Any) -> dict[str, Any] | None:
        return update_track_pref(self.db, track_id, **kwargs)

    # Stats
    def get_stats(self, period: str = "all", use_cache: bool = True, **dates: Any) -> dict[str, Any]:
        return compute_discovery_stats(self.db, period=period, use_cache=use_cache, **dates)

    # Smart playlists
    def list_smart_playlists(self) -> list[dict[str, Any]]:
        return list_smart_playlists(self.db)

    def get_smart_playlist(self, playlist_id: int, seed: int | None = None) -> dict[str, Any] | None:
        return get_smart_playlist_detail(self.db, playlist_id, seed=seed, facts=self.file_facts)

    def create_smart_playlist(self, **kwargs: Any) -> dict[str, Any]:
        return create_smart_playlist(self.db, **kwargs)

    def update_smart_playlist(self, playlist_id: int, **kwargs: Any) -> dict[str, Any] | None:
        return update_smart_playlist(self.db, playlist_id, **kwargs)

    def delete_smart_playlist(self, playlist_id: int) -> bool:
        return delete_smart_playlist(self.db, playlist_id)

    def preview_smart_rules(self, rules: dict[str, Any], **kwargs: Any) -> dict[str, Any]:
        return preview_smart_playlist(self.db, rules, facts=self.file_facts, **kwargs)

    # Radios
    def get_radio_facets(self) -> dict[str, Any]:
        return get_radio_facets(self.db)

    def create_radio(self, radio_type: str, seed: dict[str, Any], limit: int = 40) -> dict[str, Any]:
        return create_radio_session(self.db, radio_type=radio_type, seed=seed, limit=limit)

    def list_radios(self, limit: int = 10) -> list[dict[str, Any]]:
        return list_radio_sessions(self.db, limit=limit)

    def get_active_radio(self) -> dict[str, Any] | None:
        return get_active_radio(self.db)

    def exclude_from_radio(self, radio_id: int, track_id: int) -> dict[str, Any] | None:
        return exclude_track_from_radio(self.db, radio_id, track_id)

    # Recommendations
    def get_recommendations(self, limit: int = 24) -> dict[str, Any]:
        return compute_recommendations(self.db, limit=limit)

    # Games
    def generate_blind_test(self, **kwargs: Any) -> dict[str, Any]:
        return generate_blind_test(self.db, **kwargs)

    def check_blind_test(self, **kwargs: Any) -> dict[str, Any]:
        return check_blind_test_answer(self.db, **kwargs)

    def generate_cover_game(self, **kwargs: Any) -> dict[str, Any]:
        return generate_cover_game(self.db, **kwargs)

    def check_cover(self, **kwargs: Any) -> dict[str, Any]:
        return check_cover_answer(self.db, **kwargs)

    def generate_years_game(self, **kwargs: Any) -> dict[str, Any]:
        return generate_years_game(self.db, **kwargs)

    def check_years(self, **kwargs: Any) -> dict[str, Any]:
        return check_years_answer(self.db, **kwargs)

    def generate_quiz(self, **kwargs: Any) -> dict[str, Any]:
        return generate_culture_quiz(self.db, **kwargs)

    def save_game(self, **kwargs: Any) -> dict[str, Any]:
        return save_game_session(self.db, **kwargs)

    def get_games_summary(self) -> dict[str, Any]:
        return get_games_summary(self.db)

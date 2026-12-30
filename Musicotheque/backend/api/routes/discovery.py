"""FastAPI REST routes for Musicotekor Discovery (/api/discovery)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from ...discovery.service import DiscoveryService
from ..dependencies import AppServices, get_services

router = APIRouter(prefix="/api/discovery", tags=["discovery"])


def _svc(services: AppServices) -> DiscoveryService:
    return DiscoveryService(services.library.db)


# ---------------------------------------------------------------------------
# Request schemas
# ---------------------------------------------------------------------------


class HistoryRecordRequest(BaseModel):
    track_id: int = Field(..., ge=1)
    listened_seconds: float = Field(..., ge=0.0)
    end_position_seconds: float = Field(default=0.0, ge=0.0)
    source: str = Field(default="library", max_length=64)
    status: str | None = Field(default=None, pattern="^(completed|interrupted|skipped)$")


class HistoryExcludeRequest(BaseModel):
    excluded_from_stats: bool


class TrackPrefUpdateRequest(BaseModel):
    rating: int | None = Field(default=None, ge=1, le=5)
    clear_rating: bool = False
    mood_tags: list[str] | None = None
    radio_excluded: bool | None = None
    exclude_from_stats: bool | None = None
    notes: str | None = Field(default=None, max_length=1000)


class SmartPlaylistCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=256)
    description: str | None = Field(default=None, max_length=1000)
    icon: str | None = Field(default=None, max_length=64)
    rules: dict[str, Any] = Field(default_factory=dict)
    sort_by: str = Field(default="title", pattern="^(title|artist|year|play_count|duration_seconds|last_played_at|indexed_at|rating)$")
    sort_dir: str = Field(default="asc", pattern="^(asc|desc)$")
    limit_count: int = Field(default=100, ge=1, le=500)


class SmartPlaylistUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=256)
    description: str | None = Field(default=None, max_length=1000)
    rules: dict[str, Any] | None = None
    sort_by: str | None = Field(default=None, pattern="^(title|artist|year|play_count|duration_seconds|last_played_at|indexed_at|rating)$")
    sort_dir: str | None = Field(default=None, pattern="^(asc|desc)$")
    limit_count: int | None = Field(default=None, ge=1, le=500)


class RadioCreateRequest(BaseModel):
    radio_type: str = Field(..., pattern="^(artist|style|decade|period|mood|smart)$")
    seed: dict[str, Any] = Field(default_factory=dict)
    limit: int = Field(default=40, ge=1, le=120)


class RadioExcludeRequest(BaseModel):
    track_id: int = Field(..., ge=1)


class BlindTestCheckRequest(BaseModel):
    track_id: int = Field(..., ge=1)
    mode: str = Field(default="title", pattern="^(title|artist|album)$")
    answer: str = Field(..., max_length=512)
    difficulty: str = Field(default="medium", pattern="^(easy|medium|hard)$")


class CoverCheckRequest(BaseModel):
    album_id: int = Field(..., ge=1)
    answer: str = Field(..., max_length=512)
    year_guess: int | None = None
    difficulty: str = Field(default="medium", pattern="^(easy|medium|hard)$")


class YearsCheckRequest(BaseModel):
    item_type: str = Field(default="track", pattern="^(track|culture_song)$")
    item_id: int = Field(..., ge=1)
    year_guess: int = Field(..., ge=1900, le=2035)
    difficulty: str = Field(default="medium", pattern="^(easy|medium|hard)$")


class GameSaveRequest(BaseModel):
    game_type: str = Field(..., pattern="^(blind_test|covers|years|quiz)$")
    difficulty: str = Field(default="medium", pattern="^(easy|medium|hard)$")
    score: int = Field(..., ge=0)
    max_score: int = Field(..., ge=0)
    correct_count: int = Field(..., ge=0)
    attempts_count: int = Field(..., ge=0)
    details: dict[str, Any] | None = None


# ---------------------------------------------------------------------------
# Dashboard, Stats & Recommendations
# ---------------------------------------------------------------------------


@router.get("/home")
def get_discovery_home(services: AppServices = Depends(get_services)):
    return _svc(services).get_home_dashboard()


@router.get("/stats")
def get_discovery_stats(
    period: str = Query(default="all", pattern="^(day|week|month|year|all)$"),
    refresh: bool = Query(default=False),
    services: AppServices = Depends(get_services),
):
    return _svc(services).get_stats(period=period, use_cache=not refresh)


@router.get("/recommendations")
def get_discovery_recommendations(
    limit: int = Query(default=24, ge=1, le=50),
    services: AppServices = Depends(get_services),
):
    return _svc(services).get_recommendations(limit=limit)


# ---------------------------------------------------------------------------
# Listening history & track preferences
# ---------------------------------------------------------------------------


@router.get("/history")
def list_listening_history(
    artist_id: int | None = Query(default=None, ge=1),
    album_id: int | None = Query(default=None, ge=1),
    source: str | None = Query(default=None, max_length=64),
    period: str | None = Query(default=None, pattern="^(day|week|month|year|all)$"),
    significant_only: bool = Query(default=False),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    services: AppServices = Depends(get_services),
):
    return _svc(services).get_history(
        artist_id=artist_id,
        album_id=album_id,
        source=source,
        period=period,
        significant_only=significant_only,
        offset=offset,
        limit=limit,
    )


@router.post("/history", status_code=201)
def record_listening_history(
    payload: HistoryRecordRequest,
    services: AppServices = Depends(get_services),
):
    created = _svc(services).record_session(
        track_id=payload.track_id,
        listened_seconds=payload.listened_seconds,
        end_position_seconds=payload.end_position_seconds,
        source=payload.source,
        status=payload.status,
    )
    if created is None:
        raise HTTPException(status_code=404, detail="Piste introuvable.")
    return created


@router.patch("/history/{entry_id}")
def toggle_history_excluded(
    entry_id: int,
    payload: HistoryExcludeRequest,
    services: AppServices = Depends(get_services),
):
    updated = _svc(services).set_history_excluded(entry_id, payload.excluded_from_stats)
    if updated is None:
        raise HTTPException(status_code=404, detail="Entrée d'historique introuvable.")
    return updated


@router.delete("/history/{entry_id}")
def delete_listening_history_entry(entry_id: int, services: AppServices = Depends(get_services)):
    if not _svc(services).delete_history(entry_id):
        raise HTTPException(status_code=404, detail="Entrée d'historique introuvable.")
    return {"deleted": True, "id": entry_id}


@router.get("/tracks/{track_id}/prefs")
def get_track_discovery_prefs(track_id: int, services: AppServices = Depends(get_services)):
    return _svc(services).get_track_pref(track_id)


@router.put("/tracks/{track_id}/prefs")
def update_track_discovery_prefs(
    track_id: int,
    payload: TrackPrefUpdateRequest,
    services: AppServices = Depends(get_services),
):
    updated = _svc(services).update_track_pref(
        track_id,
        rating=payload.rating,
        clear_rating=payload.clear_rating,
        mood_tags=payload.mood_tags,
        radio_excluded=payload.radio_excluded,
        exclude_from_stats=payload.exclude_from_stats,
        notes=payload.notes,
    )
    if updated is None:
        raise HTTPException(status_code=404, detail="Piste introuvable.")
    return updated


# ---------------------------------------------------------------------------
# Smart playlists
# ---------------------------------------------------------------------------


@router.get("/smart-playlists")
def list_all_smart_playlists(services: AppServices = Depends(get_services)):
    return {"items": _svc(services).list_smart_playlists()}


@router.get("/smart-playlists/{playlist_id}")
def get_smart_playlist(playlist_id: int, services: AppServices = Depends(get_services)):
    detail = _svc(services).get_smart_playlist(playlist_id)
    if detail is None:
        raise HTTPException(status_code=404, detail="Playlist intelligente introuvable.")
    return detail


@router.post("/smart-playlists", status_code=201)
def create_new_smart_playlist(
    payload: SmartPlaylistCreateRequest,
    services: AppServices = Depends(get_services),
):
    try:
        return _svc(services).create_smart_playlist(
            name=payload.name,
            description=payload.description,
            icon=payload.icon,
            rules=payload.rules,
            sort_by=payload.sort_by,
            sort_dir=payload.sort_dir,
            limit_count=payload.limit_count,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.patch("/smart-playlists/{playlist_id}")
def patch_smart_playlist(
    playlist_id: int,
    payload: SmartPlaylistUpdateRequest,
    services: AppServices = Depends(get_services),
):
    updated = _svc(services).update_smart_playlist(
        playlist_id,
        name=payload.name,
        description=payload.description,
        rules=payload.rules,
        sort_by=payload.sort_by,
        sort_dir=payload.sort_dir,
        limit_count=payload.limit_count,
    )
    if updated is None:
        raise HTTPException(status_code=404, detail="Playlist intelligente introuvable.")
    return updated


@router.delete("/smart-playlists/{playlist_id}")
def remove_smart_playlist(playlist_id: int, services: AppServices = Depends(get_services)):
    if not _svc(services).delete_smart_playlist(playlist_id):
        raise HTTPException(status_code=404, detail="Playlist intelligente introuvable.")
    return {"deleted": True, "id": playlist_id}


# ---------------------------------------------------------------------------
# Personalized radios
# ---------------------------------------------------------------------------


@router.get("/radios/facets")
def get_radio_facets(services: AppServices = Depends(get_services)):
    return _svc(services).get_radio_facets()


@router.get("/radios")
def list_radios(
    limit: int = Query(default=10, ge=1, le=30),
    services: AppServices = Depends(get_services),
):
    return {"items": _svc(services).list_radios(limit=limit)}


@router.get("/radios/active")
def get_active_radio(services: AppServices = Depends(get_services)):
    return {"radio": _svc(services).get_active_radio()}


@router.post("/radios", status_code=201)
def create_radio(
    payload: RadioCreateRequest,
    services: AppServices = Depends(get_services),
):
    try:
        return _svc(services).create_radio(payload.radio_type, payload.seed, limit=payload.limit)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/radios/{radio_id}/exclude")
def exclude_track_radio(
    radio_id: int,
    payload: RadioExcludeRequest,
    services: AppServices = Depends(get_services),
):
    updated = _svc(services).exclude_from_radio(radio_id, payload.track_id)
    if updated is None:
        raise HTTPException(status_code=404, detail="Session radio introuvable.")
    return updated


# ---------------------------------------------------------------------------
# Musical games
# ---------------------------------------------------------------------------


@router.get("/games/summary")
def get_games_summary(services: AppServices = Depends(get_services)):
    return _svc(services).get_games_summary()


@router.get("/games/blind-test")
def start_blind_test(
    count: int = Query(default=5, ge=1, le=15),
    difficulty: str = Query(default="medium", pattern="^(easy|medium|hard)$"),
    clip_seconds: int = Query(default=12, ge=5, le=30),
    mode: str = Query(default="title", pattern="^(title|artist|album)$"),
    services: AppServices = Depends(get_services),
):
    return _svc(services).generate_blind_test(
        count=count, difficulty=difficulty, clip_seconds=clip_seconds, mode=mode
    )


@router.post("/games/blind-test/check")
def check_blind_test(
    payload: BlindTestCheckRequest,
    services: AppServices = Depends(get_services),
):
    try:
        return _svc(services).check_blind_test(
            track_id=payload.track_id,
            mode=payload.mode,
            answer=payload.answer,
            difficulty=payload.difficulty,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/games/covers")
def start_cover_game(
    count: int = Query(default=5, ge=1, le=12),
    difficulty: str = Query(default="medium", pattern="^(easy|medium|hard)$"),
    services: AppServices = Depends(get_services),
):
    return _svc(services).generate_cover_game(count=count, difficulty=difficulty)


@router.post("/games/covers/check")
def check_cover_game(
    payload: CoverCheckRequest,
    services: AppServices = Depends(get_services),
):
    try:
        return _svc(services).check_cover(
            album_id=payload.album_id,
            answer=payload.answer,
            year_guess=payload.year_guess,
            difficulty=payload.difficulty,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/games/years")
def start_years_game(
    count: int = Query(default=5, ge=1, le=15),
    difficulty: str = Query(default="medium", pattern="^(easy|medium|hard)$"),
    services: AppServices = Depends(get_services),
):
    return _svc(services).generate_years_game(count=count, difficulty=difficulty)


@router.post("/games/years/check")
def check_years_game(
    payload: YearsCheckRequest,
    services: AppServices = Depends(get_services),
):
    try:
        return _svc(services).check_years(
            item_type=payload.item_type,
            item_id=payload.item_id,
            year_guess=payload.year_guess,
            difficulty=payload.difficulty,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/games/quiz")
def start_culture_quiz(
    count: int = Query(default=5, ge=1, le=15),
    difficulty: str = Query(default="medium", pattern="^(easy|medium|hard)$"),
    services: AppServices = Depends(get_services),
):
    return _svc(services).generate_quiz(count=count, difficulty=difficulty)


@router.post("/games/sessions", status_code=201)
def save_game(
    payload: GameSaveRequest,
    services: AppServices = Depends(get_services),
):
    return _svc(services).save_game(
        game_type=payload.game_type,
        difficulty=payload.difficulty,
        score=payload.score,
        max_score=payload.max_score,
        correct_count=payload.correct_count,
        attempts_count=payload.attempts_count,
        details=payload.details,
    )

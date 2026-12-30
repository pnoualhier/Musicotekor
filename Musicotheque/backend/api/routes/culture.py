"""FastAPI routes for the Musicotekor Culture module (Chansonor editorial catalog & library links)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from ...culture.service import CultureService
from ..dependencies import AppServices, get_services

router = APIRouter(prefix="/api/culture", tags=["culture"])


def _culture(services: AppServices) -> CultureService:
    return CultureService(services.library.db)


class ImportRequest(BaseModel):
    run_matching: bool = True


class MatchUpdateRequest(BaseModel):
    confidence_level: str = Field(..., pattern="^(manual_confirmed|manual_rejected)$")
    notes: str | None = Field(default=None, max_length=1000)


class ManualLinkRequest(BaseModel):
    culture_song_id: int = Field(..., ge=1)
    track_id: int = Field(..., ge=1)
    version_label: str | None = Field(default=None, max_length=128)
    notes: str | None = Field(default=None, max_length=1000)


@router.get("/stats")
def get_culture_stats(services: AppServices = Depends(get_services)):
    return _culture(services).get_stats()


@router.post("/import")
def trigger_chansonor_import(
    payload: ImportRequest | None = None,
    services: AppServices = Depends(get_services),
):
    req = payload or ImportRequest()
    try:
        result = _culture(services).run_import(run_matching=req.run_matching)
        services.ws_manager.broadcast_threadsafe(
            "library_notification",
            {"action": "culture_imported", "totals": result["import"]["totals"]},
        )
        return result
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Échec de l'import Chansonor : {exc}") from exc


@router.get("/imports")
def list_import_runs(
    limit: int = Query(default=10, ge=1, le=50),
    services: AppServices = Depends(get_services),
):
    return {"items": _culture(services).get_import_runs(limit=limit)}


@router.get("/search")
def culture_search(
    q: str = Query(..., min_length=1, max_length=256),
    limit: int = Query(default=8, ge=1, le=30),
    services: AppServices = Depends(get_services),
):
    return _culture(services).search(q, limit=limit)


@router.get("/artists")
def list_culture_artists(
    search: str | None = Query(default=None, max_length=256),
    region: str | None = Query(default=None, max_length=256),
    style: str | None = Query(default=None, max_length=256),
    local_only: bool = Query(default=False),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=48, ge=1, le=200),
    services: AppServices = Depends(get_services),
):
    return _culture(services).list_artists(
        search=search,
        region=region,
        style=style,
        local_only=local_only,
        offset=offset,
        limit=limit,
    )


@router.get("/artists/{artist_id}")
def get_culture_artist(artist_id: int, services: AppServices = Depends(get_services)):
    detail = _culture(services).get_artist_detail(artist_id)
    if detail is None:
        raise HTTPException(status_code=404, detail="Artiste culturel introuvable.")
    return detail


@router.get("/albums")
def list_culture_albums(
    search: str | None = Query(default=None, max_length=256),
    artist_id: int | None = Query(default=None, ge=1),
    format_filter: str | None = Query(default=None, alias="format", max_length=128),
    local_only: bool = Query(default=False),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=48, ge=1, le=200),
    services: AppServices = Depends(get_services),
):
    return _culture(services).list_albums(
        search=search,
        artist_id=artist_id,
        format_filter=format_filter,
        local_only=local_only,
        offset=offset,
        limit=limit,
    )


@router.get("/albums/{album_id}")
def get_culture_album(album_id: int, services: AppServices = Depends(get_services)):
    detail = _culture(services).get_album_detail(album_id)
    if detail is None:
        raise HTTPException(status_code=404, detail="Album culturel introuvable.")
    return detail


@router.get("/songs")
def list_culture_songs(
    search: str | None = Query(default=None, max_length=256),
    artist_id: int | None = Query(default=None, ge=1),
    album_id: int | None = Query(default=None, ge=1),
    style: str | None = Query(default=None, max_length=256),
    analyzed_only: bool = Query(default=False),
    local_only: bool = Query(default=False),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    services: AppServices = Depends(get_services),
):
    return _culture(services).list_songs(
        search=search,
        artist_id=artist_id,
        album_id=album_id,
        style=style,
        analyzed_only=analyzed_only,
        local_only=local_only,
        offset=offset,
        limit=limit,
    )


@router.get("/songs/{song_id}")
def get_culture_song(song_id: int, services: AppServices = Depends(get_services)):
    detail = _culture(services).get_song_detail(song_id)
    if detail is None:
        raise HTTPException(status_code=404, detail="Fiche chanson introuvable.")
    return detail


@router.get("/articles")
def list_culture_articles(
    category: str | None = Query(default=None, max_length=256),
    services: AppServices = Depends(get_services),
):
    return _culture(services).list_articles(category=category)


@router.get("/glossary")
def list_culture_glossary(
    search: str | None = Query(default=None, max_length=256),
    category: str | None = Query(default=None, max_length=256),
    services: AppServices = Depends(get_services),
):
    return _culture(services).list_glossary(search=search, category=category)


@router.get("/timeline")
def list_culture_timeline(services: AppServices = Depends(get_services)):
    return _culture(services).list_timeline()


@router.get("/guided-paths")
def list_culture_guided_paths(services: AppServices = Depends(get_services)):
    return _culture(services).list_guided_paths()


@router.get("/collections")
def list_culture_collections(services: AppServices = Depends(get_services)):
    return _culture(services).list_collections()


@router.get("/matches")
def list_culture_matches(
    confidence: str | None = Query(default=None, pattern="^(all|certain|probable|ambiguous|manual_confirmed|manual_rejected)$"),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    services: AppServices = Depends(get_services),
):
    return _culture(services).list_matches(confidence=confidence, offset=offset, limit=limit)


@router.post("/matches/run")
def run_culture_matching(services: AppServices = Depends(get_services)):
    stats = _culture(services).run_matching()
    services.ws_manager.broadcast_threadsafe(
        "library_notification",
        {"action": "culture_matched", "stats": stats},
    )
    return stats


@router.patch("/matches/{link_id}")
def update_culture_match(
    link_id: int,
    payload: MatchUpdateRequest,
    services: AppServices = Depends(get_services),
):
    updated = _culture(services).update_match(link_id, payload.confidence_level, notes=payload.notes)
    if updated is None:
        raise HTTPException(status_code=404, detail="Correspondance introuvable.")
    return updated


@router.post("/matches", status_code=201)
def create_manual_culture_link(
    payload: ManualLinkRequest,
    services: AppServices = Depends(get_services),
):
    try:
        return _culture(services).create_manual_link(
            payload.culture_song_id,
            payload.track_id,
            version_label=payload.version_label,
            notes=payload.notes,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.delete("/matches/{link_id}")
def delete_culture_match(link_id: int, services: AppServices = Depends(get_services)):
    if not _culture(services).delete_link(link_id):
        raise HTTPException(status_code=404, detail="Correspondance introuvable.")
    return {"deleted": True, "id": link_id}

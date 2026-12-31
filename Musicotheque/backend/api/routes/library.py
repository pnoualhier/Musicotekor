"""Library read-only query routes and authorized audio streaming endpoint."""

from __future__ import annotations

import mimetypes
import os
import re
from typing import Iterator

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel

from ...core.metadata import TagWriteError
from ..dependencies import AppServices, get_services

router = APIRouter(prefix="/api/library", tags=["library"])


class FavoriteToggleRequest(BaseModel):
    is_favorite: bool | None = None


class TrackMetadataUpdateRequest(BaseModel):
    title: str | None = None
    artist: str | None = None
    album: str | None = None
    album_artist: str | None = None
    genre: str | None = None
    year: int | None = None
    track_number: int | None = None
    disc_number: int | None = None
    composer: str | None = None
    author: str | None = None
    comment: str | None = None
    confirm_write: bool = False


class CoverCachePurgeRequest(BaseModel):
    remove_all: bool = False


RANGE_RE = re.compile(r"^bytes=(\d*)-(\d*)$")
STREAM_CHUNK_SIZE = 64 * 1024


def _iter_file_range(path: str, start: int, end: int) -> Iterator[bytes]:
    with open(path, "rb") as fh:
        fh.seek(start)
        remaining = end - start + 1
        while remaining > 0:
            chunk = fh.read(min(STREAM_CHUNK_SIZE, remaining))
            if not chunk:
                break
            remaining -= len(chunk)
            yield chunk


@router.get("/tracks")
def list_tracks(
    search: str | None = Query(default=None, max_length=256),
    artist_id: int | None = Query(default=None, ge=1),
    album_id: int | None = Query(default=None, ge=1),
    genre_id: int | None = Query(default=None, ge=1),
    location_id: int | None = Query(default=None, ge=1),
    availability: str | None = Query(default=None, pattern="^(present|missing|inaccessible|disconnected)$"),
    file_format: str | None = Query(default=None, max_length=16),
    year_min: int | None = Query(default=None, ge=1000, le=2999),
    year_max: int | None = Query(default=None, ge=1000, le=2999),
    duration_min: float | None = Query(default=None, ge=0.0),
    duration_max: float | None = Query(default=None, ge=0.0),
    has_cover: bool | None = Query(default=None),
    favorite_only: bool = Query(default=False),
    played_only: bool = Query(default=False),
    sort_by: str = Query(default="title", max_length=32),
    sort_dir: str = Query(default="asc", pattern="^(asc|desc)$"),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=500),
    services: AppServices = Depends(get_services),
):
    return services.library.get_tracks(
        search=search,
        artist_id=artist_id,
        album_id=album_id,
        genre_id=genre_id,
        location_id=location_id,
        availability=availability,
        file_format=file_format,
        year_min=year_min,
        year_max=year_max,
        duration_min=duration_min,
        duration_max=duration_max,
        has_cover=has_cover,
        favorite_only=favorite_only,
        played_only=played_only,
        sort_by=sort_by,
        sort_dir=sort_dir,
        offset=offset,
        limit=limit,
    )


@router.get("/favorites")
def list_favorites(
    search: str | None = Query(default=None, max_length=256),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=200, ge=1, le=500),
    services: AppServices = Depends(get_services),
):
    return services.library.get_tracks(
        search=search,
        favorite_only=True,
        sort_by="title",
        sort_dir="asc",
        offset=offset,
        limit=limit,
    )


@router.post("/tracks/{track_id}/favorite")
def toggle_favorite(
    track_id: int,
    payload: FavoriteToggleRequest | None = None,
    services: AppServices = Depends(get_services),
):
    desired = payload.is_favorite if payload is not None else None
    updated = services.library.set_track_favorite(track_id, is_favorite=desired)
    if updated is None:
        raise HTTPException(status_code=404, detail="Piste introuvable.")
    return updated


@router.get("/tracks/{track_id}")
def get_track(track_id: int, services: AppServices = Depends(get_services)):
    track = services.library.get_track(track_id)
    if track is None:
        raise HTTPException(status_code=404, detail="Piste introuvable.")
    return track


@router.patch("/tracks/{track_id}/metadata")
def update_track_metadata(
    track_id: int,
    payload: TrackMetadataUpdateRequest,
    services: AppServices = Depends(get_services),
):
    if payload.confirm_write is not True:
        raise HTTPException(
            status_code=400,
            detail="Confirmation explicite requise (confirm_write=true) avant d'écrire dans le fichier audio.",
        )
    patch = payload.model_dump(exclude_unset=True, exclude={"confirm_write"})
    try:
        return services.library.update_track_metadata(track_id, patch, confirm_write=True)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except TagWriteError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/tracks/{track_id}/stream")
def stream_track(
    track_id: int,
    request: Request,
    services: AppServices = Depends(get_services),
):
    """Read-only HTTP Range stream strictly confined to authorized scan locations."""
    track = services.library.get_track(track_id)
    if track is None:
        raise HTTPException(status_code=404, detail="Piste introuvable.")

    file_path = track["file_path"]
    if not services.library.is_track_path_authorized(file_path):
        raise HTTPException(status_code=403, detail="Accès refusé : chemin hors des emplacements autorisés.")

    if not os.path.isfile(file_path):
        raise HTTPException(status_code=404, detail="Fichier audio indisponible sur le disque.")

    file_size = os.path.getsize(file_path)
    media_type = mimetypes.guess_type(file_path)[0] or "application/octet-stream"
    range_header = request.headers.get("range")

    if range_header:
        match = RANGE_RE.match(range_header.strip())
        if not match:
            raise HTTPException(status_code=416, detail="En-tête Range invalide.")
        start_s, end_s = match.groups()
        start = int(start_s) if start_s else 0
        end = int(end_s) if end_s else file_size - 1
        if start >= file_size or end < start:
            raise HTTPException(status_code=416, detail="Plage d'octets hors limites.")
        end = min(end, file_size - 1)
        headers = {
            "Content-Range": f"bytes {start}-{end}/{file_size}",
            "Accept-Ranges": "bytes",
            "Content-Length": str(end - start + 1),
            "X-Content-Type-Options": "nosniff",
        }
        return StreamingResponse(
            _iter_file_range(file_path, start, end),
            status_code=206,
            media_type=media_type,
            headers=headers,
        )

    headers = {
        "Accept-Ranges": "bytes",
        "Content-Length": str(file_size),
        "X-Content-Type-Options": "nosniff",
    }
    return StreamingResponse(
        _iter_file_range(file_path, 0, max(0, file_size - 1)),
        status_code=200,
        media_type=media_type,
        headers=headers,
    )


@router.get("/artists")
def list_artists(
    search: str | None = Query(default=None, max_length=256),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    services: AppServices = Depends(get_services),
):
    return services.library.get_artists(search=search, offset=offset, limit=limit)


@router.get("/albums")
def list_albums(
    search: str | None = Query(default=None, max_length=256),
    artist_id: int | None = Query(default=None, ge=1),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    services: AppServices = Depends(get_services),
):
    return services.library.get_albums(search=search, artist_id=artist_id, offset=offset, limit=limit)


@router.get("/albums/{album_id}")
def get_album(album_id: int, services: AppServices = Depends(get_services)):
    album = services.library.get_album_detail(album_id)
    if album is None:
        raise HTTPException(status_code=404, detail="Album introuvable.")
    return album


@router.get("/albums/{album_id}/cover")
def get_album_cover(album_id: int, services: AppServices = Depends(get_services)):
    cover = services.library.get_album_cover(album_id)
    if cover is None:
        raise HTTPException(status_code=404, detail="Aucune pochette authentique disponible.")
    data, mime, source = cover
    return Response(
        content=data,
        media_type=mime,
        headers={
            "Cache-Control": "private, max-age=3600",
            "X-Content-Type-Options": "nosniff",
            "X-Cover-Source": source,
        },
    )


@router.get("/covers/cache")
def get_cover_cache_stats(services: AppServices = Depends(get_services)):
    return services.library.get_cover_cache_stats()


@router.post("/covers/cache/purge")
def purge_cover_cache(
    payload: CoverCachePurgeRequest | None = None,
    services: AppServices = Depends(get_services),
):
    remove_all = payload.remove_all if payload is not None else False
    return services.library.purge_cover_cache(remove_all=remove_all)


@router.get("/genres")
def list_genres(services: AppServices = Depends(get_services)):
    return {"items": services.library.get_genres()}


@router.get("/stats")
def library_stats(services: AppServices = Depends(get_services)):
    return services.library.get_stats()


@router.get("/duplicates")
def list_duplicates(
    mode: str = Query(default="metadata", pattern="^(metadata|exact|size|probable)$"),
    services: AppServices = Depends(get_services),
):
    if mode == "exact":
        return {"mode": "exact", "groups": services.library.duplicates.find_exact_duplicates()}
    if mode == "size":
        return {"mode": "size", "groups": services.library.duplicates.find_by_size()}
    if mode == "probable":
        return {"mode": "probable", "groups": services.library.duplicates.find_probable()}
    return {"mode": "metadata", "groups": services.library.duplicates.find_by_metadata()}

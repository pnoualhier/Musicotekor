"""Library read-only query routes and authorized audio streaming endpoint."""

from __future__ import annotations

import base64
import binascii
import hashlib
import mimetypes
import os
import re
from dataclasses import asdict
from typing import Iterator

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, Field

from ...core.artist_images import MAX_IMAGE_BYTES, ArtistImageError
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


class ArtistImageRequest(BaseModel):
    content_base64: str = Field(..., max_length=MAX_IMAGE_BYTES * 4 // 3 + 8)


class MissingPurgeRequest(BaseModel):
    track_ids: list[int] = Field(..., min_length=1, max_length=100_000)
    include_in_playlists: bool = False
    confirm: bool = False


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


def track_query(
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
    rating_min: int | None = Query(default=None, ge=1, le=5),
    unrated: bool = Query(default=False),
    personal_tag: str | None = Query(default=None, max_length=40),
    sort_by: str = Query(default="title", max_length=32),
    sort_dir: str = Query(default="asc", pattern="^(asc|desc)$"),
) -> dict[str, Any]:
    """Filters and sort shared by the routes listing tracks."""
    return {
        "search": search,
        "artist_id": artist_id,
        "album_id": album_id,
        "genre_id": genre_id,
        "location_id": location_id,
        "availability": availability,
        "file_format": file_format,
        "year_min": year_min,
        "year_max": year_max,
        "duration_min": duration_min,
        "duration_max": duration_max,
        "has_cover": has_cover,
        "favorite_only": favorite_only,
        "played_only": played_only,
        "rating_min": rating_min,
        "unrated": unrated,
        "personal_tag": personal_tag,
        "sort_by": sort_by,
        "sort_dir": sort_dir,
    }


@router.get("/tracks")
def list_tracks(
    query: dict[str, Any] = Depends(track_query),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=500),
    services: AppServices = Depends(get_services),
):
    return services.library.get_tracks(**query, offset=offset, limit=limit)


@router.get("/track-ids")
def list_track_ids(query: dict[str, Any] = Depends(track_query), services: AppServices = Depends(get_services)):
    """Ids of every matching track, in order: to play or select a list without downloading it."""
    return {"ids": services.library.get_track_ids(**query)}


@router.post("/search-index/rebuild")
def rebuild_search_index(services: AppServices = Depends(get_services)):
    try:
        return services.library.rebuild_search_index()
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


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


@router.get("/missing")
def list_missing_tracks(
    search: str | None = Query(default=None, max_length=256),
    location_id: int | None = Query(default=None, ge=1),
    playlists: str = Query(default="all", pattern="^(all|in_playlist|not_in_playlist)$"),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    services: AppServices = Depends(get_services),
):
    return services.library.get_missing_tracks(
        search=search, location_id=location_id, playlist_filter=playlists, offset=offset, limit=limit
    )


@router.post("/missing/preview")
def preview_missing_purge(payload: MissingPurgeRequest, services: AppServices = Depends(get_services)):
    return services.library.preview_missing_purge(
        payload.track_ids, include_in_playlists=payload.include_in_playlists
    )


@router.post("/missing/purge")
def purge_missing_tracks(payload: MissingPurgeRequest, services: AppServices = Depends(get_services)):
    """Manual purge: removes the selected missing entries from SQLite, never a file."""
    try:
        result = services.library.purge_missing_tracks(
            payload.track_ids, confirm=payload.confirm, include_in_playlists=payload.include_in_playlists
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:  # the safety backup failed: nothing was purged
        raise HTTPException(status_code=500, detail=f"Purge annulée : {exc}") from exc
    purged = set(result.pop("purged_ids"))
    if purged:
        services.player.forget_tracks(purged)
    return result


@router.get("/tracks/{track_id}")
def get_track(track_id: int, services: AppServices = Depends(get_services)):
    track = services.library.get_track(track_id)
    if track is None:
        raise HTTPException(status_code=404, detail="Piste introuvable.")
    return track


@router.get("/tracks/{track_id}/lyrics")
def get_track_lyrics(track_id: int, services: AppServices = Depends(get_services)):
    try:
        return services.library.get_lyrics(track_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc


@router.get("/tracks/{track_id}/replaygain")
def get_track_replaygain(track_id: int, services: AppServices = Depends(get_services)):
    values = services.library.replaygain.for_track(track_id)
    if values is None:
        raise HTTPException(status_code=404, detail="Piste introuvable.")
    return {"track_id": track_id, **asdict(values)}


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
        updated = services.library.update_track_metadata(track_id, patch, confirm_write=True)
        services.player.refresh_current_track()
        return updated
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
        if not start_s and not end_s:
            raise HTTPException(status_code=416, detail="En-tête Range invalide.")
        # « bytes=-500 » asks for the last 500 bytes.
        start = int(start_s) if start_s else max(0, file_size - int(end_s))
        end = int(end_s) if start_s and end_s else file_size - 1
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


@router.get("/artists/{artist_id}/image")
def get_artist_image(artist_id: int, request: Request, services: AppServices = Depends(get_services)):
    """Local image only (custom, artist file, or a representative album cover); 404 means placeholder."""
    try:
        image = services.library.artist_images.get(artist_id)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    if image is None:
        raise HTTPException(status_code=404, detail="Aucune image locale pour cet artiste.")
    data, mime, source = image
    etag = f'"{hashlib.sha256(data).hexdigest()[:32]}"'
    headers = {"Cache-Control": "private, no-cache", "ETag": etag, "X-Image-Source": source}
    if request.headers.get("if-none-match") == etag:
        return Response(status_code=304, headers=headers)
    return Response(content=data, media_type=mime, headers=headers)


@router.put("/artists/{artist_id}/image")
def set_artist_image(artist_id: int, payload: ArtistImageRequest, services: AppServices = Depends(get_services)):
    try:
        services.library.artist_images.set_custom(artist_id, base64.b64decode(payload.content_base64, validate=True))
    except binascii.Error as exc:
        raise HTTPException(status_code=400, detail="Image illisible.") from exc
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ArtistImageError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except OSError as exc:
        raise HTTPException(status_code=500, detail=f"Enregistrement impossible : {exc.strerror or exc}") from exc
    return {"artist_id": artist_id, "source": "custom"}


@router.delete("/artists/{artist_id}/image")
def remove_artist_image(artist_id: int, services: AppServices = Depends(get_services)):
    try:
        return {"artist_id": artist_id, "removed": services.library.artist_images.remove_custom(artist_id)}
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/albums/{album_id}/replaygain")
def get_album_replaygain(album_id: int, services: AppServices = Depends(get_services)):
    return services.library.replaygain.for_album(album_id)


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

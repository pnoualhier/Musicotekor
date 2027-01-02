"""Playlist CRUD and track ordering routes."""

from __future__ import annotations

import base64
import binascii
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import asc, func, select
from sqlalchemy.orm import joinedload

from ...core.library_manager import serialize_track
from ...core.m3u import MAX_PLAYLIST_BYTES, PlaylistFormatError
from ...core.playlist_io import (
    PlaylistExportError,
    export_playlist_bytes,
    export_playlist_to_directory,
    import_playlist,
    playlist_track_counts,
    read_playlist_file,
)
from ...database.models import Playlist, PlaylistTrack, Track, utcnow
from ..dependencies import AppServices, get_services

router = APIRouter(prefix="/api/playlists", tags=["playlists"])


class PlaylistCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=256)
    description: str | None = Field(default=None, max_length=1024)


class PlaylistUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=256)
    description: str | None = Field(default=None, max_length=1024)


class PlaylistAddTracksRequest(BaseModel):
    track_ids: list[int] = Field(..., min_length=1)


class PlaylistReorderRequest(BaseModel):
    track_ids: list[int]


class PlaylistImportRequest(BaseModel):
    """Either the content of a playlist file (base64), or the path of one on this computer."""

    content_base64: str | None = Field(default=None, max_length=MAX_PLAYLIST_BYTES * 4 // 3 + 8)
    filename: str = Field(default="", max_length=1024)
    path: str | None = Field(default=None, max_length=4096)
    base_dir: str | None = Field(default=None, max_length=4096)
    name: str | None = Field(default=None, max_length=256)
    keep_duplicates: bool = False
    dry_run: bool = True


class PlaylistExportRequest(BaseModel):
    directory: str = Field(..., min_length=1, max_length=4096)
    format: str = Field(default="m3u8", pattern="^(m3u|m3u8)$")
    relative_paths: bool = False
    overwrite: bool = False


def _serialize_playlist(playlist: Playlist, *, include_tracks: bool = False, track_count: int | None = None) -> dict:
    data = {
        "id": playlist.id,
        "name": playlist.name,
        "description": playlist.description,
        "created_at": playlist.created_at.isoformat() if playlist.created_at else None,
        "updated_at": playlist.updated_at.isoformat() if playlist.updated_at else None,
        "track_count": track_count if track_count is not None else len(playlist.entries),
    }
    if include_tracks:
        data["tracks"] = [
            {"position": entry.position, "track": serialize_track(entry.track)}
            for entry in sorted(playlist.entries, key=lambda e: e.position)
        ]
    return data


@router.get("")
def list_playlists(services: AppServices = Depends(get_services)):
    with services.library.db.session() as session:
        playlists = session.execute(select(Playlist).order_by(asc(Playlist.name))).scalars().all()
        counts = playlist_track_counts(session)
        return {"items": [_serialize_playlist(pl, track_count=counts.get(pl.id, 0)) for pl in playlists]}


@router.post("/import")
def import_m3u(payload: PlaylistImportRequest, services: AppServices = Depends(get_services)):
    """Match an M3U/M3U8 file with the library. dry_run=true (default) only returns the report."""
    if (payload.content_base64 is None) == (payload.path is None):
        raise HTTPException(status_code=400, detail="Fournissez soit le contenu, soit le chemin de la playlist.")
    try:
        if payload.path is not None:
            data, source = read_playlist_file(payload.path)
            filename, base_dir = source.name, payload.base_dir or str(source.parent)
        else:
            data = base64.b64decode(payload.content_base64 or "", validate=True)
            filename, base_dir = payload.filename, payload.base_dir
        report = import_playlist(
            services.library.db,
            data,
            filename=filename,
            name=payload.name,
            base_dir=base_dir or None,
            keep_duplicates=payload.keep_duplicates,
            dry_run=payload.dry_run,
        )
    except binascii.Error as exc:
        raise HTTPException(status_code=400, detail="Contenu de playlist illisible (base64 invalide).") from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except PlaylistFormatError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if report["playlist"] is not None:
        services.library.notify("playlist_imported", playlist_id=report["playlist"]["id"])
    return report


@router.get("/{playlist_id}/export")
def download_m3u(
    playlist_id: int,
    format: str = Query(default="m3u8", pattern="^(m3u|m3u8)$"),
    services: AppServices = Depends(get_services),
):
    """Download the playlist (absolute paths); the browser or the desktop window asks where to save it."""
    try:
        result = export_playlist_bytes(services.library.db, playlist_id, extension=f".{format}")
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return Response(
        content=result["content"],
        media_type="audio/x-mpegurl; charset=utf-8",
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(result['filename'], safe='')}",
            "X-Skipped-Tracks": str(len(result["skipped"])),
        },
    )


@router.post("/{playlist_id}/export")
def export_m3u(playlist_id: int, payload: PlaylistExportRequest, services: AppServices = Depends(get_services)):
    """Write the playlist in a directory chosen by the user."""
    try:
        return export_playlist_to_directory(
            services.library.db,
            playlist_id,
            payload.directory,
            extension=f".{payload.format}",
            relative_paths=payload.relative_paths,
            overwrite=payload.overwrite,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except FileExistsError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except PlaylistExportError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("", status_code=201)
def create_playlist(payload: PlaylistCreateRequest, services: AppServices = Depends(get_services)):
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Le nom de la playlist ne peut pas être vide.")
    with services.library.db.session(write=True) as session:
        existing = session.execute(select(Playlist).where(Playlist.name == name)).scalar_one_or_none()
        if existing is not None:
            raise HTTPException(status_code=409, detail="Une playlist porte déjà ce nom.")
        playlist = Playlist(name=name, description=payload.description)
        session.add(playlist)
        session.flush()
        return {
            "id": playlist.id,
            "name": playlist.name,
            "description": playlist.description,
            "track_count": 0,
        }


@router.get("/{playlist_id}")
def get_playlist(playlist_id: int, services: AppServices = Depends(get_services)):
    with services.library.db.session() as session:
        playlist = session.execute(
            select(Playlist)
            .options(
                joinedload(Playlist.entries)
                .joinedload(PlaylistTrack.track)
                .joinedload(Track.artist),
                joinedload(Playlist.entries)
                .joinedload(PlaylistTrack.track)
                .joinedload(Track.album_artist),
                joinedload(Playlist.entries)
                .joinedload(PlaylistTrack.track)
                .joinedload(Track.album),
                joinedload(Playlist.entries)
                .joinedload(PlaylistTrack.track)
                .joinedload(Track.genre),
                joinedload(Playlist.entries)
                .joinedload(PlaylistTrack.track)
                .joinedload(Track.pref),
            )
            .where(Playlist.id == playlist_id)
        ).scalars().unique().first()
        if playlist is None:
            raise HTTPException(status_code=404, detail="Playlist introuvable.")
        return _serialize_playlist(playlist, include_tracks=True)


@router.patch("/{playlist_id}")
def update_playlist(
    playlist_id: int,
    payload: PlaylistUpdateRequest,
    services: AppServices = Depends(get_services),
):
    with services.library.db.session(write=True) as session:
        playlist = session.get(Playlist, playlist_id)
        if playlist is None:
            raise HTTPException(status_code=404, detail="Playlist introuvable.")
        if payload.name is not None:
            cleaned = payload.name.strip()
            if not cleaned:
                raise HTTPException(status_code=400, detail="Le nom ne peut pas être vide.")
            clash = session.execute(
                select(Playlist).where(Playlist.name == cleaned, Playlist.id != playlist_id)
            ).scalar_one_or_none()
            if clash is not None:
                raise HTTPException(status_code=409, detail="Une playlist porte déjà ce nom.")
            playlist.name = cleaned
        if payload.description is not None:
            playlist.description = payload.description
        playlist.updated_at = utcnow()
        session.flush()
        count = int(
            session.execute(
                select(func.count(PlaylistTrack.id)).where(PlaylistTrack.playlist_id == playlist_id)
            ).scalar_one()
        )
        return {
            "id": playlist.id,
            "name": playlist.name,
            "description": playlist.description,
            "track_count": count,
        }


@router.delete("/{playlist_id}")
def delete_playlist(playlist_id: int, services: AppServices = Depends(get_services)):
    with services.library.db.session(write=True) as session:
        playlist = session.get(Playlist, playlist_id)
        if playlist is None:
            raise HTTPException(status_code=404, detail="Playlist introuvable.")
        session.delete(playlist)
    return {"deleted": True, "id": playlist_id}


@router.post("/{playlist_id}/tracks")
def add_tracks_to_playlist(
    playlist_id: int,
    payload: PlaylistAddTracksRequest,
    services: AppServices = Depends(get_services),
):
    with services.library.db.session(write=True) as session:
        playlist = session.get(Playlist, playlist_id)
        if playlist is None:
            raise HTTPException(status_code=404, detail="Playlist introuvable.")
        current_max = session.execute(
            select(func.coalesce(func.max(PlaylistTrack.position), -1)).where(
                PlaylistTrack.playlist_id == playlist_id
            )
        ).scalar_one()
        pos = int(current_max) + 1
        wanted = payload.track_ids
        known: set[int] = set()
        for start in range(0, len(wanted), 1000):
            known.update(session.scalars(select(Track.id).where(Track.id.in_(wanted[start : start + 1000]))))
        if unknown := [tid for tid in wanted if tid not in known]:
            raise HTTPException(status_code=404, detail=f"Piste introuvable (id={unknown[0]}).")
        session.add_all(
            PlaylistTrack(playlist_id=playlist_id, track_id=tid, position=pos + i) for i, tid in enumerate(wanted)
        )
        playlist.updated_at = utcnow()
    return {"playlist_id": playlist_id, "added": len(wanted)}


@router.delete("/{playlist_id}/tracks/{track_id}")
def remove_track_from_playlist(
    playlist_id: int,
    track_id: int,
    services: AppServices = Depends(get_services),
):
    with services.library.db.session(write=True) as session:
        entries = session.execute(
            select(PlaylistTrack)
            .where(PlaylistTrack.playlist_id == playlist_id)
            .order_by(asc(PlaylistTrack.position))
        ).scalars().all()
        remaining = [e for e in entries if e.track_id != track_id]
        if len(remaining) == len(entries):
            raise HTTPException(status_code=404, detail="Piste absente de la playlist.")
        for e in entries:
            session.delete(e)
        session.flush()
        for idx, e in enumerate(remaining):
            session.add(PlaylistTrack(playlist_id=playlist_id, track_id=e.track_id, position=idx))
        playlist = session.get(Playlist, playlist_id)
        if playlist is not None:
            playlist.updated_at = utcnow()
    return {"deleted": True, "playlist_id": playlist_id, "track_id": track_id}


@router.delete("/{playlist_id}/entries/{position}")
def remove_playlist_entry(playlist_id: int, position: int, services: AppServices = Depends(get_services)):
    """Remove one entry by position: other occurrences of the same track stay in the playlist."""
    with services.library.db.session(write=True) as session:
        entries = session.execute(
            select(PlaylistTrack)
            .where(PlaylistTrack.playlist_id == playlist_id)
            .order_by(asc(PlaylistTrack.position))
        ).scalars().all()
        target = next((e for e in entries if e.position == position), None)
        if target is None:
            raise HTTPException(status_code=404, detail="Entrée absente de la playlist.")
        session.delete(target)
        session.flush()
        for entry in entries:  # ascending order: each freed position is reused without conflict
            if entry.position > position:
                entry.position -= 1
                session.flush()
        playlist = session.get(Playlist, playlist_id)
        if playlist is not None:
            playlist.updated_at = utcnow()
        track_id = target.track_id
    return {"deleted": True, "playlist_id": playlist_id, "position": position, "track_id": track_id}


@router.put("/{playlist_id}/reorder")
def reorder_playlist(
    playlist_id: int,
    payload: PlaylistReorderRequest,
    services: AppServices = Depends(get_services),
):
    with services.library.db.session(write=True) as session:
        playlist = session.get(Playlist, playlist_id)
        if playlist is None:
            raise HTTPException(status_code=404, detail="Playlist introuvable.")
        existing_entries = session.execute(
            select(PlaylistTrack).where(PlaylistTrack.playlist_id == playlist_id)
        ).scalars().all()
        for entry in existing_entries:
            session.delete(entry)
        session.flush()
        for idx, tid in enumerate(payload.track_ids):
            if session.get(Track, tid) is None:
                raise HTTPException(status_code=404, detail=f"Piste introuvable (id={tid}).")
            session.add(PlaylistTrack(playlist_id=playlist_id, track_id=tid, position=idx))
        playlist.updated_at = utcnow()
    return {"playlist_id": playlist_id, "count": len(payload.track_ids)}

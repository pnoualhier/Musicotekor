"""Playlist CRUD and track ordering routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import asc, func, select
from sqlalchemy.orm import joinedload

from ...core.library_manager import serialize_track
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


def _serialize_playlist(playlist: Playlist, *, include_tracks: bool = False) -> dict:
    data = {
        "id": playlist.id,
        "name": playlist.name,
        "description": playlist.description,
        "created_at": playlist.created_at.isoformat() if playlist.created_at else None,
        "updated_at": playlist.updated_at.isoformat() if playlist.updated_at else None,
        "track_count": len(playlist.entries) if playlist.entries is not None else 0,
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
        playlists = session.execute(
            select(Playlist).options(joinedload(Playlist.entries)).order_by(asc(Playlist.name))
        ).scalars().unique().all()
        return {"items": [_serialize_playlist(pl) for pl in playlists]}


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
        added = 0
        for tid in payload.track_ids:
            track = session.get(Track, tid)
            if track is None:
                raise HTTPException(status_code=404, detail=f"Piste introuvable (id={tid}).")
            session.add(PlaylistTrack(playlist_id=playlist_id, track_id=tid, position=pos))
            pos += 1
            added += 1
        playlist.updated_at = utcnow()
    return {"playlist_id": playlist_id, "added": added}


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

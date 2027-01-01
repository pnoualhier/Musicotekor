"""Audio player control, queue, and engine selection routes."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from ...player.audio_player import AudioEngineError
from ...player.engine_factory import create_audio_engine, probe_available_engines
from ..dependencies import AppServices, get_services

router = APIRouter(prefix="/api/player", tags=["player"])


class PlayRequest(BaseModel):
    track_id: int | None = Field(default=None, ge=1)
    queue_ids: list[int] | None = Field(default=None)
    start_index: int | None = Field(default=None, ge=0)
    source: str = Field(default="library", max_length=64)


class SeekRequest(BaseModel):
    position_seconds: float = Field(..., ge=0.0)


class VolumeRequest(BaseModel):
    volume: int = Field(..., ge=0, le=100)


class MuteRequest(BaseModel):
    muted: bool | None = None


class ShuffleRequest(BaseModel):
    enabled: bool


class RepeatRequest(BaseModel):
    mode: str = Field(..., pattern="^(off|one|all)$")


class QueueUpdateRequest(BaseModel):
    track_ids: list[int]
    start_index: int = Field(default=0, ge=0)


class QueueAddRequest(BaseModel):
    track_ids: list[int] = Field(..., min_length=1)


class EngineSelectRequest(BaseModel):
    engine: str = Field(..., pattern="^(auto|vlc|qt|mpv|ffplay|null)$")


@router.get("/status")
def get_player_status(services: AppServices = Depends(get_services)):
    return services.player.get_status()


@router.get("/engines")
def list_engines(services: AppServices = Depends(get_services)):
    return {
        "active": services.player.engine.info.name,
        "engines": probe_available_engines(),
    }


@router.post("/engines/select")
def select_engine(payload: EngineSelectRequest, services: AppServices = Depends(get_services)):
    try:
        new_engine = create_audio_engine(payload.engine)
        services.player.swap_engine(new_engine)
        services.config.update({"player": {"preferred_engine": payload.engine}})
        return services.player.get_status()
    except AudioEngineError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


# A queue may hold the whole library: the details are sent for this many tracks at most.
QUEUE_WINDOW = 500


def _queue_view(services: AppServices) -> dict[str, Any]:
    """Queue with the details of the tracks around the current one.

    ``track_indexes`` gives the place of each of them in ``items`` (tracks that left the library are skipped).
    """
    snap = services.player.queue.snapshot()
    items = snap["items"]
    start = max(0, min(snap["current_index"] - 50, len(items) - QUEUE_WINDOW))
    window = items[start : start + QUEUE_WINDOW]
    by_id = {t["id"]: t for t in services.library.get_tracks_by_ids(window)}
    shown = [(start + i, by_id[tid]) for i, tid in enumerate(window) if tid in by_id]
    snap["tracks"] = [track for _, track in shown]
    snap["track_indexes"] = [index for index, _ in shown]
    return snap


@router.get("/queue")
def get_queue(include_tracks: bool = True, services: AppServices = Depends(get_services)):
    return _queue_view(services) if include_tracks else services.player.queue.snapshot()


@router.put("/queue")
def set_queue(payload: QueueUpdateRequest, services: AppServices = Depends(get_services)):
    services.player.queue.set_queue(payload.track_ids, start_index=payload.start_index)
    services.player.notify()
    return _queue_view(services)


@router.post("/queue/add")
def add_to_queue(payload: QueueAddRequest, services: AppServices = Depends(get_services)):
    services.player.queue.add(payload.track_ids)
    services.player.notify()
    return _queue_view(services)


@router.delete("/queue/{index}")
def remove_from_queue(index: int, services: AppServices = Depends(get_services)):
    if not services.player.queue.remove_at(index):
        raise HTTPException(status_code=404, detail="Index de file d'attente invalide.")
    services.player.notify()
    return _queue_view(services)


@router.post("/queue/clear")
def clear_queue(services: AppServices = Depends(get_services)):
    services.player.stop()
    services.player.queue.clear()
    services.player.notify()
    snap = services.player.queue.snapshot()
    snap["tracks"] = []
    return snap


@router.post("/play")
def play(payload: PlayRequest | None = None, services: AppServices = Depends(get_services)):
    req = payload or PlayRequest()
    try:
        return services.player.play_track_id(
            req.track_id,
            queue_ids=req.queue_ids,
            start_index=req.start_index,
            source=req.source,
        )
    except AudioEngineError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/pause")
def pause(services: AppServices = Depends(get_services)):
    return services.player.pause()


@router.post("/stop")
def stop(services: AppServices = Depends(get_services)):
    return services.player.stop()


@router.post("/next")
def next_track(services: AppServices = Depends(get_services)):
    try:
        return services.player.next()
    except AudioEngineError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/previous")
def previous_track(services: AppServices = Depends(get_services)):
    try:
        return services.player.previous()
    except AudioEngineError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/seek")
def seek(payload: SeekRequest, services: AppServices = Depends(get_services)):
    return services.player.seek(payload.position_seconds)


@router.post("/volume")
def set_volume(payload: VolumeRequest, services: AppServices = Depends(get_services)):
    status = services.player.set_volume(payload.volume)
    services.config.update({"player": {"volume": status["volume"]}})
    return status


@router.post("/mute")
def set_mute(payload: MuteRequest | None = None, services: AppServices = Depends(get_services)):
    desired = payload.muted if payload is not None else None
    return services.player.set_muted(desired)


@router.post("/shuffle")
def set_shuffle(payload: ShuffleRequest, services: AppServices = Depends(get_services)):
    status = services.player.set_shuffle(payload.enabled)
    services.config.update({"player": {"shuffle": status["shuffle"]}})
    return status


@router.post("/repeat")
def set_repeat(payload: RepeatRequest, services: AppServices = Depends(get_services)):
    status = services.player.set_repeat_mode(payload.mode)
    services.config.update({"player": {"repeat_mode": status["repeat_mode"]}})
    return status

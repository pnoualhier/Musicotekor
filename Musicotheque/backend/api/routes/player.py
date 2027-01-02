"""Audio player control, queue, and engine selection routes."""

from __future__ import annotations

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator

from ...player import equalizer as eq
from ...player.audio_player import AudioEngineError
from ...player.browser_engine import BrowserAudioEngine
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


def _checked_bands(value: list[float]) -> list[float]:
    if any(not -eq.GAIN_LIMIT_DB <= gain <= eq.GAIN_LIMIT_DB for gain in value):  # also refuses NaN
        raise ValueError(f"Chaque bande doit être comprise entre -{eq.GAIN_LIMIT_DB:g} et {eq.GAIN_LIMIT_DB:g} dB.")
    return value


class EqualizerRequest(BaseModel):
    enabled: bool | None = None
    bands: list[float] | None = Field(default=None, min_length=10, max_length=10)
    profile: str | None = Field(default=None, max_length=80)

    @field_validator("bands")
    @classmethod
    def check_bands(cls, value: list[float] | None) -> list[float] | None:
        return None if value is None else _checked_bands(value)


class EqualizerProfileRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=eq.MAX_NAME_LENGTH)
    bands: list[float] = Field(..., min_length=10, max_length=10)
    replace: bool = False

    @field_validator("bands")
    @classmethod
    def check_bands(cls, value: list[float]) -> list[float]:
        return _checked_bands(value)


class EngineSelectRequest(BaseModel):
    engine: str = Field(..., pattern="^(auto|vlc|qt|mpv|ffplay|browser|null)$")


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


def _equalizer_view(services: AppServices) -> dict[str, Any]:
    settings = services.config.get("player", {})
    profiles = [
        {"id": key, "name": name, "bands": list(bands), "builtin": True} for key, (name, bands) in eq.PRESETS.items()
    ] + [
        {"id": f"user:{p['name']}", "name": p["name"], "bands": p["bands"], "builtin": False}
        for p in eq.clean_profiles(settings.get("eq_profiles"))
    ]
    bands = list(eq.clean_bands(settings.get("eq_bands")) or eq.FLAT)
    # The profile is named only while the sliders still match it.
    chosen = next((p["id"] for p in profiles if p["id"] == settings.get("eq_profile") and p["bands"] == bands), None)
    info = services.player.engine.info
    return {
        "enabled": settings.get("eq_enabled") is True,
        "bands": bands,
        "profile": chosen,
        "profiles": profiles,
        "frequencies_hz": list(eq.BANDS_HZ),
        "limit_db": eq.GAIN_LIMIT_DB,
        "supported": info.supports_equalizer,
        "engine": info.display_name,
    }


@router.get("/equalizer")
def get_equalizer(services: AppServices = Depends(get_services)):
    return _equalizer_view(services)


@router.put("/equalizer")
def update_equalizer(payload: EqualizerRequest, services: AppServices = Depends(get_services)):
    patch: dict[str, Any] = {}
    if payload.enabled is not None:
        patch["eq_enabled"] = payload.enabled
    if payload.profile is not None:
        profile = next((p for p in _equalizer_view(services)["profiles"] if p["id"] == payload.profile), None)
        if profile is None:
            raise HTTPException(status_code=404, detail="Profil d'égaliseur introuvable.")
        patch |= {"eq_profile": profile["id"], "eq_bands": profile["bands"]}
    elif payload.bands is not None:
        patch["eq_bands"] = payload.bands
    if not patch:
        raise HTTPException(status_code=400, detail="Aucun réglage d'égaliseur fourni.")
    services.config.update({"player": patch})
    services.player.refresh_equalizer()
    return _equalizer_view(services)


@router.post("/equalizer/profiles", status_code=201)
def save_equalizer_profile(payload: EqualizerProfileRequest, services: AppServices = Depends(get_services)):
    name = " ".join(payload.name.split())
    if not name:
        raise HTTPException(status_code=400, detail="Le nom du profil est requis.")
    if name.casefold() in {builtin.casefold() for builtin, _ in eq.PRESETS.values()}:
        raise HTTPException(status_code=409, detail=f"« {name} » est un profil fourni : choisissez un autre nom.")
    profiles = eq.clean_profiles(services.config.get("player", {}).get("eq_profiles"))
    same = next((p for p in profiles if p["name"].casefold() == name.casefold()), None)
    if same is not None and not payload.replace:
        raise HTTPException(status_code=409, detail=f"Un profil nommé « {same['name']} » existe déjà.")
    if same is None and len(profiles) >= eq.MAX_PROFILES:
        raise HTTPException(status_code=400, detail=f"{eq.MAX_PROFILES} profils personnels au maximum.")
    profiles = [p for p in profiles if p is not same] + [{"name": name, "bands": payload.bands}]
    services.config.update(
        {"player": {"eq_profiles": profiles, "eq_bands": payload.bands, "eq_profile": f"user:{name}"}}
    )
    services.player.refresh_equalizer()
    return _equalizer_view(services)


@router.delete("/equalizer/profiles/{name:path}")
def delete_equalizer_profile(name: str, services: AppServices = Depends(get_services)):
    """The sliders keep their position: deleting a profile never changes the sound."""
    profiles = eq.clean_profiles(services.config.get("player", {}).get("eq_profiles"))
    kept = [p for p in profiles if p["name"] != name]
    if len(kept) == len(profiles):
        raise HTTPException(status_code=404, detail="Profil personnel introuvable.")
    services.config.update({"player": {"eq_profiles": kept}})
    return _equalizer_view(services)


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


# ---- sound played by a page of the interface (see player/browser_engine.py) --------------------------------

_CLIENT = Field(pattern=r"^[A-Za-z0-9-]{8,64}$")


class BrowserClaimRequest(BaseModel):
    client: str = _CLIENT
    unplayable: list[Annotated[str, Field(max_length=16)]] = Field(default_factory=list, max_length=40)


class BrowserReportRequest(BaseModel):
    client: str = _CLIENT
    load: int
    seek: int
    event: Literal["progress", "waiting", "paused", "ended", "blocked", "error"]
    position: float = Field(default=0.0, ge=0.0, le=1_000_000, allow_inf_nan=False)
    duration: float | None = Field(default=None, ge=0.0, le=1_000_000, allow_inf_nan=False)


class BrowserReleaseRequest(BaseModel):
    client: str = _CLIENT


def _browser_engine(services: AppServices) -> BrowserAudioEngine:
    engine = services.player.engine
    if not isinstance(engine, BrowserAudioEngine):
        raise HTTPException(status_code=409, detail="Le son ne sort pas dans le navigateur : choisissez ce moteur dans les Paramètres.")
    return engine


@router.post("/browser/claim")
def claim_browser_output(payload: BrowserClaimRequest, services: AppServices = Depends(get_services)):
    engine = _browser_engine(services)
    if engine.device is not None:  # lent to a phone: a page of the computer does not take it by itself
        raise HTTPException(status_code=409, detail="Le son sort sur un téléphone.")
    engine.claim(payload.client, payload.unplayable)
    services.player.notify()
    return services.player.get_status()


@router.post("/browser/report")
def report_browser_output(payload: BrowserReportRequest, services: AppServices = Depends(get_services)):
    engine = _browser_engine(services)
    result = engine.report(payload.client, payload.load, payload.seek, payload.event, payload.position, payload.duration)
    if result == "started":
        services.player.notify()
    return {"accepted": result != "ignored"}


@router.post("/browser/release")
def release_browser_output(payload: BrowserReleaseRequest, services: AppServices = Depends(get_services)):
    engine = _browser_engine(services)
    accepted = engine.release(payload.client)
    if engine.has_left():
        services.player.take_back_output(pause=True)
    return {"accepted": accepted}


@router.post("/output/computer")
def play_on_the_computer(services: AppServices = Depends(get_services)):
    """Takes the sound back from the phone, without interrupting the track."""
    services.player.take_back_output()
    return services.player.get_status()

"""Access from a phone: settings on the computer, sound on the phone."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from ...player.browser_engine import BrowserAudioEngine
from ...remote.access import RemoteAccess
from ...remote.devices import Device
from ...remote.gate import DEVICE_KEY
from ..dependencies import AppServices, get_services
from .player import BrowserClaimRequest

router = APIRouter(prefix="/api/remote", tags=["remote"])


class RemoteUpdateRequest(BaseModel):
    enabled: bool


def _access(request: Request) -> RemoteAccess:
    return request.app.state.remote


# async: everything about the door happens in the event loop, without locks.
@router.get("")
async def get_remote_access(access: RemoteAccess = Depends(_access)):
    return access.status()


@router.put("")
async def set_remote_access(
    payload: RemoteUpdateRequest, access: RemoteAccess = Depends(_access), services: AppServices = Depends(get_services)
):
    await access.set_enabled(payload.enabled)
    if not payload.enabled:
        services.player.take_back_output(pause=True)
    return access.status()


@router.post("/code")
async def new_pairing_code(access: RemoteAccess = Depends(_access)):
    if not access.status()["running"]:
        raise HTTPException(status_code=409, detail="L'accès depuis le téléphone n'est pas activé.")
    access.devices.new_code()
    return access.status()


@router.delete("/code")
async def cancel_pairing_code(access: RemoteAccess = Depends(_access)):
    access.devices.cancel_code()
    return access.status()


@router.delete("/devices/{device_id}")
async def forget_device(
    device_id: str, access: RemoteAccess = Depends(_access), services: AppServices = Depends(get_services)
):
    if access.devices.forget(device_id) is None:
        raise HTTPException(status_code=404, detail="Appareil introuvable.")
    access.gate.disconnect(device_id)
    engine = services.player.engine
    if isinstance(engine, BrowserAudioEngine) and engine.device and engine.device["id"] == device_id:
        services.player.take_back_output(pause=True)
    return access.status()


@router.post("/listen")
def listen_on_this_phone(payload: BrowserClaimRequest, request: Request, services: AppServices = Depends(get_services)):
    """The sound goes to the phone that asks. The queue, the history and the counters stay those of the Core player."""
    device: Device | None = request.scope.get(DEVICE_KEY)
    if device is None:
        raise HTTPException(status_code=403, detail="Cette action se fait sur le téléphone.")
    engine = BrowserAudioEngine(device={"id": device.id, "name": device.name})
    engine.claim(payload.client, payload.unplayable)
    services.player.lend_output(engine)
    return services.player.get_status()

"""Application settings endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from ..dependencies import AppServices, get_services

router = APIRouter(prefix="/api/settings", tags=["settings"])

ALLOWED_TOP_LEVEL_KEYS = {
    "supported_extensions",
    "excluded_directories",
    "exclude_hidden_files",
    "follow_symlinks",
    "watcher",
    "player",
    "general",
}


class SettingsUpdateRequest(BaseModel):
    supported_extensions: list[str] | None = None
    excluded_directories: list[str] | None = None
    exclude_hidden_files: bool | None = None
    follow_symlinks: bool | None = None
    watcher: dict[str, Any] | None = None
    player: dict[str, Any] | None = None
    general: dict[str, Any] | None = None


@router.get("")
def get_settings(services: AppServices = Depends(get_services)):
    return {
        "config_path": str(services.config.path),
        "settings": services.config.get_all(),
    }


@router.put("")
def update_settings(payload: SettingsUpdateRequest, services: AppServices = Depends(get_services)):
    patch = {
        k: v
        for k, v in payload.model_dump(exclude_unset=True).items()
        if k in ALLOWED_TOP_LEVEL_KEYS and v is not None
    }
    if not patch:
        raise HTTPException(status_code=400, detail="Aucun paramètre valide fourni.")

    updated = services.config.update(patch)
    for key, val in patch.items():
        services.library.sync_setting_to_db(key, val)

    # Apply live player settings when updated.
    if "player" in patch:
        if "volume" in patch["player"]:
            services.player.set_volume(patch["player"]["volume"])
        if "shuffle" in patch["player"]:
            services.player.set_shuffle(bool(patch["player"]["shuffle"]))
        if "repeat_mode" in patch["player"]:
            services.player.set_repeat_mode(patch["player"]["repeat_mode"])

    # Restart/stop watcher if watcher.enabled changed.
    if "watcher" in patch and "enabled" in patch["watcher"]:
        if patch["watcher"]["enabled"]:
            services.library.watcher.restore_all_watchers()
        else:
            for loc in services.library.list_locations():
                services.library.watcher.unwatch_location(loc["id"])

    services.ws_manager.broadcast_threadsafe(
        "library_notification",
        {"action": "settings_updated", "keys": list(patch.keys())},
    )
    return {
        "config_path": str(services.config.path),
        "settings": updated,
    }

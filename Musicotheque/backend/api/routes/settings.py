"""Application settings endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from ...remote.gate import DEVICE_KEY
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
    "appearance",
}


AUDIO_SETTINGS = {
    "gapless", "crossfade_enabled", "crossfade_seconds", "normalization", "preamp_db", "prevent_clipping",
}


class SettingsUpdateRequest(BaseModel):
    supported_extensions: list[str] | None = None
    excluded_directories: list[str] | None = None
    exclude_hidden_files: bool | None = None
    follow_symlinks: bool | None = None
    watcher: dict[str, Any] | None = None
    player: dict[str, Any] | None = None
    general: dict[str, Any] | None = None
    appearance: dict[str, Any] | None = None


@router.get("")
def get_settings(request: Request, services: AppServices = Depends(get_services)):
    if request.scope.get(DEVICE_KEY) is not None:  # a phone: only what its display needs, no folder of the computer
        shown = services.config.get_all()
        return {"config_path": "", "settings": {"general": {"language": shown["general"]["language"]}, "appearance": shown["appearance"]}}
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
        if AUDIO_SETTINGS & patch["player"].keys():
            services.player.refresh_audio_settings()
        if {"eq_enabled", "eq_bands"} & patch["player"].keys():
            services.player.refresh_equalizer()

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


class BackupCreateRequest(BaseModel):
    label: str = "manual"


class BackupRestoreRequest(BaseModel):
    filename: str
    confirm_restore: bool = False


@router.get("/backups")
def get_backups(services: AppServices = Depends(get_services)):
    from ...database.backup import list_backups, resolve_backups_dir

    db_path = services.library.db.db_path
    return {
        "backups_dir": str(resolve_backups_dir(db_path)),
        "items": list_backups(db_path),
    }


@router.post("/backups", status_code=201)
def create_backup(
    payload: BackupCreateRequest | None = None,
    services: AppServices = Depends(get_services),
):
    from ...database.backup import backup_sqlite_file

    label = payload.label if payload is not None else "manual"
    try:
        result = backup_sqlite_file(services.library.db.db_path, label=label)
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    if result is None:
        raise HTTPException(status_code=400, detail="Aucune base SQLite initialisée à sauvegarder.")
    return result


@router.post("/backups/restore")
def restore_backup(payload: BackupRestoreRequest, services: AppServices = Depends(get_services)):
    from ...database.backup import restore_backup_file
    from ...utils.security import SecurityValidationError

    if payload.confirm_restore is not True:
        raise HTTPException(
            status_code=400,
            detail="Confirmation explicite requise (confirm_restore=true) avant de restaurer la base de données.",
        )
    db_path = services.library.db.db_path
    # Stop active scan and dispose SQLAlchemy pool before overwriting SQLite database file.
    services.library.stop_scan()
    services.library.db.dispose()
    try:
        result = restore_backup_file(db_path, payload.filename)
    except SecurityValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    finally:
        services.library.db.initialize()

    services.ws_manager.broadcast_threadsafe(
        "library_notification",
        {"action": "database_restored", "restored_from": payload.filename},
    )
    return result


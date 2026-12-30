"""Scanner control routes and scan location management routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from ...utils.security import SecurityValidationError
from ..dependencies import AppServices, get_services

scanner_router = APIRouter(prefix="/api/scanner", tags=["scanner"])
locations_router = APIRouter(prefix="/api/locations", tags=["locations"])


class ScanStartRequest(BaseModel):
    location_ids: list[int] | None = Field(default=None)
    full_rebuild: bool = Field(default=False)


class LocationCreateRequest(BaseModel):
    path: str = Field(..., min_length=1, max_length=4096)
    label: str | None = Field(default=None, max_length=256)
    watch_enabled: bool = Field(default=True)
    is_removable: bool = Field(default=False)


class LocationUpdateRequest(BaseModel):
    label: str | None = Field(default=None, max_length=256)
    enabled: bool | None = Field(default=None)
    watch_enabled: bool | None = Field(default=None)
    is_removable: bool | None = Field(default=None)


class LocationRelinkRequest(BaseModel):
    new_path: str = Field(..., min_length=1, max_length=4096)


@scanner_router.get("/status")
def get_scanner_status(services: AppServices = Depends(get_services)):
    return {
        "scanner": services.library.get_scan_status(),
        "watcher": services.library.watcher.get_status(),
    }


@scanner_router.post("/start")
def start_scan(payload: ScanStartRequest | None = None, services: AppServices = Depends(get_services)):
    req = payload or ScanStartRequest()
    result = services.library.start_scan(
        location_ids=req.location_ids,
        full_rebuild=req.full_rebuild,
    )
    if not result["started"]:
        raise HTTPException(status_code=409, detail=result["reason"])
    return result


@scanner_router.post("/stop")
def stop_scan(services: AppServices = Depends(get_services)):
    return services.library.stop_scan()


@scanner_router.get("/history")
def get_scan_history(
    limit: int = Query(default=50, ge=1, le=200),
    services: AppServices = Depends(get_services),
):
    return {"items": services.library.get_scan_history(limit=limit)}


@locations_router.get("")
def list_locations(services: AppServices = Depends(get_services)):
    return {"items": services.library.list_locations()}


@locations_router.post("", status_code=201)
def create_location(payload: LocationCreateRequest, services: AppServices = Depends(get_services)):
    try:
        return services.library.add_location(
            payload.path,
            label=payload.label,
            watch_enabled=payload.watch_enabled,
            is_removable=payload.is_removable,
        )
    except SecurityValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@locations_router.patch("/{location_id}")
def update_location(
    location_id: int,
    payload: LocationUpdateRequest,
    services: AppServices = Depends(get_services),
):
    updated = services.library.update_location(
        location_id,
        payload.model_dump(exclude_unset=True),
    )
    if updated is None:
        raise HTTPException(status_code=404, detail="Emplacement introuvable.")
    return updated


@locations_router.post("/{location_id}/relink")
def relink_location(
    location_id: int,
    payload: LocationRelinkRequest,
    services: AppServices = Depends(get_services),
):
    try:
        updated = services.library.relink_location(location_id, payload.new_path)
    except SecurityValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if updated is None:
        raise HTTPException(status_code=404, detail="Emplacement introuvable.")
    return updated


@locations_router.delete("/{location_id}")
def delete_location(location_id: int, services: AppServices = Depends(get_services)):
    deleted = services.library.delete_location(location_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Emplacement introuvable.")
    return {"deleted": True, "id": location_id}

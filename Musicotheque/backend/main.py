"""FastAPI application factory and local-only server entry point for Musicotheque."""

from __future__ import annotations

import asyncio
import os
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncIterator

# Ensure Musicotheque/ root is importable when running `python backend/main.py` directly.
_PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

import uvicorn
from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse

from backend import __version__
from backend.api.dependencies import AppServices
from backend.api.routes import culture, discovery, library, player, playlists, scanner, settings
from backend.api.websocket import WebSocketManager
from backend.core.library_manager import LibraryManager
from backend.discovery.service import DiscoveryService
from backend.database.database import DatabaseManager
from backend.player.audio_player import AudioPlayer
from backend.player.engine_factory import create_audio_engine
from backend.utils.config import ConfigManager
from backend.utils.logger import configure_logging, get_logger
from backend.utils.security import is_loopback_host, validate_host_header, validate_origin

logger = get_logger("main")


def create_app(
    *,
    config_path: Path | None = None,
    db_path: Path | None = None,
    preferred_engine: str | None = None,
    start_watcher: bool = True,
) -> FastAPI:
    """Create and configure the local Musicotheque FastAPI application."""
    config = ConfigManager(config_path=config_path)
    cfg = config.get_all()
    configure_logging(cfg.get("general", {}).get("log_level", "INFO"))

    db = DatabaseManager(db_path=db_path)
    ws_manager = WebSocketManager()

    library_manager = LibraryManager(
        config=config,
        db=db,
        event_callback=ws_manager.broadcast_threadsafe,
    )

    player_cfg = cfg.get("player", {})
    engine_choice = preferred_engine or os.environ.get("MUSICOTHEQUE_AUDIO_ENGINE") or player_cfg.get("preferred_engine", "auto")
    audio_engine = create_audio_engine(engine_choice)
    discovery_service = DiscoveryService(db)
    audio_player = AudioPlayer(
        engine=audio_engine,
        track_resolver=library_manager.get_track,
        path_authorizer=library_manager.is_track_path_authorized,
        on_state_change=lambda st: ws_manager.broadcast_threadsafe("player_state", st),
        on_track_played=library_manager.record_play,
        on_session_finished=lambda sess: discovery_service.record_session(**sess),
        initial_volume=int(player_cfg.get("volume", 80)),
        shuffle=bool(player_cfg.get("shuffle", False)),
        repeat_mode=str(player_cfg.get("repeat_mode", "off")),
    )

    services = AppServices(
        config=config,
        library=library_manager,
        player=audio_player,
        ws_manager=ws_manager,
    )

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        ws_manager.bind_loop(asyncio.get_running_loop())
        library_manager.startup(start_watcher=start_watcher)
        if bool(config.get("player", {}).get("restore_queue", False)):
            saved_queue = library_manager.load_setting_from_db("player_queue_state")
            if saved_queue:
                audio_player.restore_queue_state(saved_queue)
        logger.info("Musicotheque backend v%s prêt (moteur audio=%s).", __version__, audio_engine.info.name)
        try:
            yield
        finally:
            try:
                if bool(config.get("player", {}).get("restore_queue", False)):
                    library_manager.sync_setting_to_db(
                        "player_queue_state",
                        audio_player.export_queue_state(),
                        description="État de la file de lecture restaurable au démarrage",
                    )
            except Exception as exc:
                logger.warning("Impossible de sauvegarder la file de lecture : %s", exc)
            audio_player.close()
            library_manager.shutdown()
            logger.info("Musicotheque backend arrêté proprement.")

    app = FastAPI(
        title="Musicothèque API",
        description="Backend local en lecture seule pour l'indexation et la lecture de bibliothèques musicales sous Debian Linux.",
        version=__version__,
        lifespan=lifespan,
    )
    app.state.services = services

    allowed_origins = [
        o for o in cfg.get("server", {}).get("allowed_origins", []) if isinstance(o, str) and o.strip() and o.strip() != "*"
    ]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "Accept", "Range"],
        expose_headers=["Content-Range", "Accept-Ranges", "Content-Length"],
    )

    @app.middleware("http")
    async def local_security_middleware(request: Request, call_next):
        # 1. Host header validation (DNS rebinding guard)
        host_header = request.headers.get("host")
        if host_header and not validate_host_header(host_header):
            logger.warning("Requête bloquée (Host non autorisé) : %s", host_header)
            return JSONResponse(status_code=403, content={"detail": "Hôte non autorisé."})

        # 2. Origin header validation (cross-site request guard)
        origin = request.headers.get("origin")
        if origin is not None and not validate_origin(origin, allowed_origins):
            logger.warning("Requête bloquée (Origin externe) : %s", origin)
            return JSONResponse(status_code=403, content={"detail": "Origine externe refusée."})

        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        if request.url.path.startswith("/api/") and not request.url.path.endswith("/stream"):
            response.headers.setdefault("Cache-Control", "no-store")
        return response

    @app.get("/api/health", tags=["system"])
    def health():
        return {
            "status": "ok",
            "version": __version__,
            "engine": audio_player.engine.info.name,
            "watcher_running": library_manager.watcher.get_status()["running"],
            "websocket_clients": ws_manager.active_count,
        }

    @app.websocket("/ws")
    async def websocket_endpoint(websocket: WebSocket):
        host_header = websocket.headers.get("host")
        origin = websocket.headers.get("origin")
        if (host_header and not validate_host_header(host_header)) or (
            origin is not None and not validate_origin(origin, allowed_origins)
        ):
            logger.warning("WebSocket refusé (host=%s, origin=%s).", host_header, origin)
            await websocket.close(code=1008)
            return

        await ws_manager.connect(websocket)
        try:
            await websocket.send_json(
                {
                    "event": "connected",
                    "data": {
                        "version": __version__,
                        "scanner": library_manager.get_scan_status(),
                        "watcher": library_manager.watcher.get_status(),
                        "player": audio_player.get_status(),
                    },
                }
            )
            while True:
                # Keep connection alive and answer lightweight ping frames.
                msg = await websocket.receive_text()
                if msg.strip().lower() == "ping":
                    await websocket.send_json({"event": "pong", "data": {}})
        except WebSocketDisconnect:
            ws_manager.disconnect(websocket)
        except Exception:
            ws_manager.disconnect(websocket)

    app.include_router(library.router)
    app.include_router(culture.router)
    app.include_router(discovery.router)
    app.include_router(scanner.scanner_router)
    app.include_router(scanner.locations_router)
    app.include_router(player.router)
    app.include_router(playlists.router)
    app.include_router(settings.router)

    # Serve built offline React frontend when Musicotheque/frontend/dist exists.
    frontend_dist = _PROJECT_ROOT / "frontend" / "dist"
    if frontend_dist.is_dir() and (frontend_dist / "index.html").is_file():
        dist_root_real = os.path.realpath(str(frontend_dist))

        @app.get("/", include_in_schema=False)
        def serve_spa_root():
            return FileResponse(frontend_dist / "index.html")

        @app.get("/{full_path:path}", include_in_schema=False)
        def serve_spa_fallback(full_path: str):
            if full_path.startswith(("api/", "ws")) or full_path in {"docs", "openapi.json", "redoc"}:
                raise HTTPException(status_code=404, detail="Ressource introuvable.")
            candidate = os.path.realpath(os.path.join(dist_root_real, full_path))
            if candidate.startswith(dist_root_real + os.sep) and os.path.isfile(candidate):
                return FileResponse(candidate)
            return FileResponse(frontend_dist / "index.html")

    return app


def main() -> None:
    cfg = ConfigManager().get_all()
    server_cfg = cfg.get("server", {})
    host = os.environ.get("MUSICOTHEQUE_HOST", server_cfg.get("host", "127.0.0.1"))
    port = int(os.environ.get("MUSICOTHEQUE_PORT", server_cfg.get("port", 8765)))

    if not is_loopback_host(host) and os.environ.get("MUSICOTHEQUE_ALLOW_REMOTE") != "1":
        raise SystemExit(
            f"Refus de démarrer sur '{host}' : Musicothèque est restreint au réseau local (127.0.0.1)."
        )

    app = create_app()
    uvicorn.run(app, host=host, port=port, log_level="info", access_log=False)


if __name__ == "__main__":
    main()

"""Shared application state container for FastAPI route dependencies."""

from __future__ import annotations

from dataclasses import dataclass

from fastapi import Request

from ..core.library_manager import LibraryManager
from ..player.audio_player import AudioPlayer
from ..utils.config import ConfigManager
from .websocket import WebSocketManager


@dataclass
class AppServices:
    config: ConfigManager
    library: LibraryManager
    player: AudioPlayer
    ws_manager: WebSocketManager


def get_services(request: Request) -> AppServices:
    return request.app.state.services

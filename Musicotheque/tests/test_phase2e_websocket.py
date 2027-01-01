"""Phase 2E: what WebSocket clients receive, in which order, and after a lost connection."""

from __future__ import annotations

import queue
import threading
import time
from pathlib import Path
from typing import Any, Callable, Iterator

import pytest
from fastapi.testclient import TestClient

from backend.main import create_app
from tests.conftest import generate_audio_file


class Listener:
    """Reads a test WebSocket from a thread, so that waiting for an event can time out."""

    def __init__(self, ws: Any) -> None:
        self.events: queue.Queue = queue.Queue()
        self._ws = ws
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self) -> None:
        try:
            while True:
                self.events.put(self._ws.receive_json())
        except Exception:  # closed
            pass

    def until(self, event: str, match: Callable[[dict], bool] = lambda d: True, timeout: float = 8.0) -> list[dict]:
        """Every event received up to the first matching one (last of the list)."""
        seen, deadline = [], time.monotonic() + timeout
        while True:
            try:
                message = self.events.get(timeout=max(0.01, deadline - time.monotonic()))
            except queue.Empty:
                raise AssertionError(f"{event} non reçu ; reçus : {[m['event'] for m in seen]}") from None
            seen.append(message)
            if message["event"] == event and match(message["data"]):
                return seen


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    music = tmp_path / "music"
    for i, title in enumerate(("Un", "Deux", "Trois"), 1):
        generate_audio_file(music / f"{i}.mp3", duration=1.2, title=title, artist="A", album="B", track=str(i))
    app = create_app(config_path=tmp_path / "config.json", db_path=tmp_path / "ws.db", preferred_engine="null",
                     start_watcher=False)
    with TestClient(app) as test_client:
        services = app.state.services
        services.library.add_location(str(music))
        services.library.start_scan(blocking=True)
        yield test_client


def ids(client: TestClient) -> list[int]:
    return client.get("/api/library/track-ids").json()["ids"]


def test_events_arrive_in_order_and_match_the_backend(client: TestClient) -> None:
    tracks = ids(client)
    with client.websocket_connect("/ws") as ws:
        listener = Listener(ws)
        assert listener.until("connected")[-1]["data"]["player"]["state"] == "stopped"
        client.post("/api/player/play", json={"track_id": tracks[0], "queue_ids": tracks, "start_index": 0})
        for volume in range(10, 60, 5):
            client.post("/api/player/volume", json={"volume": volume})
        client.post("/api/player/pause")
        seen = listener.until("player_state", lambda d: d["state"] == "paused")
        volumes = [m["data"]["volume"] for m in seen if m["event"] == "player_state" and m["data"]["volume"] < 60]
        assert volumes == sorted(volumes) and volumes[-1] == 55
        stamps = [m["timestamp"] for m in seen]
        assert stamps == sorted(stamps)
        last, real = seen[-1]["data"], client.get("/api/player/status").json()
        for key in ("state", "volume", "queue_index", "queue_version", "queue_length"):
            assert last[key] == real[key]
        assert last["current_track"]["id"] == real["current_track"]["id"] == tracks[0]


def test_automatic_track_changes_are_announced_once_each(client: TestClient) -> None:
    tracks = ids(client)
    with client.websocket_connect("/ws") as ws:
        listener = Listener(ws)
        client.post("/api/player/play", json={"track_id": tracks[0], "queue_ids": tracks, "start_index": 0})
        seen = listener.until("player_state", lambda d: d["state"] == "stopped" and d["queue_length"] == 3, timeout=12)
    order = [m["data"]["current_track"]["id"] for m in seen
             if m["event"] == "player_state" and m["data"]["state"] == "playing" and m["data"]["current_track"]]
    changes = [track for i, track in enumerate(order) if i == 0 or order[i - 1] != track]
    assert changes == tracks
    plays = [t["play_count"] for t in client.get("/api/library/tracks").json()["items"]]
    assert plays == [1, 1, 1]


def test_lost_connection_then_current_state_on_return(client: TestClient) -> None:
    tracks = ids(client)
    manager = client.app.state.services.ws_manager
    with client.websocket_connect("/ws") as stays:
        remaining = Listener(stays)
        with client.websocket_connect("/ws") as ws:
            Listener(ws).until("connected")
            assert manager.active_count == 2
        # The other client left: nothing is lost for the one that stays.
        client.post("/api/player/play", json={"track_id": tracks[1], "queue_ids": tracks, "start_index": 1})
        client.post("/api/player/pause")
        remaining.until("player_state", lambda d: d["state"] == "paused")
        assert manager.active_count == 1
        with client.websocket_connect("/ws") as again:
            hello = Listener(again).until("connected")[-1]["data"]
            assert hello["player"]["current_track"]["id"] == tracks[1] and hello["player"]["state"] == "paused"


def test_library_changes_and_queue_version(client: TestClient) -> None:
    tracks = ids(client)
    with client.websocket_connect("/ws") as ws:
        listener = Listener(ws)
        version = listener.until("connected")[-1]["data"]["player"]["queue_version"]
        client.post(f"/api/library/tracks/{tracks[0]}/favorite", json={})
        favorite = listener.until("library_notification", lambda d: d["action"] == "favorite_updated")[-1]["data"]
        assert favorite["track_id"] == tracks[0] and favorite["is_favorite"] is True
        client.put("/api/player/queue", json={"track_ids": tracks})
        listener.until("player_state", lambda d: d["queue_version"] != version and d["queue_length"] == 3)
        client.post("/api/scanner/start", json={"full_rebuild": False})
        listener.until("library_notification")


def test_discovery_home_works_on_a_library_never_listened_to(client: TestClient) -> None:
    home = client.get("/api/discovery/home")
    assert home.status_code == 200
    assert {t["album_artist"] for t in home.json()["latest_discoveries"]} == {"A"}

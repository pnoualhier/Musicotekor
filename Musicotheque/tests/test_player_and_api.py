"""Tests for PlaybackQueue, AudioPlayer, FastAPI REST routes, WebSocket, and security guards."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from backend.main import create_app
from backend.player.audio_player import AudioEngineError, AudioPlayer
from backend.player.engine_factory import NullAudioEngine
from backend.player.playback_queue import PlaybackQueue, RepeatMode
from tests.conftest import generate_audio_file


def test_playback_queue_navigation_shuffle_repeat() -> None:
    q = PlaybackQueue(shuffle=False, repeat_mode=RepeatMode.OFF)
    assert q.set_queue([10, 20, 30], start_index=0) == 10
    assert q.next() == 20
    assert q.next() == 30
    assert q.next() is None
    assert q.previous() == 20

    q.set_repeat_mode(RepeatMode.ALL)
    assert q.next() == 30
    assert q.next() == 10
    assert q.previous() == 30

    q.set_repeat_mode(RepeatMode.ONE)
    assert q.next(auto_advance=True) == 30

    q.set_shuffle(True)
    seen = {q.current()}
    q.set_repeat_mode(RepeatMode.ALL)
    for _ in range(2):
        seen.add(q.next())
    assert seen == {10, 20, 30}


def test_audio_player_controls_and_engine_swap(tmp_path: Path) -> None:
    f1 = generate_audio_file(tmp_path / "p1.wav", duration=2.0)
    f2 = generate_audio_file(tmp_path / "p2.wav", duration=2.0)
    unauthorized = generate_audio_file(tmp_path / "secret.wav", duration=1.0)

    tracks = {
        1: {"id": 1, "file_path": str(f1), "duration_seconds": 2.0, "title": "P1"},
        2: {"id": 2, "file_path": str(f2), "duration_seconds": 2.0, "title": "P2"},
        3: {"id": 3, "file_path": str(unauthorized), "duration_seconds": 1.0, "title": "Secret"},
    }
    played_ids: list[int] = []
    player = AudioPlayer(
        engine=NullAudioEngine(),
        track_resolver=lambda tid: tracks.get(tid),
        path_authorizer=lambda p: Path(p).resolve() in {f1.resolve(), f2.resolve()},
        on_track_played=played_ids.append,
        initial_volume=60,
    )
    try:
        st = player.play_track_id(1, queue_ids=[1, 2])
        assert st["state"] == "playing"
        assert st["volume"] == 60
        assert played_ids == [1]

        st_seek = player.seek(1.2)
        assert st_seek["position_seconds"] >= 1.1

        st_pause = player.pause()
        assert st_pause["state"] == "paused"

        st_resume = player.pause()
        assert st_resume["state"] == "playing"

        st_next = player.next()
        assert st_next["current_track"]["id"] == 2

        st_vol = player.set_volume(150)
        assert st_vol["volume"] == 100

        # Swap audio engine transparently while playing
        player.swap_engine(NullAudioEngine("second"))
        assert player.get_status()["engine"]["notes"] == "second"

        # Unauthorized path must be rejected
        try:
            player.play_track_id(3)
            raise AssertionError("Expected AudioEngineError for unauthorized path")
        except AudioEngineError:
            pass

        st_stop = player.stop()
        assert st_stop["state"] == "stopped"
    finally:
        player.close()


def test_api_end_to_end_and_security(isolated_env: dict[str, Any]) -> None:
    music_dir: Path = isolated_env["music_dir"]
    generate_audio_file(music_dir / "one.mp3", duration=1.2, title="Track One", artist="Artiste X", album="Album X", genre="Rock")
    generate_audio_file(music_dir / "two.flac", duration=1.0, title="Track Two", artist="Artiste X", album="Album X", genre="Rock")

    app = create_app(
        config_path=isolated_env["config_path"],
        db_path=isolated_env["db_path"],
        preferred_engine="null",
        start_watcher=False,
    )

    with TestClient(app) as client:
        # Health & security headers
        health = client.get("/api/health")
        assert health.status_code == 200
        assert health.json()["status"] == "ok"
        assert health.headers.get("x-content-type-options") == "nosniff"
        assert health.headers.get("cache-control") == "no-store"

        # Security: block external Origin and untrusted Host
        assert client.get("/api/health", headers={"Origin": "https://evil.example"}).status_code == 403
        assert client.get("/api/health", headers={"Host": "evil.example"}).status_code == 403

        # Security: refuse system root location
        assert client.post("/api/locations", json={"path": "/etc"}).status_code == 400
        assert client.post("/api/locations", json={"path": "/"}).status_code == 400

        # Add valid location
        loc_res = client.post("/api/locations", json={"path": str(music_dir), "label": "Ma Musique"})
        assert loc_res.status_code == 201
        loc_id = loc_res.json()["id"]

        # Start scan and wait for completion
        start_res = client.post("/api/scanner/start", json={"location_ids": [loc_id]})
        assert start_res.status_code == 200
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline:
            if not client.get("/api/scanner/status").json()["scanner"]["running"]:
                break
            time.sleep(0.1)

        history = client.get("/api/scanner/history").json()["items"]
        assert len(history) >= 1
        assert history[0]["files_added"] == 2

        # Library endpoints
        tracks = client.get("/api/library/tracks").json()
        assert tracks["total"] == 2
        t1_id = tracks["items"][0]["id"]
        t2_id = tracks["items"][1]["id"]

        assert client.get("/api/library/artists").json()["total"] == 1
        assert client.get("/api/library/albums").json()["total"] == 1
        assert len(client.get("/api/library/genres").json()["items"]) == 1
        stats = client.get("/api/library/stats").json()
        assert stats["total_tracks"] == 2

        # Authorized Range audio stream
        stream = client.get(f"/api/library/tracks/{t1_id}/stream", headers={"Range": "bytes=0-15"})
        assert stream.status_code == 206
        assert len(stream.content) == 16
        assert stream.headers.get("x-content-type-options") == "nosniff"

        # Playlists CRUD
        pl = client.post("/api/playlists", json={"name": "Favoris"}).json()
        pl_id = pl["id"]
        assert client.post(f"/api/playlists/{pl_id}/tracks", json={"track_ids": [t1_id, t2_id]}).status_code == 200
        pl_detail = client.get(f"/api/playlists/{pl_id}").json()
        assert len(pl_detail["tracks"]) == 2
        assert client.put(f"/api/playlists/{pl_id}/reorder", json={"track_ids": [t2_id, t1_id]}).status_code == 200
        assert client.delete(f"/api/playlists/{pl_id}/tracks/{t1_id}").status_code == 200
        assert client.delete(f"/api/playlists/{pl_id}").status_code == 200

        # Player API
        engines = client.get("/api/player/engines").json()
        assert engines["active"] == "null"
        play = client.post("/api/player/play", json={"track_id": t1_id, "queue_ids": [t1_id, t2_id]})
        assert play.status_code == 200
        assert play.json()["state"] == "playing"
        assert client.post("/api/player/volume", json={"volume": 45}).json()["volume"] == 45
        assert client.post("/api/player/seek", json={"position_seconds": 0.4}).status_code == 200
        assert client.post("/api/player/pause").json()["state"] == "paused"
        assert client.post("/api/player/next").json()["current_track"]["id"] == t2_id
        assert client.post("/api/player/previous").json()["current_track"]["id"] == t1_id
        assert client.post("/api/player/stop").json()["state"] == "stopped"

        # Settings API
        settings_res = client.get("/api/settings")
        assert settings_res.status_code == 200
        put_res = client.put("/api/settings", json={"general": {"log_level": "DEBUG"}, "player": {"volume": 55}})
        assert put_res.status_code == 200
        assert put_res.json()["settings"]["player"]["volume"] == 55

        # WebSocket connection & ping/pong
        with client.websocket_connect("/ws") as ws:
            welcome = ws.receive_json()
            assert welcome["event"] == "connected"
            ws.send_text("ping")
            pong = ws.receive_json()
            assert pong["event"] == "pong"

        # Patch & delete location (must NOT delete files on disk!)
        patched = client.patch(f"/api/locations/{loc_id}", json={"label": "Renommé"})
        assert patched.status_code == 200
        assert patched.json()["label"] == "Renommé"
        assert client.delete(f"/api/locations/{loc_id}").status_code == 200
        assert (music_dir / "one.mp3").exists()
        assert (music_dir / "two.flac").exists()

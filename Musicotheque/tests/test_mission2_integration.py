"""Mission 2 integration tests: favorites, covers, hydrated queue, static SPA serving, desktop helpers."""

from __future__ import annotations

import base64
import time
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from mutagen.id3 import APIC, ID3

from backend.database.migrations.migrator import get_applied_versions
from backend.main import create_app
from desktop.main import (
    add_music_location_via_api,
    build_base_url,
    check_backend_health,
    is_loopback,
    parse_args,
)
from tests.conftest import generate_audio_file, sha256_of

# Tiny valid 1x1 PNG image (67 bytes) for embedding into local MP3 tag test fixture.
TINY_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)


def _embed_png_cover_mp3(path: Path) -> None:
    tags = ID3(str(path))
    tags.add(
        APIC(
            encoding=3,
            mime="image/png",
            type=3,
            desc="Front Cover",
            data=TINY_PNG,
        )
    )
    tags.save(str(path))


def _wait_scan_done(client: TestClient, timeout: float = 10.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        resp = client.get("/api/scanner/status")
        assert resp.status_code == 200
        if not resp.json()["scanner"]["running"]:
            return
        time.sleep(0.05)
    raise AssertionError("Scan did not finish in time")


def test_mission2_favorites_artists_genres_cover_and_queue(isolated_env: dict[str, Any]) -> None:
    music_dir: Path = isolated_env["music_dir"]
    track_a = generate_audio_file(
        music_dir / "ArtistA" / "Album1" / "01.mp3",
        title="Nocturne",
        artist="Alice",
        album="Minuit",
        album_artist="Alice",
        genre="Jazz",
        track="1",
    )
    _embed_png_cover_mp3(track_a)

    track_b = generate_audio_file(
        music_dir / "ArtistB" / "Album2" / "02.flac",
        title="Horizons",
        artist="Bob",
        album="Aurore",
        album_artist="Bob",
        genre="Ambient",
        track="1",
    )

    hash_a_before = sha256_of(track_a)
    hash_b_before = sha256_of(track_b)

    app = create_app(
        config_path=isolated_env["config_path"],
        db_path=isolated_env["db_path"],
        preferred_engine="null",
        start_watcher=False,
    )

    with TestClient(app) as client:
        # 1. Verify both migrations 001 and 002 are applied.
        versions = get_applied_versions(app.state.services.library.db.engine)
        assert 1 in versions
        assert 2 in versions

        # 2. Index test library.
        loc_resp = client.post("/api/locations", json={"path": str(music_dir), "watch_enabled": False})
        assert loc_resp.status_code == 201
        assert client.post("/api/scanner/start").status_code == 200
        _wait_scan_done(client)

        # 3. Stats include favorites and playlists counts.
        stats = client.get("/api/library/stats").json()
        assert stats["total_tracks"] == 2
        assert stats["total_artists"] == 2
        assert stats["total_albums"] == 2
        assert stats["total_genres"] == 2
        assert stats["total_favorites"] == 0
        assert stats["total_playlists"] == 0

        # 4. Artists include album_count.
        artists = client.get("/api/library/artists").json()["items"]
        assert len(artists) == 2
        assert all(a["album_count"] == 1 for a in artists)

        # 5. Genre search matches tracks.
        jazz_tracks = client.get("/api/library/tracks", params={"search": "Jazz"}).json()["items"]
        assert [t["title"] for t in jazz_tracks] == ["Nocturne"]
        id_a = jazz_tracks[0]["id"]

        ambient_tracks = client.get("/api/library/tracks", params={"search": "Ambient"}).json()["items"]
        assert [t["title"] for t in ambient_tracks] == ["Horizons"]
        id_b = ambient_tracks[0]["id"]

        # 6. Embedded local cover art (present for MP3, 404 for FLAC without cover).
        albums = {a["title"]: a for a in client.get("/api/library/albums").json()["items"]}
        detail_minuit = client.get(f"/api/library/albums/{albums['Minuit']['id']}").json()
        assert detail_minuit["title"] == "Minuit"
        assert len(detail_minuit["tracks"]) == 1

        cover_ok = client.get(f"/api/library/albums/{albums['Minuit']['id']}/cover")
        assert cover_ok.status_code == 200
        assert cover_ok.headers["content-type"].startswith("image/png")
        assert cover_ok.content == TINY_PNG

        cover_missing = client.get(f"/api/library/albums/{albums['Aurore']['id']}/cover")
        assert cover_missing.status_code == 404

        # 7. Favorites persistence + WebSocket notification.
        with client.websocket_connect("/ws") as ws:
            connected_msg = ws.receive_json()
            assert connected_msg["event"] == "connected"

            fav_resp = client.post(f"/api/library/tracks/{id_a}/favorite", json={"is_favorite": True})
            assert fav_resp.status_code == 200
            assert fav_resp.json()["is_favorite"] is True

            notif = ws.receive_json()
            assert notif["event"] == "library_notification"
            assert notif["data"]["action"] == "favorite_updated"

        fav_list = client.get("/api/library/favorites").json()
        assert fav_list["total"] == 1
        assert fav_list["items"][0]["id"] == id_a

        fav_filtered = client.get("/api/library/tracks", params={"favorite_only": "true"}).json()
        assert fav_filtered["total"] == 1

        assert client.get("/api/library/stats").json()["total_favorites"] == 1

        # Toggle favorite off.
        unfav_resp = client.post(f"/api/library/tracks/{id_a}/favorite", json={"is_favorite": False})
        assert unfav_resp.status_code == 200
        assert unfav_resp.json()["is_favorite"] is False
        assert client.get("/api/library/favorites").json()["total"] == 0

        # 8. Playback records last_played_at and supports played_only filter + sort.
        play_resp = client.post("/api/player/play", json={"track_id": id_b, "queue_ids": [id_a, id_b]})
        assert play_resp.status_code == 200
        assert play_resp.json()["state"] == "playing"

        pause_resp = client.post("/api/player/pause")
        assert pause_resp.status_code == 200
        assert pause_resp.json()["state"] == "paused"

        resume_resp = client.post("/api/player/pause")
        assert resume_resp.status_code == 200
        assert resume_resp.json()["state"] == "playing"

        played = client.get(
            "/api/library/tracks",
            params={"played_only": "true", "sort_by": "last_played_at", "sort_dir": "desc"},
        ).json()["items"]
        assert len(played) == 1
        assert played[0]["id"] == id_b

        # 9. Hydrated queue + remove item by index + clear.
        q = client.get("/api/player/queue").json()
        assert q["items"] == [id_a, id_b]
        assert [t["id"] for t in q["tracks"]] == [id_a, id_b]

        q_after_del = client.delete("/api/player/queue/0").json()
        assert q_after_del["items"] == [id_b]
        assert [t["id"] for t in q_after_del["tracks"]] == [id_b]

        q_after_add = client.post("/api/player/queue/add", json={"track_ids": [id_a]}).json()
        assert q_after_add["items"] == [id_b, id_a]
        assert len(q_after_add["tracks"]) == 2

        q_cleared = client.post("/api/player/queue/clear").json()
        assert q_cleared["items"] == []
        assert q_cleared["tracks"] == []

        # 10. Verify zero modification to source audio files.
        assert sha256_of(track_a) == hash_a_before
        assert sha256_of(track_b) == hash_b_before


def test_offline_frontend_dist_serving_and_traversal_block(isolated_env: dict[str, Any]) -> None:
    dist_dir = Path(__file__).resolve().parents[1] / "frontend" / "dist"
    if not (dist_dir / "index.html").is_file():
        pytest.skip("frontend/dist non compilé ; exécutez npm run build dans frontend/.")

    app = create_app(
        config_path=isolated_env["config_path"],
        db_path=isolated_env["db_path"],
        preferred_engine="null",
        start_watcher=False,
    )
    with TestClient(app) as client:
        root_resp = client.get("/")
        assert root_resp.status_code == 200
        assert "text/html" in root_resp.headers["content-type"]
        assert "Musicothèque" in root_resp.text

        # SPA fallback route serves index.html.
        spa_resp = client.get("/albums")
        assert spa_resp.status_code == 200
        assert "text/html" in spa_resp.headers["content-type"]

        # API routes are never shadowed by SPA fallback.
        api_health = client.get("/api/health")
        assert api_health.status_code == 200
        assert api_health.json()["status"] == "ok"

        missing_api = client.get("/api/nonexistent-endpoint")
        assert missing_api.status_code == 404

        # Path traversal attempt must not disclose local files.
        traversal = client.get("/../../backend/main.py")
        assert "def create_app" not in traversal.text


def test_desktop_launcher_helpers() -> None:
    assert is_loopback("127.0.0.1") is True
    assert is_loopback("localhost") is True
    assert is_loopback("::1") is True
    assert is_loopback("0.0.0.0") is False
    assert is_loopback("example.com") is False

    assert build_base_url("127.0.0.1", 8765) == "http://127.0.0.1:8765"
    assert build_base_url("::1", 9000) == "http://[::1]:9000"

    with pytest.raises(ValueError):
        build_base_url("0.0.0.0", 8765)
    with pytest.raises(ValueError):
        build_base_url("127.0.0.1", 99999)
    with pytest.raises(ValueError):
        check_backend_health("https://example.com")

    ok, msg = add_music_location_via_api("http://example.com:8765", "/tmp")
    assert ok is False
    assert "invalide" in msg.lower()

    args = parse_args(["--browser", "--port", "9876"])
    assert args.browser is True
    assert args.port == 9876

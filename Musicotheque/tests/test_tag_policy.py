"""Politique de modification des tags : écriture volontaire, ciblée et sûre.

- Le scan/l'indexation ne modifient jamais un fichier (couvert aussi par test_scanner_and_metadata).
- Seuls les champs envoyés sont écrits ; les autres tags restent intacts.
- Le total de pistes existant ("3/12") est conservé quand seul le numéro change.
- Un fichier protégé en écriture donne une erreur claire (403) et reste intact.
- La base SQLite reflète le fichier après écriture.
"""

from __future__ import annotations

import os
import stat
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from mutagen.id3 import ID3

from backend.main import create_app
from tests.conftest import generate_audio_file, sha256_of


def _app_with_track(isolated_env: dict[str, Any], filename: str = "Brel - Amsterdam.mp3"):
    music_dir: Path = isolated_env["music_dir"]
    path = generate_audio_file(
        music_dir / filename,
        title="Amsterdam",
        artist="Jacques Brel",
        album="Olympia 1964",
        genre="Chanson",
        date="1964",
        track="3/12",
    )
    app = create_app(
        config_path=isolated_env["config_path"],
        db_path=isolated_env["db_path"],
        preferred_engine="null",
        start_watcher=False,
    )
    return app, path


def _scan_and_get_track_id(client: TestClient, app, music_dir: Path) -> int:
    assert client.post("/api/locations", json={"path": str(music_dir), "watch_enabled": False}).status_code == 201
    app.state.services.library.start_scan(blocking=True)
    items = client.get("/api/library/tracks").json()["items"]
    assert len(items) == 1
    return int(items[0]["id"])


def test_scan_does_not_touch_file(isolated_env: dict[str, Any]) -> None:
    app, path = _app_with_track(isolated_env)
    before = sha256_of(path)
    mtime = path.stat().st_mtime_ns
    with TestClient(app) as client:
        _scan_and_get_track_id(client, app, isolated_env["music_dir"])
    assert sha256_of(path) == before
    assert path.stat().st_mtime_ns == mtime


def test_only_sent_fields_are_written_and_total_is_kept(isolated_env: dict[str, Any]) -> None:
    app, path = _app_with_track(isolated_env)
    with TestClient(app) as client:
        tid = _scan_and_get_track_id(client, app, isolated_env["music_dir"])

        res = client.patch(
            f"/api/library/tracks/{tid}/metadata",
            json={"genre": "Chanson française", "track_number": 4, "confirm_write": True},
        )
        assert res.status_code == 200, res.text
        assert sorted(res.json()["written_fields"]) == ["genre", "track_number"]

        tags = ID3(str(path))
        # Champs modifiés
        assert str(tags["TCON"]) == "Chanson française"
        assert str(tags["TRCK"]) == "4/12"  # total conservé
        # Champs non envoyés : intacts
        assert str(tags["TIT2"]) == "Amsterdam"
        assert str(tags["TPE1"]) == "Jacques Brel"
        assert str(tags["TALB"]) == "Olympia 1964"
        assert str(tags["TDRC"]).startswith("1964")

        # SQLite reflète le fichier après réindexation
        track = client.get(f"/api/library/tracks/{tid}").json()
        assert track["genre"] == "Chanson française"
        assert track["track_number"] == 4
        assert track["title"] == "Amsterdam"
        assert track["artist"] == "Jacques Brel"


def test_write_protected_file_returns_clear_error_and_stays_intact(isolated_env: dict[str, Any]) -> None:
    app, path = _app_with_track(isolated_env)
    with TestClient(app) as client:
        tid = _scan_and_get_track_id(client, app, isolated_env["music_dir"])
        before = sha256_of(path)
        os.chmod(path, stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH)
        try:
            if os.access(path, os.W_OK):  # exécution en root : la protection ne s'applique pas
                return
            res = client.patch(
                f"/api/library/tracks/{tid}/metadata",
                json={"title": "Autre titre", "confirm_write": True},
            )
            assert res.status_code == 403
            assert "protégé en écriture" in res.json()["detail"]
        finally:
            os.chmod(path, stat.S_IRUSR | stat.S_IWUSR | stat.S_IRGRP | stat.S_IROTH)
        assert sha256_of(path) == before
        assert client.get(f"/api/library/tracks/{tid}").json()["title"] == "Amsterdam"


def test_missing_file_returns_404_without_side_effect(isolated_env: dict[str, Any]) -> None:
    app, path = _app_with_track(isolated_env)
    with TestClient(app) as client:
        tid = _scan_and_get_track_id(client, app, isolated_env["music_dir"])
        path.unlink()
        res = client.patch(
            f"/api/library/tracks/{tid}/metadata",
            json={"title": "Autre titre", "confirm_write": True},
        )
        assert res.status_code == 404

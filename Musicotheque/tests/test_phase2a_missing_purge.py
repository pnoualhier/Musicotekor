"""Phase 2A: manual purge of missing tracks (database rows only, never files, never automatic)."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any, Iterator

import pytest
from fastapi.testclient import TestClient

from backend.main import create_app
from tests.conftest import generate_audio_file, sha256_of


@pytest.fixture
def env(isolated_env: dict[str, Any]) -> Iterator[dict[str, Any]]:
    music: Path = isolated_env["music_dir"]
    names = ("a", "b", "c", "d")
    for n in names:
        generate_audio_file(music / f"{n}.mp3", title=f"Titre {n}", artist="Artiste")
    app = create_app(
        config_path=isolated_env["config_path"], db_path=isolated_env["db_path"],
        preferred_engine="null", start_watcher=False,
    )
    with TestClient(app) as client:
        client.post("/api/locations", json={"path": str(music)})
        services = app.state.services
        services.library.start_scan(blocking=True)
        ids = {t["filename"][0]: t["id"] for t in client.get("/api/library/tracks").json()["items"]}
        yield {"client": client, "services": services, "music": music, "ids": ids, "tmp": music.parent}


def _hide(env: dict[str, Any], *names: str) -> dict[str, Path]:
    store = env["tmp"] / "ailleurs"
    store.mkdir(exist_ok=True)
    moved = {n: Path(shutil.move(env["music"] / f"{n}.mp3", store / f"{n}.mp3")) for n in names}
    env["services"].library.start_scan(blocking=True)
    return moved


def _purge(env: dict[str, Any], names: str, **extra: Any) -> dict[str, Any]:
    body = {"track_ids": [env["ids"][n] for n in names], "confirm": True, **extra}
    res = env["client"].post("/api/library/missing/purge", json=body)
    assert res.status_code == 200, res.text
    return res.json()


def test_missing_entries_are_kept_listed_and_purged_only_on_request(env: dict[str, Any]) -> None:
    client, ids = env["client"], env["ids"]
    hidden = _hide(env, "a", "b")
    before = {p: sha256_of(p) for p in hidden.values()}
    for _ in range(2):  # repeated scans never purge anything
        env["services"].library.start_scan(blocking=True, full_rebuild=True)
    listing = client.get("/api/library/missing").json()
    assert listing["total"] == listing["missing_total"] == 2
    assert {i["title"] for i in listing["items"]} == {"Titre a", "Titre b"}
    assert all(i["missing_since"] for i in listing["items"])
    assert client.get("/api/library/missing?search=titre%20a").json()["total"] == 1
    assert client.get("/api/library/missing?search=%25").json()["total"] == 0  # '%' is not a wildcard

    refused = client.post("/api/library/missing/purge", json={"track_ids": [ids["a"]]})
    assert refused.status_code == 400
    result = _purge(env, "ac")  # c is present: refused even when asked explicitly
    assert (result["purged"], result["refused"], result["files_deleted"]) == (1, 1, 0)
    backups = client.get("/api/settings/backups").json()["items"]
    assert any(b["filename"] == result["backup"] for b in backups)
    assert client.get(f"/api/library/tracks/{ids['a']}").status_code == 404
    assert client.get(f"/api/library/tracks/{ids['b']}").status_code == 200
    assert {p: sha256_of(p) for p in before} == before and (env["music"] / "c.mp3").is_file()


def test_consequences_are_announced_and_playlist_tracks_protected(env: dict[str, Any]) -> None:
    client, ids = env["client"], env["ids"]
    pid = client.post("/api/playlists", json={"name": "Route"}).json()["id"]
    client.post(f"/api/playlists/{pid}/tracks", json={"track_ids": [ids["a"], ids["c"], ids["a"]]})
    client.post("/api/player/play", json={"track_id": ids["a"], "queue_ids": [ids["a"], ids["b"], ids["c"]]})
    client.post("/api/player/play", json={"track_id": ids["c"]})  # ends the listening session of a
    client.post(f"/api/library/tracks/{ids['a']}/favorite", json={"is_favorite": True})
    _hide(env, "a", "b")

    both = {"track_ids": [ids["a"], ids["b"]]}
    safe = client.post("/api/library/missing/preview", json=both).json()
    assert (safe["purgeable"], safe["kept_in_playlists"]) == (1, 1)
    full = client.post("/api/library/missing/preview", json={**both, "include_in_playlists": True}).json()
    assert full["purgeable"] == 2
    assert full["consequences"] == {
        "playlist_entries": 2, "playlists": ["Route"], "history_entries": 1, "culture_links": 0, "favorites": 1, "personal": 0,
    }
    assert client.get("/api/library/missing?playlists=in_playlist").json()["items"][0]["id"] == ids["a"]
    assert client.get("/api/library/missing").json()["total"] == 2  # a preview changes nothing

    assert _purge(env, "ab")["purged"] == 1
    assert client.get(f"/api/playlists/{pid}").json()["track_count"] == 3
    assert _purge(env, "a", include_in_playlists=True)["purged"] == 1
    detail = client.get(f"/api/playlists/{pid}").json()
    assert [e["track"]["id"] for e in detail["tracks"]] == [ids["c"]]
    assert client.get("/api/player/queue").json()["items"] == [ids["c"]]
    assert client.get("/api/player/status").json()["current_track"]["id"] == ids["c"]


def test_file_found_again_is_recovered_not_purged(env: dict[str, Any]) -> None:
    hidden = _hide(env, "a", "b")
    shutil.move(hidden["a"], env["music"] / "a.mp3")  # back before the purge, no scan yet
    digest = sha256_of(env["music"] / "a.mp3")
    result = _purge(env, "ab")
    assert (result["purged"], result["recovered"]) == (1, 1)
    track = env["client"].get(f"/api/library/tracks/{env['ids']['a']}").json()
    assert track["availability"] == "present" and track["missing_since"] is None
    assert sha256_of(env["music"] / "a.mp3") == digest


def test_returning_path_restores_the_same_entry(env: dict[str, Any]) -> None:
    hidden = _hide(env, "a")
    shutil.move(hidden["a"], env["music"] / "a.mp3")
    env["services"].library.start_scan(blocking=True)
    track = env["client"].get(f"/api/library/tracks/{env['ids']['a']}").json()
    assert track["availability"] == "present"
    assert env["client"].get("/api/library/missing").json()["total"] == 0


def test_unplugged_drive_is_a_temporary_absence(env: dict[str, Any]) -> None:
    _hide(env, "a")
    shutil.move(env["music"], env["tmp"] / "debranche")
    # 'a' is still flagged missing in the database, but its whole location is now away.
    assert _purge(env, "a")["refused"] == 1
    env["services"].library.start_scan(blocking=True)
    listing = env["client"].get("/api/library/missing").json()
    assert (listing["missing_total"], listing["unreachable_total"]) == (0, 4)
    result = _purge(env, "abcd", include_in_playlists=True)
    assert (result["purged"], result["refused"], result["backup"]) == (0, 4, None)


def test_no_purge_without_safety_backup(env: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    from backend.core import missing_tracks

    _hide(env, "a")

    def fail(*_a: Any, **_k: Any) -> None:
        raise RuntimeError("disque plein")

    monkeypatch.setattr(missing_tracks, "backup_sqlite_file", fail)
    res = env["client"].post("/api/library/missing/purge", json={"track_ids": [env["ids"]["a"]], "confirm": True})
    assert res.status_code == 500 and "Purge annulée" in res.json()["detail"]
    assert env["client"].get(f"/api/library/tracks/{env['ids']['a']}").status_code == 200

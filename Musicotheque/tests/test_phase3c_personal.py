"""Phase 3C: ratings, personal tags and notes, wherever they are shown or used."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Iterator

import pytest
from fastapi.testclient import TestClient

from backend.main import create_app
from tests.conftest import generate_audio_file


def _app(env: dict[str, Any]) -> Any:
    return create_app(config_path=env["config_path"], db_path=env["db_path"], preferred_engine="null", start_watcher=False)


@pytest.fixture
def env(isolated_env: dict[str, Any]) -> Iterator[dict[str, Any]]:
    for i, name in enumerate("abcde"):
        generate_audio_file(isolated_env["music_dir"] / f"{name}.mp3", title=f"Titre {name}", artist=f"Artiste {i % 2}", genre=f"Genre {name}")
    with TestClient(_app(isolated_env)) as client:
        client.post("/api/locations", json={"path": str(isolated_env["music_dir"]), "watch_enabled": False})
        client.app.state.services.library.start_scan(blocking=True)
        ids = {t["title"][-1]: t["id"] for t in client.get("/api/library/tracks").json()["items"]}
        yield {**isolated_env, "client": client, "ids": ids}


def prefs(env: dict[str, Any], name: str, **body: Any) -> Any:
    return env["client"].put(f"/api/discovery/tracks/{env['ids'][name]}/prefs", json=body)


def titles(env: dict[str, Any], **params: Any) -> str:
    return "".join(t["title"][-1] for t in env["client"].get("/api/library/tracks", params=params).json()["items"])


def test_create_change_remove_and_restart(env: dict[str, Any]) -> None:
    files = {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in Path(env["music_dir"]).iterdir()}
    track = lambda c: c.get(f"/api/library/tracks/{env['ids']['a']}").json()  # noqa: E731
    shown = lambda c: {k: track(c)[k] for k in ("rating", "personal_tags", "has_note")}  # noqa: E731
    client = env["client"]
    assert shown(client) == {"rating": None, "personal_tags": [], "has_note": False}
    assert prefs(env, "a", rating=3, mood_tags=["Voyage", " été  2026 ", "ETE 2026"], notes=" Vu à Lyon ").json()["notes"] == "Vu à Lyon"
    prefs(env, "a", rating=5)  # the rest is kept
    assert shown(client) == {"rating": 5, "personal_tags": ["été 2026", "voyage"], "has_note": True}
    favourite = client.post(f"/api/library/tracks/{env['ids']['a']}/favorite", json={"is_favorite": True}).json()
    assert favourite["rating"] == 5, "the row shown after another change keeps its stars"
    with TestClient(_app(env)) as again:
        assert shown(again) == {"rating": 5, "personal_tags": ["été 2026", "voyage"], "has_note": True}
    client.app.state.services.library.start_scan(blocking=True, full_rebuild=True)
    assert shown(client)["rating"] == 5, "a full scan does not touch personal information"
    prefs(env, "a", clear_rating=True, mood_tags=[], notes="")
    assert shown(client) == {"rating": None, "personal_tags": [], "has_note": False}
    assert {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in Path(env["music_dir"]).iterdir()} == files


def test_wrong_values_are_refused_and_change_nothing(env: dict[str, Any]) -> None:
    prefs(env, "a", rating=4, mood_tags=["calme"])
    for body in ({"rating": 0}, {"rating": 6}, {"notes": "x" * 1001}, {"mood_tags": ["x" * 41]}, {"mood_tags": [f"t{i}" for i in range(21)]}):
        assert prefs(env, "a", **body).status_code in (400, 422), body
    assert env["client"].get(f"/api/discovery/tracks/{env['ids']['a']}/prefs").json()["mood_tags"] == ["calme"]
    assert env["client"].put("/api/discovery/tracks/99999/prefs", json={"rating": 3}).status_code == 404


def test_sort_and_filters(env: dict[str, Any]) -> None:
    for name, rating in (("a", 2), ("c", 5), ("d", 4)):
        prefs(env, name, rating=rating)
    prefs(env, "d", mood_tags=["soirée"])
    assert titles(env, sort_by="rating", sort_dir="desc") == "cdabe"
    assert titles(env, sort_by="rating") == "adcbe"  # not rated: last either way
    assert titles(env, rating_min=4) == "cd" and titles(env, unrated=True) == "be"
    assert titles(env, personal_tag="SOIREE") == "d" and titles(env, personal_tag="soir") == ""
    assert env["client"].get("/api/library/track-ids", params={"rating_min": 5}).json()["ids"] == [env["ids"]["c"]]


def test_several_tracks_at_once(env: dict[str, Any]) -> None:
    client, ids = env["client"], env["ids"]
    bulk = lambda names, **body: client.post("/api/discovery/tracks/prefs", json={"track_ids": [ids[n] for n in names], **body})  # noqa: E731
    prefs(env, "b", mood_tags=["calme", "nuit"], notes="à garder")
    assert bulk("abc", rating=4, add_tags=["Travail"]).json() == {"changed": 3}
    assert bulk("abc", rating=4, add_tags=["travail"]).json() == {"changed": 0}
    seen = client.get(f"/api/discovery/tracks/{ids['b']}/prefs").json()
    assert (seen["rating"], seen["mood_tags"], seen["notes"]) == (4, ["calme", "nuit", "travail"], "à garder")
    assert client.get("/api/discovery/tags").json()["items"] == [
        {"name": "travail", "track_count": 3}, {"name": "calme", "track_count": 1}, {"name": "nuit", "track_count": 1}]
    # Renaming a tag everywhere is the same operation.
    bulk("abcde", add_tags=["bureau"], remove_tags=["TRAVAIL"], clear_rating=True)
    tags = client.get("/api/discovery/tags").json()
    assert "travail" not in {t["name"] for t in tags["items"]} and "travail" in tags["suggestions"]
    assert titles(env, unrated=True) == "abcde"
    prefs(env, "e", mood_tags=[f"t{i}" for i in range(20)])
    assert bulk("de", add_tags=["un de trop"]).status_code == 400
    assert titles(env, personal_tag="un de trop") == "", "all or nothing"


def test_used_by_smart_playlists_and_recommendations(env: dict[str, Any]) -> None:
    client = env["client"]
    prefs(env, "a", rating=5, mood_tags=["nuit"])
    prefs(env, "b", mood_tags=["nuit"])
    prefs(env, "d", rating=1, mood_tags=["nuit"])
    rules = {"match": "all", "conditions": [{"field": "rating", "op": "gte", "value": 4}, {"field": "tag", "op": "is", "value": "nuit"}]}
    made = client.post("/api/discovery/smart-playlists", json={"name": "Nuit", "rules": rules}).json()
    assert [t["title"] for t in made["tracks"]] == ["Titre a"]
    prefs(env, "b", rating=4)
    assert client.get(f"/api/discovery/smart-playlists/{made['id']}").json()["track_count"] == 2
    prefs(env, "b", clear_rating=True)
    found = {t["track"]["title"][-1]: t["reason"] for t in client.get("/api/discovery/recommendations").json()["tracks"]}
    assert found["b"] == "Même tag personnel que vos préférés : nuit"
    assert "d" not in found, "a low rating is a clear answer"


def test_purging_missing_tracks_announces_personal_information(env: dict[str, Any]) -> None:
    client, ids = env["client"], env["ids"]
    prefs(env, "a", rating=5)
    prefs(env, "b", mood_tags=["x"])
    prefs(env, "b", mood_tags=[])
    for name in "ab":
        (Path(env["music_dir"]) / f"{name}.mp3").unlink()
    client.app.state.services.library.start_scan(blocking=True)
    seen = client.post("/api/library/missing/preview", json={"track_ids": [ids["a"], ids["b"]]}).json()
    assert seen["purgeable"] == 2 and seen["consequences"]["personal"] == 1

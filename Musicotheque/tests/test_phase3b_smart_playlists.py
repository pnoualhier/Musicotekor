"""Phase 3B: rules, operators, all/any/groups, sorting, limits, freshness, lyrics and ReplayGain facts."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterator

import pytest
from fastapi.testclient import TestClient

from backend.core.library_manager import LibraryManager
from backend.database.database import DatabaseManager
from backend.database.models import (
    Album, Artist, CultureSong, CultureTrackLink, Genre, ScanLocation, SmartPlaylist, Track, TrackDiscoveryPref,
)
from backend.discovery import smart_playlists as sp
from backend.discovery.smart_rules import MAX_CONDITIONS, OPERATORS, RuleError, normalize_rules
from backend.main import create_app
from backend.utils.config import ConfigManager
from tests.conftest import generate_audio_file

NOW = datetime.now(timezone.utc)


@pytest.fixture
def db(tmp_path: Path) -> Iterator[DatabaseManager]:
    manager = DatabaseManager(tmp_path / "lib.db")
    manager.initialize()
    with manager.session(write=True) as s:
        s.add(ScanLocation(id=1, path="/m"))
        s.add_all([Artist(id=1, name="Étienne Dupré", normalized_name="a"), Artist(id=2, name="Bowie", normalized_name="b"),
                   Genre(id=1, name="Électro", normalized_name="e"), Genre(id=2, name="Rock", normalized_name="r")])
        s.flush()
        s.add(Album(id=1, title="Nuits d'été", normalized_title="n", artist_id=1))
        s.flush()
        rows = [
            # id, title, artist, album, genre, year, seconds, plays, last played (days), added (days), favourite, availability
            (1, "Été indien", 1, 1, 1, 1985, 200.0, 0, None, 1, True, "present"),
            (2, "Zoo", 2, None, 2, 1999, 400.0, 5, 2, 10, False, "present"),
            (3, "Élan (instrumental)", 2, None, 2, None, None, 1, 200, 100, False, "present"),
            (4, "abri", None, None, None, 2010, 90.0, 9, 50, 400, True, "present"),
            (5, "Perdu", 1, 1, 1, 1985, 210.0, 3, 5, 5, True, "missing"),
        ]
        for i, title, artist, album, genre, year, sec, plays, last, added, fav, state in rows:
            s.add(Track(
                id=i, location_id=1, file_path=f"/m/{'Étage' if i == 1 else 'rez'}/{i}.mp3", filename=f"{i}.mp3",
                file_format="flac" if i == 2 else "mp3", title=title, artist_id=artist, album_id=album, genre_id=genre,
                year=year, duration_seconds=sec, play_count=plays, is_favorite=fav, availability=state, has_cover=i == 2,
                last_played_at=NOW - timedelta(days=last) if last is not None else None,
                indexed_at=NOW - timedelta(days=added), track_number=i,
            ))
        s.flush()
        s.add_all([
            TrackDiscoveryPref(track_id=1, rating=5, mood_tags_json=json.dumps(["soirée", "calme"]), notes="Vu en concert"),
            TrackDiscoveryPref(track_id=2, rating=2, mood_tags_json="pas du json"),
        ])
        s.add(CultureSong(id=1, source_id="x", title="Abri", normalized_title="abri", style="Chanson réaliste"))
        s.flush()
        s.add(CultureTrackLink(culture_song_id=1, track_id=4, confidence_level="certain"))
    yield manager
    manager.dispose()


def ids(db: DatabaseManager, rules: dict[str, Any], **kw: Any) -> list[int]:
    found = [t["id"] for t in sp.evaluate_smart_playlist_rules(db, rules, **kw)]
    return found if kw else sorted(found)


def one(field: str, op: str, value: Any = None) -> dict[str, Any]:
    return {"match": "all", "conditions": [{"field": field, "op": op, "value": value}]}


def day(offset: int) -> str:
    return (datetime.now() - timedelta(days=offset)).date().isoformat()


CASES: list[tuple[str, str, Any, list[int]]] = [
    ("title", "contains", "ETE", [1]), ("title", "not_contains", "é", [2, 4]), ("title", "is", "zoo", [2]),
    ("title", "is_not", "Zoo", [1, 3, 4]), ("title", "starts_with", "el", [3]),
    ("artist", "is", "etienne dupre", [1]), ("artist", "is_not", "Bowie", [1, 4]), ("artist", "absent", None, [4]),
    ("artist", "present", None, [1, 2, 3]), ("album", "contains", "d'ete", [1]), ("album", "absent", None, [2, 3, 4]),
    ("genre", "starts_with", "electr", [1]), ("genre", "not_contains", "rock", [1, 4]),
    ("style", "contains", "realiste", [4]), ("style", "contains", "rock", [2, 3]),
    ("folder", "contains", "etage", [1]), ("folder", "starts_with", "/m/rez", [2, 3, 4]),
    ("file_format", "is", ".FLAC", [2]), ("file_format", "is_not", "flac", [1, 3, 4]),
    ("mood", "is", "instrumental", [3]), ("mood", "is", "calme", [1]),
    ("tag", "is", "Soiree", [1]), ("tag", "starts_with", "cal", [1]), ("tag", "present", None, [1]),
    ("tag", "is_not", "calme", [2, 3, 4]), ("note", "contains", "concert", [1]), ("note", "absent", None, [2, 3, 4]),
    ("year", "is", "1999", [2]), ("year", "is_not", 1999, [1, 3, 4]), ("year", "gt", 1999, [4]), ("year", "gte", 1999, [2, 4]),
    ("year", "lt", 1999, [1]), ("year", "lte", 1999, [1, 2]), ("year", "between", [2000, 1980], [1, 2]),
    ("year", "absent", None, [3]), ("duration", "between", [90, 200], [1, 4]), ("duration", "gt", 200, [2]),
    ("play_count", "is", 0, [1]), ("play_count", "gte", 5, [2, 4]), ("rating", "gte", 2, [1, 2]),
    ("rating", "absent", None, [3, 4]), ("rating", "is_not", 5, [2, 3, 4]),
    ("last_played", "within_days", 30, [2]), ("last_played", "older_than_days", 30, [3, 4]),
    ("last_played", "absent", None, [1]), ("last_played", "after", day(51), [2, 4]), ("last_played", "before", day(50), [3]),
    ("added", "between", [day(10), day(10)], [2]), ("added", "older_than_days", 50, [3, 4]),
    ("favorite", "present", None, [1, 4]), ("favorite", "absent", None, [2, 3]), ("cover", "present", None, [2]),
    ("culture", "present", None, [4]), ("culture", "absent", None, [1, 2, 3]),
    ("availability", "is", "missing", [5]), ("availability", "is_not", "missing", [1, 2, 3, 4]),
    ("lyrics", "absent", None, [1, 2, 3, 4]), ("replaygain", "present", None, []),
]


@pytest.mark.parametrize(("field", "op", "value", "expected"), CASES)
def test_each_operator(db: DatabaseManager, field: str, op: str, value: Any, expected: list[int]) -> None:
    assert ids(db, one(field, op, value)) == expected


def test_every_field_is_covered() -> None:
    assert {c[0] for c in CASES} == set(OPERATORS)


def test_all_any_and_groups(db: DatabaseManager) -> None:
    rock, fav = {"field": "genre", "op": "is", "value": "rock"}, {"field": "favorite", "op": "present"}
    short = {"field": "duration", "op": "lt", "value": 100}
    assert ids(db, {"match": "all", "conditions": [rock, fav]}) == []
    assert ids(db, {"match": "any", "conditions": [rock, fav]}) == [1, 2, 3, 4]
    assert ids(db, {"match": "all", "conditions": [fav, {"match": "any", "conditions": [rock, short]}]}) == [4]
    assert ids(db, {"match": "any", "conditions": [rock, {"match": "all", "conditions": [fav, short]}]}) == [2, 3, 4]
    assert ids(db, {"match": "any", "conditions": []}) == [1, 2, 3, 4]  # no rule: everything playable
    assert ids(db, {"match": "all", "conditions": [fav, {"match": "any", "conditions": []}]}) == [1, 4]


@pytest.mark.parametrize("rules", [
    [], {"conditions": "x"}, {"match": "xor", "conditions": []}, {"conditions": ["x"]}, one("nope", "is", 1),
    one("year", "contains", "1"), one("year", "is", "abc"), one("year", "is", True), one("year", "between", [1]),
    one("artist", "is", "  "), one("added", "before", "hier"), one("added", "within_days", -1), one("added", "within_days", 10**8),
    one("availability", "is", "?"), {"year_min": "abc"}, {"conditions": [one("title", "is", "a")["conditions"][0]] * (MAX_CONDITIONS + 1)},
    {"conditions": [{"conditions": [{"conditions": []}]}]},
])
def test_wrong_rules_are_refused(rules: Any) -> None:
    with pytest.raises(RuleError):
        normalize_rules(rules)


def test_rules_of_version_1_0_still_work(db: DatabaseManager) -> None:
    for rules, expected in (
        ({}, [1, 2, 3, 4]), ({"artist": "BOW"}, [2, 3]), ({"year_min": 1980, "year_max": 1989}, [1]), ({"year_min": 1999}, [2, 4]),
        ({"year_min": 2000, "year_max": 1980}, []), ({"duration_max": 180}, [4]), ({"never_played": True}, [1]), ({"never_played": False}, [1, 2, 3, 4]),
        ({"play_count_min": 1, "last_played_before_days": 90}, [3]), ({"added_within_days": 30}, [1, 2]), ({"rating_min": 4}, [1]),
        ({"is_favorite": False}, [2, 3]), ({"has_culture": True}, [4]), ({"mood": "instrumental"}, [3]), ({"style": "chanson"}, [4]),
        ({"file_format": ".mp3", "folder": "rez"}, [3, 4]), ({"inconnu": 1}, [1, 2, 3, 4]),
    ):
        assert ids(db, rules) == expected, rules


def test_sorting_and_limits(db: DatabaseManager) -> None:
    order = lambda by, way="asc", **kw: ids(db, {}, sort_by=by, sort_dir=way, **kw)  # noqa: E731
    assert order("title") == [4, 3, 1, 2]  # accents and case ignored
    assert order("title", "desc") == [2, 1, 3, 4]
    assert order("artist") == [4, 3, 2, 1]
    assert order("year") == [1, 2, 4, 3] and order("year", "desc") == [4, 2, 1, 3]  # unknown year last
    assert order("play_count", "desc") == [4, 2, 3, 1]
    assert order("duration_seconds", "desc") == [2, 1, 4, 3]
    assert order("last_played_at", "desc") == [2, 4, 3, 1]
    assert order("indexed_at", "desc") == [1, 2, 3, 4]
    assert order("rating", "desc")[:2] == [1, 2]
    assert order("album", "desc")[0] == 1
    assert order("title", limit_count=2) == [4, 3]
    shuffles = {tuple(order("random", seed=n)) for n in range(20)}
    assert len(shuffles) > 5 and all(sorted(s) == [1, 2, 3, 4] for s in shuffles)
    assert order("random", seed=7) == order("random", seed=7)


def test_hostile_text_is_only_text(db: DatabaseManager) -> None:
    for text in ("%", "_", "' OR 1=1 --", '"', "\\"):
        assert ids(db, one("title", "contains", text)) == [], text


def test_unreadable_saved_rules_select_nothing_and_say_why(db: DatabaseManager) -> None:
    with db.session(write=True) as s:
        s.add(SmartPlaylist(name="Cassée", rules_json="{oups"))
        s.add(SmartPlaylist(name="Future", rules_json=json.dumps(one("nouveau", "is", 1))))
    lists = {p["name"]: p for p in sp.list_smart_playlists(db)}
    for name in ("Cassée", "Future"):
        assert lists[name]["error"] and lists[name]["track_count"] == 0
        assert sp.get_smart_playlist_detail(db, lists[name]["id"])["tracks"] == []


def _app(env: dict[str, Any]) -> Any:
    return create_app(config_path=env["config_path"], db_path=env["db_path"], preferred_engine="null", start_watcher=False)


def test_api_create_preview_update_and_restart(isolated_env: dict[str, Any]) -> None:
    for i in range(3):
        generate_audio_file(isolated_env["music_dir"] / f"{i}.mp3", title=f"Titre {i}", artist="Zoé")
    url = "/api/discovery/smart-playlists"
    with TestClient(_app(isolated_env)) as client:
        client.post("/api/locations", json={"path": str(isolated_env["music_dir"]), "watch_enabled": False})
        client.app.state.services.library.start_scan(blocking=True)
        rules = {"match": "any", "conditions": [{"field": "title", "op": "is", "value": "titre 1"}, {"field": "play_count", "op": "gte", "value": 1}]}
        seen = client.post(f"{url}/preview", json={"rules": rules, "limit_count": 1}).json()
        assert (seen["total_matching"], seen["track_count"], len(seen["tracks"])) == (1, 1, 1)
        refused = client.post(f"{url}/preview", json={"rules": one("year", "is", "x")})
        assert refused.status_code == 400 and "nombre" in refused.json()["detail"]
        assert client.post(url, json={"name": "X", "rules": one("year", "is", "x")}).status_code == 400
        made = client.post(url, json={"name": "Ma liste", "rules": rules, "sort_by": "random", "limit_count": 5000}).json()
        assert made["rules"] == rules and made["depends_on_listening"] is True and made["track_count"] == 1
        other = client.post(url, json={"name": "Autre", "rules": {}}).json()
        taken = client.patch(f"{url}/{other['id']}", json={"name": "Ma liste"})
        assert taken.status_code == 400 and "existe déjà" in taken.json()["detail"]
        assert client.patch(f"{url}/{made['id']}", json={"rules": one("nope", "is", 1)}).status_code == 400

        # Live data: a listen is enough to enter the list.
        track = next(t for t in client.get("/api/library/tracks").json()["items"] if t["title"] == "Titre 2")
        client.app.state.services.library.record_play(track["id"])
        assert client.get(f"{url}/{made['id']}").json()["total_matching"] == 2
    with TestClient(_app(isolated_env)) as client:
        again = next(p for p in client.get(url).json()["items"] if p["name"] == "Ma liste")
        assert again["normalized_rules"] == rules and again["total_matching"] == 2


def test_lyrics_and_replaygain_are_read_in_the_background_only_when_asked(isolated_env: dict[str, Any]) -> None:
    from mutagen.id3 import ID3, TXXX, USLT

    music: Path = isolated_env["music_dir"]
    paths = [generate_audio_file(music / f"{n}.mp3", title=n) for n in ("nu", "tag", "fichier", "gain")]
    tags = ID3(paths[1])
    tags.add(USLT(encoding=3, lang="fra", desc="", text="La la la"))
    tags.save(paths[1])
    tags = ID3(paths[3])
    tags.add(TXXX(encoding=3, desc="REPLAYGAIN_TRACK_GAIN", text="-3.20 dB"))
    tags.save(paths[3])
    (music / "fichier.lrc").write_text("[00:01.00]Bonjour", encoding="utf-8")
    before = {p: (Path(p).read_bytes(), Path(p).stat().st_mtime_ns) for p in paths}
    notices: list[dict[str, Any]] = []
    config = ConfigManager(isolated_env["config_path"])
    lib = LibraryManager(config, DatabaseManager(isolated_env["db_path"]), lambda name, data: notices.append({"event": name, **data}))
    lib.db.initialize()
    lib.add_location(str(music))
    lib.start_scan(blocking=True)
    titles = lambda rules: sorted(t["title"] for t in sp.evaluate_smart_playlist_rules(lib.db, rules))  # noqa: E731
    with_lyrics, with_gain = one("lyrics", "present"), one("replaygain", "present")
    assert lib.file_facts.ensure({"title"})["running"] is False and lib.file_facts._thread is None

    progress = lib.file_facts.ensure({"lyrics", "replaygain"})
    assert progress == {"running": True, "done": 0, "total": 8}
    assert lib.file_facts.wait()
    assert titles(with_lyrics) == ["fichier", "tag"] and titles(with_gain) == ["gain"]
    assert sum(n.get("action") == "file_facts_ready" for n in notices) == 1
    assert {p: (Path(p).read_bytes(), Path(p).stat().st_mtime_ns) for p in paths} == before, "files are only read"

    # Nothing new: no second notification, or the interface would reload for ever.
    lib.file_facts.refresh_soon()
    lib.file_facts.ensure({"lyrics", "replaygain"})
    assert lib.file_facts.wait() and sum(n.get("action") == "file_facts_ready" for n in notices) == 1

    (music / "fichier.lrc").unlink()
    (music / "nu.txt").write_text("Des paroles", encoding="utf-8")
    lib.file_facts.refresh_soon()
    lib.file_facts.ensure({"lyrics"})
    assert lib.file_facts.wait() and titles(with_lyrics) == ["nu", "tag"]
    lib.shutdown()

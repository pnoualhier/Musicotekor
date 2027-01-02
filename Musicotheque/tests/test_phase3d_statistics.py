"""Phase 3D: listening statistics, periods, history search and sort, exports."""

from __future__ import annotations

import csv
import io
import os
import random
import time
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from typing import Any, Iterator

import pytest
from fastapi.testclient import TestClient

from backend.database.models import ListeningHistory
from backend.discovery import periods
from backend.main import create_app
from tests.conftest import generate_audio_file


@pytest.fixture(autouse=True)
def paris(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """A zone with summer time: days, months and hours must be those of the user."""
    monkeypatch.setenv("TZ", "Europe/Paris")
    time.tzset()
    yield
    monkeypatch.undo()
    time.tzset()


@pytest.fixture
def env(isolated_env: dict[str, Any]) -> Iterator[dict[str, Any]]:
    for name, artist, genre, year in (
        ("Étoile", "Zoé", "Chanson", 1974), ("Rivière", "Zoé", "Chanson", 1979), ("Train", "Birds", "Blues", 1961), ("=1+1", "Birds", "Blues", 1961),
    ):
        generate_audio_file(
            isolated_env["music_dir"] / f"{artist}-{year}-{len(name)}.mp3", title=name, artist=artist, genre=genre, album=f"Album {artist}", year=str(year)
        )
    app = create_app(config_path=isolated_env["config_path"], db_path=isolated_env["db_path"], preferred_engine="null", start_watcher=False)
    with TestClient(app) as client:
        client.post("/api/locations", json={"path": str(isolated_env["music_dir"]), "watch_enabled": False})
        client.app.state.services.library.start_scan(blocking=True)
        ids = {t["title"]: t["id"] for t in client.get("/api/library/tracks").json()["items"]}
        yield {**isolated_env, "client": client, "ids": ids, "db": client.app.state.services.library.db}


def listen(env: dict[str, Any], title: str, at: datetime, seconds: float = 40.0, **fields: Any) -> None:
    row = {"source": "library", "status": "completed", "is_significant": seconds >= 30, "excluded_from_stats": False, **fields}
    with env["db"].session(write=True) as session:
        session.add(ListeningHistory(
            track_id=env["ids"][title], started_at=at.astimezone(timezone.utc), listened_seconds=seconds, duration_seconds=60.0, **row
        ))


def stats(env: dict[str, Any], **params: Any) -> dict[str, Any]:
    response = env["client"].get("/api/discovery/stats", params={"refresh": True, **params})
    assert response.status_code == 200, response.text
    return response.json()


def history(env: dict[str, Any], **params: Any) -> dict[str, Any]:
    return env["client"].get("/api/discovery/history", params=params).json()


def local(*args: int) -> datetime:
    return datetime(*args).astimezone()


def test_nothing_is_invented_without_any_listen(env: dict[str, Any]) -> None:
    for period in ("day", "week", "month", "year", "all"):
        data = stats(env, period=period)
        heard = data["listening"]
        assert data["general"]["significant_sessions"] == 0 and data["general"]["total_listened_seconds"] == 0
        assert heard["activity"] == {"unit": None, "items": []}
        assert (heard["distinct_tracks"], heard["new_tracks"], heard["replayed_tracks"]) == (0, 0, 0)
        assert not any(heard[key] for key in heard if key.startswith("top_"))
        assert data["personal"]["average_rating"] is None


def test_figures_match_the_recorded_sessions(env: dict[str, Any]) -> None:
    day = local(2026, 3, 10, 12)
    for hour in range(3):
        listen(env, "Étoile", day + timedelta(hours=hour), 50)
    listen(env, "Rivière", day, 35)
    listen(env, "Train", day - timedelta(days=40), 60)
    listen(env, "Train", day, 45)
    listen(env, "=1+1", day, 10)  # too short
    listen(env, "=1+1", day, 50, excluded_from_stats=True)
    data = stats(env, period="custom", start="2026-03-10", end="2026-03-10")
    heard = data["listening"]
    assert (data["general"]["significant_sessions"], data["general"]["total_listened_seconds"]) == (5, 230.0)
    assert (heard["distinct_tracks"], heard["replayed_tracks"]) == (3, 1)
    assert heard["new_tracks"] == 2, "« Train » had been listened to before"
    assert [(a["name"], a["plays"], a["listened_seconds"]) for a in heard["top_artists"]] == [("Zoé", 4, 185.0), ("Birds", 1, 45.0)]
    assert [(t["title"], t["plays"], t["album"]) for t in heard["top_tracks"]][0] == ("Étoile", 3, "Album Zoé")
    assert [(g["name"], g["plays"]) for g in heard["top_genres"]] == [("Chanson", 4), ("Blues", 1)]
    assert [(d["decade"], d["plays"], d["library_tracks"]) for d in heard["top_decades"]] == [("1960s", 1, 2), ("1970s", 4, 2)]
    # Excluding a track from the statistics removes all its sessions.
    env["client"].put(f"/api/discovery/tracks/{env['ids']['Étoile']}/prefs", json={"exclude_from_stats": True})
    assert stats(env, period="all")["general"]["significant_sessions"] == 3


def test_days_and_hours_are_those_of_the_user(env: dict[str, Any]) -> None:
    listen(env, "Étoile", local(2026, 7, 1, 0, 30))  # still June 30th in UTC
    listen(env, "Étoile", local(2026, 7, 3, 23, 59))
    data = stats(env, period="custom", start="2026-07-01", end="2026-07-03")["listening"]["activity"]
    assert data["unit"] == "day"
    assert [(b["bucket"], b["plays"]) for b in data["items"]] == [("2026-07-01", 1), ("2026-07-02", 0), ("2026-07-03", 1)]
    assert stats(env, period="custom", start="2026-06-30", end="2026-06-30")["general"]["significant_sessions"] == 0
    hours = stats(env, period="custom", start="2026-07-01", end="2026-07-01")["listening"]["activity"]
    assert hours["unit"] == "hour" and hours["items"][0] == {"bucket": "2026-07-01T00", "plays": 1, "listened_seconds": 40.0}
    assert len(hours["items"]) == 24


@pytest.mark.parametrize("day,count", [(date(2026, 3, 29), 23), (date(2026, 10, 25), 24)])
def test_days_with_a_clock_change(env: dict[str, Any], day: date, count: int) -> None:
    listen(env, "Étoile", periods.local_midnight(day) + timedelta(hours=3, minutes=30))
    listen(env, "Étoile", periods.local_midnight(day + timedelta(days=1)) - timedelta(minutes=5))
    items = stats(env, period="custom", start=str(day), end=str(day))["listening"]["activity"]["items"]
    assert len(items) == count and sum(b["plays"] for b in items) == 2


def test_fixed_periods() -> None:
    now = datetime(2026, 3, 15, 10, 20).astimezone()
    start = lambda name: periods.resolve(name, now=now).start.astimezone().strftime("%Y-%m-%d %H:%M")  # type: ignore[union-attr]  # noqa: E731
    assert start("day") == "2026-03-14 11:00"
    assert start("week") == "2026-03-09 00:00"
    assert start("month") == "2026-02-14 00:00"
    assert start("year") == "2025-04-01 00:00"
    assert periods.resolve("all").start is None


@pytest.mark.parametrize("params", [
    {"period": "custom"}, {"period": "custom", "start": "2026-02-02", "end": "2026-02-01"}, {"period": "custom", "end": "9999-12-31"},
    {"period": "custom", "start": "hier"}, {"period": "siècle"},
])
def test_impossible_periods_are_refused_everywhere(env: dict[str, Any], params: dict[str, str]) -> None:
    for path in ("stats", "history", "stats/export", "history/export"):
        assert env["client"].get(f"/api/discovery/{path}", params=params).status_code in (400, 422), path


def test_statistics_agree_with_the_history_on_random_data(env: dict[str, Any]) -> None:
    rng = random.Random(3)
    now = datetime.now(timezone.utc)
    sessions = [(rng.choice(list(env["ids"])), now - timedelta(days=rng.random() ** 3 * 900), rng.choice([5, 31, 44, 58])) for _ in range(300)]
    for title, at, seconds in sessions:
        listen(env, title, at, seconds)
    for period in ("day", "week", "month", "year", "all"):
        data = stats(env, period=period)
        begin = periods.resolve(period).start
        kept = [s for s in sessions if s[2] >= 30 and (begin is None or s[1] >= begin)]
        plays = Counter(s[0] for s in kept)
        first: dict[str, datetime] = {}
        for title, at, seconds in sessions:
            if seconds >= 30:
                first[title] = min(at, first.get(title, at))
        assert data["general"]["significant_sessions"] == len(kept) == history(env, period=period, significant_only=True)["total"]
        assert data["general"]["total_listened_seconds"] == pytest.approx(sum(s[2] for s in kept))
        assert {t["title"]: t["plays"] for t in data["listening"]["top_tracks"]} == dict(plays)
        assert sum(b["plays"] for b in data["listening"]["activity"]["items"]) == len(kept)
        assert sum(b["listened_seconds"] for b in data["listening"]["activity"]["items"]) == pytest.approx(sum(s[2] for s in kept))
        assert data["listening"]["new_tracks"] == sum(1 for at in first.values() if begin is None or at >= begin)


def test_history_search_filters_sort_and_pages(env: dict[str, Any]) -> None:
    base = local(2026, 1, 5, 10)
    for i, (title, seconds, source) in enumerate((("Étoile", 40, "radio"), ("Rivière", 55, "library"), ("Train", 3, "library"), ("Étoile", 31, "library"))):
        listen(env, title, base + timedelta(days=i), seconds, source=source, status="skipped" if seconds < 5 else "completed")
    titles = lambda **p: [i["track"]["title"] for i in history(env, **p)["items"]]  # noqa: E731
    assert titles() == ["Étoile", "Train", "Rivière", "Étoile"]
    assert titles(search="ETOILE") == ["Étoile", "Étoile"]
    assert titles(search="album zoe riviere") == ["Rivière"], "every word, wherever it is"
    assert titles(search="100%") == titles(search="_") == []
    assert titles(search="étoile", source="radio") == ["Étoile"]
    assert titles(status="skipped") == ["Train"]
    assert titles(sort_by="title", sort_dir="asc") == ["Étoile", "Étoile", "Rivière", "Train"]
    assert titles(sort_by="listened_seconds", sort_dir="asc")[0] == "Train"
    assert titles(period="custom", start="2026-01-06", end="2026-01-07") == ["Train", "Rivière"]
    pages = [history(env, offset=o, limit=2, sort_by="artist", sort_dir="asc") for o in (0, 2)]
    assert [p["total"] for p in pages] == [4, 4]
    assert len({i["id"] for p in pages for i in p["items"]}) == 4
    assert env["client"].get("/api/discovery/history", params={"sort_by": "id; DROP"}).status_code == 422


def test_exports(env: dict[str, Any]) -> None:
    listen(env, "=1+1", local(2026, 7, 1, 0, 30), 50)
    listen(env, "Étoile", local(2026, 7, 2, 9), 40, source="radio")
    env["client"].put(f"/api/discovery/tracks/{env['ids']['Étoile']}/prefs", json={"rating": 4, "mood_tags": ["nuit"]})
    get = lambda path, **p: env["client"].get(f"/api/discovery/{path}/export", params=p)  # noqa: E731
    response = get("history", format="csv")
    assert response.headers["content-disposition"] == f'attachment; filename="musicotekor-historique-{date.today()}.csv"'
    assert response.content.startswith(b"\xef\xbb\xbf")
    rows = list(csv.DictReader(io.StringIO(response.content.decode("utf-8-sig"))))
    assert [(r["Date"], r["Titre"], r["Source"], r["Significative"]) for r in rows] == [
        ("2026-07-01T00:30:00+02:00", "'=1+1", "library", "oui"), ("2026-07-02T09:00:00+02:00", "Étoile", "radio", "oui"),
    ], "a title never becomes a formula in a spreadsheet"
    assert str(env["music_dir"]) not in response.text, "no file path leaves the application"
    data = get("history", format="json", search="etoile").json()["history"]
    assert [(r["title"], r["listened_seconds"]) for r in data] == [("Étoile", 40.0)]
    exported = get("stats", format="json", period="all").json()
    shown = stats(env, period="all")
    assert {k: exported[k] for k in shown} == shown
    table = list(csv.reader(io.StringIO(get("stats", format="csv").content.decode("utf-8-sig"))))
    assert ["Résumé", "Écoutes comptées", "", "2", "90.0", "2"] in table
    assert ["Notes", "4 sur 5", "", "", "", "1"] in table and ["Tags personnels", "nuit", "", "", "", "1"] in table
    assert get("history", format="xlsx").status_code == 422


def test_a_large_history_is_exported_whole(env: dict[str, Any]) -> None:
    now = datetime.now(timezone.utc)
    with env["db"].session(write=True) as session:
        session.add_all(ListeningHistory(
            track_id=env["ids"]["Train"], started_at=now - timedelta(minutes=i), listened_seconds=40.0, source="library",
            status="completed", is_significant=True, excluded_from_stats=False) for i in range(2500))
    text = env["client"].get("/api/discovery/history/export").content.decode("utf-8-sig")
    assert len(text.splitlines()) == 2501
    assert len(env["client"].get("/api/discovery/history/export?format=json").json()["history"]) == 2500


def test_a_queue_is_not_a_listen_and_a_listen_counts_once(env: dict[str, Any]) -> None:
    client = env["client"]
    for title in env["ids"]:
        client.post("/api/player/queue/add", json={"track_id": env["ids"][title]})
    assert history(env)["total"] == 0
    player = client.app.state.services.player
    player.play_track_id(env["ids"]["Étoile"])
    player._session_accum_sec = 45.0
    player.next()
    player.stop()
    rows = [(i["track"]["title"], i["is_significant"]) for i in history(env, sort_dir="asc")["items"]]
    assert rows.count(("Étoile", True)) == 1
    assert stats(env)["general"]["significant_sessions"] == 1


def test_the_server_uses_the_zone_of_the_computer() -> None:
    assert os.environ["TZ"] == "Europe/Paris"
    assert periods.local_midnight(date(2026, 7, 1)).isoformat() == "2026-06-30T22:00:00+00:00"

"""Phase 3G: the sound played by a browser page. The page is simulated here; a real one is used by Playwright."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Callable, Iterator

import pytest
from fastapi.testclient import TestClient

from backend.main import create_app
from backend.player import browser_engine
from tests.conftest import generate_audio_file

ME, OTHER = "page-aaaa", "page-bbbb"


def wait(condition: Callable[[], Any], timeout: float = 5.0) -> None:
    limit = time.monotonic() + timeout
    while not condition():
        assert time.monotonic() < limit
        time.sleep(0.02)


class Page:
    def __init__(self, client: TestClient, name: str = ME) -> None:
        self.http, self.name = client, name

    def status(self) -> dict[str, Any]:
        return self.http.get("/api/player/status").json()

    def do(self, command: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
        reply = self.http.post(f"/api/player/{command}", json=body or {})
        assert reply.status_code == 200, reply.text
        return reply.json()

    def claim(self, unplayable: list[str] | None = None) -> dict[str, Any]:
        return self.do("browser/claim", {"client": self.name, "unplayable": unplayable or []})

    def report(self, event: str, position: float = 0.0, **changes: Any) -> bool:
        output = self.status()["output"]
        body = {"client": self.name, "load": output["load"], "seek": output["seek"], "event": event, "position": position, "duration": 60.0}
        return self.do("browser/report", body | changes)["accepted"]

    def history(self) -> list[dict[str, Any]]:
        return self.http.get("/api/discovery/history").json()["items"]


@pytest.fixture
def env(isolated_env: dict[str, Any]) -> Iterator[dict[str, Any]]:
    for number, name in enumerate(("un.mp3", "deux.mp3", "trois.flac"), 1):
        generate_audio_file(isolated_env["music_dir"] / name, title=name, artist="A", album="B", track=str(number), duration=30)
    app = create_app(config_path=isolated_env["config_path"], db_path=isolated_env["db_path"], preferred_engine="browser", start_watcher=False)
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        assert client.post("/api/locations", json={"path": str(isolated_env["music_dir"]), "watch_enabled": False}).status_code in (200, 201)
        client.app.state.services.library.start_scan(blocking=True)
        tracks = client.get("/api/library/tracks").json()["items"]
        ids = {t["title"]: t["id"] for t in tracks}
        yield {"page": Page(client), "client": client, "ids": [ids["un.mp3"], ids["deux.mp3"], ids["trois.flac"]], **isolated_env}


def test_page_follows_the_core_player(env: dict[str, Any]) -> None:
    page, ids = env["page"], env["ids"]
    assert page.status()["output"]["client"] is None
    assert page.claim()["output"]["client"] == ME
    first = page.do("play", {"queue_ids": ids, "start_index": 0})
    assert (first["state"], first["current_track"]["id"], first["position_seconds"]) == ("playing", ids[0], 0)

    assert page.report("progress", 12.0)
    assert 12.0 <= page.status()["position_seconds"] < 13.0
    assert page.status()["duration_seconds"] == 60.0  # the page knows better than the tags

    moved = page.do("seek", {"position_seconds": 30})
    assert moved["output"]["position"] == 30 and moved["output"]["seek"] == first["output"]["seek"] + 1
    assert not page.report("progress", 13.0, seek=first["output"]["seek"])  # a report sent before the seek
    assert page.status()["position_seconds"] == 30

    paused = page.do("pause")
    assert paused["state"] == "paused" and paused["output"]["load"] == first["output"]["load"]
    assert page.do("pause")["state"] == "playing"
    page.do("volume", {"volume": 25})
    assert page.status()["volume"] == 25

    following = page.do("next")
    assert following["current_track"]["id"] == ids[1] and following["output"]["load"] > first["output"]["load"]
    assert not page.report("ended", 60, load=first["output"]["load"])  # the end of the previous track, too late
    assert page.status()["current_track"]["id"] == ids[1]


def test_end_of_track_goes_on_with_the_queue_and_counts_once(env: dict[str, Any]) -> None:
    page, ids = env["page"], env["ids"]
    page.claim()
    page.do("play", {"queue_ids": ids[:2], "start_index": 0, "source": "playlist"})
    page.report("progress", 59.0)
    page.report("ended", 60.0)
    wait(lambda: page.status()["current_track"]["id"] == ids[1])
    assert page.status()["state"] == "playing"
    page.report("ended", 60.0)
    wait(lambda: page.status()["state"] == "stopped")
    wait(lambda: len(page.history()) == 2)
    assert {(h["track_id"], h["source"], h["status"]) for h in page.history()} == {(i, "playlist", "completed") for i in ids[:2]}
    counts = {t["id"]: t["play_count"] for t in env["client"].get("/api/library/tracks").json()["items"]}
    assert [counts[i] for i in ids] == [1, 1, 0]


def test_only_one_page_plays_and_playback_goes_on_in_the_next_one(env: dict[str, Any]) -> None:
    page, ids = env["page"], env["ids"]
    other = Page(env["client"], OTHER)
    page.claim()
    page.do("play", {"queue_ids": ids, "start_index": 0})
    page.report("progress", 20.0)
    taken = other.claim()
    assert taken["output"]["client"] == OTHER and taken["state"] == "playing"
    assert 20.0 <= taken["output"]["position"] < 21.0
    assert not page.report("progress", 21.0) and other.report("progress", 21.0)
    assert not page.do("browser/release", {"client": ME})["accepted"]  # closing the silent page changes nothing
    assert page.status()["state"] == "playing"
    assert len(page.history()) == 0  # still one listening session


def test_closing_the_page_pauses_and_silence_is_not_listening(env: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    page, ids = env["page"], env["ids"]
    page.claim()
    page.do("play", {"queue_ids": ids, "start_index": 0})
    page.report("progress", 20.0)
    assert page.do("browser/release", {"client": ME})["accepted"]
    wait(lambda: page.status()["state"] == "paused")
    state = page.status()
    assert state["last_error"] == browser_engine.NO_PAGE and 20 <= state["position_seconds"] < 21.5

    # A page that disappears without a word (crash): no report for a while.
    monkeypatch.setattr(browser_engine, "LOST_AFTER_SECONDS", 1.0)
    page.claim()
    assert page.do("pause")["last_error"] is None
    wait(lambda: page.status()["state"] == "paused")
    assert page.status()["output"]["client"] is None
    page.do("stop")
    wait(lambda: page.history())
    assert page.history()[0]["listened_seconds"] < 1.0


def test_browser_waiting_for_a_click_pauses(env: dict[str, Any]) -> None:
    page = env["page"]
    page.claim()
    page.do("play", {"queue_ids": env["ids"], "start_index": 0})
    page.report("blocked")
    wait(lambda: page.status()["state"] == "paused")
    assert page.status()["last_error"] == browser_engine.BLOCKED
    resumed = page.do("pause")
    assert resumed["state"] == "playing" and resumed["last_error"] is None


def test_pause_decided_by_the_browser_reaches_the_player(env: dict[str, Any]) -> None:
    page = env["page"]
    page.claim()
    page.do("play", {"queue_ids": env["ids"], "start_index": 0})
    page.report("progress", 10.0)
    page.report("paused", 11.0)
    wait(lambda: page.status()["state"] == "paused")
    assert page.status()["position_seconds"] == 11.0 and page.status()["last_error"] is None


def test_interfaces_hear_when_the_sound_really_starts(env: dict[str, Any]) -> None:
    page = env["page"]
    with env["client"].websocket_connect("ws://127.0.0.1:8765/ws") as ws:
        assert ws.receive_json()["event"] == "connected"
        page.claim()
        page.do("play", {"queue_ids": env["ids"], "start_index": 0})
        page.report("progress", 7.0)
        seen: list[float] = []
        while not seen or seen[-1] < 7:
            event = ws.receive_json()
            if event["event"] == "player_state":
                seen.append(event["data"]["position_seconds"])
        assert seen[-1] < 8


def test_track_present_twice_keeps_its_place_in_the_queue(env: dict[str, Any]) -> None:
    page, (a, b, c) = env["page"], env["ids"]
    page.claim()
    page.do("play", {"queue_ids": [a, b, a, c], "start_index": 0})
    places = [(s["queue_index"], s["current_track"]["id"]) for s in (page.do("next") for _ in range(3))]
    assert places == [(1, b), (2, a), (3, c)]


def test_unplayable_formats_and_files_are_skipped_without_looping(env: dict[str, Any]) -> None:
    page, ids = env["page"], env["ids"]
    page.claim(unplayable=[".FLAC"])
    refused = env["client"].post("/api/player/play", json={"queue_ids": ids, "start_index": 2})
    assert refused.status_code == 400 and "(.flac)" in refused.json()["detail"]

    page.do("repeat", {"mode": "all"})
    page.do("play", {"queue_ids": ids[:2], "start_index": 0})
    page.report("error")
    wait(lambda: page.status()["current_track"]["id"] == ids[1])
    assert "un.mp3" in page.status()["last_error"]
    page.report("error")
    wait(lambda: page.status()["state"] == "stopped")
    assert "deux.mp3" in page.status()["last_error"]
    assert all(h["status"] == "skipped" and h["listened_seconds"] < 2 for h in page.history())


def test_switching_engines_keeps_the_place_and_the_page_only_speaks_to_its_engine(env: dict[str, Any]) -> None:
    page, ids = env["page"], env["ids"]
    page.claim()
    page.do("play", {"queue_ids": ids, "start_index": 0})
    page.report("progress", 15.0)
    virtual = page.do("engines/select", {"engine": "null"})
    assert virtual["state"] == "playing" and virtual["output"] is None and virtual["position_seconds"] >= 15
    assert env["client"].post("/api/player/browser/claim", json={"client": ME}).status_code == 409
    back = page.do("engines/select", {"engine": "browser"})
    assert back["output"]["position"] >= 15 and back["output"]["client"] is None
    listed = {e["name"]: e for e in env["client"].get("/api/player/engines").json()["engines"]}
    assert listed["browser"]["available"] and not listed["browser"]["supports_equalizer"]
    for body in ({"client": "../x"}, {"client": ME, "load": 1, "seek": 1, "event": "jump"}, {"client": ME, "load": 1, "seek": 1, "event": "progress", "position": -1}):
        assert env["client"].post("/api/player/browser/report", json=body).status_code == 422


def test_normalisation_lowers_the_page_but_never_raises_it() -> None:
    engine = browser_engine.BrowserAudioEngine()
    gains = []
    for gain in (-6.0, 0.0, 6.0):
        engine.set_gain(gain)
        gains.append(engine.output()["gain"])
    assert gains == [0.5012, 1.0, 1.0]


def test_stream_ranges_and_permissions(env: dict[str, Any], tmp_path: Path) -> None:
    client, track = env["client"], env["ids"][0]
    url = f"/api/library/tracks/{track}/stream"
    whole = client.get(url).content
    for asked, expected in (("bytes=0-", whole), ("bytes=10-19", whole[10:20]), ("bytes=-500", whole[-500:]), (f"bytes=5-{10**9}", whole[5:])):
        reply = client.get(url, headers={"Range": asked})
        assert (reply.status_code, reply.content) == (206, expected), asked
    assert client.get(url, headers={"Range": "bytes=0-"}).headers["content-type"] == "audio/mpeg"
    for wrong in ("bytes=-", "bytes=9999999-", "bytes=20-10", "octets=1-2"):
        assert client.get(url, headers={"Range": wrong}).status_code == 416, wrong
    # Outside the allowed folders, neither the page nor the player gets the file.
    client.app.state.services.library.is_track_path_authorized = lambda _path: False
    assert client.get(url).status_code == 403


def test_edited_tags_reach_the_player_state(env: dict[str, Any]) -> None:
    page, track = env["page"], env["ids"][0]
    page.claim()
    page.do("play", {"queue_ids": [track], "start_index": 0})
    edited = env["client"].patch(f"/api/library/tracks/{track}/metadata", json={"title": "Nouveau titre", "confirm_write": True})
    assert edited.status_code == 200, edited.text
    assert page.status()["current_track"]["title"] == "Nouveau titre"
    assert page.status()["state"] == "playing"

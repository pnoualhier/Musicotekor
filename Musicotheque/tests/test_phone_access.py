"""Access from a phone: real HTTP and WebSocket requests through the second entry of the server."""

from __future__ import annotations

import asyncio
import json
import re
import socket
import stat
import time
from typing import Any, Iterator

import httpx
import pytest
import websockets
from fastapi.testclient import TestClient

from backend.main import create_app
from backend.player import browser_engine
from backend.remote import devices as devices_module
from backend.remote import access, gate
from tests.conftest import generate_audio_file, sha256_of

PAGE = "phone-page-1"


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


class Phone:
    def __init__(self, port: int) -> None:
        self.base = f"http://127.0.0.1:{port}"
        self.http = httpx.Client(base_url=self.base, headers={"origin": self.base}, timeout=10)

    def pair(self, code: str, name: str = "Android") -> httpx.Response:
        return self.http.post("/api/remote/pair", json={"code": code, "name": name})

    def post(self, path: str, body: Any = None) -> httpx.Response:
        return self.http.post(path, json=body if body is not None else {})

    def status(self) -> dict[str, Any]:
        return self.http.get("/api/player/status").json()

    def report(self, event: str, position: float = 0.0) -> bool:
        output = self.status()["output"]
        body = {"client": PAGE, "load": output["load"], "seek": output["seek"], "event": event, "position": position}
        return self.post("/api/player/browser/report", body).json()["accepted"]

    @property
    def cookie(self) -> str:
        return f"{gate.COOKIE}={self.http.cookies[gate.COOKIE]}"


@pytest.fixture
def env(isolated_env: dict[str, Any]) -> Iterator[dict[str, Any]]:
    for number, name in enumerate(("un.mp3", "deux.mp3"), 1):
        generate_audio_file(isolated_env["music_dir"] / name, title=name, artist="A", album="B", track=str(number), duration=30)
    port = free_port()
    app = create_app(config_path=isolated_env["config_path"], db_path=isolated_env["db_path"], preferred_engine="null", start_watcher=False)
    app.state.services.config.update({"remote": {"port": port}})
    with TestClient(app, base_url="http://127.0.0.1:8765") as computer:
        computer.post("/api/locations", json={"path": str(isolated_env["music_dir"]), "watch_enabled": False})
        app.state.services.library.start_scan(blocking=True)
        ids = [t["id"] for t in computer.get("/api/library/tracks?sort_by=track_number").json()["items"]]
        yield {"app": app, "computer": computer, "port": port, "ids": ids, **isolated_env}


@pytest.fixture
def phone(env: dict[str, Any]) -> Phone:
    computer = env["computer"]
    assert computer.put("/api/remote", json={"enabled": True}).json()["running"] is True
    device = Phone(env["port"])
    assert device.pair(computer.post("/api/remote/code").json()["code"]["value"]).json() == {"name": "Android"}
    return device


def test_closed_until_enabled_and_closed_again(env: dict[str, Any]) -> None:
    computer, phone = env["computer"], Phone(env["port"])
    status = computer.get("/api/remote").json()
    assert (status["enabled"], status["running"], status["devices"]) == (False, False, [])
    assert computer.post("/api/remote/code").status_code == 409
    with pytest.raises(httpx.ConnectError):
        phone.http.get("/")
    assert computer.put("/api/remote", json={"enabled": True}).json()["running"] is True
    assert phone.http.get("/api/player/status").status_code == 401
    assert computer.put("/api/remote", json={"enabled": False}).json()["running"] is False
    with pytest.raises(httpx.ConnectError):
        Phone(env["port"]).http.get("/")


def test_port_already_taken_is_said_and_nothing_breaks(env: dict[str, Any]) -> None:
    with socket.socket() as other:
        other.bind(("0.0.0.0", env["port"]))
        other.listen()
        status = env["computer"].put("/api/remote", json={"enabled": True}).json()
    assert status["running"] is False and str(env["port"]) in status["error"]
    assert env["computer"].get("/api/health").status_code == 200


def test_code_works_once_expires_and_resists_guessing(env: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    computer = env["computer"]
    computer.put("/api/remote", json={"enabled": True})
    new_code = lambda: computer.post("/api/remote/code").json()["code"]["value"]  # noqa: E731

    assert Phone(env["port"]).pair("123456").status_code == 403  # no code asked for
    code = new_code()
    assert Phone(env["port"]).pair(f" {code[:3]} {code[3:]} ").status_code == 200
    assert Phone(env["port"]).pair(code).status_code == 403  # once only

    code = new_code()
    wrong = f"{(int(code) + 1) % 1_000_000:06d}"
    for _ in range(devices_module.MAX_WRONG_CODES):
        assert Phone(env["port"]).pair(wrong).status_code == 403
    assert Phone(env["port"]).pair(code).status_code == 403  # cancelled after too many attempts
    assert computer.get("/api/remote").json()["code"] is None

    monkeypatch.setattr(devices_module, "CODE_LIFETIME_SECONDS", 0.0)
    assert Phone(env["port"]).pair(env["app"].state.remote.devices.new_code()).status_code == 403
    for body in (b"", b"[]", b"x" * 5000, b'{"code": null}'):
        assert Phone(env["port"]).http.post("/api/remote/pair", content=body).status_code in (400, 403, 413)
    assert len(computer.get("/api/remote").json()["devices"]) == 1


def test_only_listed_actions_pass(env: dict[str, Any], phone: Phone) -> None:
    """Every route of the application is tried: one added later must be refused until it is listed here."""
    passing, readable = set(), set()
    for path, methods in env["app"].openapi()["paths"].items():
        for method in map(str.upper, methods):
            if gate.is_allowed(method, re.sub(r"\{[^}]*\}", "1", path)):
                (readable if method in ("GET", "HEAD") else passing).add(f"{method} {path}")
    assert passing == {
        "DELETE /api/player/queue/{index}", "PUT /api/player/queue", "PUT /api/discovery/tracks/{track_id}/prefs",
        "POST /api/library/tracks/{track_id}/favorite", "POST /api/remote/listen", "POST /api/player/output/computer",
        *(f"POST /api/player/{name}" for name in (
            "play", "pause", "stop", "next", "previous", "seek", "volume", "mute", "shuffle", "repeat",
            "queue/add", "queue/clear", "browser/report", "browser/release")),
        "POST /api/discovery/tracks/prefs", "POST /api/discovery/radios", "POST /api/discovery/radios/{radio_id}/exclude",
        *(f"POST /api/discovery/games/{name}" for name in ("blind-test/check", "covers/check", "years/check", "sessions")),
    }
    closed = ("settings/", "locations", "system", "scanner/history", "library/missing", "library/duplicates", "export", "covers/cache", "remote")
    assert not [r for r in readable if any(word in r for word in closed) and "/api/discovery/" not in r and "/api/culture/" not in r]


def test_refused_actions_change_nothing(env: dict[str, Any], phone: Phone) -> None:
    track, file = env["ids"][0], env["music_dir"] / "un.mp3"
    before = sha256_of(file)
    for method, path, body in (
        ("PATCH", f"/api/library/tracks/{track}/metadata", {"title": "X", "confirm_write": True}),
        ("PUT", "/api/settings", {"general": {"language": "en"}}),
        ("POST", "/api/settings/backups/restore", {"filename": "x"}),
        ("GET", "/api/settings/backups", None),
        ("POST", "/api/scanner/start", {}),
        ("POST", "/api/locations", {"path": "/home"}),
        ("POST", "/api/playlists", {"name": "X"}),
        ("POST", "/api/player/engines/select", {"engine": "null"}),
        ("PUT", "/api/remote", {"enabled": True}),
        ("POST", "/api/remote/code", {}),
        ("GET", "/api/remote", None),
        ("GET", "/api/locations", None),
        ("GET", f"/api/library/tracks/{track}/../../../settings/backups", None),
        ("GET", "/api/library/tracks/%2e%2e/%2e%2e/settings/backups", None),
    ):
        reply = phone.http.request(method, path, json=body)
        assert (reply.status_code, reply.json()["detail"]) == (403, gate.COMPUTER_ONLY), (method, path)
    for path in ("/docs", "/openapi.json", "/redoc"):
        assert phone.http.get(path).status_code == 404
    assert sha256_of(file) == before
    assert env["computer"].get(f"/api/library/tracks/{track}").json()["title"] == "un.mp3"
    assert env["computer"].get("/api/playlists").json()["items"] == []


def test_allowed_actions_work_and_folders_stay_hidden(env: dict[str, Any], phone: Phone) -> None:
    track = env["ids"][0]
    settings = phone.http.get("/api/settings").json()
    assert set(settings["settings"]) == {"general", "appearance"} and settings["config_path"] == ""
    assert phone.http.get("/api/library/tracks").json()["total"] == 2
    part = phone.http.get(f"/api/library/tracks/{track}/stream", headers={"range": "bytes=0-99"})
    assert (part.status_code, len(part.content)) == (206, 100)
    assert phone.post(f"/api/library/tracks/{track}/favorite", {"is_favorite": True}).status_code == 200
    assert phone.http.put(f"/api/discovery/tracks/{track}/prefs", json={"rating": 4}).status_code == 200
    # The sound has not been asked for here: the phone is a remote control of the computer.
    assert phone.post("/api/player/play", {"queue_ids": env["ids"], "start_index": 0}).json()["engine"]["name"] == "null"


@pytest.mark.parametrize("headers, status", [
    ({"host": "music.example.com"}, 403),  # a foreign name that points to this address
    ({"host": "127.0.0.1:1"}, 403),
    ({"origin": "http://evil.example"}, 403),
    ({"origin": "null"}, 403),
])
def test_foreign_pages_are_refused(env: dict[str, Any], phone: Phone, headers: dict[str, str], status: int) -> None:
    assert phone.http.post("/api/player/pause", headers=headers).status_code == status
    assert phone.http.get("/api/player/status", headers=headers).status_code == status


def test_origin_is_required_to_change_anything_and_proxy_headers_are_not_believed(env: dict[str, Any], phone: Phone) -> None:
    with httpx.Client(base_url=phone.base, cookies=phone.http.cookies) as bare:
        assert bare.get("/api/player/status").status_code == 200
        assert bare.post("/api/player/pause").status_code == 403
        assert bare.get("/api/player/status", headers={"x-forwarded-for": "8.8.8.8"}).status_code == 200


@pytest.mark.parametrize("client, server", [("8.8.8.8", "192.168.1.5"), ("10.2.0.9", "10.2.0.2")])
def test_public_addresses_and_other_networks_are_refused(client: str, server: str) -> None:
    answers: list[dict[str, Any]] = []

    async def run() -> None:
        async def send(message: dict[str, Any]) -> None:
            answers.append(message)

        scope = {"type": "http", "method": "GET", "path": "/", "headers": [(b"host", f"{server}:8766".encode())],
                 "server": (server, 8766), "client": (client, 1)}
        await gate.RemoteGate(None, None, lambda address: address == "192.168.1.5")(scope, None, send)  # type: ignore[arg-type]

    asyncio.run(run())
    assert answers[0]["status"] == 403


def test_address_offered_is_the_one_of_a_real_card(monkeypatch: pytest.MonkeyPatch, tmp_path: Any) -> None:
    for name, kind in (("wlan0", "1"), ("vpn-a", "65534"), ("vpn-b", "1"), ("docker0", "1")):
        (tmp_path / name).mkdir()
        (tmp_path / name / "type").write_text(kind)
    monkeypatch.setattr(access, "_NET", tmp_path)
    monkeypatch.setattr(access.socket, "if_nameindex", lambda: list(enumerate(["vpn-a", "vpn-b", "docker0", "wlan0"])))
    assert access._interfaces() == ["vpn-b", "wlan0"]  # no card known: what looks like one
    (tmp_path / "wlan0" / "device").mkdir()
    assert access._interfaces() == ["wlan0"]


def test_sockets_need_a_paired_device_and_close_when_it_is_removed(env: dict[str, Any], phone: Phone) -> None:
    url = phone.base.replace("http", "ws") + "/ws"

    async def refused(**options: Any) -> bool:
        try:
            async with websockets.connect(url, **options) as ws:
                await ws.recv()
            return False
        except websockets.exceptions.WebSocketException:
            return True

    async def run() -> None:
        assert await refused(origin=phone.base)
        assert await refused(origin="http://evil.example", additional_headers={"Cookie": phone.cookie})
        assert await refused(additional_headers={"Cookie": phone.cookie})
        async with websockets.connect(url, origin=phone.base, additional_headers={"Cookie": phone.cookie}) as ws:
            assert json.loads(await ws.recv())["event"] == "connected"
            device = (await asyncio.to_thread(env["computer"].get, "/api/remote")).json()["devices"][0]
            assert device["connected"] is True
            await asyncio.to_thread(env["computer"].delete, f"/api/remote/devices/{device['id']}")
            with pytest.raises(websockets.exceptions.ConnectionClosed):
                while True:
                    await asyncio.wait_for(ws.recv(), 5)

    asyncio.run(run())
    assert phone.http.get("/api/player/status").status_code == 401
    assert env["computer"].get("/api/remote").json()["devices"] == []


def test_removal_cuts_a_track_being_received(env: dict[str, Any], phone: Phone) -> None:
    big = env["music_dir"] / "gros.wav"
    generate_audio_file(big, title="Gros", artist="A", album="B", duration=400)
    env["app"].state.services.library.start_scan(blocking=True)
    track = next(t for t in env["computer"].get("/api/library/tracks").json()["items"] if t["file_path"] == str(big))
    received = 0
    with pytest.raises(httpx.HTTPError):
        with phone.http.stream("GET", f"/api/library/tracks/{track['id']}/stream") as reply:
            for index, chunk in enumerate(reply.iter_bytes(65536)):
                received += len(chunk)
                if index == 0:
                    device = env["computer"].get("/api/remote").json()["devices"][0]["id"]
                    env["computer"].delete(f"/api/remote/devices/{device}")
    assert 0 < received < big.stat().st_size


def test_pairing_survives_a_restart_and_the_file_holds_no_secret(env: dict[str, Any], phone: Phone) -> None:
    path = env["config_path"].with_name("remote_devices.json")
    secret = phone.http.cookies[gate.COOKIE].split(".")[1]
    assert secret not in path.read_text() and stat.S_IMODE(path.stat().st_mode) == 0o600
    store = devices_module.DeviceStore(path)
    assert store.recognise(phone.http.cookies[gate.COOKIE]).name == "Android"
    assert store.recognise(phone.http.cookies[gate.COOKIE] + "x") is None
    path.write_text("{abîmé")
    assert devices_module.DeviceStore(path).all() == []


def test_sound_goes_to_the_phone_and_back(env: dict[str, Any], phone: Phone) -> None:
    computer, ids = env["computer"], env["ids"]
    computer.post("/api/player/play", json={"queue_ids": ids, "start_index": 0})
    computer.post("/api/player/seek", json={"position_seconds": 10})
    here = phone.post("/api/remote/listen", {"client": PAGE, "unplayable": []}).json()
    assert (here["engine"]["name"], here["state"], here["output"]["client"]) == ("browser", "playing", PAGE)
    assert here["output"]["device"]["name"] == "Android" and here["output"]["position"] == pytest.approx(10, abs=1)
    assert phone.report("progress", 12.0)

    # A page of the computer does not take the sound by itself.
    assert computer.post("/api/player/browser/claim", json={"client": "page-of-the-pc"}).status_code == 409
    assert computer.post("/api/remote/listen", json={"client": "page-of-the-pc"}).status_code == 403

    assert computer.post("/api/player/next").json()["output"]["client"] == PAGE
    assert phone.report("progress", 5.0)
    back = computer.post("/api/player/output/computer").json()
    assert (back["engine"]["name"], back["state"], back["output"]) == ("null", "playing", None)
    assert back["current_track"]["id"] == ids[1] and back["position_seconds"] == pytest.approx(5, abs=1)
    assert computer.post("/api/player/output/computer").status_code == 200  # already there
    assert computer.get("/api/settings").json()["settings"]["player"]["preferred_engine"] == "auto"  # nothing remembered


@pytest.mark.parametrize("way", ["closed", "silent", "removed", "disabled"])
def test_sound_comes_back_paused_when_the_phone_leaves(
    env: dict[str, Any], phone: Phone, monkeypatch: pytest.MonkeyPatch, way: str
) -> None:
    computer = env["computer"]
    phone.post("/api/remote/listen", {"client": PAGE})
    phone.post("/api/player/play", {"queue_ids": env["ids"], "start_index": 0})
    assert phone.report("progress", 8.0)
    if way == "closed":
        phone.post("/api/player/browser/release", {"client": PAGE})
    elif way == "silent":
        monkeypatch.setattr(browser_engine, "LOST_AFTER_SECONDS", 0.3)
    elif way == "removed":
        computer.delete(f"/api/remote/devices/{computer.get('/api/remote').json()['devices'][0]['id']}")
    else:
        computer.put("/api/remote", json={"enabled": False})
    limit = time.monotonic() + 5
    while (status := computer.get("/api/player/status").json())["engine"]["name"] == "browser":
        assert time.monotonic() < limit
        time.sleep(0.02)
    assert status["state"] == "paused" and status["position_seconds"] == pytest.approx(8, abs=2.5)
    assert computer.post("/api/player/play").json()["state"] == "playing"


def test_a_browser_never_keeps_an_old_start_page(isolated_env: dict[str, Any], tmp_path: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    from backend import main as backend_main

    (tmp_path / "frontend" / "dist").mkdir(parents=True)
    (tmp_path / "frontend" / "dist" / "index.html").write_text("<p>Musicotekor")
    monkeypatch.setattr(backend_main, "_PROJECT_ROOT", tmp_path)
    app = create_app(config_path=isolated_env["config_path"], db_path=isolated_env["db_path"], preferred_engine="null", start_watcher=False)
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        for path in ("/", "/nimporte"):
            assert client.get(path).headers["cache-control"] == "no-cache"

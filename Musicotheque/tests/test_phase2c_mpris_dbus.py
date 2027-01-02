"""MPRIS on a real, private D-Bus daemon: the user's session bus is never contacted."""

from __future__ import annotations

import asyncio
import shutil
import subprocess
import threading
import time
from pathlib import Path
from typing import Any, Callable, Iterator

import pytest
from fastapi.testclient import TestClient

from backend.main import create_app
from tests.conftest import generate_audio_file

pytest.importorskip("dbus_fast")
if shutil.which("dbus-daemon") is None:
    pytest.skip("dbus-daemon absent", allow_module_level=True)

NAME, PATH = "org.mpris.MediaPlayer2.musicotekor", "/org/mpris/MediaPlayer2"


class Remote:
    """A separate MPRIS client (what a desktop applet does), on its own thread and connection."""

    def __init__(self) -> None:
        self.loop = asyncio.new_event_loop()
        self.changes: list[dict[str, Any]] = []
        self.seeked: list[int] = []
        threading.Thread(target=self.loop.run_forever, daemon=True).start()
        self.run(self._connect())

    def run(self, coro: Any) -> Any:
        return asyncio.run_coroutine_threadsafe(coro, self.loop).result(10)

    async def _connect(self) -> None:
        from dbus_fast.aio import MessageBus

        self.bus = await MessageBus().connect()
        proxy = self.bus.get_proxy_object(NAME, PATH, await self.bus.introspect(NAME, PATH))
        self.player = proxy.get_interface("org.mpris.MediaPlayer2.Player")
        props = proxy.get_interface("org.freedesktop.DBus.Properties")
        props.on_properties_changed(lambda _i, ch, _inv: self.changes.append({k: v.value for k, v in ch.items()}))
        self.player.on_seeked(self.seeked.append)

    def call(self, name: str, *args: Any) -> None:
        self.run(getattr(self.player, f"call_{name}")(*args))

    def get(self, name: str) -> Any:
        return self.run(getattr(self.player, f"get_{name}")())

    def set(self, name: str, value: Any) -> None:
        self.run(getattr(self.player, f"set_{name}")(value))


def wait(condition: Callable[[], Any], timeout: float = 5.0) -> None:
    limit = time.monotonic() + timeout
    while not condition():
        assert time.monotonic() < limit
        time.sleep(0.02)


@pytest.fixture
def env(isolated_env: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[dict[str, Any]]:
    daemon = subprocess.Popen(
        ["dbus-daemon", "--session", "--nofork", "--nopidfile", "--print-address=1"],
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
    )
    try:
        monkeypatch.setenv("DBUS_SESSION_BUS_ADDRESS", daemon.stdout.readline().strip())
        monkeypatch.setenv("MUSICOTEKOR_MPRIS", "1")
        for i in (1, 2, 3):
            generate_audio_file(
                isolated_env["music_dir"] / f"n° {i}.mp3", title=f"Été {i}", artist="Zaz", album="Disque",
                duration=12, track=str(i),
            )
        app = create_app(
            config_path=isolated_env["config_path"], db_path=isolated_env["db_path"],
            preferred_engine="null", start_watcher=False, enable_mpris=True,
        )
        with TestClient(app) as client:
            client.post("/api/locations", json={"path": str(isolated_env["music_dir"])})
            app.state.services.library.start_scan(blocking=True)
            ids = [t["id"] for t in client.get("/api/library/tracks?sort_by=title").json()["items"]]
            remote = Remote()
            yield {"client": client, "remote": remote, "ids": ids, "config": app.state.services.config}
            remote.loop.call_soon_threadsafe(remote.bus.disconnect)
    finally:
        daemon.terminate()
        daemon.wait(timeout=5)


def test_application_changes_reach_the_desktop(env: dict[str, Any]) -> None:
    client, remote, ids = env["client"], env["remote"], env["ids"]
    assert remote.get("playback_status") == "Stopped" and remote.get("can_go_next") is False
    client.post("/api/player/play", json={"queue_ids": ids, "start_index": 0, "source": "playlist"})
    wait(lambda: any(c.get("PlaybackStatus") == "Playing" for c in remote.changes))
    meta = {k: v.value for k, v in remote.get("metadata").items()}
    assert (meta["xesam:title"], meta["xesam:artist"], meta["xesam:album"]) == ("Été 1", ["Zaz"], "Disque")
    assert meta["xesam:url"].startswith("file:///") and meta["xesam:url"].endswith("n%C2%B0%201.mp3")
    assert meta["mpris:trackid"].endswith(f"/{ids[0]}") and 11_500_000 < meta["mpris:length"] < 12_500_000
    assert remote.get("can_go_next") is True

    client.post("/api/player/seek", json={"position_seconds": 7})
    wait(lambda: remote.seeked)
    assert abs(remote.seeked[-1] - 7_000_000) < 300_000 and 6_900_000 < remote.get("position") < 9_000_000
    client.post("/api/player/volume", json={"volume": 30})
    client.post("/api/player/shuffle", json={"enabled": True})
    client.post("/api/player/repeat", json={"mode": "one"})
    wait(lambda: {"Volume", "Shuffle", "LoopStatus"} <= {k for c in remote.changes for k in c})
    assert (remote.get("volume"), remote.get("shuffle"), remote.get("loop_status")) == (0.3, True, "Track")
    client.post("/api/player/stop")
    wait(lambda: remote.get("playback_status") == "Stopped")


def test_desktop_commands_drive_the_player(env: dict[str, Any]) -> None:
    client, remote, ids = env["client"], env["remote"], env["ids"]
    status = lambda: client.get("/api/player/status").json()  # noqa: E731
    client.put("/api/player/queue", json={"track_ids": ids})
    wait(lambda: remote.get("can_play"))
    remote.call("play")
    wait(lambda: status()["state"] == "playing")
    remote.call("play")  # Play while playing does nothing
    assert status()["state"] == "playing"
    remote.call("pause")
    remote.call("pause")  # Pause is not a toggle
    assert status()["state"] == "paused"
    remote.call("play_pause")
    assert status()["state"] == "playing"
    remote.call("next")
    assert status()["current_track"]["id"] == ids[1]
    wait(lambda: remote.get("metadata")["mpris:trackid"].value.endswith(f"/{ids[1]}"))
    remote.call("seek", 2_000_000)
    assert 2.0 <= status()["position_seconds"] < 3.5
    track = remote.get("metadata")["mpris:trackid"].value
    remote.call("set_position", track, 5_000_000)
    assert 5.0 <= status()["position_seconds"] < 6.5
    remote.call("set_position", track, 900_000_000)  # outside the track: ignored
    remote.call("set_position", "/org/musicotekor/track/999", 1_000_000)  # other track: ignored
    assert 5.0 <= status()["position_seconds"] < 7.0
    remote.call("seek", -60_000_000)
    assert status()["position_seconds"] < 1.5
    remote.call("previous")
    assert status()["current_track"]["id"] == ids[0]

    remote.set("volume", 0.42)
    remote.set("loop_status", "Playlist")
    remote.set("shuffle", True)
    wait(lambda: (status()["volume"], status()["repeat_mode"], status()["shuffle"]) == (42, "all", True))
    wait(lambda: env["config"].get("player")["shuffle"] is True)
    saved = env["config"].get("player")
    assert (saved["volume"], saved["repeat_mode"]) == (42, "all")
    remote.call("stop")
    assert status()["state"] == "stopped"


# ---- Phase 3G: track list, window, metadata -------------------------------------------------------------------


def track_list(remote: Remote) -> Any:
    async def connect() -> Any:
        proxy = remote.bus.get_proxy_object(NAME, PATH, await remote.bus.introspect(NAME, PATH))
        return proxy.get_interface("org.mpris.MediaPlayer2.TrackList"), proxy.get_interface("org.mpris.MediaPlayer2")

    return remote.run(connect())


def test_track_list_is_the_core_queue(env: dict[str, Any]) -> None:
    client, remote, (a, b, c) = env["client"], env["remote"], env["ids"]
    tracks, root = track_list(remote)
    status = lambda: client.get("/api/player/status").json()  # noqa: E731
    replaced: list[tuple[list[str], str]] = []

    async def listen() -> None:
        tracks.on_track_list_replaced(lambda paths, current: replaced.append((paths, current)))

    remote.run(listen())
    assert remote.run(root.get_has_track_list()) is True and remote.run(tracks.get_can_edit_tracks()) is False
    assert remote.run(tracks.get_tracks()) == []

    client.post("/api/player/play", json={"queue_ids": [a, b, a, c], "start_index": 0})
    paths = remote.run(tracks.get_tracks())
    assert paths == [f"/org/musicotekor/track/{x}" for x in (a, b, f"{a}/1", c)]  # one path per entry
    wait(lambda: replaced and replaced[-1] == (paths, paths[0]))
    meta = remote.run(tracks.call_get_tracks_metadata([paths[2], "/org/musicotekor/track/999", paths[3]]))
    assert [(m["mpris:trackid"].value, m["xesam:title"].value) for m in meta] == [(paths[2], "Été 1"), (paths[3], "Été 3")]

    remote.run(tracks.call_go_to(paths[2]))
    assert (status()["queue_index"], status()["queue_length"]) == (2, 4)
    wait(lambda: remote.get("metadata")["mpris:trackid"].value == paths[2])
    remote.run(tracks.call_go_to("/org/musicotekor/track/999"))  # unknown: ignored
    remote.run(tracks.call_remove_track(paths[0]))  # CanEditTracks is false: ignored
    assert (status()["queue_index"], status()["queue_length"]) == (2, 4)

    client.delete("/api/player/queue/0")  # the second entry of the track becomes its only one
    wait(lambda: replaced[-1] == ([paths[1], paths[0], paths[3]], paths[0]))
    wait(lambda: remote.get("metadata")["mpris:trackid"].value == paths[0])

    client.post("/api/player/shuffle", json={"enabled": True})
    order = remote.run(tracks.get_tracks())
    assert order[0] == paths[0] and sorted(order) == sorted([paths[0], paths[1], paths[3]])
    remote.call("next")  # the announced order is the one that is played
    wait(lambda: remote.get("metadata")["mpris:trackid"].value == order[1])


def test_long_queue_exposes_a_short_list_around_the_current_track(env: dict[str, Any]) -> None:
    client, remote, ids = env["client"], env["remote"], env["ids"]
    tracks, _ = track_list(remote)
    client.post("/api/player/play", json={"queue_ids": ids * 100, "start_index": 150})
    paths = remote.run(tracks.get_tracks())
    assert len(paths) == len(set(paths)) == 51
    assert paths[10] == remote.get("metadata")["mpris:trackid"].value == f"/org/musicotekor/track/{ids[0]}/50"


def test_edited_tags_reach_the_desktop(env: dict[str, Any]) -> None:
    client, remote, ids = env["client"], env["remote"], env["ids"]
    client.post("/api/player/play", json={"queue_ids": ids, "start_index": 0})
    wait(lambda: any("Metadata" in c for c in remote.changes))
    remote.changes.clear()
    assert client.patch(f"/api/library/tracks/{ids[0]}/metadata", json={"title": "Neuf", "confirm_write": True}).status_code == 200
    wait(lambda: any(c["Metadata"]["xesam:title"].value == "Neuf" for c in remote.changes if "Metadata" in c))


def test_raise_reaches_the_window_through_the_single_instance_channel(
    env: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import fcntl
    import socket

    runtime = tmp_path / "run"
    runtime.mkdir()
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(runtime))
    _, root = track_list(env["remote"])
    run = env["remote"].run
    assert run(root.get_can_raise()) is False
    run(root.call_raise())  # no window: nothing happens, nothing breaks
    with socket.socket(socket.AF_UNIX) as window, open(runtime / "musicotekor-desktop.sock.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)  # what DesktopInstanceGuard does
        window.bind(str(runtime / "musicotekor-desktop.sock"))
        window.listen()
        window.settimeout(5)
        with env["client"].websocket_connect("/ws"):  # the window opens its page
            assert run(root.get_can_raise()) is True
            run(root.call_raise())
            assert window.accept()[0].recv(64) == b"activate\n"

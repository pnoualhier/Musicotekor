"""Phase 2C: chaining of tracks by the player (simulated engine: no sound is produced here)."""

from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Callable, Iterator

import pytest

from backend.core.replaygain import GainDecision
from backend.player.audio_player import AudioPlayer
from backend.player.engine_factory import NullAudioEngine
from backend.player.playback_queue import PlaybackQueue


class Rig:
    def __init__(self, tmp: Path, durations: list[float], settings: dict[str, Any] | None = None, **kw: Any) -> None:
        self.settings = settings or {}
        self.played: list[int] = []
        self.sessions: list[dict[str, Any]] = []
        self.states: list[dict[str, Any]] = []
        self.tracks: dict[int, dict[str, Any]] = {}
        for i, d in enumerate(durations, 1):
            path = tmp / f"{i}.mp3"
            path.write_bytes(b"x")
            self.tracks[i] = {"id": i, "file_path": str(path), "duration_seconds": d, "title": str(i)}
        self.engine = NullAudioEngine()
        self.player = AudioPlayer(
            self.engine, lambda i: self.tracks.get(i), lambda _p: True,
            on_state_change=self.states.append, on_track_played=self.played.append,
            on_session_finished=self.sessions.append, settings_provider=lambda: self.settings,
            gain_provider=lambda t: GainDecision("track", -float(t["id"]), True, False, "applied"), **kw,
        )

    def start(self, index: int = 0) -> None:
        self.player.play_track_id(queue_ids=list(self.tracks), start_index=index, source="playlist")

    def wait(self, condition: Callable[[], bool], timeout: float = 6.0) -> None:
        limit = time.monotonic() + timeout
        while not condition():
            assert time.monotonic() < limit, self.player.get_status()
            time.sleep(0.02)

    @property
    def state(self) -> str:
        return self.player.get_status()["state"]


@pytest.fixture
def rig(tmp_path: Path) -> Iterator[Callable[..., Rig]]:
    built: list[Rig] = []

    def build(*args: Any, **kw: Any) -> Rig:
        built.append(Rig(tmp_path, *args, **kw))
        return built[-1]

    yield build
    for r in built:
        r.player.close()


@pytest.mark.parametrize("shuffle", [False, True])
@pytest.mark.parametrize("repeat", ["off", "one", "all"])
def test_peek_next_always_announces_what_next_returns(shuffle: bool, repeat: str) -> None:
    for auto in (True, False):
        queue = PlaybackQueue(shuffle=shuffle, repeat_mode=repeat)
        queue.set_queue([10, 11, 12, 13], start_index=1)
        for step in range(30):
            if step == 9:
                queue.add([14])
            if step == 17:
                queue.remove_at(0)
            before = queue.snapshot()
            expected = queue.peek_next(auto_advance=auto)
            assert queue.snapshot() == before
            assert queue.next(auto_advance=auto) == expected


@pytest.mark.parametrize("settings", [{}, {"crossfade_enabled": True, "crossfade_seconds": 12}, {"gapless": False}])
def test_each_track_counts_once_in_order(rig: Callable[..., Rig], settings: dict[str, Any]) -> None:
    r = rig([2.4, 2.4, 2.4], settings)
    chained: list[bool] = []
    original = r.engine.poll_transition
    r.engine.poll_transition = lambda: chained.append(original()) or chained[-1]  # type: ignore[method-assign]
    started = time.monotonic()
    r.start()
    r.wait(lambda: r.state == "stopped", timeout=12)
    elapsed = time.monotonic() - started
    assert r.played == [1, 2, 3]
    assert [s["track_id"] for s in r.sessions] == [1, 2, 3]
    assert {s["status"] for s in r.sessions} == {"completed"} and {s["source"] for s in r.sessions} == {"playlist"}
    assert sum(chained) == (0 if settings.get("gapless") is False else 2)
    # 12 s requested, limited to a quarter of these short tracks: 0.6 s, twice
    assert elapsed == pytest.approx(6.0 if settings.get("crossfade_enabled") else 7.2, abs=0.7)
    shown = [s["current_track"]["id"] for s in r.states if s["state"] == "playing"]
    assert shown == sorted(shown)


def test_crossfade_length_rules(rig: Callable[..., Rig]) -> None:
    r = rig([300.0, 300.0])
    on = {"crossfade_enabled": True, "crossfade_seconds": 6}

    def fade(a: float | None, b: float | None, settings: dict[str, Any] = on) -> float:
        return r.player._crossfade_for({"duration_seconds": a}, {"duration_seconds": b}, settings)

    assert fade(300, 300) == 6
    assert fade(300, 8) == 2  # short track
    assert fade(300, 1.5) == 0  # jingle
    assert fade(300, None) == 0  # unknown duration
    assert fade(300, 300, {"crossfade_enabled": False, "crossfade_seconds": 6}) == 0
    assert fade(300, 300, {"crossfade_enabled": True, "crossfade_seconds": 99}) == 12


def test_stop_and_manual_changes_never_trigger_the_prepared_track(rig: Callable[..., Rig]) -> None:
    r = rig([1.5, 30.0, 30.0], {"crossfade_enabled": True, "crossfade_seconds": 1})
    r.start()
    r.wait(lambda: r.player._prepared is not None)
    r.player.stop()
    time.sleep(1.8)
    assert r.state == "stopped" and r.played == [1] and r.engine.poll_transition() is False

    r.start()
    r.wait(lambda: r.player._prepared is not None)
    r.player.next()
    assert r.player.get_status()["current_track"]["id"] == 2
    time.sleep(0.8)
    assert r.played == [1, 1, 2] and [s["status"] for s in r.sessions] == ["interrupted", "interrupted"]


def test_queue_edited_after_preparation(rig: Callable[..., Rig]) -> None:
    r = rig([2.0, 30.0, 30.0])
    r.start()
    r.wait(lambda: r.player._prepared is not None and r.player._prepared.track["id"] == 2)
    r.player.queue.remove_at(1)
    r.wait(lambda: len(r.played) == 2)
    assert r.played == [1, 3] and r.player.get_status()["current_track"]["id"] == 3
    # Even when the edit lands just before the transition, the queue wins.
    r.player.queue.add([2])
    r.player.seek(29.0)
    r.wait(lambda: r.player._prepared is not None)
    with r.player._lock:
        r.player.queue.remove_at(2)
        r.player.queue.add([1])
        r.engine.seek(30.0)
        r.engine.get_position()
        r.player._monitor_tick()
    assert r.played == [1, 3, 1]


def test_missing_tracks_are_skipped_and_reported(rig: Callable[..., Rig]) -> None:
    r = rig([1.0, 5.0, 5.0, 5.0])
    Path(r.tracks[2]["file_path"]).unlink()
    r.start()
    del r.tracks[3]
    r.wait(lambda: 4 in r.played)
    status = r.player.get_status()
    assert r.played == [1, 4] and status["queue_index"] == 3 and "2 morceau(x) ignoré(s)" in status["last_error"]


def test_playback_stops_when_nothing_else_is_playable(rig: Callable[..., Rig]) -> None:
    r = rig([1.0, 5.0], repeat_mode="all")
    r.start()
    for t in r.tracks.values():
        Path(t["file_path"]).unlink()
    r.wait(lambda: r.state == "stopped")
    assert "aucun autre morceau lisible" in r.player.get_status()["last_error"] and r.played == [1]


def test_gain_follows_the_track_through_a_transition(rig: Callable[..., Rig]) -> None:
    r = rig([1.0, 30.0])
    r.start()
    assert r.engine.gain_db == -1.0 and r.player.get_status()["normalization"]["gain_db"] == -1.0
    r.wait(lambda: len(r.played) == 2)
    assert r.engine.gain_db == -2.0 and r.player.get_status()["normalization"]["gain_db"] == -2.0


def test_pause_keeps_the_prepared_track_waiting(rig: Callable[..., Rig]) -> None:
    r = rig([1.5, 30.0])
    r.start()
    r.wait(lambda: r.player._prepared is not None)
    r.player.pause()
    time.sleep(1.8)
    assert r.played == [1] and r.state == "paused"
    r.player.pause()
    r.wait(lambda: r.played == [1, 2])


def test_qt_engine_is_refused_without_an_event_loop() -> None:
    pytest.importorskip("PySide6.QtMultimedia")
    # Own process: another test may have left a Qt application behind in this one.
    code = (
        "from backend.player.audio_player import AudioEngineError\n"
        "from backend.player.engine_factory import create_audio_engine\n"
        "try:\n    create_audio_engine('qt')\n"
        "except AudioEngineError as exc:\n    print(ascii(str(exc)))\n"
    )
    root = Path(__file__).resolve().parents[1]
    done = subprocess.run([sys.executable, "-c", code], cwd=root, capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    assert ascii("boucle d'évènements").strip("\"'") in done.stdout

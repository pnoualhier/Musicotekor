"""Real audio: each engine really plays, the sound is recorded from a virtual output and analysed.

Skipped unless MUSICOTEKOR_AUDIO_TESTS=1, because it takes over the default PulseAudio output. Use
``scripts/run_audio_tests.sh``, which starts a private PulseAudio server without any sound card.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import threading
import time
import wave
from pathlib import Path
from typing import Any, Callable, Iterator

import pytest

if os.environ.get("MUSICOTEKOR_AUDIO_TESTS") != "1":
    pytest.skip("tests audio réels : voir scripts/run_audio_tests.sh", allow_module_level=True)

np = pytest.importorskip("numpy")

from backend.core.replaygain import GainDecision
from backend.player.audio_player import AudioEngineError, AudioPlayer
from backend.player.engine_factory import create_audio_engine
from tests.conftest import sha256_of

RATE = 44100
LEVEL = 0.25


class Recorder:
    """Records what comes out of the virtual sound card."""

    def __enter__(self) -> "Recorder":
        self._proc = subprocess.Popen(
            ["parec", "-d", "@DEFAULT_MONITOR@", "--format=s16le", f"--rate={RATE}", "--channels=1", "--latency-msec=20"],
            stdout=subprocess.PIPE,
        )
        self._data = bytearray()
        self._thread = threading.Thread(target=self._pump, daemon=True)
        self._thread.start()
        time.sleep(0.3)
        return self

    def _pump(self) -> None:
        while chunk := self._proc.stdout.read(4096):
            self._data.extend(chunk)

    def __exit__(self, *_: Any) -> None:
        time.sleep(0.4)
        self._proc.terminate()
        self._thread.join(timeout=3)
        raw = bytes(self._data[: len(self._data) // 2 * 2])
        self.samples = np.frombuffer(raw, "<i2") / 32768.0

    def segments(self) -> list[tuple[float, float]]:
        """Audible passages (start, end) in seconds, separated by more than 2 ms of silence."""
        idx = np.nonzero(np.abs(self.samples) > 0.002)[0]
        if not len(idx):
            return []
        cuts = np.nonzero(np.diff(idx) > RATE * 0.002)[0]
        starts = [idx[0], *(idx[c + 1] for c in cuts)]
        ends = [*(idx[c] for c in cuts), idx[-1]]
        return [((a - idx[0]) / RATE, (b - idx[0]) / RATE) for a, b in zip(starts, ends)]

    def tone(self, freq: float, step: float = 0.05) -> Any:
        """Amplitude of one frequency, window by window, from the first audible sample."""
        size = int(RATE * step)
        x = self.samples[np.nonzero(np.abs(self.samples) > 0.002)[0][0]:]
        x = x[: len(x) // size * size].reshape(-1, size)
        ref = np.exp(-2j * np.pi * freq * np.arange(size) / RATE)
        return 2 * np.abs(x @ ref) / size

    def level_db(self) -> float:
        x = self.samples[np.nonzero(np.abs(self.samples) > 0.002)[0][0]:]
        mid = x[int(RATE * 0.4) : int(RATE * 1.0)]
        return float(20 * np.log10(np.sqrt(np.mean(mid**2))))


def tone_file(path: Path, seconds: float, freq: float = 441.0, offset: float = 0.0, level: float = LEVEL) -> Path:
    t = np.arange(int(RATE * seconds)) / RATE + offset
    pcm = (level * np.sin(2 * np.pi * freq * t) * 32767).astype("<i2")
    source = path.with_suffix(".wav")
    with wave.open(str(source), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(np.repeat(pcm[:, None], 2, 1).tobytes())
    if path.suffix != ".wav":
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(source), str(path)], check=True)
        source.unlink()
    return path


@pytest.fixture(params=["vlc", "mpv", "ffplay"])
def rig(request: pytest.FixtureRequest) -> Iterator[Callable[..., Any]]:
    try:
        engine = create_audio_engine(request.param)
    except AudioEngineError as exc:
        pytest.skip(str(exc))
    players: list[AudioPlayer] = []
    originals: dict[Path, str] = {}

    def build(files: list[tuple[Path, float]], settings: dict[str, Any] | None = None, gains: dict[int, float] | None = None) -> Any:
        log: dict[str, Any] = {"played": [], "sessions": []}
        originals.update((p, sha256_of(p)) for p, _ in files if p.exists())
        tracks = {
            i: {"id": i, "file_path": str(p), "duration_seconds": d, "title": p.name} for i, (p, d) in enumerate(files, 1)
        }
        player = AudioPlayer(
            engine, tracks.get, lambda _p: True,
            on_track_played=log["played"].append, on_session_finished=log["sessions"].append,
            settings_provider=lambda: settings or {}, initial_volume=100,
            gain_provider=lambda t: GainDecision("track", (gains or {}).get(t["id"], 0.0), True, False, "applied"),
        )
        players.append(player)
        player.log, player.ids = log, list(tracks)
        return player

    build.engine = request.param
    yield build
    for player in players:
        player.close()
    assert {p: sha256_of(p) for p in originals} == originals, "la lecture a modifié un fichier"


def wait_stopped(player: Any, timeout: float) -> None:
    limit = time.monotonic() + timeout
    while player.get_status()["state"] == "playing":
        assert time.monotonic() < limit, "la lecture ne s'est pas terminée"
        time.sleep(0.05)


@pytest.mark.parametrize("ext", ["wav", "flac", "mp3", "opus"])
def test_gapless_between_two_halves_of_one_sound(rig: Any, tmp_path: Path, ext: str) -> None:
    a = tone_file(tmp_path / f"a.{ext}", 3.0)
    b = tone_file(tmp_path / f"b.{ext}", 3.0, offset=3.0)
    player = rig([(a, 3.0), (b, 3.0)])
    with Recorder() as rec:
        player.play_track_id(queue_ids=player.ids, start_index=0)
        wait_stopped(player, 12)
    seg = rec.segments()
    silence = sum(seg[i + 1][0] - seg[i][1] for i in range(len(seg) - 1))
    total = seg[-1][1]
    print(f"\nMESURE gapless {rig.engine} {ext}: silence {silence * 1000:.0f} ms, durée {total:.3f} s (attendu 6.000) {[(round(float(x), 2), round(float(y), 2)) for x, y in seg]}")
    assert player.log["played"] == [1, 2]
    assert [s["track_id"] for s in player.log["sessions"]] == [1, 2]
    if rig.engine == "ffplay":
        assert silence < 1.5  # no chaining: one process per track
    else:
        # mpv is exact. libVLC 3 itself drops up to 90 ms at the edges of some formats.
        silence_max, drift_max = {"mpv": (0.001, 0.01), "vlc": (0.12, 0.15)}[rig.engine]
        assert silence <= silence_max and abs(total - 6.0) <= drift_max


@pytest.mark.parametrize("ext", ["wav", "flac", "mp3", "ogg", "m4a"])
def test_crossfade_overlaps_without_excess_level(rig: Any, tmp_path: Path, ext: str) -> None:
    if rig.engine != "vlc":
        pytest.skip("fondu non pris en charge par ce moteur")
    a, b = tone_file(tmp_path / f"a.{ext}", 8.0, 441.0), tone_file(tmp_path / f"b.{ext}", 8.0, 1323.0)
    player = rig([(a, 8.0), (b, 8.0)], {"crossfade_enabled": True, "crossfade_seconds": 2.0})
    with Recorder() as rec:
        player.play_track_id(queue_ids=player.ids, start_index=0)
        wait_stopped(player, 20)
    first, second = rec.tone(441.0), rec.tone(1323.0)
    both = np.nonzero((first > 0.01) & (second > 0.01))[0]
    print(f"\nMESURE fondu vlc {ext}: recouvrement {len(both) * 0.05:.2f} s, somme max {(first + second).max():.3f} (piste seule {LEVEL})")
    assert 1.4 < len(both) * 0.05 < 2.3
    assert (first + second).max() < LEVEL * 1.1
    after = second[both[0] + int(2.3 / 0.05) :]
    assert len(after) and first[both[0] + int(2.3 / 0.05) :].max() < 0.003, "l'ancien morceau reste audible après le fondu"
    # 2 x 8 s, minus the overlap and the end libVLC cannot fade.
    assert rec.segments()[-1][1] == pytest.approx(14.0 - (2.2 if ext == "ogg" else 1.4), abs=0.3)
    assert player.log["played"] == [1, 2]
    assert [s["status"] for s in player.log["sessions"]] == ["completed", "completed"]


def test_very_short_track_is_chained_instead_of_being_cut(rig: Any, tmp_path: Path) -> None:
    if rig.engine != "vlc":
        pytest.skip("fondu non pris en charge par ce moteur")
    a, b = tone_file(tmp_path / "a.ogg", 3.0, 441.0), tone_file(tmp_path / "b.ogg", 3.0, 1323.0)
    player = rig([(a, 3.0), (b, 3.0)], {"crossfade_enabled": True, "crossfade_seconds": 2.0})
    with Recorder() as rec:
        player.play_track_id(queue_ids=player.ids, start_index=0)
        wait_stopped(player, 12)
    first, second = rec.tone(441.0), rec.tone(1323.0)
    assert np.count_nonzero(first > LEVEL * 0.8) * 0.05 > 2.7
    assert np.count_nonzero(second > LEVEL * 0.8) * 0.05 > 2.7
    assert player.log["played"] == [1, 2]


def test_stop_and_pause_during_a_crossfade(rig: Any, tmp_path: Path) -> None:
    if rig.engine != "vlc":
        pytest.skip("fondu non pris en charge par ce moteur")
    files = [(tone_file(tmp_path / f"{n}.wav", 8.0, f), 8.0) for n, f in (("a", 441.0), ("b", 1323.0))]
    player = rig(files, {"crossfade_enabled": True, "crossfade_seconds": 2.0})
    player.play_track_id(queue_ids=player.ids, start_index=0)
    time.sleep(5.8)
    player.pause()
    time.sleep(0.3)
    with Recorder() as silent:
        time.sleep(0.5)
    assert silent.segments() == []
    with Recorder() as resumed:
        player.pause()
        time.sleep(1.0)
        player.stop()
        time.sleep(0.5)
    assert resumed.tone(441.0).max() < 0.01 < resumed.tone(1323.0).max()  # the old track does not come back
    assert resumed.segments()[-1][1] < 1.3


def test_replaygain_and_volume_change_the_real_level(rig: Any, tmp_path: Path) -> None:
    f = tone_file(tmp_path / "a.wav", 3.0)
    player = rig([(f, 3.0)] * 3, gains={2: -6.0, 3: 6.0})
    levels = []
    for track_id in (1, 2, 3):
        with Recorder() as rec:
            player.play_track_id(track_id)
            time.sleep(1.6)
            player.stop()
        levels.append(rec.level_db())
    print(f"\nMESURE gain {rig.engine}: -6 dB -> {levels[1] - levels[0]:.2f}, +6 dB -> {levels[2] - levels[0]:.2f}")
    assert levels[1] - levels[0] == pytest.approx(-6.0, abs=0.5)
    assert levels[2] - levels[0] == pytest.approx(6.0, abs=0.5)
    player.set_volume(50)
    with Recorder() as rec:
        player.play_track_id(1)
        time.sleep(1.6)
        player.stop()
    assert rec.level_db() < levels[0] - 3


def test_controls_and_broken_files(rig: Any, tmp_path: Path) -> None:
    a, c = tone_file(tmp_path / "a.wav", 3.0), tone_file(tmp_path / "c.wav", 2.0, 1323.0)
    broken = tmp_path / "b.mp3"
    broken.write_bytes(b"pas de l'audio " * 200)
    gone = tmp_path / "absent.wav"
    player = rig([(a, 3.0), (broken, 3.0), (gone, 3.0), (c, 2.0)])
    player.play_track_id(queue_ids=player.ids, start_index=0)
    time.sleep(0.8)
    player.pause()
    at = player.get_status()["position_seconds"]
    time.sleep(0.5)
    assert player.get_status()["position_seconds"] == pytest.approx(at, abs=0.1) and 0.2 < at < 1.5
    player.pause()
    player.seek(2.0)
    time.sleep(0.5)
    assert player.get_status()["position_seconds"] > 1.9
    with Recorder() as rec:
        wait_stopped(player, 20)
    assert rec.tone(1323.0).max() > 0.1  # playback went on past the broken and missing files
    assert player.log["played"][0] == 1 and player.log["played"][-1] == 4 and 3 not in player.log["played"]


def test_wrong_duration_neither_cuts_nor_blocks(rig: Any, tmp_path: Path) -> None:
    a, b = tone_file(tmp_path / "a.wav", 3.0), tone_file(tmp_path / "b.wav", 2.0, 1323.0)
    player = rig([(a, 9.0), (b, 0.5)], {"crossfade_enabled": True, "crossfade_seconds": 4.0})
    with Recorder() as rec:
        player.play_track_id(queue_ids=player.ids, start_index=0)
        wait_stopped(player, 12)
    assert (rec.tone(441.0) > 0.1).sum() * 0.05 == pytest.approx(3.0, abs=0.25)
    assert (rec.tone(1323.0) > 0.1).sum() * 0.05 == pytest.approx(2.0, abs=0.25)


def test_next_track_starts_at_full_level_when_the_duration_is_not_trusted(rig: Any, tmp_path: Path) -> None:
    """Tags announcing 14 s for 6 s of sound: no crossfade is possible, and no lone fade-in replaces it."""
    if rig.engine != "vlc":
        pytest.skip("fondu non pris en charge par ce moteur")
    a, b = tone_file(tmp_path / "a.wav", 6.0, 441.0), tone_file(tmp_path / "b.wav", 8.0, 1323.0)
    player = rig([(a, 14.0), (b, 8.0)], {"crossfade_enabled": True, "crossfade_seconds": 3.0})
    with Recorder() as rec:
        player.play_track_id(queue_ids=player.ids, start_index=0)
        wait_stopped(player, 20)
    first, second = rec.tone(441.0), rec.tone(1323.0)
    start = np.nonzero(second > 0.01)[0][0]
    print(f"\nMESURE durée non fiable: niveau du morceau suivant après 0,2 s {second[start + 4]:.3f} (attendu {LEVEL})")
    assert np.count_nonzero(first > LEVEL * 0.8) * 0.05 > 5.7
    assert second[start + 2 : start + 20].min() > LEVEL * 0.8
    assert player.log["played"] == [1, 2]

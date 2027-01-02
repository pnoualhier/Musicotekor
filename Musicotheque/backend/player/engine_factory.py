"""Audio engine evaluation, probing, and factory for Debian Linux."""

from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import tempfile
import threading
import time
from dataclasses import replace
from pathlib import Path
from typing import Any

from ..utils.logger import get_logger
from .equalizer import Bands, compensation_db, ffplay_filter, mpv_filter
from .audio_player import AudioEngine, AudioEngineError, EngineInfo, NextTrack, PlaybackState
from .browser_engine import BrowserAudioEngine, browser_engine_details

logger = get_logger("player.engine_factory")


QT_NEEDS_EVENT_LOOP = (
    "Qt Multimedia exige une boucle d'évènements Qt, absente du serveur de Musicotekor. Choisissez VLC ou mpv."
)


class NullAudioEngine(AudioEngine):
    """Non-audio timer backend used only when no audio engine/device exists (or in CI tests)."""

    def __init__(self, reason: str = "Aucun moteur audio matériel détecté") -> None:
        self._info = EngineInfo(
            name="null",
            display_name="Moteur virtuel (sans sortie audio)",
            available=True,
            is_hardware_output=False,
            supports_seek=True,
            supports_live_pause=True,
            notes=reason,
            supports_gapless=True,
            supports_crossfade=True,
            gain_support="full",
            supports_equalizer=True,
        )
        self.equalizer: Bands | None = None
        self._next: NextTrack | None = None
        self._transitioned = False
        self.gain_db = 0.0
        self._file_path: str | None = None
        self._duration: float = 0.0
        self._position: float = 0.0
        self._volume: int = 80
        self._state: PlaybackState = PlaybackState.STOPPED
        self._started_monotonic: float = 0.0
        self._ended: bool = False
        self._lock = threading.RLock()

    @property
    def info(self) -> EngineInfo:
        return self._info

    def _sync_pos(self) -> None:
        if self._state == PlaybackState.PLAYING:
            elapsed = time.monotonic() - self._started_monotonic
            self._position = max(0.0, self._position + elapsed)
            self._started_monotonic = time.monotonic()
            following = self._next
            if following and self._duration > 0 and self._position >= self._duration - following.crossfade_seconds:
                self._position -= self._duration - following.crossfade_seconds
                self._file_path = following.file_path
                self._duration = float(following.duration_hint or 0.0)
                self.gain_db = following.gain_db
                self._next = None
                self._transitioned = True
                return
            if self._duration > 0 and self._position >= self._duration:
                self._position = self._duration
                self._state = PlaybackState.STOPPED
                self._ended = True

    def load(self, file_path: str, *, duration_hint: float | None = None, gain_db: float = 0.0) -> None:
        if not os.path.isfile(file_path):
            raise AudioEngineError(f"Fichier introuvable : {file_path}")
        with self._lock:
            self._file_path = file_path
            self._duration = float(duration_hint) if duration_hint and duration_hint > 0 else 0.0
            self._position = 0.0
            self._state = PlaybackState.STOPPED
            self._ended = False
            self.gain_db = gain_db
            self.cancel_next()

    def set_gain(self, gain_db: float) -> None:
        with self._lock:
            self.gain_db = gain_db

    def set_equalizer(self, bands: Bands | None) -> None:
        with self._lock:
            self.equalizer = bands

    def prepare_next(self, track: NextTrack) -> bool:
        with self._lock:
            self._next = track
            return True

    def cancel_next(self) -> None:
        with self._lock:
            self._next = None
            self._transitioned = False

    def poll_transition(self) -> bool:
        with self._lock:
            self._sync_pos()
            done, self._transitioned = self._transitioned, False
            return done

    def play(self) -> None:
        with self._lock:
            if not self._file_path:
                raise AudioEngineError("Aucun fichier chargé.")
            self._ended = False
            self._started_monotonic = time.monotonic()
            self._state = PlaybackState.PLAYING

    def pause(self) -> None:
        with self._lock:
            self._sync_pos()
            if self._state == PlaybackState.PLAYING:
                self._state = PlaybackState.PAUSED

    def stop(self) -> None:
        with self._lock:
            self._state = PlaybackState.STOPPED
            self._position = 0.0
            self._ended = False
            self.cancel_next()

    def seek(self, position_seconds: float) -> float:
        with self._lock:
            self._sync_pos()
            target = max(0.0, float(position_seconds))
            if self._duration > 0:
                target = min(target, self._duration)
            self._position = target
            self._started_monotonic = time.monotonic()
            self._ended = False
            return self._position

    def get_position(self) -> float:
        with self._lock:
            self._sync_pos()
            return self._position

    def get_duration(self) -> float:
        with self._lock:
            return self._duration

    def set_volume(self, volume: int) -> int:
        with self._lock:
            self._volume = max(0, min(int(volume), 100))
            return self._volume

    def get_volume(self) -> int:
        with self._lock:
            return self._volume

    def get_state(self) -> PlaybackState:
        with self._lock:
            self._sync_pos()
            return self._state

    def has_ended(self) -> bool:
        with self._lock:
            self._sync_pos()
            return self._ended

    def close(self) -> None:
        self.stop()


class FfplayAudioEngine(AudioEngine):
    """Zero-extra-Python-dep audio engine using Debian's ffplay binary."""

    def __init__(self) -> None:
        self._binary = shutil.which("ffplay")
        if not self._binary:
            raise AudioEngineError("ffplay n'est pas installé.")
        self._info = EngineInfo(
            name="ffplay",
            display_name="FFplay (FFmpeg)",
            available=True,
            is_hardware_output=True,
            supports_seek=True,
            supports_live_pause=False,
            notes="Moteur léger basé sur FFmpeg; pause/seek relancent le flux à la position exacte.",
            gain_support="full",
            supports_equalizer=True,
        )
        self._gain_db = 0.0
        self._equalizer: Bands | None = None
        self._lock = threading.RLock()
        self._proc: subprocess.Popen[bytes] | None = None
        self._file_path: str | None = None
        self._duration: float = 0.0
        self._offset: float = 0.0
        self._started_at: float = 0.0
        self._volume: int = 80
        self._state: PlaybackState = PlaybackState.STOPPED
        self._ended: bool = False

    @property
    def info(self) -> EngineInfo:
        return self._info

    def _terminate_proc(self) -> None:
        if self._proc is not None:
            try:
                if self._proc.poll() is None:
                    self._proc.terminate()
                    try:
                        self._proc.wait(timeout=1.5)
                    except subprocess.TimeoutExpired:
                        self._proc.kill()
                        self._proc.wait(timeout=1.0)
            except OSError:
                pass
            finally:
                self._proc = None

    def _spawn(self, start_pos: float) -> None:
        if not self._file_path:
            raise AudioEngineError("Aucun fichier chargé.")
        cmd = [
            self._binary,
            "-nodisp",
            "-autoexit",
            "-vn",
            "-loglevel",
            "error",
            "-volume",
            str(self._volume),
        ]
        filters = [f"volume={self._gain_db:.2f}dB"] if self._gain_db else []
        if self._equalizer:
            filters.append(ffplay_filter(self._equalizer))
        if filters:
            cmd.extend(["-af", ",".join(filters)])
        if start_pos > 0:
            cmd.extend(["-ss", f"{start_pos:.3f}"])
        cmd.append(self._file_path)

        try:
            self._proc = subprocess.Popen(
                cmd,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
            )
        except OSError as exc:
            raise AudioEngineError(f"Impossible de démarrer ffplay : {exc}") from exc

        # Give ffplay a brief moment to detect immediate open/decode errors.
        time.sleep(0.05)
        if self._proc.poll() is not None and self._proc.returncode != 0:
            err_bytes = self._proc.stderr.read() if self._proc.stderr else b""
            err_msg = err_bytes.decode("utf-8", errors="replace").strip()
            self._proc = None
            raise AudioEngineError(f"Erreur lecture ffplay : {err_msg or 'code non nul'}")

        self._offset = start_pos
        self._started_at = time.monotonic()
        self._state = PlaybackState.PLAYING
        self._ended = False

    def load(self, file_path: str, *, duration_hint: float | None = None, gain_db: float = 0.0) -> None:
        with self._lock:
            self._terminate_proc()
            if not os.path.isfile(file_path):
                raise AudioEngineError(f"Fichier introuvable : {file_path}")
            self._file_path = file_path
            self._duration = float(duration_hint) if duration_hint and duration_hint > 0 else 0.0
            self._offset = 0.0
            self._state = PlaybackState.STOPPED
            self._ended = False
            self._gain_db = gain_db

    def set_gain(self, gain_db: float) -> None:
        with self._lock:
            if gain_db != self._gain_db:
                self._gain_db = gain_db
                if self._state == PlaybackState.PLAYING:
                    self.seek(self.get_position())

    def set_equalizer(self, bands: Bands | None) -> None:
        with self._lock:
            if bands != self._equalizer:
                self._equalizer = bands
                if self._state == PlaybackState.PLAYING:
                    self.seek(self.get_position())

    def play(self) -> None:
        with self._lock:
            if not self._file_path:
                raise AudioEngineError("Aucun fichier chargé.")
            if self._state == PlaybackState.PLAYING and self._proc and self._proc.poll() is None:
                return
            self._terminate_proc()
            self._spawn(self._offset)

    def pause(self) -> None:
        with self._lock:
            if self._state == PlaybackState.PLAYING:
                self._offset = self.get_position()
                self._terminate_proc()
                self._state = PlaybackState.PAUSED

    def stop(self) -> None:
        with self._lock:
            self._terminate_proc()
            self._offset = 0.0
            self._state = PlaybackState.STOPPED
            self._ended = False

    def seek(self, position_seconds: float) -> float:
        with self._lock:
            target = max(0.0, float(position_seconds))
            if self._duration > 0:
                target = min(target, self._duration)
            was_playing = self._state == PlaybackState.PLAYING
            self._terminate_proc()
            self._offset = target
            self._ended = False
            if was_playing and self._file_path:
                self._spawn(target)
            return target

    def get_position(self) -> float:
        with self._lock:
            if self._state == PlaybackState.PLAYING and self._proc is not None:
                if self._proc.poll() is not None:
                    if self._proc.returncode == 0:
                        self._ended = True
                        self._state = PlaybackState.STOPPED
                        return self._duration if self._duration > 0 else self._offset
                    return self._offset
                elapsed = time.monotonic() - self._started_at
                pos = self._offset + elapsed
                return min(pos, self._duration) if self._duration > 0 else pos
            return self._offset

    def get_duration(self) -> float:
        with self._lock:
            return self._duration

    def set_volume(self, volume: int) -> int:
        with self._lock:
            clamped = max(0, min(int(volume), 100))
            if clamped != self._volume:
                self._volume = clamped
                if self._state == PlaybackState.PLAYING and self._file_path:
                    pos = self.get_position()
                    self._terminate_proc()
                    self._spawn(pos)
            return self._volume

    def get_volume(self) -> int:
        with self._lock:
            return self._volume

    def get_state(self) -> PlaybackState:
        with self._lock:
            if self._state == PlaybackState.PLAYING and self._proc is not None and self._proc.poll() is not None:
                if self._proc.returncode == 0:
                    self._ended = True
                    self._state = PlaybackState.STOPPED
                else:
                    self._state = PlaybackState.ERROR
            return self._state

    def has_ended(self) -> bool:
        with self._lock:
            self.get_state()
            return self._ended

    def close(self) -> None:
        self.stop()


class MpvAudioEngine(AudioEngine):
    """MPV headless engine controlled via JSON IPC Unix domain socket."""

    def __init__(self) -> None:
        self._binary = shutil.which("mpv")
        if not self._binary:
            raise AudioEngineError("mpv n'est pas installé.")
        self._info = EngineInfo(
            name="mpv",
            display_name="MPV (IPC JSON)",
            available=True,
            is_hardware_output=True,
            supports_seek=True,
            supports_live_pause=True,
            notes="Enchaînement sans blanc exact (même format audio). Fondu enchaîné non pris en charge.",
            supports_gapless=True,
            gain_support="full",
            supports_equalizer=True,
        )
        self._equalizer: Bands | None = None
        self._lock = threading.RLock()
        self._tmpdir = tempfile.mkdtemp(prefix="musicotheque-mpv-")
        self._socket_path = os.path.join(self._tmpdir, "mpv.sock")
        self._proc: subprocess.Popen[bytes] | None = None
        self._file_path: str | None = None
        self._duration: float = 0.0
        self._volume: int = 80
        self._state: PlaybackState = PlaybackState.STOPPED
        self._ended: bool = False
        self._next: NextTrack | None = None
        self._request_id = 0
        self._played_at = 0.0

    @property
    def info(self) -> EngineInfo:
        return self._info

    def _ipc_command(self, command: list[Any] | dict[str, Any]) -> dict[str, Any] | None:
        if not os.path.exists(self._socket_path):
            return None
        self._request_id += 1
        request = {"command": command, "request_id": self._request_id}
        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
                sock.settimeout(1.0)
                sock.connect(self._socket_path)
                sock.sendall((json.dumps(request) + "\n").encode("utf-8"))
                # mpv also sends its events on this socket: wait for our own answer.
                with sock.makefile("rb") as stream:
                    for line in stream:
                        reply = json.loads(line.decode("utf-8", errors="replace"))
                        if reply.get("request_id") == self._request_id and "error" in reply:
                            return reply
        except (OSError, json.JSONDecodeError):
            return None
        return None

    def _get(self, name: str) -> Any:
        res = self._ipc_command(["get_property", name])
        return res.get("data") if res and res.get("error") == "success" else None

    def _ensure_process(self) -> None:
        if self._proc is not None and self._proc.poll() is None:
            return
        if os.path.exists(self._socket_path):
            try:
                os.unlink(self._socket_path)
            except OSError:
                pass
        cmd = [
            self._binary,
            "--no-video",
            "--idle=yes",
            "--really-quiet",
            "--gapless-audio=weak",
            # At the end of the last file mpv becomes idle once the sound has really been played out.
            "--keep-open=no",
            f"--volume={self._volume}",
            f"--input-ipc-server={self._socket_path}",
        ]
        if self._equalizer:
            cmd.append(f"--af={mpv_filter(self._equalizer)}")
        self._proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(75):
            if os.path.exists(self._socket_path):
                return
            time.sleep(0.04)
        raise AudioEngineError("mpv ne répond pas.")

    def _loadfile(self, path: str, flags: str, gain_db: float) -> bool:
        res = self._ipc_command(
            {"name": "loadfile", "url": path, "flags": flags, "options": f"volume-gain={gain_db:.2f}"}
        )
        return bool(res and res.get("error") == "success")

    def load(self, file_path: str, *, duration_hint: float | None = None, gain_db: float = 0.0) -> None:
        with self._lock:
            if not os.path.isfile(file_path):
                raise AudioEngineError(f"Fichier introuvable : {file_path}")
            self._ensure_process()
            self._file_path = file_path
            self._duration = float(duration_hint) if duration_hint and duration_hint > 0 else 0.0
            self._ended = False
            self._next = None
            self._ipc_command(["set_property", "pause", True])
            if not self._loadfile(file_path, "replace", gain_db):
                raise AudioEngineError("mpv a refusé la lecture du fichier.")
            self._state = PlaybackState.STOPPED

    def set_gain(self, gain_db: float) -> None:
        with self._lock:
            self._ipc_command(["set_property", "volume-gain", gain_db])

    def set_equalizer(self, bands: Bands | None) -> None:
        with self._lock:
            self._equalizer = bands
            self._ipc_command(["af", "set", mpv_filter(bands) if bands else ""])

    def prepare_next(self, track: NextTrack) -> bool:
        with self._lock:
            self.cancel_next()
            if self._loadfile(track.file_path, "append", track.gain_db):
                self._next = track
            return self._next is not None

    def cancel_next(self) -> None:
        with self._lock:
            if self._next is not None:
                self._next = None
                self._ipc_command(["playlist-clear"])  # keeps the file being played

    def poll_transition(self) -> bool:
        with self._lock:
            if self._next is None or self._get("playlist-playing-pos") != 1:
                return False
            self._file_path = self._next.file_path
            self._duration = float(self._next.duration_hint or 0.0)
            self._next = None
            self._played_at = time.monotonic()
            self._ipc_command(["playlist-remove", 0])
            return True

    def play(self) -> None:
        with self._lock:
            if not self._file_path:
                raise AudioEngineError("Aucun fichier chargé.")
            self._ensure_process()
            self._ipc_command(["set_property", "pause", False])
            self._state = PlaybackState.PLAYING
            self._ended = False
            self._played_at = time.monotonic()

    def pause(self) -> None:
        with self._lock:
            self._ipc_command(["set_property", "pause", True])
            if self._state == PlaybackState.PLAYING:
                self._state = PlaybackState.PAUSED

    def stop(self) -> None:
        with self._lock:
            self._next = None
            self._ipc_command(["stop"])
            self._state = PlaybackState.STOPPED
            self._ended = False

    def seek(self, position_seconds: float) -> float:
        with self._lock:
            target = max(0.0, float(position_seconds))
            if self._duration > 0:
                target = min(target, self._duration)
            self._ipc_command(["seek", target, "absolute"])
            self._ended = False
            return target

    def get_position(self) -> float:
        with self._lock:
            value = self._get("time-pos")
            return max(0.0, float(value)) if value is not None else 0.0

    def get_duration(self) -> float:
        with self._lock:
            value = self._get("duration")
            if value is not None:
                self._duration = float(value)
            return self._duration

    def set_volume(self, volume: int) -> int:
        with self._lock:
            self._volume = max(0, min(int(volume), 100))
            self._ipc_command(["set_property", "volume", self._volume])
            return self._volume

    def get_volume(self) -> int:
        with self._lock:
            return self._volume

    def get_state(self) -> PlaybackState:
        with self._lock:
            return self._state

    def has_ended(self) -> bool:
        with self._lock:
            if self._state != PlaybackState.PLAYING:
                return self._ended
            # Idle: end reached, or unreadable file. Not looked at while a file is still being opened.
            if time.monotonic() - self._played_at > 0.5 and (
                self._proc is None or self._proc.poll() is not None or self._get("idle-active") is True
            ):
                self._ended = True
                self._state = PlaybackState.STOPPED
            return self._ended

    def close(self) -> None:
        with self._lock:
            if self._proc is not None:
                self._ipc_command(["quit"])
                try:
                    self._proc.wait(timeout=1.5)
                except subprocess.TimeoutExpired:
                    self._proc.kill()
                self._proc = None
            shutil.rmtree(self._tmpdir, ignore_errors=True)


class VlcAudioEngine(AudioEngine):
    """libVLC backend via python-vlc (recommended primary Debian audio engine).

    One libVLC instance; one ``media_player`` deck per track. The next deck is started when the
    current one ends, or earlier for a crossfade, so two decks overlap only during a transition.
    A deck is never reused: libVLC 3 then ignores the volume set before playback (measured).
    It offers no sample-exact chaining: see docs/PHASE_2C_GAPLESS_CROSSFADE_MPRIS.md.
    """

    # Measured delay between play() and the start of libVLC's clock (1 to 15 ms, stable per format).
    START_LATENCY_SECONDS = 0.015
    WARM_UP_BYTES = 1024 * 1024
    # libVLC ignores volume changes at the end of a track (already decoded), so a crossfade must be
    # over before that. Measured: under 1.4 s for WAV, FLAC, MP3, Opus, M4A, AAC and WMA, about 2 s
    # for Ogg Vorbis. Too short, the old track stays audible under the new one.
    DEAF_TAIL_SECONDS = 1.4
    DEAF_TAIL_VORBIS_SECONDS = 2.2
    MAX_LEAD_SHARE = 0.6  # fade and lost end never take more than this share of a track
    FADE_STEP_SECONDS = 0.03
    EQUALIZER_LOSS_DB = 12.0
    # Beyond this disagreement between libVLC and the tags, a duration is not trusted.
    DURATION_TOLERANCE_SECONDS = 0.5

    def __init__(self) -> None:
        try:
            import vlc  # type: ignore[import-not-found]
        except Exception as exc:
            raise AudioEngineError(f"python-vlc/libvlc indisponible : {exc}") from exc

        self._vlc = vlc
        self._instance = vlc.Instance("--no-video", "--quiet")
        if self._instance is None:
            raise AudioEngineError("Impossible d'initialiser libVLC.")
        self._player = self._instance.media_player_new()
        self._spare: Any = None  # next deck before a transition, previous one during it
        self._info = EngineInfo(
            name="vlc",
            display_name="VLC (libVLC / python-vlc)",
            available=True,
            is_hardware_output=True,
            supports_seek=True,
            supports_live_pause=True,
            notes="Moteur recommandé sous Debian : prise en charge native MP3/FLAC/OGG/OGA/WAV/M4A/AAC/OPUS/WMA.",
            supports_gapless=True,
            supports_crossfade=True,
            gain_support="full",
            supports_equalizer=True,
        )
        self._equalizer: Any = None  # libVLC equalizer, given to every deck
        self._path = ""  # file of the current deck
        self._duration: float = 0.0
        self._hint: float = 0.0
        self._volume: int = 80
        self._gain_db: float = 0.0
        self._lock = threading.RLock()
        self._next: NextTrack | None = None
        self._job: object | None = None  # identity of the running transition; None cancels it
        self._fading = False  # the spare deck is playing the end of the previous track
        self._transitioned = False

    @property
    def info(self) -> EngineInfo:
        return self._info

    def _set_deck_volume(self, deck: Any, gain_db: float, amplitude: float = 1.0) -> None:
        """libVLC's scale is cubic: 60*log10(v/100) dB. Gain and fade are added to the user's volume."""
        level = self._volume * 10 ** (gain_db / 60.0) * max(0.0, amplitude) ** (1 / 3)
        deck.audio_set_volume(max(0, min(200, round(level))))

    def _settle(self) -> None:
        """End a running crossfade at once: only the current deck remains, at its normal level."""
        if self._fading:
            self._fading = False
            self._job = None
            if self._spare is not None:
                self._spare.audio_set_volume(0)  # the last fade step is not exactly silent
            self._discard_spare()
            self._set_deck_volume(self._player, self._gain_db)

    def _discard_spare(self) -> None:
        deck, self._spare = self._spare, None
        if deck is not None:
            deck.stop()
            deck.release()

    def _new_deck(self, file_path: str, gain_db: float, amplitude: float = 1.0) -> Any:
        deck = self._instance.media_player_new()
        media = self._instance.media_new(file_path)
        deck.set_media(media)
        media.release()
        if self._equalizer is not None:
            deck.set_equalizer(self._equalizer)
        self._set_deck_volume(deck, gain_db, amplitude)
        return deck

    def load(self, file_path: str, *, duration_hint: float | None = None, gain_db: float = 0.0) -> None:
        with self._lock:
            if not os.path.isfile(file_path):
                raise AudioEngineError(f"Fichier introuvable : {file_path}")
            self._settle()
            self.cancel_next()
            self._player.stop()
            self._player.release()
            self._player = self._new_deck(file_path, gain_db)
            self._path = file_path
            self._gain_db = gain_db
            self._duration = self._hint = float(duration_hint) if duration_hint and duration_hint > 0 else 0.0

    def set_gain(self, gain_db: float) -> None:
        with self._lock:
            self._gain_db = gain_db
            if not self._fading:
                self._set_deck_volume(self._player, gain_db)

    def set_equalizer(self, bands: Bands | None) -> None:
        with self._lock:
            equalizer = None
            if bands:
                equalizer = self._vlc.AudioEqualizer()
                # libVLC lowers the sound by 12 dB as soon as its equalizer is on (measured).
                equalizer.set_preamp(self.EQUALIZER_LOSS_DB + compensation_db(bands))
                for index, gain in enumerate(bands):
                    equalizer.set_amp_at_index(gain, index)
            previous, self._equalizer = self._equalizer, equalizer
            for deck in (self._player, self._spare):
                if deck is not None:
                    deck.set_equalizer(equalizer)
            if previous is not None:
                previous.release()

    def prepare_next(self, track: NextTrack) -> bool:
        with self._lock:
            self._settle()
            self.cancel_next()
            self._spare = self._new_deck(track.file_path, track.gain_db, 0.0 if track.crossfade_seconds else 1.0)
            self._next = track
            job = self._job = object()
            threading.Thread(target=self._chain, args=(job, track), name="musicotekor-vlc-chain", daemon=True).start()
            return True

    def cancel_next(self) -> None:
        with self._lock:
            self._transitioned = False
            if self._next is not None:
                self._next = None
                self._job = None
                self._discard_spare()

    def poll_transition(self) -> bool:
        with self._lock:
            done, self._transitioned = self._transitioned, False
            return done

    def _chain(self, job: object, track: NextTrack) -> None:
        """Wait for the right moment, start the prepared deck, then fade the old one out."""
        try:
            with open(track.file_path, "rb") as fh:  # a sleeping disk must not delay the transition
                fh.read(self.WARM_UP_BYTES)
        except OSError:
            pass
        state = self._vlc.State
        last_ms, seen_at = -1, time.monotonic()
        while True:
            with self._lock:
                if self._job is not job:
                    return
                now = time.monotonic()
                current = self._player.get_state()
                ms = self._player.get_time()
                if ms != last_ms or current != state.Playing:
                    last_ms, seen_at = ms, now  # libVLC refreshes its clock only a few times per second
                length = self._player.get_length() / 1000.0
                trusted = length > 0 and (not self._hint or abs(length - self._hint) <= self.DURATION_TOLERANCE_SECONDS)
                if trusted and self._hint:
                    length = min(length, self._hint)  # libVLC counts the padding of MP3 files
                remaining = length - (ms / 1000.0 + now - seen_at) if trusted and ms >= 0 else 1.0
                lead = self.START_LATENCY_SECONDS
                if track.crossfade_seconds:
                    lead = track.crossfade_seconds + self._deaf_tail()
                    # Too short to lose its end, or already over (duration not trusted): a fade would
                    # only bring the next track up from silence.
                    if current == state.Ended or (trusted and lead > length * self.MAX_LEAD_SHARE):
                        track = self._next = replace(track, crossfade_seconds=0.0)
                        self._set_deck_volume(self._spare, track.gain_db)
                        lead = self.START_LATENCY_SECONDS
                if current == state.Ended or (trusted and current == state.Playing and remaining <= lead):
                    if not self._start_spare(track):
                        return
                    break
                if current in (state.Error, state.Stopped):
                    self.cancel_next()
                    return
            time.sleep(0.05 if remaining - lead > 1.5 else 0.004)
        self._fade(job, track)

    def _deaf_tail(self) -> float:
        vorbis = self._path.lower().endswith((".ogg", ".oga"))
        return self.DEAF_TAIL_VORBIS_SECONDS if vorbis else self.DEAF_TAIL_SECONDS

    def _start_spare(self, track: NextTrack) -> bool:
        self._next = None
        if self._spare.play() == -1:
            self._job = None  # refused: the end of the current track is reported as usual
            self._discard_spare()
            return False
        self._player, self._spare = self._spare, self._player
        self._path = track.file_path
        self._duration = self._hint = float(track.duration_hint or 0.0)
        self._old_gain_db, self._gain_db = self._gain_db, track.gain_db
        self._fading = True
        self._transitioned = True
        return True

    def _fade(self, job: object, track: NextTrack) -> None:
        """Linear amplitudes whose sum is always 1: two tracks together never exceed one at full level."""
        span = track.crossfade_seconds
        started = time.monotonic()
        while True:
            with self._lock:
                if self._job is not job:
                    return
                elapsed = time.monotonic() - started
                if self._spare.get_state() == self._vlc.State.Ended and not span or elapsed >= (span or 0.3):
                    self._settle()
                    return
                if span:
                    progress = elapsed / span
                    self._set_deck_volume(self._player, self._gain_db, progress)
                    self._set_deck_volume(self._spare, self._old_gain_db, 1.0 - progress)
            time.sleep(self.FADE_STEP_SECONDS)

    def play(self) -> None:
        with self._lock:
            if self._player.play() == -1:
                raise AudioEngineError("libVLC a refusé la lecture du fichier.")

    def pause(self) -> None:
        with self._lock:
            self._settle()
            self._player.set_pause(1)

    def stop(self) -> None:
        with self._lock:
            self._settle()
            self.cancel_next()
            self._player.stop()

    def seek(self, position_seconds: float) -> float:
        with self._lock:
            self._settle()
            target = max(0.0, float(position_seconds))
            self._player.set_time(int(target * 1000))
            return target

    def get_position(self) -> float:
        with self._lock:
            ms = self._player.get_time()
            return max(0.0, ms / 1000.0) if ms is not None and ms >= 0 else 0.0

    def get_duration(self) -> float:
        with self._lock:
            ms = self._player.get_length()
            if ms is not None and ms > 0:
                self._duration = ms / 1000.0
            return self._duration

    def set_volume(self, volume: int) -> int:
        with self._lock:
            self._volume = max(0, min(int(volume), 100))
            if not self._fading:  # a running fade reads the new volume at its next step
                self._set_deck_volume(self._player, self._gain_db)
                if self._next is not None:  # not started yet: applied when it starts
                    self._set_deck_volume(
                        self._spare, self._next.gain_db, 0.0 if self._next.crossfade_seconds else 1.0
                    )
            return self._volume

    def get_volume(self) -> int:
        with self._lock:
            return self._volume

    def get_state(self) -> PlaybackState:
        with self._lock:
            raw = self._player.get_state()
            if raw == self._vlc.State.Playing:
                return PlaybackState.PLAYING
            if raw == self._vlc.State.Paused:
                return PlaybackState.PAUSED
            if raw == self._vlc.State.Error:
                return PlaybackState.ERROR
            return PlaybackState.STOPPED

    def has_ended(self) -> bool:
        with self._lock:
            if self._next is not None:
                return False  # the prepared track is about to start by itself
            # An unreadable file never reaches "Ended": without this, playback would stay stuck on it.
            return self._player.get_state() in (self._vlc.State.Ended, self._vlc.State.Error)

    def close(self) -> None:
        with self._lock:
            self._settle()
            self.cancel_next()
            self._player.stop()
            self._player.release()
            self._instance.release()


class QtMultimediaAudioEngine(AudioEngine):
    """Optional PySide6 QtMultimedia backend (suited for Mission 2 desktop integration)."""

    def __init__(self) -> None:
        try:
            from PySide6.QtCore import QCoreApplication, QUrl  # type: ignore[import-not-found]
            from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer  # type: ignore[import-not-found]
        except Exception as exc:
            raise AudioEngineError(f"PySide6.QtMultimedia indisponible : {exc}") from exc

        if QCoreApplication.instance() is None:
            # Without a Qt event loop QMediaPlayer stays silent at position 0 (checked).
            raise AudioEngineError(QT_NEEDS_EVENT_LOOP)

        self._QUrl = QUrl
        self._QMediaPlayer = QMediaPlayer
        self._audio_output = QAudioOutput()
        self._player = QMediaPlayer()
        self._player.setAudioOutput(self._audio_output)
        self._volume = 80
        self._audio_output.setVolume(self._volume / 100.0)
        self._duration = 0.0
        self._info = EngineInfo(
            name="qt",
            display_name="Qt Multimedia (PySide6)",
            available=True,
            is_hardware_output=True,
            supports_seek=True,
            supports_live_pause=True,
            notes="Intégration native PySide6 / PipeWire-PulseAudio.",
            gain_support="attenuation",
        )
        self._gain_db = 0.0

    @property
    def info(self) -> EngineInfo:
        return self._info

    def load(self, file_path: str, *, duration_hint: float | None = None, gain_db: float = 0.0) -> None:
        if not os.path.isfile(file_path):
            raise AudioEngineError(f"Fichier introuvable : {file_path}")
        self._player.setSource(self._QUrl.fromLocalFile(file_path))
        self.set_gain(gain_db)
        self._duration = float(duration_hint) if duration_hint and duration_hint > 0 else 0.0

    def play(self) -> None:
        self._player.play()

    def pause(self) -> None:
        self._player.pause()

    def stop(self) -> None:
        self._player.stop()

    def seek(self, position_seconds: float) -> float:
        target = max(0.0, float(position_seconds))
        self._player.setPosition(int(target * 1000))
        return target

    def get_position(self) -> float:
        return max(0.0, self._player.position() / 1000.0)

    def get_duration(self) -> float:
        ms = self._player.duration()
        if ms > 0:
            self._duration = ms / 1000.0
        return self._duration

    def set_volume(self, volume: int) -> int:
        self._volume = max(0, min(int(volume), 100))
        self._apply_volume()
        return self._volume

    def _apply_volume(self) -> None:
        # QAudioOutput cannot go above 1.0: a positive gain only shows below full volume.
        self._audio_output.setVolume(min(1.0, self._volume / 100.0 * 10 ** (self._gain_db / 20.0)))

    def set_gain(self, gain_db: float) -> None:
        self._gain_db = gain_db
        self._apply_volume()

    def get_volume(self) -> int:
        return self._volume

    def get_state(self) -> PlaybackState:
        state = self._player.playbackState()
        if state == self._QMediaPlayer.PlaybackState.PlayingState:
            return PlaybackState.PLAYING
        if state == self._QMediaPlayer.PlaybackState.PausedState:
            return PlaybackState.PAUSED
        return PlaybackState.STOPPED

    def has_ended(self) -> bool:
        return self._player.mediaStatus() == self._QMediaPlayer.MediaStatus.EndOfMedia

    def close(self) -> None:
        self._player.stop()


def probe_available_engines() -> list[dict[str, Any]]:
    """Evaluate all supported audio backends in the current Debian environment."""
    results: list[dict[str, Any]] = []

    # 1. VLC / libVLC
    vlc_ok = False
    vlc_reason = "Recommandé sous Debian (paquets: libvlc5 / vlc + python-vlc)."
    try:
        import vlc  # type: ignore[import-not-found]  # noqa: F401

        vlc_ok = True
    except Exception as exc:
        vlc_reason = f"Non installé ({exc}). Installation Debian : sudo apt install libvlc5 && pip install python-vlc."
    results.append(
        {
            "name": "vlc",
            "supports_equalizer": True,
            "supports_gapless": True,
            "supports_crossfade": True,
            "gain_support": "full",
            "display_name": "VLC (libVLC / python-vlc)",
            "priority": 1,
            "available": vlc_ok,
            "supports_seek": True,
            "supports_live_pause": True,
            "notes": vlc_reason,
        }
    )

    # 2. Qt Multimedia (PySide6)
    qt_ok = False
    qt_reason = "Intégration native PySide6 pour la future application desktop."
    try:
        from PySide6 import QtMultimedia  # type: ignore[import-not-found]  # noqa: F401
        from PySide6.QtCore import QCoreApplication  # type: ignore[import-not-found]

        qt_ok = QCoreApplication.instance() is not None
        if not qt_ok:
            qt_reason = QT_NEEDS_EVENT_LOOP
    except Exception as exc:
        qt_reason = f"Non installé ({exc}). Installation : pip install PySide6."
    results.append(
        {
            "name": "qt",
            "supports_equalizer": False,
            "supports_gapless": False,
            "supports_crossfade": False,
            "gain_support": "attenuation",
            "display_name": "Qt Multimedia (PySide6)",
            "priority": 2,
            "available": qt_ok,
            "supports_seek": True,
            "supports_live_pause": True,
            "notes": qt_reason,
        }
    )

    # 3. MPV IPC
    mpv_path = shutil.which("mpv")
    results.append(
        {
            "name": "mpv",
            "supports_equalizer": True,
            "supports_gapless": True,
            "supports_crossfade": False,
            "gain_support": "full",
            "display_name": "MPV (IPC JSON)",
            "priority": 3,
            "available": bool(mpv_path),
            "supports_seek": True,
            "supports_live_pause": True,
            "notes": f"Trouvé : {mpv_path}" if mpv_path else "Non installé (sudo apt install mpv).",
        }
    )

    # 4. FFplay
    ffplay_path = shutil.which("ffplay")
    results.append(
        {
            "name": "ffplay",
            "supports_equalizer": True,
            "supports_gapless": False,
            "supports_crossfade": False,
            "gain_support": "full",
            "display_name": "FFplay (FFmpeg)",
            "priority": 4,
            "available": bool(ffplay_path),
            "supports_seek": True,
            "supports_live_pause": False,
            "notes": f"Trouvé : {ffplay_path}" if ffplay_path else "Non installé (sudo apt install ffmpeg).",
        }
    )

    # 5. A page of the interface
    results.append({"priority": 5, **browser_engine_details()})

    # 6. Null fallback (always available for headless environments / tests)
    results.append(
        {
            "name": "null",
            "supports_equalizer": True,
            "supports_gapless": True,
            "supports_crossfade": True,
            "gain_support": "full",
            "display_name": "Moteur virtuel (sans sortie audio)",
            "priority": 99,
            "available": True,
            "supports_seek": True,
            "supports_live_pause": True,
            "notes": "Utilisé uniquement en absence de moteur/sortie audio ou pour les tests automatisés.",
        }
    )

    return results


def create_audio_engine(preferred: str = "auto") -> AudioEngine:
    """Instantiate the requested engine or auto-select the best compatible Debian backend."""
    pref = (preferred or "auto").strip().lower()
    builders = {
        "vlc": VlcAudioEngine,
        "qt": QtMultimediaAudioEngine,
        "mpv": MpvAudioEngine,
        "ffplay": FfplayAudioEngine,
        "browser": BrowserAudioEngine,
        "null": NullAudioEngine,
    }

    if pref != "auto":
        builder = builders.get(pref)
        if builder is None:
            raise AudioEngineError(f"Moteur audio inconnu : {pref}")
        engine = builder()
        logger.info("Moteur audio sélectionné manuellement : %s", engine.info.display_name)
        return engine

    for name in ("vlc", "qt", "mpv", "ffplay"):
        try:
            engine = builders[name]()
            logger.info("Moteur audio sélectionné automatiquement : %s", engine.info.display_name)
            return engine
        except AudioEngineError:
            continue

    logger.warning("Aucun moteur audio matériel détecté ; bascule vers le moteur virtuel (null).")
    return NullAudioEngine()

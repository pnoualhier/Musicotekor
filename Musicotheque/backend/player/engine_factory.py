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
from pathlib import Path
from typing import Any

from ..utils.logger import get_logger
from .audio_player import AudioEngine, AudioEngineError, EngineInfo, PlaybackState

logger = get_logger("player.engine_factory")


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
        )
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
            if self._duration > 0 and self._position >= self._duration:
                self._position = self._duration
                self._state = PlaybackState.STOPPED
                self._ended = True

    def load(self, file_path: str, *, duration_hint: float | None = None) -> None:
        if not os.path.isfile(file_path):
            raise AudioEngineError(f"Fichier introuvable : {file_path}")
        with self._lock:
            self._file_path = file_path
            self._duration = float(duration_hint) if duration_hint and duration_hint > 0 else 0.0
            self._position = 0.0
            self._state = PlaybackState.STOPPED
            self._ended = False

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
        )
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

    def load(self, file_path: str, *, duration_hint: float | None = None) -> None:
        with self._lock:
            self._terminate_proc()
            if not os.path.isfile(file_path):
                raise AudioEngineError(f"Fichier introuvable : {file_path}")
            self._file_path = file_path
            self._duration = float(duration_hint) if duration_hint and duration_hint > 0 else 0.0
            self._offset = 0.0
            self._state = PlaybackState.STOPPED
            self._ended = False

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
            notes="Contrôle IPC temps réel (pause, seek, volume) sans dépendances Python supplémentaires.",
        )
        self._lock = threading.RLock()
        self._tmpdir = tempfile.mkdtemp(prefix="musicotheque-mpv-")
        self._socket_path = os.path.join(self._tmpdir, "mpv.sock")
        self._proc: subprocess.Popen[bytes] | None = None
        self._file_path: str | None = None
        self._duration: float = 0.0
        self._volume: int = 80
        self._state: PlaybackState = PlaybackState.STOPPED
        self._ended: bool = False

    @property
    def info(self) -> EngineInfo:
        return self._info

    def _ipc_command(self, command: list[Any]) -> dict[str, Any] | None:
        if not os.path.exists(self._socket_path):
            return None
        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
                sock.settimeout(1.0)
                sock.connect(self._socket_path)
                sock.sendall((json.dumps({"command": command}) + "\n").encode("utf-8"))
                data = sock.recv(4096)
                if not data:
                    return None
                first_line = data.split(b"\n", 1)[0]
                return json.loads(first_line.decode("utf-8", errors="replace"))
        except (OSError, json.JSONDecodeError):
            return None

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
            f"--volume={self._volume}",
            f"--input-ipc-server={self._socket_path}",
        ]
        self._proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(25):
            if os.path.exists(self._socket_path):
                return
            time.sleep(0.04)

    def load(self, file_path: str, *, duration_hint: float | None = None) -> None:
        with self._lock:
            if not os.path.isfile(file_path):
                raise AudioEngineError(f"Fichier introuvable : {file_path}")
            self._ensure_process()
            self._file_path = file_path
            self._duration = float(duration_hint) if duration_hint and duration_hint > 0 else 0.0
            self._ended = False
            self._ipc_command(["loadfile", file_path, "replace"])
            self._ipc_command(["set_property", "pause", True])
            self._state = PlaybackState.STOPPED

    def play(self) -> None:
        with self._lock:
            if not self._file_path:
                raise AudioEngineError("Aucun fichier chargé.")
            self._ensure_process()
            self._ipc_command(["set_property", "pause", False])
            self._state = PlaybackState.PLAYING
            self._ended = False

    def pause(self) -> None:
        with self._lock:
            self._ipc_command(["set_property", "pause", True])
            if self._state == PlaybackState.PLAYING:
                self._state = PlaybackState.PAUSED

    def stop(self) -> None:
        with self._lock:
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
            res = self._ipc_command(["get_property", "time-pos"])
            if res and res.get("error") == "success" and res.get("data") is not None:
                return float(res["data"])
            return 0.0

    def get_duration(self) -> float:
        with self._lock:
            res = self._ipc_command(["get_property", "duration"])
            if res and res.get("error") == "success" and res.get("data") is not None:
                self._duration = float(res["data"])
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
            res = self._ipc_command(["get_property", "eof-reached"])
            if res and res.get("data") is True:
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
    """libVLC backend via python-vlc (recommended primary Debian audio engine)."""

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
        self._info = EngineInfo(
            name="vlc",
            display_name="VLC (libVLC / python-vlc)",
            available=True,
            is_hardware_output=True,
            supports_seek=True,
            supports_live_pause=True,
            notes="Moteur recommandé sous Debian : prise en charge native MP3/FLAC/OGG/OGA/WAV/M4A/AAC/OPUS/WMA.",
        )
        self._duration: float = 0.0
        self._volume: int = 80
        self._player.audio_set_volume(self._volume)
        self._lock = threading.RLock()

    @property
    def info(self) -> EngineInfo:
        return self._info

    def load(self, file_path: str, *, duration_hint: float | None = None) -> None:
        with self._lock:
            if not os.path.isfile(file_path):
                raise AudioEngineError(f"Fichier introuvable : {file_path}")
            media = self._instance.media_new(file_path)
            self._player.set_media(media)
            self._duration = float(duration_hint) if duration_hint and duration_hint > 0 else 0.0

    def play(self) -> None:
        with self._lock:
            if self._player.play() == -1:
                raise AudioEngineError("libVLC a refusé la lecture du fichier.")

    def pause(self) -> None:
        with self._lock:
            self._player.set_pause(1)

    def stop(self) -> None:
        with self._lock:
            self._player.stop()

    def seek(self, position_seconds: float) -> float:
        with self._lock:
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
            self._player.audio_set_volume(self._volume)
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
            return self._player.get_state() == self._vlc.State.Ended

    def close(self) -> None:
        with self._lock:
            self._player.stop()
            self._player.release()
            self._instance.release()


class QtMultimediaAudioEngine(AudioEngine):
    """Optional PySide6 QtMultimedia backend (suited for Mission 2 desktop integration)."""

    def __init__(self) -> None:
        try:
            from PySide6.QtCore import QUrl  # type: ignore[import-not-found]
            from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer  # type: ignore[import-not-found]
        except Exception as exc:
            raise AudioEngineError(f"PySide6.QtMultimedia indisponible : {exc}") from exc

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
            notes="Intégration native PySide6 / PipeWire-PulseAudio (recommandé en mode desktop).",
        )

    @property
    def info(self) -> EngineInfo:
        return self._info

    def load(self, file_path: str, *, duration_hint: float | None = None) -> None:
        if not os.path.isfile(file_path):
            raise AudioEngineError(f"Fichier introuvable : {file_path}")
        self._player.setSource(self._QUrl.fromLocalFile(file_path))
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
        self._audio_output.setVolume(self._volume / 100.0)
        return self._volume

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

        qt_ok = True
    except Exception as exc:
        qt_reason = f"Non installé ({exc}). Installation : pip install PySide6."
    results.append(
        {
            "name": "qt",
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
            "display_name": "FFplay (FFmpeg)",
            "priority": 4,
            "available": bool(ffplay_path),
            "supports_seek": True,
            "supports_live_pause": False,
            "notes": f"Trouvé : {ffplay_path}" if ffplay_path else "Non installé (sudo apt install ffmpeg).",
        }
    )

    # 5. Null fallback (always available for headless environments / tests)
    results.append(
        {
            "name": "null",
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

"""Abstract audio engine interface and high-level AudioPlayer controller."""

from __future__ import annotations

import os
import threading
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Callable

from ..utils.logger import get_logger
from .playback_queue import PlaybackQueue, RepeatMode

logger = get_logger("player.audio_player")


class PlaybackState(str, Enum):
    STOPPED = "stopped"
    PLAYING = "playing"
    PAUSED = "paused"
    ERROR = "error"


@dataclass(slots=True)
class EngineInfo:
    """Describes a concrete audio backend engine."""

    name: str
    display_name: str
    available: bool
    is_hardware_output: bool
    supports_seek: bool
    supports_live_pause: bool
    notes: str = ""


class AudioEngineError(RuntimeError):
    """Raised when an audio engine cannot load, decode, or play a file."""


class AudioEngine(ABC):
    """Abstract interface allowing audio playback engines to be swapped transparently."""

    @property
    @abstractmethod
    def info(self) -> EngineInfo:
        """Return engine capability and availability metadata."""

    @abstractmethod
    def load(self, file_path: str, *, duration_hint: float | None = None) -> None:
        """Load an authorized local audio file without modifying it."""

    @abstractmethod
    def play(self) -> None:
        """Start or resume playback of the loaded file."""

    @abstractmethod
    def pause(self) -> None:
        """Pause current playback while retaining position."""

    @abstractmethod
    def stop(self) -> None:
        """Stop current playback and reset position to zero."""

    @abstractmethod
    def seek(self, position_seconds: float) -> float:
        """Seek to position_seconds and return clamped position."""

    @abstractmethod
    def get_position(self) -> float:
        """Return current playback position in seconds."""

    @abstractmethod
    def get_duration(self) -> float:
        """Return current track duration in seconds (0.0 if unknown)."""

    @abstractmethod
    def set_volume(self, volume: int) -> int:
        """Set volume percentage (0-100) and return clamped value."""

    @abstractmethod
    def get_volume(self) -> int:
        """Return current volume percentage (0-100)."""

    @abstractmethod
    def get_state(self) -> PlaybackState:
        """Return underlying engine state."""

    @abstractmethod
    def has_ended(self) -> bool:
        """Return True when the current track finished naturally."""

    @abstractmethod
    def close(self) -> None:
        """Release all audio resources/subprocesses cleanly."""


class AudioPlayer:
    """High-level player coordinating queue, abstract audio engine, and safety validation."""

    def __init__(
        self,
        engine: AudioEngine,
        track_resolver: Callable[[int], dict[str, Any] | None],
        path_authorizer: Callable[[str], bool],
        on_state_change: Callable[[dict[str, Any]], None] | None = None,
        on_track_played: Callable[[int], None] | None = None,
        on_session_finished: Callable[[dict[str, Any]], None] | None = None,
        *,
        initial_volume: int = 80,
        shuffle: bool = False,
        repeat_mode: str = "off",
    ) -> None:
        self._engine = engine
        self._track_resolver = track_resolver
        self._path_authorizer = path_authorizer
        self._on_state_change = on_state_change
        self._on_track_played = on_track_played
        self._on_session_finished = on_session_finished

        self._lock = threading.RLock()
        self.queue = PlaybackQueue(shuffle=shuffle, repeat_mode=repeat_mode)
        self._state: PlaybackState = PlaybackState.STOPPED
        self._current_track: dict[str, Any] | None = None
        self._last_error: str | None = None
        self._restore_warning: str | None = None
        self._volume: int = self._engine.set_volume(max(0, min(int(initial_volume), 100)))
        self._muted: bool = self._volume == 0
        self._last_nonzero_volume: int = self._volume if self._volume > 0 else 80

        # Active listening session tracking
        self._session_track_id: int | None = None
        self._session_started_at: datetime | None = None
        self._session_source: str = "library"
        self._session_accum_sec: float = 0.0
        self._session_resumed_mono: float | None = None
        self._session_duration_sec: float | None = None

        self._stop_monitor = threading.Event()
        self._monitor_thread = threading.Thread(
            target=self._monitor_loop,
            name="musicotheque-player-monitor",
            daemon=True,
        )
        self._monitor_thread.start()

    @property
    def engine(self) -> AudioEngine:
        return self._engine

    def swap_engine(self, new_engine: AudioEngine) -> None:
        """Replace the active audio engine safely at runtime."""
        with self._lock:
            old_engine = self._engine
            was_state = self._state
            old_pos = old_engine.get_position()
            current_track = self._current_track
            volume = self._volume
            old_engine.close()

            self._engine = new_engine
            self._volume = self._engine.set_volume(volume)
            if current_track and was_state in (PlaybackState.PLAYING, PlaybackState.PAUSED):
                try:
                    self._engine.load(
                        current_track["file_path"],
                        duration_hint=current_track.get("duration_seconds"),
                    )
                    self._engine.seek(old_pos)
                    if was_state == PlaybackState.PLAYING:
                        self._engine.play()
                except AudioEngineError as exc:
                    self._state = PlaybackState.ERROR
                    self._last_error = str(exc)
        self._emit_state()

    def _emit_state(self) -> None:
        if self._on_state_change is not None:
            try:
                self._on_state_change(self.get_status())
            except Exception as exc:
                logger.debug("Erreur notification état lecteur : %s", exc)

    def _validate_and_load_track(self, track_id: int) -> dict[str, Any]:
        track = self._track_resolver(track_id)
        if track is None:
            raise AudioEngineError(f"Piste introuvable dans la bibliothèque (id={track_id}).")

        file_path = track.get("file_path") or ""
        if not self._path_authorizer(file_path):
            raise AudioEngineError("Accès refusé : le fichier ne se trouve pas dans un emplacement autorisé.")

        if not os.path.isfile(file_path):
            raise AudioEngineError(f"Fichier audio indisponible : {file_path}")

        if not os.access(file_path, os.R_OK):
            raise AudioEngineError(f"Permission de lecture refusée : {file_path}")

        self._engine.load(file_path, duration_hint=track.get("duration_seconds"))
        return track

    def _flush_active_session(self, status_hint: str | None = None) -> dict[str, Any] | None:
        """Finalize and clear active listening session state (caller holds self._lock)."""
        if self._session_track_id is None:
            return None
        if self._session_resumed_mono is not None:
            self._session_accum_sec += max(0.0, time.monotonic() - self._session_resumed_mono)
            self._session_resumed_mono = None
        pos = 0.0
        try:
            pos = float(self._engine.get_position() or 0.0)
        except Exception:
            pos = 0.0
        payload = {
            "track_id": self._session_track_id,
            "started_at": self._session_started_at,
            "ended_at": datetime.now(timezone.utc),
            "listened_seconds": round(self._session_accum_sec, 2),
            "duration_seconds": self._session_duration_sec,
            "end_position_seconds": round(max(0.0, pos), 2),
            "source": self._session_source,
            "status": status_hint,
        }
        self._session_track_id = None
        self._session_started_at = None
        self._session_accum_sec = 0.0
        self._session_duration_sec = None
        return payload

    def _emit_session(self, payload: dict[str, Any] | None) -> None:
        if payload is None or self._on_session_finished is None:
            return
        try:
            self._on_session_finished(payload)
        except Exception as exc:
            logger.debug("Erreur enregistrement session d'écoute : %s", exc)

    def play_track_id(
        self,
        track_id: int | None = None,
        *,
        queue_ids: list[int] | None = None,
        start_index: int | None = None,
        source: str = "library",
    ) -> dict[str, Any]:
        finished_session: dict[str, Any] | None = None
        with self._lock:
            if queue_ids is not None:
                idx = start_index if start_index is not None else 0
                if track_id is not None and track_id in queue_ids and start_index is None:
                    idx = queue_ids.index(track_id)
                selected = self.queue.set_queue(queue_ids, start_index=idx)
                target_id = track_id if track_id is not None else selected
            elif track_id is not None:
                snap = self.queue.snapshot()
                if track_id in snap["items"]:
                    self.queue.set_current_index(snap["items"].index(track_id))
                else:
                    self.queue.set_queue([track_id], start_index=0)
                target_id = track_id
            elif self._state == PlaybackState.PAUSED and self._current_track is not None:
                try:
                    self._engine.play()
                    self._state = PlaybackState.PLAYING
                    self._session_resumed_mono = time.monotonic()
                    self._last_error = None
                except AudioEngineError as exc:
                    self._state = PlaybackState.ERROR
                    self._last_error = str(exc)
                    raise
                status = self.get_status()
                self._emit_state()
                return status
            else:
                target_id = self.queue.current()

            if target_id is None:
                raise AudioEngineError("Aucune piste sélectionnée ou file d'attente vide.")

            finished_session = self._flush_active_session(status_hint="interrupted")
            try:
                track = self._validate_and_load_track(target_id)
                self._engine.play()
                self._current_track = track
                self._state = PlaybackState.PLAYING
                self._last_error = None
                self._restore_warning = None
                self._session_track_id = target_id
                self._session_started_at = datetime.now(timezone.utc)
                self._session_source = (source or "library").strip()[:64]
                self._session_accum_sec = 0.0
                self._session_resumed_mono = time.monotonic()
                self._session_duration_sec = track.get("duration_seconds")
            except AudioEngineError as exc:
                self._state = PlaybackState.ERROR
                self._last_error = str(exc)
                self._emit_state()
                raise
            except Exception as exc:
                self._state = PlaybackState.ERROR
                self._last_error = f"Erreur de lecture audio : {exc}"
                self._emit_state()
                raise AudioEngineError(self._last_error) from exc

        self._emit_session(finished_session)
        if self._on_track_played is not None:
            try:
                self._on_track_played(target_id)
            except Exception as exc:
                logger.debug("Erreur incrément compteur de lecture : %s", exc)

        status = self.get_status()
        self._emit_state()
        return status

    def pause(self) -> dict[str, Any]:
        with self._lock:
            if self._state == PlaybackState.PLAYING:
                self._engine.pause()
                self._state = PlaybackState.PAUSED
                if self._session_resumed_mono is not None:
                    self._session_accum_sec += max(0.0, time.monotonic() - self._session_resumed_mono)
                    self._session_resumed_mono = None
            elif self._state == PlaybackState.PAUSED:
                self._engine.play()
                self._state = PlaybackState.PLAYING
                self._session_resumed_mono = time.monotonic()
            status = self.get_status()
        self._emit_state()
        return status

    def stop(self) -> dict[str, Any]:
        with self._lock:
            finished_session = self._flush_active_session(status_hint="interrupted")
            self._engine.stop()
            self._state = PlaybackState.STOPPED
            self._last_error = None
            status = self.get_status()
        self._emit_session(finished_session)
        self._emit_state()
        return status

    def next(self, *, auto_advance: bool = False) -> dict[str, Any]:
        with self._lock:
            next_id = self.queue.next(auto_advance=auto_advance)
            if next_id is None:
                self._engine.stop()
                self._state = PlaybackState.STOPPED
                status = self.get_status()
                self._emit_state()
                return status
        return self.play_track_id(next_id)

    def previous(self) -> dict[str, Any]:
        with self._lock:
            # Standard player UX: if past 3 seconds, restart current track first.
            if self._state in (PlaybackState.PLAYING, PlaybackState.PAUSED) and self._engine.get_position() > 3.0:
                self._engine.seek(0.0)
                status = self.get_status()
                self._emit_state()
                return status
            prev_id = self.queue.previous()
            if prev_id is None:
                self._engine.stop()
                self._state = PlaybackState.STOPPED
                status = self.get_status()
                self._emit_state()
                return status
        return self.play_track_id(prev_id)

    def seek(self, position_seconds: float) -> dict[str, Any]:
        with self._lock:
            if self._current_track is None:
                return self.get_status()
            target = max(0.0, float(position_seconds))
            self._engine.seek(target)
            status = self.get_status()
        self._emit_state()
        return status

    def set_volume(self, volume: int) -> dict[str, Any]:
        with self._lock:
            clamped = max(0, min(int(volume), 100))
            if clamped > 0:
                self._last_nonzero_volume = clamped
                self._muted = False
            else:
                self._muted = True
            self._volume = self._engine.set_volume(clamped)
            status = self.get_status()
        self._emit_state()
        return status

    def set_muted(self, muted: bool | None = None) -> dict[str, Any]:
        with self._lock:
            target_muted = (not self._muted) if muted is None else bool(muted)
            if target_muted:
                if self._volume > 0:
                    self._last_nonzero_volume = self._volume
                self._volume = self._engine.set_volume(0)
                self._muted = True
            else:
                restore_vol = self._last_nonzero_volume if self._last_nonzero_volume > 0 else 80
                self._volume = self._engine.set_volume(restore_vol)
                self._muted = False
            status = self.get_status()
        self._emit_state()
        return status

    def set_shuffle(self, enabled: bool) -> dict[str, Any]:
        self.queue.set_shuffle(enabled)
        status = self.get_status()
        self._emit_state()
        return status

    def set_repeat_mode(self, mode: RepeatMode | str) -> dict[str, Any]:
        self.queue.set_repeat_mode(mode)
        status = self.get_status()
        self._emit_state()
        return status

    def export_queue_state(self) -> dict[str, Any]:
        """Serialize queue items, active track, position, shuffle, and repeat mode for persistence."""
        with self._lock:
            snap = self.queue.snapshot()
            pos = 0.0
            try:
                pos = float(self._engine.get_position() or 0.0)
            except Exception:
                pos = 0.0
            return {
                "items": [int(i) for i in snap["items"]],
                "current_index": int(snap["current_index"]),
                "current_track_id": int(self._current_track["id"]) if self._current_track else None,
                "position_seconds": round(max(0.0, pos), 2),
                "shuffle": bool(snap["shuffle"]),
                "repeat_mode": str(snap["repeat_mode"]),
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }

    def restore_queue_state(self, state: dict[str, Any] | None) -> dict[str, Any]:
        """Restore persisted queue without auto-playing; warn explicitly if tracks are missing/inaccessible."""
        if not isinstance(state, dict):
            return {"restored": False, "warning": None, "count": 0}
        raw_items = state.get("items") or []
        valid_ids = [int(i) for i in raw_items if isinstance(i, int) or (isinstance(i, str) and i.isdigit())]
        if not valid_ids:
            return {"restored": False, "warning": None, "count": 0}

        start_index = int(state.get("current_index", 0) or 0)
        start_index = max(0, min(start_index, len(valid_ids) - 1))
        saved_track_id = state.get("current_track_id")
        if saved_track_id in valid_ids:
            start_index = valid_ids.index(saved_track_id)

        warning: str | None = None
        missing_count = 0
        restored_track: dict[str, Any] | None = None

        with self._lock:
            self.queue.set_shuffle(bool(state.get("shuffle", False)))
            repeat_mode = str(state.get("repeat_mode", "off"))
            if repeat_mode in ("off", "one", "all"):
                self.queue.set_repeat_mode(repeat_mode)
            self.queue.set_queue(valid_ids, start_index=start_index)

            target_id = valid_ids[start_index]
            for tid in valid_ids:
                tr = self._track_resolver(tid)
                if tr is None:
                    missing_count += 1
                    continue
                fp = tr.get("file_path") or ""
                if not fp or not os.path.isfile(fp) or not self._path_authorizer(fp):
                    missing_count += 1
                if tid == target_id:
                    restored_track = tr

            if restored_track is not None:
                fp = restored_track.get("file_path") or ""
                if not fp or not os.path.isfile(fp):
                    warning = (
                        f"File restaurée : la piste « {restored_track.get('title', target_id)} » "
                        "est actuellement introuvable ou sur un disque déconnecté."
                    )
                elif not self._path_authorizer(fp):
                    warning = (
                        f"File restaurée : la piste « {restored_track.get('title', target_id)} » "
                        "n'est plus dans un emplacement autorisé."
                    )
                else:
                    self._current_track = restored_track
                    self._state = PlaybackState.STOPPED
            else:
                warning = "File restaurée, mais la piste active précédente n'existe plus dans la bibliothèque."

            if not warning and missing_count > 0:
                warning = (
                    f"File restaurée ({len(valid_ids)} titres), mais {missing_count} "
                    "fichier(s) sont actuellement inaccessibles ou absents."
                )

            self._restore_warning = warning
            if warning:
                logger.warning(warning)

        self._emit_state()
        return {"restored": True, "warning": warning, "count": len(valid_ids), "missing_count": missing_count}

    def get_status(self) -> dict[str, Any]:
        with self._lock:
            duration = self._engine.get_duration()
            if duration <= 0 and self._current_track and self._current_track.get("duration_seconds"):
                duration = float(self._current_track["duration_seconds"])
            position = self._engine.get_position()
            if duration > 0:
                position = min(position, duration)
            info = self._engine.info
            return {
                "state": self._state.value,
                "position_seconds": round(position, 2),
                "duration_seconds": round(duration, 2),
                "volume": self._volume,
                "muted": self._muted,
                "shuffle": self.queue.snapshot()["shuffle"],
                "repeat_mode": self.queue.snapshot()["repeat_mode"],
                "current_track": self._current_track,
                "queue_length": self.queue.snapshot()["length"],
                "queue_index": self.queue.snapshot()["current_index"],
                "last_error": self._last_error,
                "restore_warning": self._restore_warning,
                "engine": {
                    "name": info.name,
                    "display_name": info.display_name,
                    "is_hardware_output": info.is_hardware_output,
                    "supports_seek": info.supports_seek,
                    "supports_live_pause": info.supports_live_pause,
                    "notes": info.notes,
                },
            }

    def _monitor_loop(self) -> None:
        while not self._stop_monitor.is_set():
            self._stop_monitor.wait(timeout=0.5)
            if self._stop_monitor.is_set():
                break
            should_advance = False
            with self._lock:
                if self._state == PlaybackState.PLAYING and self._engine.has_ended():
                    should_advance = True
            if should_advance:
                with self._lock:
                    finished = self._flush_active_session(status_hint="completed")
                self._emit_session(finished)
                try:
                    self.next(auto_advance=True)
                except AudioEngineError as exc:
                    logger.warning("Échec passage piste suivante : %s", exc)

    def close(self) -> None:
        self._stop_monitor.set()
        if self._monitor_thread.is_alive():
            self._monitor_thread.join(timeout=2.0)
        with self._lock:
            finished = self._flush_active_session(status_hint="interrupted")
            self._engine.close()
        self._emit_session(finished)

"""Abstract audio engine interface and high-level AudioPlayer controller."""

from __future__ import annotations

import os
import threading
import time
from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Callable

from ..core.replaygain import GainDecision
from ..utils.logger import get_logger
from .equalizer import active_bands
from .playback_queue import PlaybackQueue, RepeatMode

logger = get_logger("player.audio_player")

MAX_CROSSFADE_SECONDS = 12.0
# The next track is opened this long before the transition.
PREPARE_AHEAD_SECONDS = 15.0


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
    supports_gapless: bool = False
    supports_crossfade: bool = False
    # Normalisation: "full", "attenuation" (cannot amplify) or "none".
    gain_support: str = "none"
    supports_equalizer: bool = False


@dataclass(slots=True, frozen=True)
class NextTrack:
    """Track the engine must chain by itself when the current one ends."""

    file_path: str
    duration_hint: float | None = None
    gain_db: float = 0.0
    crossfade_seconds: float = 0.0  # 0: chained without overlap


@dataclass(slots=True)
class _Prepared:
    track: dict[str, Any]
    gain: GainDecision
    crossfade_seconds: float


class AudioEngineError(RuntimeError):
    """Raised when an audio engine cannot load, decode, or play a file."""


class AudioEngine(ABC):
    """Abstract interface allowing audio playback engines to be swapped transparently."""

    @property
    @abstractmethod
    def info(self) -> EngineInfo:
        """Return engine capability and availability metadata."""

    @abstractmethod
    def load(self, file_path: str, *, duration_hint: float | None = None, gain_db: float = 0.0) -> None:
        """Load an authorized local audio file without modifying it. Forgets any prepared track."""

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

    def set_gain(self, gain_db: float) -> None:
        """Change the normalisation gain of the current track (ignored when unsupported)."""

    def set_equalizer(self, bands: tuple[float, ...] | None) -> None:
        """Apply ten band gains (see equalizer.py), now and to the next tracks; None switches it off."""

    def prepare_next(self, track: NextTrack) -> bool:
        """Open the track to chain. False when the engine cannot chain tracks by itself."""
        return False

    def cancel_next(self) -> None:
        """Forget the prepared track; the current one plays to its end."""

    def poll_transition(self) -> bool:
        """True exactly once after the engine moved on to the prepared track."""
        return False

    def take_failure(self) -> str | None:
        """Why the current track turned out to be unplayable after it was started, once; None otherwise."""
        return None

    def take_interruption(self) -> tuple[str, float] | None:
        """Why the sound stopped although the track is fine, and for how many seconds already; None otherwise."""
        return None

    def has_left(self) -> bool:
        """The phone that was playing the sound is gone."""
        return False

    def output(self) -> dict[str, Any] | None:
        """What the page that plays the sound has to know (see browser_engine.py)."""
        return None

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
        gain_provider: Callable[[dict[str, Any]], GainDecision] | None = None,
        settings_provider: Callable[[], dict[str, Any]] | None = None,
        initial_volume: int = 80,
        shuffle: bool = False,
        repeat_mode: str = "off",
    ) -> None:
        self._engine = engine
        self._own_engine: AudioEngine | None = None  # of the computer, while the sound is lent to a phone
        self._track_resolver = track_resolver
        self._path_authorizer = path_authorizer
        self._on_state_change = on_state_change
        self._on_track_played = on_track_played
        self._on_session_finished = on_session_finished
        self._gain_provider = gain_provider
        self._settings_provider = settings_provider

        self._lock = threading.RLock()
        # Orders the published states. Starting from the clock, it keeps growing after a restart of the server.
        self._status_revision = int(time.time() * 1000)
        self.queue = PlaybackQueue(shuffle=shuffle, repeat_mode=repeat_mode)
        self._state: PlaybackState = PlaybackState.STOPPED
        self._current_track: dict[str, Any] | None = None
        self._last_error: str | None = None
        self._restore_warning: str | None = None
        self._volume: int = self._engine.set_volume(max(0, min(int(initial_volume), 100)))
        self._muted: bool = self._volume == 0
        self._last_nonzero_volume: int = self._volume if self._volume > 0 else 80
        self._gain = GainDecision()
        self._equalizer: tuple[float, ...] | None = None
        self._apply_equalizer()
        self._prepared: _Prepared | None = None
        self._unpreparable: int | None = None
        self._failures_in_a_row = 0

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

    def lend_output(self, engine: AudioEngine) -> None:
        """The sound goes to a phone. The engine of the computer is kept, ready to take it back."""
        with self._lock:
            own = self._own_engine or self._engine
            self._swap(engine, keep_old=self._own_engine is None)
            self._own_engine = own
        self._emit_state()

    def take_back_output(self, *, pause: bool = False, reason: str | None = None) -> None:
        """The sound comes back to the computer, where it was. Nothing happens when it is already there."""
        with self._lock:
            own = self._own_engine
            if own is None:
                return
            if pause and self._state == PlaybackState.PLAYING:
                self.pause()
            self._own_engine = None
            self._swap(own)
            self._last_error = reason or self._last_error
        self._emit_state()

    def swap_engine(self, new_engine: AudioEngine) -> None:
        """Replace the active audio engine safely at runtime."""
        with self._lock:
            self._swap(new_engine)
            kept, self._own_engine = self._own_engine, None
            if kept is not None:
                kept.close()
        self._emit_state()

    def _swap(self, new_engine: AudioEngine, *, keep_old: bool = False) -> None:
        with self._lock:
            old_engine = self._engine
            was_state = self._state
            old_pos = old_engine.get_position()
            current_track = self._current_track
            volume = self._volume
            if keep_old:
                old_engine.stop()
            else:
                old_engine.close()

            self._engine = new_engine
            self._prepared = None
            self._volume = self._engine.set_volume(volume)
            self._equalizer = None
            self._apply_equalizer()
            if current_track and was_state in (PlaybackState.PLAYING, PlaybackState.PAUSED):
                try:
                    self._engine.load(
                        current_track["file_path"],
                        duration_hint=current_track.get("duration_seconds"),
                        gain_db=self._gain.gain_db,
                    )
                    self._engine.seek(old_pos)
                    if was_state == PlaybackState.PLAYING:
                        self._engine.play()
                except AudioEngineError as exc:
                    self._state = PlaybackState.ERROR
                    self._last_error = str(exc)

    def _emit_state(self) -> None:
        if self._on_state_change is not None:
            try:
                self._on_state_change(self.get_status())
            except Exception as exc:
                logger.debug("Erreur notification état lecteur : %s", exc)

    def notify(self) -> None:
        """Publish the current state (the queue was edited, for example)."""
        self._emit_state()

    def _decide_gain(self, track: dict[str, Any]) -> GainDecision:
        if self._gain_provider is None:
            return GainDecision()
        try:
            return self._gain_provider(track)
        except Exception as exc:  # normalisation must never prevent playback
            logger.warning("Normalisation ignorée pour %s : %s", track.get("file_path"), exc)
            return GainDecision(reason="error")

    def _apply_equalizer(self) -> None:
        """Hand the saved equalizer over to the engine, only when it differs (FFplay restarts its stream)."""
        bands = active_bands((self._settings_provider() if self._settings_provider else None) or {})
        if not self._engine.info.supports_equalizer:
            bands = None
        if bands != self._equalizer:
            self._engine.set_equalizer(bands)
            self._equalizer = bands

    def refresh_equalizer(self) -> dict[str, Any]:
        """Apply equalizer settings that have just changed, without touching the prepared track."""
        with self._lock:
            self._apply_equalizer()
        self._emit_state()
        return self.get_status()

    def refresh_audio_settings(self) -> dict[str, Any]:
        """Apply normalisation and transition settings that have just changed."""
        with self._lock:
            self._drop_prepared()
            if self._current_track is not None:
                self._gain = self._decide_gain(self._current_track)
                self._engine.set_gain(self._gain.gain_db)
        self._emit_state()
        return self.get_status()

    def _validate_track(self, track_id: int) -> dict[str, Any]:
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

        return track

    def _validate_and_load_track(self, track_id: int) -> dict[str, Any]:
        track = self._validate_track(track_id)
        gain = self._decide_gain(track)
        self._prepared = None
        self._unpreparable = None
        self._engine.load(track["file_path"], duration_hint=track.get("duration_seconds"), gain_db=gain.gain_db)
        self._gain = gain
        return track

    def _begin_session(self, track: dict[str, Any], source: str) -> None:
        """Start the listening session of a track that has just begun (caller holds self._lock)."""
        self._current_track = track
        self._state = PlaybackState.PLAYING
        self._last_error = None
        self._restore_warning = None
        self._session_track_id = int(track["id"])
        self._session_started_at = datetime.now(timezone.utc)
        self._session_source = (source or "library").strip()[:64]
        self._session_accum_sec = 0.0
        self._session_resumed_mono = time.monotonic()
        self._session_duration_sec = track.get("duration_seconds")

    def _count_play(self, track_id: int) -> None:
        if self._on_track_played is None:
            return
        try:
            self._on_track_played(track_id)
        except Exception as exc:
            logger.debug("Erreur incrément compteur de lecture : %s", exc)

    def _flush_active_session(
        self, status_hint: str | None = None, *, end_position: float | None = None
    ) -> dict[str, Any] | None:
        """Finalize and clear active listening session state (caller holds self._lock)."""
        if self._session_track_id is None:
            return None
        if self._session_resumed_mono is not None:
            self._session_accum_sec += max(0.0, time.monotonic() - self._session_resumed_mono)
            self._session_resumed_mono = None
        pos = end_position or 0.0
        if end_position is None:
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
                # Already on it (the queue has just moved there): a track present twice keeps its place.
                if self.queue.current() != track_id:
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
                self._begin_session(track, source)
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
        self._count_play(target_id)

        status = self.get_status()
        self._emit_state()
        return status

    def play_queue_index(self, index: int) -> dict[str, Any]:
        """Play the entry at this place of the queue, which stays as it is."""
        with self._lock:
            track_id = self.queue.set_current_index(index)
            if track_id is None:
                raise AudioEngineError("Index de file d'attente invalide.")
            return self.play_track_id(track_id, source="queue")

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
                self._last_error = None
                self._session_resumed_mono = time.monotonic()
            status = self.get_status()
        self._emit_state()
        return status

    def stop(self) -> dict[str, Any]:
        with self._lock:
            finished_session = self._flush_active_session(status_hint="interrupted")
            self._drop_prepared()
            self._engine.stop()
            self._state = PlaybackState.STOPPED
            self._last_error = None
            status = self.get_status()
        self._emit_session(finished_session)
        self._emit_state()
        return status

    def next(self, *, auto_advance: bool = False) -> dict[str, Any]:
        with self._lock:
            source = self._session_source
            next_id = self.queue.next(auto_advance=auto_advance)
        return self.stop() if next_id is None else self.play_track_id(next_id, source=source)

    def previous(self) -> dict[str, Any]:
        with self._lock:
            # Standard player UX: if past 3 seconds, restart current track first.
            restart = (
                self._state in (PlaybackState.PLAYING, PlaybackState.PAUSED) and self._engine.get_position() > 3.0
            )
            if restart:
                self._engine.seek(0.0)
            source = self._session_source
            prev_id = None if restart else self.queue.previous()
        if restart:
            self._emit_state()
            return self.get_status()
        return self.stop() if prev_id is None else self.play_track_id(prev_id, source=source)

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

    def refresh_current_track(self) -> None:
        """The tags of the current track were edited: show the new ones everywhere (interface, desktop)."""
        with self._lock:
            if self._current_track is None:
                return
            track = self._track_resolver(int(self._current_track["id"]))
            if track is None or track == self._current_track:
                return
            self._current_track = track
        self._emit_state()

    def forget_tracks(self, track_ids: set[int]) -> int:
        """Drop from the queue tracks that no longer exist in the library (the playing one is kept)."""
        with self._lock:
            playing = self._current_track["id"] if self._current_track else None
            items = self.queue.snapshot()["items"]
            doomed = [i for i, tid in enumerate(items) if tid in track_ids and tid != playing]
            for index in reversed(doomed):
                self.queue.remove_at(index)
        if doomed:
            self._emit_state()
        return len(doomed)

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
            queue = self.queue.snapshot()
            self._status_revision += 1
            return {
                "revision": self._status_revision,
                "state": self._state.value,
                "position_seconds": round(position, 2),
                "duration_seconds": round(duration, 2),
                "volume": self._volume,
                "muted": self._muted,
                "shuffle": queue["shuffle"],
                "repeat_mode": queue["repeat_mode"],
                "current_track": self._current_track,
                "queue_length": queue["length"],
                "queue_index": queue["current_index"],
                "queue_version": queue["version"],
                "last_error": self._last_error,
                "restore_warning": self._restore_warning,
                "engine": {
                    "name": info.name,
                    "display_name": info.display_name,
                    "is_hardware_output": info.is_hardware_output,
                    "supports_seek": info.supports_seek,
                    "supports_live_pause": info.supports_live_pause,
                    "notes": info.notes,
                    "supports_gapless": info.supports_gapless,
                    "supports_crossfade": info.supports_crossfade,
                    "gain_support": info.gain_support,
                    "supports_equalizer": info.supports_equalizer,
                },
                "equalizer_active": self._equalizer is not None,
                "normalization": asdict(self._gain),
                "output": self._engine.output(),
            }

    # ---- chaining of tracks (gapless / crossfade) ---------------------------
    def _drop_prepared(self) -> None:
        if self._prepared is not None:
            self._engine.cancel_next()
            self._prepared = None

    def _crossfade_for(self, current: dict[str, Any], following: dict[str, Any], settings: dict[str, Any]) -> float:
        """Effective crossfade: never more than a quarter of the shorter track, 0 if a duration is unknown."""
        if not settings.get("crossfade_enabled") or not self._engine.info.supports_crossfade:
            return 0.0
        shorter = min(float(t.get("duration_seconds") or 0.0) for t in (current, following))
        seconds = min(float(settings.get("crossfade_seconds", 4.0)), MAX_CROSSFADE_SECONDS, shorter / 4.0)
        return round(seconds, 2) if seconds >= 0.5 else 0.0

    def _maintain_next(self) -> float:
        """Keep the engine's prepared track equal to the queue's next one (caller holds self._lock).

        Returns the remaining time of the current track.
        """
        settings = (self._settings_provider() if self._settings_provider else None) or {}
        current = self._current_track
        duration = self._engine.get_duration()
        remaining = duration - self._engine.get_position() if duration > 0 else 0.0
        info = self._engine.info
        wanted = bool(settings.get("gapless", True)) and info.supports_gapless or (
            bool(settings.get("crossfade_enabled")) and info.supports_crossfade
        )
        next_id = self.queue.peek_next(auto_advance=True) if wanted and current is not None else None
        if next_id is None:
            self._drop_prepared()
            return remaining
        if self._prepared is not None and self._prepared.track["id"] == next_id:
            return remaining
        self._drop_prepared()
        if duration <= 0 or remaining > PREPARE_AHEAD_SECONDS + MAX_CROSSFADE_SECONDS or next_id == self._unpreparable:
            return remaining
        try:
            track = self._validate_track(next_id)
            prepared = _Prepared(track, self._decide_gain(track), self._crossfade_for(current, track, settings))
            ok = self._engine.prepare_next(
                NextTrack(
                    file_path=track["file_path"],
                    duration_hint=track.get("duration_seconds"),
                    gain_db=prepared.gain.gain_db,
                    crossfade_seconds=prepared.crossfade_seconds,
                )
            )
        except AudioEngineError as exc:  # reported when its turn comes
            logger.info("Morceau suivant non préparé : %s", exc)
            ok = False
        if ok:
            self._prepared = prepared
        else:
            self._unpreparable = next_id
        return remaining

    def _monitor_tick(self) -> float:
        """One supervision step. Returns the delay before the next one.

        This is the only place where the end of a track is handled, whether the engine chained the
        next one by itself or not: one session closed, one queue step, one play counted.
        """
        finished: dict[str, Any] | None = None
        started: int | None = None
        with self._lock:
            if self._state != PlaybackState.PLAYING:
                return 0.5
            interruption = self._engine.take_interruption()
            failure = self._engine.take_failure()
        if interruption is not None:
            self._pause_silent(*interruption)
            return 0.5
        if failure is not None:
            self._skip_unplayable(failure)
            return 0.1
        with self._lock:
            if self._state != PlaybackState.PLAYING:
                return 0.5
            chained = self._engine.poll_transition()
            if not chained and not self._engine.has_ended():
                if self._failures_in_a_row and self._engine.get_position() > 1.0:
                    self._failures_in_a_row = 0
                remaining = self._maintain_next()
                return 0.1 if remaining < 2.0 or self._prepared is not None else 0.5
            prepared, self._prepared = self._prepared, None
            source = self._session_source
            length = float((self._current_track or {}).get("duration_seconds") or 0.0)
            finished = self._flush_active_session(status_hint="completed", end_position=length if chained else None)
            if chained and prepared is not None and self.queue.peek_next(auto_advance=True) == prepared.track["id"]:
                self.queue.next(auto_advance=True)
                self._gain = prepared.gain
                self._unpreparable = None
                self._begin_session(prepared.track, source)
                started = int(prepared.track["id"])
        self._emit_session(finished)
        if started is not None:
            self._count_play(started)
            self._emit_state()
        else:
            self._advance_skipping_failures(source)
        return 0.1

    def _pause_silent(self, reason: str, silent_seconds: float) -> None:
        """The sound stopped by itself: wait, and do not count the silence as listening."""
        with self._lock:
            if self._state != PlaybackState.PLAYING:
                return
            self.pause()
            self._session_accum_sec = max(0.0, self._session_accum_sec - silent_seconds)
            self._last_error = reason or None
            left = self._engine.has_left()
        if left:
            self.take_back_output(reason=reason)
        else:
            self._emit_state()

    def _skip_unplayable(self, reason: str) -> None:
        """The engine found out after the start that it cannot play the track."""
        logger.warning("Morceau illisible : %s", reason)
        with self._lock:
            source = self._session_source
            finished = self._flush_active_session(status_hint="skipped")
            self._failures_in_a_row += 1
            give_up = self._failures_in_a_row >= max(1, self.queue.snapshot()["length"])
        self._emit_session(finished)
        if give_up:
            self._failures_in_a_row = 0
            self.stop()
            with self._lock:
                self._last_error = f"Lecture arrêtée, aucun autre morceau lisible : {reason}"
            self._emit_state()
        else:
            self._advance_skipping_failures(source, [reason])

    def _advance_skipping_failures(self, source: str, failed: list[str] | None = None) -> None:
        """Play the next playable track; missing or unreadable ones are skipped and reported."""
        skipped: list[str] = list(failed or [])
        for _ in range(max(1, self.queue.snapshot()["length"])):
            with self._lock:
                next_id = self.queue.next(auto_advance=True)
            if next_id is None:
                break
            try:
                self.play_track_id(next_id, source=source)
            except AudioEngineError as exc:
                logger.warning("Morceau ignoré : %s", exc)
                skipped.append(str(exc))
                continue
            if skipped:
                with self._lock:
                    self._last_error = f"{len(skipped)} morceau(x) ignoré(s) : {skipped[0]}"
                self._emit_state()
            return
        self.stop()
        if skipped:
            with self._lock:
                self._last_error = f"Lecture arrêtée, aucun autre morceau lisible : {skipped[0]}"
            self._emit_state()

    def _monitor_loop(self) -> None:
        delay = 0.5
        while not self._stop_monitor.wait(timeout=delay):
            try:
                delay = self._monitor_tick()
            except Exception as exc:  # the supervision thread must survive
                logger.warning("Surveillance de la lecture : %s", exc)
                delay = 0.5

    def close(self) -> None:
        self._stop_monitor.set()
        if self._monitor_thread.is_alive():
            self._monitor_thread.join(timeout=2.0)
        with self._lock:
            finished = self._flush_active_session(status_hint="interrupted")
            self._engine.close()
            if self._own_engine is not None:
                self._own_engine.close()
        self._emit_session(finished)

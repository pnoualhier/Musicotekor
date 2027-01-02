"""Sound output in a browser page. The Core player stays the only player.

The queue, the history, the counters and every command remain in ``AudioPlayer``. This engine only hands
the sound over to one page of the interface, which plays ``/api/library/tracks/{id}/stream`` in an
``<audio>`` element and reports what it really does. What the page must play travels with the player state
(``output``); numbers on loads and seeks tell it what is new, and let late reports be ignored.
"""

from __future__ import annotations

import os
import threading
import time
from typing import Any

from .audio_player import AudioEngine, AudioEngineError, EngineInfo, PlaybackState

# A page that plays reports every second. Browsers do not slow down a page that is playing sound.
LOST_AFTER_SECONDS = 6.0
# The position shown between two reports never runs further ahead than this.
MAX_GUESS_SECONDS = 2.0

NO_PAGE = "Aucune page ne joue le son : ouvrez Musicotekor dans votre navigateur, puis relancez la lecture."
PHONE_LEFT = "Le téléphone ne répond plus : le son est revenu sur l'ordinateur, en pause."
BLOCKED = "Le navigateur attend un clic avant de jouer du son : relancez la lecture."


def browser_engine_details() -> dict[str, Any]:
    return {
        "name": "browser",
        "display_name": "Navigateur",
        "available": True,
        "supports_seek": True,
        "supports_live_pause": True,
        "notes": "Le son sort dans une page de Musicotekor ouverte dans votre navigateur. Un court blanc sépare les morceaux.",
        "supports_gapless": False,
        "supports_crossfade": False,
        "gain_support": "attenuation",
        "supports_equalizer": False,
    }


class BrowserAudioEngine(AudioEngine):
    def __init__(self, device: dict[str, str] | None = None) -> None:
        # Phone (id, name) the sound is lent to. None: any page of the interface on this computer.
        self.device = device
        self._info = EngineInfo(is_hardware_output=True, **browser_engine_details())
        self._lock = threading.RLock()
        self._client: str | None = None
        self._unplayable: frozenset[str] = frozenset()
        # From the clock: a page that knew an earlier engine must not take a new load for the old one.
        self._load_no = int(time.time() * 1000)
        self._seek_no = 0
        self._file_path: str | None = None
        self._duration = 0.0
        self._position = 0.0
        self._heard_at: float | None = None  # last report of real progress
        self._alive_at = 0.0  # last sign of life, or moment the sound was asked for
        self._state = PlaybackState.STOPPED
        self._ended = False
        self._failure: str | None = None
        self._interruption: str | None = None
        self._volume = 80
        self._gain_db = 0.0

    @property
    def info(self) -> EngineInfo:
        return self._info

    # ---- commands of the Core player ------------------------------------------------------------------
    def load(self, file_path: str, *, duration_hint: float | None = None, gain_db: float = 0.0) -> None:
        if not os.path.isfile(file_path):
            raise AudioEngineError(f"Fichier introuvable : {file_path}")
        extension = os.path.splitext(file_path)[1].lower()
        with self._lock:
            if extension in self._unplayable:
                raise AudioEngineError(f"Votre navigateur ne sait pas lire ce format ({extension}).")
            self._file_path = file_path
            self._duration = float(duration_hint) if duration_hint and duration_hint > 0 else 0.0
            self._gain_db = gain_db
            self._state = PlaybackState.STOPPED
            self._restart_at(0.0)

    def _restart_at(self, position: float) -> None:
        self._load_no += 1
        self._position = position
        self._heard_at = None
        self._ended = False
        self._failure = self._interruption = None

    def play(self) -> None:
        with self._lock:
            if not self._file_path:
                raise AudioEngineError("Aucun fichier chargé.")
            self._state = PlaybackState.PLAYING
            self._ended = False
            self._interruption = None
            self._heard_at = None
            self._alive_at = time.monotonic()

    def pause(self) -> None:
        with self._lock:
            self._position = self.get_position()
            self._heard_at = None
            if self._state == PlaybackState.PLAYING:
                self._state = PlaybackState.PAUSED

    def stop(self) -> None:
        with self._lock:
            self._state = PlaybackState.STOPPED
            self._restart_at(0.0)

    def seek(self, position_seconds: float) -> float:
        with self._lock:
            target = max(0.0, float(position_seconds))
            self._position = min(target, self._duration) if self._duration > 0 else target
            self._seek_no += 1
            self._heard_at = None
            self._ended = False
            self._alive_at = time.monotonic()
            return self._position

    def get_position(self) -> float:
        with self._lock:
            position = self._position
            if self._state == PlaybackState.PLAYING and self._heard_at is not None:
                position += min(time.monotonic() - self._heard_at, MAX_GUESS_SECONDS)
            return min(position, self._duration) if self._duration > 0 else position

    def get_duration(self) -> float:
        return self._duration

    def set_volume(self, volume: int) -> int:
        self._volume = max(0, min(int(volume), 100))
        return self._volume

    def get_volume(self) -> int:
        return self._volume

    def set_gain(self, gain_db: float) -> None:
        self._gain_db = gain_db

    def get_state(self) -> PlaybackState:
        return self._state

    def has_ended(self) -> bool:
        return self._ended

    def close(self) -> None:
        with self._lock:
            self._client = None
            self._state = PlaybackState.STOPPED

    # ---- what the supervision of the Core player asks ---------------------------------------------------
    def take_failure(self) -> str | None:
        with self._lock:
            failure, self._failure = self._failure, None
            return failure

    def has_left(self) -> bool:
        return self.device is not None and self._client is None

    def take_interruption(self) -> tuple[str, float] | None:
        with self._lock:
            if self._state != PlaybackState.PLAYING:
                return None
            silent = time.monotonic() - self._alive_at
            if self._interruption is None and silent > LOST_AFTER_SECONDS:
                self._interruption = PHONE_LEFT if self.device else NO_PAGE
                self._client = None  # the next page that shows up takes over
            reason, self._interruption = self._interruption, None
            return (reason, silent) if reason is not None else None

    # ---- exchanges with the page ------------------------------------------------------------------------
    def output(self) -> dict[str, Any]:
        with self._lock:
            return {
                "client": self._client,
                "device": self.device,
                "load": self._load_no,
                "seek": self._seek_no,
                "position": round(self._position, 3),
                "gain": round(min(1.0, 10 ** (self._gain_db / 20)), 4),
            }

    def claim(self, client: str, unplayable: list[str]) -> None:
        """This page plays from now on; the previous one falls silent. Playback goes on where it was."""
        with self._lock:
            position = self.get_position()
            self._client = client
            self._unplayable = frozenset(name.lower() for name in unplayable)
            self._restart_at(position)
            self._alive_at = time.monotonic()

    def release(self, client: str) -> bool:
        """The page is closing."""
        with self._lock:
            if client != self._client:
                return False
            self._position = self.get_position()
            self._heard_at = None
            self._client = None
            self._alive_at = time.monotonic()
            self._interruption = PHONE_LEFT if self.device else NO_PAGE
            return True

    def report(self, client: str, load: int, seek: int, event: str, position: float, duration: float | None) -> str:
        """"ignored" when it comes from another page or is about an earlier load or seek, "started" when
        the sound has just begun (the position shown elsewhere must be corrected), "ok" otherwise."""
        with self._lock:
            if client != self._client or load != self._load_no or seek != self._seek_no:
                return "ignored"
            now = time.monotonic()
            self._alive_at = now
            if duration and duration > 0:
                self._duration = duration
            if event == "ended":
                self._position = self._duration or position
                self._heard_at = None
                self._ended = True
            elif event == "error":
                self._failure = f"Votre navigateur n'a pas pu lire ce fichier : {os.path.basename(self._file_path or '')}"
            elif event == "blocked":
                self._interruption = BLOCKED
            elif event == "paused":  # by the browser itself: headphones unplugged, a call, its own controls
                self._position = position
                self._heard_at = None
                self._interruption = ""
            else:
                started = event == "progress" and self._state == PlaybackState.PLAYING
                first = started and self._heard_at is None
                self._position = max(0.0, position)
                self._heard_at = now if started else None
                return "started" if first else "ok"
            return "ok"

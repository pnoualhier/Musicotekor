"""Thread-safe playback queue with shuffle and repeat modes."""

from __future__ import annotations

import random
import threading
from enum import Enum
from typing import Any


class RepeatMode(str, Enum):
    OFF = "off"
    ONE = "one"
    ALL = "all"


class PlaybackQueue:
    """Manages ordered track IDs, current position, shuffle permutation, and repeat rules."""

    def __init__(self, *, shuffle: bool = False, repeat_mode: RepeatMode | str = RepeatMode.OFF) -> None:
        self._lock = threading.RLock()
        self._items: list[int] = []
        self._current_index: int = -1
        self._shuffle: bool = bool(shuffle)
        self._repeat_mode: RepeatMode = self._coerce_repeat(repeat_mode)
        self._shuffled_order: list[int] = []
        self._shuffle_pos: int = -1
        # Order of the next shuffled round, drawn early when the next track must be announced.
        self._next_round: list[int] | None = None
        self._version = 0  # changes with the content of the queue, not with the position

    @staticmethod
    def _coerce_repeat(mode: RepeatMode | str) -> RepeatMode:
        if isinstance(mode, RepeatMode):
            return mode
        try:
            return RepeatMode(str(mode).lower())
        except ValueError:
            return RepeatMode.OFF

    def _rebuild_shuffle_order(self, *, keep_current: bool = True) -> None:
        count = len(self._items)
        self._next_round = None
        if count == 0:
            self._shuffled_order = []
            self._shuffle_pos = -1
            return

        indices = list(range(count))
        if keep_current and 0 <= self._current_index < count:
            indices.remove(self._current_index)
            random.shuffle(indices)
            self._shuffled_order = [self._current_index] + indices
            self._shuffle_pos = 0
        else:
            random.shuffle(indices)
            self._shuffled_order = indices
            self._shuffle_pos = 0 if self._current_index >= 0 else -1

    def set_queue(self, track_ids: list[int], start_index: int = 0) -> int | None:
        with self._lock:
            self._items = [int(tid) for tid in track_ids]
            self._version += 1
            self._next_round = None
            if not self._items:
                self._current_index = -1
                self._shuffled_order = []
                self._shuffle_pos = -1
                return None
            self._current_index = max(0, min(int(start_index), len(self._items) - 1))
            if self._shuffle:
                self._rebuild_shuffle_order(keep_current=True)
            return self._items[self._current_index]

    def add(self, track_ids: list[int]) -> list[int]:
        with self._lock:
            start_len = len(self._items)
            self._version += 1
            self._next_round = None
            for tid in track_ids:
                self._items.append(int(tid))
            if start_len == 0 and self._items:
                self._current_index = 0
            if self._shuffle:
                new_indices = list(range(start_len, len(self._items)))
                random.shuffle(new_indices)
                self._shuffled_order.extend(new_indices)
                if self._shuffle_pos == -1 and self._shuffled_order:
                    self._shuffle_pos = 0
            return list(self._items)

    def remove_at(self, index: int) -> bool:
        with self._lock:
            if not (0 <= index < len(self._items)):
                return False
            self._items.pop(index)
            self._version += 1
            if not self._items:
                self._current_index = -1
                self._shuffled_order = []
                self._shuffle_pos = -1
                return True
            if index < self._current_index:
                self._current_index -= 1
            elif index == self._current_index:
                self._current_index = min(self._current_index, len(self._items) - 1)
            if self._shuffle:
                self._rebuild_shuffle_order(keep_current=True)
            return True

    def clear(self) -> None:
        with self._lock:
            self._items.clear()
            self._version += 1
            self._current_index = -1
            self._shuffled_order.clear()
            self._shuffle_pos = -1

    def set_current_index(self, index: int) -> int | None:
        with self._lock:
            if not (0 <= index < len(self._items)):
                return None
            self._current_index = index
            if self._shuffle:
                if index in self._shuffled_order:
                    self._shuffle_pos = self._shuffled_order.index(index)
                else:
                    self._rebuild_shuffle_order(keep_current=True)
            return self._items[self._current_index]

    def current(self) -> int | None:
        with self._lock:
            if 0 <= self._current_index < len(self._items):
                return self._items[self._current_index]
            return None

    def around_current(self, before: int, after: int) -> tuple[list[tuple[int, int, int]], int]:
        """Entries around the current one in playing order, and the place of the current one among them.

        Each entry is (index in the queue, track id, how many times this track appears before it).
        """
        with self._lock:
            if not 0 <= self._current_index < len(self._items):
                return [], -1
            order: Any = range(len(self._items))
            place = self._current_index
            if self._shuffle and len(self._shuffled_order) == len(self._items):
                order, place = self._shuffled_order, self._shuffle_pos
            start = max(0, place - before)
            indexes = list(order[start : place + after + 1])
            wanted = {self._items[i] for i in indexes}
            seen: dict[int, int] = {}
            rank: dict[int, int] = {}
            chosen = set(indexes)
            for index, track_id in enumerate(self._items):
                if track_id in wanted:
                    if index in chosen:
                        rank[index] = seen.get(track_id, 0)
                    seen[track_id] = seen.get(track_id, 0) + 1
            return [(i, self._items[i], rank[i]) for i in indexes], place - start

    def peek_next(self, *, auto_advance: bool = True) -> int | None:
        """Track that ``next()`` would return, without moving."""
        with self._lock:
            count = len(self._items)
            if count == 0:
                return None
            if auto_advance and self._repeat_mode == RepeatMode.ONE and 0 <= self._current_index < count:
                return self._items[self._current_index]
            if self._shuffle:
                if len(self._shuffled_order) != count:
                    self._rebuild_shuffle_order(keep_current=True)
                if self._shuffle_pos + 1 < count:
                    return self._items[self._shuffled_order[self._shuffle_pos + 1]]
                if self._repeat_mode != RepeatMode.ALL:
                    return None
                if self._next_round is None:
                    self._next_round = random.sample(range(count), count)
                return self._items[self._next_round[0]]
            if self._current_index + 1 < count:
                return self._items[self._current_index + 1]
            return self._items[0] if self._repeat_mode == RepeatMode.ALL else None

    def next(self, *, auto_advance: bool = False) -> int | None:
        with self._lock:
            count = len(self._items)
            if count == 0:
                return None

            if auto_advance and self._repeat_mode == RepeatMode.ONE and 0 <= self._current_index < count:
                return self._items[self._current_index]

            if self._shuffle:
                if len(self._shuffled_order) != count:
                    self._rebuild_shuffle_order(keep_current=True)
                next_pos = self._shuffle_pos + 1
                if next_pos < count:
                    self._shuffle_pos = next_pos
                    self._current_index = self._shuffled_order[self._shuffle_pos]
                    return self._items[self._current_index]
                if self._repeat_mode == RepeatMode.ALL:
                    announced = self._next_round
                    self._rebuild_shuffle_order(keep_current=False)
                    if announced is not None:
                        self._shuffled_order = announced
                    self._shuffle_pos = 0
                    self._current_index = self._shuffled_order[0]
                    return self._items[self._current_index]
                return None

            next_idx = self._current_index + 1
            if next_idx < count:
                self._current_index = next_idx
                return self._items[self._current_index]
            if self._repeat_mode == RepeatMode.ALL:
                self._current_index = 0
                return self._items[0]
            return None

    def previous(self) -> int | None:
        with self._lock:
            count = len(self._items)
            if count == 0:
                return None

            if self._shuffle:
                if len(self._shuffled_order) != count:
                    self._rebuild_shuffle_order(keep_current=True)
                prev_pos = self._shuffle_pos - 1
                if prev_pos >= 0:
                    self._shuffle_pos = prev_pos
                    self._current_index = self._shuffled_order[self._shuffle_pos]
                    return self._items[self._current_index]
                if self._repeat_mode == RepeatMode.ALL:
                    self._shuffle_pos = count - 1
                    self._current_index = self._shuffled_order[self._shuffle_pos]
                    return self._items[self._current_index]
                self._shuffle_pos = 0
                self._current_index = self._shuffled_order[0]
                return self._items[self._current_index]

            prev_idx = self._current_index - 1
            if prev_idx >= 0:
                self._current_index = prev_idx
                return self._items[self._current_index]
            if self._repeat_mode == RepeatMode.ALL:
                self._current_index = count - 1
                return self._items[self._current_index]
            self._current_index = 0
            return self._items[0]

    def set_shuffle(self, enabled: bool) -> bool:
        with self._lock:
            self._shuffle = bool(enabled)
            if self._shuffle:
                self._rebuild_shuffle_order(keep_current=True)
            else:
                self._shuffled_order.clear()
                self._shuffle_pos = -1
            return self._shuffle

    def set_repeat_mode(self, mode: RepeatMode | str) -> RepeatMode:
        with self._lock:
            self._repeat_mode = self._coerce_repeat(mode)
            return self._repeat_mode

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return {
                "items": list(self._items),
                "current_index": self._current_index,
                "current_track_id": self._items[self._current_index] if 0 <= self._current_index < len(self._items) else None,
                "shuffle": self._shuffle,
                "repeat_mode": self._repeat_mode.value,
                "length": len(self._items),
                "version": self._version,
            }

"""Facts about audio files that only reading them can tell: local lyrics and ReplayGain tags.

Nothing is read until a smart playlist asks for one of these facts. The answers are then collected
in the background and remembered in SQLite, keyed by the file's size and modification time. Audio
and lyrics files are only read.
"""

from __future__ import annotations

import os
import threading
import time
from collections import defaultdict
from typing import Any, Callable

from sqlalchemy import Select, func, or_, select

from ..database.database import DatabaseManager
from ..database.models import FileAvailability, Track, TrackLyricsPresence, TrackReplayGain
from ..utils.logger import get_logger
from . import lyrics
from .replaygain import ReplayGainService

logger = get_logger("core.file_facts")

LYRICS, REPLAYGAIN = "lyrics", "replaygain"
BATCH = 200
# Adding a .lrc file does not change the audio file: folders are looked at again from time to time.
SIDECAR_RECHECK_SECONDS = 60.0


class FileFacts:
    def __init__(
        self,
        db: DatabaseManager,
        replaygain: ReplayGainService,
        is_authorized: Callable[[str], bool],
        on_change: Callable[[], None],
    ) -> None:
        self._db = db
        self._replaygain = replaygain
        self._is_authorized = is_authorized
        self._on_change = on_change
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._progress = {"running": False, "done": 0, "total": 0}
        self._last_pass: dict[str, float] = {}

    @staticmethod
    def _to_read(fact: str) -> Select[Any]:
        """Present tracks never read, or changed since."""
        table = TrackLyricsPresence if fact == LYRICS else TrackReplayGain
        return (
            select(Track.id, Track.file_path)
            .outerjoin(table, table.track_id == Track.id)
            .where(
                Track.availability == FileAvailability.PRESENT.value,
                or_(
                    table.track_id.is_(None),
                    table.file_size != Track.file_size,
                    func.abs(table.file_mtime - Track.file_mtime) > 1e-4,
                ),
            )
            .order_by(Track.file_path)
        )

    def ensure(self, facts: set[str]) -> dict[str, Any]:
        """Start collecting what is missing, without waiting. Returns the progress to show."""
        wanted = facts & {LYRICS, REPLAYGAIN}
        if not wanted:
            return {"running": False, "done": 0, "total": 0}
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return dict(self._progress)
            now = time.monotonic()
            with self._db.session() as session:
                missing = {
                    fact: session.execute(select(func.count()).select_from(self._to_read(fact).subquery())).scalar_one()
                    for fact in wanted
                }
            # A file that cannot be read stays missing: it must not restart a pass at each request.
            due = {
                fact
                for fact in wanted
                if (missing[fact] or fact == LYRICS)
                and now - self._last_pass.get(fact, -1e9) > SIDECAR_RECHECK_SECONDS
            }
            if not due or self._stop.is_set():
                return {"running": False, "done": 0, "total": 0}
            for fact in due:
                self._last_pass[fact] = now
            total = sum(missing[fact] for fact in due)
            self._progress = {"running": total > 0, "done": 0, "total": total}
            self._thread = threading.Thread(target=self._run, args=(due,), name="file-facts", daemon=True)
            self._thread.start()
            return dict(self._progress)

    def refresh_soon(self) -> None:
        """The library changed: the next request may look at the files again."""
        self._last_pass.clear()

    def wait(self, timeout: float = 30.0) -> bool:
        thread = self._thread
        if thread is not None:
            thread.join(timeout)
        return thread is None or not thread.is_alive()

    def close(self) -> None:
        self._stop.set()
        self.wait(5.0)

    def _run(self, facts: set[str]) -> None:
        changed = False
        try:
            if REPLAYGAIN in facts:
                changed |= self._read_replaygain()
            if LYRICS in facts:
                changed |= self._read_lyrics()
        except Exception as exc:
            logger.warning("Lecture des informations de fichiers interrompue : %s", exc)
        finally:
            self._progress = {**self._progress, "running": False}
            if changed and not self._stop.is_set():
                self._on_change()

    def _read_replaygain(self) -> bool:
        with self._db.session() as session:
            rows = [(int(r[0]), str(r[1])) for r in session.execute(self._to_read(REPLAYGAIN))]
        for start in range(0, len(rows), BATCH):
            if self._stop.is_set():
                return start > 0
            batch = rows[start : start + BATCH]
            self._replaygain.values_for(batch)
            self._progress["done"] += len(batch)
        return bool(rows)

    def _read_lyrics(self) -> bool:
        with self._db.session() as session:
            stale = {int(r[0]) for r in session.execute(self._to_read(LYRICS))}
            known = {r.track_id: r for r in session.execute(select(TrackLyricsPresence)).scalars()}
            rows = session.execute(
                select(Track.id, Track.file_path).where(Track.availability == FileAvailability.PRESENT.value)
            ).all()
        folders: dict[str, list[tuple[int, str]]] = defaultdict(list)
        for track_id, path in rows:
            folders[os.path.dirname(path)].append((int(track_id), str(path)))
        changed = False
        fresh: list[dict[str, Any]] = []
        for folder, tracks in folders.items():
            if self._stop.is_set():
                break
            sidecars = lyrics.list_sidecars(folder)
            for track_id, path in tracks:
                files = lyrics.sidecars_of(path, sidecars)
                stamp = lyrics.sidecar_stamp(files)
                row = known.get(track_id)
                if track_id not in stale and row is not None and row.sidecar_stamp == stamp:
                    continue
                if track_id in stale:
                    self._progress["done"] += 1
                try:
                    st = os.stat(path)
                except OSError:
                    continue
                if not self._is_authorized(path):
                    continue
                in_tags = lyrics.has_tag_lyrics(path) if track_id in stale or row is None else row.in_tags
                in_file = any(lyrics.is_lyrics_file(name, self._is_authorized) for name in files)
                changed |= row is None or (row.in_tags, row.in_file) != (in_tags, in_file)
                fresh.append({
                    "track_id": track_id, "in_tags": in_tags, "in_file": in_file, "sidecar_stamp": stamp,
                    "file_size": st.st_size, "file_mtime": st.st_mtime,
                })
            if len(fresh) >= BATCH:
                self._save(fresh)
                fresh = []
        self._save(fresh)
        return changed

    def _save(self, rows: list[dict[str, Any]]) -> None:
        if not rows:
            return
        with self._db.session(write=True) as session:
            ids = [row["track_id"] for row in rows]
            alive = set(session.execute(select(Track.id).where(Track.id.in_(ids))).scalars())
            for row in rows:
                if row["track_id"] in alive:
                    session.merge(TrackLyricsPresence(**row))

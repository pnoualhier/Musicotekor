"""Watchdog-based automatic filesystem monitoring with debounce, stability checks, and reconnect recovery."""

from __future__ import annotations

import errno
import os
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable

from watchdog.events import FileSystemEvent, FileSystemEventHandler
from watchdog.observers import Observer

from ..database.database import DatabaseManager
from ..database.models import FileAvailability, ScanLocation
from ..utils.logger import get_logger
from ..utils.security import is_within_directory
from .indexer import LibraryIndexer, assess_location_status
from .scanner import MusicScanner

logger = get_logger("core.watcher")

INOTIFY_GUIDANCE = (
    "Limite inotify atteinte sur Debian. Augmentez-la avec : "
    "sudo sysctl -w fs.inotify.max_user_watches=524288 "
    "(et ajoutez 'fs.inotify.max_user_watches=524288' dans /etc/sysctl.d/90-musicotekor-inotify.conf). "
    "La resynchronisation périodique incrémentale reste active en relais."
)


@dataclass(slots=True)
class PendingWatcherEvent:
    event_type: str  # created | modified | deleted | moved
    location_id: int
    path: str
    dest_path: str | None = None
    first_seen: float = field(default_factory=time.monotonic)
    last_seen: float = field(default_factory=time.monotonic)


@dataclass(slots=True)
class WatchedLocationState:
    location_id: int
    path: str
    active: bool = False
    status: str = FileAvailability.PRESENT.value
    inotify_limit_hit: bool = False
    retries: int = 0
    last_error: str | None = None
    observer: Observer | None = None


def wait_for_file_stable(
    file_path: str,
    *,
    interval_seconds: float = 0.4,
    required_checks: int = 2,
    timeout_seconds: float = 30.0,
    stop_event: threading.Event | None = None,
) -> bool:
    """Wait until a file's byte size and mtime remain constant across consecutive checks."""
    deadline = time.monotonic() + max(0.5, timeout_seconds)
    last_sig: tuple[int, float] | None = None
    stable_count = 0

    while time.monotonic() < deadline:
        if stop_event is not None and stop_event.is_set():
            return False
        if not os.path.exists(file_path):
            return False
        try:
            st = os.stat(file_path)
            sig = (int(st.st_size), float(st.st_mtime))
        except OSError:
            return False

        if sig == last_sig and sig[0] > 0:
            stable_count += 1
            if stable_count >= required_checks:
                return True
        elif sig == last_sig and sig[0] == 0:
            # Allow empty test files if unchanged for required_checks + 1 iterations.
            stable_count += 1
            if stable_count >= required_checks + 1:
                return True
        else:
            last_sig = sig
            stable_count = 0

        if stop_event is not None:
            stop_event.wait(interval_seconds)
        else:
            time.sleep(interval_seconds)

    return os.path.exists(file_path)


class _LocationEventHandler(FileSystemEventHandler):
    """Bridges Watchdog events into the debounced queue without blocking the observer thread."""

    def __init__(self, watcher: LibraryWatcher, location_id: int, root_path: str) -> None:
        super().__init__()
        self._watcher = watcher
        self._location_id = location_id
        self._root_path = os.path.realpath(root_path)

    def _is_relevant(self, path: str) -> bool:
        if not path:
            return False
        name = os.path.basename(path)
        scanner = self._watcher.build_scanner()
        if scanner.exclude_hidden and name.startswith("."):
            return False
        # Check relative directory components against excluded names.
        try:
            rel = os.path.relpath(path, self._root_path)
            if not rel.startswith(".."):
                parts = rel.split(os.sep)[:-1]
                for part in parts:
                    if scanner.exclude_hidden and part.startswith("."):
                        return False
                    if part.lower() in scanner.excluded_dir_names:
                        return False
        except ValueError:
            return False
        return scanner.is_supported_file(name)

    def on_created(self, event: FileSystemEvent) -> None:
        if event.is_directory:
            return
        src = os.fsdecode(event.src_path)
        if self._is_relevant(src):
            self._watcher.enqueue_event("created", self._location_id, src)

    def on_modified(self, event: FileSystemEvent) -> None:
        if event.is_directory:
            return
        src = os.fsdecode(event.src_path)
        if self._is_relevant(src):
            self._watcher.enqueue_event("modified", self._location_id, src)

    def on_deleted(self, event: FileSystemEvent) -> None:
        if event.is_directory:
            return
        src = os.fsdecode(event.src_path)
        if self._is_relevant(src):
            self._watcher.enqueue_event("deleted", self._location_id, src)

    def on_moved(self, event: FileSystemEvent) -> None:
        src = os.fsdecode(event.src_path)
        dest = os.fsdecode(event.dest_path)
        if event.is_directory:
            # Directory renamed/moved: trigger lightweight location resync.
            self._watcher.schedule_location_resync(self._location_id, reason="directory_moved")
            return
        src_rel = self._is_relevant(src)
        dest_rel = self._is_relevant(dest)
        if src_rel and dest_rel:
            self._watcher.enqueue_event("moved", self._location_id, src, dest_path=dest)
        elif src_rel and not dest_rel:
            self._watcher.enqueue_event("deleted", self._location_id, src)
        elif dest_rel and not src_rel:
            self._watcher.enqueue_event("created", self._location_id, dest)


class LibraryWatcher:
    """Supervises Watchdog observers, event coalescing, health monitoring, and periodic resync."""

    def __init__(
        self,
        db: DatabaseManager,
        indexer: LibraryIndexer,
        config_getter: Callable[[], dict[str, Any]],
        event_callback: Callable[[str, dict[str, Any]], None] | None = None,
        resync_callback: Callable[[int, str], None] | None = None,
    ) -> None:
        self.db = db
        self.indexer = indexer
        self._config_getter = config_getter
        self._event_callback = event_callback
        self._resync_callback = resync_callback

        self._lock = threading.RLock()
        self._stop_event = threading.Event()
        self._wake_worker = threading.Event()
        self._running = False

        self._watched: dict[int, WatchedLocationState] = {}
        self._pending_events: dict[str, PendingWatcherEvent] = {}
        self._pending_resyncs: set[int] = set()
        self._inotify_warning: str | None = None
        self._last_resync_at: float = time.monotonic()

        self._worker_thread: threading.Thread | None = None
        self._monitor_thread: threading.Thread | None = None

    def build_scanner(self) -> MusicScanner:
        cfg = self._config_getter()
        return MusicScanner(
            supported_extensions=cfg.get("supported_extensions", []),
            excluded_directories=cfg.get("excluded_directories", []),
            exclude_hidden=bool(cfg.get("exclude_hidden_files", True)),
            follow_symlinks=bool(cfg.get("follow_symlinks", False)),
        )

    def _emit(self, event_name: str, payload: dict[str, Any]) -> None:
        if self._event_callback is not None:
            try:
                self._event_callback(event_name, payload)
            except Exception as exc:
                logger.debug("Erreur callback événement %s : %s", event_name, exc)

    def start(self) -> None:
        """Start watcher worker, monitor loop, and restore observers for configured locations."""
        with self._lock:
            if self._running:
                return
            self._stop_event.clear()
            self._running = True
            self._last_resync_at = time.monotonic()

            self._worker_thread = threading.Thread(
                target=self._event_worker_loop,
                name="musicotheque-watcher-worker",
                daemon=True,
            )
            self._monitor_thread = threading.Thread(
                target=self._monitor_loop,
                name="musicotheque-watcher-monitor",
                daemon=True,
            )
            self._worker_thread.start()
            self._monitor_thread.start()

        self.restore_all_watchers()
        logger.info("Surveillance automatique démarrée.")

    def stop(self) -> None:
        """Stop all observers and background threads cleanly."""
        with self._lock:
            if not self._running:
                return
            self._running = False
            self._stop_event.set()
            self._wake_worker.set()
            loc_ids = list(self._watched.keys())

        for loc_id in loc_ids:
            self.unwatch_location(loc_id)

        if self._worker_thread and self._worker_thread.is_alive():
            self._worker_thread.join(timeout=3.0)
        if self._monitor_thread and self._monitor_thread.is_alive():
            self._monitor_thread.join(timeout=3.0)

        logger.info("Surveillance automatique arrêtée.")

    def restore_all_watchers(self) -> None:
        """Restore Watchdog observers for all enabled, watch_enabled locations in SQLite."""
        cfg = self._config_getter()
        if not cfg.get("watcher", {}).get("enabled", True):
            logger.info("Surveillance automatique désactivée dans la configuration.")
            return

        with self.db.session() as session:
            from sqlalchemy import select

            locations = session.execute(
                select(ScanLocation).where(
                    ScanLocation.enabled.is_(True),
                    ScanLocation.watch_enabled.is_(True),
                )
            ).scalars().all()

        for location in locations:
            self.watch_location(location.id)

    def watch_location(self, location_id: int) -> bool:
        """Attach a Watchdog observer to a single ScanLocation."""
        cfg = self._config_getter()
        if not cfg.get("watcher", {}).get("enabled", True):
            return False

        with self.db.session() as session:
            location = session.get(ScanLocation, location_id)
            if location is None or not location.enabled or not location.watch_enabled:
                return False
            status, error_msg, current_dev = assess_location_status(location)
            loc_path = location.path

        if status != FileAvailability.PRESENT.value:
            self.indexer.mark_location_status(location_id, status, error_message=error_msg)
            with self._lock:
                state = self._watched.get(location_id) or WatchedLocationState(
                    location_id=location_id, path=loc_path
                )
                state.active = False
                state.status = status
                state.last_error = error_msg
                state.observer = None
                self._watched[location_id] = state
            self._emit(
                "watcher_event",
                {
                    "type": "location_unavailable",
                    "location_id": location_id,
                    "path": loc_path,
                    "status": status,
                    "error": error_msg,
                },
            )
            return False

        self.unwatch_location(location_id)

        state = WatchedLocationState(
            location_id=location_id,
            path=loc_path,
            status=FileAvailability.PRESENT.value,
        )
        try:
            observer = Observer()
            handler = _LocationEventHandler(self, location_id, loc_path)
            observer.schedule(handler, loc_path, recursive=True)
            observer.start()
            state.observer = observer
            state.active = True
            state.retries = 0
            state.last_error = None
            state.inotify_limit_hit = False
            self.indexer.mark_location_status(
                location_id,
                FileAvailability.PRESENT.value,
                error_message=None,
                device_id=current_dev,
            )
            with self._lock:
                self._watched[location_id] = state
            logger.info("Watcher actif sur : %s (location_id=%d)", loc_path, location_id)
            self._emit(
                "watcher_event",
                {
                    "type": "watcher_started",
                    "location_id": location_id,
                    "path": loc_path,
                },
            )
            return True
        except OSError as exc:
            is_inotify = exc.errno in (errno.ENOSPC, errno.EMFILE)
            if is_inotify:
                state.inotify_limit_hit = True
                state.last_error = INOTIFY_GUIDANCE
                self._inotify_warning = INOTIFY_GUIDANCE
                logger.error("Limite inotify atteinte pour %s : %s", loc_path, INOTIFY_GUIDANCE)
            else:
                state.last_error = str(exc)
                logger.error("Impossible de démarrer le watcher sur %s : %s", loc_path, exc)
            state.active = False
            with self._lock:
                self._watched[location_id] = state
            self._emit(
                "watcher_event",
                {
                    "type": "inotify_limit" if is_inotify else "watcher_error",
                    "location_id": location_id,
                    "path": loc_path,
                    "error": state.last_error,
                },
            )
            return False
        except Exception as exc:
            state.active = False
            state.last_error = str(exc)
            with self._lock:
                self._watched[location_id] = state
            logger.error("Erreur inattendue watcher sur %s : %s", loc_path, exc)
            return False

    def unwatch_location(self, location_id: int) -> None:
        with self._lock:
            state = self._watched.pop(location_id, None)
        if state and state.observer is not None:
            try:
                state.observer.stop()
                state.observer.join(timeout=2.0)
            except Exception as exc:
                logger.debug("Erreur arrêt observer location=%d : %s", location_id, exc)

    def enqueue_event(
        self,
        event_type: str,
        location_id: int,
        src_path: str,
        *,
        dest_path: str | None = None,
    ) -> None:
        """Coalesce rapid filesystem events per path before async processing."""
        now = time.monotonic()
        key = os.path.abspath(src_path)
        with self._lock:
            existing = self._pending_events.get(key)
            if existing is None:
                self._pending_events[key] = PendingWatcherEvent(
                    event_type=event_type,
                    location_id=location_id,
                    path=key,
                    dest_path=os.path.abspath(dest_path) if dest_path else None,
                    first_seen=now,
                    last_seen=now,
                )
            else:
                # Coalescing rules
                if event_type == "moved":
                    existing.event_type = "moved"
                    existing.dest_path = os.path.abspath(dest_path) if dest_path else None
                elif event_type == "deleted":
                    existing.event_type = "deleted"
                    existing.dest_path = None
                elif existing.event_type == "created" and event_type == "modified":
                    # Stay 'created' until first index completes.
                    pass
                else:
                    existing.event_type = event_type
                existing.last_seen = now
            self._wake_worker.set()

    def schedule_location_resync(self, location_id: int, *, reason: str = "manual") -> None:
        with self._lock:
            self._pending_resyncs.add(location_id)
            self._wake_worker.set()
        logger.debug("Resynchronisation planifiée pour location=%d (%s).", location_id, reason)

    def _event_worker_loop(self) -> None:
        while not self._stop_event.is_set():
            cfg = self._config_getter().get("watcher", {})
            debounce = float(cfg.get("debounce_seconds", 1.0))
            stability_interval = float(cfg.get("file_stability_interval_seconds", 0.4))
            stability_checks = int(cfg.get("file_stability_checks", 2))
            stability_timeout = float(cfg.get("file_stability_timeout_seconds", 30.0))

            ready_events: list[PendingWatcherEvent] = []
            resync_ids: list[int] = []
            now = time.monotonic()

            with self._lock:
                keys_to_pop = [
                    key for key, ev in self._pending_events.items() if (now - ev.last_seen) >= debounce
                ]
                for key in keys_to_pop:
                    ready_events.append(self._pending_events.pop(key))

                if self._pending_resyncs:
                    resync_ids = list(self._pending_resyncs)
                    self._pending_resyncs.clear()

                has_more = bool(self._pending_events)

            for ev in ready_events:
                if self._stop_event.is_set():
                    break
                self._process_event(
                    ev,
                    stability_interval=stability_interval,
                    stability_checks=stability_checks,
                    stability_timeout=stability_timeout,
                )

            for loc_id in resync_ids:
                if self._stop_event.is_set():
                    break
                self._trigger_resync(loc_id, "watcher_directory_change")

            if not has_more:
                self._wake_worker.wait(timeout=0.5)
                self._wake_worker.clear()
            else:
                self._stop_event.wait(timeout=min(0.2, debounce / 2.0))

    def _process_event(
        self,
        ev: PendingWatcherEvent,
        *,
        stability_interval: float,
        stability_checks: int,
        stability_timeout: float,
    ) -> None:
        try:
            with self.db.session() as session:
                location = session.get(ScanLocation, ev.location_id)
                if location is None or not location.enabled:
                    return
                loc_root = location.path

            if not is_within_directory(ev.path, loc_root) and ev.event_type != "deleted":
                return

            if ev.event_type in ("created", "modified"):
                if not wait_for_file_stable(
                    ev.path,
                    interval_seconds=stability_interval,
                    required_checks=stability_checks,
                    timeout_seconds=stability_timeout,
                    stop_event=self._stop_event,
                ):
                    return
                outcome = self.indexer.index_single_file(
                    ev.location_id,
                    ev.path,
                    force=(ev.event_type == "modified"),
                )
                self._emit(
                    "watcher_event",
                    {
                        "type": ev.event_type,
                        "location_id": ev.location_id,
                        "path": ev.path,
                        "outcome": outcome,
                    },
                )
                if outcome in ("added", "updated"):
                    self._emit(
                        "library_notification",
                        {
                            "action": outcome,
                            "path": ev.path,
                            "location_id": ev.location_id,
                        },
                    )
            elif ev.event_type == "deleted":
                # Before marking single file missing, verify the location itself didn't just disconnect!
                with self.db.session() as session:
                    location = session.get(ScanLocation, ev.location_id)
                    status, error_msg, _ = (
                        assess_location_status(location)
                        if location is not None
                        else (FileAvailability.DISCONNECTED.value, "Emplacement supprimé", None)
                    )
                if status != FileAvailability.PRESENT.value:
                    self.indexer.mark_location_status(ev.location_id, status, error_message=error_msg)
                    self._emit(
                        "watcher_event",
                        {
                            "type": "location_disconnected",
                            "location_id": ev.location_id,
                            "status": status,
                            "error": error_msg,
                        },
                    )
                    return

                marked = self.indexer.mark_file_missing(ev.path)
                self._emit(
                    "watcher_event",
                    {
                        "type": "deleted",
                        "location_id": ev.location_id,
                        "path": ev.path,
                        "outcome": "missing" if marked else "ignored",
                    },
                )
                if marked:
                    self._emit(
                        "library_notification",
                        {
                            "action": "missing",
                            "path": ev.path,
                            "location_id": ev.location_id,
                        },
                    )
            elif ev.event_type == "moved" and ev.dest_path:
                if not wait_for_file_stable(
                    ev.dest_path,
                    interval_seconds=stability_interval,
                    required_checks=stability_checks,
                    timeout_seconds=stability_timeout,
                    stop_event=self._stop_event,
                ):
                    return
                outcome = self.indexer.handle_file_moved(ev.location_id, ev.path, ev.dest_path)
                self._emit(
                    "watcher_event",
                    {
                        "type": "moved",
                        "location_id": ev.location_id,
                        "src_path": ev.path,
                        "dest_path": ev.dest_path,
                        "outcome": outcome,
                    },
                )
                self._emit(
                    "library_notification",
                    {
                        "action": outcome,
                        "path": ev.dest_path,
                        "old_path": ev.path,
                        "location_id": ev.location_id,
                    },
                )
        except Exception as exc:
            logger.error("Erreur traitement événement watcher (%s %s) : %s", ev.event_type, ev.path, exc)

    def _trigger_resync(self, location_id: int, reason: str) -> None:
        if self._resync_callback is not None:
            self._resync_callback(location_id, reason)
        else:
            scanner = self.build_scanner()
            self.indexer.scan_location(location_id, scanner, full_rebuild=False)

    def check_locations_health_once(self) -> list[dict[str, Any]]:
        """Check every enabled location for disconnects, reconnects, or crashed observers."""
        changes: list[dict[str, Any]] = []
        cfg_w = self._config_getter().get("watcher", {})
        max_retries = int(cfg_w.get("restart_max_retries", 5))
        watcher_enabled = bool(cfg_w.get("enabled", True))

        with self.db.session() as session:
            from sqlalchemy import select

            locations = session.execute(
                select(ScanLocation).where(ScanLocation.enabled.is_(True))
            ).scalars().all()

        for location in locations:
            prev_status = location.status
            new_status, error_msg, current_dev = assess_location_status(location)

            if new_status != prev_status:
                logger.info(
                    "Transition état emplacement '%s' (id=%d) : %s -> %s",
                    location.path,
                    location.id,
                    prev_status,
                    new_status,
                )
                affected = self.indexer.mark_location_status(
                    location.id,
                    new_status,
                    error_message=error_msg,
                    device_id=current_dev,
                )
                change = {
                    "location_id": location.id,
                    "path": location.path,
                    "previous_status": prev_status,
                    "status": new_status,
                    "affected_tracks": affected,
                    "error": error_msg,
                }
                changes.append(change)

                if new_status == FileAvailability.PRESENT.value:
                    # Drive reconnected! Restore watcher and trigger incremental resync.
                    self._emit("watcher_event", {"type": "location_reconnected", **change})
                    self._emit("library_notification", {"action": "reconnected", **change})
                    if watcher_enabled and location.watch_enabled:
                        self.watch_location(location.id)
                    self._trigger_resync(location.id, "reconnected")
                else:
                    # Disconnected or inaccessible: preserve index, stop observer cleanly.
                    self.unwatch_location(location.id)
                    self._emit("watcher_event", {"type": "location_disconnected", **change})
                    self._emit("library_notification", {"action": "unavailable", **change})
                continue

            # If location is present and watch_enabled, verify observer thread is alive.
            if (
                new_status == FileAvailability.PRESENT.value
                and watcher_enabled
                and location.watch_enabled
            ):
                with self._lock:
                    state = self._watched.get(location.id)
                observer_alive = (
                    state is not None
                    and state.observer is not None
                    and state.observer.is_alive()
                )
                if not observer_alive:
                    if state and state.inotify_limit_hit:
                        continue
                    if state is not None and state.retries >= max_retries:
                        continue
                    retries = (state.retries + 1) if state else 1
                    logger.warning(
                        "Redémarrage du watcher pour '%s' (tentative %d/%d)...",
                        location.path,
                        retries,
                        max_retries,
                    )
                    started = self.watch_location(location.id)
                    with self._lock:
                        new_state = self._watched.get(location.id)
                        if new_state is not None and not started:
                            new_state.retries = retries

        return changes

    def _monitor_loop(self) -> None:
        while not self._stop_event.is_set():
            cfg_w = self._config_getter().get("watcher", {})
            disconnect_interval = max(2.0, float(cfg_w.get("disconnect_check_interval_seconds", 10)))
            resync_interval = float(cfg_w.get("resync_interval_seconds", 300))

            self._stop_event.wait(timeout=disconnect_interval)
            if self._stop_event.is_set():
                break

            try:
                self.check_locations_health_once()
            except Exception as exc:
                logger.error("Erreur vérification disponibilité emplacements : %s", exc)

            # Periodic incremental resync across enabled present locations.
            if resync_interval > 0 and (time.monotonic() - self._last_resync_at) >= resync_interval:
                self._last_resync_at = time.monotonic()
                try:
                    with self.db.session() as session:
                        from sqlalchemy import select

                        loc_ids = session.execute(
                            select(ScanLocation.id).where(
                                ScanLocation.enabled.is_(True),
                                ScanLocation.status == FileAvailability.PRESENT.value,
                            )
                        ).scalars().all()
                    for loc_id in loc_ids:
                        if self._stop_event.is_set():
                            break
                        self._trigger_resync(loc_id, "periodic_resync")
                except Exception as exc:
                    logger.error("Erreur resynchronisation périodique : %s", exc)

    def get_status(self) -> dict[str, Any]:
        with self._lock:
            locations_info = [
                {
                    "location_id": st.location_id,
                    "path": st.path,
                    "active": bool(st.active and st.observer and st.observer.is_alive()),
                    "status": st.status,
                    "inotify_limit_hit": st.inotify_limit_hit,
                    "retries": st.retries,
                    "last_error": st.last_error,
                }
                for st in self._watched.values()
            ]
            pending_count = len(self._pending_events)
            return {
                "running": self._running,
                "pending_events": pending_count,
                "inotify_warning": self._inotify_warning,
                "watched_locations": locations_info,
            }

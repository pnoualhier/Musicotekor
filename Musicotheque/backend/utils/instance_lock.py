"""Single-backend guard: one Musicotekor backend per SQLite database.

Uses ``fcntl.flock`` on a small lock file next to the database. The kernel releases the
lock when the process exits, including after a crash or ``kill -9``: a stale lock file
never blocks the next start. The file is never deleted (deleting it would race with a
starting instance); it only holds the PID of the current owner, for diagnostics.
"""

from __future__ import annotations

import fcntl
import os
from pathlib import Path


class InstanceAlreadyRunning(RuntimeError):
    """Another backend already holds the lock for this database."""

    def __init__(self, lock_path: Path, owner_pid: str) -> None:
        self.lock_path = lock_path
        self.owner_pid = owner_pid
        who = f" (PID {owner_pid})" if owner_pid else ""
        super().__init__(
            f"Un backend Musicotekor utilise déjà cette bibliothèque{who}. "
            f"Un seul backend peut ouvrir la base à la fois (verrou : {lock_path})."
        )


class InstanceLock:
    def __init__(self, lock_path: Path) -> None:
        self.path = Path(lock_path)
        self._fd: int | None = None

    def acquire(self) -> "InstanceLock":
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(self.path, os.O_RDWR | os.O_CREAT, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            try:
                owner = os.pread(fd, 32, 0).decode("ascii", "ignore").strip()
            finally:
                os.close(fd)
            raise InstanceAlreadyRunning(self.path, owner) from None
        os.ftruncate(fd, 0)
        os.pwrite(fd, f"{os.getpid()}\n".encode("ascii"), 0)
        self._fd = fd
        return self

    def release(self) -> None:
        if self._fd is not None:
            try:
                fcntl.flock(self._fd, fcntl.LOCK_UN)
            finally:
                os.close(self._fd)
                self._fd = None

    def __enter__(self) -> "InstanceLock":
        return self.acquire()

    def __exit__(self, *_exc: object) -> None:
        self.release()


def lock_path_for_database(db_path: Path) -> Path:
    return Path(str(db_path) + ".lock")

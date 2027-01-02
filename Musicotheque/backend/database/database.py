"""SQLite engine, WAL concurrency settings, and session management."""

from __future__ import annotations

import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.orm import Session, sessionmaker

from ..utils.logger import get_logger
from ..utils.paths import get_database_path
from ..utils.text_fold import fold_text, shuffle_key
from .migrations.migrator import run_migrations

logger = get_logger("database")


def _configure_sqlite_pragmas(dbapi_connection, _connection_record) -> None:
    dbapi_connection.create_function("mq_fold", 1, fold_text, deterministic=True)
    dbapi_connection.create_function("mq_shuffle", 2, shuffle_key, deterministic=True)
    cursor = dbapi_connection.cursor()
    try:
        cursor.execute("PRAGMA foreign_keys = ON;")
        cursor.execute("PRAGMA journal_mode = WAL;")
        cursor.execute("PRAGMA synchronous = NORMAL;")
        cursor.execute("PRAGMA busy_timeout = 5000;")
        cursor.execute("PRAGMA temp_store = MEMORY;")
    finally:
        cursor.close()


class DatabaseManager:
    """Manages a thread-safe SQLAlchemy SQLite engine and session lifecycle."""

    def __init__(self, db_path: Path | str | None = None) -> None:
        self.db_path = Path(db_path) if db_path is not None else get_database_path()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._write_lock = threading.RLock()
        self.fts_ready = False  # set by initialize(): full-text search or plain LIKE

        sqlite_url = f"sqlite:///{self.db_path}"
        self.engine: Engine = create_engine(
            sqlite_url,
            future=True,
            pool_pre_ping=True,
            connect_args={
                "check_same_thread": False,
                "timeout": 30.0,
            },
        )
        event.listen(self.engine, "connect", _configure_sqlite_pragmas)

        self.SessionLocal = sessionmaker(
            bind=self.engine,
            class_=Session,
            autoflush=False,
            autocommit=False,
            expire_on_commit=False,
        )

    def initialize(self) -> list[dict]:
        """Run pending migrations and verify database health."""
        from ..core import search_index

        executed = run_migrations(self.engine)
        with self._write_lock:
            self.fts_ready = search_index.ensure(self.engine)
        with self.engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        logger.info("Base SQLite prête : %s", self.db_path)
        return executed

    @contextmanager
    def session(self, *, write: bool = False) -> Iterator[Session]:
        """Yield a transactional SQLAlchemy session with automatic rollback on failure."""
        if write:
            with self._write_lock:
                sess = self.SessionLocal()
                try:
                    yield sess
                    sess.commit()
                except Exception:
                    sess.rollback()
                    raise
                finally:
                    sess.close()
        else:
            sess = self.SessionLocal()
            try:
                yield sess
            except Exception:
                sess.rollback()
                raise
            finally:
                sess.close()

    def dispose(self) -> None:
        self.engine.dispose()

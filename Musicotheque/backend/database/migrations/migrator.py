"""Lightweight transactional SQLite migration runner."""

from __future__ import annotations

import importlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Engine

from ...utils.logger import get_logger
from ..backup import backup_sqlite_file

logger = get_logger("database.migrations")


class MigrationError(RuntimeError):
    """A schema migration could not be applied; the message says what state the database is in."""

MIGRATION_MODULES = (
    "backend.database.migrations.001_initial",
    "backend.database.migrations.002_favorites",
    "backend.database.migrations.003_culture",
    "backend.database.migrations.004_discovery",
    "backend.database.migrations.005_core_consolidation",
    "backend.database.migrations.006_replaygain_and_artist_images",
    "backend.database.migrations.007_search_index",
    "backend.database.migrations.008_lyrics_presence",
)


def _ensure_migrations_table(engine: Engine) -> None:
    with engine.begin() as conn:
        conn.exec_driver_sql(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version INTEGER PRIMARY KEY,
                name VARCHAR(256) NOT NULL,
                applied_at DATETIME NOT NULL
            )
            """
        )


def get_applied_versions(engine: Engine) -> set[int]:
    _ensure_migrations_table(engine)
    with engine.connect() as conn:
        rows = conn.execute(text("SELECT version FROM schema_migrations")).fetchall()
        return {int(row[0]) for row in rows}


def run_migrations(engine: Engine) -> list[dict[str, Any]]:
    """Run all pending schema migrations in order inside transactions."""
    applied = get_applied_versions(engine)
    pending: list[tuple[int, str, Any]] = []

    for module_path in MIGRATION_MODULES:
        module = importlib.import_module(module_path)
        version = int(module.VERSION)
        name = str(module.NAME)
        if version not in applied:
            pending.append((version, name, module))

    if not pending:
        return []

    # Safety backup before migrating an existing database. It is a precondition: if it cannot
    # be made, no migration runs and the database is left exactly as it was.
    db_file = engine.url.database
    backup_path: str | None = None
    if applied and db_file and db_file != ":memory:":
        target_version = pending[-1][0]
        try:
            info = backup_sqlite_file(Path(db_file), label=f"pre-migration-{target_version:03d}")
            backup_path = info["path"] if info else None
        except Exception as exc:
            raise MigrationError(
                f"Sauvegarde de sécurité impossible avant la mise à jour de la base ({exc}). "
                f"Aucune migration n'a été appliquée : la base {db_file} est intacte. "
                "Vérifiez l'espace disque et les droits du dossier de sauvegardes."
            ) from exc

    executed: list[dict[str, Any]] = []
    for version, name, module in pending:
        logger.info("Application de la migration %03d (%s)...", version, name)
        try:
            _apply_one(engine, version, name, module)
        except Exception as exc:
            done = ", ".join(f"{e['version']:03d}" for e in executed) or "aucune"
            raise MigrationError(
                f"Échec de la migration {version:03d} ({name}) : {exc}. "
                f"Cette migration a été annulée (transaction SQLite). Migrations appliquées avant l'échec : {done}. "
                + (f"Sauvegarde d'avant mise à jour : {backup_path}." if backup_path else "")
            ) from exc
        executed.append({"version": version, "name": name})
        logger.info("Migration %03d appliquée avec succès.", version)

    return executed


def _apply_one(engine: Engine, version: int, name: str, module: Any) -> None:
    """Apply one migration and record it, atomically (rolled back as a whole on failure)."""
    with engine.begin() as conn:
        if conn.dialect.name == "sqlite":
            # Python's sqlite3 driver does not open a transaction before DDL (CREATE/ALTER),
            # which would then be committed immediately and survive a failed migration.
            # An explicit BEGIN makes the whole migration atomic.
            conn.exec_driver_sql("BEGIN")
        module.upgrade(conn)
        conn.execute(
            text(
                "INSERT INTO schema_migrations (version, name, applied_at) "
                "VALUES (:version, :name, :applied_at)"
            ),
            {"version": version, "name": name, "applied_at": datetime.now(timezone.utc).isoformat()},
        )

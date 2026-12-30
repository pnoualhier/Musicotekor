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

MIGRATION_MODULES = (
    "backend.database.migrations.001_initial",
    "backend.database.migrations.002_favorites",
    "backend.database.migrations.003_culture",
    "backend.database.migrations.004_discovery",
    "backend.database.migrations.005_core_consolidation",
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

    # Create a safety backup automatically before migrating an existing populated database.
    db_file = engine.url.database
    if applied and db_file and db_file != ":memory:":
        try:
            target_version = pending[-1][0]
            backup_sqlite_file(Path(db_file), label=f"pre-migration-{target_version:03d}")
        except Exception as exc:
            logger.warning("Sauvegarde pré-migration ignorée (non bloquante) : %s", exc)

    executed: list[dict[str, Any]] = []
    for version, name, module in pending:
        logger.info("Application de la migration %03d (%s)...", version, name)
        with engine.begin() as conn:
            module.upgrade(conn)
            conn.execute(
                text(
                    "INSERT INTO schema_migrations (version, name, applied_at) "
                    "VALUES (:version, :name, :applied_at)"
                ),
                {
                    "version": version,
                    "name": name,
                    "applied_at": datetime.now(timezone.utc).isoformat(),
                },
            )
        executed.append({"version": version, "name": name})
        logger.info("Migration %03d appliquée avec succès.", version)

    return executed


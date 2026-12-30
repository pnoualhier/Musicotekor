"""Lightweight transactional SQLite migration runner."""

from __future__ import annotations

import importlib
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import Engine

from ...utils.logger import get_logger

logger = get_logger("database.migrations")

MIGRATION_MODULES = (
    "backend.database.migrations.001_initial",
    "backend.database.migrations.002_favorites",
    "backend.database.migrations.003_culture",
    "backend.database.migrations.004_discovery",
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
    executed: list[dict[str, Any]] = []

    for module_path in MIGRATION_MODULES:
        module = importlib.import_module(module_path)
        version = int(module.VERSION)
        name = str(module.NAME)
        if version in applied:
            continue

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

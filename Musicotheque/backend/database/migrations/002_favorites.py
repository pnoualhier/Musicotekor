"""Add persistent favorites flag to tracks table (migration 002)."""

from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.engine import Connection

VERSION = 2
NAME = "002_add_track_favorites"


def upgrade(conn: Connection) -> None:
    cols = {
        row[1]
        for row in conn.execute(text("PRAGMA table_info(tracks)")).fetchall()
    }
    if "is_favorite" not in cols:
        conn.exec_driver_sql(
            "ALTER TABLE tracks ADD COLUMN is_favorite BOOLEAN NOT NULL DEFAULT 0"
        )
    conn.exec_driver_sql(
        "CREATE INDEX IF NOT EXISTS ix_tracks_is_favorite ON tracks (is_favorite)"
    )

"""Migration 008: which tracks have local lyrics (cache, used by smart playlists)."""

from __future__ import annotations

from sqlalchemy.engine import Connection

VERSION = 8
NAME = "lyrics_presence"

STATEMENTS: tuple[str, ...] = (
    """
    CREATE TABLE IF NOT EXISTS track_lyrics_presence (
        track_id INTEGER PRIMARY KEY REFERENCES tracks(id) ON DELETE CASCADE,
        in_tags BOOLEAN NOT NULL,
        in_file BOOLEAN NOT NULL,
        sidecar_stamp VARCHAR(128),
        file_size INTEGER NOT NULL,
        file_mtime REAL NOT NULL
    )
    """,
)


def upgrade(conn: Connection) -> None:
    """Only adds a table: no existing row is read, changed or removed."""
    for sql in STATEMENTS:
        conn.exec_driver_sql(sql)

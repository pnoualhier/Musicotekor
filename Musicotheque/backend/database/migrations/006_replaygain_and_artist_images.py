"""Migration 006: ReplayGain values read from tags, and deduced artist images (both are caches)."""

from __future__ import annotations

from sqlalchemy.engine import Connection

VERSION = 6
NAME = "replaygain_and_artist_images"

STATEMENTS: tuple[str, ...] = (
    """
    CREATE TABLE IF NOT EXISTS track_replaygain (
        track_id INTEGER PRIMARY KEY REFERENCES tracks(id) ON DELETE CASCADE,
        track_gain_db REAL,
        track_peak REAL,
        album_gain_db REAL,
        album_peak REAL,
        file_size INTEGER NOT NULL,
        file_mtime REAL NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS artist_images (
        artist_id INTEGER PRIMARY KEY REFERENCES artists(id) ON DELETE CASCADE,
        source VARCHAR(16) NOT NULL,
        file_path VARCHAR(4096),
        album_id INTEGER REFERENCES albums(id) ON DELETE SET NULL,
        computed_at DATETIME NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_artist_images_album_id ON artist_images (album_id)",
)


def upgrade(conn: Connection) -> None:
    """Only adds tables: no existing row is read, changed or removed."""
    for sql in STATEMENTS:
        conn.exec_driver_sql(sql)

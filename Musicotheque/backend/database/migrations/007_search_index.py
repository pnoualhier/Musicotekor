"""Migration 007: full-text search index (FTS5) and indexes used by sorted lists."""

from __future__ import annotations

from sqlalchemy.engine import Connection

from ...core import search_index

VERSION = 7
NAME = "search_index"

STATEMENTS = (
    "CREATE INDEX IF NOT EXISTS ix_tracks_indexed_at ON tracks (indexed_at)",
    "CREATE INDEX IF NOT EXISTS ix_tracks_last_played_at ON tracks (last_played_at)",
    "CREATE INDEX IF NOT EXISTS ix_tracks_album_artist_id ON tracks (album_artist_id)",
)


def upgrade(conn: Connection) -> None:
    """Adds indexes only. Without FTS5 the search index is skipped; it is created by
    ``search_index.ensure()`` if the database is later opened with a SQLite that has it."""
    for sql in STATEMENTS:
        conn.exec_driver_sql(sql)
    if search_index.supported(conn):
        search_index.create_and_fill(conn)

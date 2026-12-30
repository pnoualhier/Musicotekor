"""Migration 005: Core consolidation (extended metadata, relative_path, cover status, scan metrics)."""

from __future__ import annotations

from sqlalchemy.engine import Connection

VERSION = 5
NAME = "core_consolidation_metadata_and_scan_metrics"

TRACK_COLUMNS: tuple[tuple[str, str], ...] = (
    ("relative_path", "VARCHAR(4096)"),
    ("track_total", "INTEGER"),
    ("composer", "VARCHAR(512)"),
    ("author", "VARCHAR(512)"),
    ("comment", "TEXT"),
    ("musicbrainz_track_id", "VARCHAR(64)"),
    ("musicbrainz_album_id", "VARCHAR(64)"),
    ("musicbrainz_artist_id", "VARCHAR(64)"),
    ("isrc", "VARCHAR(32)"),
    ("has_cover", "BOOLEAN"),
    ("cover_source", "VARCHAR(32)"),
)

SCAN_HISTORY_COLUMNS: tuple[tuple[str, str], ...] = (
    ("files_skipped", "INTEGER NOT NULL DEFAULT 0"),
    ("duration_seconds", "REAL"),
)

INDEX_STATEMENTS: tuple[str, ...] = (
    "CREATE INDEX IF NOT EXISTS ix_tracks_isrc ON tracks (isrc)",
    "CREATE INDEX IF NOT EXISTS ix_tracks_has_cover ON tracks (has_cover)",
    "CREATE INDEX IF NOT EXISTS ix_tracks_year ON tracks (year)",
    "CREATE INDEX IF NOT EXISTS ix_tracks_duration ON tracks (duration_seconds)",
    "CREATE INDEX IF NOT EXISTS ix_tracks_mb_track ON tracks (musicbrainz_track_id)",
)


def _existing_columns(conn: Connection, table_name: str) -> set[str]:
    rows = conn.exec_driver_sql(f"PRAGMA table_info({table_name})").fetchall()
    return {str(row[1]) for row in rows}


def upgrade(conn: Connection) -> None:
    """Add extended Core columns and indexes idempotently without losing existing data."""
    track_cols = _existing_columns(conn, "tracks")
    for col_name, col_type in TRACK_COLUMNS:
        if col_name not in track_cols:
            conn.exec_driver_sql(f"ALTER TABLE tracks ADD COLUMN {col_name} {col_type}")

    scan_cols = _existing_columns(conn, "scan_history")
    for col_name, col_type in SCAN_HISTORY_COLUMNS:
        if col_name not in scan_cols:
            conn.exec_driver_sql(f"ALTER TABLE scan_history ADD COLUMN {col_name} {col_type}")

    for sql in INDEX_STATEMENTS:
        conn.exec_driver_sql(sql)

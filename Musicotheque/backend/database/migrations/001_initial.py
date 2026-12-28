"""Initial SQLite schema migration (version 001)."""

from __future__ import annotations

from sqlalchemy.engine import Connection

VERSION = 1
NAME = "001_initial_schema"

STATEMENTS = [
    """
    CREATE TABLE IF NOT EXISTS artists (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name VARCHAR(512) NOT NULL,
        normalized_name VARCHAR(512) NOT NULL UNIQUE,
        created_at DATETIME NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_artists_normalized_name ON artists (normalized_name)",
    """
    CREATE TABLE IF NOT EXISTS albums (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title VARCHAR(512) NOT NULL,
        normalized_title VARCHAR(512) NOT NULL,
        artist_id INTEGER NULL REFERENCES artists(id) ON DELETE SET NULL,
        year INTEGER NULL,
        created_at DATETIME NOT NULL,
        CONSTRAINT uq_album_title_artist UNIQUE (normalized_title, artist_id)
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_albums_normalized_title ON albums (normalized_title)",
    "CREATE INDEX IF NOT EXISTS ix_albums_artist_id ON albums (artist_id)",
    "CREATE INDEX IF NOT EXISTS ix_albums_year ON albums (year)",
    "CREATE INDEX IF NOT EXISTS ix_albums_title_year ON albums (normalized_title, year)",
    """
    CREATE TABLE IF NOT EXISTS genres (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name VARCHAR(256) NOT NULL,
        normalized_name VARCHAR(256) NOT NULL UNIQUE,
        created_at DATETIME NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_genres_normalized_name ON genres (normalized_name)",
    """
    CREATE TABLE IF NOT EXISTS scan_locations (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        path VARCHAR(4096) NOT NULL UNIQUE,
        label VARCHAR(256) NULL,
        enabled BOOLEAN NOT NULL DEFAULT 1,
        watch_enabled BOOLEAN NOT NULL DEFAULT 1,
        status VARCHAR(32) NOT NULL DEFAULT 'present',
        mount_point VARCHAR(4096) NULL,
        device_id INTEGER NULL,
        is_removable BOOLEAN NOT NULL DEFAULT 0,
        last_error TEXT NULL,
        last_scanned_at DATETIME NULL,
        last_seen_at DATETIME NULL,
        created_at DATETIME NOT NULL,
        updated_at DATETIME NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_scan_locations_enabled ON scan_locations (enabled)",
    "CREATE INDEX IF NOT EXISTS ix_scan_locations_status ON scan_locations (status)",
    """
    CREATE TABLE IF NOT EXISTS tracks (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        location_id INTEGER NOT NULL REFERENCES scan_locations(id) ON DELETE CASCADE,
        file_path VARCHAR(4096) NOT NULL UNIQUE,
        filename VARCHAR(1024) NOT NULL,
        file_format VARCHAR(32) NOT NULL,
        file_size INTEGER NOT NULL DEFAULT 0,
        file_mtime REAL NOT NULL DEFAULT 0.0,
        content_hash VARCHAR(128) NULL,
        title VARCHAR(1024) NOT NULL,
        artist_id INTEGER NULL REFERENCES artists(id) ON DELETE SET NULL,
        album_artist_id INTEGER NULL REFERENCES artists(id) ON DELETE SET NULL,
        album_id INTEGER NULL REFERENCES albums(id) ON DELETE SET NULL,
        genre_id INTEGER NULL REFERENCES genres(id) ON DELETE SET NULL,
        year INTEGER NULL,
        track_number INTEGER NULL,
        disc_number INTEGER NULL,
        duration_seconds REAL NULL,
        bitrate_kbps INTEGER NULL,
        sample_rate_hz INTEGER NULL,
        channels INTEGER NULL,
        metadata_error TEXT NULL,
        availability VARCHAR(32) NOT NULL DEFAULT 'present',
        play_count INTEGER NOT NULL DEFAULT 0,
        last_played_at DATETIME NULL,
        indexed_at DATETIME NOT NULL,
        updated_at DATETIME NOT NULL,
        missing_since DATETIME NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_tracks_location_id ON tracks (location_id)",
    "CREATE INDEX IF NOT EXISTS ix_tracks_filename ON tracks (filename)",
    "CREATE INDEX IF NOT EXISTS ix_tracks_file_format ON tracks (file_format)",
    "CREATE INDEX IF NOT EXISTS ix_tracks_content_hash ON tracks (content_hash)",
    "CREATE INDEX IF NOT EXISTS ix_tracks_artist_id ON tracks (artist_id)",
    "CREATE INDEX IF NOT EXISTS ix_tracks_album_id ON tracks (album_id)",
    "CREATE INDEX IF NOT EXISTS ix_tracks_genre_id ON tracks (genre_id)",
    "CREATE INDEX IF NOT EXISTS ix_tracks_year ON tracks (year)",
    "CREATE INDEX IF NOT EXISTS ix_tracks_availability ON tracks (availability)",
    "CREATE INDEX IF NOT EXISTS ix_tracks_availability_location ON tracks (availability, location_id)",
    "CREATE INDEX IF NOT EXISTS ix_tracks_artist_album ON tracks (artist_id, album_id)",
    "CREATE INDEX IF NOT EXISTS ix_tracks_title_lower ON tracks (title)",
    "CREATE INDEX IF NOT EXISTS ix_tracks_size_mtime ON tracks (file_size, file_mtime)",
    """
    CREATE TABLE IF NOT EXISTS playlists (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name VARCHAR(256) NOT NULL UNIQUE,
        description TEXT NULL,
        created_at DATETIME NOT NULL,
        updated_at DATETIME NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS playlist_tracks (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        playlist_id INTEGER NOT NULL REFERENCES playlists(id) ON DELETE CASCADE,
        track_id INTEGER NOT NULL REFERENCES tracks(id) ON DELETE CASCADE,
        position INTEGER NOT NULL,
        added_at DATETIME NOT NULL,
        CONSTRAINT uq_playlist_position UNIQUE (playlist_id, position)
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_playlist_tracks_playlist_id ON playlist_tracks (playlist_id)",
    "CREATE INDEX IF NOT EXISTS ix_playlist_tracks_track_id ON playlist_tracks (track_id)",
    "CREATE INDEX IF NOT EXISTS ix_playlist_tracks_playlist_track ON playlist_tracks (playlist_id, track_id)",
    """
    CREATE TABLE IF NOT EXISTS scan_history (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        location_id INTEGER NULL REFERENCES scan_locations(id) ON DELETE SET NULL,
        scan_type VARCHAR(32) NOT NULL DEFAULT 'incremental',
        status VARCHAR(32) NOT NULL DEFAULT 'running',
        started_at DATETIME NOT NULL,
        finished_at DATETIME NULL,
        files_discovered INTEGER NOT NULL DEFAULT 0,
        files_added INTEGER NOT NULL DEFAULT 0,
        files_updated INTEGER NOT NULL DEFAULT 0,
        files_unchanged INTEGER NOT NULL DEFAULT 0,
        files_missing INTEGER NOT NULL DEFAULT 0,
        errors_count INTEGER NOT NULL DEFAULT 0,
        error_summary TEXT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_scan_history_location_id ON scan_history (location_id)",
    "CREATE INDEX IF NOT EXISTS ix_scan_history_status ON scan_history (status)",
    """
    CREATE TABLE IF NOT EXISTS application_settings (
        key VARCHAR(128) PRIMARY KEY,
        value_json TEXT NOT NULL,
        description TEXT NULL,
        updated_at DATETIME NOT NULL
    )
    """,
]


def upgrade(conn: Connection) -> None:
    """Apply initial schema migration idempotently."""
    for statement in STATEMENTS:
        conn.exec_driver_sql(statement)

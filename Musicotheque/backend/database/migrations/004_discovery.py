"""Migration 004: Discovery tables (listening history, smart playlists, radios, prefs, cache, games)."""

from __future__ import annotations

from sqlalchemy.engine import Connection

VERSION = 4
NAME = "discovery_history_radios_smart_playlists_games"

STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS listening_history (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        track_id INTEGER NOT NULL REFERENCES tracks(id) ON DELETE CASCADE,
        started_at DATETIME NOT NULL,
        ended_at DATETIME,
        listened_seconds REAL NOT NULL DEFAULT 0.0,
        duration_seconds REAL,
        end_position_seconds REAL NOT NULL DEFAULT 0.0,
        source VARCHAR(64) NOT NULL DEFAULT 'library',
        status VARCHAR(32) NOT NULL DEFAULT 'interrupted',
        is_significant BOOLEAN NOT NULL DEFAULT 0,
        excluded_from_stats BOOLEAN NOT NULL DEFAULT 0
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_listening_history_track ON listening_history (track_id)",
    "CREATE INDEX IF NOT EXISTS ix_listening_history_started ON listening_history (started_at)",
    "CREATE INDEX IF NOT EXISTS ix_listening_history_sig_excl ON listening_history (is_significant, excluded_from_stats)",
    "CREATE INDEX IF NOT EXISTS ix_listening_history_source ON listening_history (source)",
    """
    CREATE TABLE IF NOT EXISTS smart_playlists (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name VARCHAR(256) NOT NULL UNIQUE,
        description TEXT,
        icon VARCHAR(64),
        is_preset BOOLEAN NOT NULL DEFAULT 0,
        rules_json TEXT NOT NULL,
        sort_by VARCHAR(64) NOT NULL DEFAULT 'title',
        sort_dir VARCHAR(8) NOT NULL DEFAULT 'asc',
        limit_count INTEGER NOT NULL DEFAULT 100,
        created_at DATETIME NOT NULL,
        updated_at DATETIME NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS track_discovery_prefs (
        track_id INTEGER PRIMARY KEY REFERENCES tracks(id) ON DELETE CASCADE,
        rating INTEGER,
        mood_tags_json TEXT,
        radio_excluded BOOLEAN NOT NULL DEFAULT 0,
        exclude_from_stats BOOLEAN NOT NULL DEFAULT 0,
        notes TEXT,
        updated_at DATETIME NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_track_discovery_prefs_excluded ON track_discovery_prefs (radio_excluded, exclude_from_stats)",
    """
    CREATE TABLE IF NOT EXISTS radio_sessions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name VARCHAR(256) NOT NULL,
        radio_type VARCHAR(32) NOT NULL,
        seed_json TEXT NOT NULL,
        queue_ids_json TEXT NOT NULL,
        current_index INTEGER NOT NULL DEFAULT 0,
        recent_track_ids_json TEXT,
        excluded_track_ids_json TEXT,
        is_active BOOLEAN NOT NULL DEFAULT 1,
        created_at DATETIME NOT NULL,
        updated_at DATETIME NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_radio_sessions_active ON radio_sessions (is_active, updated_at)",
    """
    CREATE TABLE IF NOT EXISTS discovery_cache (
        cache_key VARCHAR(128) PRIMARY KEY,
        payload_json TEXT NOT NULL,
        computed_at DATETIME NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS game_sessions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        game_type VARCHAR(32) NOT NULL,
        difficulty VARCHAR(32) NOT NULL DEFAULT 'medium',
        score INTEGER NOT NULL DEFAULT 0,
        max_score INTEGER NOT NULL DEFAULT 0,
        correct_count INTEGER NOT NULL DEFAULT 0,
        attempts_count INTEGER NOT NULL DEFAULT 0,
        details_json TEXT,
        started_at DATETIME NOT NULL,
        completed_at DATETIME
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_game_sessions_type ON game_sessions (game_type, completed_at)",
    """
    CREATE TABLE IF NOT EXISTS discovery_goals (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        code VARCHAR(64) NOT NULL UNIQUE,
        title VARCHAR(256) NOT NULL,
        description TEXT,
        target_value INTEGER NOT NULL DEFAULT 1,
        current_value INTEGER NOT NULL DEFAULT 0,
        unlocked_at DATETIME,
        updated_at DATETIME NOT NULL
    )
    """,
)


def upgrade(conn: Connection) -> None:
    """Create Discovery tables and indexes idempotently."""
    for sql in STATEMENTS:
        conn.exec_driver_sql(sql)

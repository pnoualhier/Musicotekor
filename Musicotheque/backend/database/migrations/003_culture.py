"""Migration 003: Cultural catalog tables (Chansonor), provenance, media attribution, and local library links."""

from __future__ import annotations

from sqlalchemy.engine import Connection

VERSION = 3
NAME = "culture_catalog_and_links"

STATEMENTS = (
    """
    CREATE TABLE IF NOT EXISTS culture_artists (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        source_project VARCHAR(64) NOT NULL DEFAULT 'Chansonor',
        source_id VARCHAR(256) NOT NULL,
        name VARCHAR(512) NOT NULL,
        normalized_name VARCHAR(512) NOT NULL,
        aliases_json TEXT,
        entity_type VARCHAR(32) NOT NULL DEFAULT 'artist',
        years_active VARCHAR(128),
        birth_year INTEGER,
        death_year INTEGER,
        region VARCHAR(256),
        country VARCHAR(128),
        styles_json TEXT,
        tagline TEXT,
        biography TEXT,
        historical_context TEXT,
        influences_json TEXT,
        wikidata_id VARCHAR(64),
        musicbrainz_id VARCHAR(64),
        portrait_status VARCHAR(64) NOT NULL DEFAULT 'none',
        verification_status VARCHAR(64) NOT NULL DEFAULT 'catalog',
        source_url VARCHAR(1024),
        license_note TEXT,
        content_hash VARCHAR(64),
        imported_at DATETIME NOT NULL,
        updated_at DATETIME NOT NULL,
        UNIQUE(source_project, source_id)
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_culture_artists_norm ON culture_artists (normalized_name)",
    "CREATE INDEX IF NOT EXISTS ix_culture_artists_wikidata ON culture_artists (wikidata_id)",
    "CREATE INDEX IF NOT EXISTS ix_culture_artists_mbid ON culture_artists (musicbrainz_id)",
    "CREATE INDEX IF NOT EXISTS ix_culture_artists_region ON culture_artists (region)",
    """
    CREATE TABLE IF NOT EXISTS culture_albums (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        source_project VARCHAR(64) NOT NULL DEFAULT 'Chansonor',
        source_id VARCHAR(256) NOT NULL,
        title VARCHAR(512) NOT NULL,
        normalized_title VARCHAR(512) NOT NULL,
        artist_id INTEGER REFERENCES culture_artists(id) ON DELETE SET NULL,
        artist_name VARCHAR(512),
        year INTEGER,
        release_date VARCHAR(32),
        label VARCHAR(256),
        country VARCHAR(128),
        format VARCHAR(128),
        genre VARCHAR(256),
        mood TEXT,
        description TEXT,
        commercial_success TEXT,
        tracks_count INTEGER,
        musicbrainz_id VARCHAR(64),
        wikidata_id VARCHAR(64),
        verification_status VARCHAR(64) NOT NULL DEFAULT 'catalog',
        source_url VARCHAR(1024),
        license_note TEXT,
        content_hash VARCHAR(64),
        imported_at DATETIME NOT NULL,
        updated_at DATETIME NOT NULL,
        UNIQUE(source_project, source_id)
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_culture_albums_norm ON culture_albums (normalized_title)",
    "CREATE INDEX IF NOT EXISTS ix_culture_albums_artist ON culture_albums (artist_id)",
    "CREATE INDEX IF NOT EXISTS ix_culture_albums_year ON culture_albums (year)",
    """
    CREATE TABLE IF NOT EXISTS culture_songs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        source_project VARCHAR(64) NOT NULL DEFAULT 'Chansonor',
        source_id VARCHAR(256) NOT NULL,
        title VARCHAR(512) NOT NULL,
        normalized_title VARCHAR(512) NOT NULL,
        artist_id INTEGER REFERENCES culture_artists(id) ON DELETE SET NULL,
        artist_name VARCHAR(512),
        album_id INTEGER REFERENCES culture_albums(id) ON DELETE SET NULL,
        album_title VARCHAR(512),
        author VARCHAR(512),
        composer VARCHAR(512),
        arranger VARCHAR(512),
        year INTEGER,
        duration_text VARCHAR(32),
        duration_seconds FLOAT,
        style VARCHAR(256),
        story TEXT,
        analysis_json TEXT,
        historical_context TEXT,
        reprises_json TEXT,
        distinctions_json TEXT,
        musicbrainz_id VARCHAR(64),
        isrc VARCHAR(32),
        wikidata_id VARCHAR(64),
        has_analysis BOOLEAN NOT NULL DEFAULT 0,
        verification_status VARCHAR(64) NOT NULL DEFAULT 'catalog',
        source_url VARCHAR(1024),
        license_note TEXT,
        content_hash VARCHAR(64),
        imported_at DATETIME NOT NULL,
        updated_at DATETIME NOT NULL,
        UNIQUE(source_project, source_id)
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_culture_songs_norm ON culture_songs (normalized_title)",
    "CREATE INDEX IF NOT EXISTS ix_culture_songs_artist ON culture_songs (artist_id)",
    "CREATE INDEX IF NOT EXISTS ix_culture_songs_album ON culture_songs (album_id)",
    "CREATE INDEX IF NOT EXISTS ix_culture_songs_year ON culture_songs (year)",
    "CREATE INDEX IF NOT EXISTS ix_culture_songs_style ON culture_songs (style)",
    "CREATE INDEX IF NOT EXISTS ix_culture_songs_has_analysis ON culture_songs (has_analysis)",
    "CREATE INDEX IF NOT EXISTS ix_culture_songs_isrc ON culture_songs (isrc)",
    "CREATE INDEX IF NOT EXISTS ix_culture_songs_mbid ON culture_songs (musicbrainz_id)",
    """
    CREATE TABLE IF NOT EXISTS culture_media (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        entity_type VARCHAR(32) NOT NULL,
        entity_id INTEGER NOT NULL,
        url VARCHAR(2048) NOT NULL,
        thumbnail_url VARCHAR(2048),
        alt VARCHAR(512),
        kind VARCHAR(64) NOT NULL DEFAULT 'image',
        color VARCHAR(32),
        author VARCHAR(512),
        credit TEXT,
        attribution TEXT,
        attribution_required BOOLEAN NOT NULL DEFAULT 0,
        license VARCHAR(256),
        license_url VARCHAR(1024),
        source VARCHAR(128),
        source_url VARCHAR(2048),
        source_entity_id VARCHAR(128),
        retrieved_at VARCHAR(64),
        reusable_offline BOOLEAN NOT NULL DEFAULT 0,
        UNIQUE(entity_type, entity_id, url)
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_culture_media_entity ON culture_media (entity_type, entity_id)",
    """
    CREATE TABLE IF NOT EXISTS culture_articles (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        source_project VARCHAR(64) NOT NULL DEFAULT 'Chansonor',
        source_id VARCHAR(256) NOT NULL,
        title VARCHAR(512) NOT NULL,
        subtitle TEXT,
        category VARCHAR(256),
        period VARCHAR(128),
        reading_time VARCHAR(64),
        color VARCHAR(32),
        summary TEXT,
        cover_artist_source_id VARCHAR(256),
        cover_song_source_id VARCHAR(256),
        cover_album_source_id VARCHAR(256),
        key_dates_json TEXT,
        sections_json TEXT,
        related_artist_ids_json TEXT,
        related_song_ids_json TEXT,
        related_album_ids_json TEXT,
        related_article_ids_json TEXT,
        sources_json TEXT,
        content_hash VARCHAR(64),
        imported_at DATETIME NOT NULL,
        updated_at DATETIME NOT NULL,
        UNIQUE(source_project, source_id)
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_culture_articles_category ON culture_articles (category)",
    """
    CREATE TABLE IF NOT EXISTS culture_glossary_terms (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        source_project VARCHAR(64) NOT NULL DEFAULT 'Chansonor',
        source_id VARCHAR(256) NOT NULL,
        term VARCHAR(256) NOT NULL,
        normalized_term VARCHAR(256) NOT NULL,
        category VARCHAR(256),
        subcategory VARCHAR(256),
        definition TEXT NOT NULL,
        everyday_meaning TEXT,
        song_meaning TEXT,
        examples_json TEXT,
        related_terms_json TEXT,
        content_hash VARCHAR(64),
        imported_at DATETIME NOT NULL,
        updated_at DATETIME NOT NULL,
        UNIQUE(source_project, source_id)
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_culture_glossary_norm ON culture_glossary_terms (normalized_term)",
    "CREATE INDEX IF NOT EXISTS ix_culture_glossary_category ON culture_glossary_terms (category)",
    """
    CREATE TABLE IF NOT EXISTS culture_timeline_events (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        source_project VARCHAR(64) NOT NULL DEFAULT 'Chansonor',
        source_id VARCHAR(256) NOT NULL,
        year INTEGER,
        period VARCHAR(256),
        category VARCHAR(256),
        title TEXT NOT NULL,
        sources_json TEXT,
        content_hash VARCHAR(64),
        imported_at DATETIME NOT NULL,
        updated_at DATETIME NOT NULL,
        UNIQUE(source_project, source_id)
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_culture_timeline_year ON culture_timeline_events (year)",
    """
    CREATE TABLE IF NOT EXISTS culture_guided_paths (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        source_project VARCHAR(64) NOT NULL DEFAULT 'Chansonor',
        source_id VARCHAR(256) NOT NULL,
        title VARCHAR(512) NOT NULL,
        subtitle TEXT,
        theme_label VARCHAR(256),
        duration_label VARCHAR(128),
        color VARCHAR(32),
        introduction TEXT,
        conclusion TEXT,
        steps_json TEXT,
        content_hash VARCHAR(64),
        imported_at DATETIME NOT NULL,
        updated_at DATETIME NOT NULL,
        UNIQUE(source_project, source_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS culture_collections (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        source_project VARCHAR(64) NOT NULL DEFAULT 'Chansonor',
        source_id VARCHAR(256) NOT NULL,
        title VARCHAR(512) NOT NULL,
        subtitle TEXT,
        description TEXT,
        color VARCHAR(32),
        criteria_json TEXT,
        content_hash VARCHAR(64),
        imported_at DATETIME NOT NULL,
        updated_at DATETIME NOT NULL,
        UNIQUE(source_project, source_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS culture_track_links (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        culture_song_id INTEGER NOT NULL REFERENCES culture_songs(id) ON DELETE CASCADE,
        track_id INTEGER NOT NULL REFERENCES tracks(id) ON DELETE CASCADE,
        confidence_level VARCHAR(32) NOT NULL DEFAULT 'probable',
        score FLOAT NOT NULL DEFAULT 0.0,
        match_method VARCHAR(64) NOT NULL DEFAULT 'normalized_artist_title',
        version_label VARCHAR(128),
        is_user_verified BOOLEAN NOT NULL DEFAULT 0,
        notes TEXT,
        created_at DATETIME NOT NULL,
        updated_at DATETIME NOT NULL,
        UNIQUE(culture_song_id, track_id)
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_culture_track_links_song ON culture_track_links (culture_song_id)",
    "CREATE INDEX IF NOT EXISTS ix_culture_track_links_track ON culture_track_links (track_id)",
    "CREATE INDEX IF NOT EXISTS ix_culture_track_links_conf ON culture_track_links (confidence_level)",
    """
    CREATE TABLE IF NOT EXISTS culture_artist_links (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        culture_artist_id INTEGER NOT NULL REFERENCES culture_artists(id) ON DELETE CASCADE,
        local_artist_id INTEGER NOT NULL REFERENCES artists(id) ON DELETE CASCADE,
        confidence_level VARCHAR(32) NOT NULL DEFAULT 'probable',
        score FLOAT NOT NULL DEFAULT 0.0,
        match_method VARCHAR(64) NOT NULL DEFAULT 'normalized_name',
        is_user_verified BOOLEAN NOT NULL DEFAULT 0,
        created_at DATETIME NOT NULL,
        updated_at DATETIME NOT NULL,
        UNIQUE(culture_artist_id, local_artist_id)
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_culture_artist_links_culture ON culture_artist_links (culture_artist_id)",
    "CREATE INDEX IF NOT EXISTS ix_culture_artist_links_local ON culture_artist_links (local_artist_id)",
    """
    CREATE TABLE IF NOT EXISTS culture_import_runs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        source_project VARCHAR(64) NOT NULL DEFAULT 'Chansonor',
        source_path VARCHAR(1024),
        status VARCHAR(32) NOT NULL DEFAULT 'running',
        started_at DATETIME NOT NULL,
        finished_at DATETIME,
        inserted_count INTEGER NOT NULL DEFAULT 0,
        updated_count INTEGER NOT NULL DEFAULT 0,
        unchanged_count INTEGER NOT NULL DEFAULT 0,
        rejected_count INTEGER NOT NULL DEFAULT 0,
        incomplete_count INTEGER NOT NULL DEFAULT 0,
        ambiguous_count INTEGER NOT NULL DEFAULT 0,
        report_json TEXT
    )
    """,
)


def upgrade(conn: Connection) -> None:
    for stmt in STATEMENTS:
        conn.exec_driver_sql(stmt)

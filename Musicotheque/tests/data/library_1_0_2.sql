-- Base produite par les migrations 001 à 005 de la version 1.0.2, avec au moins une ligne par table.
BEGIN TRANSACTION;
CREATE TABLE albums (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title VARCHAR(512) NOT NULL,
        normalized_title VARCHAR(512) NOT NULL,
        artist_id INTEGER NULL REFERENCES artists(id) ON DELETE SET NULL,
        year INTEGER NULL,
        created_at DATETIME NOT NULL,
        CONSTRAINT uq_album_title_artist UNIQUE (normalized_title, artist_id)
    );
INSERT INTO "albums" VALUES(1,'Nuits d''été','nuits d''été',1,1999,'2026-05-01 10:00:00.000000');
CREATE TABLE application_settings (
        key VARCHAR(128) PRIMARY KEY,
        value_json TEXT NOT NULL,
        description TEXT NULL,
        updated_at DATETIME NOT NULL
    );
INSERT INTO "application_settings" VALUES('application_settings.key','{}','application_settings.description','2026-05-01 10:00:00.000000');
CREATE TABLE artists (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name VARCHAR(512) NOT NULL,
        normalized_name VARCHAR(512) NOT NULL UNIQUE,
        created_at DATETIME NOT NULL
    );
INSERT INTO "artists" VALUES(1,'Étienne Dupré','étienne dupré','2026-05-01 10:00:00.000000');
INSERT INTO "artists" VALUES(2,'Noémie','noémie','2026-05-01 10:00:00.000000');
CREATE TABLE culture_albums (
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
    );
INSERT INTO "culture_albums" VALUES(1,'culture_albums.source_project','culture_albums.source_id','culture_albums.title','culture_albums.normalized_title',1,'culture_albums.artist_name',1,'culture_albums.release_date','culture_albums.label','culture_albums.country','culture_albums.format','culture_albums.genre','culture_albums.mood','culture_albums.description','culture_albums.commercial_success',1,'culture_albums.musicbrainz_id','culture_albums.wikidata_id','culture_albums.verification_status','culture_albums.source_url','culture_albums.license_note','culture_albums.content_hash','2026-05-01 10:00:00.000000','2026-05-01 10:00:00.000000');
CREATE TABLE culture_articles (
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
    );
INSERT INTO "culture_articles" VALUES(1,'culture_articles.source_project','culture_articles.source_id','culture_articles.title','culture_articles.subtitle','culture_articles.category','culture_articles.period','culture_articles.reading_time','culture_articles.color','culture_articles.summary','culture_articles.cover_artist_source_id','culture_articles.cover_song_source_id','culture_articles.cover_album_source_id','{}','{}','{}','{}','{}','{}','{}','culture_articles.content_hash','2026-05-01 10:00:00.000000','2026-05-01 10:00:00.000000');
CREATE TABLE culture_artist_links (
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
    );
INSERT INTO "culture_artist_links" VALUES(1,1,1,'culture_artist_links.confidence_level',1.5,'culture_artist_links.match_method',1,'2026-05-01 10:00:00.000000','2026-05-01 10:00:00.000000');
CREATE TABLE culture_artists (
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
    );
INSERT INTO "culture_artists" VALUES(1,'culture_artists.source_project','culture_artists.source_id','culture_artists.name','culture_artists.normalized_name','{}','culture_artists.entity_type','culture_artists.years_active',1,1,'culture_artists.region','culture_artists.country','{}','culture_artists.tagline','culture_artists.biography','culture_artists.historical_context','{}','culture_artists.wikidata_id','culture_artists.musicbrainz_id','culture_artists.portrait_status','culture_artists.verification_status','culture_artists.source_url','culture_artists.license_note','culture_artists.content_hash','2026-05-01 10:00:00.000000','2026-05-01 10:00:00.000000');
CREATE TABLE culture_collections (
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
    );
INSERT INTO "culture_collections" VALUES(1,'culture_collections.source_project','culture_collections.source_id','culture_collections.title','culture_collections.subtitle','culture_collections.description','culture_collections.color','{}','culture_collections.content_hash','2026-05-01 10:00:00.000000','2026-05-01 10:00:00.000000');
CREATE TABLE culture_glossary_terms (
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
    );
INSERT INTO "culture_glossary_terms" VALUES(1,'culture_glossary_terms.source_project','culture_glossary_terms.source_id','culture_glossary_terms.term','culture_glossary_terms.normalized_term','culture_glossary_terms.category','culture_glossary_terms.subcategory','culture_glossary_terms.definition','culture_glossary_terms.everyday_meaning','culture_glossary_terms.song_meaning','{}','{}','culture_glossary_terms.content_hash','2026-05-01 10:00:00.000000','2026-05-01 10:00:00.000000');
CREATE TABLE culture_guided_paths (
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
    );
INSERT INTO "culture_guided_paths" VALUES(1,'culture_guided_paths.source_project','culture_guided_paths.source_id','culture_guided_paths.title','culture_guided_paths.subtitle','culture_guided_paths.theme_label','culture_guided_paths.duration_label','culture_guided_paths.color','culture_guided_paths.introduction','culture_guided_paths.conclusion','{}','culture_guided_paths.content_hash','2026-05-01 10:00:00.000000','2026-05-01 10:00:00.000000');
CREATE TABLE culture_import_runs (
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
    );
INSERT INTO "culture_import_runs" VALUES(1,'culture_import_runs.source_project','culture_import_runs.source_path','culture_import_runs.status','2026-05-01 10:00:00.000000','2026-05-01 10:00:00.000000',1,1,1,1,1,1,'{}');
CREATE TABLE culture_media (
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
    );
INSERT INTO "culture_media" VALUES(1,'culture_media.entity_type',1,'culture_media.url','culture_media.thumbnail_url','culture_media.alt','culture_media.kind','culture_media.color','culture_media.author','culture_media.credit','culture_media.attribution',1,'culture_media.license','culture_media.license_url','culture_media.source','culture_media.source_url','culture_media.source_entity_id','culture_media.retrieved_at',1);
CREATE TABLE culture_songs (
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
    );
INSERT INTO "culture_songs" VALUES(1,'culture_songs.source_project','culture_songs.source_id','culture_songs.title','culture_songs.normalized_title',1,'culture_songs.artist_name',1,'culture_songs.album_title','culture_songs.author','culture_songs.composer','culture_songs.arranger',1,'culture_songs.duration_text',1.5,'culture_songs.style','culture_songs.story','{}','culture_songs.historical_context','{}','{}','culture_songs.musicbrainz_id','culture_songs.isrc','culture_songs.wikidata_id',1,'culture_songs.verification_status','culture_songs.source_url','culture_songs.license_note','culture_songs.content_hash','2026-05-01 10:00:00.000000','2026-05-01 10:00:00.000000');
CREATE TABLE culture_timeline_events (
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
    );
INSERT INTO "culture_timeline_events" VALUES(1,'culture_timeline_events.source_project','culture_timeline_events.source_id',1,'culture_timeline_events.period','culture_timeline_events.category','culture_timeline_events.title','{}','culture_timeline_events.content_hash','2026-05-01 10:00:00.000000','2026-05-01 10:00:00.000000');
CREATE TABLE culture_track_links (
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
    );
INSERT INTO "culture_track_links" VALUES(1,1,1,'culture_track_links.confidence_level',1.5,'culture_track_links.match_method','culture_track_links.version_label',1,'culture_track_links.notes','2026-05-01 10:00:00.000000','2026-05-01 10:00:00.000000');
CREATE TABLE discovery_cache (
        cache_key VARCHAR(128) PRIMARY KEY,
        payload_json TEXT NOT NULL,
        computed_at DATETIME NOT NULL
    );
INSERT INTO "discovery_cache" VALUES('discovery_cache.cache_key','{}','2026-05-01 10:00:00.000000');
CREATE TABLE discovery_goals (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        code VARCHAR(64) NOT NULL UNIQUE,
        title VARCHAR(256) NOT NULL,
        description TEXT,
        target_value INTEGER NOT NULL DEFAULT 1,
        current_value INTEGER NOT NULL DEFAULT 0,
        unlocked_at DATETIME,
        updated_at DATETIME NOT NULL
    );
INSERT INTO "discovery_goals" VALUES(1,'discovery_goals.code','discovery_goals.title','discovery_goals.description',1,1,'2026-05-01 10:00:00.000000','2026-05-01 10:00:00.000000');
CREATE TABLE game_sessions (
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
    );
INSERT INTO "game_sessions" VALUES(1,'game_sessions.game_type','game_sessions.difficulty',1,1,1,1,'{}','2026-05-01 10:00:00.000000','2026-05-01 10:00:00.000000');
CREATE TABLE genres (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name VARCHAR(256) NOT NULL,
        normalized_name VARCHAR(256) NOT NULL UNIQUE,
        created_at DATETIME NOT NULL
    );
INSERT INTO "genres" VALUES(1,'Chanson','chanson','2026-05-01 10:00:00.000000');
CREATE TABLE listening_history (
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
    );
INSERT INTO "listening_history" VALUES(1,1,'2026-05-01 10:00:00.000000','2026-05-01 10:00:00.000000',1.5,1.5,1.5,'listening_history.source','listening_history.status',1,1);
CREATE TABLE playlist_tracks (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        playlist_id INTEGER NOT NULL REFERENCES playlists(id) ON DELETE CASCADE,
        track_id INTEGER NOT NULL REFERENCES tracks(id) ON DELETE CASCADE,
        position INTEGER NOT NULL,
        added_at DATETIME NOT NULL,
        CONSTRAINT uq_playlist_position UNIQUE (playlist_id, position)
    );
INSERT INTO "playlist_tracks" VALUES(1,1,2,0,'2026-05-01 10:00:00.000000');
INSERT INTO "playlist_tracks" VALUES(2,1,1,1,'2026-05-01 10:00:00.000000');
INSERT INTO "playlist_tracks" VALUES(3,1,2,2,'2026-05-01 10:00:00.000000');
CREATE TABLE playlists (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name VARCHAR(256) NOT NULL UNIQUE,
        description TEXT NULL,
        created_at DATETIME NOT NULL,
        updated_at DATETIME NOT NULL
    );
INSERT INTO "playlists" VALUES(1,'Soirée','Ma liste','2026-05-01 10:00:00.000000','2026-05-01 10:00:00.000000');
CREATE TABLE radio_sessions (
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
    );
INSERT INTO "radio_sessions" VALUES(1,'radio_sessions.name','radio_sessions.radio_type','{}','{}',1,'{}','{}',1,'2026-05-01 10:00:00.000000','2026-05-01 10:00:00.000000');
CREATE TABLE scan_history (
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
    , files_skipped INTEGER NOT NULL DEFAULT 0, duration_seconds REAL);
INSERT INTO "scan_history" VALUES(1,1,'scan_history.scan_type','scan_history.status','2026-05-01 10:00:00.000000','2026-05-01 10:00:00.000000',1,1,1,1,1,1,'scan_history.error_summary',1,1.5);
CREATE TABLE scan_locations (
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
    );
INSERT INTO "scan_locations" VALUES(1,'/musique',NULL,1,1,'present',NULL,NULL,1,NULL,NULL,NULL,'2026-05-01 10:00:00.000000','2026-05-01 10:00:00.000000');
CREATE TABLE schema_migrations (
                version INTEGER PRIMARY KEY,
                name VARCHAR(256) NOT NULL,
                applied_at DATETIME NOT NULL
            );
INSERT INTO "schema_migrations" VALUES(1,'001_initial_schema','2027-01-01T13:09:18.871140+00:00');
INSERT INTO "schema_migrations" VALUES(2,'002_add_track_favorites','2027-01-01T13:09:18.871771+00:00');
INSERT INTO "schema_migrations" VALUES(3,'culture_catalog_and_links','2027-01-01T13:09:18.872966+00:00');
INSERT INTO "schema_migrations" VALUES(4,'discovery_history_radios_smart_playlists_games','2027-01-01T13:09:18.873569+00:00');
INSERT INTO "schema_migrations" VALUES(5,'core_consolidation_metadata_and_scan_metrics','2027-01-01T13:09:18.877561+00:00');
CREATE TABLE smart_playlists (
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
    );
INSERT INTO "smart_playlists" VALUES(1,'smart_playlists.name','smart_playlists.description','smart_playlists.icon',1,'{}','smart_playlists.sort_by','smart_playlists.sort_dir',1,'2026-05-01 10:00:00.000000','2026-05-01 10:00:00.000000');
CREATE TABLE track_discovery_prefs (
        track_id INTEGER PRIMARY KEY REFERENCES tracks(id) ON DELETE CASCADE,
        rating INTEGER,
        mood_tags_json TEXT,
        radio_excluded BOOLEAN NOT NULL DEFAULT 0,
        exclude_from_stats BOOLEAN NOT NULL DEFAULT 0,
        notes TEXT,
        updated_at DATETIME NOT NULL
    );
INSERT INTO "track_discovery_prefs" VALUES(1,1,'{}',1,1,'track_discovery_prefs.notes','2026-05-01 10:00:00.000000');
CREATE TABLE tracks (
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
    , is_favorite BOOLEAN NOT NULL DEFAULT 0, relative_path VARCHAR(4096), track_total INTEGER, composer VARCHAR(512), author VARCHAR(512), comment TEXT, musicbrainz_track_id VARCHAR(64), musicbrainz_album_id VARCHAR(64), musicbrainz_artist_id VARCHAR(64), isrc VARCHAR(32), has_cover BOOLEAN, cover_source VARCHAR(32));
INSERT INTO "tracks" VALUES(1,1,'/musique/1.mp3','1.mp3','mp3',1,1.0,NULL,'Cœur d''été',1,1,1,1,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,'present',7,NULL,'2026-05-01 10:00:00.000000','2026-05-01 10:00:00.000000',NULL,1,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL);
INSERT INTO "tracks" VALUES(2,1,'/musique/2.mp3','2.mp3','mp3',1,1.0,NULL,'L''étoile filante',2,1,1,1,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,'present',3,NULL,'2026-05-01 10:00:00.000000','2026-05-01 10:00:00.000000',NULL,0,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL);
INSERT INTO "tracks" VALUES(3,1,'/musique/3.mp3','3.mp3','mp3',1,1.0,NULL,'Disparu',1,1,1,1,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,'missing',1,NULL,'2026-05-01 10:00:00.000000','2026-05-01 10:00:00.000000',NULL,0,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL);
CREATE INDEX ix_artists_normalized_name ON artists (normalized_name);
CREATE INDEX ix_albums_normalized_title ON albums (normalized_title);
CREATE INDEX ix_albums_artist_id ON albums (artist_id);
CREATE INDEX ix_albums_year ON albums (year);
CREATE INDEX ix_albums_title_year ON albums (normalized_title, year);
CREATE INDEX ix_genres_normalized_name ON genres (normalized_name);
CREATE INDEX ix_scan_locations_enabled ON scan_locations (enabled);
CREATE INDEX ix_scan_locations_status ON scan_locations (status);
CREATE INDEX ix_tracks_location_id ON tracks (location_id);
CREATE INDEX ix_tracks_filename ON tracks (filename);
CREATE INDEX ix_tracks_file_format ON tracks (file_format);
CREATE INDEX ix_tracks_content_hash ON tracks (content_hash);
CREATE INDEX ix_tracks_artist_id ON tracks (artist_id);
CREATE INDEX ix_tracks_album_id ON tracks (album_id);
CREATE INDEX ix_tracks_genre_id ON tracks (genre_id);
CREATE INDEX ix_tracks_year ON tracks (year);
CREATE INDEX ix_tracks_availability ON tracks (availability);
CREATE INDEX ix_tracks_availability_location ON tracks (availability, location_id);
CREATE INDEX ix_tracks_artist_album ON tracks (artist_id, album_id);
CREATE INDEX ix_tracks_title_lower ON tracks (title);
CREATE INDEX ix_tracks_size_mtime ON tracks (file_size, file_mtime);
CREATE INDEX ix_playlist_tracks_playlist_id ON playlist_tracks (playlist_id);
CREATE INDEX ix_playlist_tracks_track_id ON playlist_tracks (track_id);
CREATE INDEX ix_playlist_tracks_playlist_track ON playlist_tracks (playlist_id, track_id);
CREATE INDEX ix_scan_history_location_id ON scan_history (location_id);
CREATE INDEX ix_scan_history_status ON scan_history (status);
CREATE INDEX ix_tracks_is_favorite ON tracks (is_favorite);
CREATE INDEX ix_culture_artists_norm ON culture_artists (normalized_name);
CREATE INDEX ix_culture_artists_wikidata ON culture_artists (wikidata_id);
CREATE INDEX ix_culture_artists_mbid ON culture_artists (musicbrainz_id);
CREATE INDEX ix_culture_artists_region ON culture_artists (region);
CREATE INDEX ix_culture_albums_norm ON culture_albums (normalized_title);
CREATE INDEX ix_culture_albums_artist ON culture_albums (artist_id);
CREATE INDEX ix_culture_albums_year ON culture_albums (year);
CREATE INDEX ix_culture_songs_norm ON culture_songs (normalized_title);
CREATE INDEX ix_culture_songs_artist ON culture_songs (artist_id);
CREATE INDEX ix_culture_songs_album ON culture_songs (album_id);
CREATE INDEX ix_culture_songs_year ON culture_songs (year);
CREATE INDEX ix_culture_songs_style ON culture_songs (style);
CREATE INDEX ix_culture_songs_has_analysis ON culture_songs (has_analysis);
CREATE INDEX ix_culture_songs_isrc ON culture_songs (isrc);
CREATE INDEX ix_culture_songs_mbid ON culture_songs (musicbrainz_id);
CREATE INDEX ix_culture_media_entity ON culture_media (entity_type, entity_id);
CREATE INDEX ix_culture_articles_category ON culture_articles (category);
CREATE INDEX ix_culture_glossary_norm ON culture_glossary_terms (normalized_term);
CREATE INDEX ix_culture_glossary_category ON culture_glossary_terms (category);
CREATE INDEX ix_culture_timeline_year ON culture_timeline_events (year);
CREATE INDEX ix_culture_track_links_song ON culture_track_links (culture_song_id);
CREATE INDEX ix_culture_track_links_track ON culture_track_links (track_id);
CREATE INDEX ix_culture_track_links_conf ON culture_track_links (confidence_level);
CREATE INDEX ix_culture_artist_links_culture ON culture_artist_links (culture_artist_id);
CREATE INDEX ix_culture_artist_links_local ON culture_artist_links (local_artist_id);
CREATE INDEX ix_listening_history_track ON listening_history (track_id);
CREATE INDEX ix_listening_history_started ON listening_history (started_at);
CREATE INDEX ix_listening_history_sig_excl ON listening_history (is_significant, excluded_from_stats);
CREATE INDEX ix_listening_history_source ON listening_history (source);
CREATE INDEX ix_track_discovery_prefs_excluded ON track_discovery_prefs (radio_excluded, exclude_from_stats);
CREATE INDEX ix_radio_sessions_active ON radio_sessions (is_active, updated_at);
CREATE INDEX ix_game_sessions_type ON game_sessions (game_type, completed_at);
CREATE INDEX ix_tracks_isrc ON tracks (isrc);
CREATE INDEX ix_tracks_has_cover ON tracks (has_cover);
CREATE INDEX ix_tracks_duration ON tracks (duration_seconds);
CREATE INDEX ix_tracks_mb_track ON tracks (musicbrainz_track_id);
DELETE FROM "sqlite_sequence";
INSERT INTO "sqlite_sequence" VALUES('artists',2);
INSERT INTO "sqlite_sequence" VALUES('albums',1);
INSERT INTO "sqlite_sequence" VALUES('genres',1);
INSERT INTO "sqlite_sequence" VALUES('scan_locations',1);
INSERT INTO "sqlite_sequence" VALUES('tracks',3);
INSERT INTO "sqlite_sequence" VALUES('playlists',1);
INSERT INTO "sqlite_sequence" VALUES('playlist_tracks',3);
INSERT INTO "sqlite_sequence" VALUES('scan_history',1);
INSERT INTO "sqlite_sequence" VALUES('culture_artists',1);
INSERT INTO "sqlite_sequence" VALUES('culture_albums',1);
INSERT INTO "sqlite_sequence" VALUES('culture_songs',1);
INSERT INTO "sqlite_sequence" VALUES('culture_media',1);
INSERT INTO "sqlite_sequence" VALUES('culture_articles',1);
INSERT INTO "sqlite_sequence" VALUES('culture_glossary_terms',1);
INSERT INTO "sqlite_sequence" VALUES('culture_timeline_events',1);
INSERT INTO "sqlite_sequence" VALUES('culture_guided_paths',1);
INSERT INTO "sqlite_sequence" VALUES('culture_collections',1);
INSERT INTO "sqlite_sequence" VALUES('culture_track_links',1);
INSERT INTO "sqlite_sequence" VALUES('culture_artist_links',1);
INSERT INTO "sqlite_sequence" VALUES('culture_import_runs',1);
INSERT INTO "sqlite_sequence" VALUES('listening_history',1);
INSERT INTO "sqlite_sequence" VALUES('smart_playlists',1);
INSERT INTO "sqlite_sequence" VALUES('radio_sessions',1);
INSERT INTO "sqlite_sequence" VALUES('game_sessions',1);
INSERT INTO "sqlite_sequence" VALUES('discovery_goals',1);
COMMIT;

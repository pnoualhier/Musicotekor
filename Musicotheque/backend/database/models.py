"""SQLAlchemy ORM models for Musicotheque's local SQLite database."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class FileAvailability(str, Enum):
    """Availability status of an indexed track or scan location."""

    PRESENT = "present"
    MISSING = "missing"
    INACCESSIBLE = "inaccessible"
    DISCONNECTED = "disconnected"


class Base(DeclarativeBase):
    """Declarative base for all ORM models."""


class Artist(Base):
    __tablename__ = "artists"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(512), nullable=False)
    normalized_name: Mapped[str] = mapped_column(String(512), nullable=False, unique=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    albums: Mapped[list[Album]] = relationship("Album", back_populates="artist")
    tracks: Mapped[list[Track]] = relationship(
        "Track",
        back_populates="artist",
        foreign_keys="Track.artist_id",
    )


class Album(Base):
    __tablename__ = "albums"
    __table_args__ = (
        UniqueConstraint("normalized_title", "artist_id", name="uq_album_title_artist"),
        Index("ix_albums_title_year", "normalized_title", "year"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    title: Mapped[str] = mapped_column(String(512), nullable=False)
    normalized_title: Mapped[str] = mapped_column(String(512), nullable=False, index=True)
    artist_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("artists.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    year: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    artist: Mapped[Artist | None] = relationship("Artist", back_populates="albums")
    tracks: Mapped[list[Track]] = relationship("Track", back_populates="album")


class Genre(Base):
    __tablename__ = "genres"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(256), nullable=False)
    normalized_name: Mapped[str] = mapped_column(String(256), nullable=False, unique=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    tracks: Mapped[list[Track]] = relationship("Track", back_populates="genre")


class ScanLocation(Base):
    __tablename__ = "scan_locations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    path: Mapped[str] = mapped_column(String(4096), nullable=False, unique=True)
    label: Mapped[str | None] = mapped_column(String(256), nullable=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    watch_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    status: Mapped[str] = mapped_column(
        String(32),
        default=FileAvailability.PRESENT.value,
        nullable=False,
        index=True,
    )
    mount_point: Mapped[str | None] = mapped_column(String(4096), nullable=True)
    device_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_removable: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_scanned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
        onupdate=utcnow,
        nullable=False,
    )

    tracks: Mapped[list[Track]] = relationship(
        "Track",
        back_populates="location",
        cascade="all, delete-orphan",
    )
    scan_runs: Mapped[list[ScanHistory]] = relationship("ScanHistory", back_populates="location")


class Track(Base):
    __tablename__ = "tracks"
    __table_args__ = (
        Index("ix_tracks_availability_location", "availability", "location_id"),
        Index("ix_tracks_artist_album", "artist_id", "album_id"),
        Index("ix_tracks_title_lower", "title"),
        Index("ix_tracks_size_mtime", "file_size", "file_mtime"),
        Index("ix_tracks_indexed_at", "indexed_at"),
        Index("ix_tracks_last_played_at", "last_played_at"),
        Index("ix_tracks_album_artist_id", "album_artist_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    location_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("scan_locations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    file_path: Mapped[str] = mapped_column(String(4096), nullable=False, unique=True)
    relative_path: Mapped[str | None] = mapped_column(String(4096), nullable=True)
    filename: Mapped[str] = mapped_column(String(1024), nullable=False, index=True)
    file_format: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    file_size: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    file_mtime: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    content_hash: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)

    title: Mapped[str] = mapped_column(String(1024), nullable=False)
    artist_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("artists.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    album_artist_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("artists.id", ondelete="SET NULL"),
        nullable=True,
    )
    album_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("albums.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    genre_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("genres.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    year: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    track_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    track_total: Mapped[int | None] = mapped_column(Integer, nullable=True)
    disc_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    composer: Mapped[str | None] = mapped_column(String(512), nullable=True)
    author: Mapped[str | None] = mapped_column(String(512), nullable=True)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    musicbrainz_track_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    musicbrainz_album_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    musicbrainz_artist_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    isrc: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    has_cover: Mapped[bool | None] = mapped_column(Boolean, nullable=True, index=True)
    cover_source: Mapped[str | None] = mapped_column(String(32), nullable=True)
    duration_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    bitrate_kbps: Mapped[int | None] = mapped_column(Integer, nullable=True)
    sample_rate_hz: Mapped[int | None] = mapped_column(Integer, nullable=True)
    channels: Mapped[int | None] = mapped_column(Integer, nullable=True)
    metadata_error: Mapped[str | None] = mapped_column(Text, nullable=True)

    availability: Mapped[str] = mapped_column(
        String(32),
        default=FileAvailability.PRESENT.value,
        nullable=False,
        index=True,
    )
    is_favorite: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    play_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_played_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    indexed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
        onupdate=utcnow,
        nullable=False,
    )
    missing_since: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    location: Mapped[ScanLocation] = relationship("ScanLocation", back_populates="tracks")
    artist: Mapped[Artist | None] = relationship(
        "Artist",
        back_populates="tracks",
        foreign_keys=[artist_id],
    )
    album_artist: Mapped[Artist | None] = relationship(
        "Artist",
        foreign_keys=[album_artist_id],
    )
    album: Mapped[Album | None] = relationship("Album", back_populates="tracks")
    genre: Mapped[Genre | None] = relationship("Genre", back_populates="tracks")
    playlist_entries: Mapped[list[PlaylistTrack]] = relationship(
        "PlaylistTrack",
        back_populates="track",
        cascade="all, delete-orphan",
    )
    # Rating, personal tags and note (written by core/personal.py and discovery/history.py).
    pref: Mapped[TrackDiscoveryPref | None] = relationship("TrackDiscoveryPref", viewonly=True, uselist=False)


class Playlist(Base):
    __tablename__ = "playlists"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(256), nullable=False, unique=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
        onupdate=utcnow,
        nullable=False,
    )

    entries: Mapped[list[PlaylistTrack]] = relationship(
        "PlaylistTrack",
        back_populates="playlist",
        cascade="all, delete-orphan",
        order_by="PlaylistTrack.position",
    )


class PlaylistTrack(Base):
    __tablename__ = "playlist_tracks"
    __table_args__ = (
        UniqueConstraint("playlist_id", "position", name="uq_playlist_position"),
        Index("ix_playlist_tracks_playlist_track", "playlist_id", "track_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    playlist_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("playlists.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    track_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("tracks.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    added_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    playlist: Mapped[Playlist] = relationship("Playlist", back_populates="entries")
    track: Mapped[Track] = relationship("Track", back_populates="playlist_entries")


class ScanHistory(Base):
    __tablename__ = "scan_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    location_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("scan_locations.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    scan_type: Mapped[str] = mapped_column(String(32), nullable=False, default="incremental")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="running", index=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    files_discovered: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    files_added: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    files_updated: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    files_unchanged: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    files_missing: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    files_skipped: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    duration_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    errors_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error_summary: Mapped[str | None] = mapped_column(Text, nullable=True)

    location: Mapped[ScanLocation | None] = relationship("ScanLocation", back_populates="scan_runs")


class TrackReplayGain(Base):
    """ReplayGain tags as last read from the file (cache: the file stays the reference)."""

    __tablename__ = "track_replaygain"

    track_id: Mapped[int] = mapped_column(Integer, ForeignKey("tracks.id", ondelete="CASCADE"), primary_key=True)
    track_gain_db: Mapped[float | None] = mapped_column(Float, nullable=True)
    track_peak: Mapped[float | None] = mapped_column(Float, nullable=True)
    album_gain_db: Mapped[float | None] = mapped_column(Float, nullable=True)
    album_peak: Mapped[float | None] = mapped_column(Float, nullable=True)
    file_size: Mapped[int] = mapped_column(Integer, nullable=False)
    file_mtime: Mapped[float] = mapped_column(Float, nullable=False)


class TrackLyricsPresence(Base):
    """Whether a track has local lyrics, as last seen on disk (cache: the files stay the reference)."""

    __tablename__ = "track_lyrics_presence"

    track_id: Mapped[int] = mapped_column(Integer, ForeignKey("tracks.id", ondelete="CASCADE"), primary_key=True)
    in_tags: Mapped[bool] = mapped_column(Boolean, nullable=False)
    in_file: Mapped[bool] = mapped_column(Boolean, nullable=False)
    sidecar_stamp: Mapped[str | None] = mapped_column(String(128), nullable=True)
    file_size: Mapped[int] = mapped_column(Integer, nullable=False)
    file_mtime: Mapped[float] = mapped_column(Float, nullable=False)


class ArtistImage(Base):
    """Deduced artist image (cache). Images chosen by the user are not stored here."""

    __tablename__ = "artist_images"

    artist_id: Mapped[int] = mapped_column(Integer, ForeignKey("artists.id", ondelete="CASCADE"), primary_key=True)
    source: Mapped[str] = mapped_column(String(16), nullable=False)
    file_path: Mapped[str | None] = mapped_column(String(4096), nullable=True)
    album_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("albums.id", ondelete="SET NULL"), nullable=True, index=True
    )
    computed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class ApplicationSetting(Base):
    __tablename__ = "application_settings"

    key: Mapped[str] = mapped_column(String(128), primary_key=True)
    value_json: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
        onupdate=utcnow,
        nullable=False,
    )


class CultureArtist(Base):
    __tablename__ = "culture_artists"
    __table_args__ = (
        UniqueConstraint("source_project", "source_id", name="uq_culture_artist_source"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source_project: Mapped[str] = mapped_column(String(64), default="Chansonor", nullable=False)
    source_id: Mapped[str] = mapped_column(String(256), nullable=False)
    name: Mapped[str] = mapped_column(String(512), nullable=False)
    normalized_name: Mapped[str] = mapped_column(String(512), nullable=False, index=True)
    aliases_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    entity_type: Mapped[str] = mapped_column(String(32), default="artist", nullable=False)
    years_active: Mapped[str | None] = mapped_column(String(128), nullable=True)
    birth_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    death_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    region: Mapped[str | None] = mapped_column(String(256), nullable=True, index=True)
    country: Mapped[str | None] = mapped_column(String(128), nullable=True)
    styles_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    tagline: Mapped[str | None] = mapped_column(Text, nullable=True)
    biography: Mapped[str | None] = mapped_column(Text, nullable=True)
    historical_context: Mapped[str | None] = mapped_column(Text, nullable=True)
    influences_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    wikidata_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    musicbrainz_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    portrait_status: Mapped[str] = mapped_column(String(64), default="none", nullable=False)
    verification_status: Mapped[str] = mapped_column(String(64), default="catalog", nullable=False)
    source_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    license_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    content_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    imported_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    albums: Mapped[list[CultureAlbum]] = relationship("CultureAlbum", back_populates="artist")
    songs: Mapped[list[CultureSong]] = relationship("CultureSong", back_populates="artist")


class CultureAlbum(Base):
    __tablename__ = "culture_albums"
    __table_args__ = (
        UniqueConstraint("source_project", "source_id", name="uq_culture_album_source"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source_project: Mapped[str] = mapped_column(String(64), default="Chansonor", nullable=False)
    source_id: Mapped[str] = mapped_column(String(256), nullable=False)
    title: Mapped[str] = mapped_column(String(512), nullable=False)
    normalized_title: Mapped[str] = mapped_column(String(512), nullable=False, index=True)
    artist_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("culture_artists.id", ondelete="SET NULL"), nullable=True, index=True
    )
    artist_name: Mapped[str | None] = mapped_column(String(512), nullable=True)
    year: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    release_date: Mapped[str | None] = mapped_column(String(32), nullable=True)
    label: Mapped[str | None] = mapped_column(String(256), nullable=True)
    country: Mapped[str | None] = mapped_column(String(128), nullable=True)
    format: Mapped[str | None] = mapped_column(String(128), nullable=True)
    genre: Mapped[str | None] = mapped_column(String(256), nullable=True)
    mood: Mapped[str | None] = mapped_column(Text, nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    commercial_success: Mapped[str | None] = mapped_column(Text, nullable=True)
    tracks_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    musicbrainz_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    wikidata_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    verification_status: Mapped[str] = mapped_column(String(64), default="catalog", nullable=False)
    source_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    license_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    content_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    imported_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    artist: Mapped[CultureArtist | None] = relationship("CultureArtist", back_populates="albums")
    songs: Mapped[list[CultureSong]] = relationship("CultureSong", back_populates="album")


class CultureSong(Base):
    __tablename__ = "culture_songs"
    __table_args__ = (
        UniqueConstraint("source_project", "source_id", name="uq_culture_song_source"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source_project: Mapped[str] = mapped_column(String(64), default="Chansonor", nullable=False)
    source_id: Mapped[str] = mapped_column(String(256), nullable=False)
    title: Mapped[str] = mapped_column(String(512), nullable=False)
    normalized_title: Mapped[str] = mapped_column(String(512), nullable=False, index=True)
    artist_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("culture_artists.id", ondelete="SET NULL"), nullable=True, index=True
    )
    artist_name: Mapped[str | None] = mapped_column(String(512), nullable=True)
    album_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("culture_albums.id", ondelete="SET NULL"), nullable=True, index=True
    )
    album_title: Mapped[str | None] = mapped_column(String(512), nullable=True)
    author: Mapped[str | None] = mapped_column(String(512), nullable=True)
    composer: Mapped[str | None] = mapped_column(String(512), nullable=True)
    arranger: Mapped[str | None] = mapped_column(String(512), nullable=True)
    year: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    duration_text: Mapped[str | None] = mapped_column(String(32), nullable=True)
    duration_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    style: Mapped[str | None] = mapped_column(String(256), nullable=True, index=True)
    story: Mapped[str | None] = mapped_column(Text, nullable=True)
    analysis_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    historical_context: Mapped[str | None] = mapped_column(Text, nullable=True)
    reprises_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    distinctions_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    musicbrainz_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    isrc: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    wikidata_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    has_analysis: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    verification_status: Mapped[str] = mapped_column(String(64), default="catalog", nullable=False)
    source_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    license_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    content_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    imported_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    artist: Mapped[CultureArtist | None] = relationship("CultureArtist", back_populates="songs")
    album: Mapped[CultureAlbum | None] = relationship("CultureAlbum", back_populates="songs")


class CultureMedia(Base):
    __tablename__ = "culture_media"
    __table_args__ = (
        UniqueConstraint("entity_type", "entity_id", "url", name="uq_culture_media_entity_url"),
        Index("ix_culture_media_entity", "entity_type", "entity_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    entity_type: Mapped[str] = mapped_column(String(32), nullable=False)
    entity_id: Mapped[int] = mapped_column(Integer, nullable=False)
    url: Mapped[str] = mapped_column(String(2048), nullable=False)
    thumbnail_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    alt: Mapped[str | None] = mapped_column(String(512), nullable=True)
    kind: Mapped[str] = mapped_column(String(64), default="image", nullable=False)
    color: Mapped[str | None] = mapped_column(String(32), nullable=True)
    author: Mapped[str | None] = mapped_column(String(512), nullable=True)
    credit: Mapped[str | None] = mapped_column(Text, nullable=True)
    attribution: Mapped[str | None] = mapped_column(Text, nullable=True)
    attribution_required: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    license: Mapped[str | None] = mapped_column(String(256), nullable=True)
    license_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    source: Mapped[str | None] = mapped_column(String(128), nullable=True)
    source_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    source_entity_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    retrieved_at: Mapped[str | None] = mapped_column(String(64), nullable=True)
    reusable_offline: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class CultureArticle(Base):
    __tablename__ = "culture_articles"
    __table_args__ = (
        UniqueConstraint("source_project", "source_id", name="uq_culture_article_source"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source_project: Mapped[str] = mapped_column(String(64), default="Chansonor", nullable=False)
    source_id: Mapped[str] = mapped_column(String(256), nullable=False)
    title: Mapped[str] = mapped_column(String(512), nullable=False)
    subtitle: Mapped[str | None] = mapped_column(Text, nullable=True)
    category: Mapped[str | None] = mapped_column(String(256), nullable=True, index=True)
    period: Mapped[str | None] = mapped_column(String(128), nullable=True)
    reading_time: Mapped[str | None] = mapped_column(String(64), nullable=True)
    color: Mapped[str | None] = mapped_column(String(32), nullable=True)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    cover_artist_source_id: Mapped[str | None] = mapped_column(String(256), nullable=True)
    cover_song_source_id: Mapped[str | None] = mapped_column(String(256), nullable=True)
    cover_album_source_id: Mapped[str | None] = mapped_column(String(256), nullable=True)
    key_dates_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    sections_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    related_artist_ids_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    related_song_ids_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    related_album_ids_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    related_article_ids_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    sources_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    content_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    imported_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class CultureGlossaryTerm(Base):
    __tablename__ = "culture_glossary_terms"
    __table_args__ = (
        UniqueConstraint("source_project", "source_id", name="uq_culture_glossary_source"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source_project: Mapped[str] = mapped_column(String(64), default="Chansonor", nullable=False)
    source_id: Mapped[str] = mapped_column(String(256), nullable=False)
    term: Mapped[str] = mapped_column(String(256), nullable=False)
    normalized_term: Mapped[str] = mapped_column(String(256), nullable=False, index=True)
    category: Mapped[str | None] = mapped_column(String(256), nullable=True, index=True)
    subcategory: Mapped[str | None] = mapped_column(String(256), nullable=True)
    definition: Mapped[str] = mapped_column(Text, nullable=False)
    everyday_meaning: Mapped[str | None] = mapped_column(Text, nullable=True)
    song_meaning: Mapped[str | None] = mapped_column(Text, nullable=True)
    examples_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    related_terms_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    content_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    imported_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class CultureTimelineEvent(Base):
    __tablename__ = "culture_timeline_events"
    __table_args__ = (
        UniqueConstraint("source_project", "source_id", name="uq_culture_timeline_source"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source_project: Mapped[str] = mapped_column(String(64), default="Chansonor", nullable=False)
    source_id: Mapped[str] = mapped_column(String(256), nullable=False)
    year: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    period: Mapped[str | None] = mapped_column(String(256), nullable=True)
    category: Mapped[str | None] = mapped_column(String(256), nullable=True)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    sources_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    content_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    imported_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class CultureGuidedPath(Base):
    __tablename__ = "culture_guided_paths"
    __table_args__ = (
        UniqueConstraint("source_project", "source_id", name="uq_culture_guided_source"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source_project: Mapped[str] = mapped_column(String(64), default="Chansonor", nullable=False)
    source_id: Mapped[str] = mapped_column(String(256), nullable=False)
    title: Mapped[str] = mapped_column(String(512), nullable=False)
    subtitle: Mapped[str | None] = mapped_column(Text, nullable=True)
    theme_label: Mapped[str | None] = mapped_column(String(256), nullable=True)
    duration_label: Mapped[str | None] = mapped_column(String(128), nullable=True)
    color: Mapped[str | None] = mapped_column(String(32), nullable=True)
    introduction: Mapped[str | None] = mapped_column(Text, nullable=True)
    conclusion: Mapped[str | None] = mapped_column(Text, nullable=True)
    steps_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    content_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    imported_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class CultureCollection(Base):
    __tablename__ = "culture_collections"
    __table_args__ = (
        UniqueConstraint("source_project", "source_id", name="uq_culture_collection_source"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source_project: Mapped[str] = mapped_column(String(64), default="Chansonor", nullable=False)
    source_id: Mapped[str] = mapped_column(String(256), nullable=False)
    title: Mapped[str] = mapped_column(String(512), nullable=False)
    subtitle: Mapped[str | None] = mapped_column(Text, nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    color: Mapped[str | None] = mapped_column(String(32), nullable=True)
    criteria_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    content_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    imported_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)


class CultureTrackLink(Base):
    __tablename__ = "culture_track_links"
    __table_args__ = (
        UniqueConstraint("culture_song_id", "track_id", name="uq_culture_track_link"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    culture_song_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("culture_songs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    track_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("tracks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    confidence_level: Mapped[str] = mapped_column(String(32), default="probable", nullable=False, index=True)
    score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    match_method: Mapped[str] = mapped_column(String(64), default="normalized_artist_title", nullable=False)
    version_label: Mapped[str | None] = mapped_column(String(128), nullable=True)
    is_user_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    culture_song: Mapped[CultureSong] = relationship("CultureSong")
    track: Mapped[Track] = relationship("Track")


class CultureArtistLink(Base):
    __tablename__ = "culture_artist_links"
    __table_args__ = (
        UniqueConstraint("culture_artist_id", "local_artist_id", name="uq_culture_artist_link"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    culture_artist_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("culture_artists.id", ondelete="CASCADE"), nullable=False, index=True
    )
    local_artist_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("artists.id", ondelete="CASCADE"), nullable=False, index=True
    )
    confidence_level: Mapped[str] = mapped_column(String(32), default="probable", nullable=False)
    score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    match_method: Mapped[str] = mapped_column(String(64), default="normalized_name", nullable=False)
    is_user_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    culture_artist: Mapped[CultureArtist] = relationship("CultureArtist")
    local_artist: Mapped[Artist] = relationship("Artist")


class CultureImportRun(Base):
    __tablename__ = "culture_import_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source_project: Mapped[str] = mapped_column(String(64), default="Chansonor", nullable=False)
    source_path: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="running", nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    inserted_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    updated_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    unchanged_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    rejected_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    incomplete_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    ambiguous_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    report_json: Mapped[str | None] = mapped_column(Text, nullable=True)


# ---------------------------------------------------------------------------
# Discovery module ORM models (Migration 004)
# ---------------------------------------------------------------------------


class ListeningHistory(Base):
    __tablename__ = "listening_history"
    __table_args__ = (
        Index("ix_listening_history_sig_excl", "is_significant", "excluded_from_stats"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    track_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("tracks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    listened_seconds: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    duration_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    end_position_seconds: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    source: Mapped[str] = mapped_column(String(64), default="library", nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(32), default="interrupted", nullable=False)
    is_significant: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    excluded_from_stats: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    track: Mapped[Track] = relationship("Track")


class SmartPlaylist(Base):
    __tablename__ = "smart_playlists"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(256), nullable=False, unique=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    icon: Mapped[str | None] = mapped_column(String(64), nullable=True)
    is_preset: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    rules_json: Mapped[str] = mapped_column(Text, nullable=False)
    sort_by: Mapped[str] = mapped_column(String(64), default="title", nullable=False)
    sort_dir: Mapped[str] = mapped_column(String(8), default="asc", nullable=False)
    limit_count: Mapped[int] = mapped_column(Integer, default=100, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class TrackDiscoveryPref(Base):
    __tablename__ = "track_discovery_prefs"
    __table_args__ = (
        Index("ix_track_discovery_prefs_excluded", "radio_excluded", "exclude_from_stats"),
    )

    track_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("tracks.id", ondelete="CASCADE"), primary_key=True
    )
    rating: Mapped[int | None] = mapped_column(Integer, nullable=True)
    mood_tags_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    radio_excluded: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    exclude_from_stats: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class RadioSession(Base):
    __tablename__ = "radio_sessions"
    __table_args__ = (
        Index("ix_radio_sessions_active", "is_active", "updated_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(256), nullable=False)
    radio_type: Mapped[str] = mapped_column(String(32), nullable=False)
    seed_json: Mapped[str] = mapped_column(Text, nullable=False)
    queue_ids_json: Mapped[str] = mapped_column(Text, nullable=False)
    current_index: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    recent_track_ids_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    excluded_track_ids_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class DiscoveryCache(Base):
    __tablename__ = "discovery_cache"

    cache_key: Mapped[str] = mapped_column(String(128), primary_key=True)
    payload_json: Mapped[str] = mapped_column(Text, nullable=False)
    computed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class GameSession(Base):
    __tablename__ = "game_sessions"
    __table_args__ = (
        Index("ix_game_sessions_type", "game_type", "completed_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    game_type: Mapped[str] = mapped_column(String(32), nullable=False)
    difficulty: Mapped[str] = mapped_column(String(32), default="medium", nullable=False)
    score: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    max_score: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    correct_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    attempts_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    details_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class DiscoveryGoal(Base):
    __tablename__ = "discovery_goals"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    title: Mapped[str] = mapped_column(String(256), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    target_value: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    current_value: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    unlocked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )



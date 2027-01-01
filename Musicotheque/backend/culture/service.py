"""Read/query and manual link management service for the Musicotekor Culture module."""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import joinedload

from ..core.library_manager import serialize_track
from ..database.database import DatabaseManager
from ..database.models import (
    CultureAlbum,
    CultureArtist,
    CultureArtistLink,
    CultureArticle,
    CultureCollection,
    CultureGlossaryTerm,
    CultureGuidedPath,
    CultureImportRun,
    CultureMedia,
    CultureSong,
    CultureTimelineEvent,
    CultureTrackLink,
    Track,
    utcnow,
)
from .importer import import_chansonor_catalog
from .matcher import run_library_matching
from .normalization import detect_version_label, normalize_text


def _loads(raw: str | None, fallback: Any = None) -> Any:
    if not raw:
        return fallback
    try:
        return json.loads(raw)
    except Exception:
        return fallback


def _serialize_media(m: CultureMedia) -> dict[str, Any]:
    return {
        "id": m.id,
        "url": m.url,
        "thumbnail_url": m.thumbnail_url or m.url,
        "alt": m.alt,
        "kind": m.kind,
        "color": m.color,
        "author": m.author,
        "credit": m.credit,
        "attribution": m.attribution,
        "attribution_required": bool(m.attribution_required),
        "license": m.license,
        "license_url": m.license_url,
        "source": m.source,
        "source_url": m.source_url,
        "source_entity_id": m.source_entity_id,
        "retrieved_at": m.retrieved_at,
        "reusable_offline": bool(m.reusable_offline),
    }


def _active_track_links_clause():
    """Links treated as available for direct local playback (excludes rejected and ambiguous)."""
    return CultureTrackLink.confidence_level.in_(("certain", "probable", "manual_confirmed"))


class CultureService:
    """Query layer for the local Chansonor cultural catalog and its links to local tracks."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def _load_media_map(self, session, entity_type: str, entity_ids: list[int]) -> dict[int, list[dict[str, Any]]]:
        if not entity_ids:
            return {}
        rows = session.execute(
            select(CultureMedia).where(
                CultureMedia.entity_type == entity_type,
                CultureMedia.entity_id.in_(entity_ids),
            )
        ).scalars().all()
        grouped: dict[int, list[dict[str, Any]]] = {}
        for row in rows:
            grouped.setdefault(row.entity_id, []).append(_serialize_media(row))
        # Prefer reusable Wikimedia portraits first
        for items in grouped.values():
            items.sort(key=lambda x: (0 if x["reusable_offline"] else 1, 0 if x["kind"] == "portrait" else 1))
        return grouped

    def _serialize_artist_summary(
        self,
        a: CultureArtist,
        media: list[dict[str, Any]],
        song_count: int = 0,
        album_count: int = 0,
        local_track_count: int = 0,
    ) -> dict[str, Any]:
        return {
            "id": a.id,
            "source_project": a.source_project,
            "source_id": a.source_id,
            "name": a.name,
            "entity_type": a.entity_type,
            "years_active": a.years_active,
            "birth_year": a.birth_year,
            "death_year": a.death_year,
            "region": a.region,
            "country": a.country,
            "styles": _loads(a.styles_json, []),
            "tagline": a.tagline,
            "wikidata_id": a.wikidata_id,
            "musicbrainz_id": a.musicbrainz_id,
            "portrait_status": a.portrait_status,
            "verification_status": a.verification_status,
            "source_url": a.source_url,
            "license_note": a.license_note,
            "image": media[0] if media else None,
            "song_count": song_count,
            "album_count": album_count,
            "local_track_count": local_track_count,
        }

    def _serialize_album_summary(
        self,
        al: CultureAlbum,
        media: list[dict[str, Any]],
        song_count: int = 0,
        local_owned_count: int = 0,
    ) -> dict[str, Any]:
        return {
            "id": al.id,
            "source_project": al.source_project,
            "source_id": al.source_id,
            "title": al.title,
            "artist_id": al.artist_id,
            "artist_name": al.artist_name,
            "year": al.year,
            "release_date": al.release_date,
            "label": al.label,
            "country": al.country,
            "format": al.format,
            "genre": al.genre,
            "mood": al.mood,
            "description": al.description,
            "commercial_success": al.commercial_success,
            "tracks_count": al.tracks_count,
            "song_count": song_count,
            "local_owned_count": local_owned_count,
            "source_url": al.source_url,
            "license_note": al.license_note,
            "image": media[0] if media else None,
        }

    def _serialize_song_summary(
        self,
        s: CultureSong,
        media: list[dict[str, Any]],
        local_count: int = 0,
        ambiguous_count: int = 0,
    ) -> dict[str, Any]:
        return {
            "id": s.id,
            "source_project": s.source_project,
            "source_id": s.source_id,
            "title": s.title,
            "artist_id": s.artist_id,
            "artist_name": s.artist_name,
            "album_id": s.album_id,
            "album_title": s.album_title,
            "author": s.author,
            "composer": s.composer,
            "year": s.year,
            "duration_text": s.duration_text,
            "duration_seconds": s.duration_seconds,
            "style": s.style,
            "story": s.story,
            "has_analysis": bool(s.has_analysis),
            "verification_status": s.verification_status,
            "source_url": s.source_url,
            "license_note": s.license_note,
            "image": media[0] if media else None,
            "local_count": local_count,
            "has_local": local_count > 0,
            "ambiguous_count": ambiguous_count,
        }

    # ------------------------------------------------------------------
    # Stats & Import management
    # ------------------------------------------------------------------
    def get_stats(self) -> dict[str, Any]:
        with self.db.session() as session:
            artists_count = session.scalar(select(func.count(CultureArtist.id))) or 0
            albums_count = session.scalar(select(func.count(CultureAlbum.id))) or 0
            songs_count = session.scalar(select(func.count(CultureSong.id))) or 0
            analyzed_count = session.scalar(
                select(func.count(CultureSong.id)).where(CultureSong.has_analysis.is_(True))
            ) or 0
            articles_count = session.scalar(select(func.count(CultureArticle.id))) or 0
            glossary_count = session.scalar(select(func.count(CultureGlossaryTerm.id))) or 0
            timeline_count = session.scalar(select(func.count(CultureTimelineEvent.id))) or 0
            paths_count = session.scalar(select(func.count(CultureGuidedPath.id))) or 0
            collections_count = session.scalar(select(func.count(CultureCollection.id))) or 0
            media_count = session.scalar(select(func.count(CultureMedia.id))) or 0
            reusable_media_count = session.scalar(
                select(func.count(CultureMedia.id)).where(CultureMedia.reusable_offline.is_(True))
            ) or 0

            matched_songs = session.scalar(
                select(func.count(func.distinct(CultureTrackLink.culture_song_id))).where(_active_track_links_clause())
            ) or 0
            ambiguous_links = session.scalar(
                select(func.count(CultureTrackLink.id)).where(CultureTrackLink.confidence_level == "ambiguous")
            ) or 0
            certain_links = session.scalar(
                select(func.count(CultureTrackLink.id)).where(
                    CultureTrackLink.confidence_level.in_(("certain", "manual_confirmed"))
                )
            ) or 0
            probable_links = session.scalar(
                select(func.count(CultureTrackLink.id)).where(CultureTrackLink.confidence_level == "probable")
            ) or 0

            last_run = session.execute(
                select(CultureImportRun).order_by(CultureImportRun.id.desc()).limit(1)
            ).scalar_one_or_none()

            # Regions & styles facets (lightweight)
            regions = [
                r[0]
                for r in session.execute(
                    select(CultureArtist.region)
                    .where(CultureArtist.region.is_not(None))
                    .group_by(CultureArtist.region)
                    .order_by(CultureArtist.region.asc())
                ).all()
                if r[0]
            ]
            styles = [
                s[0]
                for s in session.execute(
                    select(CultureSong.style)
                    .where(CultureSong.style.is_not(None))
                    .group_by(CultureSong.style)
                    .order_by(CultureSong.style.asc())
                ).all()
                if s[0]
            ]

            return {
                "catalog_loaded": (artists_count + songs_count + albums_count) > 0,
                "artists": int(artists_count),
                "albums": int(albums_count),
                "songs": int(songs_count),
                "songs_with_analysis": int(analyzed_count),
                "articles": int(articles_count),
                "glossary_terms": int(glossary_count),
                "timeline_events": int(timeline_count),
                "guided_paths": int(paths_count),
                "collections": int(collections_count),
                "media_records": int(media_count),
                "reusable_media_records": int(reusable_media_count),
                "matched_songs": int(matched_songs),
                "certain_links": int(certain_links),
                "probable_links": int(probable_links),
                "ambiguous_links": int(ambiguous_links),
                "regions": regions,
                "styles": styles,
                "last_import": (
                    {
                        "id": last_run.id,
                        "source_project": last_run.source_project,
                        "status": last_run.status,
                        "started_at": last_run.started_at.isoformat() if last_run.started_at else None,
                        "finished_at": last_run.finished_at.isoformat() if last_run.finished_at else None,
                        "inserted": last_run.inserted_count,
                        "updated": last_run.updated_count,
                        "unchanged": last_run.unchanged_count,
                        "rejected": last_run.rejected_count,
                        "incomplete": last_run.incomplete_count,
                        "ambiguous": last_run.ambiguous_count,
                    }
                    if last_run
                    else None
                ),
            }

    def run_import(self, *, run_matching: bool = True) -> dict[str, Any]:
        report = import_chansonor_catalog(self.db)
        match_stats = run_library_matching(self.db) if run_matching else None
        return {"import": report, "matching": match_stats}

    def get_import_runs(self, limit: int = 10) -> list[dict[str, Any]]:
        safe_limit = max(1, min(limit, 50))
        with self.db.session() as session:
            rows = session.execute(
                select(CultureImportRun).order_by(CultureImportRun.id.desc()).limit(safe_limit)
            ).scalars().all()
            return [
                {
                    "id": r.id,
                    "source_project": r.source_project,
                    "source_path": r.source_path,
                    "status": r.status,
                    "started_at": r.started_at.isoformat() if r.started_at else None,
                    "finished_at": r.finished_at.isoformat() if r.finished_at else None,
                    "inserted": r.inserted_count,
                    "updated": r.updated_count,
                    "unchanged": r.unchanged_count,
                    "rejected": r.rejected_count,
                    "incomplete": r.incomplete_count,
                    "ambiguous": r.ambiguous_count,
                    "report": _loads(r.report_json),
                }
                for r in rows
            ]

    # ------------------------------------------------------------------
    # Artists
    # ------------------------------------------------------------------
    def list_artists(
        self,
        *,
        search: str | None = None,
        region: str | None = None,
        style: str | None = None,
        local_only: bool = False,
        offset: int = 0,
        limit: int = 48,
    ) -> dict[str, Any]:
        safe_limit = max(1, min(limit, 200))
        safe_offset = max(0, offset)

        with self.db.session() as session:
            stmt = select(CultureArtist)
            if search and search.strip():
                norm_q = normalize_text(search)
                raw_q = f"%{search.strip()}%"
                stmt = stmt.where(
                    or_(
                        CultureArtist.normalized_name.like(f"%{norm_q}%"),
                        CultureArtist.name.ilike(raw_q),
                        CultureArtist.tagline.ilike(raw_q),
                        CultureArtist.styles_json.ilike(raw_q),
                        CultureArtist.region.ilike(raw_q),
                    )
                )
            if region and region.strip():
                stmt = stmt.where(CultureArtist.region == region.strip())
            if style and style.strip():
                stmt = stmt.where(CultureArtist.styles_json.ilike(f"%{style.strip()}%"))

            if local_only:
                matched_artist_ids = (
                    select(CultureSong.artist_id)
                    .join(CultureTrackLink, CultureTrackLink.culture_song_id == CultureSong.id)
                    .where(_active_track_links_clause(), CultureSong.artist_id.is_not(None))
                    .distinct()
                )
                stmt = stmt.where(CultureArtist.id.in_(matched_artist_ids))

            total = session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
            rows = session.execute(
                stmt.order_by(CultureArtist.name.asc()).offset(safe_offset).limit(safe_limit)
            ).scalars().all()

            ids = [a.id for a in rows]
            media_map = self._load_media_map(session, "artist", ids)

            song_counts = dict(
                session.execute(
                    select(CultureSong.artist_id, func.count(CultureSong.id))
                    .where(CultureSong.artist_id.in_(ids))
                    .group_by(CultureSong.artist_id)
                ).all()
            ) if ids else {}
            album_counts = dict(
                session.execute(
                    select(CultureAlbum.artist_id, func.count(CultureAlbum.id))
                    .where(CultureAlbum.artist_id.in_(ids))
                    .group_by(CultureAlbum.artist_id)
                ).all()
            ) if ids else {}
            local_counts = dict(
                session.execute(
                    select(CultureSong.artist_id, func.count(func.distinct(CultureTrackLink.track_id)))
                    .join(CultureTrackLink, CultureTrackLink.culture_song_id == CultureSong.id)
                    .where(CultureSong.artist_id.in_(ids), _active_track_links_clause())
                    .group_by(CultureSong.artist_id)
                ).all()
            ) if ids else {}

            items = [
                self._serialize_artist_summary(
                    a,
                    media_map.get(a.id, []),
                    song_count=int(song_counts.get(a.id, 0)),
                    album_count=int(album_counts.get(a.id, 0)),
                    local_track_count=int(local_counts.get(a.id, 0)),
                )
                for a in rows
            ]
            return {"items": items, "total": int(total), "offset": safe_offset, "limit": safe_limit}

    def get_artist_detail(self, artist_id: int) -> dict[str, Any] | None:
        with self.db.session() as session:
            artist = session.get(CultureArtist, artist_id)
            if artist is None:
                return None

            media = self._load_media_map(session, "artist", [artist.id]).get(artist.id, [])

            albums = session.execute(
                select(CultureAlbum)
                .where(CultureAlbum.artist_id == artist.id)
                .order_by(CultureAlbum.year.asc().nulls_last(), CultureAlbum.title.asc())
            ).scalars().all()
            alb_ids = [al.id for al in albums]
            alb_media = self._load_media_map(session, "album", alb_ids)

            alb_song_counts = dict(
                session.execute(
                    select(CultureSong.album_id, func.count(CultureSong.id))
                    .where(CultureSong.album_id.in_(alb_ids))
                    .group_by(CultureSong.album_id)
                ).all()
            ) if alb_ids else {}
            alb_local_counts = dict(
                session.execute(
                    select(CultureSong.album_id, func.count(func.distinct(CultureTrackLink.culture_song_id)))
                    .join(CultureTrackLink, CultureTrackLink.culture_song_id == CultureSong.id)
                    .where(CultureSong.album_id.in_(alb_ids), _active_track_links_clause())
                    .group_by(CultureSong.album_id)
                ).all()
            ) if alb_ids else {}

            songs = session.execute(
                select(CultureSong)
                .where(CultureSong.artist_id == artist.id)
                .order_by(CultureSong.year.asc().nulls_last(), CultureSong.title.asc())
            ).scalars().all()
            song_ids = [s.id for s in songs]
            song_media = self._load_media_map(session, "song", song_ids)

            # Local tracks linked to any of this artist's cultural songs OR via artist link
            track_links = session.execute(
                select(CultureTrackLink)
                .options(
                    joinedload(CultureTrackLink.track).joinedload(Track.artist),
                    joinedload(CultureTrackLink.track).joinedload(Track.album),
                    joinedload(CultureTrackLink.track).joinedload(Track.genre),
                    joinedload(CultureTrackLink.track).joinedload(Track.album_artist),
                )
                .where(CultureTrackLink.culture_song_id.in_(song_ids))
            ).scalars().all() if song_ids else []

            links_by_song: dict[int, list[CultureTrackLink]] = {}
            local_tracks_map: dict[int, dict[str, Any]] = {}
            for lnk in track_links:
                links_by_song.setdefault(lnk.culture_song_id, []).append(lnk)
                if lnk.confidence_level in ("certain", "probable", "manual_confirmed") and lnk.track:
                    local_tracks_map[lnk.track.id] = serialize_track(lnk.track)

            # Also include tracks directly belonging to a confirmed/certain linked local Artist
            artist_links = session.execute(
                select(CultureArtistLink).where(
                    CultureArtistLink.culture_artist_id == artist.id,
                    CultureArtistLink.confidence_level.in_(("certain", "probable", "manual_confirmed")),
                )
            ).scalars().all()
            linked_local_artist_ids = [al.local_artist_id for al in artist_links]
            if linked_local_artist_ids:
                direct_tracks = session.execute(
                    select(Track)
                    .options(joinedload(Track.artist), joinedload(Track.album), joinedload(Track.genre), joinedload(Track.album_artist))
                    .where(Track.artist_id.in_(linked_local_artist_ids))
                    .order_by(Track.year.asc().nulls_last(), Track.title.asc())
                ).scalars().all()
                for tr in direct_tracks:
                    local_tracks_map.setdefault(tr.id, serialize_track(tr))

            # Related encyclopedia articles
            all_articles = session.execute(select(CultureArticle)).scalars().all()
            related_articles = [
                {
                    "id": art.id,
                    "source_id": art.source_id,
                    "title": art.title,
                    "subtitle": art.subtitle,
                    "category": art.category,
                    "period": art.period,
                }
                for art in all_articles
                if artist.source_id in (_loads(art.related_artist_ids_json, []) or [])
            ]

            serialized_songs = [
                self._serialize_song_summary(
                    s,
                    song_media.get(s.id, []),
                    local_count=sum(
                        1 for l in links_by_song.get(s.id, []) if l.confidence_level in ("certain", "probable", "manual_confirmed")
                    ),
                    ambiguous_count=sum(
                        1 for l in links_by_song.get(s.id, []) if l.confidence_level == "ambiguous"
                    ),
                )
                for s in songs
            ]

            summary = self._serialize_artist_summary(
                artist,
                media,
                song_count=len(songs),
                album_count=len(albums),
                local_track_count=len(local_tracks_map),
            )
            return {
                **summary,
                "aliases": _loads(artist.aliases_json, []),
                "biography": artist.biography,
                "historical_context": artist.historical_context,
                "influences": _loads(artist.influences_json, []),
                "gallery": media,
                "albums": [
                    self._serialize_album_summary(
                        al,
                        alb_media.get(al.id, []),
                        song_count=int(alb_song_counts.get(al.id, 0)),
                        local_owned_count=int(alb_local_counts.get(al.id, 0)),
                    )
                    for al in albums
                ],
                "songs": serialized_songs,
                "local_tracks": list(local_tracks_map.values()),
                "related_articles": related_articles,
                "linked_local_artist_ids": linked_local_artist_ids,
            }

    # ------------------------------------------------------------------
    # Albums
    # ------------------------------------------------------------------
    def list_albums(
        self,
        *,
        search: str | None = None,
        artist_id: int | None = None,
        format_filter: str | None = None,
        local_only: bool = False,
        offset: int = 0,
        limit: int = 48,
    ) -> dict[str, Any]:
        safe_limit = max(1, min(limit, 200))
        safe_offset = max(0, offset)
        with self.db.session() as session:
            stmt = select(CultureAlbum)
            if search and search.strip():
                norm_q = normalize_text(search)
                raw_q = f"%{search.strip()}%"
                stmt = stmt.where(
                    or_(
                        CultureAlbum.normalized_title.like(f"%{norm_q}%"),
                        CultureAlbum.title.ilike(raw_q),
                        CultureAlbum.artist_name.ilike(raw_q),
                        CultureAlbum.mood.ilike(raw_q),
                    )
                )
            if artist_id is not None:
                stmt = stmt.where(CultureAlbum.artist_id == artist_id)
            if format_filter and format_filter.strip():
                stmt = stmt.where(CultureAlbum.format == format_filter.strip())
            if local_only:
                matched_alb_ids = (
                    select(CultureSong.album_id)
                    .join(CultureTrackLink, CultureTrackLink.culture_song_id == CultureSong.id)
                    .where(_active_track_links_clause(), CultureSong.album_id.is_not(None))
                    .distinct()
                )
                stmt = stmt.where(CultureAlbum.id.in_(matched_alb_ids))

            total = session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
            rows = session.execute(
                stmt.order_by(CultureAlbum.year.desc().nulls_last(), CultureAlbum.title.asc())
                .offset(safe_offset)
                .limit(safe_limit)
            ).scalars().all()
            ids = [a.id for a in rows]
            media_map = self._load_media_map(session, "album", ids)
            song_counts = dict(
                session.execute(
                    select(CultureSong.album_id, func.count(CultureSong.id))
                    .where(CultureSong.album_id.in_(ids))
                    .group_by(CultureSong.album_id)
                ).all()
            ) if ids else {}
            local_counts = dict(
                session.execute(
                    select(CultureSong.album_id, func.count(func.distinct(CultureTrackLink.culture_song_id)))
                    .join(CultureTrackLink, CultureTrackLink.culture_song_id == CultureSong.id)
                    .where(CultureSong.album_id.in_(ids), _active_track_links_clause())
                    .group_by(CultureSong.album_id)
                ).all()
            ) if ids else {}

            return {
                "items": [
                    self._serialize_album_summary(
                        al,
                        media_map.get(al.id, []),
                        song_count=int(song_counts.get(al.id, 0)),
                        local_owned_count=int(local_counts.get(al.id, 0)),
                    )
                    for al in rows
                ],
                "total": int(total),
                "offset": safe_offset,
                "limit": safe_limit,
            }

    def get_album_detail(self, album_id: int) -> dict[str, Any] | None:
        with self.db.session() as session:
            album = session.get(CultureAlbum, album_id)
            if album is None:
                return None
            media = self._load_media_map(session, "album", [album.id]).get(album.id, [])
            songs = session.execute(
                select(CultureSong)
                .where(CultureSong.album_id == album.id)
                .order_by(CultureSong.year.asc().nulls_last(), CultureSong.title.asc())
            ).scalars().all()
            song_ids = [s.id for s in songs]
            song_media = self._load_media_map(session, "song", song_ids)

            links = session.execute(
                select(CultureTrackLink)
                .options(
                    joinedload(CultureTrackLink.track).joinedload(Track.artist),
                    joinedload(CultureTrackLink.track).joinedload(Track.album),
                    joinedload(CultureTrackLink.track).joinedload(Track.genre),
                    joinedload(CultureTrackLink.track).joinedload(Track.album_artist),
                )
                .where(CultureTrackLink.culture_song_id.in_(song_ids))
            ).scalars().all() if song_ids else []

            links_by_song: dict[int, list[dict[str, Any]]] = {}
            owned_songs = 0
            playable_tracks: list[dict[str, Any]] = []
            for lnk in links:
                if lnk.confidence_level in ("certain", "probable", "manual_confirmed") and lnk.track:
                    links_by_song.setdefault(lnk.culture_song_id, []).append(
                        {
                            "link_id": lnk.id,
                            "confidence_level": lnk.confidence_level,
                            "score": lnk.score,
                            "version_label": lnk.version_label,
                            "track": serialize_track(lnk.track),
                        }
                    )

            song_items = []
            for s in songs:
                matched = links_by_song.get(s.id, [])
                if matched:
                    owned_songs += 1
                    playable_tracks.append(matched[0]["track"])
                song_items.append(
                    {
                        **self._serialize_song_summary(s, song_media.get(s.id, []), local_count=len(matched)),
                        "local_matches": matched,
                    }
                )

            summary = self._serialize_album_summary(
                album,
                media,
                song_count=len(songs),
                local_owned_count=owned_songs,
            )
            return {
                **summary,
                "gallery": media,
                "songs": song_items,
                "playable_tracks": playable_tracks,
            }

    # ------------------------------------------------------------------
    # Songs
    # ------------------------------------------------------------------
    def list_songs(
        self,
        *,
        search: str | None = None,
        artist_id: int | None = None,
        album_id: int | None = None,
        style: str | None = None,
        analyzed_only: bool = False,
        local_only: bool = False,
        offset: int = 0,
        limit: int = 50,
    ) -> dict[str, Any]:
        safe_limit = max(1, min(limit, 200))
        safe_offset = max(0, offset)
        with self.db.session() as session:
            stmt = select(CultureSong)
            if search and search.strip():
                norm_q = normalize_text(search)
                raw_q = f"%{search.strip()}%"
                stmt = stmt.where(
                    or_(
                        CultureSong.normalized_title.like(f"%{norm_q}%"),
                        CultureSong.title.ilike(raw_q),
                        CultureSong.artist_name.ilike(raw_q),
                        CultureSong.album_title.ilike(raw_q),
                        CultureSong.style.ilike(raw_q),
                        CultureSong.story.ilike(raw_q),
                    )
                )
            if artist_id is not None:
                stmt = stmt.where(CultureSong.artist_id == artist_id)
            if album_id is not None:
                stmt = stmt.where(CultureSong.album_id == album_id)
            if style and style.strip():
                stmt = stmt.where(CultureSong.style == style.strip())
            if analyzed_only:
                stmt = stmt.where(CultureSong.has_analysis.is_(True))
            if local_only:
                matched_song_ids = (
                    select(CultureTrackLink.culture_song_id)
                    .where(_active_track_links_clause())
                    .distinct()
                )
                stmt = stmt.where(CultureSong.id.in_(matched_song_ids))

            total = session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
            rows = session.execute(
                stmt.order_by(CultureSong.has_analysis.desc(), CultureSong.year.desc().nulls_last(), CultureSong.title.asc())
                .offset(safe_offset)
                .limit(safe_limit)
            ).scalars().all()
            ids = [s.id for s in rows]
            media_map = self._load_media_map(session, "song", ids)
            local_counts = dict(
                session.execute(
                    select(CultureTrackLink.culture_song_id, func.count(CultureTrackLink.id))
                    .where(CultureTrackLink.culture_song_id.in_(ids), _active_track_links_clause())
                    .group_by(CultureTrackLink.culture_song_id)
                ).all()
            ) if ids else {}
            ambig_counts = dict(
                session.execute(
                    select(CultureTrackLink.culture_song_id, func.count(CultureTrackLink.id))
                    .where(CultureTrackLink.culture_song_id.in_(ids), CultureTrackLink.confidence_level == "ambiguous")
                    .group_by(CultureTrackLink.culture_song_id)
                ).all()
            ) if ids else {}

            return {
                "items": [
                    self._serialize_song_summary(
                        s,
                        media_map.get(s.id, []),
                        local_count=int(local_counts.get(s.id, 0)),
                        ambiguous_count=int(ambig_counts.get(s.id, 0)),
                    )
                    for s in rows
                ],
                "total": int(total),
                "offset": safe_offset,
                "limit": safe_limit,
            }

    def get_song_detail(self, song_id: int) -> dict[str, Any] | None:
        with self.db.session() as session:
            song = session.get(CultureSong, song_id)
            if song is None:
                return None
            media = self._load_media_map(session, "song", [song.id]).get(song.id, [])
            links = session.execute(
                select(CultureTrackLink)
                .options(
                    joinedload(CultureTrackLink.track).joinedload(Track.artist),
                    joinedload(CultureTrackLink.track).joinedload(Track.album),
                    joinedload(CultureTrackLink.track).joinedload(Track.genre),
                    joinedload(CultureTrackLink.track).joinedload(Track.album_artist),
                )
                .where(CultureTrackLink.culture_song_id == song.id)
                .order_by(CultureTrackLink.score.desc())
            ).scalars().all()

            local_matches = []
            ambiguous_matches = []
            for lnk in links:
                if not lnk.track:
                    continue
                entry = {
                    "link_id": lnk.id,
                    "confidence_level": lnk.confidence_level,
                    "score": lnk.score,
                    "match_method": lnk.match_method,
                    "version_label": lnk.version_label,
                    "is_user_verified": bool(lnk.is_user_verified),
                    "notes": lnk.notes,
                    "track": serialize_track(lnk.track),
                }
                if lnk.confidence_level in ("certain", "probable", "manual_confirmed"):
                    local_matches.append(entry)
                elif lnk.confidence_level == "ambiguous":
                    ambiguous_matches.append(entry)

            # Related encyclopedia articles
            all_articles = session.execute(select(CultureArticle)).scalars().all()
            related_articles = [
                {
                    "id": art.id,
                    "source_id": art.source_id,
                    "title": art.title,
                    "subtitle": art.subtitle,
                    "category": art.category,
                }
                for art in all_articles
                if song.source_id in (_loads(art.related_song_ids_json, []) or [])
            ]

            summary = self._serialize_song_summary(
                song,
                media,
                local_count=len(local_matches),
                ambiguous_count=len(ambiguous_matches),
            )
            return {
                **summary,
                "arranger": song.arranger,
                "analysis": _loads(song.analysis_json),
                "historical_context": song.historical_context,
                "reprises": _loads(song.reprises_json, []),
                "distinctions": _loads(song.distinctions_json, []),
                "musicbrainz_id": song.musicbrainz_id,
                "isrc": song.isrc,
                "wikidata_id": song.wikidata_id,
                "gallery": media,
                "local_matches": local_matches,
                "ambiguous_matches": ambiguous_matches,
                "related_articles": related_articles,
            }

    # ------------------------------------------------------------------
    # Editorial sections: Encyclopedia, Glossary, Timeline, Guided Paths, Collections
    # ------------------------------------------------------------------
    def list_articles(self, category: str | None = None) -> dict[str, Any]:
        with self.db.session() as session:
            stmt = select(CultureArticle)
            if category and category.strip():
                stmt = stmt.where(CultureArticle.category == category.strip())
            rows = session.execute(stmt.order_by(CultureArticle.title.asc())).scalars().all()
            cats = [
                r[0]
                for r in session.execute(
                    select(CultureArticle.category)
                    .where(CultureArticle.category.is_not(None))
                    .group_by(CultureArticle.category)
                    .order_by(CultureArticle.category.asc())
                ).all()
                if r[0]
            ]
            # Resolve source_ids to internal IDs so clicking links works instantly
            all_artist_ids = {
                a.source_id: {"id": a.id, "name": a.name}
                for a in session.execute(select(CultureArtist)).scalars().all()
            }
            all_song_ids = {
                s.source_id: {"id": s.id, "title": s.title, "artist_name": s.artist_name}
                for s in session.execute(select(CultureSong)).scalars().all()
            }
            all_album_ids = {
                al.source_id: {"id": al.id, "title": al.title, "artist_name": al.artist_name}
                for al in session.execute(select(CultureAlbum)).scalars().all()
            }
            items = []
            for art in rows:
                rel_a = [all_artist_ids[sid] for sid in (_loads(art.related_artist_ids_json, []) or []) if sid in all_artist_ids]
                rel_s = [all_song_ids[sid] for sid in (_loads(art.related_song_ids_json, []) or []) if sid in all_song_ids]
                rel_al = [all_album_ids[sid] for sid in (_loads(art.related_album_ids_json, []) or []) if sid in all_album_ids]
                items.append(
                    {
                        "id": art.id,
                        "source_id": art.source_id,
                        "title": art.title,
                        "subtitle": art.subtitle,
                        "category": art.category,
                        "period": art.period,
                        "reading_time": art.reading_time,
                        "color": art.color,
                        "summary": art.summary,
                        "key_dates": _loads(art.key_dates_json, []),
                        "sections": _loads(art.sections_json, []),
                        "related_artists": rel_a,
                        "related_songs": rel_s,
                        "related_albums": rel_al,
                        "sources": _loads(art.sources_json, []),
                    }
                )
            return {"items": items, "categories": cats}

    def list_glossary(self, search: str | None = None, category: str | None = None) -> dict[str, Any]:
        with self.db.session() as session:
            stmt = select(CultureGlossaryTerm)
            if search and search.strip():
                norm_q = normalize_text(search)
                raw_q = f"%{search.strip()}%"
                stmt = stmt.where(
                    or_(
                        CultureGlossaryTerm.normalized_term.like(f"%{norm_q}%"),
                        CultureGlossaryTerm.term.ilike(raw_q),
                        CultureGlossaryTerm.definition.ilike(raw_q),
                    )
                )
            if category and category.strip():
                stmt = stmt.where(CultureGlossaryTerm.category == category.strip())
            rows = session.execute(stmt.order_by(CultureGlossaryTerm.term.asc())).scalars().all()
            cats = [
                r[0]
                for r in session.execute(
                    select(CultureGlossaryTerm.category)
                    .where(CultureGlossaryTerm.category.is_not(None))
                    .group_by(CultureGlossaryTerm.category)
                    .order_by(CultureGlossaryTerm.category.asc())
                ).all()
                if r[0]
            ]
            return {
                "categories": cats,
                "items": [
                    {
                        "id": t.id,
                        "source_id": t.source_id,
                        "term": t.term,
                        "category": t.category,
                        "subcategory": t.subcategory,
                        "definition": t.definition,
                        "everyday_meaning": t.everyday_meaning,
                        "song_meaning": t.song_meaning,
                        "examples": _loads(t.examples_json, []),
                        "related_terms": _loads(t.related_terms_json, []),
                    }
                    for t in rows
                ],
            }

    def list_timeline(self) -> dict[str, Any]:
        with self.db.session() as session:
            rows = session.execute(
                select(CultureTimelineEvent).order_by(CultureTimelineEvent.year.asc().nulls_last())
            ).scalars().all()
            ids = [r.id for r in rows]
            media_map = self._load_media_map(session, "timeline", ids)
            return {
                "items": [
                    {
                        "id": ev.id,
                        "source_id": ev.source_id,
                        "year": ev.year,
                        "period": ev.period,
                        "category": ev.category,
                        "title": ev.title,
                        "sources": _loads(ev.sources_json, []),
                        "image": (media_map.get(ev.id) or [None])[0],
                    }
                    for ev in rows
                ]
            }

    def list_guided_paths(self) -> dict[str, Any]:
        with self.db.session() as session:
            rows = session.execute(select(CultureGuidedPath).order_by(CultureGuidedPath.title.asc())).scalars().all()
            return {
                "items": [
                    {
                        "id": p.id,
                        "source_id": p.source_id,
                        "title": p.title,
                        "subtitle": p.subtitle,
                        "theme_label": p.theme_label,
                        "duration_label": p.duration_label,
                        "color": p.color,
                        "introduction": p.introduction,
                        "conclusion": p.conclusion,
                        "steps": _loads(p.steps_json, []),
                    }
                    for p in rows
                ]
            }

    def list_collections(self) -> dict[str, Any]:
        with self.db.session() as session:
            rows = session.execute(select(CultureCollection).order_by(CultureCollection.title.asc())).scalars().all()
            return {
                "items": [
                    {
                        "id": c.id,
                        "source_id": c.source_id,
                        "title": c.title,
                        "subtitle": c.subtitle,
                        "description": c.description,
                        "color": c.color,
                        "criteria": _loads(c.criteria_json),
                    }
                    for c in rows
                ]
            }

    # ------------------------------------------------------------------
    # Transversal search (cultural + local status)
    # ------------------------------------------------------------------
    def search(self, query: str, limit: int = 8) -> dict[str, Any]:
        q = (query or "").strip()
        if not q:
            return {"artists": [], "albums": [], "songs": [], "articles": [], "timeline": [], "glossary": []}
        safe_limit = max(1, min(limit, 30))
        artists = self.list_artists(search=q, limit=safe_limit)["items"]
        albums = self.list_albums(search=q, limit=safe_limit)["items"]
        songs = self.list_songs(search=q, limit=safe_limit)["items"]
        norm_q = normalize_text(q)
        raw_q = f"%{q}%"
        with self.db.session() as session:
            articles = [
                {"id": a.id, "title": a.title, "category": a.category, "period": a.period}
                for a in session.execute(
                    select(CultureArticle)
                    .where(or_(CultureArticle.title.ilike(raw_q), CultureArticle.summary.ilike(raw_q)))
                    .limit(safe_limit)
                ).scalars().all()
            ]
            timeline = [
                {"id": ev.id, "year": ev.year, "title": ev.title, "period": ev.period}
                for ev in session.execute(
                    select(CultureTimelineEvent)
                    .where(or_(CultureTimelineEvent.title.ilike(raw_q), CultureTimelineEvent.period.ilike(raw_q)))
                    .order_by(CultureTimelineEvent.year.asc())
                    .limit(safe_limit)
                ).scalars().all()
            ]
            glossary = [
                {"id": g.id, "term": g.term, "category": g.category, "definition": g.definition}
                for g in session.execute(
                    select(CultureGlossaryTerm)
                    .where(
                        or_(
                            CultureGlossaryTerm.normalized_term.like(f"%{norm_q}%"),
                            CultureGlossaryTerm.definition.ilike(raw_q),
                        )
                    )
                    .limit(safe_limit)
                ).scalars().all()
            ]
        return {
            "artists": artists,
            "albums": albums,
            "songs": songs,
            "articles": articles,
            "timeline": timeline,
            "glossary": glossary,
        }

    # ------------------------------------------------------------------
    # Matches review & manual validation
    # ------------------------------------------------------------------
    def list_matches(
        self,
        *,
        confidence: str | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> dict[str, Any]:
        safe_limit = max(1, min(limit, 200))
        safe_offset = max(0, offset)
        with self.db.session() as session:
            stmt = select(CultureTrackLink).options(
                joinedload(CultureTrackLink.culture_song),
                joinedload(CultureTrackLink.track).joinedload(Track.artist),
                joinedload(CultureTrackLink.track).joinedload(Track.album),
                joinedload(CultureTrackLink.track).joinedload(Track.genre),
                joinedload(CultureTrackLink.track).joinedload(Track.album_artist),
            )
            if confidence and confidence.strip() and confidence != "all":
                stmt = stmt.where(CultureTrackLink.confidence_level == confidence.strip())
            total = session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
            rows = session.execute(
                stmt.order_by(CultureTrackLink.score.desc(), CultureTrackLink.id.desc())
                .offset(safe_offset)
                .limit(safe_limit)
            ).scalars().all()
            items = [
                {
                    "id": lnk.id,
                    "culture_song_id": lnk.culture_song_id,
                    "track_id": lnk.track_id,
                    "confidence_level": lnk.confidence_level,
                    "score": lnk.score,
                    "match_method": lnk.match_method,
                    "version_label": lnk.version_label,
                    "is_user_verified": bool(lnk.is_user_verified),
                    "notes": lnk.notes,
                    "culture_song": {
                        "id": lnk.culture_song.id,
                        "title": lnk.culture_song.title,
                        "artist_name": lnk.culture_song.artist_name,
                        "album_title": lnk.culture_song.album_title,
                        "year": lnk.culture_song.year,
                    } if lnk.culture_song else None,
                    "track": serialize_track(lnk.track) if lnk.track else None,
                }
                for lnk in rows
            ]
            return {"items": items, "total": int(total), "offset": safe_offset, "limit": safe_limit}

    def run_matching(self) -> dict[str, Any]:
        return run_library_matching(self.db)

    def update_match(self, link_id: int, status: str, notes: str | None = None) -> dict[str, Any] | None:
        if status not in ("manual_confirmed", "manual_rejected"):
            raise ValueError("Statut invalide : utilisez 'manual_confirmed' ou 'manual_rejected'.")
        with self.db.session(write=True) as session:
            lnk = session.get(CultureTrackLink, link_id)
            if lnk is None:
                return None
            lnk.confidence_level = status
            lnk.is_user_verified = True
            if notes is not None:
                lnk.notes = notes.strip() or None
            lnk.updated_at = utcnow()
            return {
                "id": lnk.id,
                "culture_song_id": lnk.culture_song_id,
                "track_id": lnk.track_id,
                "confidence_level": lnk.confidence_level,
                "is_user_verified": bool(lnk.is_user_verified),
                "notes": lnk.notes,
            }

    def create_manual_link(
        self,
        culture_song_id: int,
        track_id: int,
        *,
        version_label: str | None = None,
        notes: str | None = None,
    ) -> dict[str, Any]:
        with self.db.session(write=True) as session:
            song = session.get(CultureSong, culture_song_id)
            track = session.execute(
                select(Track).options(joinedload(Track.album)).where(Track.id == track_id)
            ).scalar_one_or_none()
            if song is None:
                raise LookupError("Fiche chanson introuvable.")
            if track is None:
                raise LookupError("Fichier local introuvable.")

            existing = session.execute(
                select(CultureTrackLink).where(
                    CultureTrackLink.culture_song_id == culture_song_id,
                    CultureTrackLink.track_id == track_id,
                )
            ).scalar_one_or_none()
            label = version_label or detect_version_label(
                track.title, track.album.title if track.album else None, track.file_path
            )
            now = utcnow()
            if existing:
                existing.confidence_level = "manual_confirmed"
                existing.score = 1.0
                existing.match_method = "manual_user"
                existing.version_label = label
                existing.is_user_verified = True
                if notes is not None:
                    existing.notes = notes.strip() or None
                existing.updated_at = now
                lnk = existing
            else:
                lnk = CultureTrackLink(
                    culture_song_id=culture_song_id,
                    track_id=track_id,
                    confidence_level="manual_confirmed",
                    score=1.0,
                    match_method="manual_user",
                    version_label=label,
                    is_user_verified=True,
                    notes=notes.strip() if notes else None,
                    created_at=now,
                    updated_at=now,
                )
                session.add(lnk)
                session.flush()
            return {
                "id": lnk.id,
                "culture_song_id": lnk.culture_song_id,
                "track_id": lnk.track_id,
                "confidence_level": lnk.confidence_level,
                "score": lnk.score,
                "version_label": lnk.version_label,
                "is_user_verified": True,
            }

    def delete_link(self, link_id: int) -> bool:
        with self.db.session(write=True) as session:
            lnk = session.get(CultureTrackLink, link_id)
            if lnk is None:
                return False
            session.delete(lnk)
            return True

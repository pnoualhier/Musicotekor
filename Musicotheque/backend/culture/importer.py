"""Idempotent, transactional importer for the Chansonor editorial catalog.

Guarantees:
- Never modifies, copies, moves, or deletes local audio files.
- Never overwrites personal Musicotekor data (favorites, playlists, play counts, confirmed links).
- Never imports protected lyrics fields.
- Never downloads or redistributes external images automatically; stores only attributed metadata.
- Records full provenance, content hash diffing (inserted / updated / unchanged), rejected, and incomplete items.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from sqlalchemy import select

from ..database.database import DatabaseManager
from ..database.models import (
    CultureAlbum,
    CultureArtist,
    CultureArticle,
    CultureCollection,
    CultureGlossaryTerm,
    CultureGuidedPath,
    CultureImportRun,
    CultureMedia,
    CultureSong,
    CultureTimelineEvent,
    utcnow,
)
from ..utils.logger import get_logger
from .normalization import (
    is_reusable_license,
    is_safe_http_url,
    normalize_text,
    parse_duration_seconds,
    parse_years_range,
)

logger = get_logger("culture.importer")

DEFAULT_CATALOG_PATH = Path(__file__).resolve().parent / "data" / "chansonor_catalog.json"
FORBIDDEN_LYRICS_KEYS = {"lyrics", "fullLyrics", "lyricsText", "paroles", "fullText"}


def _json_dumps(value: Any) -> str | None:
    if value is None:
        return None
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def _record_hash(payload: dict[str, Any]) -> str:
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _strip_forbidden(value: Any) -> Any:
    if isinstance(value, list):
        return [_strip_forbidden(x) for x in value]
    if isinstance(value, dict):
        return {k: _strip_forbidden(v) for k, v in value.items() if k not in FORBIDDEN_LYRICS_KEYS}
    return value


@dataclass
class EntityCounter:
    inserted: int = 0
    updated: int = 0
    unchanged: int = 0
    rejected: int = 0
    incomplete: int = 0

    def to_dict(self) -> dict[str, int]:
        return {
            "inserted": self.inserted,
            "updated": self.updated,
            "unchanged": self.unchanged,
            "rejected": self.rejected,
            "incomplete": self.incomplete,
        }


@dataclass
class ImportReport:
    source_project: str
    source_path: str
    status: str = "completed"
    entities: dict[str, EntityCounter] = field(default_factory=dict)
    media_inserted: int = 0
    rejected_items: list[dict[str, Any]] = field(default_factory=list)
    incomplete_items: list[dict[str, Any]] = field(default_factory=list)
    ambiguous_items: list[dict[str, Any]] = field(default_factory=list)
    run_id: int | None = None

    def counter(self, name: str) -> EntityCounter:
        if name not in self.entities:
            self.entities[name] = EntityCounter()
        return self.entities[name]

    @property
    def total_inserted(self) -> int:
        return sum(c.inserted for c in self.entities.values())

    @property
    def total_updated(self) -> int:
        return sum(c.updated for c in self.entities.values())

    @property
    def total_unchanged(self) -> int:
        return sum(c.unchanged for c in self.entities.values())

    @property
    def total_rejected(self) -> int:
        return sum(c.rejected for c in self.entities.values())

    @property
    def total_incomplete(self) -> int:
        return sum(c.incomplete for c in self.entities.values())

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "source_project": self.source_project,
            "source_path": self.source_path,
            "status": self.status,
            "totals": {
                "inserted": self.total_inserted,
                "updated": self.total_updated,
                "unchanged": self.total_unchanged,
                "rejected": self.total_rejected,
                "incomplete": self.total_incomplete,
                "ambiguous": len(self.ambiguous_items),
                "media_inserted": self.media_inserted,
            },
            "entities": {k: v.to_dict() for k, v in self.entities.items()},
            "rejected_sample": self.rejected_items[:50],
            "incomplete_sample": self.incomplete_items[:50],
            "ambiguous_sample": self.ambiguous_items[:50],
        }


def _upsert_media(
    session,
    existing_keys: set[tuple[str, int, str]],
    entity_type: str,
    entity_id: int,
    raw_media: dict[str, Any] | None,
    fallback_alt: str | None = None,
) -> bool:
    if not raw_media or not isinstance(raw_media, dict):
        return False
    url = str(raw_media.get("url") or "").strip()
    if not is_safe_http_url(url):
        return False
    key = (entity_type, entity_id, url)
    if key in existing_keys:
        return False

    thumb_raw = str(raw_media.get("thumbnail_url") or raw_media.get("thumbnailUrl") or "").strip()
    thumb = thumb_raw if is_safe_http_url(thumb_raw) else None
    license_str = raw_media.get("license")
    license_url_raw = raw_media.get("license_url") or raw_media.get("licenseUrl")
    source_url_raw = raw_media.get("source_url") or raw_media.get("sourceUrl")
    source = raw_media.get("source")
    reusable = bool(source == "Wikimedia" and is_reusable_license(license_str))

    media = CultureMedia(
        entity_type=entity_type,
        entity_id=entity_id,
        url=url[:2048],
        thumbnail_url=thumb[:2048] if thumb else None,
        alt=str(raw_media.get("alt") or fallback_alt or "")[:512] or None,
        kind=str(raw_media.get("kind") or "image")[:64],
        color=str(raw_media.get("color"))[:32] if raw_media.get("color") else None,
        author=str(raw_media.get("author"))[:512] if raw_media.get("author") else None,
        credit=str(raw_media.get("credit")) if raw_media.get("credit") else None,
        attribution=str(raw_media.get("attribution") or raw_media.get("credit") or raw_media.get("author") or "") or None,
        attribution_required=bool(raw_media.get("attribution_required") or raw_media.get("attributionRequired")),
        license=str(license_str)[:256] if license_str else None,
        license_url=str(license_url_raw)[:1024] if is_safe_http_url(license_url_raw) else None,
        source=str(source)[:128] if source else None,
        source_url=str(source_url_raw)[:2048] if is_safe_http_url(source_url_raw) else None,
        source_entity_id=str(raw_media.get("entity_id") or raw_media.get("entityId") or "")[:128] or None,
        retrieved_at=str(raw_media.get("retrieved_at") or raw_media.get("retrievedAt") or "")[:64] or None,
        reusable_offline=reusable,
    )
    session.add(media)
    existing_keys.add(key)
    return True


def import_chansonor_catalog(
    db: DatabaseManager,
    catalog_path: Path | str | None = None,
    *,
    payload_override: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Import or incrementally update the Chansonor editorial catalog inside SQLite."""
    target_path = Path(catalog_path) if catalog_path is not None else DEFAULT_CATALOG_PATH
    if payload_override is not None:
        raw_catalog = _strip_forbidden(payload_override)
        source_label = str(catalog_path or "inline-payload")
    else:
        if not target_path.is_file():
            raise FileNotFoundError(f"Catalogue Chansonor introuvable : {target_path}")
        raw_catalog = _strip_forbidden(json.loads(target_path.read_text(encoding="utf-8")))
        source_label = str(target_path)

    meta = raw_catalog.get("meta") or {}
    source_project = str(meta.get("source_project") or "Chansonor")[:64]
    base_source_url = str(meta.get("source_url") or "https://chansonor.swinux.ch/")[:1024]
    default_license_note = str(
        meta.get("license_note")
        or "Données éditoriales attribuées à Chansonor (https://chansonor.swinux.ch/)."
    )

    report = ImportReport(source_project=source_project, source_path=source_label)
    started_at = utcnow()

    with db.session(write=True) as session:
        run = CultureImportRun(
            source_project=source_project,
            source_path=source_label[:1024],
            status="running",
            started_at=started_at,
        )
        session.add(run)
        session.flush()
        report.run_id = run.id

        try:
            existing_media_keys: set[tuple[str, int, str]] = {
                (m.entity_type, m.entity_id, m.url)
                for m in session.execute(
                    select(CultureMedia.entity_type, CultureMedia.entity_id, CultureMedia.url)
                ).all()
            }

            # ------------------------------------------------------------------
            # 1. Artists
            # ------------------------------------------------------------------
            c_artists = report.counter("artists")
            existing_artists = {
                a.source_id: a
                for a in session.execute(
                    select(CultureArtist).where(CultureArtist.source_project == source_project)
                ).scalars()
            }
            artist_id_by_source: dict[str, int] = {}
            artist_id_by_norm_name: dict[str, list[int]] = {}

            for raw in raw_catalog.get("artists") or []:
                source_id = str(raw.get("id") or "").strip()
                name = str(raw.get("name") or "").strip()
                if not source_id or not name:
                    c_artists.rejected += 1
                    report.rejected_items.append({"entity": "artist", "reason": "id ou nom manquant", "raw": {"id": source_id, "name": name}})
                    continue

                norm_name = normalize_text(name)
                years_active = str(raw.get("years") or "").strip() or None
                birth_year, death_year = parse_years_range(years_active)
                styles = raw.get("styles") if isinstance(raw.get("styles"), list) else []
                aliases = raw.get("aliases") if isinstance(raw.get("aliases"), list) else []
                region = str(raw.get("region") or "").strip() or None
                tagline = str(raw.get("tagline") or "").strip() or None
                bio = str(raw.get("biography") or "").strip() or None
                hist_ctx = str(raw.get("historical_context") or "").strip() or None
                influences = raw.get("influences") if isinstance(raw.get("influences"), list) else []

                if not region and not styles and not years_active:
                    c_artists.incomplete += 1
                    report.incomplete_items.append({"entity": "artist", "source_id": source_id, "name": name, "missing": ["region", "styles", "years"]})

                hash_payload = {
                    "name": name,
                    "years_active": years_active,
                    "region": region,
                    "country": raw.get("country"),
                    "styles": styles,
                    "aliases": aliases,
                    "tagline": tagline,
                    "biography": bio,
                    "historical_context": hist_ctx,
                    "influences": influences,
                    "wikidata_id": raw.get("wikidata_id") or raw.get("wikidataId"),
                    "musicbrainz_id": raw.get("musicbrainz_id") or raw.get("musicBrainzId"),
                    "portrait_status": raw.get("portrait_status") or "none",
                    "verification_status": raw.get("verification_status") or "catalog",
                    "entity_type": raw.get("entity_type") or "artist",
                }
                digest = _record_hash(hash_payload)

                existing = existing_artists.get(source_id)
                if existing is None:
                    obj = CultureArtist(
                        source_project=source_project,
                        source_id=source_id,
                        name=name[:512],
                        normalized_name=norm_name[:512],
                        aliases_json=_json_dumps(aliases) if aliases else None,
                        entity_type=str(hash_payload["entity_type"])[:32],
                        years_active=years_active[:128] if years_active else None,
                        birth_year=birth_year,
                        death_year=death_year,
                        region=region[:256] if region else None,
                        country=str(raw.get("country"))[:128] if raw.get("country") else None,
                        styles_json=_json_dumps(styles),
                        tagline=tagline,
                        biography=bio,
                        historical_context=hist_ctx,
                        influences_json=_json_dumps(influences) if influences else None,
                        wikidata_id=str(hash_payload["wikidata_id"])[:64] if hash_payload["wikidata_id"] else None,
                        musicbrainz_id=str(hash_payload["musicbrainz_id"])[:64] if hash_payload["musicbrainz_id"] else None,
                        portrait_status=str(hash_payload["portrait_status"])[:64],
                        verification_status=str(hash_payload["verification_status"])[:64],
                        source_url=base_source_url,
                        license_note=default_license_note,
                        content_hash=digest,
                        imported_at=started_at,
                        updated_at=started_at,
                    )
                    session.add(obj)
                    session.flush()
                    existing_artists[source_id] = obj
                    artist_obj = obj
                    c_artists.inserted += 1
                elif existing.content_hash != digest:
                    existing.name = name[:512]
                    existing.normalized_name = norm_name[:512]
                    existing.aliases_json = _json_dumps(aliases) if aliases else None
                    existing.entity_type = str(hash_payload["entity_type"])[:32]
                    existing.years_active = years_active[:128] if years_active else None
                    existing.birth_year = birth_year
                    existing.death_year = death_year
                    existing.region = region[:256] if region else None
                    existing.country = str(raw.get("country"))[:128] if raw.get("country") else None
                    existing.styles_json = _json_dumps(styles)
                    existing.tagline = tagline
                    existing.biography = bio
                    existing.historical_context = hist_ctx
                    existing.influences_json = _json_dumps(influences) if influences else None
                    existing.wikidata_id = str(hash_payload["wikidata_id"])[:64] if hash_payload["wikidata_id"] else None
                    existing.musicbrainz_id = str(hash_payload["musicbrainz_id"])[:64] if hash_payload["musicbrainz_id"] else None
                    existing.portrait_status = str(hash_payload["portrait_status"])[:64]
                    existing.verification_status = str(hash_payload["verification_status"])[:64]
                    existing.content_hash = digest
                    existing.updated_at = started_at
                    artist_obj = existing
                    c_artists.updated += 1
                else:
                    artist_obj = existing
                    c_artists.unchanged += 1

                artist_id_by_source[source_id] = artist_obj.id
                if norm_name:
                    artist_id_by_norm_name.setdefault(norm_name, []).append(artist_obj.id)

                for img in raw.get("images") or []:
                    if _upsert_media(session, existing_media_keys, "artist", artist_obj.id, img, fallback_alt=name):
                        report.media_inserted += 1

            # ------------------------------------------------------------------
            # 2. Albums
            # ------------------------------------------------------------------
            c_albums = report.counter("albums")
            existing_albums = {
                a.source_id: a
                for a in session.execute(
                    select(CultureAlbum).where(CultureAlbum.source_project == source_project)
                ).scalars()
            }
            album_id_by_artist_norm: dict[tuple[int | None, str], list[int]] = {}
            album_id_by_norm: dict[str, list[int]] = {}

            for raw in raw_catalog.get("albums") or []:
                source_id = str(raw.get("id") or "").strip()
                title = str(raw.get("title") or "").strip()
                if not source_id or not title:
                    c_albums.rejected += 1
                    report.rejected_items.append({"entity": "album", "reason": "id ou titre manquant", "raw": {"id": source_id, "title": title}})
                    continue

                norm_title = normalize_text(title)
                artist_name = str(raw.get("artist") or "").strip() or None
                linked_artist_id: int | None = None
                if artist_name:
                    candidates = artist_id_by_norm_name.get(normalize_text(artist_name), [])
                    if len(candidates) == 1:
                        linked_artist_id = candidates[0]
                    elif len(candidates) > 1:
                        linked_artist_id = candidates[0]
                        report.ambiguous_items.append(
                            {"entity": "album_artist", "source_id": source_id, "title": title, "artist": artist_name, "candidates": len(candidates)}
                        )

                year = int(raw["year"]) if isinstance(raw.get("year"), int) else None
                if year is None and artist_name is None:
                    c_albums.incomplete += 1
                    report.incomplete_items.append({"entity": "album", "source_id": source_id, "title": title, "missing": ["artist", "year"]})

                hash_payload = {
                    "title": title,
                    "artist_id": linked_artist_id,
                    "artist_name": artist_name,
                    "year": year,
                    "release_date": raw.get("release_date"),
                    "label": raw.get("label"),
                    "country": raw.get("country"),
                    "format": raw.get("format"),
                    "genre": raw.get("genre"),
                    "mood": raw.get("mood"),
                    "description": raw.get("description"),
                    "commercial_success": raw.get("commercial_success"),
                    "tracks_count": raw.get("tracks_count") if isinstance(raw.get("tracks_count"), int) else None,
                    "musicbrainz_id": raw.get("musicbrainz_id"),
                    "wikidata_id": raw.get("wikidata_id"),
                }
                digest = _record_hash(hash_payload)

                existing = existing_albums.get(source_id)
                if existing is None:
                    obj = CultureAlbum(
                        source_project=source_project,
                        source_id=source_id,
                        title=title[:512],
                        normalized_title=norm_title[:512],
                        artist_id=linked_artist_id,
                        artist_name=artist_name[:512] if artist_name else None,
                        year=year,
                        release_date=str(raw.get("release_date"))[:32] if raw.get("release_date") else None,
                        label=str(raw.get("label"))[:256] if raw.get("label") else None,
                        country=str(raw.get("country"))[:128] if raw.get("country") else None,
                        format=str(raw.get("format"))[:128] if raw.get("format") else None,
                        genre=str(raw.get("genre"))[:256] if raw.get("genre") else None,
                        mood=raw.get("mood"),
                        description=raw.get("description"),
                        commercial_success=raw.get("commercial_success"),
                        tracks_count=hash_payload["tracks_count"],
                        musicbrainz_id=str(raw.get("musicbrainz_id"))[:64] if raw.get("musicbrainz_id") else None,
                        wikidata_id=str(raw.get("wikidata_id"))[:64] if raw.get("wikidata_id") else None,
                        verification_status="catalog",
                        source_url=base_source_url,
                        license_note=default_license_note,
                        content_hash=digest,
                        imported_at=started_at,
                        updated_at=started_at,
                    )
                    session.add(obj)
                    session.flush()
                    existing_albums[source_id] = obj
                    album_obj = obj
                    c_albums.inserted += 1
                elif existing.content_hash != digest:
                    existing.title = title[:512]
                    existing.normalized_title = norm_title[:512]
                    existing.artist_id = linked_artist_id
                    existing.artist_name = artist_name[:512] if artist_name else None
                    existing.year = year
                    existing.release_date = str(raw.get("release_date"))[:32] if raw.get("release_date") else None
                    existing.label = str(raw.get("label"))[:256] if raw.get("label") else None
                    existing.country = str(raw.get("country"))[:128] if raw.get("country") else None
                    existing.format = str(raw.get("format"))[:128] if raw.get("format") else None
                    existing.genre = str(raw.get("genre"))[:256] if raw.get("genre") else None
                    existing.mood = raw.get("mood")
                    existing.description = raw.get("description")
                    existing.commercial_success = raw.get("commercial_success")
                    existing.tracks_count = hash_payload["tracks_count"]
                    existing.musicbrainz_id = str(raw.get("musicbrainz_id"))[:64] if raw.get("musicbrainz_id") else None
                    existing.wikidata_id = str(raw.get("wikidata_id"))[:64] if raw.get("wikidata_id") else None
                    existing.content_hash = digest
                    existing.updated_at = started_at
                    album_obj = existing
                    c_albums.updated += 1
                else:
                    album_obj = existing
                    c_albums.unchanged += 1

                album_id_by_artist_norm.setdefault((linked_artist_id, norm_title), []).append(album_obj.id)
                if norm_title:
                    album_id_by_norm.setdefault(norm_title, []).append(album_obj.id)

                if raw.get("cover"):
                    if _upsert_media(session, existing_media_keys, "album", album_obj.id, raw.get("cover"), fallback_alt=title):
                        report.media_inserted += 1

            # ------------------------------------------------------------------
            # 3. Songs (zero protected lyrics)
            # ------------------------------------------------------------------
            c_songs = report.counter("songs")
            existing_songs = {
                s.source_id: s
                for s in session.execute(
                    select(CultureSong).where(CultureSong.source_project == source_project)
                ).scalars()
            }

            for raw in raw_catalog.get("songs") or []:
                source_id = str(raw.get("id") or "").strip()
                title = str(raw.get("title") or "").strip()
                if not source_id or not title:
                    c_songs.rejected += 1
                    report.rejected_items.append({"entity": "song", "reason": "id ou titre manquant", "raw": {"id": source_id, "title": title}})
                    continue

                norm_title = normalize_text(title)
                artist_name = str(raw.get("artist") or "").strip() or None
                album_title = str(raw.get("album") or "").strip() or None
                linked_artist_id = None
                if artist_name:
                    candidates = artist_id_by_norm_name.get(normalize_text(artist_name), [])
                    if len(candidates) >= 1:
                        linked_artist_id = candidates[0]
                        if len(candidates) > 1:
                            report.ambiguous_items.append(
                                {"entity": "song_artist", "source_id": source_id, "title": title, "artist": artist_name, "candidates": len(candidates)}
                            )

                linked_album_id = None
                if album_title:
                    norm_alb = normalize_text(album_title)
                    alb_candidates = album_id_by_artist_norm.get((linked_artist_id, norm_alb), [])
                    if len(alb_candidates) == 1:
                        linked_album_id = alb_candidates[0]
                    elif not alb_candidates:
                        global_cands = album_id_by_norm.get(norm_alb, [])
                        if len(global_cands) == 1:
                            linked_album_id = global_cands[0]

                year = int(raw["year"]) if isinstance(raw.get("year"), int) else None
                dur_text = str(raw.get("duration") or "").strip() or None
                dur_sec = parse_duration_seconds(dur_text)
                analysis = _strip_forbidden(raw.get("analysis")) if isinstance(raw.get("analysis"), dict) else None
                has_analysis = bool(analysis)
                hist_ctx = (analysis or {}).get("historical_context") or raw.get("historical_context")

                if not artist_name or year is None:
                    c_songs.incomplete += 1
                    report.incomplete_items.append(
                        {"entity": "song", "source_id": source_id, "title": title, "missing": [k for k, v in (("artist", artist_name), ("year", year)) if not v]}
                    )

                hash_payload = {
                    "title": title,
                    "artist_id": linked_artist_id,
                    "artist_name": artist_name,
                    "album_id": linked_album_id,
                    "album_title": album_title,
                    "author": raw.get("author"),
                    "composer": raw.get("composer"),
                    "arranger": raw.get("arranger"),
                    "year": year,
                    "duration_text": dur_text,
                    "style": raw.get("style"),
                    "story": raw.get("story"),
                    "analysis": analysis,
                    "historical_context": hist_ctx,
                    "reprises": raw.get("reprises"),
                    "distinctions": raw.get("distinctions"),
                    "musicbrainz_id": raw.get("musicbrainz_id"),
                    "isrc": raw.get("isrc"),
                    "wikidata_id": raw.get("wikidata_id"),
                }
                digest = _record_hash(hash_payload)

                existing = existing_songs.get(source_id)
                if existing is None:
                    obj = CultureSong(
                        source_project=source_project,
                        source_id=source_id,
                        title=title[:512],
                        normalized_title=norm_title[:512],
                        artist_id=linked_artist_id,
                        artist_name=artist_name[:512] if artist_name else None,
                        album_id=linked_album_id,
                        album_title=album_title[:512] if album_title else None,
                        author=str(raw.get("author"))[:512] if raw.get("author") else None,
                        composer=str(raw.get("composer"))[:512] if raw.get("composer") else None,
                        arranger=str(raw.get("arranger"))[:512] if raw.get("arranger") else None,
                        year=year,
                        duration_text=dur_text[:32] if dur_text else None,
                        duration_seconds=dur_sec,
                        style=str(raw.get("style"))[:256] if raw.get("style") else None,
                        story=raw.get("story"),
                        analysis_json=_json_dumps(analysis) if analysis else None,
                        historical_context=hist_ctx,
                        reprises_json=_json_dumps(raw.get("reprises")) if raw.get("reprises") else None,
                        distinctions_json=_json_dumps(raw.get("distinctions")) if raw.get("distinctions") else None,
                        musicbrainz_id=str(raw.get("musicbrainz_id"))[:64] if raw.get("musicbrainz_id") else None,
                        isrc=str(raw.get("isrc"))[:32] if raw.get("isrc") else None,
                        wikidata_id=str(raw.get("wikidata_id"))[:64] if raw.get("wikidata_id") else None,
                        has_analysis=has_analysis,
                        verification_status="verified" if (analysis and analysis.get("is_curated")) else "catalog",
                        source_url=base_source_url,
                        license_note=default_license_note,
                        content_hash=digest,
                        imported_at=started_at,
                        updated_at=started_at,
                    )
                    session.add(obj)
                    session.flush()
                    existing_songs[source_id] = obj
                    song_obj = obj
                    c_songs.inserted += 1
                elif existing.content_hash != digest:
                    existing.title = title[:512]
                    existing.normalized_title = norm_title[:512]
                    existing.artist_id = linked_artist_id
                    existing.artist_name = artist_name[:512] if artist_name else None
                    existing.album_id = linked_album_id
                    existing.album_title = album_title[:512] if album_title else None
                    existing.author = str(raw.get("author"))[:512] if raw.get("author") else None
                    existing.composer = str(raw.get("composer"))[:512] if raw.get("composer") else None
                    existing.arranger = str(raw.get("arranger"))[:512] if raw.get("arranger") else None
                    existing.year = year
                    existing.duration_text = dur_text[:32] if dur_text else None
                    existing.duration_seconds = dur_sec
                    existing.style = str(raw.get("style"))[:256] if raw.get("style") else None
                    existing.story = raw.get("story")
                    existing.analysis_json = _json_dumps(analysis) if analysis else None
                    existing.historical_context = hist_ctx
                    existing.reprises_json = _json_dumps(raw.get("reprises")) if raw.get("reprises") else None
                    existing.distinctions_json = _json_dumps(raw.get("distinctions")) if raw.get("distinctions") else None
                    existing.musicbrainz_id = str(raw.get("musicbrainz_id"))[:64] if raw.get("musicbrainz_id") else None
                    existing.isrc = str(raw.get("isrc"))[:32] if raw.get("isrc") else None
                    existing.wikidata_id = str(raw.get("wikidata_id"))[:64] if raw.get("wikidata_id") else None
                    existing.has_analysis = has_analysis
                    existing.verification_status = "verified" if (analysis and analysis.get("is_curated")) else "catalog"
                    existing.content_hash = digest
                    existing.updated_at = started_at
                    song_obj = existing
                    c_songs.updated += 1
                else:
                    song_obj = existing
                    c_songs.unchanged += 1

                if raw.get("cover"):
                    if _upsert_media(session, existing_media_keys, "song", song_obj.id, raw.get("cover"), fallback_alt=title):
                        report.media_inserted += 1

            # ------------------------------------------------------------------
            # 4. Encyclopedia articles
            # ------------------------------------------------------------------
            c_articles = report.counter("articles")
            existing_articles = {
                a.source_id: a
                for a in session.execute(
                    select(CultureArticle).where(CultureArticle.source_project == source_project)
                ).scalars()
            }
            for raw in raw_catalog.get("encyclopedia_articles") or []:
                source_id = str(raw.get("id") or "").strip()
                title = str(raw.get("title") or "").strip()
                if not source_id or not title:
                    c_articles.rejected += 1
                    continue
                hash_payload = {
                    "title": title,
                    "subtitle": raw.get("subtitle"),
                    "category": raw.get("category"),
                    "period": raw.get("period"),
                    "reading_time": raw.get("readingTime") or raw.get("reading_time"),
                    "color": raw.get("color"),
                    "summary": raw.get("summary"),
                    "cover_artist": raw.get("coverArtistId"),
                    "cover_song": raw.get("coverSongId"),
                    "cover_album": raw.get("coverAlbumId"),
                    "key_dates": raw.get("keyDates"),
                    "sections": raw.get("sections"),
                    "related_artists": raw.get("relatedArtistIds"),
                    "related_songs": raw.get("relatedSongIds"),
                    "related_albums": raw.get("relatedAlbumIds"),
                    "related_articles": raw.get("relatedArticleIds"),
                    "sources": raw.get("sources"),
                }
                digest = _record_hash(hash_payload)
                existing = existing_articles.get(source_id)
                if existing is None:
                    session.add(
                        CultureArticle(
                            source_project=source_project,
                            source_id=source_id,
                            title=title[:512],
                            subtitle=hash_payload["subtitle"],
                            category=hash_payload["category"],
                            period=hash_payload["period"],
                            reading_time=hash_payload["reading_time"],
                            color=hash_payload["color"],
                            summary=hash_payload["summary"],
                            cover_artist_source_id=hash_payload["cover_artist"],
                            cover_song_source_id=hash_payload["cover_song"],
                            cover_album_source_id=hash_payload["cover_album"],
                            key_dates_json=_json_dumps(hash_payload["key_dates"]),
                            sections_json=_json_dumps(hash_payload["sections"]),
                            related_artist_ids_json=_json_dumps(hash_payload["related_artists"]),
                            related_song_ids_json=_json_dumps(hash_payload["related_songs"]),
                            related_album_ids_json=_json_dumps(hash_payload["related_albums"]),
                            related_article_ids_json=_json_dumps(hash_payload["related_articles"]),
                            sources_json=_json_dumps(hash_payload["sources"]),
                            content_hash=digest,
                            imported_at=started_at,
                            updated_at=started_at,
                        )
                    )
                    c_articles.inserted += 1
                elif existing.content_hash != digest:
                    existing.title = title[:512]
                    existing.subtitle = hash_payload["subtitle"]
                    existing.category = hash_payload["category"]
                    existing.period = hash_payload["period"]
                    existing.reading_time = hash_payload["reading_time"]
                    existing.color = hash_payload["color"]
                    existing.summary = hash_payload["summary"]
                    existing.key_dates_json = _json_dumps(hash_payload["key_dates"])
                    existing.sections_json = _json_dumps(hash_payload["sections"])
                    existing.related_artist_ids_json = _json_dumps(hash_payload["related_artists"])
                    existing.related_song_ids_json = _json_dumps(hash_payload["related_songs"])
                    existing.related_album_ids_json = _json_dumps(hash_payload["related_albums"])
                    existing.related_article_ids_json = _json_dumps(hash_payload["related_articles"])
                    existing.sources_json = _json_dumps(hash_payload["sources"])
                    existing.content_hash = digest
                    existing.updated_at = started_at
                    c_articles.updated += 1
                else:
                    c_articles.unchanged += 1

            # ------------------------------------------------------------------
            # 5. Glossary terms
            # ------------------------------------------------------------------
            c_glossary = report.counter("glossary")
            existing_terms = {
                t.source_id: t
                for t in session.execute(
                    select(CultureGlossaryTerm).where(CultureGlossaryTerm.source_project == source_project)
                ).scalars()
            }
            for raw in raw_catalog.get("glossary_terms") or []:
                source_id = str(raw.get("id") or "").strip()
                term = str(raw.get("term") or "").strip()
                definition = str(raw.get("definition") or "").strip()
                if not source_id or not term or not definition:
                    c_glossary.rejected += 1
                    continue
                hash_payload = {
                    "term": term,
                    "category": raw.get("category"),
                    "subcategory": raw.get("subcategory"),
                    "definition": definition,
                    "everyday_meaning": raw.get("everydayMeaning") or raw.get("everyday_meaning"),
                    "song_meaning": raw.get("songMeaning") or raw.get("song_meaning"),
                    "examples": raw.get("examples"),
                    "related_terms": raw.get("relatedTerms") or raw.get("related_terms"),
                }
                digest = _record_hash(hash_payload)
                existing = existing_terms.get(source_id)
                if existing is None:
                    session.add(
                        CultureGlossaryTerm(
                            source_project=source_project,
                            source_id=source_id,
                            term=term[:256],
                            normalized_term=normalize_text(term)[:256],
                            category=hash_payload["category"],
                            subcategory=hash_payload["subcategory"],
                            definition=definition,
                            everyday_meaning=hash_payload["everyday_meaning"],
                            song_meaning=hash_payload["song_meaning"],
                            examples_json=_json_dumps(hash_payload["examples"]),
                            related_terms_json=_json_dumps(hash_payload["related_terms"]),
                            content_hash=digest,
                            imported_at=started_at,
                            updated_at=started_at,
                        )
                    )
                    c_glossary.inserted += 1
                elif existing.content_hash != digest:
                    existing.term = term[:256]
                    existing.normalized_term = normalize_text(term)[:256]
                    existing.category = hash_payload["category"]
                    existing.subcategory = hash_payload["subcategory"]
                    existing.definition = definition
                    existing.everyday_meaning = hash_payload["everyday_meaning"]
                    existing.song_meaning = hash_payload["song_meaning"]
                    existing.examples_json = _json_dumps(hash_payload["examples"])
                    existing.related_terms_json = _json_dumps(hash_payload["related_terms"])
                    existing.content_hash = digest
                    existing.updated_at = started_at
                    c_glossary.updated += 1
                else:
                    c_glossary.unchanged += 1

            # ------------------------------------------------------------------
            # 6. Timeline events
            # ------------------------------------------------------------------
            c_timeline = report.counter("timeline")
            existing_events = {
                e.source_id: e
                for e in session.execute(
                    select(CultureTimelineEvent).where(CultureTimelineEvent.source_project == source_project)
                ).scalars()
            }
            for raw in raw_catalog.get("timeline_events") or []:
                source_id = str(raw.get("id") or "").strip()
                title = str(raw.get("title") or "").strip()
                if not source_id or not title:
                    c_timeline.rejected += 1
                    continue
                year = int(raw["year"]) if isinstance(raw.get("year"), int) else None
                hash_payload = {
                    "year": year,
                    "period": raw.get("period"),
                    "category": raw.get("category"),
                    "title": title,
                    "sources": raw.get("sources"),
                }
                digest = _record_hash(hash_payload)
                existing = existing_events.get(source_id)
                if existing is None:
                    obj = CultureTimelineEvent(
                        source_project=source_project,
                        source_id=source_id,
                        year=year,
                        period=hash_payload["period"],
                        category=hash_payload["category"],
                        title=title,
                        sources_json=_json_dumps(hash_payload["sources"]),
                        content_hash=digest,
                        imported_at=started_at,
                        updated_at=started_at,
                    )
                    session.add(obj)
                    session.flush()
                    existing_events[source_id] = obj
                    ev_obj = obj
                    c_timeline.inserted += 1
                elif existing.content_hash != digest:
                    existing.year = year
                    existing.period = hash_payload["period"]
                    existing.category = hash_payload["category"]
                    existing.title = title
                    existing.sources_json = _json_dumps(hash_payload["sources"])
                    existing.content_hash = digest
                    existing.updated_at = started_at
                    ev_obj = existing
                    c_timeline.updated += 1
                else:
                    ev_obj = existing
                    c_timeline.unchanged += 1

                if raw.get("image"):
                    if _upsert_media(session, existing_media_keys, "timeline", ev_obj.id, raw.get("image"), fallback_alt=title):
                        report.media_inserted += 1

            # ------------------------------------------------------------------
            # 7. Guided paths
            # ------------------------------------------------------------------
            c_paths = report.counter("guided_paths")
            existing_paths = {
                p.source_id: p
                for p in session.execute(
                    select(CultureGuidedPath).where(CultureGuidedPath.source_project == source_project)
                ).scalars()
            }
            for raw in raw_catalog.get("guided_paths") or []:
                source_id = str(raw.get("id") or "").strip()
                title = str(raw.get("title") or "").strip()
                if not source_id or not title:
                    c_paths.rejected += 1
                    continue
                hash_payload = {
                    "title": title,
                    "subtitle": raw.get("subtitle"),
                    "theme_label": raw.get("themeLabel") or raw.get("theme_label"),
                    "duration_label": raw.get("durationLabel") or raw.get("duration_label"),
                    "color": raw.get("color"),
                    "introduction": raw.get("introduction"),
                    "conclusion": raw.get("conclusion"),
                    "steps": raw.get("steps"),
                }
                digest = _record_hash(hash_payload)
                existing = existing_paths.get(source_id)
                if existing is None:
                    session.add(
                        CultureGuidedPath(
                            source_project=source_project,
                            source_id=source_id,
                            title=title[:512],
                            subtitle=hash_payload["subtitle"],
                            theme_label=hash_payload["theme_label"],
                            duration_label=hash_payload["duration_label"],
                            color=hash_payload["color"],
                            introduction=hash_payload["introduction"],
                            conclusion=hash_payload["conclusion"],
                            steps_json=_json_dumps(hash_payload["steps"]),
                            content_hash=digest,
                            imported_at=started_at,
                            updated_at=started_at,
                        )
                    )
                    c_paths.inserted += 1
                elif existing.content_hash != digest:
                    existing.title = title[:512]
                    existing.subtitle = hash_payload["subtitle"]
                    existing.theme_label = hash_payload["theme_label"]
                    existing.duration_label = hash_payload["duration_label"]
                    existing.color = hash_payload["color"]
                    existing.introduction = hash_payload["introduction"]
                    existing.conclusion = hash_payload["conclusion"]
                    existing.steps_json = _json_dumps(hash_payload["steps"])
                    existing.content_hash = digest
                    existing.updated_at = started_at
                    c_paths.updated += 1
                else:
                    c_paths.unchanged += 1

            # ------------------------------------------------------------------
            # 8. Collections
            # ------------------------------------------------------------------
            c_colls = report.counter("collections")
            existing_colls = {
                c.source_id: c
                for c in session.execute(
                    select(CultureCollection).where(CultureCollection.source_project == source_project)
                ).scalars()
            }
            for raw in raw_catalog.get("collections") or []:
                source_id = str(raw.get("id") or "").strip()
                title = str(raw.get("title") or "").strip()
                if not source_id or not title:
                    c_colls.rejected += 1
                    continue
                hash_payload = {
                    "title": title,
                    "subtitle": raw.get("subtitle"),
                    "description": raw.get("description"),
                    "color": raw.get("color"),
                    "criteria": raw.get("criteria"),
                }
                digest = _record_hash(hash_payload)
                existing = existing_colls.get(source_id)
                if existing is None:
                    session.add(
                        CultureCollection(
                            source_project=source_project,
                            source_id=source_id,
                            title=title[:512],
                            subtitle=hash_payload["subtitle"],
                            description=hash_payload["description"],
                            color=hash_payload["color"],
                            criteria_json=_json_dumps(hash_payload["criteria"]),
                            content_hash=digest,
                            imported_at=started_at,
                            updated_at=started_at,
                        )
                    )
                    c_colls.inserted += 1
                elif existing.content_hash != digest:
                    existing.title = title[:512]
                    existing.subtitle = hash_payload["subtitle"]
                    existing.description = hash_payload["description"]
                    existing.color = hash_payload["color"]
                    existing.criteria_json = _json_dumps(hash_payload["criteria"])
                    existing.content_hash = digest
                    existing.updated_at = started_at
                    c_colls.updated += 1
                else:
                    c_colls.unchanged += 1

            # Finalize persistent report
            run.status = "completed"
            run.finished_at = utcnow()
            run.inserted_count = report.total_inserted
            run.updated_count = report.total_updated
            run.unchanged_count = report.total_unchanged
            run.rejected_count = report.total_rejected
            run.incomplete_count = report.total_incomplete
            run.ambiguous_count = len(report.ambiguous_items)
            run.report_json = _json_dumps(report.to_dict())

            logger.info(
                "Import Chansonor terminé : %d ajout(s), %d maj, %d inchangé(s), %d rejeté(s), %d incomplet(s), %d média(s).",
                report.total_inserted,
                report.total_updated,
                report.total_unchanged,
                report.total_rejected,
                report.total_incomplete,
                report.media_inserted,
            )
            return report.to_dict()
        except Exception as exc:
            run.status = "failed"
            run.finished_at = utcnow()
            run.report_json = _json_dumps({"error": str(exc)})
            logger.exception("Échec de l'import Chansonor : %s", exc)
            raise

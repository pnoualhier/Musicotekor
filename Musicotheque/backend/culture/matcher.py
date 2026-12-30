"""Matching engine linking Chansonor cultural entities to local Musicotekor files.

Rules:
- Three automatic confidence levels: `certain`, `probable`, `ambiguous`.
- Ambiguous matches are NEVER validated silently; they are surfaced for manual review.
- Manual decisions (`manual_confirmed`, `manual_rejected`) are ALWAYS preserved across re-runs.
- Multiple local files (studio, live, remaster, compilation, cover) may link to the same cultural song
  without ever merging physical tracks.
"""

from __future__ import annotations

import json
from difflib import SequenceMatcher
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import joinedload

from ..database.database import DatabaseManager
from ..database.models import (
    Artist,
    CultureArtist,
    CultureArtistLink,
    CultureSong,
    CultureTrackLink,
    Track,
    utcnow,
)
from ..utils.logger import get_logger
from .normalization import (
    detect_version_label,
    normalize_artist_variants,
    normalize_text,
    normalize_title_core,
    strip_leading_article,
)

logger = get_logger("culture.matcher")


def _parse_aliases(raw: str | None) -> list[str]:
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
        return [str(x) for x in parsed if x] if isinstance(parsed, list) else []
    except Exception:
        return []


def _ratio(a: str, b: str) -> float:
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    return SequenceMatcher(None, a, b).ratio()


def run_library_matching(db: DatabaseManager) -> dict[str, Any]:
    """Recompute automatic matches between cultural catalog and local library.

    Preserves all user-verified (`is_user_verified=True`) manual confirmations/rejections.
    """
    now = utcnow()
    stats = {
        "artist_links_created": 0,
        "artist_links_updated": 0,
        "artist_certain": 0,
        "artist_probable": 0,
        "artist_ambiguous": 0,
        "track_links_created": 0,
        "track_links_updated": 0,
        "track_certain": 0,
        "track_probable": 0,
        "track_ambiguous": 0,
    }

    with db.session(write=True) as session:
        c_artists = session.execute(select(CultureArtist)).scalars().all()
        local_artists = session.execute(select(Artist)).scalars().all()
        c_songs = session.execute(select(CultureSong)).scalars().all()
        tracks = session.execute(
            select(Track).options(joinedload(Track.artist), joinedload(Track.album))
        ).scalars().all()

        # Existing links (preserve user decisions)
        existing_artist_links = {
            (lnk.culture_artist_id, lnk.local_artist_id): lnk
            for lnk in session.execute(select(CultureArtistLink)).scalars().all()
        }
        existing_track_links = {
            (lnk.culture_song_id, lnk.track_id): lnk
            for lnk in session.execute(select(CultureTrackLink)).scalars().all()
        }

        # ------------------------------------------------------------------
        # 1. Artist matching
        # ------------------------------------------------------------------
        c_artists_by_key: dict[str, list[CultureArtist]] = {}
        c_artist_keys_map: dict[int, set[str]] = {}
        for ca in c_artists:
            keys = normalize_artist_variants(ca.name, _parse_aliases(ca.aliases_json))
            c_artist_keys_map[ca.id] = keys
            for k in keys:
                c_artists_by_key.setdefault(k, []).append(ca)

        matched_culture_artist_ids_by_local: dict[int, set[int]] = {}
        for la in local_artists:
            la_keys = normalize_artist_variants(la.name)
            candidate_scores: dict[int, tuple[float, str]] = {}

            for k in la_keys:
                for ca in c_artists_by_key.get(k, []):
                    exact_primary = normalize_text(la.name) == ca.normalized_name
                    score = 1.0 if exact_primary else 0.94
                    method = "normalized_name_exact" if exact_primary else "artist_alias_or_article"
                    prev = candidate_scores.get(ca.id)
                    if prev is None or score > prev[0]:
                        candidate_scores[ca.id] = (score, method)

            # Fallback fuzzy match only when no exact key match exists
            if not candidate_scores:
                la_norm = normalize_text(la.name)
                if len(la_norm) >= 4:
                    for ca in c_artists:
                        r = _ratio(la_norm, ca.normalized_name)
                        if r >= 0.84:
                            candidate_scores[ca.id] = (round(r, 3), "fuzzy_artist_name")

            if not candidate_scores:
                continue

            sorted_cands = sorted(candidate_scores.items(), key=lambda item: item[1][0], reverse=True)
            top_score = sorted_cands[0][1][0]
            close_count = sum(1 for _, (sc, _) in sorted_cands if top_score - sc <= 0.08)

            for ca_id, (score, method) in sorted_cands[:3]:
                if close_count > 1 and score < 1.0:
                    conf = "ambiguous"
                elif score >= 0.98 and close_count == 1:
                    conf = "certain"
                elif score >= 0.90 and close_count == 1:
                    conf = "probable"
                else:
                    conf = "ambiguous"

                key = (ca_id, la.id)
                existing = existing_artist_links.get(key)
                if existing and existing.is_user_verified:
                    if existing.confidence_level != "manual_rejected":
                        matched_culture_artist_ids_by_local.setdefault(la.id, set()).add(ca_id)
                    continue

                if existing is None:
                    session.add(
                        CultureArtistLink(
                            culture_artist_id=ca_id,
                            local_artist_id=la.id,
                            confidence_level=conf,
                            score=score,
                            match_method=method,
                            is_user_verified=False,
                            created_at=now,
                            updated_at=now,
                        )
                    )
                    stats["artist_links_created"] += 1
                else:
                    existing.confidence_level = conf
                    existing.score = score
                    existing.match_method = method
                    existing.updated_at = now
                    stats["artist_links_updated"] += 1

                if conf == "certain":
                    stats["artist_certain"] += 1
                elif conf == "probable":
                    stats["artist_probable"] += 1
                else:
                    stats["artist_ambiguous"] += 1

                if conf in ("certain", "probable"):
                    matched_culture_artist_ids_by_local.setdefault(la.id, set()).add(ca_id)

        # ------------------------------------------------------------------
        # 2. Song ↔ Track matching
        # ------------------------------------------------------------------
        # Index cultural songs by normalized core title for fast lookup
        songs_by_core: dict[str, list[CultureSong]] = {}
        songs_by_no_article: dict[str, list[CultureSong]] = {}
        for cs in c_songs:
            core = normalize_title_core(cs.title)
            if core:
                songs_by_core.setdefault(core, []).append(cs)
                na = strip_leading_article(core)
                songs_by_no_article.setdefault(na, []).append(cs)

        for tr in tracks:
            tr_core = normalize_title_core(tr.title)
            if not tr_core:
                continue
            tr_no_art = strip_leading_article(tr_core)
            tr_artist_name = tr.artist.name if tr.artist else None
            tr_artist_norm = normalize_text(tr_artist_name)
            tr_album_norm = normalize_text(tr.album.title if tr.album else None)
            linked_ca_ids = matched_culture_artist_ids_by_local.get(tr.artist_id, set()) if tr.artist_id else set()
            version_label = detect_version_label(tr.title, tr.album.title if tr.album else None, tr.file_path)

            # Collect candidate cultural songs
            cand_pool: dict[int, CultureSong] = {}
            for cs in songs_by_core.get(tr_core, []):
                cand_pool[cs.id] = cs
            for cs in songs_by_no_article.get(tr_no_art, []):
                cand_pool[cs.id] = cs

            # Fuzzy scan among songs of matched artist(s) if no exact title hit
            if not cand_pool and linked_ca_ids:
                for cs in c_songs:
                    if cs.artist_id in linked_ca_ids:
                        if _ratio(tr_core, normalize_title_core(cs.title)) >= 0.80:
                            cand_pool[cs.id] = cs

            if not cand_pool:
                continue

            scored: list[tuple[CultureSong, float, str, str]] = []
            for cs in cand_pool.values():
                cs_core = normalize_title_core(cs.title)
                title_exact = normalize_text(tr.title) == cs.normalized_title
                core_exact = tr_core == cs_core
                title_sim = 1.0 if core_exact else _ratio(tr_no_art, strip_leading_article(cs_core))

                cs_artist_keys = c_artist_keys_map.get(cs.artist_id, set()) if cs.artist_id else normalize_artist_variants(cs.artist_name)
                artist_exact = bool(
                    (cs.artist_id and cs.artist_id in linked_ca_ids)
                    or (tr_artist_norm and tr_artist_norm in cs_artist_keys)
                )
                artist_no_art = strip_leading_article(tr_artist_norm)
                artist_sim = 1.0 if artist_exact else max(
                    (_ratio(artist_no_art, strip_leading_article(k)) for k in cs_artist_keys),
                    default=0.0,
                )

                album_match = bool(tr_album_norm and cs.album_title and tr_album_norm == normalize_text(cs.album_title))

                if artist_exact and title_exact and album_match:
                    score, method, conf = 1.0, "normalized_artist_title_album", "certain"
                elif artist_exact and core_exact:
                    score, method, conf = (0.98 if title_exact else 0.94), "normalized_artist_title", "certain"
                elif artist_exact and title_sim >= 0.82:
                    score, method, conf = round(0.75 + 0.20 * title_sim, 3), "artist_fuzzy_title", "probable"
                elif artist_sim >= 0.82 and core_exact:
                    score, method, conf = round(0.68 + 0.24 * artist_sim, 3), "fuzzy_artist_title", "probable"
                elif core_exact and not tr_artist_norm:
                    score, method, conf = 0.62, "title_only_missing_artist", "ambiguous"
                elif core_exact and artist_sim < 0.82:
                    # Same title, different/unknown performer -> potential cover or homonym, NEVER auto-confirmed!
                    score, method, conf = 0.55, "title_match_artist_mismatch", "ambiguous"
                else:
                    continue

                scored.append((cs, score, method, conf))

            if not scored:
                continue

            scored.sort(key=lambda item: item[1], reverse=True)
            top_score = scored[0][1]
            # Multiple cultural songs matching the same track at the top -> mark ambiguous
            close_top = sum(1 for item in scored if top_score - item[1] <= 0.05)

            for cs, score, method, conf in scored[:3]:
                if close_top > 1 and conf != "ambiguous":
                    conf = "ambiguous"

                key = (cs.id, tr.id)
                existing = existing_track_links.get(key)
                if existing and existing.is_user_verified:
                    continue

                if existing is None:
                    session.add(
                        CultureTrackLink(
                            culture_song_id=cs.id,
                            track_id=tr.id,
                            confidence_level=conf,
                            score=score,
                            match_method=method,
                            version_label=version_label,
                            is_user_verified=False,
                            created_at=now,
                            updated_at=now,
                        )
                    )
                    stats["track_links_created"] += 1
                else:
                    existing.confidence_level = conf
                    existing.score = score
                    existing.match_method = method
                    existing.version_label = version_label
                    existing.updated_at = now
                    stats["track_links_updated"] += 1

                if conf == "certain":
                    stats["track_certain"] += 1
                elif conf == "probable":
                    stats["track_probable"] += 1
                else:
                    stats["track_ambiguous"] += 1

    logger.info(
        "Rapprochement culturel terminé : %d lien(s) piste créés (%d certains, %d probables, %d ambigus).",
        stats["track_links_created"],
        stats["track_certain"],
        stats["track_probable"],
        stats["track_ambiguous"],
    )
    return stats

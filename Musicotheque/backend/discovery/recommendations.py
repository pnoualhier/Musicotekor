"""Deterministic, explainable local recommendation engine combining library + Culture links."""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import joinedload

from ..core.personal import parse_tags
from ..database.database import DatabaseManager
from ..database.models import (
    CultureArticle,
    CultureArtist,
    CultureArtistLink,
    CultureSong,
    CultureTrackLink,
    Track,
    TrackDiscoveryPref,
)
from .history import serialize_track_compact


def _parse_list(raw: str | None) -> list[str]:
    if not raw:
        return []
    try:
        val = json.loads(raw)
        return [str(x) for x in val if x] if isinstance(val, list) else []
    except Exception:
        return []


def compute_recommendations(db: DatabaseManager, *, limit: int = 24) -> dict[str, Any]:
    """Generate explainable local track & cultural artist recommendations from real user data."""
    with db.session() as session:
        tracks = (
            session.execute(
                select(Track)
                .options(joinedload(Track.artist), joinedload(Track.album), joinedload(Track.genre), joinedload(Track.album_artist))
                .where(Track.availability == "present")
            )
            .scalars()
            .unique()
            .all()
        )
        if not tracks:
            return {"tracks": [], "culture_discoveries": [], "basis": "Bibliothèque vide"}

        prefs = {
            p.track_id: p
            for p in session.execute(select(TrackDiscoveryPref)).scalars().all()
        }

        fav_tracks = [t for t in tracks if t.is_favorite or ((prefs.get(t.id) and (prefs[t.id].rating or 0) >= 4))]
        played_tracks = [t for t in tracks if t.play_count > 0]
        seed_tracks = fav_tracks if fav_tracks else played_tracks

        # Build user taste profile from favorites / plays
        fav_artist_ids: Counter[int] = Counter()
        fav_artist_names: dict[int, str] = {}
        fav_genre_ids: Counter[int] = Counter()
        fav_genre_names: dict[int, str] = {}
        fav_decades: Counter[int] = Counter()
        for t in seed_tracks:
            rating = prefs[t.id].rating if t.id in prefs else None
            weight = rating or (3 if t.is_favorite else min(t.play_count, 5))
            if t.artist_id and t.artist:
                fav_artist_ids[t.artist_id] += weight
                fav_artist_names[t.artist_id] = t.artist.name
            if t.genre_id and t.genre:
                fav_genre_ids[t.genre_id] += weight
                fav_genre_names[t.genre_id] = t.genre.name
            if t.year and 1900 <= t.year <= 2100:
                fav_decades[(t.year // 10) * 10] += weight

        # Personal tags of the tracks the user likes
        liked_tags: dict[str, int] = Counter(
            tag for t in fav_tracks if t.id in prefs for tag in parse_tags(prefs[t.id].mood_tags_json)
        )

        # Map local artist -> CultureArtist
        c_artist_links = session.execute(select(CultureArtistLink)).scalars().all()
        local_to_culture: dict[int, set[int]] = defaultdict(set)
        culture_to_local: dict[int, set[int]] = defaultdict(set)
        for lnk in c_artist_links:
            local_to_culture[lnk.local_artist_id].add(lnk.culture_artist_id)
            culture_to_local[lnk.culture_artist_id].add(lnk.local_artist_id)

        c_artists_all = {
            a.id: a for a in session.execute(select(CultureArtist)).scalars().all()
        }
        c_by_source = {a.source_id: a for a in c_artists_all.values()}

        # Article co-occurrence graph among CultureArtists
        co_artists: dict[int, list[tuple[int, str]]] = defaultdict(list)
        if fav_artist_ids:
            seed_c_ids: set[int] = set()
            for aid in fav_artist_ids:
                seed_c_ids.update(local_to_culture.get(aid, set()))
            seed_source_to_local_name = {
                c_artists_all[cid].source_id: c_artists_all[cid].name
                for cid in seed_c_ids
                if cid in c_artists_all
            }
            for art in session.execute(select(CultureArticle)).scalars().all():
                rel_sids = [str(x) for x in _parse_list(art.related_artist_ids_json)]
                matched_seeds = [sid for sid in rel_sids if sid in seed_source_to_local_name]
                if not matched_seeds:
                    continue
                seed_name = seed_source_to_local_name[matched_seeds[0]]
                for other_sid in rel_sids:
                    if other_sid in seed_source_to_local_name:
                        continue
                    other = c_by_source.get(other_sid)
                    if other:
                        co_artists[other.id].append((c_artists_all[next(iter(seed_c_ids))].id, f"associé à {seed_name} dans « {art.title} »"))

        # Styles of seed artists
        seed_styles: dict[str, str] = {}
        for aid, _ in fav_artist_ids.most_common(8):
            for cid in local_to_culture.get(aid, set()):
                ca = c_artists_all.get(cid)
                if ca:
                    for st in _parse_list(ca.styles_json):
                        seed_styles.setdefault(st.lower(), ca.name)

        # Culture links per local track
        linked_track_ids = {
            r[0]
            for r in session.execute(
                select(CultureTrackLink.track_id).where(
                    CultureTrackLink.confidence_level.in_(("certain", "probable", "manual_confirmed"))
                )
            ).all()
        }

        # Score candidate tracks (favor unplayed or less-played items)
        scored: list[tuple[float, Track, str, str]] = []
        for t in tracks:
            pref = prefs.get(t.id)
            if pref and (pref.radio_excluded or (pref.rating is not None and pref.rating <= 2)):
                continue  # the user said no, or rated it low
            liked = t.is_favorite or bool(pref and (pref.rating or 0) >= 4)
            score = 0.0
            reasons: list[str] = []

            if t.play_count == 0:
                score += 1.5
            elif liked:
                score -= 2.0  # Don't just parrot favorites as discoveries

            if t.artist_id in fav_artist_ids and not liked:
                score += 3.0
                reasons.append(f"Autre morceau de {fav_artist_names[t.artist_id]}")

            shared = next((tag for tag in parse_tags(pref.mood_tags_json) if tag in liked_tags), None) if pref else None
            if shared and not liked:
                score += 3.5
                reasons.insert(0, f"Même tag personnel que vos préférés : {shared}")

            # Culture co-occurrence artist match
            for cid in local_to_culture.get(t.artist_id or -1, set()):
                if cid in co_artists:
                    score += 4.5
                    reasons.append(f"Proche via Culture : {co_artists[cid][0][1]}")
                    break
                ca = c_artists_all.get(cid)
                if ca:
                    for st in _parse_list(ca.styles_json):
                        if st.lower() in seed_styles and t.artist_id not in fav_artist_ids:
                            score += 2.8
                            reasons.append(f"Même tradition culturelle ({st}) que {seed_styles[st.lower()]}")
                            break

            if t.genre_id in fav_genre_ids and t.artist_id not in fav_artist_ids:
                score += 2.5
                reasons.append(f"Genre apprécié : {fav_genre_names[t.genre_id]}")

            if t.year and 1900 <= t.year <= 2100:
                dec = (t.year // 10) * 10
                if dec in fav_decades:
                    score += 1.2
                    reasons.append(f"Époque familière : années {dec}")

            if t.id in linked_track_ids and t.play_count == 0:
                score += 1.0
                reasons.append("Fiche culturelle disponible dans Chansonor")

            if not seed_tracks and t.play_count == 0:
                score = 1.0 + (0.5 if t.id in linked_track_ids else 0.0)
                reasons.append("Morceau de votre bibliothèque pas encore écouté")

            if score <= 0.5 or not reasons:
                continue

            confidence = "fort" if score >= 5.0 else "modéré" if score >= 2.8 else "exploration"
            scored.append((score, t, reasons[0], confidence))

        scored.sort(key=lambda x: (-x[0], x[1].play_count, x[1].title.lower()))
        top_tracks = [
            {
                "track": serialize_track_compact(t),
                "score": round(sc, 2),
                "reason": reason,
                "confidence": conf,
            }
            for sc, t, reason, conf in scored[: max(1, min(limit, 50))]
        ]

        # Cultural artist discoveries (even if absent locally)
        owned_culture_artist_ids = set(culture_to_local.keys())
        culture_discoveries: list[dict[str, Any]] = []
        if seed_styles or co_artists:
            for cid, ca in c_artists_all.items():
                if cid in owned_culture_artist_ids:
                    continue
                if cid in co_artists:
                    culture_discoveries.append(
                        {
                            "culture_artist_id": ca.id,
                            "name": ca.name,
                            "region": ca.region,
                            "styles": _parse_list(ca.styles_json),
                            "tagline": ca.tagline,
                            "reason": f"Découverte Culture : {co_artists[cid][0][1]}",
                            "confidence": "modéré",
                        }
                    )
                else:
                    for st in _parse_list(ca.styles_json):
                        if st.lower() in seed_styles:
                            culture_discoveries.append(
                                {
                                    "culture_artist_id": ca.id,
                                    "name": ca.name,
                                    "region": ca.region,
                                    "styles": _parse_list(ca.styles_json),
                                    "tagline": ca.tagline,
                                    "reason": f"Vous écoutez {seed_styles[st.lower()]}. Découvrez {ca.name} ({st}).",
                                    "confidence": "exploration",
                                }
                            )
                            break
                if len(culture_discoveries) >= 12:
                    break

        basis = (
            f"Basé sur {len(fav_tracks)} favori(s)/bien noté(s)"
            if fav_tracks
            else f"Basé sur {len(played_tracks)} morceau(x) écouté(s)"
            if played_tracks
            else "Exploration initiale des morceaux jamais écoutés"
        )
        return {
            "basis": basis,
            "tracks": top_tracks,
            "culture_discoveries": culture_discoveries,
        }

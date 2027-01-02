"""Personalized local-library radios with Culture enrichment and smart anti-repetition shuffle."""

from __future__ import annotations

import json
import random
from collections import defaultdict
from typing import Any

from sqlalchemy import desc, select
from sqlalchemy.orm import joinedload

from ..database.database import DatabaseManager
from ..database.models import (
    Artist,
    CultureAlbum,
    CultureArticle,
    CultureArtist,
    CultureArtistLink,
    CultureSong,
    CultureTrackLink,
    RadioSession,
    Track,
    TrackDiscoveryPref,
    utcnow,
)
from .history import serialize_track_compact

STANDARD_MOODS = [
    "calme",
    "énergique",
    "mélancolique",
    "festif",
    "instrumental",
    "acoustique",
    "romantique",
    "découverte",
]

# The interface also exists in English: « calm » in the personal tags means the same as « calme ».
_ENGLISH_MOODS = {
    "calm": "calme", "energetic": "énergique", "melancholic": "mélancolique", "festive": "festif",
    "acoustic": "acoustique", "romantic": "romantique",
}

STANDARD_DECADES = [1950, 1960, 1970, 1980, 1990, 2000, 2010, 2020]


def _parse_json_list(raw: str | None) -> list[Any]:
    if not raw:
        return []
    try:
        val = json.loads(raw)
        return val if isinstance(val, list) else []
    except Exception:
        return []


def _mood_words(raw: str | None) -> set[str]:
    words = {str(x).lower() for x in _parse_json_list(raw)}
    return words | {_ENGLISH_MOODS[w] for w in words if w in _ENGLISH_MOODS}


def smart_shuffle_tracks(tracks: list[Track], *, seed_value: int | None = None, limit: int = 40) -> list[Track]:
    """Spread artists evenly and gently favor less-recently-played tracks without rigid order."""
    if not tracks:
        return []
    rng = random.Random(seed_value)
    by_artist: dict[int, list[Track]] = defaultdict(list)
    for tr in tracks:
        by_artist[tr.artist_id or -tr.id].append(tr)

    # Shuffle each artist bucket with light priority to lower play_count
    for group in by_artist.values():
        rng.shuffle(group)
        group.sort(key=lambda t: (t.play_count // 3, rng.random()))

    artist_keys = list(by_artist.keys())
    rng.shuffle(artist_keys)

    ordered: list[Track] = []
    last_artist: int | None = None
    while len(ordered) < limit:
        available = [k for k in artist_keys if by_artist[k]]
        if not available:
            break
        candidates = [k for k in available if k != last_artist] or available
        chosen_key = max(candidates, key=lambda k: len(by_artist[k]) + rng.random() * 1.5)
        ordered.append(by_artist[chosen_key].pop(0))
        last_artist = chosen_key

    return ordered


def _find_related_culture_artist_ids(session, artist_id: int) -> tuple[set[int], list[str]]:
    """Find local artists linked through Chansonor articles, shared styles, or same region."""
    related_local_ids: set[int] = set()
    reasons: list[str] = []

    c_links = session.execute(
        select(CultureArtistLink).where(CultureArtistLink.local_artist_id == artist_id)
    ).scalars().all()
    if not c_links:
        return related_local_ids, reasons

    seed_c_artist_ids = {l.culture_artist_id for l in c_links}
    seed_c_artists = session.execute(
        select(CultureArtist).where(CultureArtist.id.in_(seed_c_artist_ids))
    ).scalars().all()

    seed_source_ids = {a.source_id for a in seed_c_artists}
    seed_styles: set[str] = set()
    seed_regions: set[str] = set()
    for a in seed_c_artists:
        for st in _parse_json_list(a.styles_json):
            if st:
                seed_styles.add(str(st).lower())
        if a.region:
            seed_regions.add(a.region.lower())

    # 1. Co-occurrence in encyclopedia articles
    co_source_ids: set[str] = set()
    for art in session.execute(select(CultureArticle)).scalars().all():
        rel_ids = {str(x) for x in _parse_json_list(art.related_artist_ids_json)}
        if rel_ids & seed_source_ids:
            co_source_ids.update(rel_ids - seed_source_ids)

    related_c_ids: set[int] = set()
    if co_source_ids:
        for ca in session.execute(
            select(CultureArtist).where(CultureArtist.source_id.in_(co_source_ids))
        ).scalars().all():
            related_c_ids.add(ca.id)
        reasons.append("artistes associés dans l'encyclopédie Culture")

    # 2. Same style / tradition
    if seed_styles:
        for ca in session.execute(select(CultureArtist)).scalars().all():
            if ca.id in seed_c_artist_ids:
                continue
            ca_styles = {str(s).lower() for s in _parse_json_list(ca.styles_json)}
            if ca_styles & seed_styles:
                related_c_ids.add(ca.id)
        reasons.append("artistes partageant le même style culturel")

    if related_c_ids:
        for lnk in session.execute(
            select(CultureArtistLink).where(CultureArtistLink.culture_artist_id.in_(related_c_ids))
        ).scalars().all():
            if lnk.local_artist_id != artist_id:
                related_local_ids.add(lnk.local_artist_id)

    return related_local_ids, reasons


def get_radio_facets(db: DatabaseManager) -> dict[str, Any]:
    """Return available artists, styles, decades, and evidence-backed moods from local + Culture data."""
    with db.session() as session:
        tracks = (
            session.execute(
                select(Track)
                .options(joinedload(Track.artist), joinedload(Track.genre), joinedload(Track.album_artist))
                .where(Track.availability == "present")
            )
            .scalars()
            .unique()
            .all()
        )
        artists_map: dict[int, tuple[str, int]] = {}
        styles_count: dict[str, int] = defaultdict(int)
        decades_count: dict[int, int] = defaultdict(int)
        moods_count: dict[str, int] = defaultdict(int)

        prefs = {
            p.track_id: p
            for p in session.execute(select(TrackDiscoveryPref)).scalars().all()
        }
        c_styles = session.execute(
            select(CultureTrackLink.track_id, CultureSong.style)
            .join(CultureSong, CultureTrackLink.culture_song_id == CultureSong.id)
            .where(
                CultureTrackLink.confidence_level.in_(("certain", "probable", "manual_confirmed")),
                CultureSong.style.is_not(None),
            )
        ).all()
        track_c_styles: dict[int, set[str]] = defaultdict(set)
        for tid, st in c_styles:
            if st:
                track_c_styles[tid].add(st)

        # Culture album moods linked to local tracks
        c_album_moods = session.execute(
            select(CultureTrackLink.track_id, CultureAlbum.mood)
            .join(CultureSong, CultureTrackLink.culture_song_id == CultureSong.id)
            .join(CultureAlbum, CultureSong.album_id == CultureAlbum.id)
            .where(
                CultureTrackLink.confidence_level.in_(("certain", "probable", "manual_confirmed")),
                CultureAlbum.mood.is_not(None),
            )
        ).all()
        track_c_moods: dict[int, set[str]] = defaultdict(set)
        for tid, m in c_album_moods:
            if m:
                track_c_moods[tid].add(m.lower())

        for tr in tracks:
            if tr.artist_id and tr.artist:
                name, cnt = artists_map.get(tr.artist_id, (tr.artist.name, 0))
                artists_map[tr.artist_id] = (name, cnt + 1)
            if tr.genre and tr.genre.name:
                styles_count[tr.genre.name] += 1
            for st in track_c_styles.get(tr.id, set()):
                styles_count[st] += 1
            if tr.year and 1900 <= tr.year <= 2100:
                decades_count[(tr.year // 10) * 10] += 1

            pref = prefs.get(tr.id)
            tags = _mood_words(pref.mood_tags_json) if pref else set()
            genre_l = (tr.genre.name if tr.genre else "").lower()
            title_l = tr.title.lower()
            cmoods = track_c_moods.get(tr.id, set())

            for mood in STANDARD_MOODS:
                if mood == "découverte":
                    if tr.play_count == 0:
                        moods_count[mood] += 1
                elif (
                    mood in tags
                    or mood in genre_l
                    or any(mood in cm for cm in cmoods)
                    or (mood == "instrumental" and "instrumental" in title_l)
                    or (mood == "acoustique" and ("acoust" in title_l or "unplugged" in title_l))
                ):
                    moods_count[mood] += 1

        return {
            "artists": [
                {"id": aid, "name": name, "track_count": cnt}
                for aid, (name, cnt) in sorted(artists_map.items(), key=lambda x: (-x[1][1], x[1][0].lower()))
            ][:100],
            "styles": [
                {"name": name, "track_count": cnt}
                for name, cnt in sorted(styles_count.items(), key=lambda x: (-x[1], x[0].lower()))
            ][:40],
            "decades": [
                {"decade": dec, "label": f"Années {dec}", "track_count": decades_count[dec]}
                for dec in sorted(decades_count.keys())
            ],
            "moods": [
                {"name": m, "track_count": moods_count.get(m, 0)}
                for m in STANDARD_MOODS
            ],
        }


def create_radio_session(
    db: DatabaseManager,
    *,
    radio_type: str,
    seed: dict[str, Any],
    limit: int = 40,
) -> dict[str, Any]:
    """Generate and persist a personalized local-only radio session."""
    clean_type = radio_type if radio_type in {"artist", "style", "decade", "period", "mood", "smart"} else "smart"
    explanation: list[str] = []

    with db.session(write=True) as session:
        all_tracks = (
            session.execute(
                select(Track)
                .options(
                    joinedload(Track.artist),
                    joinedload(Track.album),
                    joinedload(Track.genre),
                    joinedload(Track.album_artist),
                )
                .where(Track.availability == "present")
            )
            .scalars()
            .unique()
            .all()
        )
        prefs = {
            p.track_id: p
            for p in session.execute(select(TrackDiscoveryPref)).scalars().all()
        }
        excluded_ids = {tid for tid, p in prefs.items() if p.radio_excluded}
        eligible = [t for t in all_tracks if t.id not in excluded_ids]

        # Preload cultural links for enrichment
        c_rows = session.execute(
            select(CultureTrackLink.track_id, CultureSong.style, CultureAlbum.mood)
            .join(CultureSong, CultureTrackLink.culture_song_id == CultureSong.id)
            .outerjoin(CultureAlbum, CultureSong.album_id == CultureAlbum.id)
            .where(CultureTrackLink.confidence_level.in_(("certain", "probable", "manual_confirmed")))
        ).all()
        track_c_styles: dict[int, set[str]] = defaultdict(set)
        track_c_moods: dict[int, set[str]] = defaultdict(set)
        for tid, st, md in c_rows:
            if st:
                track_c_styles[tid].add(st.lower())
            if md:
                track_c_moods[tid].add(md.lower())

        selected: list[Track] = []
        name = "Radio découverte"

        if clean_type == "artist":
            artist_id = int(seed.get("artist_id") or 0)
            artist_obj = session.get(Artist, artist_id) if artist_id else None
            if artist_obj is None:
                raise ValueError("Artiste local introuvable pour cette radio.")
            name = f"Radio {artist_obj.name}"
            own_tracks = [t for t in eligible if t.artist_id == artist_id]
            own_genres = {t.genre_id for t in own_tracks if t.genre_id}
            collab_tracks = [
                t
                for t in eligible
                if t.artist_id != artist_id
                and (artist_obj.name.lower() in t.title.lower() or t.album_artist_id == artist_id)
            ]
            related_culture_ids, c_reasons = _find_related_culture_artist_ids(session, artist_id)
            culture_tracks = [t for t in eligible if t.artist_id in related_culture_ids]
            same_genre_tracks = [
                t
                for t in eligible
                if t.artist_id != artist_id and t.genre_id in own_genres and t.artist_id not in related_culture_ids
            ]

            seen: set[int] = set()
            for bucket in (own_tracks, collab_tracks, culture_tracks, same_genre_tracks):
                for t in bucket:
                    if t.id not in seen:
                        seen.add(t.id)
                        selected.append(t)

            explanation.append(f"{len(own_tracks)} titre(s) de {artist_obj.name}")
            if collab_tracks:
                explanation.append(f"{len(collab_tracks)} collaboration(s)")
            if culture_tracks:
                explanation.append(f"{len(culture_tracks)} titre(s) d'artistes proches ({', '.join(c_reasons)})")
            if same_genre_tracks:
                explanation.append(f"{len(same_genre_tracks)} titre(s) du même genre local")

        elif clean_type == "style":
            style = str(seed.get("style") or "").strip()
            if not style:
                raise ValueError("Style ou genre requis.")
            s_low = style.lower()
            name = f"Radio {style}"
            selected = [
                t
                for t in eligible
                if (t.genre and s_low in t.genre.name.lower())
                or any(s_low in cs for cs in track_c_styles.get(t.id, set()))
            ]
            explanation.append(f"Filtrage sur le genre ou style culturel « {style} »")

        elif clean_type == "decade":
            decade = int(seed.get("decade") or 0)
            y_min, y_max = decade, decade + 9
            name = f"Radio années {decade}"
            selected = [t for t in eligible if t.year is not None and y_min <= t.year <= y_max]
            explanation.append(f"Titres parus entre {y_min} et {y_max}")

        elif clean_type == "period":
            y_min = int(seed.get("year_min") or 1900)
            y_max = int(seed.get("year_max") or 2100)
            if y_min > y_max:
                y_min, y_max = y_max, y_min
            name = f"Radio {y_min}–{y_max}"
            selected = [t for t in eligible if t.year is not None and y_min <= t.year <= y_max]
            explanation.append(f"Période personnalisée {y_min}–{y_max}")

        elif clean_type == "mood":
            mood = str(seed.get("mood") or "").strip().lower()
            if not mood:
                raise ValueError("Ambiance requise.")
            name = f"Radio ambiance {mood}"
            if mood == "découverte":
                selected = [t for t in eligible if t.play_count == 0]
                explanation.append("Titres jamais écoutés dans votre bibliothèque")
            else:
                for t in eligible:
                    pref = prefs.get(t.id)
                    tags = _mood_words(pref.mood_tags_json) if pref else set()
                    genre_l = (t.genre.name if t.genre else "").lower()
                    title_l = t.title.lower()
                    if (
                        mood in tags
                        or mood in genre_l
                        or any(mood in cm for cm in track_c_moods.get(t.id, set()))
                        or (mood == "instrumental" and "instrumental" in title_l)
                        or (mood == "acoustique" and ("acoust" in title_l or "unplugged" in title_l))
                    ):
                        selected.append(t)
                explanation.append(
                    "Basée uniquement sur vos étiquettes d'ambiance, genres, métadonnées d'albums Culture ou titres explicites."
                )

        else:
            name = "Radio aléatoire intelligente"
            selected = eligible
            explanation.append("Mélange intelligent répartissant les artistes et favorisant les titres moins écoutés")

        ordered = smart_shuffle_tracks(selected, limit=max(1, min(int(limit), 120)))
        queue_ids = [t.id for t in ordered]

        # Mark previous active radio sessions as inactive
        for old in session.execute(select(RadioSession).where(RadioSession.is_active.is_(True))).scalars().all():
            old.is_active = False

        now = utcnow()
        radio_row = RadioSession(
            name=name[:256],
            radio_type=clean_type,
            seed_json=json.dumps(seed, ensure_ascii=False),
            queue_ids_json=json.dumps(queue_ids),
            current_index=0,
            recent_track_ids_json=json.dumps([]),
            excluded_track_ids_json=json.dumps(sorted(excluded_ids)),
            is_active=True,
            created_at=now,
            updated_at=now,
        )
        session.add(radio_row)
        session.flush()

        track_map = {t.id: t for t in ordered}
        return {
            "id": radio_row.id,
            "name": radio_row.name,
            "radio_type": radio_row.radio_type,
            "seed": seed,
            "queue_ids": queue_ids,
            "tracks": [serialize_track_compact(track_map[tid]) for tid in queue_ids if tid in track_map],
            "current_index": 0,
            "is_active": True,
            "explanation": explanation,
            "updated_at": radio_row.updated_at.isoformat(),
        }


def _hydrate_radio(session, row: RadioSession) -> dict[str, Any]:
    queue_ids = [int(x) for x in _parse_json_list(row.queue_ids_json)]
    if queue_ids:
        tracks = (
            session.execute(
                select(Track)
                .options(joinedload(Track.artist), joinedload(Track.album), joinedload(Track.genre), joinedload(Track.album_artist))
                .where(Track.id.in_(queue_ids))
            )
            .scalars()
            .unique()
            .all()
        )
        track_map = {t.id: t for t in tracks}
    else:
        track_map = {}

    try:
        seed = json.loads(row.seed_json)
    except Exception:
        seed = {}

    return {
        "id": row.id,
        "name": row.name,
        "radio_type": row.radio_type,
        "seed": seed,
        "queue_ids": queue_ids,
        "tracks": [serialize_track_compact(track_map[tid]) for tid in queue_ids if tid in track_map],
        "current_index": row.current_index,
        "is_active": row.is_active,
        "excluded_track_ids": _parse_json_list(row.excluded_track_ids_json),
        "updated_at": row.updated_at.isoformat(),
    }


def list_radio_sessions(db: DatabaseManager, *, limit: int = 10) -> list[dict[str, Any]]:
    with db.session() as session:
        rows = (
            session.execute(
                select(RadioSession).order_by(desc(RadioSession.is_active), desc(RadioSession.updated_at)).limit(limit)
            )
            .scalars()
            .all()
        )
        return [_hydrate_radio(session, r) for r in rows]


def get_active_radio(db: DatabaseManager) -> dict[str, Any] | None:
    with db.session() as session:
        row = session.execute(
            select(RadioSession)
            .where(RadioSession.is_active.is_(True))
            .order_by(desc(RadioSession.updated_at))
            .limit(1)
        ).scalar_one_or_none()
        return _hydrate_radio(session, row) if row else None


def exclude_track_from_radio(db: DatabaseManager, radio_id: int, track_id: int) -> dict[str, Any] | None:
    with db.session(write=True) as session:
        row = session.get(RadioSession, radio_id)
        if row is None:
            return None
        # Persist preference globally so future radios also respect the exclusion.
        pref = session.get(TrackDiscoveryPref, track_id)
        if pref is None:
            pref = TrackDiscoveryPref(track_id=track_id, radio_excluded=True, updated_at=utcnow())
            session.add(pref)
        else:
            pref.radio_excluded = True
            pref.updated_at = utcnow()

        queue_ids = [int(x) for x in _parse_json_list(row.queue_ids_json) if int(x) != track_id]
        excluded = sorted({int(x) for x in _parse_json_list(row.excluded_track_ids_json)} | {track_id})
        row.queue_ids_json = json.dumps(queue_ids)
        row.excluded_track_ids_json = json.dumps(excluded)
        row.current_index = min(row.current_index, max(0, len(queue_ids) - 1))
        row.updated_at = utcnow()
        session.flush()
        return _hydrate_radio(session, row)

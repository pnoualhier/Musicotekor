"""Offline musical games built strictly on real local files and verified Culture catalog facts."""

from __future__ import annotations

import json
import random
from typing import Any

from sqlalchemy import desc, func, select
from sqlalchemy.orm import joinedload

from ..database.database import DatabaseManager
from ..database.models import (
    Album,
    Artist,
    CultureAlbum,
    CultureArtist,
    CultureSong,
    CultureTimelineEvent,
    DiscoveryGoal,
    GameSession,
    ListeningHistory,
    Track,
    utcnow,
)

DIFFICULTY_POINTS = {"easy": 10, "medium": 20, "hard": 30}
DIFFICULTY_TOLERANCE_YEARS = {"easy": 5, "medium": 2, "hard": 0}


def _normalize_answer(text: str) -> str:
    import unicodedata, re

    t = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode("ascii").lower()
    t = re.sub(r"[^a-z0-9]+", " ", t).strip()
    return t


def _distractors(pool: list[str], correct: str, count: int, rng: random.Random) -> list[str]:
    norm_correct = _normalize_answer(correct)
    uniq = [x for x in dict.fromkeys(pool) if x and _normalize_answer(x) != norm_correct]
    rng.shuffle(uniq)
    choices = uniq[:count] + [correct]
    rng.shuffle(choices)
    return choices


def generate_blind_test(
    db: DatabaseManager,
    *,
    count: int = 5,
    difficulty: str = "medium",
    clip_seconds: int = 12,
    mode: str = "title",
) -> dict[str, Any]:
    """Prepare blind test rounds without revealing answers before submission."""
    diff = difficulty if difficulty in DIFFICULTY_POINTS else "medium"
    clean_mode = mode if mode in {"title", "artist", "album"} else "title"
    rng = random.Random()

    with db.session() as session:
        tracks = (
            session.execute(
                select(Track)
                .options(joinedload(Track.artist), joinedload(Track.album))
                .where(Track.availability == "present")
            )
            .scalars()
            .unique()
            .all()
        )
        if clean_mode == "artist":
            eligible = [t for t in tracks if t.artist and t.artist.name]
            pool = [t.artist.name for t in eligible if t.artist]
        elif clean_mode == "album":
            eligible = [t for t in tracks if t.album and t.album.title]
            pool = [t.album.title for t in eligible if t.album]
        else:
            eligible = [t for t in tracks if t.title]
            pool = [t.title for t in eligible]

        if not eligible:
            return {"game_type": "blind_test", "mode": clean_mode, "difficulty": diff, "rounds": [], "empty_reason": "Aucun fichier local éligible."}

        rng.shuffle(eligible)
        chosen = eligible[: max(1, min(int(count), 15))]
        rounds = []
        for idx, t in enumerate(chosen):
            dur = float(t.duration_seconds or 0.0)
            clip_len = max(5, min(int(clip_seconds), 30))
            if dur > clip_len + 10:
                start_sec = round(rng.uniform(5.0, max(6.0, dur - clip_len - 5.0)), 1)
            else:
                start_sec = 0.0

            answer = (
                t.artist.name if clean_mode == "artist" and t.artist
                else t.album.title if clean_mode == "album" and t.album
                else t.title
            )
            rounds.append(
                {
                    "round_id": idx + 1,
                    "track_id": t.id,
                    "stream_url": f"/api/library/tracks/{t.id}/stream",
                    "start_seconds": start_sec,
                    "clip_seconds": clip_len,
                    "prompt": (
                        "Quel est l'artiste ?" if clean_mode == "artist"
                        else "De quel album provient cet extrait ?" if clean_mode == "album"
                        else "Quel est le titre de ce morceau ?"
                    ),
                    "options": _distractors(pool, answer, 3, rng) if len(set(pool)) >= 2 else [],
                }
            )
        return {
            "game_type": "blind_test",
            "mode": clean_mode,
            "difficulty": diff,
            "rounds": rounds,
        }


def check_blind_test_answer(
    db: DatabaseManager,
    *,
    track_id: int,
    mode: str,
    answer: str,
    difficulty: str = "medium",
) -> dict[str, Any]:
    with db.session() as session:
        t = (
            session.execute(
                select(Track)
                .options(joinedload(Track.artist), joinedload(Track.album))
                .where(Track.id == track_id)
            )
            .scalar_one_or_none()
        )
        if t is None:
            raise LookupError("Piste introuvable.")

        expected = (
            t.artist.name if mode == "artist" and t.artist
            else t.album.title if mode == "album" and t.album
            else t.title
        )
        is_correct = _normalize_answer(answer) == _normalize_answer(expected)
        points = DIFFICULTY_POINTS.get(difficulty, 20) if is_correct else 0
        return {
            "correct": is_correct,
            "expected": expected,
            "points": points,
            "track": {
                "id": t.id,
                "title": t.title,
                "artist": t.artist.name if t.artist else None,
                "album": t.album.title if t.album else None,
                "year": t.year,
            },
        }


def generate_cover_game(db: DatabaseManager, *, count: int = 5, difficulty: str = "medium") -> dict[str, Any]:
    """Generate album guessing rounds from local albums (only when real albums exist)."""
    diff = difficulty if difficulty in DIFFICULTY_POINTS else "medium"
    rng = random.Random()
    with db.session() as session:
        albums = (
            session.execute(select(Album).options(joinedload(Album.artist)))
            .scalars()
            .unique()
            .all()
        )
        if not albums:
            return {"game_type": "covers", "difficulty": diff, "rounds": [], "empty_reason": "Aucun album local indexé."}
        pool = [a.title for a in albums if a.title]
        rng.shuffle(albums)
        rounds = []
        for idx, al in enumerate(albums[: max(1, min(int(count), 12))]):
            rounds.append(
                {
                    "round_id": idx + 1,
                    "album_id": al.id,
                    "cover_url": f"/api/library/albums/{al.id}/cover",
                    "has_year": al.year is not None,
                    "prompt": "Retrouvez l'album correspondant à cette pochette.",
                    "options": _distractors(pool, al.title, 3, rng) if len(set(pool)) >= 2 else [],
                }
            )
        return {"game_type": "covers", "difficulty": diff, "rounds": rounds}


def check_cover_answer(
    db: DatabaseManager,
    *,
    album_id: int,
    answer: str,
    year_guess: int | None = None,
    difficulty: str = "medium",
) -> dict[str, Any]:
    with db.session() as session:
        al = (
            session.execute(select(Album).options(joinedload(Album.artist)).where(Album.id == album_id))
            .scalar_one_or_none()
        )
        if al is None:
            raise LookupError("Album introuvable.")
        ok = _normalize_answer(answer) == _normalize_answer(al.title)
        year_bonus = 0
        if year_guess is not None and al.year is not None and abs(int(year_guess) - al.year) <= 1:
            year_bonus = 10
        points = (DIFFICULTY_POINTS.get(difficulty, 20) if ok else 0) + year_bonus
        return {
            "correct": ok,
            "expected_album": al.title,
            "expected_artist": al.artist.name if al.artist else None,
            "expected_year": al.year,
            "year_bonus": year_bonus,
            "points": points,
        }


def generate_years_game(db: DatabaseManager, *, count: int = 5, difficulty: str = "medium") -> dict[str, Any]:
    """Guess release year of local tracks or Culture songs (only items with real known year)."""
    diff = difficulty if difficulty in DIFFICULTY_POINTS else "medium"
    rng = random.Random()
    with db.session() as session:
        candidates: list[dict[str, Any]] = []
        for t in (
            session.execute(
                select(Track)
                .options(joinedload(Track.artist), joinedload(Track.album))
                .where(Track.availability == "present", Track.year.is_not(None))
            )
            .scalars()
            .unique()
            .all()
        ):
            if t.year and 1900 <= t.year <= 2030:
                candidates.append(
                    {
                        "item_type": "track",
                        "item_id": t.id,
                        "title": t.title,
                        "artist": t.artist.name if t.artist else "Artiste inconnu",
                        "year": int(t.year),
                    }
                )
        for cs in (
            session.execute(select(CultureSong).where(CultureSong.year.is_not(None)))
            .scalars()
            .all()
        ):
            if cs.year and 1900 <= cs.year <= 2030:
                candidates.append(
                    {
                        "item_type": "culture_song",
                        "item_id": cs.id,
                        "title": cs.title,
                        "artist": cs.artist_name or "Catalogue Culture",
                        "year": int(cs.year),
                    }
                )

        if not candidates:
            return {"game_type": "years", "difficulty": diff, "rounds": [], "empty_reason": "Aucun titre avec année connue."}
        rng.shuffle(candidates)
        rounds = []
        for idx, c in enumerate(candidates[: max(1, min(int(count), 15))]):
            rounds.append(
                {
                    "round_id": idx + 1,
                    "item_type": c["item_type"],
                    "item_id": c["item_id"],
                    "title": c["title"],
                    "artist": c["artist"],
                    "tolerance": DIFFICULTY_TOLERANCE_YEARS[diff],
                }
            )
        return {"game_type": "years", "difficulty": diff, "rounds": rounds}


def check_years_answer(
    db: DatabaseManager,
    *,
    item_type: str,
    item_id: int,
    year_guess: int,
    difficulty: str = "medium",
) -> dict[str, Any]:
    tol = DIFFICULTY_TOLERANCE_YEARS.get(difficulty, 2)
    with db.session() as session:
        if item_type == "culture_song":
            obj = session.get(CultureSong, item_id)
            expected_year = obj.year if obj else None
            label = f"{obj.title} — {obj.artist_name or ''}" if obj else ""
        else:
            obj = session.get(Track, item_id)
            expected_year = obj.year if obj else None
            label = obj.title if obj else ""
        if expected_year is None:
            raise LookupError("Année indisponible pour cet élément.")
        delta = abs(int(year_guess) - int(expected_year))
        ok = delta <= tol
        points = DIFFICULTY_POINTS.get(difficulty, 20) if ok else 0
        return {
            "correct": ok,
            "expected_year": int(expected_year),
            "delta": delta,
            "tolerance": tol,
            "points": points,
            "label": label,
        }


def generate_culture_quiz(db: DatabaseManager, *, count: int = 5, difficulty: str = "medium") -> dict[str, Any]:
    """Generate factual multiple-choice quiz questions strictly from verified Culture catalog rows."""
    diff = difficulty if difficulty in DIFFICULTY_POINTS else "medium"
    rng = random.Random()
    questions: list[dict[str, Any]] = []

    with db.session() as session:
        songs = session.execute(select(CultureSong).where(CultureSong.artist_name.is_not(None))).scalars().all()
        artists = session.execute(select(CultureArtist)).scalars().all()
        albums = session.execute(select(CultureAlbum).where(CultureAlbum.artist_name.is_not(None))).scalars().all()
        events = session.execute(select(CultureTimelineEvent).where(CultureTimelineEvent.year.is_not(None))).scalars().all()

        artist_names = [a.name for a in artists if a.name]
        years_pool = [str(e.year) for e in events if e.year]

        # 1. Who performed song X?
        if len(songs) >= 4 and len(artist_names) >= 4:
            sample_songs = list(songs)
            rng.shuffle(sample_songs)
            for s in sample_songs[:4]:
                if s.artist_name:
                    questions.append(
                        {
                            "question": f"Quel artiste interprète « {s.title} » ?",
                            "options": _distractors(artist_names, s.artist_name, 3, rng),
                            "answer": s.artist_name,
                            "source_note": f"Catalogue Chansonor ({s.year or 'année non précisée'})",
                        }
                    )

        # 2. Album artist
        if len(albums) >= 4 and len(artist_names) >= 4:
            sample_albums = list(albums)
            rng.shuffle(sample_albums)
            for al in sample_albums[:3]:
                if al.artist_name:
                    questions.append(
                        {
                            "question": f"À quel artiste associe-t-on l'album « {al.title} » ?",
                            "options": _distractors(artist_names, al.artist_name, 3, rng),
                            "answer": al.artist_name,
                            "source_note": f"Discographie Chansonor ({al.year or 's.d.'})",
                        }
                    )

        # 3. Song release year
        dated_songs = [s for s in songs if s.year and 1920 <= s.year <= 2026]
        if len(dated_songs) >= 4:
            rng.shuffle(dated_songs)
            song_years = [str(s.year) for s in dated_songs]
            for s in dated_songs[:3]:
                questions.append(
                    {
                        "question": f"En quelle année est sortie « {s.title} » ({s.artist_name}) ?",
                        "options": _distractors(song_years, str(s.year), 3, rng),
                        "answer": str(s.year),
                        "source_note": "Catalogue Chansonor",
                    }
                )

        # 4. Timeline year
        if len(events) >= 4:
            sample_ev = list(events)
            rng.shuffle(sample_ev)
            for ev in sample_ev[:3]:
                questions.append(
                    {
                        "question": f"En quelle année a eu lieu : « {ev.title} » ?",
                        "options": _distractors(years_pool, str(ev.year), 3, rng),
                        "answer": str(ev.year),
                        "source_note": ev.period or "Chronologie Chansonor",
                    }
                )

        # 5. Artist region
        regional = [a for a in artists if a.region]
        regions_pool = [a.region for a in regional if a.region]
        if len(set(regions_pool)) >= 4:
            rng.shuffle(regional)
            for a in regional[:2]:
                questions.append(
                    {
                        "question": f"Quelle région est associée à {a.name} dans Chansonor ?",
                        "options": _distractors(regions_pool, str(a.region), 3, rng),
                        "answer": str(a.region),
                        "source_note": "Fiche artiste Chansonor",
                    }
                )

    if not questions:
        return {
            "game_type": "quiz",
            "difficulty": diff,
            "questions": [],
            "empty_reason": "Importez le catalogue Culture Chansonor pour générer le quiz.",
        }

    rng.shuffle(questions)
    picked = questions[: max(1, min(int(count), 15))]
    for idx, q in enumerate(picked):
        q["question_id"] = idx + 1
    return {"game_type": "quiz", "difficulty": diff, "questions": picked}


def save_game_session(
    db: DatabaseManager,
    *,
    game_type: str,
    difficulty: str,
    score: int,
    max_score: int,
    correct_count: int,
    attempts_count: int,
    details: dict[str, Any] | None = None,
) -> dict[str, Any]:
    now = utcnow()
    with db.session(write=True) as session:
        row = GameSession(
            game_type=game_type[:32],
            difficulty=difficulty[:32],
            score=max(0, int(score)),
            max_score=max(0, int(max_score)),
            correct_count=max(0, int(correct_count)),
            attempts_count=max(0, int(attempts_count)),
            details_json=json.dumps(details, ensure_ascii=False) if details else None,
            started_at=now,
            completed_at=now,
        )
        session.add(row)
        session.flush()
        out = {
            "id": row.id,
            "game_type": row.game_type,
            "difficulty": row.difficulty,
            "score": row.score,
            "max_score": row.max_score,
            "correct_count": row.correct_count,
            "attempts_count": row.attempts_count,
            "completed_at": row.completed_at.isoformat() if row.completed_at else None,
        }
    sync_goals_and_badges(db)
    return out


def sync_goals_and_badges(db: DatabaseManager) -> list[dict[str, Any]]:
    """Compute personal progression goals and subtle badges from real listens and games."""
    now = utcnow()
    with db.session(write=True) as session:
        total_sig = int(
            session.execute(
                select(func.count(ListeningHistory.id)).where(
                    ListeningHistory.is_significant.is_(True),
                    ListeningHistory.excluded_from_stats.is_(False),
                )
            ).scalar_one()
            or 0
        )
        distinct_played = int(
            session.execute(
                select(func.count(func.distinct(Track.id))).where(Track.play_count > 0)
            ).scalar_one()
            or 0
        )
        total_games = int(session.execute(select(func.count(GameSession.id))).scalar_one() or 0)
        total_game_score = int(
            session.execute(select(func.coalesce(func.sum(GameSession.score), 0))).scalar_one() or 0
        )

        defs = [
            ("first_listen", "Première écoute", "Réaliser une première écoute significative.", 1, total_sig),
            ("explorer_10", "Explorateur (10 titres)", "Découvrir 10 morceaux distincts de la bibliothèque.", 10, distinct_played),
            ("explorer_50", "Mélomane curieux (50 titres)", "Découvrir 50 morceaux distincts.", 50, distinct_played),
            ("first_game", "Première partie", "Terminer une première partie musicale.", 1, total_games),
            ("score_200", "Culture en jeu (200 pts)", "Atteindre 200 points cumulés dans les jeux.", 200, total_game_score),
        ]

        out = []
        for code, title, desc_text, target, current in defs:
            row = session.execute(select(DiscoveryGoal).where(DiscoveryGoal.code == code)).scalar_one_or_none()
            if row is None:
                row = DiscoveryGoal(
                    code=code,
                    title=title,
                    description=desc_text,
                    target_value=target,
                    current_value=current,
                    unlocked_at=now if current >= target else None,
                    updated_at=now,
                )
                session.add(row)
            else:
                row.current_value = current
                if current >= target and row.unlocked_at is None:
                    row.unlocked_at = now
                row.updated_at = now
            out.append(
                {
                    "code": row.code,
                    "title": row.title,
                    "description": row.description,
                    "target_value": row.target_value,
                    "current_value": min(row.current_value, row.target_value),
                    "unlocked": row.unlocked_at is not None,
                    "unlocked_at": row.unlocked_at.isoformat() if row.unlocked_at else None,
                }
            )
        return out


def get_games_summary(db: DatabaseManager) -> dict[str, Any]:
    goals = sync_goals_and_badges(db)
    with db.session() as session:
        sessions = (
            session.execute(select(GameSession).order_by(desc(GameSession.completed_at)).limit(20))
            .scalars()
            .all()
        )
        total_score = int(
            session.execute(select(func.coalesce(func.sum(GameSession.score), 0))).scalar_one() or 0
        )
        level = 1 + (total_score // 150)
        return {
            "total_score": total_score,
            "level": level,
            "games_played": len(sessions),
            "history": [
                {
                    "id": s.id,
                    "game_type": s.game_type,
                    "difficulty": s.difficulty,
                    "score": s.score,
                    "max_score": s.max_score,
                    "correct_count": s.correct_count,
                    "attempts_count": s.attempts_count,
                    "completed_at": s.completed_at.isoformat() if s.completed_at else None,
                }
                for s in sessions
            ],
            "goals": goals,
        }

"""Personal information about tracks: rating, tags, note. Never written to audio files.

One table holds it (``track_discovery_prefs``), read by the library, the smart playlists, the
recommendations and the statistics.
"""

from __future__ import annotations

import json
from collections import Counter
from typing import Any, Callable

from sqlalchemy import ColumnElement, case, column, func, select, true

from ..database.database import DatabaseManager
from ..database.models import Track, TrackDiscoveryPref, utcnow
from ..utils.text_fold import fold_text

MAX_TAGS = 20
MAX_TAG_LENGTH = 40
MAX_NOTE_LENGTH = 1000
SUGGESTED_TAGS = ("calme", "énergique", "nostalgique", "soirée", "travail", "détente", "voyage")


def parse_tags(raw: str | None) -> list[str]:
    try:
        value = json.loads(raw) if raw else []
    except ValueError:
        return []
    return [str(t).strip() for t in value if str(t).strip()] if isinstance(value, list) else []


def clean_tags(tags: list[Any]) -> list[str]:
    """Lower case, no duplicates (accents and case ignored), alphabetical. Too many is an error, not a cut."""
    kept: dict[str, str] = {}
    for raw in tags:
        tag = " ".join(str(raw).replace("\x00", "").split()).lower()
        if not tag:
            continue
        if len(tag) > MAX_TAG_LENGTH:
            raise ValueError(f"Un tag personnel compte {MAX_TAG_LENGTH} caractères au plus.")
        kept.setdefault(fold_text(tag), tag)
    if len(kept) > MAX_TAGS:
        raise ValueError(f"{MAX_TAGS} tags personnels au plus par morceau.")
    return sorted(kept.values(), key=fold_text)


def has_tag(condition: Callable[[Any], ColumnElement[bool]]) -> ColumnElement[bool]:
    """Tracks having at least one tag that satisfies ``condition(tag column)``."""
    raw = TrackDiscoveryPref.mood_tags_json
    entry = func.json_each(case((func.json_valid(raw) == 1, raw), else_="[]")).table_valued(column("value"))
    return Track.id.in_(
        select(TrackDiscoveryPref.track_id).select_from(TrackDiscoveryPref).join(entry, true()).where(condition(entry.c.value))
    )


def list_tags(db: DatabaseManager) -> dict[str, Any]:
    """Tags in use, most frequent first, and suggestions not used yet."""
    with db.session() as session:
        counts = Counter(
            tag
            for raw in session.execute(
                select(TrackDiscoveryPref.mood_tags_json).where(TrackDiscoveryPref.mood_tags_json.is_not(None))
            ).scalars()
            for tag in parse_tags(raw)
        )
    used = {fold_text(tag) for tag in counts}
    return {
        "items": [{"name": t, "track_count": n} for t, n in sorted(counts.items(), key=lambda i: (-i[1], fold_text(i[0])))],
        "suggestions": [t for t in SUGGESTED_TAGS if fold_text(t) not in used],
    }


def update_many(
    db: DatabaseManager,
    track_ids: list[int],
    *,
    rating: int | None = None,
    clear_rating: bool = False,
    add_tags: list[str] | None = None,
    remove_tags: list[str] | None = None,
) -> int:
    """Same change on several tracks, all or nothing. Returns how many tracks were changed."""
    added = clean_tags(add_tags or [])
    removed = {fold_text(t) for t in clean_tags(remove_tags or [])}
    wanted = list(dict.fromkeys(int(i) for i in track_ids))
    changed = 0
    with db.session(write=True) as session:
        for start in range(0, len(wanted), 500):
            chunk = wanted[start : start + 500]
            known = set(session.execute(select(Track.id).where(Track.id.in_(chunk))).scalars())
            prefs = {
                p.track_id: p
                for p in session.execute(select(TrackDiscoveryPref).where(TrackDiscoveryPref.track_id.in_(chunk))).scalars()
            }
            for track_id in chunk:
                if track_id not in known:
                    continue
                pref = prefs.get(track_id)
                old_rating = pref.rating if pref else None
                old_tags = parse_tags(pref.mood_tags_json) if pref else []
                new_rating = None if clear_rating else rating if rating is not None else old_rating
                new_tags = clean_tags([*(t for t in old_tags if fold_text(t) not in removed), *added]) if added or removed else old_tags
                if (new_rating, new_tags) == (old_rating, old_tags):
                    continue
                if pref is None:
                    pref = TrackDiscoveryPref(track_id=track_id)
                    session.add(pref)
                pref.rating = new_rating
                pref.mood_tags_json = json.dumps(new_tags, ensure_ascii=False)
                pref.updated_at = utcnow()
                changed += 1
    return changed

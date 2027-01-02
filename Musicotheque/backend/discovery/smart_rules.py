"""Rules of smart playlists: validation, and translation into one SQL condition.

Format: ``{"match": "all"|"any", "conditions": [...]}`` where an item is either a condition
``{"field", "op", "value"}`` or a group of the same shape (one level only). The flat format of
version 1.0 (``{"year_min": 1980, "mood": "calme"}``) is still accepted and never rewritten:
``normalize_rules`` translates it on the fly.
"""

from __future__ import annotations

import math
from datetime import date, datetime, timedelta, timezone
from typing import Any, Callable

from sqlalchemy import ColumnElement, and_, false, func, literal, not_, or_, select, true

from ..core.personal import has_tag
from ..database.models import (
    Album,
    Artist,
    CultureSong,
    CultureTrackLink,
    FileAvailability,
    Genre,
    Track,
    TrackDiscoveryPref,
    TrackLyricsPresence,
    TrackReplayGain,
)
from ..utils.text_fold import fold_text
from .periods import local_midnight

MAX_CONDITIONS = 30
MAX_TEXT = 200
CONFIDENT_LINKS = ("certain", "probable", "manual_confirmed")

_TEXT = ("contains", "not_contains", "is", "is_not", "starts_with", "present", "absent")
_NUMBER = ("is", "is_not", "gte", "lte", "gt", "lt", "between", "present", "absent")
_DATE = ("within_days", "older_than_days", "before", "after", "between", "present", "absent")
_FLAG = ("present", "absent")

OPERATORS: dict[str, tuple[str, ...]] = {
    "title": ("contains", "not_contains", "is", "is_not", "starts_with"),
    "artist": _TEXT,
    "album": _TEXT,
    "genre": _TEXT,
    "style": _TEXT,
    "folder": ("contains", "not_contains", "starts_with"),
    "file_format": ("is", "is_not"),
    "mood": ("is", "is_not"),
    "tag": _TEXT,
    "note": ("contains", "not_contains", "present", "absent"),
    "year": _NUMBER,
    "duration": ("gte", "lte", "gt", "lt", "between"),
    "play_count": ("is", "is_not", "gte", "lte", "gt", "lt", "between"),
    "rating": _NUMBER,
    "last_played": _DATE,
    "added": ("within_days", "older_than_days", "before", "after", "between"),
    "favorite": _FLAG,
    "lyrics": _FLAG,
    "cover": _FLAG,
    "replaygain": _FLAG,
    "culture": _FLAG,
    "availability": ("is", "is_not"),
}
NUMBER_FIELDS = {"year", "duration", "play_count", "rating"}
DATE_FIELDS = {"last_played", "added"}
NEGATIONS = {"is_not": "is", "not_contains": "contains", "absent": "present"}
LISTENING_FIELDS = {"play_count", "last_played"}

# Flat rules of version 1.0 → (field, operator).
_LEGACY = {
    "artist": ("artist", "contains"), "album": ("album", "contains"), "genre": ("genre", "contains"),
    "style": ("style", "contains"), "folder": ("folder", "contains"), "file_format": ("file_format", "is"),
    "mood": ("mood", "is"), "rating_min": ("rating", "gte"),
    "last_played_before_days": ("last_played", "older_than_days"), "added_within_days": ("added", "within_days"),
}
_LEGACY_RANGES = {"year": "year", "duration": "duration", "play_count": "play_count"}


class RuleError(ValueError):
    """A rule that cannot be evaluated; the message is shown to the user."""


def _number(value: Any, label: str = "nombre") -> int | float:
    if isinstance(value, str):
        value = value.strip().replace(",", ".")
    try:
        number = float(value) if not isinstance(value, bool) else math.nan
    except (TypeError, ValueError):
        number = math.nan
    if not math.isfinite(number) or abs(number) > 1e9:
        raise RuleError(f"Valeur incorrecte pour une règle : un {label} est attendu.")
    return int(number) if number.is_integer() else number


def _pair(value: Any, convert: Callable[[Any], Any]) -> list[Any]:
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        raise RuleError("« entre » demande deux valeurs.")
    low, high = convert(value[0]), convert(value[1])
    return [low, high] if low <= high else [high, low]


def _day(value: Any) -> str:
    try:
        return date.fromisoformat(str(value)).isoformat()
    except ValueError:
        raise RuleError("Valeur incorrecte pour une règle : une date est attendue.") from None


def _days(value: Any) -> int:
    days = _number(value, "nombre de jours")
    if not isinstance(days, int) or not 0 <= days <= 36500:
        raise RuleError("Valeur incorrecte pour une règle : un nombre de jours entre 0 et 36 500 est attendu.")
    return days


def _clean_condition(raw: dict[str, Any]) -> dict[str, Any]:
    field, op = str(raw.get("field")), str(raw.get("op"))
    if field not in OPERATORS:
        raise RuleError(f"Critère inconnu dans une règle : « {field[:40]} ».")
    if op not in OPERATORS[field]:
        raise RuleError(f"L'opérateur « {op[:40]} » n'existe pas pour le critère « {field} ».")
    if op in ("present", "absent"):
        return {"field": field, "op": op}
    value = raw.get("value")
    if field in NUMBER_FIELDS:
        value = _pair(value, _number) if op == "between" else _number(value)
    elif field in DATE_FIELDS:
        value = _pair(value, _day) if op == "between" else _days(value) if op.endswith("_days") else _day(value)
    elif field == "availability":
        if value not in {a.value for a in FileAvailability}:
            raise RuleError("État de fichier inconnu dans une règle.")
    else:
        value = str(value if value is not None else "").replace("\x00", "").strip()[:MAX_TEXT]
        if not value:
            raise RuleError("Une règle est incomplète : complétez ou retirez la ligne vide.")
    return {"field": field, "op": op, "value": value}


def _from_legacy(rules: dict[str, Any]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for key, (field, op) in _LEGACY.items():
        if rules.get(key) not in (None, ""):
            out.append({"field": field, "op": op, "value": rules[key]})
    for prefix, field in _LEGACY_RANGES.items():
        low, high = (rules.get(f"{prefix}_{end}") for end in ("min", "max"))
        if low is not None and high is not None:
            if _number(low) > _number(high):  # matched nothing in 1.0, and must not start matching
                out += [{"field": field, "op": "gte", "value": low}, {"field": field, "op": "lte", "value": high}]
            else:
                out.append({"field": field, "op": "between", "value": [low, high]})
        elif low is not None:
            out.append({"field": field, "op": "gte", "value": low})
        elif high is not None:
            out.append({"field": field, "op": "lte", "value": high})
    if rules.get("never_played"):
        out.append({"field": "play_count", "op": "is", "value": 0})
    for key, field in (("is_favorite", "favorite"), ("has_culture", "culture")):
        if isinstance(rules.get(key), bool):
            out.append({"field": field, "op": "present" if rules[key] else "absent"})
    return out


def normalize_rules(rules: Any) -> dict[str, Any]:
    """Validated rules in the current format. Raises RuleError with a message for the user."""
    if not isinstance(rules, dict):
        raise RuleError("Règles illisibles.")
    if "conditions" not in rules:
        return {"match": "all", "conditions": [_clean_condition(c) for c in _from_legacy(rules)]}
    count = 0

    def clean(node: Any, depth: int) -> dict[str, Any]:
        nonlocal count
        match, items = node.get("match", "all"), node.get("conditions")
        if match not in ("all", "any") or not isinstance(items, list):
            raise RuleError("Règles illisibles.")
        out: list[dict[str, Any]] = []
        for item in items:
            if not isinstance(item, dict):
                raise RuleError("Règles illisibles.")
            if "conditions" in item:
                if depth:
                    raise RuleError("Un groupe de règles ne peut pas contenir un autre groupe.")
                group = clean(item, depth + 1)
                if group["conditions"]:
                    out.append(group)
                continue
            count += 1
            if count > MAX_CONDITIONS:
                raise RuleError(f"{MAX_CONDITIONS} règles au plus par playlist.")
            out.append(_clean_condition(item))
        return {"match": match, "conditions": out}

    return clean(rules, 0)


def fields_used(rules: dict[str, Any]) -> set[str]:
    """Fields of normalized rules."""
    found: set[str] = set()
    for item in rules["conditions"]:
        found |= fields_used(item) if "conditions" in item else {item["field"]}
    return found


# ---------------------------------------------------------------------------
# SQL
# ---------------------------------------------------------------------------


def _local_midnight(day: str, offset_days: int = 0) -> datetime:
    """Start of a day as the user lives it, in UTC (dates are stored in UTC)."""
    return local_midnight(date.fromisoformat(day) + timedelta(days=offset_days))


def _text(expr: Any, op: str, value: str) -> ColumnElement[bool]:
    folded = func.mq_fold(expr)
    if op == "present":
        return folded != ""
    wanted = fold_text(value)
    if op == "is":
        return folded == wanted
    if op == "contains":
        return func.instr(folded, wanted) > 0
    return func.substr(folded, 1, len(wanted)) == wanted


def _compare(expr: Any, op: str, value: Any) -> ColumnElement[bool]:
    if op == "present":
        return expr.isnot(None)
    if op == "between":
        return expr.between(*value)
    return {"is": expr == value, "gte": expr >= value, "lte": expr <= value, "gt": expr > value, "lt": expr < value}[op]


def _when(expr: Any, op: str, value: Any, now: datetime) -> ColumnElement[bool]:
    if op == "present":
        return expr.isnot(None)
    if op == "within_days":
        return expr >= now - timedelta(days=value)
    if op == "older_than_days":
        return expr <= now - timedelta(days=value)
    if op == "before":
        return expr < _local_midnight(value)
    if op == "after":
        return expr >= _local_midnight(value, 1)
    return and_(expr >= _local_midnight(value[0]), expr < _local_midnight(value[1], 1))


def _culture_ids(*where: ColumnElement[bool]) -> ColumnElement[bool]:
    return Track.id.in_(
        select(CultureTrackLink.track_id)
        .join(CultureSong, CultureTrackLink.culture_song_id == CultureSong.id)
        .where(CultureTrackLink.confidence_level.in_(CONFIDENT_LINKS), *where)
    )


def _tags(op: str, value: str) -> ColumnElement[bool]:
    return has_tag(lambda tag: _text(tag, op, value))


def _positive(field: str, op: str, value: Any, now: datetime) -> ColumnElement[bool]:
    genre_is = lambda o, v: Track.genre_id.in_(select(Genre.id).where(_text(Genre.name, o, v)))  # noqa: E731
    if field == "title":
        return _text(Track.title, op, value)
    if field == "artist":
        return Track.artist_id.in_(select(Artist.id).where(_text(Artist.name, op, value)))
    if field == "album":
        return Track.album_id.in_(select(Album.id).where(_text(Album.title, op, value)))
    if field == "genre":
        return genre_is(op, value)
    if field == "style":
        return or_(genre_is(op, value), _culture_ids(_text(CultureSong.style, op, value)))
    if field == "folder":
        return _text(Track.file_path, op, value)
    if field == "file_format":
        return func.ltrim(func.mq_fold(Track.file_format), ".") == fold_text(value).lstrip(".")
    if field == "tag":
        return _tags(op, value)
    if field == "note":
        return Track.id.in_(select(TrackDiscoveryPref.track_id).where(_text(TrackDiscoveryPref.notes, op, value)))
    if field == "mood":
        # Evidence only: personal tag, genre, culture style, or an explicit word in the title.
        mood = fold_text(value)
        words = {"instrumental": ("instrumental",), "acoustique": ("acoust", "unplugged")}.get(mood, ())
        return or_(
            _tags("is", value), genre_is("contains", value), _culture_ids(_text(CultureSong.style, "contains", value)),
            *(_text(Track.title, "contains", word) for word in words),
        )
    if field == "rating":
        return Track.id.in_(select(TrackDiscoveryPref.track_id).where(_compare(TrackDiscoveryPref.rating, op, value)))
    if field in NUMBER_FIELDS:
        return _compare({"year": Track.year, "duration": Track.duration_seconds, "play_count": Track.play_count}[field], op, value)
    if field in DATE_FIELDS:
        return _when({"last_played": Track.last_played_at, "added": Track.indexed_at}[field], op, value, now)
    if field == "favorite":
        return Track.is_favorite.is_(True)
    if field == "cover":
        return Track.has_cover.is_(True)
    if field == "culture":
        return _culture_ids()
    if field == "lyrics":
        return Track.id.in_(
            select(TrackLyricsPresence.track_id).where(or_(TrackLyricsPresence.in_tags, TrackLyricsPresence.in_file))
        )
    if field == "replaygain":
        return Track.id.in_(
            select(TrackReplayGain.track_id).where(
                or_(TrackReplayGain.track_gain_db.isnot(None), TrackReplayGain.album_gain_db.isnot(None))
            )
        )
    return Track.availability == value


def _condition(item: dict[str, Any], now: datetime) -> ColumnElement[bool]:
    field, op, value = item["field"], item["op"], item.get("value")
    positive = NEGATIONS.get(op, op)
    # A missing value never satisfies a comparison, and always satisfies its negation.
    expr = func.coalesce(_positive(field, positive, value, now), literal(False))
    return not_(expr) if op in NEGATIONS else expr == true()


def to_sql(rules: dict[str, Any], now: datetime) -> ColumnElement[bool]:
    """Condition on ``Track`` for normalized rules; no rule selects everything."""
    parts = [to_sql(i, now) if "conditions" in i else _condition(i, now) for i in rules["conditions"]]
    if not parts:
        return true()
    return and_(true(), *parts) if rules["match"] == "all" else or_(false(), *parts)

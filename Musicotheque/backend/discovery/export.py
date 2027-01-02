"""Statistics and history as CSV or JSON. Only ever produced on request, and only for the user's own browser."""

from __future__ import annotations

import csv
import io
import json
from typing import Any, Iterable, Iterator

from .. import __version__

_BOM = "\ufeff"  # spreadsheets then read accents properly
_HISTORY_COLUMNS = {
    "started_at": "Date", "title": "Titre", "artist": "Artiste", "album": "Album", "listened_seconds": "Secondes écoutées",
    "duration_seconds": "Durée (s)", "source": "Source", "status": "Statut", "is_significant": "Significative",
    "excluded_from_stats": "Exclue des statistiques",
}
_STATS_COLUMNS = ("Rubrique", "Nom", "Artiste", "Écoutes", "Secondes écoutées", "Morceaux")

_ENGLISH = {
    "Date": "Date", "Titre": "Title", "Artiste": "Artist", "Album": "Album", "Secondes écoutées": "Seconds listened",
    "Durée (s)": "Duration (s)", "Source": "Source", "Statut": "Status", "Significative": "Counted",
    "Exclue des statistiques": "Excluded from statistics", "Rubrique": "Section", "Nom": "Name", "Écoutes": "Plays",
    "Morceaux": "Tracks", "Résumé": "Summary", "Écoutes comptées": "Counted plays", "Nouvelles découvertes": "New discoveries",
    "Morceaux réécoutés": "Tracks played again", "Bibliothèque": "Library", "Artistes": "Artists", "Albums": "Albums",
    "Titres": "Tracks", "Genres": "Genres", "Décennies": "Decades", "Activité": "Activity", "Notes": "Ratings",
    "Tags personnels": "Personal tags", "{rating} sur 5": "{rating} out of 5", "oui": "yes", "non": "no",
}


def _word(french: str, lang: str) -> str:
    return _ENGLISH[french] if lang == "en" else french


def _cell(value: Any, lang: str = "fr") -> Any:
    """A title such as « =1+1 » must stay a text: spreadsheets would run it as a formula."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return _word("oui" if value else "non", lang)
    if isinstance(value, str) and value.lstrip()[:1] in ("=", "+", "-", "@"):
        return "'" + value
    return value


def _csv(header: Iterable[str], rows: Iterable[Iterable[Any]], lang: str) -> Iterator[str]:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    buffer.write(_BOM)
    writer.writerow([_word(name, lang) for name in header])
    for count, row in enumerate(rows):
        writer.writerow([_cell(v, lang) for v in row])
        if count % 500 == 499:
            yield buffer.getvalue()
            buffer.seek(0)
            buffer.truncate()
    yield buffer.getvalue()


def history_csv(rows: Iterable[dict[str, Any]], lang: str = "fr") -> Iterator[str]:
    return _csv(_HISTORY_COLUMNS.values(), ([row[key] for key in _HISTORY_COLUMNS] for row in rows), lang)


def history_json(rows: Iterable[dict[str, Any]]) -> Iterator[str]:
    yield f'{{"application": "Musicotekor", "version": {json.dumps(__version__)}, "history": ['
    for index, row in enumerate(rows):
        yield ("," if index else "") + "\n" + json.dumps(row, ensure_ascii=False)
    yield "\n]}\n"


def stats_json(stats: dict[str, Any]) -> Iterator[str]:
    yield json.dumps({"application": "Musicotekor", "version": __version__, **stats}, ensure_ascii=False, indent=2) + "\n"


def stats_csv(stats: dict[str, Any], lang: str = "fr") -> Iterator[str]:
    general, heard = stats["general"], stats["listening"]
    word = lambda french: _word(french, lang)  # noqa: E731 - the words of this table
    rows: list[tuple[Any, ...]] = [
        (word("Résumé"), word("Écoutes comptées"), "", general["significant_sessions"], general["total_listened_seconds"], heard["distinct_tracks"]),
        (word("Résumé"), word("Nouvelles découvertes"), "", "", "", heard["new_tracks"]),
        (word("Résumé"), word("Morceaux réécoutés"), "", "", "", heard["replayed_tracks"]),
        (word("Résumé"), word("Bibliothèque"), "", "", "", general["total_tracks"]),
    ]
    for label, key, name in (
        ("Artistes", "top_artists", "name"), ("Albums", "top_albums", "title"), ("Titres", "top_tracks", "title"),
        ("Genres", "top_genres", "name"), ("Décennies", "top_decades", "decade"), ("Activité", "activity", None),
    ):
        items = heard[key]["items"] if name is None else heard[key]
        rows += [(word(label), i[name or "bucket"], i.get("artist"), i["plays"], i["listened_seconds"], "") for i in items]
    rows += [(word("Notes"), word("{rating} sur 5").format(rating=r["rating"]), "", "", "", r["track_count"]) for r in stats["personal"]["ratings"]]
    rows += [(word("Tags personnels"), t["name"], "", "", "", t["track_count"]) for t in stats["personal"]["top_tags"]]
    return _csv(_STATS_COLUMNS, rows, lang)

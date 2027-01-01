"""Full-text index of the library (SQLite FTS5).

``tracks_fts`` lives in the same database as the tracks and is kept up to date by triggers, inside
the same transaction: it cannot drift from the library, whatever code writes to it. ``ensure()``
runs at every start: it creates the index, rebuilds it when it does not match the library, and
removes the triggers when this SQLite has no FTS5 (they would make every write fail). Searches
then fall back on LIKE.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from sqlalchemy import column, table
from sqlalchemy.engine import Connection, Engine

from ..utils.logger import get_logger

if TYPE_CHECKING:
    from ..database.database import DatabaseManager

logger = get_logger("core.search_index")

COLUMNS = ("title", "artist", "album_artist", "album", "genre", "filename")
# Column weights: a word in the title matters more than the same word in the file name.
RANK = "bm25(10.0, 8.0, 4.0, 5.0, 2.0, 1.0)"
FTS = table("tracks_fts", column("rowid"), column("rank"), column("tracks_fts"))

_ROW = """
    SELECT t.id, t.title, a.name, aa.name, al.title, g.name, t.filename
    FROM tracks t
    LEFT JOIN artists a ON a.id = t.artist_id
    LEFT JOIN artists aa ON aa.id = t.album_artist_id
    LEFT JOIN albums al ON al.id = t.album_id
    LEFT JOIN genres g ON g.id = t.genre_id
"""
_INSERT = f"INSERT INTO tracks_fts(rowid, {', '.join(COLUMNS)}) {_ROW}"
_WATCHED = ("title", "filename", "artist_id", "album_artist_id", "album_id", "genre_id")
_CHANGED = " OR ".join(f"old.{c} IS NOT new.{c}" for c in _WATCHED)


def _rename_trigger(name: str, source: str, watched: str, condition: str) -> str:
    return f"""
        CREATE TRIGGER {name} AFTER UPDATE OF {watched} ON {source} WHEN old.{watched} IS NOT new.{watched}
        BEGIN
            DELETE FROM tracks_fts WHERE rowid IN (SELECT t.id FROM tracks t WHERE {condition});
            {_INSERT} WHERE {condition};
        END
    """


TRIGGERS = {
    "tracks_fts_insert": f"CREATE TRIGGER tracks_fts_insert AFTER INSERT ON tracks BEGIN {_INSERT} WHERE t.id = new.id; END",
    "tracks_fts_delete": "CREATE TRIGGER tracks_fts_delete AFTER DELETE ON tracks BEGIN DELETE FROM tracks_fts WHERE rowid = old.id; END",
    "tracks_fts_update": f"""
        CREATE TRIGGER tracks_fts_update AFTER UPDATE OF {', '.join(_WATCHED)} ON tracks WHEN {_CHANGED}
        BEGIN
            DELETE FROM tracks_fts WHERE rowid = old.id;
            {_INSERT} WHERE t.id = new.id;
        END
    """,
    "tracks_fts_artist": _rename_trigger(
        "tracks_fts_artist", "artists", "name", "t.artist_id = new.id OR t.album_artist_id = new.id"
    ),
    "tracks_fts_album": _rename_trigger("tracks_fts_album", "albums", "title", "t.album_id = new.id"),
    "tracks_fts_genre": _rename_trigger("tracks_fts_genre", "genres", "name", "t.genre_id = new.id"),
}


def supported(conn: Connection) -> bool:
    return conn.exec_driver_sql("SELECT 1 FROM pragma_module_list WHERE name = 'fts5'").first() is not None


def _existing(conn: Connection) -> set[str]:
    return {r[0] for r in conn.exec_driver_sql("SELECT name FROM sqlite_master WHERE name LIKE 'tracks_fts%'")}


def _drop_triggers(conn: Connection) -> None:
    for name in TRIGGERS:
        conn.exec_driver_sql(f"DROP TRIGGER IF EXISTS {name}")


def create_and_fill(conn: Connection) -> int:
    """Create the index from scratch (caller owns the transaction). Returns the number of tracks."""
    _drop_triggers(conn)
    conn.exec_driver_sql("DROP TABLE IF EXISTS tracks_fts")
    conn.exec_driver_sql(
        f"CREATE VIRTUAL TABLE tracks_fts USING fts5({', '.join(COLUMNS)}, "
        "tokenize = 'unicode61 remove_diacritics 2', prefix = '2 3')"
    )
    conn.exec_driver_sql("INSERT INTO tracks_fts(tracks_fts, rank) VALUES ('rank', ?)", (RANK,))
    count = conn.exec_driver_sql(_INSERT).rowcount
    for sql in TRIGGERS.values():
        conn.exec_driver_sql(sql)
    return count


def _matches_library(conn: Connection) -> bool:
    """Same triggers, same tracks. Row ids are compared, not the text: this runs at each start."""
    if not {"tracks_fts", *TRIGGERS} <= _existing(conn):
        return False
    # tracks_fts_docsize has one plain row per indexed track, far cheaper to read than the index.
    return conn.exec_driver_sql(
        "SELECT (SELECT count(*) FROM tracks) = (SELECT count(*) FROM tracks_fts_docsize) "
        "AND NOT EXISTS (SELECT 1 FROM tracks WHERE id NOT IN (SELECT id FROM tracks_fts_docsize))"
    ).scalar() == 1


def ensure(engine: Engine) -> bool:
    """Make the index usable, rebuilding it if needed. Returns False when searches must use LIKE."""
    try:
        with engine.begin() as conn:
            conn.exec_driver_sql("BEGIN IMMEDIATE")
            if not supported(conn):
                _drop_triggers(conn)
                logger.warning("SQLite sans FTS5 : recherche simple, sans index plein texte.")
                return False
            if not _matches_library(conn):
                logger.info("Index de recherche construit : %d morceaux.", create_and_fill(conn))
            return True
    except Exception as exc:  # searching must stay possible, and the application must start
        logger.error("Index de recherche inutilisable (%s) : recherche simple.", exc)
        return False


def rebuild(db: DatabaseManager) -> int:
    """Rebuild on request. Library tables are only read."""
    with db.session(write=True) as session:
        conn = session.connection()
        if not supported(conn):
            raise RuntimeError("Cette version de SQLite ne comprend pas FTS5.")
        count = create_and_fill(conn)
    db.fts_ready = True
    return count


FIELDS = {
    "titre": "title", "title": "title",
    "artiste": "artist album_artist", "artist": "artist album_artist",
    "album": "album",
    "genre": "genre",
    "fichier": "filename", "file": "filename",
}
_TERM = re.compile(r'(?:(?P<field>[a-z]+):)?(?:"(?P<phrase>[^"]*)"|(?P<word>\S+))', re.IGNORECASE)


def build_match(query: str, *, only: str | None = None) -> str | None:
    """Translate what the user typed into an FTS5 expression; None if there is nothing to search.

    Every term must be present (in any column); a word matches the beginning of words. Accepts
    ``"exact phrase"`` and ``artiste:``, ``titre:``, ``album:``, ``genre:``, ``fichier:``. The text is
    always quoted: no FTS5 operator typed by the user is interpreted.
    """
    parts: list[str] = []
    for match in _TERM.finditer(query):
        columns = FIELDS.get((match["field"] or "").lower())
        phrase = match["phrase"]
        text = phrase if phrase is not None else match["word"]
        if match["field"] and columns is None:
            text = f"{match['field']} {text}"  # "Live:1990" is ordinary text
        text = text.replace('"', " ").replace("\x00", " ").strip()
        if not any(ch.isalnum() for ch in text):
            continue
        term = f'"{text}"' + ("" if phrase is not None else "*")
        columns = only or columns
        parts.append(f"{{{columns}}} : {term}" if columns else term)
    return " AND ".join(parts[:20]) or None

"""Phase 2D: full-text search, migration 007 on a real 1.0.2 database, load behaviour, watcher batches."""

from __future__ import annotations

import sqlite3
import threading
import time
from pathlib import Path
from typing import Any, Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from backend.core import search_index
from backend.core.library_manager import LibraryManager
from backend.core.search_index import build_match
from backend.database.backup import backup_sqlite_file
from backend.database.database import DatabaseManager
from backend.database.migrations import migrator
from backend.database.models import Album, Artist, Genre, ScanLocation, Track
from backend.main import create_app
from backend.utils.config import ConfigManager
from tests.conftest import generate_audio_file

DUMP_1_0_2 = Path(__file__).parent / "data" / "library_1_0_2.sql"


@pytest.fixture
def lib(tmp_path: Path) -> Iterator[LibraryManager]:
    db = DatabaseManager(tmp_path / "lib.db")
    db.initialize()
    with db.session(write=True) as s:
        s.add(ScanLocation(id=1, path=str(tmp_path / "m")))
        s.add_all([Artist(id=1, name="Étienne Dupré", normalized_name="étienne dupré"),
                   Artist(id=2, name="David Bowie", normalized_name="david bowie"),
                   Genre(id=1, name="Électro", normalized_name="électro")])
        s.flush()
        s.add(Album(id=1, title="Nuits d'été", normalized_title="nuits d'été", artist_id=1))
        s.flush()
        for i, title, artist in ((1, "Le soleil", 1), (2, "Soleil noir", 2), (3, "Cœur de pierre", 1),
                                 (4, "Été indien", 2), (5, "Heroes (Live)", 2)):
            s.add(Track(id=i, location_id=1, file_path=f"/m/{i}.mp3", filename=f"{i:02d}_piste.mp3", file_format="mp3",
                        title=title, artist_id=artist, album_id=1 if artist == 1 else None, genre_id=1, year=1990 + i))
    manager = LibraryManager(config=ConfigManager(tmp_path / "config.json"), db=db)
    yield manager
    db.dispose()


def found(lib: LibraryManager, search: str, **query: Any) -> list[int]:
    return [t["id"] for t in lib.get_tracks(search=search, **query)["items"]]


def test_search_words_accents_case_fields_and_filters(lib: LibraryManager) -> None:
    assert lib.db.fts_ready
    assert found(lib, "soleil") == [1, 2]
    assert found(lib, "SOLEIL dupre") == [1]  # several fields, case and accents ignored
    assert found(lib, "sol dup") == [1]  # beginnings of words
    assert found(lib, "ete") == [3, 1, 4]  # album and title
    assert found(lib, "titre:ete") == [4]
    assert found(lib, "artiste:bowie soleil") == [2]
    assert found(lib, "genre:electro", year_min=1994) == [5, 4]
    assert found(lib, '"de pierre"') == [3]
    assert found(lib, '"pierre de"') == []
    assert found(lib, "fichier:03") == [3]
    assert found(lib, "oleil") == [1, 2]  # inside a word: fallback
    assert lib.get_track_ids(search="soleil", sort_by="title", sort_dir="desc") == [2, 1]
    assert found(lib, "soleil", limit=1, offset=1) == [2]


def test_relevance_prefers_the_title(lib: LibraryManager) -> None:
    with lib.db.session(write=True) as s:
        s.add(Album(id=9, title="Heroes", normalized_title="heroes", artist_id=2))
        s.flush()
        s.get(Track, 4).album_id = 9
    assert found(lib, "heroes", sort_by="relevance") == [5, 4]
    assert found(lib, "zzz", sort_by="relevance") == []


@pytest.mark.parametrize("query", ['"', "'", '""', "*", "AND", "NOT soleil OR", "title:", "a:b:c", "(((", "%", "_", "\\",
                                   "NEAR(a b)", "{title} : x", "\x00", "-", "é" * 300, "' OR 1=1 --", "tracks_fts"])
def test_hostile_queries_are_plain_text(lib: LibraryManager, query: str) -> None:
    for sort in ("title", "relevance"):
        lib.get_tracks(search=query, sort_by=sort)
        lib.get_artists(search=query)
        lib.get_albums(search=query)


def test_build_match_quotes_everything() -> None:
    assert build_match('a" OR b') == '"a"* AND "OR"* AND "b"*'
    assert build_match("artiste:x") == '{artist album_artist} : "x"*'
    assert build_match("?!") is None


def assert_index_exact(lib: LibraryManager) -> None:
    """The index holds exactly what a fresh one would, and passes SQLite's own check."""
    with lib.db.session(write=True) as s:
        conn = s.connection()
        conn.exec_driver_sql("INSERT INTO tracks_fts(tracks_fts) VALUES ('integrity-check')")
        cols = ", ".join(search_index.COLUMNS)
        stored = conn.exec_driver_sql(f"SELECT rowid, {cols} FROM tracks_fts ORDER BY rowid").all()
        assert stored == conn.exec_driver_sql(search_index._ROW + " ORDER BY t.id").all()


def test_index_follows_every_change(lib: LibraryManager) -> None:
    with lib.db.session(write=True) as s:
        s.get(Track, 1).title = "Lune rousse"
        s.get(Artist, 2).name = "Ziggy"
        s.get(Album, 1).title = "Hivers"
        s.get(Genre, 1).name = "Rock"
        s.delete(s.get(Track, 3))
    assert found(lib, "lune") == [1] and found(lib, "ziggy") == [5, 2, 4]
    assert found(lib, "bowie") == [] and found(lib, "pierre") == [] and found(lib, "hivers") == [1]
    assert len(found(lib, "rock")) == 4
    with lib.db.session(write=True) as s:
        s.delete(s.get(Artist, 2))  # ON DELETE SET NULL
    assert found(lib, "ziggy") == []
    assert_index_exact(lib)
    with pytest.raises(RuntimeError), lib.db.session(write=True) as s:
        s.get(Track, 1).title = "Annulé"
        s.flush()
        raise RuntimeError
    assert found(lib, "annulé") == []  # rolled back together
    assert_index_exact(lib)


def test_damaged_index_is_rebuilt_at_start_and_on_request(lib: LibraryManager) -> None:
    with lib.db.session(write=True) as s:
        s.execute(text("DELETE FROM tracks_fts WHERE rowid = 2"))
    assert found(lib, "soleil") == [1]
    lib.db.initialize()
    assert found(lib, "soleil") == [1, 2]
    with lib.db.session(write=True) as s:
        s.execute(text("DROP TRIGGER tracks_fts_update"))
    lib.db.initialize()
    assert lib.rebuild_search_index() == {"indexed": 5}
    assert_index_exact(lib)


def test_without_fts5_the_library_still_works(lib: LibraryManager, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(search_index, "supported", lambda conn: False)
    lib.db.initialize()
    assert lib.db.fts_ready is False
    with lib.db.session(write=True) as s:
        s.get(Track, 1).title = "Sans index"  # no trigger left to fail
    assert found(lib, "sans index", sort_by="relevance") == [1]
    with pytest.raises(RuntimeError, match="FTS5"):
        lib.rebuild_search_index()
    monkeypatch.undo()
    lib.db.initialize()  # back on a complete SQLite
    assert lib.db.fts_ready and found(lib, "index sans") == [1]


# --- migrations -------------------------------------------------------------


def dump(path: Path) -> dict[str, tuple[list[str], list[tuple]]]:
    conn = sqlite3.connect(path)
    names = [r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'tracks_fts%' AND name NOT LIKE 'sqlite_%'")]
    out = {}
    for name in names:
        cur = conn.execute(f"SELECT * FROM {name} ORDER BY 1")
        out[name] = ([c[0] for c in cur.description], cur.fetchall())
    conn.close()
    return out


@pytest.fixture
def old_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("MUSICOTHEQUE_BACKUPS_DIR", str(tmp_path / "backups"))
    path = tmp_path / "library.db"
    conn = sqlite3.connect(path)
    conn.executescript(DUMP_1_0_2.read_text(encoding="utf-8"))
    conn.close()
    return path


def test_upgrade_from_1_0_2_keeps_every_row_of_every_table(old_db: Path, tmp_path: Path) -> None:
    before = dump(old_db)
    assert all(rows for _, rows in before.values()), "the reference database must fill every table"
    db = DatabaseManager(old_db)
    assert [m["version"] for m in db.initialize()] == [6, 7, 8]
    after = dump(old_db)
    for name, content in before.items():
        if name != "schema_migrations":
            assert after[name] == content, name
    assert list(tmp_path.glob("backups/*pre-migration*")), "a backup is made before migrating"
    lib = LibraryManager(config=ConfigManager(tmp_path / "config.json"), db=db)
    assert found(lib, "etoile noemie") == [2] and found(lib, "ete") == [1, 3, 2]
    assert db.initialize() == []
    db.dispose()


def test_restoring_a_1_0_2_backup_in_the_running_application(
    old_db: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    backups = tmp_path / "backups"
    backups.mkdir(exist_ok=True)
    before = dump(old_db)
    backup = backup_sqlite_file(old_db, label="manual", backups_dir=backups)
    app = create_app(config_path=tmp_path / "config.json", db_path=tmp_path / "current.db", preferred_engine="null",
                     start_watcher=False)
    with TestClient(app) as client:
        assert client.get("/api/library/tracks").json()["total"] == 0
        answer = client.post("/api/settings/backups/restore", json={"filename": backup["filename"], "confirm_restore": True})
        assert answer.status_code == 200, answer.text
        assert client.get("/api/library/tracks", params={"search": "etoile noemie"}).json()["total"] == 1
    after = dump(tmp_path / "current.db")
    for table in ("playlists", "playlist_tracks", "listening_history", "tracks", "culture_artists"):
        assert after[table] == before[table], table


def test_failed_migration_leaves_the_old_database_intact(old_db: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    before = dump(old_db)

    def explode(_conn: Any) -> int:
        raise sqlite3.OperationalError("disque plein")

    monkeypatch.setattr(search_index, "create_and_fill", explode)
    db = DatabaseManager(old_db)
    with pytest.raises(migrator.MigrationError, match="007"):
        db.initialize()
    after = dump(old_db)
    assert {k: v for k, v in after.items() if k in before and k != "schema_migrations"} == {
        k: v for k, v in before.items() if k != "schema_migrations"}
    assert 7 not in {row[0] for row in after["schema_migrations"][1]}
    monkeypatch.undo()
    monkeypatch.setenv("MUSICOTHEQUE_BACKUPS_DIR", str(old_db.parent / "backups"))
    assert [m["version"] for m in DatabaseManager(old_db).initialize()] == [7, 8]


def test_new_and_upgraded_databases_have_the_same_schema(old_db: Path, tmp_path: Path) -> None:
    DatabaseManager(old_db).initialize()
    fresh = tmp_path / "fresh.db"
    DatabaseManager(fresh).initialize()

    def schema(path: Path) -> dict[str, Any]:
        conn = sqlite3.connect(path)
        names = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")]
        return {
            "columns": {n: {c[1] for c in conn.execute(f"PRAGMA table_info({n})")} for n in names},
            "others": {r[0] for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type != 'table' AND name NOT LIKE 'sqlite_%'")},
        }

    assert schema(old_db) == schema(fresh)


# --- load -------------------------------------------------------------------


def test_fifty_thousand_tracks_through_the_api(tmp_path: Path) -> None:
    db = DatabaseManager(tmp_path / "big.db")
    db.initialize()
    with db.session(write=True) as s:
        s.add(ScanLocation(id=1, path="/synthetique"))
        s.flush()
        s.execute(text(
            "WITH RECURSIVE n(i) AS (SELECT 1 UNION ALL SELECT i + 1 FROM n WHERE i < 50000) "
            "INSERT INTO tracks (id, location_id, file_path, filename, file_format, file_size, file_mtime, title, "
            "availability, is_favorite, play_count, indexed_at, updated_at) "
            "SELECT i, 1, '/synthetique/' || i, i || '.mp3', 'mp3', 1, 0, printf('Morceau %05d', i), 'present', 0, 0, "
            "'2026-01-01', '2026-01-01' FROM n"))
    app = create_app(config_path=tmp_path / "config.json", db_path=tmp_path / "big.db", preferred_engine="null",
                     start_watcher=False)
    with TestClient(app) as client:
        ids = client.get("/api/library/track-ids").json()["ids"]
        assert ids == list(range(1, 50001))
        page = client.get("/api/library/tracks", params={"offset": 49990, "limit": 100}).json()
        assert page["total"] == 50000 and [t["id"] for t in page["items"]] == ids[49990:]
        assert client.get("/api/library/tracks", params={"search": "49999"}).json()["total"] == 1
        # The whole library can be played: only the surroundings of the current track are detailed.
        assert client.put("/api/player/queue", json={"track_ids": ids, "start_index": 29999}).status_code == 200
        assert client.get("/api/player/status").json()["queue_length"] == 50000
        queue = client.get("/api/player/queue").json()
        assert len(queue["items"]) == 50000 and len(queue["tracks"]) == 500
        assert all(queue["items"][i] == t["id"] for i, t in zip(queue["track_indexes"], queue["tracks"]))
        assert 29999 in queue["track_indexes"]
        playlist = client.post("/api/playlists", json={"name": "Grande"}).json()["id"]
        added = client.post(f"/api/playlists/{playlist}/tracks", json={"track_ids": ids[:5000]}).json()
        assert added["added"] == 5000
        refused = client.post(f"/api/playlists/{playlist}/tracks", json={"track_ids": [1, 999999]})
        assert refused.status_code == 404
        assert len(client.get(f"/api/playlists/{playlist}").json()["tracks"]) == 5000
        assert client.post("/api/library/search-index/rebuild").json() == {"indexed": 50000}
        assert client.get("/api/library/track-ids", params={"sort_dir": "x"}).status_code == 422


def test_watcher_handles_a_batch_of_files_together(tmp_path: Path) -> None:
    music = tmp_path / "music"
    model = generate_audio_file(tmp_path / "model.mp3", duration=0.3)
    music.mkdir()
    lib = LibraryManager(config=ConfigManager(tmp_path / "config.json"), db=DatabaseManager(tmp_path / "w.db"))
    lib.db.initialize()
    lib.add_location(str(music))
    lib.startup(start_watcher=True)
    stop = threading.Event()
    try:
        time.sleep(0.5)
        # One file is still being written while the others are complete.
        growing = music / "growing.mp3"

        def write_slowly() -> None:
            data = model.read_bytes()
            with growing.open("wb") as out:
                for i in range(0, len(data), max(1, len(data) // 12)):
                    out.write(data[i : i + max(1, len(data) // 12)])
                    out.flush()
                    stop.wait(0.25)

        writer = threading.Thread(target=write_slowly)
        writer.start()
        start = time.monotonic()
        for i in range(60):
            (music / f"{i:02d}.mp3").write_bytes(model.read_bytes())
        while lib.get_tracks(limit=1)["total"] < 60 and time.monotonic() - start < 20:
            time.sleep(0.1)
        # One file at a time, 60 files would need at least 60 x 0.8 s.
        assert time.monotonic() - start < 15
        writer.join()
        while lib.get_tracks(limit=1)["total"] < 61 and time.monotonic() - start < 30:
            time.sleep(0.1)
        track = next(t for t in lib.get_tracks(limit=100)["items"] if t["filename"] == "growing.mp3")
        assert track["file_size"] == model.stat().st_size and track["metadata_error"] is None
    finally:
        stop.set()
        lib.shutdown()

"""Tests for SQLite schema, migrations, incremental indexing, full rebuild, and duplicate detection."""

from __future__ import annotations

import shutil
import time
from pathlib import Path
from typing import Any

from sqlalchemy import inspect

from backend.core.library_manager import LibraryManager
from backend.database.migrations.migrator import get_applied_versions, run_migrations
from backend.database.models import FileAvailability
from tests.conftest import generate_audio_file


def test_sqlite_tables_and_idempotent_migrations(isolated_env: dict[str, Any]) -> None:
    db = isolated_env["db"]
    inspector = inspect(db.engine)
    tables = set(inspector.get_table_names())
    expected = {
        "tracks",
        "artists",
        "albums",
        "genres",
        "scan_locations",
        "playlists",
        "playlist_tracks",
        "scan_history",
        "application_settings",
        "schema_migrations",
    }
    assert expected.issubset(tables)
    assert 1 in get_applied_versions(db.engine)

    # Re-running migrations is a safe no-op.
    assert run_migrations(db.engine) == []


def test_initial_incremental_full_rebuild_and_missing(isolated_env: dict[str, Any]) -> None:
    config = isolated_env["config"]
    db = isolated_env["db"]
    music_dir: Path = isolated_env["music_dir"]

    t1 = generate_audio_file(music_dir / "a.mp3", title="Alpha", artist="Artist A", album="Alb 1")
    t2 = generate_audio_file(music_dir / "b.flac", title="Beta", artist="Artist B", album="Alb 2")

    manager = LibraryManager(config, db)
    loc = manager.add_location(str(music_dir), start_watch=False)

    # 1. Initial scan
    res1 = manager.start_scan(location_ids=[loc["id"]], blocking=True)
    assert res1["status"]["added"] == 2
    assert res1["status"]["unchanged"] == 0
    assert res1["status"]["missing"] == 0

    # 2. Second scan with no changes -> both skipped (unchanged)
    res2 = manager.start_scan(location_ids=[loc["id"]], blocking=True)
    assert res2["status"]["added"] == 0
    assert res2["status"]["updated"] == 0
    assert res2["status"]["unchanged"] == 2

    # 3. Modify t1, add t3, remove t2 -> incremental detection
    time.sleep(0.05)
    generate_audio_file(t1, duration=1.0, title="Alpha Updated", artist="Artist A", album="Alb 1")
    generate_audio_file(music_dir / "c.ogg", title="Gamma", artist="Artist A", album="Alb 1")
    t2.unlink()

    res3 = manager.start_scan(location_ids=[loc["id"]], blocking=True)
    assert res3["status"]["added"] == 1
    assert res3["status"]["updated"] == 1
    assert res3["status"]["unchanged"] == 0
    assert res3["status"]["missing"] == 1

    missing_tracks = manager.get_tracks(availability=FileAvailability.MISSING.value)
    assert missing_tracks["total"] == 1
    assert missing_tracks["items"][0]["filename"] == "b.flac"

    updated_track = manager.get_tracks(search="Alpha Updated")
    assert updated_track["total"] == 1

    # 4. Full rebuild re-reads existing present tracks even when unchanged.
    res4 = manager.start_scan(location_ids=[loc["id"]], full_rebuild=True, blocking=True)
    assert res4["status"]["updated"] == 2
    assert res4["status"]["unchanged"] == 0

    history = manager.get_scan_history()
    assert len(history) == 4
    assert history[0]["scan_type"] == "full_rebuild"


def test_duplicate_detection_metadata_and_exact(isolated_env: dict[str, Any]) -> None:
    config = isolated_env["config"]
    db = isolated_env["db"]
    music_dir: Path = isolated_env["music_dir"]

    original = generate_audio_file(
        music_dir / "orig.mp3",
        duration=0.6,
        title="Echo",
        artist="Same Artist",
        album="Same Album",
    )
    copy_path = music_dir / "copy.mp3"
    shutil.copy2(original, copy_path)
    generate_audio_file(music_dir / "unique.mp3", duration=0.9, title="Unique", artist="Other")

    manager = LibraryManager(config, db)
    loc = manager.add_location(str(music_dir), start_watch=False)
    manager.start_scan(location_ids=[loc["id"]], blocking=True)

    meta_dups = manager.duplicates.find_by_metadata()
    assert len(meta_dups) == 1
    assert meta_dups[0]["count"] == 2

    exact_dups = manager.duplicates.find_exact_duplicates()
    assert len(exact_dups) == 1
    assert exact_dups[0]["count"] == 2

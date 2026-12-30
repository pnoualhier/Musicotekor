"""Tests for Musicotekor Core consolidation (backup/restore, migration 005, relink, cover cache, duplicates, queue restore)."""

from __future__ import annotations

import os
import struct
import wave
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.core.cover_cache import CoverCache
from backend.core.library_manager import LibraryManager
from backend.database.backup import (
    backup_sqlite_file,
    list_backups,
    restore_backup_file,
    verify_sqlite_file,
)
from backend.database.database import DatabaseManager
from backend.main import create_app
from backend.player.audio_player import AudioPlayer
from backend.player.engine_factory import NullAudioEngine
from backend.utils.config import ConfigManager
from backend.utils.security import SecurityValidationError


def _write_wav(path: Path, *, duration_s: float = 0.5, sample_rate: int = 8000) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    frames = int(duration_s * sample_rate)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(struct.pack("<" + "h" * frames, *([0] * frames)))
    return path


def test_backup_verify_list_restore_and_traversal_guard(tmp_path: Path):
    db_path = tmp_path / "data" / "musicotheque.db"
    backups_dir = tmp_path / "data" / "backups"
    db = DatabaseManager(db_path=db_path)
    db.initialize()

    ok, detail = verify_sqlite_file(db_path)
    assert ok is True, detail

    bkp = backup_sqlite_file(db_path, label="test", backups_dir=backups_dir)
    assert bkp is not None
    assert bkp["integrity"] == "ok"

    listed = list_backups(db_path, backups_dir=backups_dir)
    assert len(listed) == 1
    assert listed[0]["filename"] == bkp["filename"]

    # Reject path traversal and absolute paths strictly.
    with pytest.raises(SecurityValidationError):
        restore_backup_file(db_path, "../musicotheque.db", backups_dir=backups_dir)
    with pytest.raises(SecurityValidationError):
        restore_backup_file(db_path, "/etc/passwd", backups_dir=backups_dir)

    db.dispose()
    restored = restore_backup_file(db_path, bkp["filename"], backups_dir=backups_dir)
    assert restored["restored_from"] == bkp["filename"]
    assert restored["safety_backup"] is not None
    assert restored["integrity"] == "ok"


def test_scanner_skipped_duration_relink_and_relations(tmp_path: Path):
    disk_a = tmp_path / "disk_a"
    disk_b = tmp_path / "disk_b"
    wav_a = _write_wav(disk_a / "Été 1978" / "Chanson_d_été.wav", duration_s=1.0)
    # Non-audio file must be counted as skipped.
    (disk_a / "notes.txt").write_text("bonjour", encoding="utf-8")

    cfg = ConfigManager(config_path=tmp_path / "config.json")
    db = DatabaseManager(db_path=tmp_path / "musicotheque.db")
    mgr = LibraryManager(config=cfg, db=db)
    mgr.startup(start_watcher=False)

    loc = mgr.add_location(str(disk_a), label="Disque A", persist_config=False, start_watch=False)
    res = mgr.start_scan(location_ids=[loc["id"]], blocking=True)
    assert res["started"] is True
    assert res["status"]["discovered"] == 1
    assert res["status"]["skipped"] >= 1
    assert res["status"]["duration_seconds"] >= 0.0

    tracks = mgr.get_tracks()["items"]
    assert len(tracks) == 1
    track_id = tracks[0]["id"]
    assert tracks[0]["relative_path"] == os.path.join("Été 1978", "Chanson_d_été.wav")

    # Mark favorite before relinking.
    mgr.set_track_favorite(track_id, True)

    # Simulate drive remounted at disk_b with identical relative layout.
    wav_b = _write_wav(disk_b / "Été 1978" / "Chanson_d_été.wav", duration_s=1.0)
    relinked = mgr.relink_location(loc["id"], str(disk_b))
    assert relinked is not None
    assert relinked["tracks_remapped"] == 1
    assert relinked["tracks_present_after_relink"] == 1

    after = mgr.get_track(track_id)
    assert after is not None
    assert after["id"] == track_id
    assert after["file_path"] == os.path.realpath(str(wav_b))
    assert after["is_favorite"] is True
    assert after["availability"] == "present"
    assert wav_a.is_file()  # Original file untouched.

    mgr.shutdown()


def test_cover_cache_folder_priority_and_purge(tmp_path: Path):
    music_dir = tmp_path / "album"
    track_file = _write_wav(music_dir / "01.wav")
    cover_file = music_dir / "cover.jpg"
    fake_jpg = b"\xff\xd8\xff\xe0" + b"0" * 64
    cover_file.write_bytes(fake_jpg)

    cache = CoverCache(cache_dir=tmp_path / "cache" / "covers")
    resolved = cache.resolve_and_cache(
        42,
        [str(track_file)],
        is_authorized=lambda _p: True,
    )
    assert resolved is not None
    data, mime, source = resolved
    assert data == fake_jpg
    assert mime == "image/jpeg"
    assert source == "folder"

    stats = cache.get_stats()
    assert stats["items"] == 1

    # Purge unused removes album 42 if not in valid set.
    purged = cache.purge(valid_album_ids={999})
    assert purged["removed_files"] >= 1
    assert cache.get_stats()["items"] == 0


def test_duplicates_size_and_probable_modes(tmp_path: Path):
    music_dir = tmp_path / "dups"
    _write_wav(music_dir / "La_Boheme.wav", duration_s=1.0)
    _write_wav(music_dir / "La Bohème.wav", duration_s=1.0)

    cfg = ConfigManager(config_path=tmp_path / "config.json")
    db = DatabaseManager(db_path=tmp_path / "musicotheque.db")
    mgr = LibraryManager(config=cfg, db=db)
    mgr.startup(start_watcher=False)
    loc = mgr.add_location(str(music_dir), persist_config=False, start_watch=False)
    mgr.start_scan(location_ids=[loc["id"]], blocking=True)

    by_size = mgr.duplicates.find_by_size()
    assert len(by_size) == 1
    assert by_size[0]["count"] == 2

    exact = mgr.duplicates.find_exact_duplicates()
    assert len(exact) == 1
    assert exact[0]["count"] == 2

    mgr.shutdown()


def test_queue_restore_warns_on_missing_and_mute_toggle(tmp_path: Path):
    valid_file = _write_wav(tmp_path / "ok.wav")
    tracks = {
        1: {"id": 1, "title": "OK", "file_path": str(valid_file), "duration_seconds": 1.0},
        2: {"id": 2, "title": "Absent", "file_path": str(tmp_path / "missing.wav"), "duration_seconds": 1.0},
    }
    player = AudioPlayer(
        engine=NullAudioEngine(),
        track_resolver=tracks.get,
        path_authorizer=lambda _p: True,
        initial_volume=65,
    )
    try:
        # Mute & unmute restores previous volume.
        muted = player.set_muted(True)
        assert muted["muted"] is True
        assert muted["volume"] == 0
        unmuted = player.set_muted(False)
        assert unmuted["muted"] is False
        assert unmuted["volume"] == 65

        # Restore queue where current track is missing -> explicit warning, no crash.
        res = player.restore_queue_state(
            {
                "items": [1, 2],
                "current_index": 1,
                "current_track_id": 2,
                "shuffle": True,
                "repeat_mode": "all",
            }
        )
        assert res["restored"] is True
        assert res["missing_count"] == 1
        assert res["warning"] is not None
        status = player.get_status()
        assert status["shuffle"] is True
        assert status["repeat_mode"] == "all"
        assert status["restore_warning"] is not None
    finally:
        player.close()


def test_api_guards_unconfirmed_tag_write_and_restore(tmp_path: Path):
    music_dir = tmp_path / "music"
    _write_wav(music_dir / "track.wav")
    app = create_app(
        config_path=tmp_path / "config.json",
        db_path=tmp_path / "musicotheque.db",
        preferred_engine="null",
        start_watcher=False,
    )
    with TestClient(app) as client:
        loc = client.post("/api/locations", json={"path": str(music_dir), "watch_enabled": False})
        assert loc.status_code == 201
        app.state.services.library.start_scan(blocking=True)

        tracks_res = client.get(
            "/api/library/tracks",
            params={"duration_min": 0.1, "duration_max": 10.0, "has_cover": False},
        )
        assert tracks_res.status_code == 200
        items = tracks_res.json()["items"]
        assert len(items) == 1
        tid = items[0]["id"]

        # Tag write without explicit confirmation MUST fail with 400.
        denied = client.patch(
            f"/api/library/tracks/{tid}/metadata",
            json={"title": "Nouveau", "confirm_write": False},
        )
        assert denied.status_code == 400

        # Backup restore without explicit confirmation MUST fail with 400.
        bkp = client.post("/api/settings/backups", json={"label": "api"})
        assert bkp.status_code == 201
        filename = bkp.json()["filename"]
        denied_restore = client.post(
            "/api/settings/backups/restore",
            json={"filename": filename, "confirm_restore": False},
        )
        assert denied_restore.status_code == 400

        # Cover cache stats & purge endpoints respond cleanly.
        assert client.get("/api/library/covers/cache").status_code == 200
        assert client.post("/api/library/covers/cache/purge", json={"remove_all": False}).status_code == 200

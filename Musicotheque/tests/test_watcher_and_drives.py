"""Tests for Watchdog events, file renames, deletions, and external drive disconnect/reconnect."""

from __future__ import annotations

import shutil
import time
from pathlib import Path
from typing import Any

from backend.core.library_manager import LibraryManager
from backend.core.watcher import wait_for_file_stable
from backend.database.models import FileAvailability
from tests.conftest import generate_audio_file


def _wait_until(predicate, timeout: float = 6.0, interval: float = 0.1) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(interval)
    return False


def test_wait_for_file_stable(tmp_path: Path) -> None:
    target = tmp_path / "stable.bin"
    target.write_bytes(b"hello audio data")
    assert wait_for_file_stable(str(target), interval_seconds=0.05, required_checks=2, timeout_seconds=2.0)


def test_watcher_create_modify_move_and_delete(isolated_env: dict[str, Any]) -> None:
    config = isolated_env["config"]
    db = isolated_env["db"]
    music_dir: Path = isolated_env["music_dir"]

    manager = LibraryManager(config, db)
    manager.startup(start_watcher=True)
    try:
        loc = manager.add_location(str(music_dir), watch_enabled=True, start_watch=True)
        assert manager.watcher.get_status()["running"] is True

        # 1. Create file -> auto indexed
        created = generate_audio_file(music_dir / "new_song.mp3", title="Live Created", artist="Watcher")
        assert _wait_until(lambda: manager.get_tracks(search="Live Created")["total"] == 1)

        # 2. Modify file -> updated
        time.sleep(0.05)
        generate_audio_file(created, duration=0.9, title="Live Modified", artist="Watcher")
        assert _wait_until(lambda: manager.get_tracks(search="Live Modified")["total"] == 1)

        # 3. Rename/Move file -> path updated in place without duplication
        renamed = music_dir / "renamed_song.mp3"
        created.rename(renamed)
        assert _wait_until(
            lambda: (
                manager.get_tracks()["total"] == 1
                and manager.get_tracks()["items"][0]["filename"] == "renamed_song.mp3"
            )
        )

        # 4. Delete file -> marked missing, record preserved
        renamed.unlink()
        assert _wait_until(
            lambda: manager.get_tracks(availability=FileAvailability.MISSING.value)["total"] == 1
        )
        assert manager.list_locations()[0]["id"] == loc["id"]
    finally:
        manager.shutdown()


def test_external_drive_disconnect_and_reconnect(isolated_env: dict[str, Any]) -> None:
    config = isolated_env["config"]
    db = isolated_env["db"]
    tmp_path: Path = isolated_env["tmp_path"]

    drive_mount = tmp_path / "usb_drive"
    backup_dir = tmp_path / "usb_backup"
    drive_mount.mkdir()
    generate_audio_file(drive_mount / "roadtrip.flac", title="Roadtrip", artist="USB Artist")

    manager = LibraryManager(config, db)
    manager.startup(start_watcher=True)
    try:
        loc = manager.add_location(
            str(drive_mount),
            label="Disque USB Test",
            watch_enabled=True,
            is_removable=True,
            start_watch=True,
        )
        manager.start_scan(location_ids=[loc["id"]], blocking=True)
        assert manager.get_tracks(availability=FileAvailability.PRESENT.value)["total"] == 1

        # Simulate sudden drive unmount/disconnect by moving mount directory away
        manager.watcher.unwatch_location(loc["id"])
        shutil.move(str(drive_mount), str(backup_dir))

        changes_down = manager.watcher.check_locations_health_once()
        assert len(changes_down) == 1
        assert changes_down[0]["status"] == FileAvailability.DISCONNECTED.value

        # Indexed data MUST be preserved with disconnected status!
        tracks_disc = manager.get_tracks(availability=FileAvailability.DISCONNECTED.value)
        assert tracks_disc["total"] == 1
        assert tracks_disc["items"][0]["title"] == "Roadtrip"

        # Simulate drive reconnect
        shutil.move(str(backup_dir), str(drive_mount))
        changes_up = manager.watcher.check_locations_health_once()
        assert len(changes_up) == 1
        assert changes_up[0]["status"] == FileAvailability.PRESENT.value

        # Incremental resync triggered automatically restores availability -> present
        assert _wait_until(
            lambda: manager.get_tracks(availability=FileAvailability.PRESENT.value)["total"] == 1
        )
        assert _wait_until(
            lambda: any(
                w["location_id"] == loc["id"] and w["active"]
                for w in manager.watcher.get_status()["watched_locations"]
            )
        )
    finally:
        manager.shutdown()

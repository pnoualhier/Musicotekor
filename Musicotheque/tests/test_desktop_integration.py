"""Phase 1 — Debian packaging and desktop integration.

Covers: XDG paths (new name, legacy folders reused without moving anything), single-backend
lock (crash-safe), migrations that never run without a safety backup, MPRIS on a private
D-Bus driving the Core player, track notifications, desktop single instance, and static
checks of the packaging files (debian/, .desktop, icons, systemd user unit).
"""

from __future__ import annotations

import asyncio
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from backend.utils import paths

REPO = Path(__file__).resolve().parents[2]
APP = REPO / "Musicotheque"


# ---------------------------------------------------------------------------
# XDG paths
# ---------------------------------------------------------------------------


def test_paths_use_musicotekor_and_reuse_legacy_folders_in_place(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for var in ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME", "XDG_STATE_HOME"):
        monkeypatch.setenv(var, str(tmp_path / var.lower()))
    data_home = tmp_path / "xdg_data_home"

    # Fresh account: new name.
    described = paths.describe_paths()
    assert described["database"] == str(data_home / "musicotekor" / "musicotheque.db")
    assert not any((tmp_path / v).exists() for v in ("xdg_config_home", "xdg_data_home")), "--paths must not create anything"

    # Existing data from an earlier version (legacy name): reused where it is, never moved.
    legacy_db = data_home / "musicotheque" / "musicotheque.db"
    legacy_db.parent.mkdir(parents=True)
    legacy_db.write_bytes(b"existing user data")
    assert paths.get_database_path() == legacy_db
    assert legacy_db.read_bytes() == b"existing user data"
    assert not (data_home / "musicotekor").exists()
    # Config has no legacy folder: it independently uses the new name.
    assert paths.get_config_dir() == tmp_path / "xdg_config_home" / "musicotekor"

    # Once the new folder exists, it wins.
    (data_home / "musicotekor").mkdir()
    assert paths.get_database_path() == data_home / "musicotekor" / "musicotheque.db"


# ---------------------------------------------------------------------------
# Single backend per database
# ---------------------------------------------------------------------------


def test_backend_instance_lock_is_exclusive_and_released_after_a_crash(tmp_path: Path) -> None:
    from backend.utils.instance_lock import InstanceAlreadyRunning, InstanceLock

    lock_file = tmp_path / "musicotheque.db.lock"
    holder = subprocess.Popen(
        [
            sys.executable,
            "-c",
            "import sys,time; sys.path.insert(0, sys.argv[1]);"
            "from backend.utils.instance_lock import InstanceLock;"
            "InstanceLock(__import__('pathlib').Path(sys.argv[2])).acquire(); print('locked', flush=True); time.sleep(60)",
            str(APP),
            str(lock_file),
        ],
        stdout=subprocess.PIPE,
        text=True,
    )
    try:
        assert holder.stdout is not None and holder.stdout.readline().strip() == "locked"
        with pytest.raises(InstanceAlreadyRunning) as excinfo:
            InstanceLock(lock_file).acquire()
        assert str(holder.pid) in str(excinfo.value)
    finally:
        holder.kill()  # simulated crash: no cleanup code runs
        holder.wait(timeout=10)
    assert lock_file.exists()  # stale file left behind...
    with InstanceLock(lock_file):  # ...but it does not block the next start
        pass


# ---------------------------------------------------------------------------
# Migrations: safety backup is mandatory, failures are explained, data is kept
# ---------------------------------------------------------------------------


def _db_with_first_migration(path: Path) -> None:
    from sqlalchemy import create_engine

    from backend.database.migrations import migrator

    engine = create_engine(f"sqlite:///{path}")
    original = migrator.MIGRATION_MODULES
    migrator.MIGRATION_MODULES = original[:1]
    try:
        migrator.run_migrations(engine)
    finally:
        migrator.MIGRATION_MODULES = original
        engine.dispose()
    with sqlite3.connect(path) as conn:
        conn.execute("CREATE TABLE user_marker (value TEXT)")
        conn.execute("INSERT INTO user_marker VALUES ('ma playlist')")


def _snapshot(path: Path) -> list[Any]:
    with sqlite3.connect(path) as conn:
        return [
            conn.execute("SELECT version FROM schema_migrations ORDER BY version").fetchall(),
            conn.execute("SELECT value FROM user_marker").fetchall(),
            conn.execute("SELECT name FROM sqlite_master ORDER BY name").fetchall(),
        ]


def test_migration_never_runs_without_safety_backup(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from sqlalchemy import create_engine

    from backend.database.migrations import migrator

    db = tmp_path / "musicotheque.db"
    _db_with_first_migration(db)
    before = _snapshot(db)

    def failing_backup(*_a: Any, **_k: Any) -> None:
        raise RuntimeError("disque plein")

    monkeypatch.setattr(migrator, "backup_sqlite_file", failing_backup)
    engine = create_engine(f"sqlite:///{db}")
    with pytest.raises(migrator.MigrationError) as excinfo:
        migrator.run_migrations(engine)
    engine.dispose()
    assert "Aucune migration n'a été appliquée" in str(excinfo.value)
    assert _snapshot(db) == before


def test_failed_migration_is_rolled_back_and_backup_exists(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from sqlalchemy import create_engine, text

    from backend.database.migrations import migrator

    db = tmp_path / "musicotheque.db"
    _db_with_first_migration(db)
    before = _snapshot(db)

    broken = type(sys)("broken_migration")
    broken.VERSION = 99
    broken.NAME = "broken"

    def upgrade(conn: Any) -> None:
        conn.execute(text("CREATE TABLE half_done (x INTEGER)"))
        raise RuntimeError("erreur simulée")

    broken.upgrade = upgrade
    sys.modules["tests._broken_migration"] = broken
    monkeypatch.setattr(migrator, "MIGRATION_MODULES", [migrator.MIGRATION_MODULES[0], "tests._broken_migration"])
    monkeypatch.setenv("MUSICOTHEQUE_BACKUPS_DIR", str(tmp_path / "backups"))
    engine = create_engine(f"sqlite:///{db}")
    try:
        with pytest.raises(migrator.MigrationError) as excinfo:
            migrator.run_migrations(engine)
    finally:
        engine.dispose()
        sys.modules.pop("tests._broken_migration", None)
    message = str(excinfo.value)
    assert "099" in message and "annulée" in message and "Sauvegarde" in message
    assert _snapshot(db) == before  # no half-applied table, user data intact
    backups = list((tmp_path / "backups").glob("musicotheque_pre-migration-099_*.db"))
    assert len(backups) == 1
    with sqlite3.connect(backups[0]) as conn:
        assert conn.execute("SELECT value FROM user_marker").fetchall() == [("ma playlist",)]


# ---------------------------------------------------------------------------
# MPRIS
# ---------------------------------------------------------------------------


def test_mpris_mapping_is_faithful_to_core_status() -> None:
    from backend.player.mpris import NO_TRACK, build_metadata_values, loop_status, playback_status

    assert [playback_status(s) for s in ("playing", "paused", "stopped", "error", None)] == [
        "Playing",
        "Paused",
        "Stopped",
        "Stopped",
        "Stopped",
    ]
    assert [loop_status(m) for m in ("off", "one", "all")] == ["None", "Track", "Playlist"]
    assert build_metadata_values({"current_track": None}, "http://127.0.0.1:8765") == {"mpris:trackid": ("o", NO_TRACK)}
    meta = build_metadata_values(
        {
            "duration_seconds": 2.5,
            "current_track": {
                "id": 7,
                "title": "Titre",
                "artist": "Artiste",
                "album": "Album",
                "album_id": 3,
                "track_number": 4,
                "has_cover": True,
            },
        },
        "http://127.0.0.1:8765",
    )
    assert meta["mpris:trackid"] == ("o", "/org/musicotekor/track/7")
    assert meta["mpris:length"] == ("x", 2_500_000)
    assert meta["xesam:artist"] == ("as", ["Artiste"])
    assert meta["mpris:artUrl"] == ("s", "http://127.0.0.1:8765/api/library/albums/3/cover")


@pytest.fixture
def private_session_bus(monkeypatch: pytest.MonkeyPatch):
    """A throw-away D-Bus session bus: nothing is ever sent to the user's real desktop."""
    pytest.importorskip("dbus_fast")
    daemon = shutil.which("dbus-daemon")
    if daemon is None:
        pytest.skip("dbus-daemon absent")
    proc = subprocess.Popen(
        [daemon, "--session", "--nofork", "--print-address=1", "--nopidfile"],
        stdout=subprocess.PIPE,
        text=True,
    )
    assert proc.stdout is not None
    address = proc.stdout.readline().strip()
    monkeypatch.setenv("DBUS_SESSION_BUS_ADDRESS", address)
    monkeypatch.setenv("MUSICOTEKOR_MPRIS", "1")
    yield address
    proc.terminate()
    proc.wait(timeout=10)


async def _mpris_get(prop: str, iface: str = "org.mpris.MediaPlayer2.Player") -> Any:
    from dbus_fast import BusType, Message
    from dbus_fast.aio import MessageBus

    bus = await MessageBus(bus_type=BusType.SESSION).connect()
    try:
        reply = await bus.call(
            Message(
                destination="org.mpris.MediaPlayer2.musicotekor",
                path="/org/mpris/MediaPlayer2",
                interface="org.freedesktop.DBus.Properties",
                member="Get",
                signature="ss",
                body=[iface, prop],
            )
        )
        assert reply.error_name is None, reply.body
        return reply.body[0].value
    finally:
        bus.disconnect()


async def _mpris_call(member: str) -> None:
    from dbus_fast import BusType, Message
    from dbus_fast.aio import MessageBus

    bus = await MessageBus(bus_type=BusType.SESSION).connect()
    try:
        reply = await bus.call(
            Message(
                destination="org.mpris.MediaPlayer2.musicotekor",
                path="/org/mpris/MediaPlayer2",
                interface="org.mpris.MediaPlayer2.Player",
                member=member,
            )
        )
        assert reply.error_name is None, reply.body
    finally:
        bus.disconnect()


def _wait_for(predicate, timeout: float = 5.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.1)
    return predicate()


def test_mpris_drives_the_core_player_over_dbus(isolated_env: dict[str, Any], private_session_bus: str) -> None:
    from tests.conftest import generate_audio_file

    from backend.main import create_app

    music = isolated_env["music_dir"]
    generate_audio_file(music / "a.flac", title="Alpha", artist="Artiste A", album="Album A", duration=20)
    generate_audio_file(music / "b.flac", title="Beta", artist="Artiste B", album="Album B", duration=20)
    app = create_app(
        config_path=isolated_env["config_path"],
        db_path=isolated_env["db_path"],
        preferred_engine="null",
        start_watcher=False,
        enable_mpris=True,
    )
    with TestClient(app) as client:
        from tests.test_cross_module_integration import _wait_scan_done

        assert client.post("/api/locations", json={"path": str(music), "label": "Test"}).status_code == 201
        assert client.post("/api/scanner/start", json={}).status_code == 200
        _wait_scan_done(client)
        tracks = sorted(client.get("/api/library/tracks").json()["items"], key=lambda t: t["title"])
        ids = [t["id"] for t in tracks]
        history_before = len(client.get("/api/discovery/history").json().get("items", []))

        assert asyncio.run(_mpris_get("Identity", "org.mpris.MediaPlayer2")) == "Musicotekor"
        assert asyncio.run(_mpris_get("DesktopEntry", "org.mpris.MediaPlayer2")) == "musicotekor"
        assert asyncio.run(_mpris_get("PlaybackStatus")) == "Stopped"

        assert client.post("/api/player/play", json={"queue_ids": ids, "start_index": 0}).status_code == 200
        assert _wait_for(lambda: asyncio.run(_mpris_get("PlaybackStatus")) == "Playing")
        meta = asyncio.run(_mpris_get("Metadata"))
        assert meta["xesam:title"].value == "Alpha"
        assert meta["xesam:artist"].value == ["Artiste A"]

        asyncio.run(_mpris_call("PlayPause"))  # media key -> Core player
        assert _wait_for(lambda: client.get("/api/player/status").json()["state"] == "paused")
        assert asyncio.run(_mpris_get("PlaybackStatus")) == "Paused"
        asyncio.run(_mpris_call("Play"))
        assert _wait_for(lambda: client.get("/api/player/status").json()["state"] == "playing")

        asyncio.run(_mpris_call("Next"))
        assert _wait_for(lambda: (client.get("/api/player/status").json()["current_track"] or {}).get("title") == "Beta")
        assert _wait_for(lambda: asyncio.run(_mpris_get("Metadata"))["xesam:title"].value == "Beta")

        asyncio.run(_mpris_call("Stop"))
        assert _wait_for(lambda: client.get("/api/player/status").json()["state"] == "stopped")
        # Same Core player, same history: one session per track actually played, no duplicates.
        history = client.get("/api/discovery/history").json().get("items", [])
        assert len(history) - history_before == 2
        # The queue is the one the user set: MPRIS did not create another one.
        assert client.get("/api/player/queue").json()["items"] == ids


def test_backend_without_session_bus_starts_without_mpris(isolated_env: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    from backend.main import create_app

    monkeypatch.setenv("DBUS_SESSION_BUS_ADDRESS", "unix:path=/nonexistent/bus")
    monkeypatch.setenv("MUSICOTEKOR_MPRIS", "1")
    app = create_app(
        config_path=isolated_env["config_path"],
        db_path=isolated_env["db_path"],
        preferred_engine="null",
        start_watcher=False,
        enable_mpris=True,
    )
    with TestClient(app) as client:
        assert client.get("/api/health").json()["status"] == "ok"


# ---------------------------------------------------------------------------
# Track notifications and desktop preferences
# ---------------------------------------------------------------------------


def test_track_notification_reaches_the_notification_service(private_session_bus: str) -> None:
    from dbus_fast import BusType
    from dbus_fast.aio import MessageBus
    from dbus_fast.service import ServiceInterface, method

    from desktop.integration import TrackNotifier, notification_text

    received: list[tuple[Any, ...]] = []
    ready = asyncio.Event()

    class FakeNotifications(ServiceInterface):
        def __init__(self) -> None:
            super().__init__("org.freedesktop.Notifications")

        @method()
        def Notify(self, app: "s", replaces: "u", icon: "s", summary: "s", body: "s", actions: "as", hints: "a{sv}", timeout: "i") -> "u":  # noqa: F821
            received.append((app, replaces, icon, summary, body, hints["desktop-entry"].value))
            return 42

    async def scenario() -> None:
        bus = await MessageBus(bus_type=BusType.SESSION).connect()
        bus.export("/org/freedesktop/Notifications", FakeNotifications())
        await bus.request_name("org.freedesktop.Notifications")
        ready.set()
        notifier = TrackNotifier("musicotekor")
        summary, body = notification_text({"title": "Alpha", "artist": "Artiste A", "album": "Album A"})
        await asyncio.get_running_loop().run_in_executor(None, lambda: notifier.notify(summary, body, wait=True))
        await asyncio.get_running_loop().run_in_executor(None, lambda: notifier.notify("Beta", "", wait=True))
        bus.disconnect()

    asyncio.run(scenario())
    assert received[0] == ("Musicotekor", 0, "musicotekor", "Alpha", "Artiste A — Album A", "musicotekor")
    assert received[1][1] == 42  # the second notification replaces the first one


def test_track_notifier_without_notification_daemon_is_silent(private_session_bus: str) -> None:
    from desktop.integration import TrackNotifier

    TrackNotifier().notify("Alpha", "", wait=True)  # no service on the bus: no exception


def test_desktop_preferences_defaults_and_atomic_save(tmp_path: Path) -> None:
    from desktop.integration import DEFAULT_PREFS, load_prefs, save_prefs

    target = tmp_path / "desktop.json"
    assert load_prefs(target) == DEFAULT_PREFS
    assert DEFAULT_PREFS["close_to_tray"] is False  # never imposed
    target.write_text('{"close_to_tray": "yes", "notifications": false, "unknown": 1}', encoding="utf-8")
    assert load_prefs(target) == {"close_to_tray": False, "notifications": False}
    save_prefs({"close_to_tray": True, "notifications": False}, target)
    assert load_prefs(target) == {"close_to_tray": True, "notifications": False}
    assert not list(tmp_path.glob("*.tmp"))


# ---------------------------------------------------------------------------
# Desktop single instance (needs PySide6 QtNetwork)
# ---------------------------------------------------------------------------


def test_desktop_single_instance_activation(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    pytest.importorskip("PySide6.QtNetwork")
    from PySide6.QtCore import QCoreApplication

    from backend.player import mpris
    from desktop.integration import DesktopInstanceGuard

    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    app = QCoreApplication.instance() or QCoreApplication([])
    primary = DesktopInstanceGuard()
    assert primary.try_become_primary()
    activations: list[int] = []
    primary.listen(lambda: activations.append(1))
    try:
        second = DesktopInstanceGuard()
        assert not second.try_become_primary()  # only one primary per session
        assert DesktopInstanceGuard.activate_primary(second.socket_path, timeout_s=3)
        assert _wait_for(lambda: (app.processEvents(), bool(activations))[1], timeout=3)
        # MPRIS Raise: the backend sees the window and uses the same channel.
        assert mpris.window_is_listening()
        activations.clear()
        mpris.raise_window()
        assert _wait_for(lambda: (app.processEvents(), bool(activations))[1], timeout=3)
    finally:
        primary.release()
    assert not mpris.window_is_listening()
    # After the primary is gone (closed or crashed), the next launch becomes primary.
    third = DesktopInstanceGuard()
    assert third.try_become_primary()
    third.release()


# ---------------------------------------------------------------------------
# Packaging files
# ---------------------------------------------------------------------------

DEBIAN = REPO / "debian"
PACKAGING = REPO / "packaging"


def _control_depends() -> str:
    text = (DEBIAN / "control").read_text(encoding="utf-8")
    binary = text.split("Package: musicotekor", 1)[1]
    return binary.split("Recommends:", 1)[0]


def test_every_runtime_import_is_a_declared_debian_dependency() -> None:
    third_party = {
        "fastapi": "python3-fastapi",
        "starlette": "python3-starlette",
        "uvicorn": "python3-uvicorn",
        "pydantic": "python3-pydantic",
        "sqlalchemy": "python3-sqlalchemy",
        "mutagen": "python3-mutagen",
        "watchdog": "python3-watchdog",
    }
    optional = {"vlc", "PySide6", "dbus_fast"}  # handled below / Recommends
    stdlib = set(sys.stdlib_module_names) | {"backend", "desktop", "__future__"}
    found: set[str] = set()
    for py in list((APP / "backend").rglob("*.py")) + list((APP / "desktop").rglob("*.py")):
        for match in re.finditer(r"^\s*(?:from|import)\s+([A-Za-z_][\w]*)", py.read_text(encoding="utf-8"), re.M):
            found.add(match.group(1))
    unknown = found - stdlib - set(third_party) - optional
    assert not unknown, f"Import(s) without a Debian dependency: {sorted(unknown)}"
    depends = _control_depends()
    for module, package in third_party.items():
        if module in found:
            assert package in depends, f"{module} imported but {package} not in Depends"
    for qt in ("qtcore", "qtgui", "qtwidgets", "qtnetwork", "qtwebenginecore", "qtwebenginewidgets"):
        assert f"python3-pyside6.{qt}" in depends
    assert "python3-vlc | mpv | ffmpeg" in depends  # at least one real audio engine
    assert "python3-dbus-fast" in (DEBIAN / "control").read_text(encoding="utf-8").split("Recommends:", 1)[1]


def test_maintainer_scripts_never_touch_user_data() -> None:
    for name in ("preinst", "postinst", "prerm", "postrm", "musicotekor.preinst", "musicotekor.postinst", "musicotekor.prerm", "musicotekor.postrm"):
        script = DEBIAN / name
        if script.exists():
            body = script.read_text(encoding="utf-8")
            assert not re.search(r"rm\s+-[a-zA-Z]*r", body), f"{name}: recursive delete"
            assert "$HOME" not in body and "/home" not in body, f"{name}: touches home folders"
    rules = (DEBIAN / "rules").read_text(encoding="utf-8")
    assert "override_dh_installsystemduser:\n" in rules  # user service shipped, never enabled
    assert "systemctl" not in rules and "sysctl" not in rules
    assert not list(DEBIAN.glob("*.conffiles")) and not (DEBIAN / "conffiles").exists()


def test_install_list_points_to_real_files_and_no_dev_content() -> None:
    for line in (DEBIAN / "musicotekor.install").read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        source, dest = line.split()
        if source == "Musicotheque/frontend/dist":
            continue  # built by npm before dpkg-buildpackage
        assert (REPO / source).exists(), source
        assert not re.search(r"tests?|node_modules|\.venv|scripts", source)
    for doc in (DEBIAN / "musicotekor.docs").read_text(encoding="utf-8").split():
        assert (REPO / doc).is_file(), doc


def test_desktop_entry_and_user_service() -> None:
    entry = (PACKAGING / "musicotekor.desktop").read_text(encoding="utf-8")
    for expected in ("Type=Application", "Name=Musicotekor", "Exec=musicotekor", "Icon=musicotekor", "Terminal=false", "StartupWMClass=musicotekor"):
        assert expected in entry
    assert "Categories=AudioVideo;Audio;Player;" in entry
    validator = shutil.which("desktop-file-validate")
    if validator:
        result = subprocess.run([validator, str(PACKAGING / "musicotekor.desktop")], capture_output=True, text=True)
        assert result.returncode == 0 and not result.stdout.strip(), result.stdout
    service = (PACKAGING / "musicotekor.service").read_text(encoding="utf-8")
    assert "ExecStart=/usr/bin/python3 -m backend.main" in service
    assert "User=" not in service and "WantedBy=default.target" in service
    assert "RestartPreventExitStatus=3 4" in service
    launcher = (PACKAGING / "musicotekor").read_text(encoding="utf-8")
    assert os.access(PACKAGING / "musicotekor", os.X_OK)
    assert "PYTHONNOUSERSITE=1" in launcher and "exec /usr/bin/python3 -m desktop.main" in launcher


def test_icons_have_every_usual_size() -> None:
    import struct

    for size in (16, 22, 24, 32, 48, 64, 128, 256, 512):
        png = PACKAGING / "icons" / "hicolor" / f"{size}x{size}" / "apps" / "musicotekor.png"
        header = png.read_bytes()[:24]
        assert header[:8] == b"\x89PNG\r\n\x1a\n"
        assert struct.unpack(">II", header[16:24]) == (size, size), png
    assert (PACKAGING / "icons" / "hicolor" / "scalable" / "apps" / "musicotekor.svg").is_file()

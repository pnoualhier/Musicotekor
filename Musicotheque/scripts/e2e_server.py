#!/usr/bin/env python3
"""Backend for the Playwright tests: synthetic library, virtual audio engine, temporary folders.

Nothing personal is opened: configuration, database, caches and music all live in a temporary
folder deleted on exit. ``E2E_TRACKS=50000`` adds that many synthetic rows (no files).
"""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

SONGS = [
    # file, title, artist, album, genre, track
    ("Zoé/Lumières/01.mp3", "Étoile du matin", "Zoé", "Lumières", "Chanson", 1),
    ("Zoé/Lumières/02.mp3", "Rivière", "Zoé", "Lumières", "Chanson", 2),
    ("Zoé/Lumières/03.mp3", "Ombres", "Zoé", "Lumières", "Chanson", 3),
    ("Night Birds/Blue Road/01.mp3", "Blue Road", "Night Birds", "Blue Road", "Blues", 1),
    ("Night Birds/Blue Road/02.mp3", "Morning Train", "Night Birds", "Blue Road", "Blues", 2),
    ("Night Birds/Blue Road/03.mp3", "Star Motel", "Night Birds", "Blue Road", "Blues", 3),
]


def make_music(folder: Path) -> None:
    for file, title, artist, album, genre, number in SONGS:
        target = folder / file
        target.parent.mkdir(parents=True, exist_ok=True)
        tags = {"title": title, "artist": artist, "album": album, "genre": genre, "track": number}
        if number == 1:
            tags |= {"REPLAYGAIN_TRACK_GAIN": "-6.50 dB", "REPLAYGAIN_TRACK_PEAK": "0.980000"}
        meta = [arg for key, value in tags.items() for arg in ("-metadata", f"{key}={value}")]
        subprocess.run(
            ["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"sine={300 + 40 * number}:duration=40",
             "-b:a", "32k", *meta, str(target)], check=True)
    (folder / "Zoé/Lumières/01.lrc").write_text(
        "[00:00.00]Première ligne\n[00:02.00]Deuxième ligne\n[00:30.00]Dernière ligne\n", encoding="utf-8")


def main() -> None:
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))  # lets the temporary folder be deleted
    with tempfile.TemporaryDirectory(prefix="musicotekor-e2e-") as name:
        tmp = Path(name)
        for kind in ("CONFIG", "DATA", "CACHE", "LOG", "BACKUPS"):
            os.environ[f"MUSICOTHEQUE_{kind}_DIR"] = str(tmp / kind.lower())
        os.environ["MUSICOTEKOR_STATE_DIR"] = str(tmp / "state")
        for variable in ("MUSICOTHEQUE_CONFIG_FILE", "MUSICOTHEQUE_DB_PATH"):
            os.environ.pop(variable, None)

        import uvicorn

        from backend import main as backend_main

        dist = Path(os.environ.get("E2E_DIST", ROOT / "frontend" / "dist")).resolve()
        if not (dist / "index.html").is_file():
            sys.exit(f"Interface non construite : {dist} (npm run build)")
        site = tmp / "site"
        (site / "frontend").mkdir(parents=True)
        (site / "frontend" / "dist").symlink_to(dist)
        backend_main._PROJECT_ROOT = site

        music = tmp / "musique"
        make_music(music)
        count = int(os.environ.get("E2E_TRACKS", "0"))
        database = tmp / "e2e.db"
        if count:
            from backend.database.database import DatabaseManager
            from bench_library import fill

            db = DatabaseManager(database)
            db.initialize()
            fill(database, count)
            db.dispose()
        app = backend_main.create_app(
            config_path=tmp / "config.json", db_path=database, preferred_engine="null", start_watcher=False
        )
        # Phones come through another port (e2e/phone.spec.ts); closed until the test opens it.
        phone_port = int(os.environ.get("E2E_PORT", "18765")) + 1000
        app.state.services.config.update({"remote": {"port": phone_port}})
        if not count:
            library = app.state.services.library
            library.db.initialize()
            library.add_location(str(music))
            library.start_scan(blocking=True)
        uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("E2E_PORT", "18765")), log_level="warning")


if __name__ == "__main__":
    main()

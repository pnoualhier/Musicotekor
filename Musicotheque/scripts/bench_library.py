#!/usr/bin/env python3
"""Load measurements on a synthetic library, in a temporary folder deleted at the end.

    python scripts/bench_library.py --tracks 50000        # database, search, memory
    python scripts/bench_library.py --files 5000          # scan and watcher on real (tiny) files

The user's library, database and configuration are never opened.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import shutil
import sqlite3
import statistics
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Callable

ROOT = Path(os.environ.get("BENCH_CODE", Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(ROOT))

WORDS = (
    "amour nuit été soleil rivière étoile chanson cœur hiver lumière ombre route danse rêve océan tempête jardin "
    "silence miroir voyage blue love night river stone dream fire rain summer heart road dance light shadow moon"
).split()
NAMES = "Étienne Noémie Zoé Björn Håkan Marie Louis Ella John Miles Nina Chloé François Amélie David Aretha Tom".split()
FAMILY = "Dupré Lévesque Ångström Martin Durand Moreau Bowie Simone Davis Franklin Waits Garnier Petit Roux".split()


def rss_mb(peak: bool = False) -> float:
    field = "VmHWM" if peak else "VmRSS"
    for line in Path("/proc/self/status").read_text().splitlines():
        if line.startswith(field):
            return round(int(line.split()[1]) / 1024, 1)
    return 0.0


def timed(fn: Callable[[], Any], repeat: int = 7) -> dict[str, float]:
    samples = []
    for _ in range(repeat):
        start = time.perf_counter()
        fn()
        samples.append((time.perf_counter() - start) * 1000)
    return {"median_ms": round(statistics.median(samples), 2), "max_ms": round(max(samples), 2)}


def fill(db_path: Path, count: int) -> None:
    """Write artists, albums and tracks directly (triggers, when they exist, run as in real use)."""
    rng = random.Random(42)
    now = "2026-01-01 00:00:00.000000"
    conn = sqlite3.connect(db_path)
    artists = [f"{rng.choice(NAMES)} {rng.choice(FAMILY)} {i}" for i in range(max(20, count // 60))]
    conn.execute(
        "INSERT INTO scan_locations (id, path, enabled, watch_enabled, status, is_removable, created_at, updated_at) "
        "VALUES (1, '/synthetique', 1, 0, 'present', 0, ?, ?)", (now, now))
    conn.executemany("INSERT INTO artists (id, name, normalized_name, created_at) VALUES (?,?,?,?)",
                     [(i + 1, a, a.lower(), now) for i, a in enumerate(artists)])
    genres = ["Rock", "Jazz", "Chanson", "Électro", "Blues", "Folk", "Soul", "Classique"]
    conn.executemany("INSERT INTO genres (id, name, normalized_name, created_at) VALUES (?,?,?,?)",
                     [(i + 1, g, g.lower(), now) for i, g in enumerate(genres)])
    albums = [(i + 1, f"{rng.choice(WORDS)} {rng.choice(WORDS)} {i}".title(), rng.randrange(len(artists)) + 1, 1960 + i % 60)
              for i in range(max(20, count // 12))]
    conn.executemany("INSERT INTO albums (id, title, normalized_title, artist_id, year, created_at) VALUES (?,?,?,?,?,?)",
                     [(i, t, t.lower(), a, y, now) for i, t, a, y in albums])
    rows = []
    for i in range(1, count + 1):
        album = albums[(i - 1) % len(albums)]
        title = " ".join(rng.choice(WORDS) for _ in range(rng.randint(1, 4))).capitalize()
        rows.append((i, f"/synthetique/{i}.mp3", f"{i:06d} - {title}.mp3", title, album[2], album[2], album[0],
                     i % len(genres) + 1, album[3], i % 12 + 1, 120 + i % 240, now, now))
    conn.executemany(
        "INSERT INTO tracks (id, location_id, file_path, filename, file_format, file_size, file_mtime, title, artist_id, "
        "album_artist_id, album_id, genre_id, year, track_number, duration_seconds, availability, is_favorite, play_count, "
        "indexed_at, updated_at) VALUES (?,1,?,?,'mp3',1000,0,?,?,?,?,?,?,?,?,'present',0,0,?,?)", rows)
    conn.commit()
    conn.close()


def fill_history(db_path: Path, tracks: int, count: int = 200_000) -> int:
    """Four listens per track on average, over five years."""
    rng = random.Random(7)
    end = time.time()
    rows = []
    for _ in range(count):
        at = time.strftime("%Y-%m-%d %H:%M:%S.000000", time.gmtime(end - rng.random() * 5 * 365 * 86400))
        seconds = rng.randint(1, 300)
        rows.append((rng.randint(1, tracks), at, at, seconds, 300, seconds, "library", "interrupted", seconds >= 30, 0))
    conn = sqlite3.connect(db_path, timeout=30)
    conn.executemany(
        "INSERT INTO listening_history (track_id, started_at, ended_at, listened_seconds, duration_seconds, "
        "end_position_seconds, source, status, is_significant, excluded_from_stats) VALUES (?,?,?,?,?,?,?,?,?,?)", rows)
    conn.commit()
    conn.close()
    return count


def manager(tmp: Path) -> Any:
    for name in ("CONFIG", "DATA", "CACHE", "LOG", "BACKUPS"):
        os.environ[f"MUSICOTHEQUE_{name}_DIR"] = str(tmp / name.lower())
    from backend.core.library_manager import LibraryManager
    from backend.database.database import DatabaseManager
    from backend.utils.config import ConfigManager

    return LibraryManager(config=ConfigManager(config_path=tmp / "config.json"), db=DatabaseManager(db_path=tmp / "bench.db"))


def bench_database(tmp: Path, count: int) -> dict[str, Any]:
    lib = manager(tmp)
    lib.db.initialize()
    start = time.perf_counter()
    fill(tmp / "bench.db", count)
    out: dict[str, Any] = {"tracks": count, "insert_s": round(time.perf_counter() - start, 2)}
    out["db_mb"] = round(sum(p.stat().st_size for p in tmp.glob("bench.db*")) / 1e6, 1)
    base = rss_mb()
    get = lib.get_tracks
    out["first_page"] = timed(lambda: get(limit=100))
    out["last_page"] = timed(lambda: get(limit=100, offset=max(0, count - 100)))
    out["sort_added"] = timed(lambda: get(limit=8, sort_by="indexed_at", sort_dir="desc"))
    for label, query in (("common_word", "amour"), ("accents", "étoile"), ("two_words", "amour nuit"),
                         ("artist_and_title", "bowie soleil"), ("rare", f"{count:06d}"), ("nothing", "zzzxqj")):
        total = get(search=query, limit=50)["total"]
        out[f"search_{label}"] = {**timed(lambda q=query: get(search=q, limit=50)), "found": total}
    try:
        from backend.core import search_index
        out["search_relevance"] = timed(lambda: get(search="amour", limit=50, sort_by="relevance"))
        out["rebuild_s"] = round(timed(lambda: search_index.rebuild(lib.db), 1)["median_ms"] / 1000, 2)
        out["all_ids"] = timed(lambda: lib.get_track_ids(sort_by="title"))
    except ImportError:
        pass
    out["stats"] = timed(lib.get_stats)
    out["artists"] = timed(lambda: lib.get_artists(limit=500))
    out["artists_search"] = timed(lambda: lib.get_artists(search="bowie", limit=20))
    out["albums"] = timed(lambda: lib.get_albums(limit=500))

    def rename() -> None:
        from backend.database.models import Track
        with lib.db.session(write=True) as session:
            session.get(Track, count // 2).title = f"Renommé {time.perf_counter()}"

    out["update_one_track"] = timed(rename)
    out["queue_1000"] = timed(lambda: lib.get_tracks_by_ids(list(range(1, min(count, 1000) + 1))))
    from backend.discovery import smart_playlists as smart

    out["smart_lists"] = timed(lambda: smart.list_smart_playlists(lib.db), 3)
    out["smart_eval"] = timed(lambda: smart.evaluate_smart_playlist_rules(
        lib.db, {"genre": "rock", "year_min": 1980, "year_max": 1999}, sort_by="artist", limit_count=100), 3)
    from backend.discovery.history import list_history
    from backend.discovery.stats import compute_discovery_stats

    out["sessions"] = fill_history(tmp / "bench.db", count)
    for period in ("all", "month"):
        out[f"listening_stats_{period}"] = timed(lambda p=period: compute_discovery_stats(lib.db, period=p, use_cache=False), 3)
    out["history_page"] = timed(lambda: list_history(lib.db, limit=100), 3)
    try:
        out["history_search"] = timed(lambda: list_history(lib.db, search="amour bowie", limit=100), 3)
    except TypeError:
        pass  # code older than phase 3D
    out["rss_base_mb"], out["rss_peak_mb"] = base, rss_mb(peak=True)
    lib.shutdown()
    return out


def bench_files(tmp: Path, count: int) -> dict[str, Any]:
    import subprocess

    from mutagen.id3 import ID3, TALB, TIT2, TPE1

    music = tmp / "musique"
    model = tmp / "modele.mp3"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "sine=440:duration=0.3", "-b:a", "32k", str(model)], check=True)
    for i in range(count):
        target = music / f"artiste {i // 120}" / f"album {i // 12}" / f"{i}.mp3"
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(model, target)
        tags = ID3()
        tags.add(TIT2(encoding=3, text=f"Titre {i}"))
        tags.add(TPE1(encoding=3, text=f"Artiste {i // 120}"))
        tags.add(TALB(encoding=3, text=f"Album {i // 12}"))
        tags.save(target)
    lib = manager(tmp)
    lib.db.initialize()
    lib.add_location(str(music))
    out: dict[str, Any] = {"files": count}

    def scan(label: str) -> None:
        start = time.perf_counter()
        lib.start_scan(blocking=True)
        out[label] = round(time.perf_counter() - start, 2)

    scan("first_scan_s")
    scan("unchanged_scan_s")
    lib.startup(start_watcher=True)
    time.sleep(1)
    new = music / "artiste 0" / "nouveau.mp3"
    for label, act, done in (
        ("watcher_added_s", lambda: shutil.copyfile(model, new), lambda: lib.get_tracks(search="nouveau")["total"] == 1),
        ("watcher_removed_s", new.unlink, lambda: lib.get_tracks(availability="missing")["total"] == 1),
    ):
        start = time.perf_counter()
        act()
        while not done():
            if time.perf_counter() - start > 20:
                break
            time.sleep(0.05)
        out[label] = round(time.perf_counter() - start, 2)
    batch = music / "lot"
    batch.mkdir()
    start = time.perf_counter()
    for i in range(200):
        shutil.copyfile(model, batch / f"lot-{i}.mp3")
    while lib.get_tracks(search="lot", limit=1)["total"] < 200 and time.perf_counter() - start < 40:
        time.sleep(0.1)
    out["watcher_200_files_s"] = round(time.perf_counter() - start, 2)
    out["rss_peak_mb"] = rss_mb(peak=True)
    lib.shutdown()
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--tracks", type=int)
    parser.add_argument("--files", type=int)
    args = parser.parse_args()
    import logging

    logging.disable(logging.WARNING)
    with tempfile.TemporaryDirectory(prefix="musicotekor-bench-") as tmp:
        if args.tracks:
            print(json.dumps(bench_database(Path(tmp), args.tracks), ensure_ascii=False))
        if args.files:
            print(json.dumps(bench_files(Path(tmp), args.files), ensure_ascii=False))


if __name__ == "__main__":
    main()

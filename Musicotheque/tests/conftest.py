"""Shared pytest fixtures generating real temporary audio files via ffmpeg."""

from __future__ import annotations

import hashlib
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.database.database import DatabaseManager
from backend.utils.config import ConfigManager


def sha256_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def generate_audio_file(
    target: Path,
    *,
    duration: float = 0.6,
    freq: int = 440,
    title: str | None = None,
    artist: str | None = None,
    album: str | None = None,
    album_artist: str | None = None,
    genre: str | None = None,
    date: str | None = None,
    track: str | None = None,
    disc: str | None = None,
    year: str | int | None = None,
    duration_sec: float | None = None,
) -> Path:
    """Create a real tiny audio file using ffmpeg with optional tags.

    ``year`` and ``duration_sec`` are aliases of ``date`` and ``duration``
    (the Culture/Discovery tests use them).
    """
    if date is None and year is not None:
        date = str(year)
    if duration_sec is not None:
        duration = duration_sec
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        pytest.skip("ffmpeg est requis pour générer les fichiers audio de test.")

    target.parent.mkdir(parents=True, exist_ok=True)
    ext = target.suffix.lower()

    cmd = [
        ffmpeg,
        "-y",
        "-loglevel",
        "error",
        "-f",
        "lavfi",
        "-i",
        f"sine=frequency={freq}:duration={duration}",
    ]

    codec_args: list[str]
    if ext == ".mp3":
        codec_args = ["-c:a", "libmp3lame", "-b:a", "128k"]
    elif ext == ".flac":
        codec_args = ["-c:a", "flac"]
    elif ext in (".ogg", ".oga"):
        codec_args = ["-c:a", "libvorbis", "-q:a", "2"]
    elif ext == ".wav":
        codec_args = ["-c:a", "pcm_s16le"]
    elif ext == ".m4a":
        codec_args = ["-c:a", "aac", "-b:a", "96k"]
    elif ext == ".aac":
        codec_args = ["-c:a", "aac", "-b:a", "96k", "-f", "adts"]
    elif ext == ".opus":
        codec_args = ["-c:a", "libopus", "-b:a", "64k"]
    elif ext == ".wma":
        codec_args = ["-c:a", "wmav2", "-b:a", "96k"]
    else:
        raise ValueError(f"Format de test non géré : {ext}")

    metadata_pairs: list[tuple[str, str | None]] = [
        ("title", title),
        ("artist", artist),
        ("album", album),
        ("album_artist", album_artist),
        ("genre", genre),
        ("date", date),
        ("track", track),
        ("disc", disc),
    ]
    for key, val in metadata_pairs:
        if val is not None:
            cmd.extend(["-metadata", f"{key}={val}"])

    cmd.extend(codec_args)
    cmd.append(str(target))

    subprocess.run(cmd, check=True)
    return target


@pytest.fixture(autouse=True)
def _never_touch_real_user_dirs(tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch) -> None:
    """Every test runs with private XDG folders: the user's real config, database, cover
    cache and logs are never read nor written, even by tests that build the app directly."""
    root = tmp_path_factory.mktemp("home")
    monkeypatch.setenv("HOME", str(root))
    for var in ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME", "XDG_STATE_HOME"):
        monkeypatch.setenv(var, str(root / var.lower()))
    for var in ("CONFIG_DIR", "DATA_DIR", "LOG_DIR", "CACHE_DIR", "CONFIG_FILE", "DB_PATH", "BACKUPS_DIR"):
        monkeypatch.delenv(f"MUSICOTHEQUE_{var}", raising=False)
    monkeypatch.delenv("MUSICOTEKOR_STATE_DIR", raising=False)
    monkeypatch.setenv("MUSICOTEKOR_MPRIS", "0")
    # Tests never contact GitHub: an accidental update check fails at once on a closed local port.
    from backend.utils import updates

    monkeypatch.setattr(updates, "LATEST_RELEASE_API_URL", "http://127.0.0.1:9/never-github")


@pytest.fixture
def isolated_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    config_dir = tmp_path / "xdg_config"
    data_dir = tmp_path / "xdg_data"
    log_dir = tmp_path / "xdg_logs"
    music_dir = tmp_path / "music"
    music_dir.mkdir(parents=True, exist_ok=True)

    monkeypatch.setenv("MUSICOTHEQUE_CONFIG_DIR", str(config_dir))
    monkeypatch.setenv("MUSICOTHEQUE_DATA_DIR", str(data_dir))
    monkeypatch.setenv("MUSICOTHEQUE_LOG_DIR", str(log_dir))
    monkeypatch.setenv("MUSICOTHEQUE_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setenv("MUSICOTHEQUE_AUDIO_ENGINE", "null")

    config_path = config_dir / "config.json"
    db_path = data_dir / "test_musicotheque.db"
    config = ConfigManager(config_path=config_path)
    config.update(
        {
            "watcher": {
                "enabled": True,
                "debounce_seconds": 0.15,
                "file_stability_interval_seconds": 0.05,
                "file_stability_checks": 2,
                "file_stability_timeout_seconds": 5.0,
                "resync_interval_seconds": 0,
                "disconnect_check_interval_seconds": 2,
            }
        }
    )
    db = DatabaseManager(db_path=db_path)
    db.initialize()
    return {
        "tmp_path": tmp_path,
        "root": tmp_path,
        "config_path": config_path,
        "db_path": db_path,
        "music_dir": music_dir,
        "config": config,
        "db": db,
    }

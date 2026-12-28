"""Tests for MusicScanner and read-only Mutagen metadata extraction."""

from __future__ import annotations

import os
import threading
from pathlib import Path

from backend.core.metadata import extract_metadata
from backend.core.scanner import MusicScanner
from tests.conftest import generate_audio_file, sha256_of


def test_scanner_formats_exclusions_hidden_and_symlinks(tmp_path: Path) -> None:
    root = tmp_path / "library"
    root.mkdir()

    # Create supported audio files in nested folders
    generate_audio_file(root / "rock" / "song1.mp3")
    generate_audio_file(root / "jazz" / "song2.flac")
    generate_audio_file(root / "classic" / "song3.ogg")
    generate_audio_file(root / "classic" / "song4.oga")
    generate_audio_file(root / "studio" / "song5.wav")
    generate_audio_file(root / "pop" / "song6.m4a")
    generate_audio_file(root / "radio" / "song7.aac")
    generate_audio_file(root / "voice" / "song8.opus")
    generate_audio_file(root / "archive" / "song9.wma")

    # Unsupported file
    (root / "notes.txt").write_text("not music", encoding="utf-8")

    # Hidden file and hidden directory
    generate_audio_file(root / ".hidden_track.mp3")
    generate_audio_file(root / ".hidden_dir" / "inside.mp3")

    # Excluded directory by name
    generate_audio_file(root / "node_modules" / "skip_me.mp3")
    custom_excl = root / "ignore_this"
    generate_audio_file(custom_excl / "skip_custom.mp3")

    # Symlink loop to root and symlink to outside file
    outside = tmp_path / "outside.mp3"
    generate_audio_file(outside)
    os.symlink(outside, root / "link_outside.mp3")
    os.symlink(root, root / "loop_link")

    scanner = MusicScanner(
        supported_extensions=[".mp3", ".flac", ".ogg", ".oga", ".wav", ".m4a", ".aac", ".opus", ".wma"],
        excluded_directories=["node_modules", str(custom_excl)],
        exclude_hidden=True,
        follow_symlinks=False,
    )
    result = scanner.scan_directory(root)
    found_names = sorted(f.filename for f in result.files)

    assert found_names == [
        "song1.mp3",
        "song2.flac",
        "song3.ogg",
        "song4.oga",
        "song5.wav",
        "song6.m4a",
        "song7.aac",
        "song8.opus",
        "song9.wma",
    ]
    assert not result.cancelled
    assert result.errors == []


def test_scanner_cancellation(tmp_path: Path) -> None:
    root = tmp_path / "cancel_lib"
    for i in range(6):
        generate_audio_file(root / f"track_{i}.wav", duration=0.1)

    cancel = threading.Event()
    seen = 0

    def on_progress(count: int, _path: str) -> None:
        nonlocal seen
        seen = count
        if count >= 2:
            cancel.set()

    scanner = MusicScanner(supported_extensions=[".wav"])
    result = scanner.scan_directory(root, cancel_event=cancel, progress_callback=on_progress)
    assert result.cancelled is True
    assert seen >= 2
    assert len(result.files) < 6


def test_scanner_permission_error_is_handled(tmp_path: Path) -> None:
    root = tmp_path / "perm_lib"
    generate_audio_file(root / "ok.wav", duration=0.1)
    locked = root / "locked"
    locked.mkdir(parents=True)
    generate_audio_file(locked / "secret.wav", duration=0.1)
    os.chmod(locked, 0o000)
    try:
        scanner = MusicScanner(supported_extensions=[".wav"])
        result = scanner.scan_directory(root)
        # Skip strict assertion if container executes as root (unlikely, uid=1000).
        assert any(f.filename == "ok.wav" for f in result.files)
        if os.geteuid() != 0:
            assert len(result.errors) >= 1
    finally:
        os.chmod(locked, 0o755)


def test_metadata_extraction_is_readonly_and_handles_missing_tags(tmp_path: Path) -> None:
    tagged = generate_audio_file(
        tmp_path / "tagged.mp3",
        duration=0.8,
        title="Nocturne Test",
        artist="Ensemble Debian",
        album="Album Un",
        album_artist="Compositeur",
        genre="Jazz",
        date="2024-05-12",
        track="3/12",
        disc="2/2",
    )
    digest_before = sha256_of(tagged)
    meta = extract_metadata(tagged)
    digest_after = sha256_of(tagged)

    assert digest_before == digest_after
    assert meta.title == "Nocturne Test"
    assert meta.artist == "Ensemble Debian"
    assert meta.album == "Album Un"
    assert meta.album_artist == "Compositeur"
    assert meta.genre == "Jazz"
    assert meta.year == 2024
    assert meta.track_number == 3
    assert meta.disc_number == 2
    assert meta.file_format == "mp3"
    assert meta.duration_seconds is not None and meta.duration_seconds > 0.5
    assert meta.sample_rate_hz is not None and meta.sample_rate_hz > 0
    assert meta.bitrate_kbps is not None and meta.bitrate_kbps > 0

    # File with no tags falls back cleanly to filename stem.
    untagged = generate_audio_file(tmp_path / "piste_sans_tags.flac", duration=0.5)
    meta_untagged = extract_metadata(untagged)
    assert meta_untagged.title == "piste sans tags"
    assert meta_untagged.artist is None
    assert meta_untagged.album is None
    assert meta_untagged.file_format == "flac"
    assert meta_untagged.duration_seconds is not None and meta_untagged.duration_seconds > 0.3

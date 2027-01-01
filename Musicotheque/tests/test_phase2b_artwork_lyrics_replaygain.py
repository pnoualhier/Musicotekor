"""Phase 2B (backend): lyrics, ReplayGain reading and gain decision, artist images."""

from __future__ import annotations

import base64
import os
import shutil
import sqlite3
from pathlib import Path
from typing import Any, Iterator

import pytest
from fastapi.testclient import TestClient
from mutagen.id3 import APIC, ID3, TXXX, USLT

from backend.core.lyrics import parse_lrc
from backend.core.replaygain import ReplayGain, decide_gain, read_replaygain
from backend.main import create_app
from tests.conftest import generate_audio_file, sha256_of

JPEG = b"\xff\xd8\xff\xe0" + b"album" * 20
PNG = b"\x89PNG\r\n\x1a\n" + b"perso" * 20


def _tag(path: Path, *, cover: bool = False, lyrics: str | None = None, **gains: str) -> None:
    tags = ID3(path)
    for key, value in gains.items():
        tags.add(TXXX(encoding=3, desc=f"replaygain_{key}".upper(), text=[value]))
    if cover:
        tags.add(APIC(encoding=3, mime="image/jpeg", type=3, desc="", data=JPEG))
    if lyrics:
        tags.add(USLT(encoding=3, lang="fra", desc="", text=lyrics))
    tags.save(path)


@pytest.fixture
def env(isolated_env: dict[str, Any]) -> Iterator[dict[str, Any]]:
    music: Path = isolated_env["music_dir"]
    for name, artist, album in (("a", "Avec", "Un"), ("b", "Avec", "Un"), ("c", "Sans", "Deux")):
        generate_audio_file(music / f"{name}.mp3", title=name, artist=artist, album=album, album_artist=artist)
    gains = {"track_gain": "-6.50 dB", "track_peak": "0.9", "album_gain": "-5.00 dB", "album_peak": "0.95"}
    _tag(music / "a.mp3", cover=True, lyrics="Ligne é\nDeux", **gains)
    _tag(music / "b.mp3", **{**gains, "track_gain": "+3.00 dB"})
    app = create_app(
        config_path=isolated_env["config_path"], db_path=isolated_env["db_path"],
        preferred_engine="null", start_watcher=False,
    )
    with TestClient(app) as client:
        client.post("/api/locations", json={"path": str(music)})
        library = app.state.services.library
        library.start_scan(blocking=True)
        tracks = {t["title"]: t for t in client.get("/api/library/tracks").json()["items"]}
        yield {"client": client, "library": library, "music": music, "tracks": tracks, "db": isolated_env["db_path"]}


def test_lrc_parsing_handles_offsets_repeats_and_bad_stamps() -> None:
    lrc = parse_lrc("[ti:Été]\n[offset:500]\n[00:12.50][00:20]Bonjour\n[00:99.00]faux\n[0:0x]faux\n[00:01.5]Début")
    assert lrc.synced and lrc.metadata == {"ti": "Été"} and lrc.warnings
    assert [(line["time"], line["text"]) for line in lrc.lines] == [(1.0, "Début"), (12.0, "Bonjour"), (19.5, "Bonjour")]
    plain = parse_lrc("Un\n\nDeux\n")
    assert not plain.synced and [line["text"] for line in plain.lines] == ["Un", "", "Deux"]
    assert parse_lrc("").lines == []


def test_lyrics_priority_and_read_only(env: dict[str, Any], tmp_path: Path) -> None:
    client, music, tracks = env["client"], env["music"], env["tracks"]
    url = f"/api/library/tracks/{tracks['a']['id']}/lyrics"
    tag = client.get(url).json()
    assert (tag["source"], tag["synced"], tag["lines"][0]["text"]) == ("tag", False, "Ligne é")
    lrc = music / "A.lrc"
    lrc.write_bytes("[00:01.00]Été".encode("cp1252"))
    before = {p: sha256_of(p) for p in music.iterdir()}
    found = client.get(url).json()
    assert (found["source"], found["synced"], found["lines"]) == ("lrc", True, [{"time": 1.0, "text": "Été"}])
    assert {p: sha256_of(p) for p in music.iterdir()} == before

    missing = client.get(f"/api/library/tracks/{tracks['c']['id']}/lyrics").json()
    assert missing["found"] is False and missing["lines"] == []
    secret = tmp_path.parent / "secret-hors-bibliotheque.txt"
    secret.write_text("secret")
    try:
        os.symlink(secret, music / "c.txt")
        escaped = client.get(f"/api/library/tracks/{tracks['c']['id']}/lyrics").json()
        assert escaped["found"] is False and "secret" not in str(escaped["lines"]) and escaped["warnings"]
    finally:
        secret.unlink()
    assert client.get("/api/library/tracks/99999/lyrics").status_code == 404


def test_replaygain_tags_album_coherence_and_cache(env: dict[str, Any]) -> None:
    client, tracks, music = env["client"], env["tracks"], env["music"]
    a = client.get(f"/api/library/tracks/{tracks['a']['id']}/replaygain").json()
    assert (a["track_gain_db"], a["track_peak"], a["album_gain_db"], a["album_peak"]) == (-6.5, 0.9, -5.0, 0.95)
    assert read_replaygain(str(music / "c.mp3")).empty
    album_url = f"/api/library/albums/{tracks['a']['album_id']}/replaygain"
    assert client.get(album_url).json()["coherent"] is True
    _tag(music / "b.mp3", album_gain="-9.00 dB", title_marker="changement de taille " * 200)
    assert client.get(album_url).json()["coherent"] is False  # the changed file was read again

    library = env["library"]
    library.config.update({"player": {"normalization": "album"}})
    assert library.decide_gain(tracks["a"]).reason == "album_incoherent"
    library.config.update({"player": {"normalization": "track"}})
    assert library.decide_gain(tracks["a"]).gain_db == -6.5
    assert library.decide_gain(tracks["c"]).reason == "no_tag"


def test_gain_decision_never_guesses_nor_clips() -> None:
    values = ReplayGain(track_gain_db=8.0, track_peak=0.5, album_gain_db=-4.0, album_peak=1.0)
    assert not decide_gain("off", values).applied
    limited = decide_gain("track", values)
    assert limited.limited and limited.gain_db == pytest.approx(6.02, abs=0.01)
    assert decide_gain("track", values, prevent_clipping=False).gain_db == 8.0
    assert decide_gain("track", ReplayGain(track_gain_db=5.0)).gain_db == 0.0  # unknown peak: no boost
    assert decide_gain("track", ReplayGain(track_gain_db=-5.0), preamp_db=2).gain_db == -3.0
    assert not decide_gain("track", ReplayGain()).applied
    assert not decide_gain("album", values, album_coherent=False).applied
    assert decide_gain("album", values, album_coherent=True).gain_db == -4.0


def test_artist_image_priority_and_custom_image_is_preserved(env: dict[str, Any]) -> None:
    client, tracks, music, library = env["client"], env["tracks"], env["music"], env["library"]
    url = f"/api/library/artists/{tracks['a']['artist_id']}/image"
    deduced = client.get(url)
    assert deduced.headers["x-image-source"] == "album" and deduced.content == JPEG
    assert client.get(url, headers={"If-None-Match": deduced.headers["etag"]}).status_code == 304
    assert client.get(f"/api/library/artists/{tracks['c']['artist_id']}/image").status_code == 404

    def put(data: bytes) -> int:
        return client.put(url, json={"content_base64": base64.b64encode(data).decode()}).status_code

    assert put(b"#!/bin/sh\n") == 400
    assert put(PNG) == 200
    library.artist_images.forget_deduced()
    library.start_scan(blocking=True, full_rebuild=True)
    custom = client.get(url)
    assert custom.headers["x-image-source"] == "custom" and custom.content == PNG
    assert client.delete(url).json()["removed"] is True
    assert client.get(url).headers["x-image-source"] == "album"

    folder = music / "Avec"
    folder.mkdir()
    shutil.copy(music / "a.mp3", folder / "z.mp3")
    (folder / "artist.png").write_bytes(PNG)
    library.start_scan(blocking=True)  # a new file makes the image be deduced again
    assert client.get(url).headers["x-image-source"] == "artist_file"


def test_migration_006_adds_tables_to_an_existing_database(env: dict[str, Any]) -> None:
    with sqlite3.connect(env["db"]) as conn:
        names = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert {"track_replaygain", "artist_images"} <= names

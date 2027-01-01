"""Phase 2A: M3U / M3U8 import and export (untrusted input, paths, encodings, order, duplicates)."""

from __future__ import annotations

import base64
import os
import unicodedata
from pathlib import Path
from typing import Any, Iterator

import pytest
from fastapi.testclient import TestClient

from backend.core import m3u
from backend.core.m3u import PlaylistFormatError, parse_m3u, render_m3u
from backend.main import create_app
from tests.conftest import generate_audio_file, sha256_of

# ---------------------------------------------------------------- pure parser


def test_parser_reads_extinf_comments_order_and_duplicates() -> None:
    doc = parse_m3u(
        "#EXTM3U\r\n#PLAYLIST:Été 1998\r\n# un commentaire\r\n\r\n"
        "#EXTINF:215,Étienne Daho - Ouverture\r\nA/été.mp3\r\n"
        '#EXTINF:-1 tvg-id="x, y" group=rock,Titre seul\r\nB/b b.flac\r\nA/été.mp3\r\n'.encode()
    )
    assert doc.name == "Été 1998" and doc.encoding == "utf-8"
    assert [e.path for e in doc.entries] == ["A/été.mp3", "B/b b.flac", "A/été.mp3"]
    first, second, third = doc.entries
    assert (first.duration, first.artist, first.title, first.line) == (215.0, "Étienne Daho", "Ouverture", 6)
    assert (second.duration, second.artist, second.title) == (None, None, "Titre seul")
    assert (third.duration, third.artist, third.title) == (None, None, None)  # EXTINF never leaks to the next entry


@pytest.mark.parametrize(
    ("raw", "path", "problem"),
    [
        ("file:///music/a%20b%C3%A9.mp3", "/music/a bé.mp3", None),
        ("file:///music/100%25 #1?.mp3", "/music/100% #1?.mp3", None),
        (r"C:\Musique\Daho\a.mp3", "C:/Musique/Daho/a.mp3", None),
        (r"Daho\a.mp3", "Daho/a.mp3", None),
        ("http://radio.example/stream", "http://radio.example/stream", "remote"),
        ("smb://nas/a.mp3", "smb://nas/a.mp3", "remote"),
        ("file://nas/share/a.mp3", "file://nas/share/a.mp3", "remote"),
        ("file:///a%00b.mp3", "", "invalid"),
        ("x" * 5000, "", "invalid"),
    ],
)
def test_entry_paths_are_normalized_as_plain_text(raw: str, path: str, problem: str | None) -> None:
    assert m3u.normalize_entry_path(raw) == (path, problem)


def test_encodings_and_malformed_content() -> None:
    assert parse_m3u(b"\xef\xbb\xbf" + "é.mp3".encode()).entries[0].path == "é.mp3"
    assert parse_m3u("é.mp3\n".encode("utf-16")).entries[0].path == "é.mp3"
    legacy = parse_m3u("é.mp3".encode("cp1252"))
    assert legacy.entries[0].path == "é.mp3" and legacy.encoding == "windows-1252" and legacy.warnings
    assert parse_m3u(b"").entries == []
    assert parse_m3u(b"#EXTINF:abc\na.mp3").entries[0].path == "a.mp3"
    for bad in (b"ID3\x00\x00\x01binary", b"\xff\xfe\x00", b"#EXTM3U\n#EXT-X-VERSION:3\nseg.ts"):
        with pytest.raises(PlaylistFormatError):
            parse_m3u(bad)
    with pytest.raises(PlaylistFormatError, match="volumineuse"):
        parse_m3u(b"a" * (m3u.MAX_PLAYLIST_BYTES + 1))
    with pytest.raises(PlaylistFormatError, match="longue"):
        parse_m3u(b"a.mp3\n" * (m3u.MAX_PLAYLIST_ENTRIES + 1))


def test_writer_cannot_be_tricked_into_extra_entries() -> None:
    content, skipped = render_m3u(
        "Nom\n/etc/passwd",
        [
            {"id": 1, "file_path": "/m/a.mp3", "title": "T\n/etc/shadow", "artist": "A\r\nB", "duration_seconds": 12.6},
            {"id": 2, "file_path": "/m/evil\n/etc/hosts.mp3", "title": "X"},
            {"id": 3, "file_path": "/m/#1.mp3", "title": "Dièse", "duration_seconds": None},
        ],
        relative_to="/m",
    )
    assert [t["id"] for t in skipped] == [2]
    assert [e.path for e in parse_m3u(content).entries] == ["a.mp3", "./#1.mp3"]
    assert "#EXTINF:13,A B - T /etc/shadow" in content.decode()


# ---------------------------------------------------------------- library + API


@pytest.fixture
def library(isolated_env: dict[str, Any]) -> Iterator[dict[str, Any]]:
    music: Path = isolated_env["music_dir"]
    files = {
        "ete": music / "Étienne" / "L'été à Paris" / "01 - Été.flac",
        "b": music / "Étienne" / "L'été à Paris" / "02 - Bleu nuit.mp3",
        "c1": music / "Alpha" / "Disque" / "01 - Intro.mp3",
        "c2": music / "Beta" / "Disque" / "01 - Intro.mp3",
    }
    generate_audio_file(files["ete"], title="Été", artist="Étienne", album="L'été à Paris")
    generate_audio_file(files["b"], title="Bleu nuit", artist="Étienne", album="L'été à Paris", duration=1.5)
    generate_audio_file(files["c1"], title="Intro", artist="Alpha")
    generate_audio_file(files["c2"], title="Intro", artist="Beta")
    app = create_app(
        config_path=isolated_env["config_path"], db_path=isolated_env["db_path"],
        preferred_engine="null", start_watcher=False,
    )
    with TestClient(app) as client:
        assert client.post("/api/locations", json={"path": str(music)}).status_code == 201
        app.state.services.library.start_scan(blocking=True)
        ids = {t["file_path"]: t["id"] for t in client.get("/api/library/tracks").json()["items"]}
        yield {
            "client": client, "music": music, "files": files,
            "ids": {k: ids[str(p.resolve())] for k, p in files.items()}, "tmp": music.parent,
        }


def _import(client: TestClient, text: str | bytes, **extra: Any) -> dict[str, Any]:
    data = text.encode() if isinstance(text, str) else text
    res = client.post(
        "/api/playlists/import",
        json={"content_base64": base64.b64encode(data).decode(), "filename": "liste.m3u8", "dry_run": False, **extra},
    )
    assert res.status_code == 200, res.text
    return res.json()


def _tracks(client: TestClient, playlist_id: int) -> list[int]:
    return [e["track"]["id"] for e in client.get(f"/api/playlists/{playlist_id}").json()["tracks"]]


def test_import_matches_absolute_relative_moved_and_tagged_entries_in_order(library: dict[str, Any]) -> None:
    ids, files = library["ids"], library["files"]
    report = _import(
        library["client"],
        "\n".join([
            "#EXTM3U",
            str(files["c2"]),  # absolute
            unicodedata.normalize("NFD", "Étienne/L'été à Paris/01 - Été.flac"),  # relative, decomposed accents
            r"D:\Vieux PC\alpha\disque\01 - INTRO.MP3",  # other computer: end of path decides
            "#EXTINF:2,Étienne - Bleu Nuit",
            "fichier-renomme.ogg",  # only the tags match
        ]),
    )
    assert report["unmatched_count"] == 0
    assert report["matched_by"] == {"absolute": 1, "relative": 1, "similar_path": 1, "tags": 1}
    assert _tracks(library["client"], report["playlist"]["id"]) == [ids["c2"], ids["ete"], ids["c1"], ids["b"]]


def test_import_reports_what_it_cannot_match_without_guessing(library: dict[str, Any]) -> None:
    report = _import(
        library["client"],
        "\n".join([
            "01 - Intro.mp3",  # two candidates: never guessed
            "/etc/passwd", "../../../../etc/shadow", "$(touch pwned).mp3", "http://radio.example/live",
            "#EXTINF:900,Étienne - Bleu nuit", "autre.mp3",  # right tags, wrong duration
            str(library["files"]["b"]),
        ]),
    )
    assert report["unmatched_by_reason"] == {"ambiguous": 1, "not_found": 4, "remote": 1}
    assert [u["line"] for u in report["unmatched"]] == [1, 2, 3, 4, 5, 7]
    assert report["unmatched"][-1]["label"] == "Étienne - Bleu nuit"
    assert _tracks(library["client"], report["playlist"]["id"]) == [library["ids"]["b"]]


def test_playlist_paths_are_never_opened(library: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    import builtins
    import os

    bait = library["tmp"] / "appat.mp3"
    bait.write_bytes(b"x")
    touched: list[str] = []
    for owner, attr in ((builtins, "open"), (os, "open"), (os, "stat"), (os, "lstat"), (os, "scandir")):
        original = getattr(owner, attr)

        def spy(path: Any, *args: Any, _original: Any = original, **kwargs: Any) -> Any:
            if "appat" in str(path):
                touched.append(str(path))
            return _original(path, *args, **kwargs)

        monkeypatch.setattr(owner, attr, spy)
    report = _import(library["client"], f"{bait}\nfile://{bait}\n{library['files']['b']}", base_dir=str(library["tmp"]))
    assert report["unmatched_count"] == 2 and touched == []


def test_import_duplicates_names_dry_run_and_empty(library: dict[str, Any]) -> None:
    client, b, c = library["client"], library["files"]["b"], library["files"]["c1"]
    text = f"#PLAYLIST:Ma liste\n{b}\n{c}\n{b}\n"
    preview = _import(client, text, dry_run=True)
    assert preview["playlist"] is None and preview["duplicates"] == 1 and preview["matched"] == 2
    assert client.get("/api/playlists").json()["items"] == []

    first, second = _import(client, text), _import(client, text, keep_duplicates=True)
    assert (first["name"], second["name"]) == ("Ma liste", "Ma liste (2)")
    assert len(_tracks(client, first["playlist"]["id"])) == 2
    assert _tracks(client, second["playlist"]["id"]) == [library["ids"][k] for k in ("b", "c1", "b")]
    counts = {p["name"]: p["track_count"] for p in client.get("/api/playlists").json()["items"]}
    assert counts == {"Ma liste": 2, "Ma liste (2)": 3}

    # Removing one occurrence keeps the other one.
    pid = second["playlist"]["id"]
    assert client.delete(f"/api/playlists/{pid}/entries/0").status_code == 200
    assert _tracks(client, pid) == [library["ids"]["c1"], library["ids"]["b"]]
    assert client.delete(f"/api/playlists/{pid}/entries/9").status_code == 404

    for body in ({"content_base64": ""}, {"content_base64": base64.b64encode(b"/nulle/part.mp3").decode()}):
        res = client.post("/api/playlists/import", json={**body, "filename": "x.m3u", "dry_run": False})
        assert res.status_code == 400 and "Aucune playlist n'a été créée" in res.json()["detail"]
    assert len(client.get("/api/playlists").json()["items"]) == 2


def test_import_from_a_local_path_and_rejected_requests(library: dict[str, Any]) -> None:
    client, tmp = library["client"], library["tmp"]
    folder = tmp / "Mes listes"
    folder.mkdir()
    source = folder / "été.m3u"
    source.write_bytes("../music/Étienne/L'été à Paris/02 - Bleu nuit.mp3".encode("cp1252"))
    res = client.post("/api/playlists/import", json={"path": str(source), "dry_run": False}).json()
    assert res["encoding"] == "windows-1252" and res["matched_by"] == {"relative": 1} and res["name"] == "été"

    secret = tmp / "secret.txt"
    secret.write_text("x")
    (tmp / "lien.m3u").symlink_to(secret)
    cases = [
        ({"path": str(secret)}, 400), ({"path": str(tmp / "lien.m3u")}, 400), ({"path": "relatif.m3u"}, 400),
        ({"path": str(tmp / "absent.m3u")}, 404), ({}, 400), ({"path": "a", "content_base64": ""}, 400),
        ({"content_base64": "pas du base64 !"}, 400), ({"content_base64": "", "filename": "virus.sh"}, 400),
        ({"content_base64": "", "filename": "a.m3u", "base_dir": "relatif"}, 400),
    ]
    for body, status in cases:
        res = client.post("/api/playlists/import", json=body)
        assert res.status_code == status, (body, res.text)


def test_export_round_trip_order_unicode_and_destination(library: dict[str, Any]) -> None:
    client, ids, tmp = library["client"], library["ids"], library["tmp"]
    hashes = {p: sha256_of(p) for p in library["files"].values()}
    pid = client.post("/api/playlists", json={"name": "Été / nuit: «1»"}).json()["id"]
    order = [ids["b"], ids["ete"], ids["c2"], ids["b"]]
    client.post(f"/api/playlists/{pid}/tracks", json={"track_ids": order})

    download = client.get(f"/api/playlists/{pid}/export?format=m3u")
    assert download.status_code == 200 and "filename*=UTF-8''" in download.headers["content-disposition"]
    assert [e.path for e in parse_m3u(download.content).entries][1] == str(library["files"]["ete"])

    out = tmp / "Exports été"
    out.mkdir()
    body = {"directory": str(out), "relative_paths": True}
    result = client.post(f"/api/playlists/{pid}/export", json=body).json()
    target = Path(result["path"])
    assert target.parent == out.resolve() and target.name == "Été _ nuit_ «1».m3u8" and result["exported"] == 4
    entries = parse_m3u(target.read_bytes()).entries
    assert entries[1].path == "../music/Étienne/L'été à Paris/01 - Été.flac"
    assert all((out / e.path).resolve().is_file() for e in entries)
    assert (entries[0].artist, entries[0].title) == ("Étienne", "Bleu nuit")

    assert client.post(f"/api/playlists/{pid}/export", json=body).status_code == 409
    assert client.post(f"/api/playlists/{pid}/export", json={**body, "overwrite": True}).status_code == 200
    assert [p.name for p in out.iterdir()] == [target.name]  # no temporary file left behind

    again = client.post(
        "/api/playlists/import", json={"path": str(target), "keep_duplicates": True, "dry_run": False}
    ).json()
    assert _tracks(client, again["playlist"]["id"]) == order
    assert {p: sha256_of(p) for p in hashes} == hashes


def test_export_refuses_bad_destinations(library: dict[str, Any]) -> None:
    client, tmp = library["client"], library["tmp"]
    pid = client.post("/api/playlists", json={"name": "P"}).json()["id"]
    (tmp / "ro").mkdir()
    (tmp / "ro").chmod(0o500)
    (tmp / "lien").mkdir()
    (tmp / "lien" / "P.m3u8").symlink_to(tmp / "cible")
    refused = ["/etc", "relatif", str(tmp / "absent"), str(tmp / "lien")]
    if os.geteuid() != 0:  # root (package build) may write in a read-only folder
        refused.append(str(tmp / "ro"))
    try:
        for directory in refused:
            res = client.post(f"/api/playlists/{pid}/export", json={"directory": directory, "overwrite": True})
            assert res.status_code == 400, (directory, res.text)
    finally:
        (tmp / "ro").chmod(0o700)
    assert not (tmp / "cible").exists()
    assert client.post("/api/playlists/999/export", json={"directory": str(tmp)}).status_code == 404
    assert client.get("/api/playlists/999/export").status_code == 404

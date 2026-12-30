"""Comprehensive tests for Musicotekor Culture (Chansonor catalog + local library matching)."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from backend.culture.importer import DEFAULT_CATALOG_PATH, FORBIDDEN_LYRICS_KEYS, import_chansonor_catalog
from backend.culture.matcher import run_library_matching
from backend.database.migrations.migrator import get_applied_versions
from backend.main import create_app
from tests.conftest import generate_audio_file, sha256_of


def _wait_scan_done(client: TestClient, timeout: float = 10.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        resp = client.get("/api/scanner/status")
        assert resp.status_code == 200
        if not resp.json()["scanner"]["running"]:
            return
        time.sleep(0.05)
    raise AssertionError("Scan did not finish in time")


def _make_app(isolated_env: dict[str, Any]):
    return create_app(
        config_path=isolated_env["config_path"],
        db_path=isolated_env["db_path"],
        preferred_engine="null",
        start_watcher=False,
    )


def _mini_catalog(overrides: dict[str, Any] | None = None) -> dict[str, Any]:
    data: dict[str, Any] = {
        "meta": {
            "source_project": "Chansonor-Test",
            "source_url": "https://chansonor.swinux.ch/",
        },
        "artists": [
            {
                "id": "brel",
                "name": "Jacques Brel",
                "years": "1953-1977",
                "region": "Belgique",
                "styles": ["Chanson française"],
                "tagline": "Poète et interprète belge",
                "wikidata_id": "Q1618",
                "images": [
                    {
                        "url": "https://upload.wikimedia.org/wikipedia/commons/example_brel.jpg",
                        "thumbnail_url": "https://upload.wikimedia.org/wikipedia/commons/thumb/example_brel.jpg",
                        "alt": "Portrait Jacques Brel",
                        "source": "Wikimedia",
                        "author": "Auteur Libre",
                        "credit": "Wikimedia",
                        "license": "CC BY-SA 4.0",
                        "license_url": "https://creativecommons.org/licenses/by-sa/4.0/",
                        "source_url": "https://commons.wikimedia.org/wiki/File:Example.jpg",
                        "retrieved_at": "2026-01-01",
                    }
                ],
            },
            {
                "id": "piaf",
                "name": "Édith Piaf",
                "years": "1935-1963",
                "region": "France",
                "styles": ["Chanson réaliste"],
                "images": [],
            },
            {
                "id": "bad_artist",
                "name": "",
            },
        ],
        "albums": [
            {
                "id": "alb_brel_1",
                "title": "Les Marquises",
                "artist": "Jacques Brel",
                "year": 1977,
                "format": "Album studio",
                "tracks_count": 12,
                "cover": {
                    "url": "https://is1-ssl.mzstatic.com/image/thumb/cover.jpg",
                    "source": "iTunes",
                },
            }
        ],
        "songs": [
            {
                "id": "ne_me_quitte_pas",
                "title": "Ne me quitte pas",
                "artist": "Jacques Brel",
                "album": "Les Marquises",
                "year": 1959,
                "duration": "3:51",
                "style": "Chanson française",
                "story": "Écrite en 1959 à Paris.",
                "lyrics": "DO NOT IMPORT PROTECTED LYRICS",
                "paroles": "NE JAMAIS IMPORTER",
                "analysis": {
                    "is_curated": True,
                    "message": "Supplique amoureuse et poétique.",
                    "themes": ["Amour", "Séparation"],
                    "verse_summaries": [{"label": "Ouverture", "summary": "Promesses d'attachement"}],
                    "metaphors": ["La pluie et l'ombre"],
                    "historical_context": "Créée aux Trois Baudets.",
                    "personal_interpretation": "Interprétation sobre.",
                },
            },
            {
                "id": "les_marquises_song",
                "title": "Les Marquises",
                "artist": "Jacques Brel",
                "album": "Les Marquises",
                "year": 1977,
                "duration": "3:53",
                "style": "Chanson française",
                "story": "Dernier album studio.",
            },
            {
                "id": "vie_en_rose",
                "title": "La Vie en rose",
                "artist": "Édith Piaf",
                "year": 1946,
                "style": "Chanson réaliste",
                "story": "Classique de la chanson française.",
            },
            {
                "id": "bad_song",
                "title": "",
                "artist": "Inconnu",
            },
        ],
        "encyclopedia_articles": [
            {
                "id": "art_chanson",
                "title": "La grande chanson francophone",
                "subtitle": "Un panorama historique",
                "category": "Histoire",
                "period": "1945-1980",
                "relatedArtistIds": ["brel", "piaf"],
                "relatedSongIds": ["ne_me_quitte_pas"],
                "relatedAlbumIds": ["alb_brel_1"],
                "sections": [{"title": "Origines", "content": "Cabarets parisiens d'après-guerre."}],
                "sources": [{"label": "BnF", "url": "https://gallica.bnf.fr"}],
            }
        ],
        "glossary_terms": [
            {
                "id": "g_rive_gauche",
                "term": "Rive gauche",
                "category": "Courants",
                "definition": "Mouvement de chanson poétique des années 1950.",
            }
        ],
        "timeline_events": [
            {
                "id": "tl_1959",
                "year": 1959,
                "period": "Années 1950",
                "category": "Chansons",
                "title": "Création de Ne me quitte pas",
            }
        ],
        "guided_paths": [
            {
                "id": "path_1",
                "title": "Chefs-d'œuvre intemporels",
                "themeLabel": "Découverte",
                "steps": [{"title": "Étape 1", "summary": "Commencer par Jacques Brel."}],
            }
        ],
        "collections": [
            {
                "id": "col_1",
                "title": "Classiques 1950-1970",
                "subtitle": "Repères essentiels",
            }
        ],
    }
    if overrides:
        data.update(overrides)
    return data


def test_real_chansonor_catalog_import_and_idempotency(isolated_env: dict[str, Any]) -> None:
    assert DEFAULT_CATALOG_PATH.is_file(), "Snapshot chansonor_catalog.json manquant"

    raw_text = DEFAULT_CATALOG_PATH.read_text(encoding="utf-8")
    raw_data = json.loads(raw_text)
    assert len(raw_data.get("artists", [])) >= 500
    assert len(raw_data.get("songs", [])) >= 800

    # Verify zero forbidden lyrics fields in snapshot.
    def _scan_keys(obj: Any) -> None:
        if isinstance(obj, dict):
            for k, v in obj.items():
                assert k not in FORBIDDEN_LYRICS_KEYS, f"Clé interdite trouvée: {k}"
                _scan_keys(v)
        elif isinstance(obj, list):
            for item in obj:
                _scan_keys(item)

    _scan_keys(raw_data)

    app = _make_app(isolated_env)
    with TestClient(app) as client:
        versions = get_applied_versions(app.state.services.library.db.engine)
        assert 3 in versions

        # Initial import via API.
        resp1 = client.post("/api/culture/import", json={"run_matching": True})
        assert resp1.status_code == 200
        totals1 = resp1.json()["import"]["totals"]
        assert totals1["inserted"] > 1500

        stats = client.get("/api/culture/stats").json()
        assert stats["catalog_loaded"] is True
        assert stats["artists"] == 577
        assert stats["albums"] == 397
        assert stats["songs"] == 870
        assert stats["songs_with_analysis"] == 53
        assert stats["articles"] == 13
        assert stats["glossary_terms"] == 27
        assert stats["timeline_events"] == 21
        assert stats["guided_paths"] == 4
        assert stats["collections"] == 5
        assert stats["media_records"] > 0
        assert stats["reusable_media_records"] > 0
        assert stats["last_import"] is not None

        # Second import must be strictly idempotent.
        resp2 = client.post("/api/culture/import", json={"run_matching": False})
        assert resp2.status_code == 200
        totals2 = resp2.json()["import"]["totals"]
        assert totals2["inserted"] == 0
        assert totals2["updated"] == 0
        assert totals2["unchanged"] > 1500

        # Ensure personal library remains completely untouched.
        lib_stats = client.get("/api/library/stats").json()
        assert lib_stats["total_tracks"] == 0
        assert lib_stats["total_playlists"] == 0
        assert lib_stats["total_favorites"] == 0

        # Transversal search endpoint works.
        search = client.get("/api/culture/search", params={"q": "Brel", "limit": 5}).json()
        assert len(search["artists"]) >= 1
        assert any("Brel" in a["name"] for a in search["artists"])


def test_import_updates_rejected_media_rights_and_no_lyrics(isolated_env: dict[str, Any]) -> None:
    app = _make_app(isolated_env)
    with TestClient(app) as client:
        db = app.state.services.library.db

        r1 = import_chansonor_catalog(db, payload_override=_mini_catalog())
        assert r1["totals"]["inserted"] > 0
        assert r1["totals"]["rejected"] >= 2  # bad_artist + bad_song

        # Verify media rights: Wikimedia CC BY-SA 4.0 is reusable_offline=True, iTunes cover is False.
        artists = client.get("/api/culture/artists", params={"search": "Brel"}).json()["items"]
        assert len(artists) == 1
        brel_detail = client.get(f"/api/culture/artists/{artists[0]['id']}").json()
        assert brel_detail["image"] is not None
        assert brel_detail["image"]["reusable_offline"] is True
        assert brel_detail["image"]["license"] == "CC BY-SA 4.0"
        assert brel_detail["image"]["author"] == "Auteur Libre"

        albums = client.get("/api/culture/albums", params={"search": "Marquises"}).json()["items"]
        assert len(albums) == 1
        assert albums[0]["image"] is not None
        assert albums[0]["image"]["reusable_offline"] is False

        # Verify missing image gracefully handled (Piaf).
        piaf = client.get("/api/culture/artists", params={"search": "Piaf"}).json()["items"][0]
        assert piaf["image"] is None

        # Verify forbidden lyrics were stripped and never exposed.
        songs = client.get("/api/culture/songs", params={"search": "Ne me quitte pas"}).json()["items"]
        assert len(songs) == 1
        detail = client.get(f"/api/culture/songs/{songs[0]['id']}").json()
        serialized = json.dumps(detail, ensure_ascii=False)
        assert "DO NOT IMPORT PROTECTED LYRICS" not in serialized
        assert "NE JAMAIS IMPORTER" not in serialized
        assert detail["analysis"]["message"] == "Supplique amoureuse et poétique."
        assert detail["has_local"] is False

        # Modify one item and re-import -> detects update, leaves others unchanged.
        modified = _mini_catalog()
        modified["songs"][0]["story"] = "Écrite en 1959 à Paris (édition révisée)."
        r2 = import_chansonor_catalog(db, payload_override=modified)
        assert r2["totals"]["inserted"] == 0
        assert r2["totals"]["updated"] == 1
        assert r2["totals"]["unchanged"] >= 6

        # Article cross-links resolved to internal DB IDs.
        articles = client.get("/api/culture/articles").json()["items"]
        assert len(articles) == 1
        assert len(articles[0]["related_artists"]) == 2
        assert len(articles[0]["related_songs"]) == 1
        assert len(articles[0]["related_albums"]) == 1


def test_matching_versions_ambiguity_manual_override_and_playback(isolated_env: dict[str, Any]) -> None:
    music_dir: Path = isolated_env["music_dir"]

    # Studio version (exact match)
    f_studio = generate_audio_file(
        music_dir / "Brel" / "Les Marquises" / "01 - Ne me quitte pas.mp3",
        title="Ne me quitte pas",
        artist="Jacques Brel",
        album="Les Marquises",
        year="1959",
    )
    # Live version (multiple local versions for the same cultural song)
    f_live = generate_audio_file(
        music_dir / "Brel" / "Olympia" / "02 - Ne me quitte pas (Live).flac",
        title="Ne me quitte pas (Live)",
        artist="Jacques Brel",
        album="Olympia 64",
        year="1964",
    )
    # Accent-insensitive artist/title match
    f_accent = generate_audio_file(
        music_dir / "Piaf" / "BestOf" / "03 - Vie en rose.mp3",
        title="Vie en rose",
        artist="Edith Piaf",
        album="Anthologie",
    )
    # Ambiguous match: same title, different artist
    f_ambig = generate_audio_file(
        music_dir / "Autres" / "Reprises" / "04 - Ne me quitte pas.mp3",
        title="Ne me quitte pas",
        artist="Artiste Inconnu",
        album="Soirée",
    )

    hash_studio_before = sha256_of(f_studio)
    hash_live_before = sha256_of(f_live)
    hash_accent_before = sha256_of(f_accent)
    hash_ambig_before = sha256_of(f_ambig)

    app = _make_app(isolated_env)
    with TestClient(app) as client:
        # 1. Index local files.
        assert client.post("/api/locations", json={"path": str(music_dir), "watch_enabled": False}).status_code == 201
        assert client.post("/api/scanner/start").status_code == 200
        _wait_scan_done(client)

        # 2. Import mini catalog and run matching.
        db = app.state.services.library.db
        import_chansonor_catalog(db, payload_override=_mini_catalog())
        match_stats = client.post("/api/culture/matches/run").json()
        assert match_stats["track_certain"] >= 1
        assert match_stats["track_ambiguous"] >= 1

        # 3. Song detail shows BOTH studio & live versions without merging tracks,
        #    and keeps ambiguous match SEPARATE (never auto-validated).
        song_nmqp = client.get("/api/culture/songs", params={"search": "Ne me quitte pas"}).json()["items"][0]
        detail_nmqp = client.get(f"/api/culture/songs/{song_nmqp['id']}").json()
        assert detail_nmqp["has_local"] is True
        local_titles = {m["track"]["title"] for m in detail_nmqp["local_matches"]}
        assert "Ne me quitte pas" in local_titles
        assert "Ne me quitte pas (Live)" in local_titles
        assert len({m["track"]["id"] for m in detail_nmqp["local_matches"]}) == 2

        live_match = next(m for m in detail_nmqp["local_matches"] if "Live" in m["track"]["title"])
        assert live_match["version_label"] is not None

        # Ambiguous track is NOT in local_matches; it is in ambiguous_matches.
        assert "Artiste Inconnu" not in {m["track"]["artist"] for m in detail_nmqp["local_matches"]}
        ambig_matches = detail_nmqp["ambiguous_matches"]
        assert len(ambig_matches) == 1
        assert ambig_matches[0]["track"]["artist"] == "Artiste Inconnu"
        ambig_link_id = ambig_matches[0]["link_id"]

        # 4. Accent-insensitive match for Édith Piaf / La Vie en rose.
        song_piaf = client.get("/api/culture/songs", params={"search": "La Vie en rose"}).json()["items"][0]
        detail_piaf = client.get(f"/api/culture/songs/{song_piaf['id']}").json()
        assert detail_piaf["has_local"] is True

        # 5. Album partial ownership (1 of 2 songs owned -> local_owned_count == 1).
        album = client.get("/api/culture/albums", params={"search": "Marquises"}).json()["items"][0]
        album_detail = client.get(f"/api/culture/albums/{album['id']}").json()
        assert album_detail["song_count"] == 2
        assert album_detail["local_owned_count"] == 1
        assert len(album_detail["playable_tracks"]) >= 1

        # 6. Direct playback of a linked local track via existing /api/player/play endpoint.
        playable_id = detail_nmqp["local_matches"][0]["track"]["id"]
        play_resp = client.post("/api/player/play", json={"track_id": playable_id, "queue_ids": [playable_id]})
        assert play_resp.status_code == 200
        assert play_resp.json()["state"] == "playing"

        # 7. Manually reject ambiguous link and verify it persists after re-running matcher.
        patch_resp = client.patch(
            f"/api/culture/matches/{ambig_link_id}",
            json={"confidence_level": "manual_rejected", "notes": "Pas la même interprétation"},
        )
        assert patch_resp.status_code == 200
        assert patch_resp.json()["confidence_level"] == "manual_rejected"

        run_library_matching(db)
        detail_after = client.get(f"/api/culture/songs/{song_nmqp['id']}").json()
        assert detail_after["ambiguous_matches"] == []
        rejected_rows = client.get("/api/culture/matches", params={"confidence": "manual_rejected"}).json()["items"]
        assert any(r["id"] == ambig_link_id for r in rejected_rows)

        # 8. Confirm zero modification to source audio files.
        assert sha256_of(f_studio) == hash_studio_before
        assert sha256_of(f_live) == hash_live_before
        assert sha256_of(f_accent) == hash_accent_before
        assert sha256_of(f_ambig) == hash_ambig_before

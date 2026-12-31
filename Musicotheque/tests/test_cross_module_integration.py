"""Raccordements Core ↔ Culture ↔ Discovery : parcours utilisateur de bout en bout.

Scénarios (cadrage de la mission de stabilisation, objectif 4) :
- A : depuis une fiche Culture → lecture par le lecteur Core → écoute enregistrée par Discovery.
- B : depuis une radio Discovery → file d'attente Core → suivant → historique.
- C : depuis la bibliothèque Core → informations Culture retrouvées, données distinctes.
- D : données incomplètes (sans correspondance, sans pochette, fichier disparu, historique vide).
+ persistance de tout cela après redémarrage (régression du bug `write=True`).

Toutes les lectures passent par le lecteur Core (moteur `null`, qui avance en temps réel).
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from backend.culture.importer import import_chansonor_catalog
from tests.conftest import generate_audio_file
from tests.test_discovery_module import _make_app, _mini_catalog, _wait_scan_done


def _seed(client: TestClient, music_dir: Path) -> dict[str, dict[str, Any]]:
    """Bibliothèque de test : deux titres présents dans le catalogue Culture, un absent."""
    generate_audio_file(
        music_dir / "brel_nmqp.mp3",
        title="Ne me quitte pas",
        artist="Jacques Brel",
        album="Les Marquises",
        genre="Chanson française",
        year="1959",
        duration_sec=1.5,
    )
    generate_audio_file(
        music_dir / "barbara_aigle.mp3",
        title="L'Aigle noir",
        artist="Barbara",
        album="L'Aigle noir",
        genre="Chanson française",
        year="1970",
        duration_sec=1.5,
    )
    generate_audio_file(
        music_dir / "inconnu.mp3",
        title="Morceau maison",
        artist="Groupe local",
        album="Démo",
        genre="Rock",
        year="2001",
        duration_sec=1.5,
    )
    assert client.post("/api/locations", json={"path": str(music_dir), "label": "Test"}).status_code == 201
    assert client.post("/api/scanner/start", json={}).status_code == 200
    _wait_scan_done(client)
    items = client.get("/api/library/tracks").json()["items"]
    by_artist = {t["artist"]: t for t in items}
    assert set(by_artist) == {"Jacques Brel", "Barbara", "Groupe local"}
    return by_artist


def _import_catalog(app, tmp: Path, client: TestClient) -> None:
    cat = tmp / "mini_chansonor.json"
    cat.write_text(json.dumps(_mini_catalog(), ensure_ascii=False), encoding="utf-8")
    import_chansonor_catalog(app.state.services.library.db, cat)
    assert client.post("/api/culture/matches/run").status_code == 200


def _history(client: TestClient) -> list[dict[str, Any]]:
    res = client.get("/api/discovery/history", params={"limit": 100})
    assert res.status_code == 200
    return res.json()["items"]


def _wait_until(predicate, timeout: float = 6.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(0.1)
    raise AssertionError("Condition non atteinte à temps")


def test_scenario_a_culture_to_core_to_discovery(isolated_env: dict[str, Any]) -> None:
    app = _make_app(isolated_env)
    with TestClient(app) as client:
        tracks = _seed(client, isolated_env["music_dir"])
        _import_catalog(app, isolated_env["root"], client)

        # 1-3. Fiche Culture : la chanson connaît sa version locale.
        songs = client.get("/api/culture/songs", params={"search": "Ne me quitte pas"}).json()["items"]
        assert songs, "La chanson doit exister dans le catalogue Culture"
        detail = client.get(f"/api/culture/songs/{songs[0]['id']}").json()
        local_ids = [m["track"]["id"] for m in detail["local_matches"]]
        assert tracks["Jacques Brel"]["id"] in local_ids

        # 4-5. Lecture via le lecteur Core (même appel que l'interface Culture).
        res = client.post(
            "/api/player/play",
            json={"track_id": tracks["Jacques Brel"]["id"], "source": "culture_discovery"},
        )
        assert res.status_code == 200, res.text
        status = client.get("/api/player/status").json()
        assert status["current_track"]["id"] == tracks["Jacques Brel"]["id"]

        # 6. Fin réelle de la piste → une seule écoute, complète, source Culture.
        _wait_until(lambda: len(_history(client)) == 1)
        time.sleep(0.5)  # aucune écoute en double ne doit apparaître
        hist = _history(client)
        assert len(hist) == 1
        entry = hist[0]
        assert entry["track"]["id"] == tracks["Jacques Brel"]["id"]
        assert entry["source"] == "culture_discovery"
        assert entry["status"] == "completed"
        assert entry["is_significant"] is True


def test_scenario_b_radio_queue_next_and_history(isolated_env: dict[str, Any]) -> None:
    app = _make_app(isolated_env)
    with TestClient(app) as client:
        tracks = _seed(client, isolated_env["music_dir"])
        _import_catalog(app, isolated_env["root"], client)

        radio = client.post(
            "/api/discovery/radios",
            json={"radio_type": "style", "seed": {"style": "Chanson française"}, "limit": 10},
        )
        assert radio.status_code == 201, radio.text
        radio_tracks = radio.json()["tracks"]
        assert radio_tracks, "La radio doit proposer des morceaux"
        # Uniquement des pistes réellement disponibles dans la bibliothèque.
        assert all(t["availability"] == "present" for t in radio_tracks)
        ids = [t["id"] for t in radio_tracks]

        # Mettre en file d'attente n'est pas une écoute.
        assert client.post("/api/player/queue/add", json={"track_ids": ids}).status_code == 200
        assert _history(client) == []
        assert client.post("/api/player/queue/clear").status_code == 200

        # Lancer la radio via le lecteur Core.
        assert client.post("/api/player/play", json={"queue_ids": ids, "start_index": 0, "source": "radio"}).status_code == 200
        queue = client.get("/api/player/queue").json()
        assert queue["items"] == ids
        assert [t["id"] for t in queue["tracks"]] == ids

        # Suivant immédiat : écoute brève → enregistrée comme non significative, pas comptée en stats.
        if len(ids) > 1:
            assert client.post("/api/player/next").status_code == 200
            assert client.get("/api/player/status").json()["current_track"]["id"] == ids[1]
            _wait_until(lambda: len(_history(client)) >= 1)
            first = [h for h in _history(client) if h["track"]["id"] == ids[0]]
            assert len(first) == 1
            assert first[0]["source"] == "radio"
            assert first[0]["is_significant"] is False

        stats = client.get("/api/discovery/stats").json()
        assert isinstance(stats, dict)


def test_scenario_c_library_track_finds_culture_without_mixing_data(isolated_env: dict[str, Any]) -> None:
    app = _make_app(isolated_env)
    with TestClient(app) as client:
        tracks = _seed(client, isolated_env["music_dir"])
        _import_catalog(app, isolated_env["root"], client)
        brel = tracks["Jacques Brel"]

        assert client.post("/api/player/play", json={"track_id": brel["id"], "source": "library"}).status_code == 200

        # Les informations Culture sont retrouvées à partir du titre local (recherche transversale).
        found = client.get("/api/culture/search", params={"q": brel["title"]}).json()
        assert any(s["title"] == "Ne me quitte pas" for s in found["songs"])

        # Données distinctes : la piste Core ne porte que des métadonnées locales…
        core_track = client.get(f"/api/library/tracks/{brel['id']}").json()
        for editorial_key in ("analysis", "historical_context", "reprises", "local_matches"):
            assert editorial_key not in core_track
        assert core_track["genre"] == "Chanson française"  # tag local, non remplacé par le catalogue
        # … et la fiche Culture garde ses données éditoriales propres.
        song = next(s for s in found["songs"] if s["title"] == "Ne me quitte pas")
        song_detail = client.get(f"/api/culture/songs/{song['id']}").json()
        assert "analysis" in song_detail and "file_path" not in song_detail

        _wait_until(lambda: len(_history(client)) == 1)
        assert _history(client)[0]["source"] == "library"


def test_scenario_d_incomplete_data_stays_usable(isolated_env: dict[str, Any]) -> None:
    app = _make_app(isolated_env)
    with TestClient(app) as client:
        # Discovery avec historique vide et bibliothèque vide.
        assert client.get("/api/discovery/home").status_code == 200
        assert client.get("/api/discovery/stats").status_code == 200
        assert client.get("/api/discovery/recommendations").status_code == 200
        assert _history(client) == []

        tracks = _seed(client, isolated_env["music_dir"])
        _import_catalog(app, isolated_env["root"], client)
        local_only = tracks["Groupe local"]

        # Morceau sans correspondance Culture : lisible, aucune correspondance imposée.
        assert client.get("/api/culture/search", params={"q": "Morceau maison"}).json()["songs"] == []
        assert client.post("/api/player/play", json={"track_id": local_only["id"]}).status_code == 200
        assert client.post("/api/player/stop").status_code == 200

        # Album sans pochette : 404 explicite, le détail reste disponible.
        album_id = local_only["album_id"]
        assert client.get(f"/api/library/albums/{album_id}/cover").status_code == 404
        assert client.get(f"/api/library/albums/{album_id}").status_code == 200

        # Playlist dont un fichier a disparu.
        pl = client.post("/api/playlists", json={"name": "Avec trou"}).json()
        assert client.post(f"/api/playlists/{pl['id']}/tracks", json={"track_ids": [local_only["id"]]}).status_code in (200, 201)
        (isolated_env["music_dir"] / "inconnu.mp3").unlink()
        assert client.post("/api/scanner/start", json={}).status_code == 200
        _wait_scan_done(client)
        pl_detail = client.get(f"/api/playlists/{pl['id']}")
        assert pl_detail.status_code == 200
        gone = [e["track"] for e in pl_detail.json()["tracks"] if e["track"]["id"] == local_only["id"]]
        assert gone and gone[0]["availability"] == "missing"
        play_gone = client.post("/api/player/play", json={"track_id": local_only["id"]})
        assert 400 <= play_gone.status_code < 500
        assert play_gone.json().get("detail")

        # Radio sans données Culture pertinentes : repli sur les métadonnées locales, pas d'erreur.
        radio = client.post("/api/discovery/radios", json={"radio_type": "style", "seed": {"style": "Rock"}, "limit": 5})
        assert radio.status_code in (201, 400)
        if radio.status_code == 201:
            assert all(t["availability"] == "present" for t in radio.json()["tracks"])


def test_culture_and_discovery_data_survive_restart(isolated_env: dict[str, Any]) -> None:
    app = _make_app(isolated_env)
    with TestClient(app) as client:
        tracks = _seed(client, isolated_env["music_dir"])
        _import_catalog(app, isolated_env["root"], client)
        matches_before = client.get("/api/culture/matches", params={"confidence": "all", "limit": 200}).json()["total"]
        assert matches_before >= 2

        hist = client.post(
            "/api/discovery/history",
            json={"track_id": tracks["Barbara"]["id"], "listened_seconds": 1.5, "source": "library", "status": "completed"},
        )
        assert hist.status_code == 201, hist.text
        sp = client.post(
            "/api/discovery/smart-playlists",
            json={"name": "Années 70 (test)", "rules": {"year_min": 1970, "year_max": 1979}},
        )
        assert sp.status_code == 201, sp.text
        radio = client.post("/api/discovery/radios", json={"radio_type": "style", "seed": {"style": "Chanson française"}})
        assert radio.status_code == 201
        prefs = client.put(f"/api/discovery/tracks/{tracks['Barbara']['id']}/prefs", json={"rating": 5})
        assert prefs.status_code == 200, prefs.text

    # Redémarrage : nouvelle application sur la même base.
    app2 = _make_app(isolated_env)
    with TestClient(app2) as client2:
        assert client2.get("/api/culture/stats").json()["catalog_loaded"] is True
        assert client2.get("/api/culture/matches", params={"confidence": "all", "limit": 200}).json()["total"] == matches_before
        assert len(_history(client2)) == 1
        names = [p["name"] for p in client2.get("/api/discovery/smart-playlists").json()["items"]]
        assert "Années 70 (test)" in names
        assert client2.get("/api/discovery/radios").json()["items"]
        assert client2.get(f"/api/discovery/tracks/{tracks['Barbara']['id']}/prefs").json()["rating"] == 5


def test_blind_test_exception_does_not_touch_core_player_or_history(isolated_env: dict[str, Any]) -> None:
    """Exception documentée (décision du 31/12/2026) : le blind test lit ses extraits dans le
    navigateur (`<audio>` + `/stream`), hors du lecteur Core. En contrepartie, il ne doit
    modifier ni la lecture en cours, ni la file d'attente, ni l'historique, ni les compteurs.
    """
    app = _make_app(isolated_env)
    with TestClient(app) as client:
        tracks = _seed(client, isolated_env["music_dir"])
        ids = [t["id"] for t in tracks.values()]

        # L'utilisateur écoute quelque chose avec le lecteur Core, puis met en pause.
        assert client.post("/api/player/play", json={"queue_ids": ids, "start_index": 1}).status_code == 200
        assert client.post("/api/player/pause").status_code == 200
        status_before = client.get("/api/player/status").json()
        queue_before = client.get("/api/player/queue").json()["items"]
        counts_before = {t["id"]: t["play_count"] for t in client.get("/api/library/tracks").json()["items"]}
        history_before = len(_history(client))

        game = client.get("/api/discovery/games/blind-test", params={"count": 3, "clip_seconds": 5})
        assert game.status_code == 200, game.text
        rounds = game.json()["rounds"]
        assert rounds, "Le blind test doit proposer des extraits de la bibliothèque locale"
        for rnd in rounds:
            assert rnd["track_id"] in ids  # uniquement des fichiers locaux
            assert rnd["stream_url"] == f"/api/library/tracks/{rnd['track_id']}/stream"
            # Ce que fait l'élément <audio> : lecture HTTP Range, en lecture seule.
            clip = client.get(rnd["stream_url"], headers={"Range": "bytes=0-1023"})
            assert clip.status_code == 206
            check = client.post(
                "/api/discovery/games/blind-test/check",
                json={"track_id": rnd["track_id"], "mode": "title", "answer": "réponse au hasard"},
            )
            assert check.status_code == 200, check.text

        status_after = client.get("/api/player/status").json()
        assert status_after["current_track"]["id"] == status_before["current_track"]["id"]
        assert status_after["state"] == status_before["state"]
        assert client.get("/api/player/queue").json()["items"] == queue_before
        assert len(_history(client)) == history_before
        counts_after = {t["id"]: t["play_count"] for t in client.get("/api/library/tracks").json()["items"]}
        assert counts_after == counts_before

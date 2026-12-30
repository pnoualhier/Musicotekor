"""Comprehensive tests for Musicotekor Discovery (history, stats, smart playlists, radios, recommendations, games)."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import text

from backend.culture.importer import import_chansonor_catalog
from backend.database.migrations.migrator import get_applied_versions
from backend.discovery.history import compute_session_flags
from backend.main import create_app
from tests.conftest import generate_audio_file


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


def _mini_catalog() -> dict[str, Any]:
    return {
        "meta": {"source_project": "Chansonor-Discovery-Test"},
        "artists": [
            {
                "id": "brel",
                "name": "Jacques Brel",
                "region": "Belgique",
                "styles": ["Chanson française"],
                "tagline": "Poète belge",
                "images": [],
            },
            {
                "id": "barbara",
                "name": "Barbara",
                "region": "France",
                "styles": ["Chanson française"],
                "tagline": "Dame en noir",
                "images": [],
            },
            {
                "id": "brassens",
                "name": "Georges Brassens",
                "region": "France",
                "styles": ["Chanson française"],
                "tagline": "Poète sétois",
                "images": [],
            },
            {
                "id": "ferre",
                "name": "Léo Ferré",
                "region": "Monaco",
                "styles": ["Chanson poétique"],
                "images": [],
            },
        ],
        "albums": [
            {"id": "alb1", "title": "Les Marquises", "artist": "Jacques Brel", "year": 1977, "mood": "mélancolique"},
            {"id": "alb2", "title": "L'Aigle noir", "artist": "Barbara", "year": 1970, "mood": "poétique"},
            {"id": "alb3", "title": "Les Copains d'abord", "artist": "Georges Brassens", "year": 1964},
            {"id": "alb4", "title": "Amour Anarchie", "artist": "Léo Ferré", "year": 1970},
        ],
        "songs": [
            {"id": "s1", "title": "Ne me quitte pas", "artist": "Jacques Brel", "album": "Les Marquises", "year": 1959, "style": "Chanson française"},
            {"id": "s2", "title": "L'Aigle noir", "artist": "Barbara", "album": "L'Aigle noir", "year": 1970, "style": "Chanson française"},
            {"id": "s3", "title": "Les Copains d'abord", "artist": "Georges Brassens", "album": "Les Copains d'abord", "year": 1964, "style": "Chanson française"},
            {"id": "s4", "title": "Avec le temps", "artist": "Léo Ferré", "album": "Amour Anarchie", "year": 1971, "style": "Chanson poétique"},
        ],
        "encyclopedia_articles": [
            {
                "id": "art_poetes",
                "title": "Les poètes de la chanson",
                "summary": "Article test reliant Brel et Barbara.",
                "related_artist_ids": ["brel", "barbara"],
            }
        ],
        "glossary_terms": [],
        "timeline_events": [
            {"id": "ev1", "year": 1959, "title": "Création de Ne me quitte pas"},
            {"id": "ev2", "year": 1964, "title": "Parution de Les Copains d'abord"},
            {"id": "ev3", "year": 1970, "title": "Parution de L'Aigle noir"},
            {"id": "ev4", "year": 1971, "title": "Sortie d'Avec le temps"},
        ],
        "guided_paths": [],
        "collections": [],
    }


def _seed_library(client: TestClient, music_dir: Path) -> list[dict[str, Any]]:
    generate_audio_file(
        music_dir / "brel_nmqp.mp3",
        title="Ne me quitte pas",
        artist="Jacques Brel",
        album="Les Marquises",
        genre="Chanson française",
        year="1959",
        duration_sec=12.0,
    )
    generate_audio_file(
        music_dir / "barbara_aigle.mp3",
        title="L'Aigle noir",
        artist="Barbara",
        album="L'Aigle noir",
        genre="Chanson française",
        year="1970",
        duration_sec=15.0,
    )
    generate_audio_file(
        music_dir / "inst_calm.mp3",
        title="Prélude instrumental",
        artist="Piano Solo",
        album="Calme nocturne",
        genre="Classique",
        year="1985",
        duration_sec=10.0,
    )
    resp = client.post("/api/locations", json={"path": str(music_dir), "label": "Test"})
    assert resp.status_code == 201
    assert client.post("/api/scanner/start", json={}).status_code == 200
    _wait_scan_done(client)
    tracks_resp = client.get("/api/library/tracks")
    assert tracks_resp.status_code == 200
    return tracks_resp.json()["items"]


def test_session_significance_rules() -> None:
    sig_ok, status_ok = compute_session_flags(45.0, 180.0)
    assert sig_ok is True
    assert status_ok == "interrupted"

    sig_short_skip, status_skip = compute_session_flags(2.0, 180.0)
    assert sig_short_skip is False
    assert status_skip == "skipped"

    sig_half_short_track, status_comp = compute_session_flags(9.0, 10.0)
    assert sig_half_short_track is True
    assert status_comp == "completed"


def test_discovery_empty_library_and_migration_idempotence(isolated_env: dict[str, Any]) -> None:
    app = _make_app(isolated_env)
    with TestClient(app) as client:
        assert 4 in get_applied_versions(app.state.services.library.db.engine)
        home = client.get("/api/discovery/home")
        assert home.status_code == 200
        assert home.json()["stats_summary"]["total_tracks"] == 0
        assert home.json()["resume_listening"] == []

        stats = client.get("/api/discovery/stats?period=month")
        assert stats.status_code == 200
        assert stats.json()["discovery"]["explored_percentage"] == 0.0

        bt = client.get("/api/discovery/games/blind-test")
        assert bt.status_code == 200
        assert bt.json()["rounds"] == []

        # Smart presets are seeded idempotently
        sp1 = client.get("/api/discovery/smart-playlists")
        sp2 = client.get("/api/discovery/smart-playlists")
        assert sp1.status_code == 200
        assert len(sp1.json()["items"]) == 12
        assert len(sp1.json()["items"]) == len(sp2.json()["items"])

    # Re-opening app must keep migration 4 idempotent
    app2 = _make_app(isolated_env)
    with TestClient(app2) as client2:
        engine2 = app2.state.services.library.db.engine
        assert 4 in get_applied_versions(engine2)
        with engine2.connect() as conn:
            rows_v4 = conn.execute(text("SELECT COUNT(*) FROM schema_migrations WHERE version = 4")).scalar_one()
        assert rows_v4 == 1
        assert len(client2.get("/api/discovery/smart-playlists").json()["items"]) == 12


def test_history_stats_prefs_and_exclusion(isolated_env: dict[str, Any]) -> None:
    app = _make_app(isolated_env)
    with TestClient(app) as client:
        tracks = _seed_library(client, isolated_env["music_dir"])
        t0 = tracks[0]

        # Record a brief skip (not significant) and a meaningful play (significant)
        r_skip = client.post(
            "/api/discovery/history",
            json={"track_id": t0["id"], "listened_seconds": 2.0, "source": "library"},
        )
        assert r_skip.status_code == 201
        assert r_skip.json()["is_significant"] is False
        assert r_skip.json()["status"] == "skipped"

        r_sig = client.post(
            "/api/discovery/history",
            json={"track_id": t0["id"], "listened_seconds": 40.0, "source": "radio"},
        )
        assert r_sig.status_code == 201
        assert r_sig.json()["is_significant"] is True

        stats = client.get("/api/discovery/stats?period=all&refresh=true").json()
        assert stats["general"]["significant_sessions"] == 1
        assert stats["general"]["total_listened_seconds"] == 40.0

        # Track preference: rating + mood tags + exclude_from_stats propagates to existing history
        pref = client.put(
            f"/api/discovery/tracks/{t0['id']}/prefs",
            json={"rating": 5, "mood_tags": ["calme"], "exclude_from_stats": True},
        )
        assert pref.status_code == 200
        assert pref.json()["rating"] == 5
        assert "calme" in pref.json()["mood_tags"]

        stats_after = client.get("/api/discovery/stats?period=all").json()
        assert stats_after["general"]["significant_sessions"] == 0

        # Re-include entry directly and delete skipped entry
        patched = client.patch(
            f"/api/discovery/history/{r_sig.json()['id']}",
            json={"excluded_from_stats": False},
        )
        assert patched.status_code == 200
        assert patched.json()["excluded_from_stats"] is False

        deleted = client.delete(f"/api/discovery/history/{r_skip.json()['id']}")
        assert deleted.status_code == 200
        hist_sig_only = client.get("/api/discovery/history?significant_only=true").json()
        assert hist_sig_only["total"] == 1


def test_smart_playlists_crud_and_dynamic_eval(isolated_env: dict[str, Any]) -> None:
    app = _make_app(isolated_env)
    with TestClient(app) as client:
        tracks = _seed_library(client, isolated_env["music_dir"])
        t_80s = next(t for t in tracks if t["year"] == 1985)

        created = client.post(
            "/api/discovery/smart-playlists",
            json={
                "name": "Instrumentaux 80s",
                "rules": {"year_min": 1980, "year_max": 1989, "mood": "instrumental"},
                "sort_by": "year",
                "sort_dir": "asc",
                "limit_count": 20,
            },
        )
        assert created.status_code == 201
        pid = created.json()["id"]
        assert [t["id"] for t in created.json()["tracks"]] == [t_80s["id"]]

        # Updating rules dynamically changes track list
        updated = client.patch(
            f"/api/discovery/smart-playlists/{pid}",
            json={"name": "Favoris dynamiques", "rules": {"is_favorite": True}},
        )
        assert updated.status_code == 200
        assert updated.json()["tracks"] == []

        client.post(f"/api/library/tracks/{t_80s['id']}/favorite", json={"is_favorite": True})
        refetched = client.get(f"/api/discovery/smart-playlists/{pid}").json()
        assert [t["id"] for t in refetched["tracks"]] == [t_80s["id"]]

        assert client.delete(f"/api/discovery/smart-playlists/{pid}").status_code == 200


def test_radios_culture_recommendations_and_persistence(isolated_env: dict[str, Any]) -> None:
    app = _make_app(isolated_env)
    cat_path = isolated_env["root"] / "mini_chansonor.json"
    cat_path.write_text(json.dumps(_mini_catalog(), ensure_ascii=False), encoding="utf-8")

    with TestClient(app) as client:
        tracks = _seed_library(client, isolated_env["music_dir"])
        import_chansonor_catalog(app.state.services.library.db, cat_path)
        assert client.post("/api/culture/matches/run").status_code == 200

        brel_track = next(t for t in tracks if t["artist"] == "Jacques Brel")
        client.post(f"/api/library/tracks/{brel_track['id']}/favorite", json={"is_favorite": True})

        # Artist radio pulls Brel + related Culture artist Barbara
        radio = client.post(
            "/api/discovery/radios",
            json={"radio_type": "artist", "seed": {"artist_id": brel_track["artist_id"]}, "limit": 10},
        )
        assert radio.status_code == 201
        r_data = radio.json()
        assert len(r_data["tracks"]) >= 2
        assert r_data["explanation"]

        # Decade / period / mood / style / smart radios
        for rtype, seed in (
            ("decade", {"decade": 1970}),
            ("period", {"year_min": 1955, "year_max": 1975}),
            ("style", {"style": "Chanson française"}),
            ("mood", {"mood": "instrumental"}),
            ("smart", {}),
        ):
            res = client.post("/api/discovery/radios", json={"radio_type": rtype, "seed": seed})
            assert res.status_code == 201
            assert len(res.json()["tracks"]) >= 1

        # Exclude track permanently from radios
        active = client.get("/api/discovery/radios/active").json()["radio"]
        assert active is not None
        excluded_id = active["tracks"][0]["id"]
        excl = client.post(f"/api/discovery/radios/{active['id']}/exclude", json={"track_id": excluded_id})
        assert excl.status_code == 200
        assert excluded_id not in [t["id"] for t in excl.json()["tracks"]]

        # Recommendations explain reason and suggest unowned Culture artists (Brassens/Ferré)
        recs = client.get("/api/discovery/recommendations").json()
        assert recs["basis"]
        assert len(recs["tracks"]) >= 1
        assert all(item["reason"] for item in recs["tracks"])
        unowned_names = {c["name"] for c in recs["culture_discoveries"]}
        assert "Georges Brassens" in unowned_names

    # Active radio survives app restart
    app2 = _make_app(isolated_env)
    with TestClient(app2) as client2:
        reloaded = client2.get("/api/discovery/radios/active").json()["radio"]
        assert reloaded is not None
        assert excluded_id not in [t["id"] for t in reloaded["tracks"]]


def test_games_no_answer_leak_and_progression(isolated_env: dict[str, Any]) -> None:
    app = _make_app(isolated_env)
    cat_path = isolated_env["root"] / "mini_chansonor.json"
    cat_path.write_text(json.dumps(_mini_catalog(), ensure_ascii=False), encoding="utf-8")

    with TestClient(app) as client:
        tracks = _seed_library(client, isolated_env["music_dir"])
        import_chansonor_catalog(app.state.services.library.db, cat_path)

        # Blind test must NOT expose title/artist/album/answer before submission
        bt = client.get("/api/discovery/games/blind-test?count=3&mode=title&difficulty=medium").json()
        assert len(bt["rounds"]) == 3
        first = bt["rounds"][0]
        for forbidden in ("answer", "expected", "title", "artist", "album"):
            assert forbidden not in first
        assert first["stream_url"].startswith("/api/library/tracks/")

        track_obj = next(t for t in tracks if t["id"] == first["track_id"])
        chk = client.post(
            "/api/discovery/games/blind-test/check",
            json={"track_id": first["track_id"], "mode": "title", "answer": track_obj["title"], "difficulty": "medium"},
        ).json()
        assert chk["correct"] is True
        assert chk["points"] == 20

        # Covers game
        cov = client.get("/api/discovery/games/covers?count=2").json()
        assert len(cov["rounds"]) >= 1
        cov_round = cov["rounds"][0]
        alb_detail = client.get(f"/api/library/albums/{cov_round['album_id']}").json()
        cov_chk = client.post(
            "/api/discovery/games/covers/check",
            json={"album_id": cov_round["album_id"], "answer": alb_detail["title"], "year_guess": alb_detail["year"]},
        ).json()
        assert cov_chk["correct"] is True

        # Years game
        yrs = client.get("/api/discovery/games/years?count=3&difficulty=hard").json()
        assert len(yrs["rounds"]) >= 1
        yr_chk = client.post(
            "/api/discovery/games/years/check",
            json={"item_type": yrs["rounds"][0]["item_type"], "item_id": yrs["rounds"][0]["item_id"], "year_guess": 1900, "difficulty": "hard"},
        )
        assert yr_chk.status_code == 200
        assert "expected_year" in yr_chk.json()

        # Culture quiz
        quiz = client.get("/api/discovery/games/quiz?count=4").json()
        assert len(quiz["questions"]) >= 1
        assert all(q["source_note"] for q in quiz["questions"])

        # Save game session & check progression/goals
        saved = client.post(
            "/api/discovery/games/sessions",
            json={"game_type": "blind_test", "difficulty": "medium", "score": 60, "max_score": 60, "correct_count": 3, "attempts_count": 3},
        )
        assert saved.status_code == 201
        summary = client.get("/api/discovery/games/summary").json()
        assert summary["total_score"] == 60
        assert summary["games_played"] == 1
        assert any(g["code"] == "first_game" and g["unlocked"] for g in summary["goals"])

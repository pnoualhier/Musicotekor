"""Phase 3A: equalizer settings, profiles and API (simulated engine: the sound itself is measured
in test_audio_real_output.py)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from backend.main import create_app
from backend.player import equalizer as eq
from backend.player.audio_player import AudioPlayer
from backend.player.engine_factory import NullAudioEngine
from backend.utils.config import ConfigManager

BOOST = [3.0] + [0.0] * 9


def test_bands_are_validated_and_bounded() -> None:
    assert eq.clean_bands([20, -20] + [0] * 8) == (12.0, -12.0, *[0.0] * 8)
    for bad in (None, "x", [0] * 9, [0] * 11, [float("nan")] + [0] * 9, ["1"] + [0] * 9, [True] + [0] * 9, {}):
        assert eq.clean_bands(bad) is None
    assert all(len(b) == 10 and eq.clean_bands(b) == b for _, b in eq.PRESETS.values())


def test_flat_or_disabled_leaves_the_sound_untouched() -> None:
    assert eq.active_bands({"eq_enabled": True, "eq_bands": [0] * 10}) is None
    assert eq.active_bands({"eq_enabled": False, "eq_bands": BOOST}) is None
    assert eq.active_bands({"eq_enabled": "yes", "eq_bands": BOOST}) is None
    assert eq.active_bands({"eq_enabled": True, "eq_bands": BOOST}) == tuple(BOOST)


def test_compensation_cancels_a_uniform_gain_and_stays_within_libvlc_limits() -> None:
    assert eq.compensation_db((6.0,) * 10) == -6.0
    assert eq.compensation_db(eq.FLAT) == 0.0
    assert eq.compensation_db((-12.0,) * 10) == eq.MAX_COMPENSATION_DB


def test_hand_edited_configuration_is_repaired(tmp_path: Path) -> None:
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"player": {"eq_bands": [99], "eq_enabled": 1, "eq_profiles": [
        {"name": " Salon  bleu ", "bands": [1] * 10}, {"name": "salon bleu", "bands": [2] * 10},
        {"name": "x", "bands": ["rm -rf"]}, 7]}}))
    player = ConfigManager(path).update({"player": {"volume": 50}})["player"]
    assert player["eq_bands"] == [0.0] * 10 and player["eq_enabled"] is False
    assert player["eq_profiles"] == [{"name": "Salon bleu", "bands": [1.0] * 10}]


def test_engine_receives_it_at_start_on_change_and_after_an_engine_swap() -> None:
    class NoEqualizer(NullAudioEngine):
        def __init__(self) -> None:
            super().__init__()
            self._info.supports_equalizer = False

    settings: dict[str, Any] = {"eq_enabled": True, "eq_bands": BOOST}
    player = AudioPlayer(NullAudioEngine(), lambda _i: None, lambda _p: True, settings_provider=lambda: settings)
    try:
        assert player.engine.equalizer == tuple(BOOST) and player.get_status()["equalizer_active"]
        settings["eq_enabled"] = False
        assert not player.refresh_equalizer()["equalizer_active"] and player.engine.equalizer is None
        settings["eq_enabled"] = True
        player.swap_engine(NoEqualizer())
        status = player.get_status()
        assert player.engine.equalizer is None
        assert not status["equalizer_active"] and not status["engine"]["supports_equalizer"]
        player.swap_engine(NullAudioEngine())
        assert player.engine.equalizer == tuple(BOOST)
    finally:
        player.close()


@pytest.fixture
def client(isolated_env: dict[str, Any]) -> Any:
    app = create_app(
        config_path=isolated_env["config_path"],
        db_path=isolated_env["db_path"],
        preferred_engine="null",
        start_watcher=False,
    )
    with TestClient(app, base_url="http://127.0.0.1:8765") as c:
        c.config_path = isolated_env["config_path"]
        yield c


def test_api_profiles_from_choice_to_deletion(client: TestClient) -> None:
    url = "/api/player/equalizer"
    first = client.get(url).json()
    assert (first["enabled"], first["profile"], first["supported"]) == (False, "flat", True)
    assert [p["name"] for p in first["profiles"]] == [
        "Neutre", "Basses renforcées", "Aigus renforcés", "Voix", "Classique", "Jazz", "Rock", "Pop"]

    chosen = client.put(url, json={"enabled": True, "profile": "rock"}).json()
    assert chosen["bands"] == list(eq.PRESETS["rock"][1]) and chosen["profile"] == "rock"
    assert client.get("/api/player/status").json()["equalizer_active"] is True
    edited = client.put(url, json={"bands": BOOST}).json()
    assert edited["profile"] is None and edited["enabled"] is True  # no longer the "rock" profile

    name = "Salon / soirée"
    saved = client.post(f"{url}/profiles", json={"name": name, "bands": BOOST})
    assert saved.status_code == 201 and saved.json()["profile"] == f"user:{name}"
    assert client.post(f"{url}/profiles", json={"name": name.upper(), "bands": BOOST}).status_code == 409
    other = client.post(f"{url}/profiles", json={"name": name, "bands": [1] * 10, "replace": True}).json()
    assert [p["bands"] for p in other["profiles"] if not p["builtin"]] == [[1.0] * 10]

    # Survives a restart: read again from the file.
    assert ConfigManager(client.config_path).get("player")["eq_profiles"] == [{"name": name, "bands": [1.0] * 10}]

    gone = client.delete(f"{url}/profiles/Salon%20%2F%20soir%C3%A9e")
    assert gone.status_code == 200 and gone.json()["bands"] == [1.0] * 10 and gone.json()["profile"] is None
    assert client.delete(f"{url}/profiles/{name}").status_code == 404


@pytest.mark.parametrize(
    ("method", "path", "body", "status"),
    [
        ("PUT", "", {"bands": [0] * 9}, 422),
        ("PUT", "", {"bands": [13] + [0] * 9}, 422),
        ("PUT", "", {"bands": ["a"] * 10}, 422),
        ("PUT", "", {"profile": "user:inconnu"}, 404),
        ("PUT", "", {}, 400),
        ("POST", "/profiles", {"name": "   ", "bands": [0] * 10}, 400),
        ("POST", "/profiles", {"name": "x" * 61, "bands": [0] * 10}, 422),
        ("POST", "/profiles", {"name": "jazz", "bands": [0] * 10}, 409),
        ("DELETE", "/profiles/rock", None, 404),
    ],
)
def test_api_refuses_invalid_input(client: TestClient, method: str, path: str, body: Any, status: int) -> None:
    before = client.get("/api/player/equalizer").json()
    assert client.request(method, f"/api/player/equalizer{path}", json=body).status_code == status
    assert client.get("/api/player/equalizer").json() == before


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("PUT", "/api/player/equalizer", '{"bands": [NaN,0,0,0,0,0,0,0,0,0]}'),
        ("POST", "/api/player/seek", '{"position_seconds": NaN}'),
    ],
)
def test_nan_is_refused_cleanly(client: TestClient, method: str, path: str, body: str) -> None:
    answer = client.request(method, path, content=body, headers={"content-type": "application/json"})
    assert answer.status_code == 422 and answer.json()["detail"][0]["msg"]

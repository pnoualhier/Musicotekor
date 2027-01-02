"""Phase 3E: display preferences are validated, kept after a restart, and leave the other settings alone."""

from __future__ import annotations

import json
from typing import Any

import pytest
from fastapi.testclient import TestClient

from backend.main import create_app
from backend.utils.appearance import COLUMNS, DEFAULT_APPEARANCE, clean_appearance


def _app(env: dict[str, Any]) -> Any:
    return create_app(config_path=env["config_path"], db_path=env["db_path"], preferred_engine="null", start_watcher=False)


def saved(client: TestClient) -> dict[str, Any]:
    return client.get("/api/settings").json()["settings"]["appearance"]


def test_preferences_survive_a_restart(isolated_env: dict[str, Any]) -> None:
    with TestClient(_app(isolated_env)) as client:
        assert saved(client) == DEFAULT_APPEARANCE
        before = client.get("/api/settings").json()["settings"]
        client.put("/api/settings", json={"appearance": {"theme": "light", "columns": ["file_format", "year"]}})
        client.put("/api/settings", json={"appearance": {"accent": "violet"}})
        after = client.get("/api/settings").json()["settings"]
        assert {k: v for k, v in after.items() if k != "appearance"} == {k: v for k, v in before.items() if k != "appearance"}
    with TestClient(_app(isolated_env)) as client:
        assert saved(client) == {**DEFAULT_APPEARANCE, "theme": "light", "accent": "violet", "columns": ["year", "file_format"]}


@pytest.mark.parametrize("raw", [
    None, [], "sombre", {"theme": "rose"}, {"theme": 3, "accent": None, "columns": "artist"}, {"density": ["compact"], "covers_in_lists": "oui"},
])
def test_wrong_values_give_the_defaults(raw: Any) -> None:
    assert clean_appearance(raw) == DEFAULT_APPEARANCE


def test_unknown_columns_are_dropped_and_the_order_is_fixed() -> None:
    assert clean_appearance({"columns": ["duration_seconds", "<script>", "artist", "artist"]})["columns"] == ["artist", "duration_seconds"]
    assert clean_appearance({"columns": []})["columns"] == [], "the title is always there"
    assert clean_appearance({"columns": list(reversed(COLUMNS))})["columns"] == list(COLUMNS)


def test_a_configuration_written_by_an_older_or_careless_hand(isolated_env: dict[str, Any]) -> None:
    isolated_env["config_path"].parent.mkdir(parents=True, exist_ok=True)
    isolated_env["config_path"].write_text(json.dumps({"player": {"volume": 33}, "appearance": {"theme": "system", "accent": "or"}}))
    with TestClient(_app(isolated_env)) as client:
        assert saved(client) == {**DEFAULT_APPEARANCE, "theme": "system"}
        assert client.get("/api/settings").json()["settings"]["player"]["volume"] == 33

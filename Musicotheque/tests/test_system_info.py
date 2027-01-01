"""Écran « Système » : version installée, date de sortie, vérification manuelle des mises à jour.

Aucun test ne contacte GitHub : un petit serveur HTTP local imite son API
(``/repos/.../releases/latest``), et le conftest bloque l'URL réelle.
"""

from __future__ import annotations

import json
import re
import threading
from email.utils import parsedate_to_datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from backend import __release_date__, __version__
from backend.main import create_app
from backend.utils import updates

REPO = Path(__file__).resolve().parents[2]


class FakeGitHub:
    """Serves one canned response and records the request headers it received."""

    def __init__(self, status: int = 200, payload: dict[str, Any] | None = None) -> None:
        self.status = status
        self.payload = payload or {}
        self.requests: list[dict[str, str]] = []
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:  # noqa: N802
                fake.requests.append({k.lower(): v for k, v in self.headers.items()})
                body = json.dumps(fake.payload).encode()
                self.send_response(fake.status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args: Any) -> None:
                pass

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}/repos/x/y/releases/latest"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def __enter__(self) -> "FakeGitHub":
        self.thread.start()
        return self

    def __exit__(self, *exc: Any) -> None:
        self.server.shutdown()
        self.server.server_close()


def _release(tag: str) -> dict[str, Any]:
    return {
        "tag_name": tag,
        "published_at": "2027-02-01T10:00:00Z",
        "html_url": f"https://github.com/pnoualhier/Musicotekor/releases/tag/{tag}",
        "assets": [
            {"name": f"musicotekor_{tag.lstrip('v')}_all.deb.sha256"},
            {"name": f"musicotekor_{tag.lstrip('v')}_all.deb"},
        ],
    }


def test_version_ordering() -> None:
    k = updates.version_key
    assert k("1.0.1") > k("1.0.0")
    assert k("v1.0.10") > k("1.0.9")  # numeric, not alphabetical
    assert k("1.1") == k("1.1.0") and k("v1.0.1") == k("1.0.1")
    assert k("1.0.1~test1") < k("1.0.1") and k("1.0.1-rc1") < k("1.0.1")
    assert k("2.0.0") > k("1.99.99")


def test_newer_release_is_reported_and_remembered() -> None:
    with FakeGitHub(payload=_release("v1.0.2")) as gh:
        result = updates.check_for_updates("1.0.1", url=gh.url)

    assert result["status"] == "update_available"
    assert result["latest_version"] == "1.0.2"
    assert result["latest_published_at"] == "2027-02-01T10:00:00Z"
    assert result["release_url"].endswith("/releases/tag/v1.0.2")
    assert result["deb_asset"] == "musicotekor_1.0.2_all.deb"
    assert result["last_success_at"] == result["checked_at"]
    assert updates.load_last_check() == result  # remembered for « dernière vérification »
    assert updates.state_file().is_file()

    # The request carries no personal data: generic User-Agent, no cookie or credentials.
    headers = gh.requests[0]
    assert re.fullmatch(r"Musicotekor/[\w.~+-]+ \(update check\)", headers["user-agent"])
    assert "cookie" not in headers and "authorization" not in headers


def test_same_version_is_up_to_date() -> None:
    with FakeGitHub(payload=_release("v1.0.1")) as gh:
        result = updates.check_for_updates("1.0.1", url=gh.url)
    assert result["status"] == "up_to_date"
    assert "dernière version" in result["message"]


def test_offline_check_keeps_last_known_result() -> None:
    with FakeGitHub(payload=_release("v1.0.2")) as gh:
        first = updates.check_for_updates("1.0.1", url=gh.url)

    # Server gone: same situation as no Internet connection.
    result = updates.check_for_updates("1.0.1", url=gh.url)
    assert result["status"] == "error"
    assert "connexion Internet" in result["message"]
    assert result["last_success_at"] == first["checked_at"]
    assert result["latest_version"] == "1.0.2"  # last known release stays visible
    assert updates.load_last_check()["status"] == "error"


@pytest.mark.parametrize(
    ("status", "expected"),
    [(404, "Aucune version publiée"), (403, "réessayez plus tard"), (500, "erreur (500)")],
)
def test_http_errors_are_explained(status: int, expected: str) -> None:
    with FakeGitHub(status=status, payload={"message": "x"}) as gh:
        result = updates.check_for_updates("1.0.1", url=gh.url)
    assert result["status"] == "error"
    assert expected in result["message"]


def test_no_network_access_without_user_click(isolated_env: dict[str, Any]) -> None:
    """Starting the app and reading the System screen never performs an update check."""
    app = create_app(
        config_path=isolated_env["config_path"],
        db_path=isolated_env["db_path"],
        preferred_engine="null",
        start_watcher=False,
    )
    with FakeGitHub(payload=_release("v9.9.9")) as gh, TestClient(app) as client:
        info = client.get("/api/system/info").json()
        assert gh.requests == []
    assert info["update_check"] is None
    assert not updates.state_file().exists()


def test_system_api(isolated_env: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    app = create_app(
        config_path=isolated_env["config_path"],
        db_path=isolated_env["db_path"],
        preferred_engine="null",
        start_watcher=False,
    )
    with TestClient(app) as client:
        info = client.get("/api/system/info").json()
        assert info["version"] == __version__
        assert info["release_date"] == __release_date__
        assert info["installation"]["type"] == "source"  # tests run from the source tree
        assert info["audio_engine"] == "null"
        assert info["database"] == str(isolated_env["db_path"])
        assert info["releases_url"] == "https://github.com/pnoualhier/Musicotekor/releases"
        assert info["update_check"] is None

        with FakeGitHub(payload=_release("v99.0.0")) as gh:
            monkeypatch.setattr(updates, "LATEST_RELEASE_API_URL", gh.url)
            checked = client.post("/api/system/check-updates").json()
        assert checked["status"] == "update_available"
        assert checked["current_version"] == __version__

        after = client.get("/api/system/info").json()["update_check"]
        assert after["checked_at"] == checked["checked_at"]
        assert after["latest_version"] == "99.0.0"

        # Cross-site pages cannot trigger the outgoing request.
        assert client.post("/api/system/check-updates", headers={"Origin": "https://evil.example"}).status_code == 403


def test_version_and_release_date_match_packaging() -> None:
    """__version__, __release_date__, debian/changelog and package.json must agree."""
    changelog = (REPO / "debian" / "changelog").read_text(encoding="utf-8")
    top_version = re.match(r"musicotekor \(([^)]+)\)", changelog).group(1)
    top_date = re.search(r"^ -- .+?>  (.+)$", changelog, re.MULTILINE).group(1)
    assert top_version == __version__
    assert parsedate_to_datetime(top_date).date().isoformat() == __release_date__

    package_json = json.loads((REPO / "Musicotheque" / "frontend" / "package.json").read_text(encoding="utf-8"))
    assert package_json["version"] == __version__


def test_only_https_links_leave_the_desktop_window() -> None:
    from desktop.integration import is_external_web_link

    assert is_external_web_link("https://github.com/pnoualhier/Musicotekor/releases/tag/v1.0.1")
    for url in ("http://example.com", "file:///etc/passwd", "javascript:alert(1)", "https://u:p@evil.example", "https://"):
        assert not is_external_web_link(url), url

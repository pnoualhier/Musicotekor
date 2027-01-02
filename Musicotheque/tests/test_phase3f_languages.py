"""Phase 3F: French and English. The server keeps writing French; the interface translates what it shows."""

from __future__ import annotations

import ast
import json
import re
from pathlib import Path

from fastapi.testclient import TestClient

from backend.discovery import export
from backend.discovery.radios import _mood_words
from backend.main import create_app
from backend.utils.config import ConfigManager
from desktop import texts as desktop_texts
from desktop.main import EXPORTS

ROOT = Path(__file__).resolve().parents[1]
CATALOGUE = ROOT / "frontend" / "src" / "i18n" / "en" / "server.json"

# A text with one of these marks is French and meant for somebody.
FRENCH = re.compile(
    r"[éèêàùûôîçœÉÀ’«…]|\b(le|la|les|un|une|des|du|de|et|ou|sur|dans|pour|aucune?|impossible|introuvable|invalide|requise?|illisible"
    r"|fichier|morceaux?|titres?|moteur|vos|votre|lecture|dossier|genre|radio|mes|trop|catalogue|artiste|voix|classique|neutre)\b",
    re.IGNORECASE,
)
# Never shown by the interface: journals, start-up of the server, analysis of imported data, files written by exports.
NOT_SHOWN = (
    "backend/database/migrations/", "backend/culture/importer", "backend/culture/normalization.py", "backend/utils/logger.py",
    "backend/utils/instance_lock.py", "backend/core/search_index.py", "backend/discovery/export.py", "backend/utils/text_fold.py",
)

# Codes, technical names and messages of the terminal: the interface does not show them.
INTERNAL = {
    "radio", "artiste", "genre", "Genre", "WM/Genre", "xesam:genre", "Musicothèque API",
    " Aucune playlist n'a été créée.",  # end of a longer message, which is in the catalogue
    "État de la file de lecture restaurable au démarrage",
    "Backend local en lecture seule pour l'indexation et la lecture de bibliothèques musicales sous Debian Linux.",
    "Refus de démarrer sur '{}' : Musicothèque est restreint au réseau local (127.0.0.1).",
}


def shape(text: str) -> str:
    return re.sub(r"\{\w*\}", "{}", text)


def _text(node: ast.AST) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(part.value if isinstance(part, ast.Constant) else "{}" for part in node.values)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left, right = _text(node.left), _text(node.right)
        return left + right if left is not None and right is not None else None
    return None


def server_texts() -> dict[str, str]:
    """French text written in the code of the server → file where it is."""
    found: dict[str, str] = {}
    for path in sorted((ROOT / "backend").rglob("*.py")):
        name = path.relative_to(ROOT).as_posix()
        if name.startswith(NOT_SHOWN):
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        ignored: set[int] = set()
        for node in ast.walk(tree):
            if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.body:
                if isinstance(node.body[0], ast.Expr):
                    ignored.add(id(node.body[0].value))  # documentation
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                if getattr(node.func.value, "id", "") == "logger":
                    ignored.update(id(child) for child in ast.walk(node))

        def visit(node: ast.AST) -> None:
            if id(node) in ignored:
                return
            text = _text(node)
            if text is not None:
                if FRENCH.search(text) and re.search(r"[^\W\d_]{3}", text) and not re.match(r"\s*(SELECT|INSERT|UPDATE|CREATE|DELETE)\b", text):
                    found.setdefault(shape(text), name)
                return
            for child in ast.iter_child_nodes(node):
                visit(child)

        visit(tree)
    return found


def test_every_server_message_has_an_english_text() -> None:
    known = {shape(text) for text in json.loads(CATALOGUE.read_text(encoding="utf-8"))} | INTERNAL
    missing = {text: name for text, name in server_texts().items() if text not in known}
    assert not missing, "Textes du serveur sans anglais :\n" + "\n".join(f"{name} : {text}" for text, name in missing.items())


# --- Setting -----------------------------------------------------------------------------------------


def test_language_setting_is_kept_and_wrong_values_fall_back_to_french(isolated_env) -> None:
    config_path = isolated_env["config_path"]
    app = create_app(config_path=config_path, db_path=isolated_env["db_path"], preferred_engine="null", start_watcher=False)
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        general = lambda: client.get("/api/settings").json()["settings"]["general"]  # noqa: E731
        assert general()["language"] == "fr"
        for sent, kept in (("en", "en"), ("system", "system"), ("de", "fr"), (["en"], "fr"), ("en", "en")):
            reply = client.put("/api/settings", json={"general": {"language": sent}})
            assert reply.status_code == 200 and reply.json()["settings"]["general"]["language"] == kept
        assert general()["page_size_default"] == 50  # the rest of the section is untouched
    assert ConfigManager(config_path).get("general")["language"] == "en"

    for damaged in ('{"general": "en"}', '{"general": {"language": 3}}', '{"general": null}'):
        config_path.write_text(damaged, encoding="utf-8")
        assert ConfigManager(config_path).get("general")["language"] == "fr"


def test_exports_follow_the_language_and_names_are_kept() -> None:
    row = dict.fromkeys(export._HISTORY_COLUMNS, "") | {"title": "Artiste", "is_significant": True}
    french = "".join(export.history_csv([row])).splitlines()
    english = "".join(export.history_csv([row], "en")).splitlines()
    assert "Titre" in french[0] and "oui" in french[1]
    assert "Title" in english[0] and "Titre" not in english[0]
    assert "yes" in english[1] and "Artiste" in english[1]  # a track called « Artiste » keeps its name


def test_english_mood_tags_feed_the_mood_radios() -> None:
    assert _mood_words('["calm", "Night"]') == {"calm", "calme", "night"}


# --- Desktop window ------------------------------------------------------------------------------------


def test_every_text_of_the_desktop_window_has_an_english_one() -> None:
    tree = ast.parse((ROOT / "desktop" / "main.py").read_text(encoding="utf-8"))
    used: set[str] = set(EXPORTS.values())
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            called = ast.unparse(node.func)
            if called in ("texts", "texts.show"):
                for arg in node.args[1:2] if called == "texts.show" else node.args[:1]:
                    used |= {c.value for c in ast.walk(arg) if isinstance(c, ast.Constant) and isinstance(c.value, str) and c.value not in ("state", "playing")}
            assert called != "QAction" or not any(isinstance(a, ast.Constant) for a in node.args), ast.unparse(node)
    assert used == set(desktop_texts.ENGLISH)


def test_desktop_language_and_texts_already_shown() -> None:
    settings = lambda value: json.dumps({"settings": {"general": {"language": value}}})  # noqa: E731
    language_of = desktop_texts.language_of
    assert [language_of(settings(v), ["fr-FR"]) for v in ("fr", "en", "system", "xx")] == ["fr", "en", "fr", "fr"]
    assert language_of(settings("system"), ["de-DE", "en-US", "fr-FR"]) == "en"
    assert language_of(settings("system"), ["ja-JP"]) == "en"
    assert language_of(b"<html>", ["en"]) == language_of("[]", ["en"]) == "fr"

    texts, shown = desktop_texts.Texts(), {}
    write = lambda key: lambda value: shown.__setitem__(key, value)  # noqa: E731
    play, track = object(), object()
    texts.show(write("play"), "Lecture / Pause", play)
    texts.show(write("play"), "Lecture", play)
    texts.show(write("track"), "Aucune lecture en cours", track)
    texts.forget(track)
    shown["track"] = "♪ Aucune lecture en cours"  # a track title is not a text of the window
    texts.switch("en")
    assert shown == {"play": "Play", "track": "♪ Aucune lecture en cours"}
    texts.switch("fr")
    assert shown["play"] == "Lecture"


# --- Found by the browser tests ------------------------------------------------------------------------


def test_player_states_are_numbered_in_order(isolated_env) -> None:
    """A slow answer carrying an older volume used to replace the newer one in the interface."""
    app = create_app(config_path=isolated_env["config_path"], db_path=isolated_env["db_path"], preferred_engine="null", start_watcher=False)
    with TestClient(app, base_url="http://127.0.0.1:8765") as client:
        states = [client.get("/api/player/status").json()]
        states.append(client.post("/api/player/volume", json={"volume": 30}).json())
        states.append(client.get("/api/player/status").json())
    revisions = [state["revision"] for state in states]
    assert revisions == sorted(set(revisions))
    assert states[-1]["volume"] == 30

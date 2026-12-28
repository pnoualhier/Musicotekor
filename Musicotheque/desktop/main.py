"""Lanceur desktop PySide6 + Qt WebEngine pour Musicothèque (Debian Linux).

Ce lanceur :
1. Démarre le backend local FastAPI (ou se connecte à une instance déjà active sur 127.0.0.1).
2. Attend que `/api/health` réponde.
3. Ouvre une fenêtre native PySide6 intégrant l'interface React/TypeScript dans Qt WebEngine.
4. Fournit une barre de menus native (ajout de dossier musical via QFileDialog, actualisation, plein écran, quitter).
5. Arrête proprement les ressources Qt WebEngine et le processus backend à la fermeture.
6. Offre un repli automatique documenté vers le navigateur système si PySide6 / Qt WebEngine n'est pas disponible.
"""

from __future__ import annotations

import argparse
import json
import os
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}


def is_loopback(host: str) -> bool:
    """Return True if host resolves strictly to loopback."""
    return host.strip().lower().strip("[]") in LOOPBACK_HOSTS


def build_base_url(host: str, port: int) -> str:
    """Build validated local HTTP base URL."""
    clean_host = host.strip()
    if not is_loopback(clean_host):
        raise ValueError(f"Hôte non local refusé : {clean_host!r}. Utilisez 127.0.0.1 ou localhost.")
    if not (1 <= int(port) <= 65535):
        raise ValueError(f"Port invalide : {port}")
    formatted_host = f"[{clean_host}]" if ":" in clean_host and not clean_host.startswith("[") else clean_host
    return f"http://{formatted_host}:{int(port)}"


def check_backend_health(base_url: str, timeout: float = 1.5) -> dict[str, Any] | None:
    """Query local `/api/health` and return parsed JSON when healthy."""
    parsed = urllib.parse.urlparse(base_url)
    if parsed.scheme != "http" or not parsed.hostname or not is_loopback(parsed.hostname):
        raise ValueError("La vérification de santé est restreinte à une URL HTTP locale.")

    health_url = f"{base_url.rstrip('/')}/api/health"
    req = urllib.request.Request(health_url, headers={"Accept": "application/json"}, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # nosec B310 - strictly validated local loopback HTTP URL
            if resp.status != 200:
                return None
            data = json.loads(resp.read().decode("utf-8"))
            if isinstance(data, dict) and data.get("status") == "ok":
                return data
            return None
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError, ValueError):
        return None


def wait_for_backend(
    base_url: str,
    timeout: float = 25.0,
    proc: subprocess.Popen[bytes] | None = None,
    poll_interval: float = 0.25,
) -> dict[str, Any]:
    """Poll `/api/health` until the local backend is ready or timeout expires."""
    deadline = time.monotonic() + max(0.5, timeout)
    while time.monotonic() < deadline:
        if proc is not None and proc.poll() is not None:
            raise RuntimeError(f"Le backend s'est arrêté prématurément (code {proc.returncode}).")
        health = check_backend_health(base_url, timeout=1.0)
        if health is not None:
            return health
        time.sleep(poll_interval)
    raise TimeoutError(f"Le backend local ne répond pas sur {base_url} après {timeout:.0f} secondes.")


def add_music_location_via_api(base_url: str, folder_path: str, timeout: float = 5.0) -> tuple[bool, str]:
    """Register a user-selected directory via POST /api/locations."""
    parsed = urllib.parse.urlparse(base_url)
    if parsed.scheme != "http" or not parsed.hostname or not is_loopback(parsed.hostname):
        return False, "URL backend locale invalide."

    url = f"{base_url.rstrip('/')}/api/locations"
    payload = json.dumps({"path": folder_path, "watch_enabled": True}).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=payload,
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json",
            "Origin": base_url.rstrip("/"),
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # nosec B310 - strictly validated local loopback HTTP URL
            if 200 <= resp.status < 300:
                return True, f"Emplacement ajouté : {folder_path}"
            return False, f"Réponse inattendue du serveur ({resp.status})."
    except urllib.error.HTTPError as exc:
        try:
            body = json.loads(exc.read().decode("utf-8"))
            detail = body.get("detail") or str(exc)
        except Exception:
            detail = str(exc)
        return False, str(detail)
    except Exception as exc:
        return False, f"Impossible de contacter le backend local : {exc}"


def start_backend_subprocess(host: str, port: int) -> subprocess.Popen[bytes]:
    """Start the local FastAPI backend in a dedicated child process."""
    if not is_loopback(host):
        raise ValueError("Le lancement du backend est restreint à une adresse locale (127.0.0.1).")

    env = os.environ.copy()
    env["MUSICOTHEQUE_HOST"] = host
    env["MUSICOTHEQUE_PORT"] = str(port)
    env["PYTHONUNBUFFERED"] = "1"

    cmd = [sys.executable, "-m", "backend.main"]
    return subprocess.Popen(
        cmd,
        cwd=str(PROJECT_ROOT),
        env=env,
        shell=False,
        start_new_session=True,
    )


def stop_backend_subprocess(proc: subprocess.Popen[bytes] | None, timeout: float = 5.0) -> None:
    """Gracefully terminate a backend subprocess spawned by this launcher."""
    if proc is None or proc.poll() is not None:
        return

    try:
        os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
    except (ProcessLookupError, PermissionError, OSError):
        try:
            proc.terminate()
        except OSError:
            return

    try:
        proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
        except (ProcessLookupError, PermissionError, OSError):
            try:
                proc.kill()
            except OSError:
                pass
        try:
            proc.wait(timeout=2.0)
        except subprocess.TimeoutExpired:
            pass


def has_qt_webengine() -> bool:
    """Return True if PySide6 and QtWebEngineWidgets can be imported."""
    try:
        import PySide6.QtWebEngineWidgets  # noqa: F401
        import PySide6.QtWidgets  # noqa: F401

        return True
    except ImportError:
        return False


def _run_qt_desktop(base_url: str, backend_proc: subprocess.Popen[bytes] | None) -> int:
    """Launch the native PySide6 + Qt WebEngine window."""
    from PySide6.QtCore import QTimer, QUrl
    from PySide6.QtGui import QAction, QKeySequence
    from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineSettings
    from PySide6.QtWebEngineWidgets import QWebEngineView
    from PySide6.QtWidgets import QApplication, QFileDialog, QMainWindow, QMessageBox

    parsed_base = urllib.parse.urlparse(base_url)
    allowed_netloc = parsed_base.netloc.lower()

    class LocalOnlyPage(QWebEnginePage):
        """Restrict navigation strictly to the local Musicothèque backend."""

        def acceptNavigationRequest(self, url: QUrl, nav_type, is_main_frame: bool) -> bool:
            if not is_main_frame:
                return super().acceptNavigationRequest(url, nav_type, is_main_frame)
            scheme = url.scheme().lower()
            if scheme in {"about", "blob", "data"}:
                return True
            if scheme == "http" and url.authority().lower() == allowed_netloc:
                return True
            return False

    app = QApplication(sys.argv)
    app.setApplicationName("Musicothèque")
    app.setOrganizationName("Musicothèque")
    if hasattr(app, "setDesktopFileName"):
        app.setDesktopFileName("musicotheque")

    window = QMainWindow()
    window.setWindowTitle("Musicothèque")
    window.setMinimumSize(960, 640)
    window.resize(1320, 840)

    view = QWebEngineView(window)
    page = LocalOnlyPage(view)
    view.setPage(page)

    settings = page.settings()
    settings.setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls, False)
    settings.setAttribute(QWebEngineSettings.WebAttribute.JavascriptEnabled, True)
    settings.setAttribute(QWebEngineSettings.WebAttribute.LocalStorageEnabled, True)

    view.setUrl(QUrl(base_url))
    window.setCentralWidget(view)

    cleaned_up = {"done": False}

    def cleanup() -> None:
        if cleaned_up["done"]:
            return
        cleaned_up["done"] = True
        try:
            view.setUrl(QUrl("about:blank"))
            page.deleteLater()
        except Exception:
            pass
        stop_backend_subprocess(backend_proc)

    def add_folder() -> None:
        folder = QFileDialog.getExistingDirectory(
            window,
            "Sélectionner un dossier musical",
            str(Path.home()),
            QFileDialog.Option.ShowDirsOnly | QFileDialog.Option.DontResolveSymlinks,
        )
        if not folder:
            return
        ok, message = add_music_location_via_api(base_url, folder)
        if ok:
            view.reload()
            QMessageBox.information(window, "Emplacement ajouté", f"{message}\n\nVous pouvez lancer un scan depuis les Paramètres.")
        else:
            QMessageBox.warning(window, "Ajout impossible", message)

    def toggle_fullscreen() -> None:
        if window.isFullScreen():
            window.showNormal()
        else:
            window.showFullScreen()

    menu_bar = window.menuBar()

    file_menu = menu_bar.addMenu("&Fichier")
    add_action = QAction("Ajouter un dossier musical…", window)
    add_action.setShortcut(QKeySequence("Ctrl+O"))
    add_action.triggered.connect(add_folder)
    file_menu.addAction(add_action)
    file_menu.addSeparator()
    quit_action = QAction("&Quitter", window)
    quit_action.setShortcut(QKeySequence("Ctrl+Q"))
    quit_action.triggered.connect(window.close)
    file_menu.addAction(quit_action)

    view_menu = menu_bar.addMenu("&Affichage")
    reload_action = QAction("&Actualiser", window)
    reload_action.setShortcut(QKeySequence("F5"))
    reload_action.triggered.connect(view.reload)
    view_menu.addAction(reload_action)

    fullscreen_action = QAction("&Plein écran", window)
    fullscreen_action.setShortcut(QKeySequence("F11"))
    fullscreen_action.triggered.connect(toggle_fullscreen)
    view_menu.addAction(fullscreen_action)
    view_menu.addSeparator()

    zoom_in = QAction("Zoom &avant", window)
    zoom_in.setShortcut(QKeySequence.StandardKey.ZoomIn)
    zoom_in.triggered.connect(lambda: view.setZoomFactor(min(2.0, view.zoomFactor() + 0.1)))
    view_menu.addAction(zoom_in)

    zoom_out = QAction("Zoom a&rrière", window)
    zoom_out.setShortcut(QKeySequence.StandardKey.ZoomOut)
    zoom_out.triggered.connect(lambda: view.setZoomFactor(max(0.6, view.zoomFactor() - 0.1)))
    view_menu.addAction(zoom_out)

    zoom_reset = QAction("&Taille réelle", window)
    zoom_reset.setShortcut(QKeySequence("Ctrl+0"))
    zoom_reset.triggered.connect(lambda: view.setZoomFactor(1.0))
    view_menu.addAction(zoom_reset)

    help_menu = menu_bar.addMenu("&Aide")
    about_action = QAction("À propos de Musicothèque", window)
    about_action.triggered.connect(
        lambda: QMessageBox.about(
            window,
            "À propos de Musicothèque",
            "Musicothèque — Bibliothèque et lecteur musical local hors ligne.\n\n"
            "Vos fichiers audio originaux sont consultés strictement en lecture seule : "
            "aucun fichier n'est déplacé, copié, renommé ou modifié.",
        )
    )
    help_menu.addAction(about_action)

    original_close_event = window.closeEvent

    def on_close_event(event) -> None:
        cleanup()
        original_close_event(event)

    window.closeEvent = on_close_event  # type: ignore[method-assign]
    app.aboutToQuit.connect(cleanup)

    # Allow SIGINT/SIGTERM from terminal to cleanly close the Qt event loop.
    def _handle_signal(_signum, _frame) -> None:
        QTimer.singleShot(0, window.close)

    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)

    # Periodic no-op timer so Python processes POSIX signals promptly inside Qt loop.
    sig_timer = QTimer(window)
    sig_timer.timeout.connect(lambda: None)
    sig_timer.start(250)

    window.show()
    exit_code = app.exec()
    cleanup()
    return int(exit_code)


def _run_browser_fallback(
    base_url: str,
    backend_proc: subprocess.Popen[bytes] | None,
    *,
    open_browser: bool = True,
    reason: str | None = None,
) -> int:
    """Fallback mode when PySide6 / Qt WebEngine is unavailable or --browser is passed."""
    if reason:
        print(reason, file=sys.stderr)
    print(f"Musicothèque est accessible localement à l'adresse : {base_url}")
    if open_browser and os.environ.get("MUSICOTHEQUE_NO_BROWSER") != "1":
        try:
            webbrowser.open(base_url, new=2)
        except Exception as exc:
            print(f"Impossible d'ouvrir le navigateur automatiquement : {exc}", file=sys.stderr)
    print("Appuyez sur Ctrl+C pour arrêter proprement le serveur local.")

    stop_requested = False

    def _on_signal(_signum, _frame) -> None:
        nonlocal stop_requested
        stop_requested = True

    signal.signal(signal.SIGINT, _on_signal)
    signal.signal(signal.SIGTERM, _on_signal)

    try:
        while not stop_requested:
            if backend_proc is not None and backend_proc.poll() is not None:
                print(f"Le backend s'est arrêté (code {backend_proc.returncode}).", file=sys.stderr)
                return int(backend_proc.returncode or 1)
            time.sleep(0.4)
    except KeyboardInterrupt:
        pass
    finally:
        stop_backend_subprocess(backend_proc)
        print("Musicothèque arrêté proprement.")
    return 0


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Lanceur desktop Musicothèque (PySide6 + Qt WebEngine).")
    parser.add_argument(
        "--host",
        default=os.environ.get("MUSICOTHEQUE_HOST", "127.0.0.1"),
        help="Adresse locale d'écoute du backend (par défaut : 127.0.0.1).",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=int(os.environ.get("MUSICOTHEQUE_PORT", "8765")),
        help="Port local d'écoute du backend (par défaut : 8765).",
    )
    parser.add_argument(
        "--browser",
        action="store_true",
        help="Ouvrir l'interface dans le navigateur système plutôt que dans Qt WebEngine.",
    )
    parser.add_argument(
        "--backend-only",
        action="store_true",
        help="Démarrer uniquement le backend local sans ouvrir de fenêtre ni de navigateur.",
    )
    parser.add_argument(
        "--no-spawn",
        action="store_true",
        help="Ne pas démarrer le backend (suppose qu'il tourne déjà).",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=25.0,
        help="Délai maximal (en secondes) d'attente du backend au démarrage.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        base_url = build_base_url(args.host, args.port)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2

    frontend_index = PROJECT_ROOT / "frontend" / "dist" / "index.html"
    if not frontend_index.is_file():
        print(
            "Avertissement : frontend/dist/index.html est introuvable. "
            "Exécutez `cd frontend && npm install && npm run build` (ou ./scripts/install.sh) "
            "pour embarquer l'interface hors ligne.",
            file=sys.stderr,
        )

    backend_proc: subprocess.Popen[bytes] | None = None
    existing_health = check_backend_health(base_url, timeout=1.0)
    if existing_health is None:
        if args.no_spawn:
            print(f"Aucun backend actif détecté sur {base_url} (--no-spawn).", file=sys.stderr)
            return 1
        try:
            backend_proc = start_backend_subprocess(args.host, args.port)
            wait_for_backend(base_url, timeout=args.timeout, proc=backend_proc)
        except Exception as exc:
            print(f"Échec du démarrage du backend local : {exc}", file=sys.stderr)
            stop_backend_subprocess(backend_proc)
            return 1
    else:
        print(f"Connexion à l'instance locale existante sur {base_url} (moteur={existing_health.get('engine')}).")

    if args.backend_only:
        return _run_browser_fallback(base_url, backend_proc, open_browser=False)

    if args.browser:
        return _run_browser_fallback(base_url, backend_proc, open_browser=True)

    if has_qt_webengine():
        return _run_qt_desktop(base_url, backend_proc)

    fallback_msg = (
        "Qt WebEngine (PySide6) n'est pas disponible dans cet environnement.\n"
        "Repli automatique vers le navigateur système.\n"
        "Pour activer la fenêtre desktop native sous Debian :\n"
        "  pip install -r desktop/requirements.txt\n"
        "  (ou : sudo apt install python3-pyside6.qtwidgets python3-pyside6.qtwebenginewidgets)"
    )
    return _run_browser_fallback(base_url, backend_proc, open_browser=True, reason=fallback_msg)


if __name__ == "__main__":
    raise SystemExit(main())

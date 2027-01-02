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


# Backends started by this launcher, stopped if the launcher is interrupted during startup.
_SPAWNED_BACKENDS: list[subprocess.Popen[bytes]] = []


def start_backend_subprocess(host: str, port: int) -> subprocess.Popen[bytes]:
    """Start the local FastAPI backend in a dedicated child process."""
    if not is_loopback(host):
        raise ValueError("Le lancement du backend est restreint à une adresse locale (127.0.0.1).")

    env = os.environ.copy()
    env["MUSICOTHEQUE_HOST"] = host
    env["MUSICOTHEQUE_PORT"] = str(port)
    env["PYTHONUNBUFFERED"] = "1"

    cmd = [sys.executable, "-m", "backend.main"]
    proc = subprocess.Popen(
        cmd,
        cwd=str(PROJECT_ROOT),
        env=env,
        shell=False,
        start_new_session=True,
    )
    _SPAWNED_BACKENDS.append(proc)
    return proc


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


# The only files the window may save, with the text of the file dialog.
EXPORTS = {
    (".m3u8", ".m3u"): "Playlists (*.m3u8 *.m3u)",
    (".csv",): "Tableaux CSV (*.csv)",
    (".json",): "Données JSON (*.json)",
}

APP_ICON_NAME = "musicotekor"
DESKTOP_FILE_NAME = "musicotekor"

BACKEND_EXIT_MESSAGES = {
    3: (
        "Un autre backend Musicotekor utilise déjà votre bibliothèque mais ne répond pas sur {url}.\n"
        "S'il s'agit du service utilisateur, vérifiez-le avec : systemctl --user status musicotekor"
    ),
    4: (
        "La base de données n'a pas pu être mise à jour. Elle n'a pas été modifiée par la migration "
        "en échec, et une sauvegarde a été faite avant toute mise à jour.\nDétails dans le journal : {log}"
    ),
}


def describe_backend_failure(exc: Exception, base_url: str) -> str:
    """Human-readable explanation for a backend that could not start."""
    try:
        from backend.utils.paths import get_log_file

        log = str(get_log_file())
    except Exception:
        log = "~/.local/state/musicotekor/logs/"
    code = getattr(exc, "returncode", None)
    if code in BACKEND_EXIT_MESSAGES:
        return BACKEND_EXIT_MESSAGES[code].format(url=base_url, log=log)
    if isinstance(exc, TimeoutError):
        return f"{exc}\nLe port est peut-être occupé par un autre programme (option --port).\nJournal : {log}"
    return f"{exc}\nJournal : {log}"


class BackendStartError(RuntimeError):
    def __init__(self, message: str, returncode: int | None = None) -> None:
        super().__init__(message)
        self.returncode = returncode


def _create_qt_app(argv: list[str]):
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication

    # argv[0] becomes the X11 WM_CLASS instance name: "musicotekor" (not "main.py"), so that the
    # desktop environment links the window to musicotekor.desktop (StartupWMClass) and its icon.
    app = QApplication.instance() or QApplication([DESKTOP_FILE_NAME, *argv[1:]])
    app.setApplicationName("Musicotekor")
    app.setApplicationDisplayName("Musicothèque")
    app.setOrganizationName("Musicotekor")
    app.setDesktopFileName(DESKTOP_FILE_NAME)  # Wayland/X11: links the window to musicotekor.desktop
    app.setWindowIcon(QIcon.fromTheme(APP_ICON_NAME, QIcon.fromTheme("audio-x-generic")))
    return app


def _show_startup_error(message: str) -> None:
    try:
        from PySide6.QtWidgets import QMessageBox

        QMessageBox.critical(None, "Musicotekor ne peut pas démarrer", message)
    except Exception:
        pass


def _run_qt_desktop(base_url: str, backend_proc: subprocess.Popen[bytes] | None, guard=None) -> int:
    """Launch the native PySide6 + Qt WebEngine window."""
    from PySide6.QtCore import QLocale, QTimer, QUrl
    from PySide6.QtGui import QAction, QDesktopServices, QKeySequence
    from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest
    from PySide6.QtWebEngineCore import QWebEngineDownloadRequest, QWebEnginePage, QWebEngineSettings
    from PySide6.QtWebEngineWidgets import QWebEngineView
    from PySide6.QtWidgets import QApplication, QFileDialog, QMainWindow, QMenu, QMessageBox, QSystemTrayIcon

    from desktop.integration import TrackNotifier, is_external_web_link, load_prefs, notification_text, save_prefs
    from desktop.texts import Texts, language_of

    parsed_base = urllib.parse.urlparse(base_url)
    allowed_netloc = parsed_base.netloc.lower()

    def open_in_system_browser(url: QUrl) -> None:
        if is_external_web_link(url.toString()):
            QDesktopServices.openUrl(url)

    class ExternalLinkCatcher(QWebEnginePage):
        """Target of ``target=_blank`` links: hands https links to the system browser, loads nothing."""

        def acceptNavigationRequest(self, url: QUrl, nav_type, is_main_frame: bool) -> bool:
            open_in_system_browser(url)
            self.deleteLater()
            return False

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
            if nav_type == QWebEnginePage.NavigationType.NavigationTypeLinkClicked:
                open_in_system_browser(url)  # a link the user clicked: system browser, never this window
            return False

        def createWindow(self, window_type):  # noqa: N802 - Qt override
            return ExternalLinkCatcher(self.profile(), self)

    app = _create_qt_app(sys.argv)
    app.setQuitOnLastWindowClosed(False)  # quitting is explicit (window close or tray "Quitter")
    prefs = load_prefs()
    texts = Texts()

    window = QMainWindow()
    window.setWindowTitle("Musicothèque")
    window.setWindowIcon(app.windowIcon())
    window.setMinimumSize(960, 640)
    window.resize(1320, 840)

    view = QWebEngineView(window)
    page = LocalOnlyPage(view)
    view.setPage(page)

    settings = page.settings()
    settings.setAttribute(QWebEngineSettings.WebAttribute.LocalContentCanAccessRemoteUrls, False)
    settings.setAttribute(QWebEngineSettings.WebAttribute.JavascriptEnabled, True)
    settings.setAttribute(QWebEngineSettings.WebAttribute.LocalStorageEnabled, True)
    # This window only shows Musicotekor: media keys and the tray must be able to start the sound played by the page.
    settings.setAttribute(QWebEngineSettings.WebAttribute.PlaybackRequiresUserGesture, False)

    def on_download(download: QWebEngineDownloadRequest) -> None:
        """Let the user choose where an export (playlist, statistics, history) goes; refuse every other download."""
        suggested = Path(download.suggestedFileName() or download.downloadFileName()).name
        kind = next((text for ends, text in EXPORTS.items() if suggested.lower().endswith(ends)), None)
        if download.url().authority().lower() != allowed_netloc or kind is None:
            download.cancel()
            return
        start_dir = Path.home()
        chosen, _ = QFileDialog.getSaveFileName(
            window, texts("Exporter"), str(start_dir / suggested), texts(kind)
        )
        if not chosen:
            download.cancel()
            return
        target = Path(chosen)
        download.setDownloadDirectory(str(target.parent))
        download.setDownloadFileName(target.name)
        download.accept()

    page.profile().downloadRequested.connect(on_download)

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
        if guard is not None:
            guard.release()

    really_quitting = {"value": False}

    def quit_app() -> None:
        really_quitting["value"] = True
        window.close()
        app.quit()

    def activate_window() -> None:
        if window.isMinimized() or not window.isVisible():
            window.showNormal()
        window.show()
        window.raise_()
        window.activateWindow()

    def add_folder() -> None:
        folder = QFileDialog.getExistingDirectory(
            window,
            texts("Sélectionner un dossier musical"),
            str(Path.home()),
            QFileDialog.Option.ShowDirsOnly | QFileDialog.Option.DontResolveSymlinks,
        )
        if not folder:
            return
        ok, message = add_music_location_via_api(base_url, folder)
        if ok:
            view.reload()
            added = texts("Emplacement ajouté : {folder}\n\nVous pouvez lancer un scan depuis les Paramètres.").format(folder=folder)
            QMessageBox.information(window, texts("Emplacement ajouté"), added)
        else:
            QMessageBox.warning(window, texts("Ajout impossible"), message)

    def toggle_fullscreen() -> None:
        if window.isFullScreen():
            window.showNormal()
        else:
            window.showFullScreen()

    menu_bar = window.menuBar()

    file_menu = menu_bar.addMenu("")
    texts.show(file_menu.setTitle, "&Fichier", file_menu)
    add_action = QAction(window)
    texts.show(add_action.setText, "Ajouter un dossier musical…", add_action)
    add_action.setShortcut(QKeySequence("Ctrl+O"))
    add_action.triggered.connect(add_folder)
    file_menu.addAction(add_action)
    file_menu.addSeparator()
    quit_action = QAction(window)
    texts.show(quit_action.setText, "&Quitter", quit_action)
    quit_action.setShortcut(QKeySequence("Ctrl+Q"))
    quit_action.triggered.connect(quit_app)
    file_menu.addAction(quit_action)

    view_menu = menu_bar.addMenu("")
    texts.show(view_menu.setTitle, "&Affichage", view_menu)
    reload_action = QAction(window)
    texts.show(reload_action.setText, "&Actualiser", reload_action)
    reload_action.setShortcut(QKeySequence("F5"))
    reload_action.triggered.connect(view.reload)
    view_menu.addAction(reload_action)

    fullscreen_action = QAction(window)
    texts.show(fullscreen_action.setText, "&Plein écran", fullscreen_action)
    fullscreen_action.setShortcut(QKeySequence("F11"))
    fullscreen_action.triggered.connect(toggle_fullscreen)
    view_menu.addAction(fullscreen_action)
    view_menu.addSeparator()

    zoom_in = QAction(window)
    texts.show(zoom_in.setText, "Zoom &avant", zoom_in)
    zoom_in.setShortcut(QKeySequence.StandardKey.ZoomIn)
    zoom_in.triggered.connect(lambda: view.setZoomFactor(min(2.0, view.zoomFactor() + 0.1)))
    view_menu.addAction(zoom_in)

    zoom_out = QAction(window)
    texts.show(zoom_out.setText, "Zoom a&rrière", zoom_out)
    zoom_out.setShortcut(QKeySequence.StandardKey.ZoomOut)
    zoom_out.triggered.connect(lambda: view.setZoomFactor(max(0.6, view.zoomFactor() - 0.1)))
    view_menu.addAction(zoom_out)

    zoom_reset = QAction(window)
    texts.show(zoom_reset.setText, "&Taille réelle", zoom_reset)
    zoom_reset.setShortcut(QKeySequence("Ctrl+0"))
    zoom_reset.triggered.connect(lambda: view.setZoomFactor(1.0))
    view_menu.addAction(zoom_reset)

    # ---- Tray icon, track notifications, desktop preferences -----------------
    tray_supported = QSystemTrayIcon.isSystemTrayAvailable()
    notifier = TrackNotifier(APP_ICON_NAME) if TrackNotifier.available() else None
    tray = QSystemTrayIcon(app.windowIcon(), window) if tray_supported else None
    net = QNetworkAccessManager(window)
    player_state: dict[str, Any] = {"state": None, "track_id": "unset", "track": None}

    options_menu = menu_bar.addMenu("")
    texts.show(options_menu.setTitle, "&Options", options_menu)
    tray_pref = QAction(window)
    texts.show(tray_pref.setText, "Réduire dans la zone de notification à la fermeture", tray_pref)
    tray_pref.setCheckable(True)
    tray_pref.setChecked(bool(prefs["close_to_tray"]) and tray_supported)
    tray_pref.setEnabled(tray_supported)
    if not tray_supported:
        texts.show(tray_pref.setText, "Réduire dans la zone de notification à la fermeture (non prise en charge par ce bureau)", tray_pref)
    notif_pref = QAction(window)
    texts.show(notif_pref.setText, "Notifications de changement de piste", notif_pref)
    notif_pref.setCheckable(True)
    notif_pref.setChecked(bool(prefs["notifications"]))
    notif_pref.setEnabled(notifier is not None or tray is not None)

    def store_prefs() -> None:
        prefs["close_to_tray"] = tray_pref.isChecked()
        prefs["notifications"] = notif_pref.isChecked()
        try:
            save_prefs(prefs)
        except OSError as exc:
            print(f"Préférences du bureau non enregistrées : {exc}", file=sys.stderr)

    tray_pref.toggled.connect(lambda _c: store_prefs())
    notif_pref.toggled.connect(lambda _c: store_prefs())
    options_menu.addAction(tray_pref)
    options_menu.addAction(notif_pref)

    def player_command(action: str) -> None:
        req = QNetworkRequest(QUrl(f"{base_url}/api/player/{action}"))
        req.setHeader(QNetworkRequest.KnownHeaders.ContentTypeHeader, "application/json")
        reply = net.post(req, b"{}" if action == "play" else b"")
        reply.finished.connect(reply.deleteLater)

    def toggle_play() -> None:
        player_command("pause" if player_state["state"] in ("playing", "paused") else "play")

    now_playing = QAction(window)
    texts.show(now_playing.setText, "Aucune lecture en cours", now_playing)
    now_playing.setEnabled(False)
    play_action = QAction(window)
    texts.show(play_action.setText, "Lecture / Pause", play_action)
    play_action.triggered.connect(toggle_play)
    prev_action = QAction(window)
    texts.show(prev_action.setText, "Piste précédente", prev_action)
    prev_action.triggered.connect(lambda: player_command("previous"))
    next_action = QAction(window)
    texts.show(next_action.setText, "Piste suivante", next_action)
    next_action.triggered.connect(lambda: player_command("next"))
    show_action = QAction(window)
    texts.show(show_action.setText, "Afficher Musicotekor", show_action)
    show_action.triggered.connect(activate_window)
    tray_quit = QAction(window)
    texts.show(tray_quit.setText, "Quitter", tray_quit)
    tray_quit.triggered.connect(quit_app)

    if tray is not None:
        tray_menu = QMenu(window)
        for act in (now_playing, None, play_action, prev_action, next_action, None, show_action, tray_quit):
            tray_menu.addSeparator() if act is None else tray_menu.addAction(act)
        tray.setContextMenu(tray_menu)
        tray.setToolTip("Musicotekor")
        tray.activated.connect(
            lambda reason: activate_window() if reason == QSystemTrayIcon.ActivationReason.Trigger else None
        )
        tray.show()

    def on_status(reply) -> None:
        reply.deleteLater()
        if reply.error() != QNetworkReply.NetworkError.NoError:
            return
        try:
            status = json.loads(bytes(reply.readAll().data()).decode("utf-8"))
        except ValueError:
            return
        track = status.get("current_track") or None
        track_id = track.get("id") if track else None
        player_state["state"] = status.get("state")
        texts.show(play_action.setText, "Pause" if status.get("state") == "playing" else "Lecture", play_action)
        if track_id != player_state["track_id"]:
            first_poll = player_state["track_id"] == "unset"
            player_state["track_id"] = track_id
            if track:
                summary, body = notification_text(track)
                texts.forget(now_playing)
                now_playing.setText(f"♪ {summary}" + (f" — {body}" if body else ""))
                if tray is not None:
                    tray.setToolTip(f"Musicotekor — {summary}")
                if (
                    not first_poll
                    and notif_pref.isChecked()
                    and status.get("state") == "playing"
                    and not window.isActiveWindow()
                ):
                    if notifier is not None:
                        notifier.notify(summary, body)
                    elif tray is not None:
                        tray.showMessage(summary, body, app.windowIcon(), 5000)
            else:
                texts.show(now_playing.setText, "Aucune lecture en cours", now_playing)
                if tray is not None:
                    tray.setToolTip("Musicotekor")

    def poll_status() -> None:
        reply = net.get(QNetworkRequest(QUrl(f"{base_url}/api/player/status")))
        reply.finished.connect(lambda r=reply: on_status(r))

    status_timer = QTimer(window)
    status_timer.timeout.connect(poll_status)
    status_timer.start(1500)
    QTimer.singleShot(300, poll_status)

    def on_settings(reply) -> None:
        reply.deleteLater()
        if reply.error() == QNetworkReply.NetworkError.NoError:
            texts.switch(language_of(bytes(reply.readAll().data()), QLocale.system().uiLanguages()))

    def read_language(_ok: bool = True) -> None:
        reply = net.get(QNetworkRequest(QUrl(f"{base_url}/api/settings")))
        reply.finished.connect(lambda r=reply: on_settings(r))

    # The interface loads its page again when the language changes: the menus then follow.
    view.loadFinished.connect(read_language)

    if guard is not None:
        guard.listen(activate_window)

    help_menu = menu_bar.addMenu("")
    texts.show(help_menu.setTitle, "&Aide", help_menu)
    about_action = QAction(window)
    texts.show(about_action.setText, "À propos de Musicothèque", about_action)
    about_action.triggered.connect(
        lambda: QMessageBox.about(
            window,
            texts("À propos de Musicothèque"),
            texts(
                "Musicothèque — Bibliothèque et lecteur musical local hors ligne.\n\n"
                "Vos fichiers audio originaux sont consultés strictement en lecture seule : "
                "aucun fichier n'est déplacé, copié, renommé ou modifié."
            ),
        )
    )
    help_menu.addAction(about_action)

    original_close_event = window.closeEvent

    def on_close_event(event) -> None:
        if not really_quitting["value"] and tray is not None and tray_pref.isChecked() and tray.isVisible():
            event.ignore()
            window.hide()
            return
        status_timer.stop()
        if tray is not None:
            tray.hide()
        cleanup()
        original_close_event(event)
        app.quit()

    window.closeEvent = on_close_event  # type: ignore[method-assign]
    app.aboutToQuit.connect(cleanup)

    # Allow SIGINT/SIGTERM from terminal to cleanly close the Qt event loop.
    def _handle_signal(_signum, _frame) -> None:
        QTimer.singleShot(0, quit_app)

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
        "--paths",
        action="store_true",
        help="Afficher l'emplacement des données personnelles (configuration, base, cache, journaux) et quitter.",
    )
    parser.add_argument(
        "--version",
        action="store_true",
        help="Afficher la version et quitter.",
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
    if args.version:
        from backend import __version__

        print(f"Musicotekor {__version__}")
        return 0
    if args.paths:
        from backend.utils.paths import describe_paths

        for key, value in describe_paths().items():
            print(f"{key:12} {value}")
        return 0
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

    # Until a run loop installs its own handler, SIGTERM must still stop the backend we started:
    # otherwise a stop request during startup leaves an orphan backend (own session).
    previous_sigterm = signal.signal(signal.SIGTERM, _interrupt_startup)
    try:
        return _launch(args, base_url)
    except KeyboardInterrupt:
        for proc in list(_SPAWNED_BACKENDS):
            stop_backend_subprocess(proc)
        print("Démarrage interrompu : le backend local a été arrêté.", file=sys.stderr)
        return 130
    finally:
        _SPAWNED_BACKENDS.clear()
        if signal.getsignal(signal.SIGTERM) is _interrupt_startup:
            signal.signal(signal.SIGTERM, previous_sigterm)


def _interrupt_startup(_signum, _frame) -> None:
    raise KeyboardInterrupt


def _launch(args: argparse.Namespace, base_url: str) -> int:
    qt_mode = not args.backend_only and not args.browser and has_qt_webengine()
    guard = None
    if qt_mode:
        from desktop.integration import DesktopInstanceGuard

        _create_qt_app(sys.argv)
        guard = DesktopInstanceGuard()
        if not guard.try_become_primary():
            if DesktopInstanceGuard.activate_primary(guard.socket_path):
                print("Musicotekor est déjà ouvert : la fenêtre existante a été mise au premier plan.")
                return 0
            message = "Une autre fenêtre Musicotekor est en cours d'ouverture ou ne répond pas."
            print(message, file=sys.stderr)
            _show_startup_error(message)
            return 1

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
            if backend_proc is not None and backend_proc.poll() is not None:
                exc = BackendStartError(str(exc), backend_proc.returncode)
            message = describe_backend_failure(exc, base_url)
            print(f"Échec du démarrage du backend local : {message}", file=sys.stderr)
            stop_backend_subprocess(backend_proc)
            if qt_mode:
                _show_startup_error(message)
            if guard is not None:
                guard.release()
            return 1
    else:
        print(f"Connexion à l'instance locale existante sur {base_url} (moteur={existing_health.get('engine')}).")

    if args.backend_only:
        return _run_browser_fallback(base_url, backend_proc, open_browser=False)

    if args.browser:
        return _run_browser_fallback(base_url, backend_proc, open_browser=True)

    if qt_mode:
        return _run_qt_desktop(base_url, backend_proc, guard)

    fallback_msg = (
        "Qt WebEngine (PySide6) n'est pas disponible dans cet environnement.\n"
        "Repli automatique vers le navigateur système.\n"
        "Pour activer la fenêtre desktop native sous Debian :\n"
        "  sudo apt install python3-pyside6.qtwebenginewidgets\n"
        "  (ou, en développement : pip install -r desktop/requirements.txt)"
    )
    return _run_browser_fallback(base_url, backend_proc, open_browser=True, reason=fallback_msg)


if __name__ == "__main__":
    raise SystemExit(main())

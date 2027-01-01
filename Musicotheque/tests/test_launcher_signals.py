"""The launcher never leaves an orphan backend, even when stopped during startup.

Regression: SIGTERM received between « the backend answers » and « the launcher has
installed its signal handler » killed the launcher at once; the backend, started in
its own session, kept running (seen in the package install test, after a reinstall).
"""

from __future__ import annotations

import os
import signal
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _answers(url: str) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=0.5) as r:
            return r.status == 200
    except OSError:
        return False


@pytest.mark.parametrize("attempt", range(3))
def test_sigterm_during_startup_stops_the_backend(tmp_path: Path, attempt: int) -> None:
    port = _free_port()
    health = f"http://127.0.0.1:{port}/api/health"
    data_dir = tmp_path / "data"
    env = {
        **os.environ,
        "MUSICOTHEQUE_CONFIG_DIR": str(tmp_path / "cfg"),
        "MUSICOTHEQUE_DATA_DIR": str(data_dir),
        "MUSICOTHEQUE_LOG_DIR": str(tmp_path / "logs"),
        "MUSICOTHEQUE_CACHE_DIR": str(tmp_path / "cache"),
        "MUSICOTHEQUE_AUDIO_ENGINE": "null",
        "MUSICOTEKOR_MPRIS": "0",
    }
    launcher = subprocess.Popen(
        [sys.executable, "-m", "desktop.main", "--backend-only", "--port", str(port)],
        cwd=ROOT,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        deadline = time.monotonic() + 30
        while not _answers(health):
            assert launcher.poll() is None, "le lanceur s'est arrêté avant le backend"
            assert time.monotonic() < deadline, "le backend n'a pas démarré"
            time.sleep(0.02)
        # Stop at the first answer: the launcher has most likely not noticed yet.
        launcher.send_signal(signal.SIGTERM)
        launcher.wait(timeout=15)

        deadline = time.monotonic() + 10
        while _answers(health) and time.monotonic() < deadline:
            time.sleep(0.1)
        assert not _answers(health), "backend orphelin : il répond encore après l'arrêt du lanceur"
    finally:
        if launcher.poll() is None:
            launcher.kill()
        lock = data_dir / "musicotheque.db.lock"  # holds the backend PID
        try:
            pid = int(lock.read_text().strip() or 0)
        except (OSError, ValueError):
            pid = 0
        if pid and _answers(health):
            os.kill(pid, signal.SIGKILL)

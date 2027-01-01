"""System information and manual update check."""

from __future__ import annotations

import platform
import sys
from pathlib import Path

from fastapi import APIRouter, Depends

from ... import __release_date__, __version__
from ...utils import updates
from ..dependencies import AppServices, get_services

router = APIRouter(prefix="/api/system", tags=["system"])

PACKAGE_INSTALL_ROOT = Path("/usr/lib/musicotekor")


def _installation() -> dict[str, str]:
    """How this copy was installed: Debian package or source tree."""
    code_root = Path(__file__).resolve().parents[3]
    if code_root == PACKAGE_INSTALL_ROOT:
        return {
            "type": "debian",
            "label": "Paquet Debian (musicotekor)",
            "path": str(code_root),
            "update_hint": "sudo apt install ./musicotekor_<version>_all.deb",
        }
    return {
        "type": "source",
        "label": "Copie de développement (dépôt Git)",
        "path": str(code_root),
        "update_hint": "git pull puis ./scripts/install.sh --all",
    }


def _os_name() -> str:
    try:
        for line in Path("/etc/os-release").read_text(encoding="utf-8").splitlines():
            if line.startswith("PRETTY_NAME="):
                return line.split("=", 1)[1].strip().strip('"')
    except OSError:
        pass
    return platform.platform()


@router.get("/info")
def system_info(services: AppServices = Depends(get_services)):
    return {
        "app_name": "Musicotekor",
        "version": __version__,
        "release_date": __release_date__,
        "installation": _installation(),
        "os": _os_name(),
        "python_version": platform.python_version(),
        "python_executable": sys.executable,
        "audio_engine": services.player.engine.info.name,
        "config_file": str(services.config.path),
        "database": str(services.library.db.db_path),
        "releases_url": updates.RELEASES_PAGE_URL,
        "update_check": updates.load_last_check(),
    }


@router.post("/check-updates")
def check_updates():
    """Manual check only (the user's click): reads release metadata, installs nothing."""
    return updates.check_for_updates(__version__)

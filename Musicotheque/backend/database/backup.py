"""Safe SQLite backup, integrity check, and restore helpers."""

from __future__ import annotations

import os
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..utils.logger import get_logger
from ..utils.paths import get_backups_dir
from ..utils.security import SecurityValidationError, is_within_directory

logger = get_logger("database.backup")

BACKUP_FILENAME_RE = re.compile(r"^[A-Za-z0-9._-]+\.db$")
DEFAULT_MAX_BACKUPS = 20


def resolve_backups_dir(db_path: Path | None = None) -> Path:
    """Return the dedicated backups directory (adjacent to db_path when overridden in tests)."""
    env_override = os.environ.get("MUSICOTHEQUE_BACKUPS_DIR", "").strip()
    if env_override:
        path = Path(env_override).expanduser()
        path.mkdir(parents=True, exist_ok=True)
        return path
    if db_path is not None:
        path = Path(db_path).resolve().parent / "backups"
        path.mkdir(parents=True, exist_ok=True)
        return path
    return get_backups_dir()


def _sanitize_label(label: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_-]+", "_", label.strip()).strip("_")
    return cleaned[:48] or "manual"


def verify_sqlite_file(file_path: Path) -> tuple[bool, str]:
    """Run SQLite PRAGMA integrity_check read-only on a database or backup file."""
    resolved = Path(os.path.realpath(str(file_path)))
    if not resolved.is_file():
        return False, "Fichier introuvable."
    conn: sqlite3.Connection | None = None
    try:
        conn = sqlite3.connect(f"file:{resolved}?mode=ro", uri=True, timeout=5.0)
        row = conn.execute("PRAGMA integrity_check").fetchone()
        if row and str(row[0]).lower() == "ok":
            return True, "ok"
        return False, str(row[0]) if row else "Vérification d'intégrité vide."
    except sqlite3.Error as exc:
        return False, f"Erreur SQLite : {exc}"
    finally:
        if conn is not None:
            conn.close()


def backup_sqlite_file(
    db_path: Path,
    *,
    label: str = "manual",
    backups_dir: Path | None = None,
    keep_latest: int = DEFAULT_MAX_BACKUPS,
) -> dict[str, Any] | None:
    """Create a consistent online backup using SQLite's backup API.

    Returns backup metadata dict, or None if source DB does not exist or is empty.
    """
    source_path = Path(os.path.realpath(str(db_path)))
    if not source_path.is_file() or source_path.stat().st_size == 0:
        return None

    target_dir = backups_dir or resolve_backups_dir(source_path)
    target_dir.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    safe_label = _sanitize_label(label)
    filename = f"musicotheque_{safe_label}_{timestamp}.db"
    target_path = target_dir / filename

    # Avoid overwriting if two backups happen within the same second.
    counter = 1
    while target_path.exists():
        filename = f"musicotheque_{safe_label}_{timestamp}_{counter}.db"
        target_path = target_dir / filename
        counter += 1

    src_conn: sqlite3.Connection | None = None
    dst_conn: sqlite3.Connection | None = None
    try:
        src_conn = sqlite3.connect(str(source_path), timeout=10.0)
        dst_conn = sqlite3.connect(str(target_path), timeout=10.0)
        src_conn.backup(dst_conn)
        dst_conn.commit()
    except sqlite3.Error as exc:
        if target_path.exists():
            try:
                target_path.unlink()
            except OSError:
                pass
        raise RuntimeError(f"Échec de la sauvegarde SQLite : {exc}") from exc
    finally:
        if dst_conn is not None:
            dst_conn.close()
        if src_conn is not None:
            src_conn.close()

    ok, detail = verify_sqlite_file(target_path)
    if not ok:
        try:
            target_path.unlink()
        except OSError:
            pass
        raise RuntimeError(f"Sauvegarde corrompue détectée ({detail}).")

    if keep_latest > 0:
        _prune_old_backups(target_dir, keep_latest=keep_latest)

    st = target_path.stat()
    logger.info("Sauvegarde SQLite créée : %s (%d octets)", target_path.name, st.st_size)
    return {
        "filename": target_path.name,
        "path": str(target_path),
        "size_bytes": int(st.st_size),
        "label": safe_label,
        "created_at": datetime.fromtimestamp(st.st_mtime, tz=timezone.utc).isoformat(),
        "integrity": "ok",
    }


def _prune_old_backups(target_dir: Path, *, keep_latest: int) -> None:
    files = sorted(
        (p for p in target_dir.iterdir() if p.is_file() and BACKUP_FILENAME_RE.match(p.name)),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    for stale in files[keep_latest:]:
        try:
            stale.unlink()
        except OSError:
            pass


def list_backups(db_path: Path | None = None, *, backups_dir: Path | None = None) -> list[dict[str, Any]]:
    """List available SQLite backups inside the dedicated backups directory."""
    target_dir = backups_dir or resolve_backups_dir(db_path)
    if not target_dir.is_dir():
        return []
    items: list[dict[str, Any]] = []
    for entry in sorted(target_dir.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
        if not entry.is_file() or not BACKUP_FILENAME_RE.match(entry.name):
            continue
        if not is_within_directory(entry, target_dir):
            continue
        st = entry.stat()
        parts = entry.stem.split("_")
        label = parts[1] if len(parts) >= 3 and parts[0] == "musicotheque" else "backup"
        items.append(
            {
                "filename": entry.name,
                "size_bytes": int(st.st_size),
                "label": label,
                "created_at": datetime.fromtimestamp(st.st_mtime, tz=timezone.utc).isoformat(),
            }
        )
    return items


def validate_backup_filename(filename: str, target_dir: Path) -> Path:
    """Strictly validate that filename is a bare backup filename inside target_dir."""
    if not filename or not isinstance(filename, str):
        raise SecurityValidationError("Nom de sauvegarde requis.")
    if "/" in filename or "\\" in filename or ".." in filename or "\x00" in filename:
        raise SecurityValidationError("Nom de sauvegarde invalide (traversée refusée).")
    if not BACKUP_FILENAME_RE.match(filename):
        raise SecurityValidationError("Format de nom de sauvegarde invalide.")
    candidate = target_dir / filename
    if not is_within_directory(candidate, target_dir):
        raise SecurityValidationError("Chemin de sauvegarde hors répertoire autorisé.")
    if not candidate.is_file():
        raise FileNotFoundError(f"Sauvegarde introuvable : {filename}")
    return candidate


def restore_backup_file(
    db_path: Path,
    filename: str,
    *,
    backups_dir: Path | None = None,
) -> dict[str, Any]:
    """Safely restore a verified SQLite backup into db_path after creating a safety snapshot."""
    target_dir = backups_dir or resolve_backups_dir(db_path)
    backup_path = validate_backup_filename(filename, target_dir)

    ok, detail = verify_sqlite_file(backup_path)
    if not ok:
        raise ValueError(f"La sauvegarde sélectionnée est invalide ({detail}).")

    safety_backup = None
    if Path(db_path).is_file() and Path(db_path).stat().st_size > 0:
        safety_backup = backup_sqlite_file(db_path, label="pre-restore", backups_dir=target_dir)

    src_conn: sqlite3.Connection | None = None
    dst_conn: sqlite3.Connection | None = None
    try:
        src_conn = sqlite3.connect(f"file:{os.path.realpath(str(backup_path))}?mode=ro", uri=True, timeout=10.0)
        dst_conn = sqlite3.connect(str(db_path), timeout=10.0)
        src_conn.backup(dst_conn)
        dst_conn.commit()
    except sqlite3.Error as exc:
        raise RuntimeError(f"Échec de la restauration SQLite : {exc}") from exc
    finally:
        if dst_conn is not None:
            dst_conn.close()
        if src_conn is not None:
            src_conn.close()

    ok_after, detail_after = verify_sqlite_file(db_path)
    if not ok_after:
        raise RuntimeError(f"Base restaurée invalide ({detail_after}).")

    logger.info("Base SQLite restaurée depuis %s", backup_path.name)
    return {
        "restored_from": backup_path.name,
        "safety_backup": safety_backup["filename"] if safety_backup else None,
        "integrity": "ok",
    }

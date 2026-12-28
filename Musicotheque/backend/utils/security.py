"""Security helpers: path confinement, loopback enforcement, and Origin validation."""

from __future__ import annotations

import ipaddress
import os
from pathlib import Path
from typing import Iterable
from urllib.parse import urlparse

# System directories that must never be blindly indexed as music roots.
FORBIDDEN_SYSTEM_ROOTS = (
    "/",
    "/bin",
    "/boot",
    "/dev",
    "/etc",
    "/lib",
    "/lib32",
    "/lib64",
    "/libx32",
    "/proc",
    "/root",
    "/run",
    "/sbin",
    "/snap",
    "/sys",
    "/usr",
    "/var",
)

# Subtrees inside /var or /run that are sometimes mount roots are excluded
# except explicit user mounts under /media, /mnt, /run/media/<user>, /home.
ALLOWED_SYSTEM_MOUNT_PREFIXES = (
    "/run/media/",
    "/media/",
    "/mnt/",
)

DEFAULT_ALLOWED_HOSTS = frozenset({"127.0.0.1", "localhost", "::1", "[::1]", "testserver"})


class SecurityValidationError(ValueError):
    """Raised when a path, host, or origin fails local security checks."""


def is_loopback_host(host: str) -> bool:
    """Return True if host resolves strictly to a loopback address or localhost."""
    cleaned = host.strip().lower().strip("[]")
    if cleaned == "localhost":
        return True
    try:
        return ipaddress.ip_address(cleaned).is_loopback
    except ValueError:
        return False


def normalize_path(raw_path: str | os.PathLike[str], *, resolve_symlinks: bool = True) -> Path:
    """Normalize a filesystem path and expand '~'."""
    if not raw_path or "\x00" in str(raw_path):
        raise SecurityValidationError("Chemin invalide.")
    candidate = Path(str(raw_path)).expanduser()
    if resolve_symlinks:
        return Path(os.path.realpath(candidate))
    return Path(os.path.abspath(candidate))


def is_within_directory(candidate: str | os.PathLike[str], base_dir: str | os.PathLike[str]) -> bool:
    """Verify strictly that candidate resolves inside base_dir (trailing sep check)."""
    resolved_candidate = str(normalize_path(candidate, resolve_symlinks=True))
    resolved_base = str(normalize_path(base_dir, resolve_symlinks=True))
    if resolved_base == os.sep:
        return resolved_candidate.startswith(os.sep)
    return resolved_candidate == resolved_base or resolved_candidate.startswith(resolved_base + os.sep)


def is_path_in_allowed_locations(
    file_path: str | os.PathLike[str],
    allowed_roots: Iterable[str | os.PathLike[str]],
) -> bool:
    """Return True only if file_path resolves inside at least one enabled scan root."""
    try:
        resolved = normalize_path(file_path, resolve_symlinks=True)
    except SecurityValidationError:
        return False

    for root in allowed_roots:
        if not root:
            continue
        try:
            if is_within_directory(resolved, root):
                return True
        except SecurityValidationError:
            continue
    return False


def validate_scan_location_path(raw_path: str) -> Path:
    """Validate a user-supplied scan directory against dangerous system roots."""
    if not raw_path or not isinstance(raw_path, str):
        raise SecurityValidationError("Le chemin d'emplacement est requis.")
    if "\x00" in raw_path:
        raise SecurityValidationError("Caractère nul interdit dans le chemin.")

    expanded = Path(raw_path).expanduser()
    if not expanded.is_absolute():
        raise SecurityValidationError("Le chemin d'emplacement doit être absolu.")

    resolved = normalize_path(expanded, resolve_symlinks=True)
    resolved_str = str(resolved)

    # Reject exact root or forbidden system directories (unless /run/media/... etc.).
    if resolved_str == "/":
        raise SecurityValidationError("L'indexation de la racine système '/' est interdite.")

    is_explicit_mount = any(resolved_str.startswith(prefix) for prefix in ALLOWED_SYSTEM_MOUNT_PREFIXES)
    if not is_explicit_mount:
        for forbidden in FORBIDDEN_SYSTEM_ROOTS:
            if forbidden == "/":
                continue
            if resolved_str == forbidden or resolved_str.startswith(forbidden + os.sep):
                raise SecurityValidationError(
                    f"L'emplacement '{resolved_str}' appartient à un répertoire système protégé."
                )

    return resolved


def validate_origin(origin: str | None, allowed_origins: Iterable[str]) -> bool:
    """Validate HTTP/WebSocket Origin header strictly against local allowlist."""
    if origin is None or origin == "":
        # Non-browser desktop/CLI local clients typically omit Origin.
        return True
    if origin == "null":
        return False

    parsed = urlparse(origin)
    if parsed.scheme not in {"http", "https"}:
        return False
    if not parsed.hostname:
        return False

    normalized_allowed = {o.rstrip("/").lower() for o in allowed_origins if o and o != "*"}
    if origin.rstrip("/").lower() in normalized_allowed:
        return True

    # Allow any loopback origin on http/https for local dev ports.
    return is_loopback_host(parsed.hostname)


def validate_host_header(host_header: str | None, extra_hosts: Iterable[str] = ()) -> bool:
    """Reject unexpected Host headers to defend against DNS rebinding."""
    if not host_header:
        return False

    raw = host_header.strip().lower()
    # Strip port cleanly while supporting IPv6 literals like [::1]:8765.
    if raw.startswith("["):
        end = raw.find("]")
        hostname = raw[1:end] if end != -1 else raw
    else:
        hostname = raw.split(":", 1)[0]

    allowed = set(DEFAULT_ALLOWED_HOSTS) | {h.strip().lower() for h in extra_hosts}
    return hostname in allowed or is_loopback_host(hostname)


def find_mount_point(path: str | os.PathLike[str]) -> str:
    """Find the nearest existing Linux mount point for a path."""
    current = Path(os.path.abspath(str(path)))
    while not current.exists() and current != current.parent:
        current = current.parent
    while not os.path.ismount(current) and current != current.parent:
        current = current.parent
    return str(current)


def get_device_id(path: str | os.PathLike[str]) -> int | None:
    """Return st_dev integer for a path if accessible, else None."""
    try:
        return os.stat(path).st_dev
    except OSError:
        return None

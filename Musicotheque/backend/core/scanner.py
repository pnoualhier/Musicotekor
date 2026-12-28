"""Recursive, read-only, cancellable audio file scanner."""

from __future__ import annotations

import os
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable

from ..utils.logger import get_logger
from ..utils.security import is_within_directory

logger = get_logger("core.scanner")


@dataclass(slots=True)
class DiscoveredFile:
    """Metadata stub returned by the scanner before Mutagen extraction."""

    path: str
    filename: str
    extension: str
    size: int
    mtime: float
    stat_result: os.stat_result | None = None


@dataclass(slots=True)
class ScanError:
    path: str
    message: str


@dataclass(slots=True)
class ScanResult:
    root_path: str
    files: list[DiscoveredFile] = field(default_factory=list)
    errors: list[ScanError] = field(default_factory=list)
    directories_scanned: int = 0
    files_skipped: int = 0
    cancelled: bool = False


class MusicScanner:
    """Scans user-configured directories for supported audio files.

    Guarantees:
    - Never modifies, renames, moves, or copies source files.
    - Does not follow symlinks recursively by default.
    - Excludes hidden files/directories and configurable directory names/paths.
    - Supports safe cooperative cancellation.
    """

    def __init__(
        self,
        supported_extensions: Iterable[str],
        excluded_directories: Iterable[str] = (),
        *,
        exclude_hidden: bool = True,
        follow_symlinks: bool = False,
    ) -> None:
        self.supported_extensions = {
            ext.lower() if ext.startswith(".") else f".{ext.lower()}"
            for ext in supported_extensions
        }
        self.excluded_dir_names: set[str] = set()
        self.excluded_abs_paths: set[str] = set()
        for entry in excluded_directories:
            cleaned = str(entry).strip()
            if not cleaned:
                continue
            if os.path.isabs(cleaned):
                self.excluded_abs_paths.add(os.path.realpath(cleaned))
            else:
                self.excluded_dir_names.add(cleaned.lower())
        self.exclude_hidden = exclude_hidden
        self.follow_symlinks = follow_symlinks

    def _is_hidden(self, name: str) -> bool:
        return name.startswith(".")

    def _is_dir_excluded(self, dir_path: str, dir_name: str) -> bool:
        if self.exclude_hidden and self._is_hidden(dir_name):
            return True
        if dir_name.lower() in self.excluded_dir_names:
            return True
        for abs_excluded in self.excluded_abs_paths:
            if is_within_directory(dir_path, abs_excluded):
                return True
        return False

    def is_supported_file(self, filename: str) -> bool:
        if self.exclude_hidden and self._is_hidden(filename):
            return False
        _, ext = os.path.splitext(filename)
        return ext.lower() in self.supported_extensions

    def scan_directory(
        self,
        root_path: str | os.PathLike[str],
        *,
        cancel_event: threading.Event | None = None,
        progress_callback: Callable[[int, str], None] | None = None,
    ) -> ScanResult:
        """Recursively scan root_path for supported audio files."""
        canonical_root = os.path.realpath(str(root_path))
        result = ScanResult(root_path=canonical_root)

        if not os.path.exists(canonical_root):
            result.errors.append(ScanError(path=canonical_root, message="Emplacement introuvable ou déconnecté."))
            return result
        if not os.path.isdir(canonical_root):
            result.errors.append(ScanError(path=canonical_root, message="Le chemin n'est pas un répertoire."))
            return result

        # Track visited (st_dev, st_ino) pairs to guard against directory loops even if symlinks were enabled.
        visited_dirs: set[tuple[int, int]] = set()
        stack: list[str] = [canonical_root]

        while stack:
            if cancel_event is not None and cancel_event.is_set():
                result.cancelled = True
                logger.info("Scan annulé pour %s (%d fichiers trouvés).", canonical_root, len(result.files))
                break

            current_dir = stack.pop()
            try:
                dir_stat = os.stat(current_dir)
                dir_key = (dir_stat.st_dev, dir_stat.st_ino)
                if dir_key in visited_dirs:
                    continue
                visited_dirs.add(dir_key)
                entries = list(os.scandir(current_dir))
            except PermissionError as exc:
                result.errors.append(ScanError(path=current_dir, message=f"Permission refusée : {exc}"))
                logger.warning("Permission refusée sur %s : %s", current_dir, exc)
                continue
            except OSError as exc:
                result.errors.append(ScanError(path=current_dir, message=f"Erreur d'accès : {exc}"))
                logger.warning("Erreur lecture dossier %s : %s", current_dir, exc)
                continue

            result.directories_scanned += 1
            entries.sort(key=lambda e: e.name.lower())

            for entry in entries:
                if cancel_event is not None and cancel_event.is_set():
                    result.cancelled = True
                    break

                entry_path = entry.path
                try:
                    # Strictly skip symlinks unless follow_symlinks=True.
                    is_link = entry.is_symlink()
                    if is_link and not self.follow_symlinks:
                        result.files_skipped += 1
                        continue

                    if entry.is_dir(follow_symlinks=self.follow_symlinks):
                        if self._is_dir_excluded(entry_path, entry.name):
                            continue
                        # Verify resolved path remains inside canonical_root when skipping symlink escapes.
                        if self.follow_symlinks and not is_within_directory(entry_path, canonical_root):
                            continue
                        stack.append(entry_path)
                        continue

                    if not entry.is_file(follow_symlinks=self.follow_symlinks):
                        continue

                    if not self.is_supported_file(entry.name):
                        result.files_skipped += 1
                        continue

                    resolved_file = os.path.realpath(entry_path)
                    if not is_within_directory(resolved_file, canonical_root):
                        result.files_skipped += 1
                        continue

                    st = entry.stat(follow_symlinks=self.follow_symlinks)
                    _, ext = os.path.splitext(entry.name)
                    result.files.append(
                        DiscoveredFile(
                            path=resolved_file,
                            filename=entry.name,
                            extension=ext.lower().lstrip("."),
                            size=int(st.st_size),
                            mtime=float(st.st_mtime),
                            stat_result=st,
                        )
                    )
                    if progress_callback is not None:
                        progress_callback(len(result.files), resolved_file)
                except PermissionError as exc:
                    result.errors.append(ScanError(path=entry_path, message=f"Permission refusée : {exc}"))
                except OSError as exc:
                    result.errors.append(ScanError(path=entry_path, message=f"Erreur fichier : {exc}"))

        return result

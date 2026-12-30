"""Local XDG disk cache for authentic album cover art (embedded -> folder -> none)."""

from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..utils.logger import get_logger
from ..utils.paths import get_cover_cache_dir
from .metadata import extract_embedded_cover, find_folder_cover

logger = get_logger("core.cover_cache")

ALLOWED_IMAGE_MIMES = {"image/jpeg", "image/png", "image/webp", "image/gif"}


class CoverCache:
    """Stores authentic extracted/folder album covers on disk under XDG cache.

    Never fabricates or caches generic placeholders as authentic cover art.
    """

    def __init__(self, cache_dir: Path | None = None) -> None:
        self._dir = cache_dir or get_cover_cache_dir()
        self._dir.mkdir(parents=True, exist_ok=True)

    @property
    def cache_dir(self) -> Path:
        return self._dir

    def _paths(self, album_id: int) -> tuple[Path, Path]:
        safe_id = int(album_id)
        return self._dir / f"album_{safe_id}.img", self._dir / f"album_{safe_id}.meta.json"

    def get(self, album_id: int) -> tuple[bytes, str, str] | None:
        """Return (bytes, mime_type, source) from disk cache if present."""
        img_path, meta_path = self._paths(album_id)
        if not img_path.is_file() or not meta_path.is_file():
            return None
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            mime = str(meta.get("mime", "image/jpeg"))
            source = str(meta.get("source", "embedded"))
            if mime not in ALLOWED_IMAGE_MIMES:
                return None
            return img_path.read_bytes(), mime, source
        except (OSError, json.JSONDecodeError, ValueError):
            return None

    def put(self, album_id: int, data: bytes, mime: str, source: str) -> None:
        """Atomically persist cover bytes and sidecar metadata."""
        if not data or mime not in ALLOWED_IMAGE_MIMES:
            return
        self._dir.mkdir(parents=True, exist_ok=True)
        img_path, meta_path = self._paths(album_id)

        fd, tmp_img = tempfile.mkstemp(prefix=".cover-", suffix=".tmp", dir=str(self._dir))
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(data)
            os.replace(tmp_img, img_path)
        except OSError:
            try:
                os.unlink(tmp_img)
            except OSError:
                pass
            return

        meta_payload = {
            "album_id": int(album_id),
            "mime": mime,
            "source": source,
            "size_bytes": len(data),
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        try:
            meta_path.write_text(json.dumps(meta_payload, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass

    def invalidate(self, album_id: int) -> None:
        img_path, meta_path = self._paths(album_id)
        for p in (img_path, meta_path):
            try:
                if p.exists():
                    p.unlink()
            except OSError:
                pass

    def resolve_and_cache(
        self,
        album_id: int,
        track_paths: list[str],
        *,
        is_authorized: Any,
    ) -> tuple[bytes, str, str] | None:
        """Resolve authentic cover with priority: cache -> embedded -> folder -> None."""
        cached = self.get(album_id)
        if cached is not None:
            return cached

        authorized_paths = [p for p in track_paths if p and is_authorized(p)]
        # Priority 1: Embedded cover inside audio files.
        for path in authorized_paths:
            embedded = extract_embedded_cover(path)
            if embedded is not None:
                data, mime = embedded
                if mime not in ALLOWED_IMAGE_MIMES:
                    mime = "image/jpeg"
                self.put(album_id, data, mime, "embedded")
                return data, mime, "embedded"

        # Priority 2: Authentic local folder cover (cover.jpg, folder.jpg, front.jpg, album.jpg).
        checked_dirs: set[str] = set()
        for path in authorized_paths:
            parent_dir = str(Path(os.path.realpath(path)).parent)
            if parent_dir in checked_dirs:
                continue
            checked_dirs.add(parent_dir)
            folder_match = find_folder_cover(path)
            if folder_match is None:
                continue
            img_file, mime = folder_match
            if not is_authorized(str(img_file)):
                continue
            try:
                data = img_file.read_bytes()
            except OSError:
                continue
            if data:
                self.put(album_id, data, mime, "folder")
                return data, mime, "folder"

        return None

    def get_stats(self) -> dict[str, Any]:
        if not self._dir.is_dir():
            return {"cache_dir": str(self._dir), "items": 0, "size_bytes": 0}
        count = 0
        total_bytes = 0
        for entry in self._dir.iterdir():
            if not entry.is_file():
                continue
            try:
                total_bytes += entry.stat().st_size
                if entry.name.endswith(".img"):
                    count += 1
            except OSError:
                continue
        return {
            "cache_dir": str(self._dir),
            "items": count,
            "size_bytes": total_bytes,
        }

    def purge(self, *, valid_album_ids: set[int] | None = None, remove_all: bool = False) -> dict[str, Any]:
        """Remove unused (or all) cached album covers without ever touching source audio files."""
        removed = 0
        freed_bytes = 0
        if not self._dir.is_dir():
            return {"removed_files": 0, "freed_bytes": 0}

        for entry in list(self._dir.iterdir()):
            if not entry.is_file() or not entry.name.startswith("album_"):
                continue
            should_remove = remove_all
            if not should_remove and valid_album_ids is not None:
                stem_id = entry.name.split(".", 1)[0].removeprefix("album_")
                try:
                    aid = int(stem_id)
                    should_remove = aid not in valid_album_ids
                except ValueError:
                    should_remove = True
            if not should_remove:
                continue
            try:
                size = entry.stat().st_size
                entry.unlink()
                removed += 1
                freed_bytes += size
            except OSError:
                continue

        return {"removed_files": removed, "freed_bytes": freed_bytes}

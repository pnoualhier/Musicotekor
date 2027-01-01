"""Local artist images. Nothing is ever downloaded.

Priority: image chosen by the user, then an ``artist.*`` file in a folder named after the artist,
then the cover of a representative album, then none (the interface shows its placeholder).
Only deduced associations are cached in SQLite: they can never replace the user's own image,
which is a separate file kept in the application data folder.
"""

from __future__ import annotations

import hashlib
import os
import tempfile
from pathlib import Path
from typing import Any, Callable

from sqlalchemy import case, delete, desc, func, or_, select

from ..database.database import DatabaseManager
from ..database.models import Album, Artist, ArtistImage, FileAvailability, Track, utcnow
from ..utils.logger import get_logger

logger = get_logger("core.artist_images")

MAX_IMAGE_BYTES = 8 * 1024 * 1024
ARTIST_FILE_STEMS = ("artist", "artiste", "band")
_EXTENSIONS = (".jpg", ".jpeg", ".png", ".webp")
ALBUM_CANDIDATES = 5

ImageResult = tuple[bytes, str, str]


class ArtistImageError(ValueError):
    """The submitted image was refused."""


def sniff_image(data: bytes) -> str | None:
    """Image type from its first bytes: neither the file name nor a declared type is trusted."""
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def _read_image(path: str) -> tuple[bytes, str] | None:
    try:
        if not 0 < os.path.getsize(path) <= MAX_IMAGE_BYTES:
            return None
        data = Path(path).read_bytes()
    except OSError:
        return None
    mime = sniff_image(data)
    return (data, mime) if mime else None


class ArtistImages:
    def __init__(
        self,
        db: DatabaseManager,
        *,
        is_authorized: Callable[[str], bool],
        album_cover: Callable[[int], ImageResult | None],
    ) -> None:
        self._db = db
        self._is_authorized = is_authorized
        self._album_cover = album_cover
        self._custom_dir = db.db_path.parent / "artist_images"

    def _custom_path(self, normalized_name: str) -> Path:
        digest = hashlib.sha256(normalized_name.encode("utf-8")).hexdigest()[:32]
        return self._custom_dir / f"{digest}.img"

    def _normalized_name(self, artist_id: int) -> str | None:
        with self._db.session() as session:
            return session.execute(select(Artist.normalized_name).where(Artist.id == artist_id)).scalar_one_or_none()

    def get(self, artist_id: int) -> ImageResult | None:
        """Return (bytes, mime, source) with source in custom | artist_file | album."""
        name = self._normalized_name(artist_id)
        if name is None:
            raise LookupError("Artiste introuvable.")
        custom = _read_image(str(self._custom_path(name)))
        if custom is not None:
            return (*custom, "custom")

        with self._db.session() as session:
            row = session.get(ArtistImage, artist_id)
            known = (row.source, row.file_path, row.album_id) if row is not None else None
        if known is not None:
            source, file_path, album_id = known
            if source == "none":
                return None
            image = self._load(source, file_path, album_id)
            if image is not None:
                return image  # otherwise the file or album disappeared: deduce again
        return self._deduce(artist_id, name)

    def _load(self, source: str, file_path: str | None, album_id: int | None) -> ImageResult | None:
        if source == "artist_file" and file_path and self._is_authorized(file_path):
            found = _read_image(file_path)
            return (*found, "artist_file") if found else None
        if source == "album" and album_id is not None:
            cover = self._album_cover(album_id)
            return (cover[0], cover[1], "album") if cover else None
        return None

    def _deduce(self, artist_id: int, normalized_name: str) -> ImageResult | None:
        present = Track.availability == FileAvailability.PRESENT.value
        with self._db.session() as session:
            paths = session.execute(
                select(Track.file_path)
                .where(present, or_(Track.artist_id == artist_id, Track.album_artist_id == artist_id))
                .limit(200)
            ).scalars().all()
            # Albums signed by the artist first, then the ones with the most tracks, then the latest.
            album_ids = session.execute(
                select(Track.album_id)
                .join(Album, Album.id == Track.album_id)
                .where(
                    present,
                    Track.has_cover.is_(True),
                    or_(Track.artist_id == artist_id, Track.album_artist_id == artist_id),
                )
                .group_by(Track.album_id)
                .order_by(
                    case((Album.artist_id == artist_id, 0), else_=1),
                    desc(func.count(Track.id)), desc(func.coalesce(Album.year, 0)), Track.album_id,
                )
                .limit(ALBUM_CANDIDATES)
            ).scalars().all()

        for source, file_path, album_id in [
            *(("artist_file", p, None) for p in self._artist_files(paths, normalized_name)),
            *(("album", None, a) for a in album_ids),
        ]:
            image = self._load(source, file_path, album_id)
            if image is not None:
                self._remember(artist_id, source, file_path, album_id)
                return image
        self._remember(artist_id, "none", None, None)
        return None

    def _artist_files(self, track_paths: Any, normalized_name: str) -> list[str]:
        """``artist.jpg`` in a folder that bears the artist's name (the album folder or its parent)."""
        folders: dict[str, None] = {}
        for path in track_paths:
            parent = os.path.dirname(path)
            for folder in (parent, os.path.dirname(parent)):
                if " ".join(os.path.basename(folder).lower().split()) == normalized_name:
                    folders.setdefault(folder)
        found: list[str] = []
        for folder in folders:
            try:
                names = {e.name.lower(): e.path for e in os.scandir(folder)}
            except OSError:
                continue
            found += [names[s + x] for s in ARTIST_FILE_STEMS for x in _EXTENSIONS if s + x in names]
        return found

    def _remember(self, artist_id: int, source: str, file_path: str | None, album_id: int | None) -> None:
        with self._db.session(write=True) as session:
            if session.get(Artist, artist_id) is not None:
                session.merge(
                    ArtistImage(
                        artist_id=artist_id, source=source, file_path=file_path, album_id=album_id, computed_at=utcnow()
                    )
                )

    def forget_deduced(self) -> None:
        """Library content changed: deduce again on next display. The user's images are not concerned."""
        with self._db.session(write=True) as session:
            session.execute(delete(ArtistImage))

    def set_custom(self, artist_id: int, data: bytes) -> str:
        name = self._normalized_name(artist_id)
        if name is None:
            raise LookupError("Artiste introuvable.")
        if len(data) > MAX_IMAGE_BYTES:
            raise ArtistImageError("Image trop volumineuse (maximum 8 Mo).")
        mime = sniff_image(data)
        if mime is None:
            raise ArtistImageError("Format d'image non pris en charge : choisissez une image JPEG, PNG ou WebP.")
        self._custom_dir.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=".artist-", suffix=".tmp", dir=str(self._custom_dir))
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(data)
            os.replace(tmp, self._custom_path(name))
        except OSError:
            Path(tmp).unlink(missing_ok=True)
            raise
        return mime

    def remove_custom(self, artist_id: int) -> bool:
        """Remove the copy kept by the application (the image the user picked it from is untouched)."""
        name = self._normalized_name(artist_id)
        if name is None:
            raise LookupError("Artiste introuvable.")
        path = self._custom_path(name)
        existed = path.is_file()
        path.unlink(missing_ok=True)
        return existed

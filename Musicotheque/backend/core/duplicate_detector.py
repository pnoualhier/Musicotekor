"""On-demand duplicate detector without hashing the whole library during normal scans."""

from __future__ import annotations

import hashlib
import os
from collections import defaultdict
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import joinedload

from ..database.database import DatabaseManager
from ..database.models import FileAvailability, Track
from ..utils.logger import get_logger

logger = get_logger("core.duplicates")

HASH_CHUNK_SIZE = 1024 * 1024  # 1 MiB read-only chunks


def _sha256_file_readonly(file_path: str) -> str | None:
    """Compute SHA-256 strictly in read-only mode on candidate same-size files."""
    if not os.path.isfile(file_path):
        return None
    digest = hashlib.sha256()
    try:
        with open(file_path, "rb") as fh:
            while True:
                chunk = fh.read(HASH_CHUNK_SIZE)
                if not chunk:
                    break
                digest.update(chunk)
        return digest.hexdigest()
    except OSError as exc:
        logger.warning("Impossible de calculer l'empreinte de %s : %s", file_path, exc)
        return None


class DuplicateDetector:
    """Detects potential duplicate tracks using size/metadata first, hashing only candidates."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def find_by_metadata(self) -> list[dict[str, Any]]:
        """Group tracks sharing normalized (title, artist, rounded duration)."""
        with self.db.session() as session:
            tracks = session.execute(
                select(Track)
                .options(joinedload(Track.artist), joinedload(Track.album))
                .where(Track.availability == FileAvailability.PRESENT.value)
            ).scalars().all()

        groups: dict[tuple[str, str, int | None], list[dict[str, Any]]] = defaultdict(list)
        for tr in tracks:
            title_key = " ".join(tr.title.lower().split())
            artist_key = " ".join((tr.artist.name if tr.artist else "").lower().split())
            duration_bucket = int(round(tr.duration_seconds)) if tr.duration_seconds is not None else None
            groups[(title_key, artist_key, duration_bucket)].append(
                {
                    "id": tr.id,
                    "title": tr.title,
                    "artist": tr.artist.name if tr.artist else None,
                    "album": tr.album.title if tr.album else None,
                    "file_path": tr.file_path,
                    "file_size": tr.file_size,
                    "file_format": tr.file_format,
                    "duration_seconds": tr.duration_seconds,
                    "bitrate_kbps": tr.bitrate_kbps,
                }
            )

        duplicates = []
        for (title_key, artist_key, duration_bucket), items in groups.items():
            if len(items) > 1:
                duplicates.append(
                    {
                        "match_type": "metadata",
                        "key": f"{artist_key}|{title_key}|{duration_bucket}",
                        "count": len(items),
                        "tracks": items,
                    }
                )
        return duplicates

    def find_exact_duplicates(self, *, persist_hashes: bool = True) -> list[dict[str, Any]]:
        """Find byte-identical tracks by hashing only files that share the exact same byte size."""
        with self.db.session() as session:
            tracks = session.execute(
                select(Track)
                .options(joinedload(Track.artist), joinedload(Track.album))
                .where(Track.availability == FileAvailability.PRESENT.value)
                .where(Track.file_size > 0)
            ).scalars().all()

        by_size: dict[int, list[Track]] = defaultdict(list)
        for tr in tracks:
            by_size[tr.file_size].append(tr)

        by_hash: dict[str, list[dict[str, Any]]] = defaultdict(list)
        computed_hashes: dict[int, str] = {}

        for size, candidates in by_size.items():
            if len(candidates) < 2:
                continue
            for tr in candidates:
                digest = tr.content_hash or _sha256_file_readonly(tr.file_path)
                if not digest:
                    continue
                if tr.content_hash is None:
                    computed_hashes[tr.id] = digest
                by_hash[digest].append(
                    {
                        "id": tr.id,
                        "title": tr.title,
                        "artist": tr.artist.name if tr.artist else None,
                        "album": tr.album.title if tr.album else None,
                        "file_path": tr.file_path,
                        "file_size": size,
                        "file_format": tr.file_format,
                        "duration_seconds": tr.duration_seconds,
                    }
                )

        if persist_hashes and computed_hashes:
            with self.db.session(write=True) as session:
                for track_id, digest in computed_hashes.items():
                    track = session.get(Track, track_id)
                    if track is not None:
                        track.content_hash = digest

        return [
            {
                "match_type": "sha256",
                "hash": digest,
                "count": len(items),
                "tracks": items,
            }
            for digest, items in by_hash.items()
            if len(items) > 1
        ]

    def find_by_size(self) -> list[dict[str, Any]]:
        """Group present tracks sharing identical byte size (fast pre-check, never auto-deletes)."""
        with self.db.session() as session:
            tracks = session.execute(
                select(Track)
                .options(joinedload(Track.artist), joinedload(Track.album))
                .where(Track.availability == FileAvailability.PRESENT.value)
                .where(Track.file_size > 0)
            ).scalars().all()

        by_size: dict[int, list[dict[str, Any]]] = defaultdict(list)
        for tr in tracks:
            by_size[int(tr.file_size)].append(
                {
                    "id": tr.id,
                    "title": tr.title,
                    "artist": tr.artist.name if tr.artist else None,
                    "album": tr.album.title if tr.album else None,
                    "file_path": tr.file_path,
                    "file_size": tr.file_size,
                    "file_format": tr.file_format,
                    "duration_seconds": tr.duration_seconds,
                    "bitrate_kbps": tr.bitrate_kbps,
                }
            )
        return [
            {
                "match_type": "size",
                "key": str(size),
                "count": len(items),
                "tracks": items,
            }
            for size, items in sorted(by_size.items(), key=lambda kv: kv[0], reverse=True)
            if len(items) > 1
        ]

    def find_probable(self, *, duration_tolerance_seconds: float = 2.0) -> list[dict[str, Any]]:
        """Group likely duplicates by normalized (artist, title) with ±2s duration tolerance."""
        import re
        import unicodedata

        def _norm(text: str | None) -> str:
            if not text:
                return ""
            nfd = unicodedata.normalize("NFKD", text.lower())
            ascii_only = "".join(ch for ch in nfd if not unicodedata.combining(ch))
            cleaned = re.sub(r"[^a-z0-9]+", " ", ascii_only)
            return " ".join(cleaned.split())

        with self.db.session() as session:
            tracks = session.execute(
                select(Track)
                .options(joinedload(Track.artist), joinedload(Track.album))
                .where(Track.availability == FileAvailability.PRESENT.value)
            ).scalars().all()

        buckets: dict[tuple[str, str], list[Track]] = defaultdict(list)
        for tr in tracks:
            title_k = _norm(tr.title)
            if not title_k:
                continue
            artist_k = _norm(tr.artist.name if tr.artist else "")
            buckets[(artist_k, title_k)].append(tr)

        groups: list[dict[str, Any]] = []
        for (artist_k, title_k), items in buckets.items():
            if len(items) < 2:
                continue
            # Sub-cluster by duration within tolerance.
            items_sorted = sorted(items, key=lambda t: t.duration_seconds if t.duration_seconds is not None else -1.0)
            clusters: list[list[Track]] = []
            for tr in items_sorted:
                placed = False
                for cluster in clusters:
                    ref = cluster[0]
                    if tr.duration_seconds is None or ref.duration_seconds is None:
                        cluster.append(tr)
                        placed = True
                        break
                    if abs(tr.duration_seconds - ref.duration_seconds) <= duration_tolerance_seconds:
                        cluster.append(tr)
                        placed = True
                        break
                if not placed:
                    clusters.append([tr])

            for idx, cluster in enumerate(clusters):
                if len(cluster) < 2:
                    continue
                groups.append(
                    {
                        "match_type": "probable",
                        "key": f"{artist_k}|{title_k}|{idx}",
                        "count": len(cluster),
                        "tracks": [
                            {
                                "id": tr.id,
                                "title": tr.title,
                                "artist": tr.artist.name if tr.artist else None,
                                "album": tr.album.title if tr.album else None,
                                "file_path": tr.file_path,
                                "file_size": tr.file_size,
                                "file_format": tr.file_format,
                                "duration_seconds": tr.duration_seconds,
                                "bitrate_kbps": tr.bitrate_kbps,
                            }
                            for tr in cluster
                        ],
                    }
                )
        return groups


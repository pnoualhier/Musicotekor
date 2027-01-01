"""Decoding of small text files of unknown origin (playlists, lyrics)."""

from __future__ import annotations


class BinaryContentError(ValueError):
    """The content is not text."""


def decode_text(data: bytes) -> tuple[str, str]:
    """Return (text, encoding): BOM, then strict UTF-8, then Windows-1252."""
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        try:
            return data.decode("utf-16"), "utf-16"
        except UnicodeDecodeError as exc:
            raise BinaryContentError("Encodage UTF-16 invalide : le fichier est endommagé.") from exc
    if data.startswith(b"\xef\xbb\xbf"):
        data = data[3:]
    if b"\x00" in data:
        raise BinaryContentError("Ce fichier est binaire, pas un fichier texte.")
    try:
        return data.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="replace"), "windows-1252"

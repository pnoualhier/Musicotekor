"""Comparison of texts as a person would do it: case and accents ignored."""

from __future__ import annotations

import hashlib
import unicodedata


def fold_text(value: str | None) -> str:
    """« Étoile » and « ETOILE » give the same result. Never None, so that SQL comparisons stay simple."""
    if not value:
        return ""
    text = str(value)
    if text.isascii():
        return text.lower()
    return "".join(ch for ch in unicodedata.normalize("NFKD", text.casefold()) if not unicodedata.combining(ch))


def shuffle_key(track_id: int, seed: int) -> int:
    """Random-looking, but the same for the same seed: a list does not jump while it is being read."""
    return int.from_bytes(hashlib.blake2b(f"{seed}:{track_id}".encode(), digest_size=7).digest())

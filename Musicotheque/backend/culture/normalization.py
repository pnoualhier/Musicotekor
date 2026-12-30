"""Text normalization, version detection, and identifier helpers for cultural catalog matching."""

from __future__ import annotations

import re
import unicodedata

# Smart quotes & apostrophes collapsed to ASCII straight apostrophe then stripped during key folding
_APOSTROPHES_RE = re.compile(r"[\u2018\u2019\u201a\u201b\u2032\u02bc`´']+")
_FEAT_RE = re.compile(r"\s*(?:\(|\[)?\b(?:feat|ft|featuring|avec|duet with|duo avec)\.?\s+[^)\]]*(?:\)|\])?", re.IGNORECASE)
_VERSION_PAREN_RE = re.compile(
    r"\s*[\(\[]\s*(?P<label>(?:\d{4}\s+)?(?:remaster(?:ed)?|live(?:\s+[^)\]]*)?|en\s+public|version\s+[^)\]]*|acoustic|acoustique|radio\s+edit|edit|mono|stereo|deluxe|bonus|demo|reprise|album\s+version|single\s+version)[^)\]]*)\s*[\)\]]",
    re.IGNORECASE,
)
_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")
_LEADING_ARTICLE_RE = re.compile(r"^(?:l|le|la|les|the|un|une|des)\s+")
_YEARS_RANGE_RE = re.compile(r"(\d{4})\s*[-–—]\s*(\d{4}|présent|present)?", re.IGNORECASE)
_SINGLE_YEAR_RE = re.compile(r"(\d{4})")
_SAFE_URL_RE = re.compile(r"^https?://", re.IGNORECASE)

REUSABLE_LICENSES_RE = re.compile(
    r"\b(?:public\s+domain|domaine\s+public|cc0|cc\s+by(?:-sa)?\s+\d(?:\.\d)?)\b",
    re.IGNORECASE,
)


def strip_accents(value: str) -> str:
    decomposed = unicodedata.normalize("NFKD", value)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def normalize_text(value: str | None) -> str:
    """Normalize artist names, titles, and albums for accent/punctuation-insensitive matching."""
    if not value:
        return ""
    text = strip_accents(value).lower()
    text = text.replace("œ", "oe").replace("æ", "ae").replace("&", " et ")
    text = _APOSTROPHES_RE.sub(" ", text)
    text = _NON_ALNUM_RE.sub(" ", text)
    return " ".join(text.split())


def normalize_title_core(value: str | None) -> str:
    """Strip common edition/live/remaster/featuring suffixes before comparing titles."""
    if not value:
        return ""
    cleaned = _VERSION_PAREN_RE.sub(" ", value)
    cleaned = _FEAT_RE.sub(" ", cleaned)
    norm = normalize_text(cleaned)
    return norm


def strip_leading_article(norm_text: str) -> str:
    """Drop French/English leading articles for looser candidate comparison."""
    if not norm_text:
        return ""
    stripped = _LEADING_ARTICLE_RE.sub("", norm_text).strip()
    return stripped or norm_text


def normalize_artist_variants(name: str | None, aliases: list[str] | None = None) -> set[str]:
    """Generate normalized matching keys for an artist name and known aliases."""
    keys: set[str] = set()
    candidates = [name] if name else []
    if aliases:
        candidates.extend(a for a in aliases if a)
    for raw in candidates:
        norm = normalize_text(raw)
        if not norm:
            continue
        keys.add(norm)
        no_article = strip_leading_article(norm)
        if no_article:
            keys.add(no_article)
        # Common French conjunction variant: "et" vs "&" (already folded to "et")
        if " et " in norm:
            keys.add(norm.replace(" et ", " "))
        # Inverted name variant "Piaf, Edith" -> "edith piaf"
        if "," in raw:
            parts = [p.strip() for p in raw.split(",") if p.strip()]
            if len(parts) == 2:
                keys.add(normalize_text(f"{parts[1]} {parts[0]}"))
    return keys


def detect_version_label(title: str | None, album: str | None = None, file_path: str | None = None) -> str | None:
    """Infer a concise version label (Live, Remaster, Acoustique, etc.) from local track metadata."""
    for candidate in (title, album):
        if not candidate:
            continue
        match = _VERSION_PAREN_RE.search(candidate)
        if match:
            label = " ".join(match.group("label").split())
            return label[:120]
    haystack = " ".join(x for x in (title, album, file_path) if x).lower()
    if re.search(r"\b(?:live|en\s+public|concert|olympia)\b", haystack):
        return "Live"
    if re.search(r"\bremaster(?:ed)?\b", haystack):
        return "Remaster"
    if re.search(r"\b(?:acoustic|acoustique)\b", haystack):
        return "Acoustique"
    if re.search(r"\b(?:demo|maquette)\b", haystack):
        return "Démo"
    if re.search(r"\b(?:compilation|best\s+of|integrale|anthologie)\b", haystack):
        return "Compilation"
    return None


def parse_years_range(raw: str | None) -> tuple[int | None, int | None]:
    """Extract (birth_or_start_year, death_or_end_year) from a Chansonor years string."""
    if not raw:
        return None, None
    match = _YEARS_RANGE_RE.search(raw)
    if match:
        start = int(match.group(1))
        end_raw = (match.group(2) or "").strip()
        end = int(end_raw) if end_raw.isdigit() else None
        return start, end
    single = _SINGLE_YEAR_RE.search(raw)
    if single:
        return int(single.group(1)), None
    return None, None


def parse_duration_seconds(raw: str | None) -> float | None:
    """Parse MM:SS or HH:MM:SS duration string into seconds."""
    if not raw:
        return None
    parts = [p.strip() for p in str(raw).strip().split(":")]
    if not all(p.isdigit() for p in parts):
        return None
    if len(parts) == 2:
        return float(int(parts[0]) * 60 + int(parts[1]))
    if len(parts) == 3:
        return float(int(parts[0]) * 3600 + int(parts[1]) * 60 + int(parts[2]))
    return None


def is_safe_http_url(url: str | None) -> bool:
    if not url or not isinstance(url, str):
        return False
    return bool(_SAFE_URL_RE.match(url.strip()))


def is_reusable_license(license_str: str | None) -> bool:
    """Return True only when a license string explicitly allows attributed reuse."""
    if not license_str:
        return False
    return bool(REUSABLE_LICENSES_RE.search(license_str))

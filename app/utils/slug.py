"""Turn display names into URL-friendly slugs: "Café Ünited, Inc." -> "cafe-united-inc"."""

import re
import unicodedata

_NON_ALNUM = re.compile(r"[^a-z0-9]+")
MAX_SLUG_LENGTH = 150  # leaves room for a "-<n>" suffix within the 160-char column


def slugify(text: str, fallback: str = "company") -> str:
    # NFKD splits "é" into "e" + an accent mark; encoding to ASCII then drops the mark.
    # Characters with no ASCII form (e.g. Bengali or Chinese text) disappear entirely.
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    slug = _NON_ALNUM.sub("-", ascii_text.lower()).strip("-")
    slug = slug[:MAX_SLUG_LENGTH].rstrip("-")  # don't end on a hyphen after truncation
    return slug or fallback  # e.g. "!!!" or a non-Latin name -> "company"

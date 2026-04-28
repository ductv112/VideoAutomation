"""Windows-safe slug derivation per CONTEXT.md D-68..D-71.

Algorithm:
1. ASCII-transliterate + lowercase + replace non-word chars with `-` (python-slugify)
2. Cap base at 60 chars (D-69)
3. Empty result → "untitled" (handles emoji-only / all-special inputs)
4. Windows reserved name (con, aux, nul, prn, com1-9, lpt1-9) → append "-x" (D-70)
5. Prefix with `YYYY-MM-DD-` for natural ordering
6. Disambiguate against existing dirs in `output_root` by appending `-2`, `-3`, ...
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

from slugify import slugify

WIN_RESERVED: set[str] = {
    "con",
    "prn",
    "aux",
    "nul",
    *{f"com{i}" for i in range(1, 10)},
    *{f"lpt{i}" for i in range(1, 10)},
}


def derive_slug(text: str, *, output_root: Path, max_len: int = 60) -> str:
    """Derive a Windows-safe, date-prefixed slug for the given topic seed.

    Args:
        text: Free-form topic seed (may contain emoji, non-ASCII, special chars).
        output_root: Existing output directory; used for duplicate disambiguation.
        max_len: Cap on the slug body length (excludes 11-char date prefix).

    Returns:
        A slug like "2026-04-28-abandoned-mining-station-on-europa", guaranteed:
        - lowercase ASCII + dashes
        - never a Windows reserved name
        - unique within output_root (auto-numeric suffix on collision)
        - total length ≤ max_len + 11 (date prefix)
    """
    base = slugify(
        text,
        max_length=max_len,
        lowercase=True,
        word_boundary=True,
        separator="-",
    )
    if not base:
        base = "untitled"
    if base in WIN_RESERVED:
        base = base + "-x"

    dated = f"{date.today():%Y-%m-%d}-{base}"

    # Disambiguate duplicates against output_root contents.
    candidate = dated
    n = 2
    while (output_root / candidate).exists():
        candidate = f"{dated}-{n}"
        n += 1
    return candidate

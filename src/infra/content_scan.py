"""Demonetized-words content scan per CONTEXT.md D-38, SCRIPT-05.

Runs AFTER script generation, BEFORE TTS billing. Whole-word case-insensitive
match — no context awareness in Phase 1 (Phase 4 revisits).

Failure mode: `assert_clean` raises `ContentScanRejected` with `.hits` listing
every blocklist word found. The pipeline maps this to exit code 4 (D-04).
"""

from __future__ import annotations

import re
from pathlib import Path

# Default location of the shipped blocklist file.
_DEFAULT_BLOCKLIST = Path(__file__).resolve().parents[1] / "prompts" / "demonetized_words.txt"


class ContentScanRejected(Exception):
    """Raised when one or more blocklisted words appear in script text.

    Attributes:
        hits: list of matching blocklist words (lowercased, deduped, ordered).
    """

    def __init__(self, hits: list[str]):
        self.hits = hits
        super().__init__(f"Demonetized words detected: {hits}")


def load_blocklist(path: Path = _DEFAULT_BLOCKLIST) -> list[str]:
    """Read the blocklist file. Skips comments (`#`) and blank lines.

    All entries are lowercased on load — `scan` matches case-insensitively.
    """
    text = path.read_text(encoding="utf-8")
    out: list[str] = []
    for raw in text.splitlines():
        s = raw.strip()
        if not s or s.startswith("#"):
            continue
        out.append(s.lower())
    return out


def scan(script_text: str, blocklist: list[str]) -> list[str]:
    """Return list of blocklist words appearing in `script_text`.

    Whole-word match (`\\b{word}\\b`), case-insensitive.
    Multi-word phrases (e.g. "kill himself") work because `\\b` only fires at
    the outer edges of the regex-escaped phrase.
    """
    text_lower = script_text.lower()
    hits: list[str] = []
    for word in blocklist:
        pattern = rf"\b{re.escape(word)}\b"
        if re.search(pattern, text_lower):
            hits.append(word)
    return hits


def assert_clean(script_text: str, blocklist: list[str]) -> None:
    """Raise `ContentScanRejected` if any blocklist word is in `script_text`."""
    hits = scan(script_text, blocklist)
    if hits:
        raise ContentScanRejected(hits)

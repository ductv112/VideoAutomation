"""Tests for src.infra.content_scan — demonetized-words gate per D-38, SCRIPT-05."""

from __future__ import annotations

from pathlib import Path

import pytest

from src.infra.content_scan import (
    ContentScanRejected,
    assert_clean,
    load_blocklist,
    scan,
)


def test_scan_finds_word_in_text():
    hits = scan("the blood pooled on the floor.", ["blood", "gore"])
    assert hits == ["blood"]


def test_scan_is_case_insensitive():
    hits = scan("BLOOD splatter", ["blood"])
    assert hits == ["blood"]


def test_scan_whole_word_only_not_substring():
    """'bloodthirsty' must NOT match 'blood'."""
    hits = scan("the bloodthirsty hunter approached", ["blood"])
    assert hits == []


def test_scan_returns_multiple_hits():
    hits = scan("blood and gore everywhere", ["blood", "gore", "horror"])
    assert "blood" in hits
    assert "gore" in hits
    assert "horror" not in hits


def test_scan_clean_text_returns_empty():
    hits = scan("a peaceful walk through the meadow", ["blood", "gore"])
    assert hits == []


def test_scan_handles_punctuation_around_word():
    hits = scan("'blood!' he yelled.", ["blood"])
    assert hits == ["blood"]


def test_assert_clean_passes_silently():
    assert assert_clean("clean text", ["blood"]) is None


def test_assert_clean_raises_on_hit():
    with pytest.raises(ContentScanRejected) as exc_info:
        assert_clean("there is blood here", ["blood", "gore"])
    err = exc_info.value
    assert "blood" in err.hits
    assert "gore" not in err.hits


def test_assert_clean_lists_all_hits_in_exception():
    with pytest.raises(ContentScanRejected) as exc_info:
        assert_clean("blood and gore", ["blood", "gore"])
    err = exc_info.value
    assert set(err.hits) == {"blood", "gore"}


def test_load_blocklist_skips_comments_and_blanks(tmp_path):
    p = tmp_path / "bl.txt"
    p.write_text(
        "# comment\n"
        "blood\n"
        "\n"
        "# another comment\n"
        "gore\n"
        "  \n"
        "MutilatE\n",
        encoding="utf-8",
    )
    bl = load_blocklist(p)
    assert "blood" in bl
    assert "gore" in bl
    assert "mutilate" in bl  # lowercased
    assert "" not in bl
    assert "# comment" not in bl


def test_real_blocklist_file_loads_with_25_plus_entries():
    """The shipped src/prompts/demonetized_words.txt must have ≥25 non-comment lines."""
    bl = load_blocklist()
    assert len(bl) >= 25, f"only {len(bl)} entries in shipped blocklist"

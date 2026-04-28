"""Tests for src.slug — Windows-safe slug derivation per D-68..D-71."""

from __future__ import annotations

import re
from datetime import date

import pytest

from src.slug import WIN_RESERVED, derive_slug


def _today_prefix() -> str:
    return f"{date.today():%Y-%m-%d}"


def test_derive_slug_basic_ascii(tmp_output):
    s = derive_slug("abandoned mining station on Europa", output_root=tmp_output)
    assert s == f"{_today_prefix()}-abandoned-mining-station-on-europa"
    # ≤71 chars (60 base + 11 date prefix)
    assert len(s) <= 71


def test_derive_slug_emoji_only_falls_back_to_untitled(tmp_output):
    s = derive_slug("😀😀😀", output_root=tmp_output)
    assert s.endswith("-untitled")
    assert re.match(r"^\d{4}-\d{2}-\d{2}-untitled$", s)


def test_derive_slug_empty_string_falls_back(tmp_output):
    s = derive_slug("", output_root=tmp_output)
    assert s.endswith("-untitled")


def test_derive_slug_windows_reserved_con(tmp_output):
    s = derive_slug("CON", output_root=tmp_output)
    assert s.endswith("-con-x"), f"got {s!r}"


def test_derive_slug_windows_reserved_lpt1(tmp_output):
    s = derive_slug("lpt1", output_root=tmp_output)
    assert s.endswith("-lpt1-x"), f"got {s!r}"


def test_derive_slug_very_long_input_capped(tmp_output):
    s = derive_slug("a" * 1000, output_root=tmp_output)
    # 60 base chars + 11 char date prefix = 71 max
    assert len(s) <= 71
    # All alphabetical content should be 'a'
    body = s[len(_today_prefix()) + 1:]
    assert set(body) == {"a"}


def test_derive_slug_duplicate_returns_dash_2(tmp_output):
    s1 = derive_slug("test topic", output_root=tmp_output)
    (tmp_output / s1).mkdir()
    s2 = derive_slug("test topic", output_root=tmp_output)
    assert s2 == f"{s1}-2"


def test_derive_slug_triple_duplicate_returns_dash_3(tmp_output):
    s1 = derive_slug("test topic", output_root=tmp_output)
    (tmp_output / s1).mkdir()
    s2 = derive_slug("test topic", output_root=tmp_output)
    (tmp_output / s2).mkdir()
    s3 = derive_slug("test topic", output_root=tmp_output)
    assert s3 == f"{s1}-3"


def test_derive_slug_special_chars_collapsed(tmp_output):
    s = derive_slug("!!! @@@ ###", output_root=tmp_output)
    # All special chars stripped → empty → untitled
    assert s.endswith("-untitled")


def test_win_reserved_set_contains_required_names():
    assert "con" in WIN_RESERVED
    assert "aux" in WIN_RESERVED
    assert "nul" in WIN_RESERVED
    assert "prn" in WIN_RESERVED
    for i in range(1, 10):
        assert f"com{i}" in WIN_RESERVED
        assert f"lpt{i}" in WIN_RESERVED

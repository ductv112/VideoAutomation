"""Tests for src.infra.quota_log — JSONL append + summary + pre-flight gate.

Per CONTEXT.md D-25..D-28 and FOUND-06, FOUND-07.
"""

from __future__ import annotations

import json
from datetime import date, datetime, timezone
from pathlib import Path

import pytest

from src.infra.quota_log import (
    DEFAULT_LIMITS,
    log_call,
    preflight_quota_check,
    summarize_today,
)


# --- log_call tests ---


def test_log_call_appends_one_jsonl_line(tmp_path):
    log_path = tmp_path / ".quota.jsonl"
    log_call(
        model="gemini-2.5-pro",
        stage="script",
        tokens_in=100,
        tokens_out=2000,
        success=True,
        path=log_path,
    )
    lines = log_path.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 1
    rec = json.loads(lines[0])
    assert rec["model"] == "gemini-2.5-pro"
    assert rec["stage"] == "script"
    assert rec["tokens_in"] == 100
    assert rec["tokens_out"] == 2000
    assert rec["success"] is True
    assert rec["cached"] is False  # default per signature
    assert "ts" in rec
    # ISO 8601 with timezone
    datetime.fromisoformat(rec["ts"])


def test_log_call_records_all_fields(tmp_path):
    log_path = tmp_path / ".quota.jsonl"
    log_call(
        model="tts",
        stage="tts",
        video_slug="2026-04-28-test",
        chars=21000,
        success=False,
        error_code="429",
        cached=False,
        path=log_path,
    )
    rec = json.loads(log_path.read_text(encoding="utf-8").strip())
    assert rec["video_slug"] == "2026-04-28-test"
    assert rec["chars"] == 21000
    assert rec["success"] is False
    assert rec["error_code"] == "429"
    assert rec["tokens_in"] == 0  # default
    assert rec["tokens_out"] == 0  # default


def test_log_call_appends_multiple_lines(tmp_path):
    log_path = tmp_path / ".quota.jsonl"
    for i in range(3):
        log_call(model="gemini-2.5-flash", stage="plan", tokens_in=10, path=log_path)
    lines = log_path.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 3
    for line in lines:
        rec = json.loads(line)
        assert rec["model"] == "gemini-2.5-flash"


# --- summarize_today tests ---


def test_summarize_today_includes_date_and_per_model_totals(tmp_path):
    log_path = tmp_path / ".quota.jsonl"
    log_call(model="gemini-2.5-pro", stage="script", tokens_in=100, tokens_out=2000, path=log_path)
    log_call(model="gemini-2.5-pro", stage="script", tokens_in=50, tokens_out=1500, path=log_path)
    log_call(model="gemini-2.5-flash", stage="plan", tokens_in=2000, tokens_out=2000, path=log_path)
    summary = summarize_today(path=log_path)
    today = date.today().isoformat()
    assert today in summary
    assert "gemini-2.5-pro" in summary
    assert "gemini-2.5-flash" in summary


def test_summarize_today_handles_missing_file(tmp_path):
    """summarize_today must NOT crash when .quota.jsonl doesn't exist."""
    log_path = tmp_path / "does-not-exist.jsonl"
    # Should return some string (possibly "no usage today") without exception
    result = summarize_today(path=log_path)
    assert isinstance(result, str)


def test_summarize_today_only_counts_today(tmp_path):
    log_path = tmp_path / ".quota.jsonl"
    # Manually write a yesterday entry
    yesterday = "2024-01-01T12:00:00+00:00"
    fake_record = {
        "ts": yesterday,
        "model": "gemini-2.5-pro",
        "stage": "script",
        "video_slug": "",
        "tokens_in": 1000,
        "tokens_out": 5000,
        "chars": 0,
        "success": True,
        "error_code": None,
        "cached": False,
    }
    log_path.write_text(json.dumps(fake_record) + "\n", encoding="utf-8")
    # Now log a today entry
    log_call(model="gemini-2.5-pro", stage="script", tokens_in=10, path=log_path)
    summary = summarize_today(path=log_path)
    # Should have today's entry but not 1000+5000 from yesterday
    assert "2024-01-01" not in summary


# --- preflight_quota_check tests ---


def test_preflight_above_threshold_returns_false(tmp_path):
    log_path = tmp_path / ".quota.jsonl"
    # 21 successful pro calls / 25 limit = 84% > 80% threshold
    for _ in range(21):
        log_call(model="gemini-2.5-pro", stage="script", success=True, path=log_path)
    ok, warnings = preflight_quota_check(threshold=0.80, path=log_path)
    assert ok is False
    assert any("gemini-2.5-pro" in w for w in warnings)


def test_preflight_below_threshold_returns_true(tmp_path):
    log_path = tmp_path / ".quota.jsonl"
    # 19 successful pro calls / 25 limit = 76% < 80% threshold
    for _ in range(19):
        log_call(model="gemini-2.5-pro", stage="script", success=True, path=log_path)
    ok, warnings = preflight_quota_check(threshold=0.80, path=log_path)
    assert ok is True
    assert warnings == []


def test_preflight_ignores_failed_calls(tmp_path):
    """Failed calls (success=False) must NOT count against quota."""
    log_path = tmp_path / ".quota.jsonl"
    # 30 FAILED calls — would be 120% if counted
    for _ in range(30):
        log_call(
            model="gemini-2.5-pro",
            stage="script",
            success=False,
            error_code="500",
            path=log_path,
        )
    ok, warnings = preflight_quota_check(threshold=0.80, path=log_path)
    assert ok is True
    assert warnings == []


def test_preflight_handles_missing_file(tmp_path):
    log_path = tmp_path / "does-not-exist.jsonl"
    ok, warnings = preflight_quota_check(threshold=0.80, path=log_path)
    assert ok is True
    assert warnings == []


def test_preflight_uses_custom_daily_limits(tmp_path):
    log_path = tmp_path / ".quota.jsonl"
    for _ in range(5):
        log_call(model="custom-model", stage="x", success=True, path=log_path)
    # Custom limit of 5 → 100% usage → refuse
    ok, warnings = preflight_quota_check(
        threshold=0.80,
        daily_limits={"custom-model": 5},
        path=log_path,
    )
    assert ok is False
    assert any("custom-model" in w for w in warnings)


# --- DEFAULT_LIMITS structural test ---


def test_default_limits_includes_required_keys():
    assert "gemini-2.5-pro" in DEFAULT_LIMITS
    assert "gemini-2.5-flash" in DEFAULT_LIMITS
    assert "gemini-2.5-flash-image" in DEFAULT_LIMITS
    assert "tts-chars" in DEFAULT_LIMITS
    assert DEFAULT_LIMITS["gemini-2.5-pro"] == 25

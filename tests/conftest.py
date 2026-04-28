"""Shared pytest fixtures for ToolViewYoutube tests.

G13 mitigation: reset loguru sinks between tests so they don't accumulate.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from loguru import logger


@pytest.fixture(autouse=True)
def reset_loguru():
    """Per-test loguru reset (G13: prevent sink leak across tests)."""
    logger.remove()
    yield
    logger.remove()


@pytest.fixture
def tmp_output(tmp_path: Path) -> Path:
    """Fresh ./output dir per test."""
    out = tmp_path / "output"
    out.mkdir()
    return out


@pytest.fixture
def mock_settings(tmp_output: Path, tmp_path: Path, monkeypatch):
    """Settings with mock_mode=True and isolated dirs (no real .env / yaml).

    Provides the bare-minimum env so pydantic validation passes; tests that
    need to assert on config precedence use their own monkeypatch directly.
    """
    from src.config import Settings

    # Make sure required env vars are present so validation succeeds.
    monkeypatch.setenv("GEMINI_API_KEY", "MOCK")
    sa = tmp_path / "fake-sa.json"
    sa.write_text("{}", encoding="utf-8")
    monkeypatch.setenv("GOOGLE_APPLICATION_CREDENTIALS", str(sa))

    return Settings(
        output_dir=tmp_output,
        cache_dir=tmp_path / "cache",
        mock_mode=True,
    )

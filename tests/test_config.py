"""Tests for src.config — pydantic-settings layered Settings per D-08..D-11."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from src.config import Settings


def _setup_required_env(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "from-env")
    sa = tmp_path / "sa.json"
    sa.write_text("{}", encoding="utf-8")
    monkeypatch.setenv("GOOGLE_APPLICATION_CREDENTIALS", str(sa))


def test_defaults_present(monkeypatch, tmp_path):
    _setup_required_env(monkeypatch, tmp_path)
    s = Settings()
    assert s.voice == "en-US-Neural2-J"
    assert s.speaking_rate == 0.93
    assert s.quota_warn_threshold == 0.80
    assert s.scene_min == 100
    assert s.scene_max == 150
    assert s.whisper_compute_type == "int8"
    assert s.mock_mode is False  # NEW field per Plan 02


def test_missing_gemini_api_key_raises(monkeypatch, tmp_path):
    """Missing required key → ValidationError → CLI maps to exit 2 (D-11)."""
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_APPLICATION_CREDENTIALS", raising=False)
    # Disable .env loading by overriding env_file to non-existent path
    monkeypatch.chdir(tmp_path)
    with pytest.raises(ValidationError):
        Settings()


def test_init_overrides_env(monkeypatch, tmp_path):
    """D-08: CLI args (init kwargs) > env."""
    _setup_required_env(monkeypatch, tmp_path)
    monkeypatch.setenv("VOICE", "voice-from-env")
    s = Settings(voice="voice-from-init")
    assert s.voice == "voice-from-init"


def test_init_overrides_env_for_required_field(monkeypatch, tmp_path):
    monkeypatch.setenv("GEMINI_API_KEY", "from-env")
    sa = tmp_path / "sa.json"
    sa.write_text("{}", encoding="utf-8")
    monkeypatch.setenv("GOOGLE_APPLICATION_CREDENTIALS", str(sa))
    s = Settings(gemini_api_key="from-init")
    assert s.gemini_api_key == "from-init"


def test_env_overrides_yaml(monkeypatch, tmp_path):
    """D-08: env > yaml."""
    _setup_required_env(monkeypatch, tmp_path)
    # Write a yaml file in the tmp dir and chdir there so YamlConfigSettingsSource
    # picks it up (yaml_file is a relative path in our config).
    yaml_path = tmp_path / "config.yaml"
    yaml_path.write_text("voice: voice-from-yaml\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("VOICE", "voice-from-env")
    s = Settings()
    assert s.voice == "voice-from-env"


def test_yaml_overrides_defaults(monkeypatch, tmp_path):
    """yaml > defaults."""
    _setup_required_env(monkeypatch, tmp_path)
    yaml_path = tmp_path / "config.yaml"
    yaml_path.write_text("voice: voice-from-yaml\nspeaking_rate: 1.05\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    s = Settings()
    assert s.voice == "voice-from-yaml"
    assert s.speaking_rate == 1.05


def test_mock_mode_field_exists():
    # Static check — even before instantiation, the field must be declared.
    assert "mock_mode" in Settings.model_fields
    field = Settings.model_fields["mock_mode"]
    assert field.default is False

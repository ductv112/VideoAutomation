"""Layered Settings via pydantic-settings v2 per CONTEXT.md D-08..D-11.

Source precedence (highest → lowest):
    init_settings  (CLI args / Settings(field=val))
  > env_settings   (OS environment)
  > dotenv         (.env file)
  > YamlConfig     (config.yaml file)
  > defaults       (declared on the class)

Plan 02 adds `mock_mode: bool = False` field; otherwise the shape is
verbatim from RESEARCH.md §1.5.
"""

from __future__ import annotations

from pathlib import Path
from typing import Tuple, Type

from pydantic import Field
from pydantic_settings import (
    BaseSettings,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
    YamlConfigSettingsSource,
)


class Settings(BaseSettings):
    """Project-wide config — secrets via env, behavior via yaml, overrides via init."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        yaml_file="config.yaml",
        extra="ignore",  # tolerate unknown fields in yaml
        case_sensitive=False,
        populate_by_name=True,  # allow init kwargs by field name to override env (D-08)
    )

    # SECRETS — env-only (D-09); yaml MUST NOT carry these
    gemini_api_key: str = Field(..., alias="GEMINI_API_KEY")
    # NOTE 2026-04-29 pivot: dropped google_application_credentials — TTS now
    # uses edge-tts (free, no key) instead of google-cloud-texttospeech.
    nasa_api_key: str | None = Field(None, alias="NASA_API_KEY")
    pexels_api_key: str | None = Field(None, alias="PEXELS_API_KEY")

    # BEHAVIOR — yaml + defaults (D-10)
    # D-44 (post-pivot): edge-tts voice. en-US-AndrewNeural = mature male,
    # deep narrator (DavisNeural retired by Microsoft 2026).
    voice: str = "en-US-AndrewNeural"
    speaking_rate: float = 0.93
    quick_duration_sec: int = 60
    target_duration_sec: int = 1500
    output_dir: Path = Path("./output")
    cache_dir: Path = Path("./cache")
    quota_warn_threshold: float = 0.80
    scene_min: int = 100
    scene_max: int = 150
    whisper_model_quick: str = "tiny.en"
    whisper_model_full: str = "base.en"
    whisper_compute_type: str = "int8"
    log_level_console: str = "INFO"
    log_level_file: str = "DEBUG"

    # NEW in Plan 02 — canonical bypass for real-API requirements in tests / dry-run
    mock_mode: bool = False

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: Type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> Tuple[PydanticBaseSettingsSource, ...]:
        """D-08: init > env > .env > yaml > defaults (highest first).

        First source to provide a key wins.
        """
        return (
            init_settings,
            env_settings,
            dotenv_settings,
            YamlConfigSettingsSource(settings_cls),
        )

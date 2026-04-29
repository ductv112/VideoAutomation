"""google-genai wrapper with mock_mode + cache + retry + quota_log.

Wraps `google.genai.Client` for two call patterns used by Phase 1 stages:
- `generate_text(...)` — plain-text returns (script_writer, metadata_basic)
- `generate_structured(..., schema=PydModel)` — JSON-schema-validated returns (scene_planner)

Mock mode (D-74, D-76) reads canned fixtures from `tests/fixtures/mock_responses/`:
- `<stage>.txt` — plain text fixture (e.g. `script_writer.txt`)
- `<stage>.json` — JSON fixture (parsed by `generate_structured`; for `generate_text`
  with a JSON-only fixture, returns the dominant string field, e.g. `title`)

Real mode (mock_mode=False) caches by `cache_key_llm`, retries 429/5xx via
`with_api_retry`, and appends one record per call to `output/.quota.jsonl`.

See:
- CONTEXT.md D-74, D-76 (mock mode + fixture-driven tests)
- RESEARCH.md §1.1 (google-genai MWE), §6 ("Cache-and-retry-decorated API call")
- RESEARCH.md G7 (errors come from `google.genai.errors`, not `google.api_core.exceptions`)
- RESEARCH.md G10 (must use `google-genai`, NOT deprecated `google-generativeai`)
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Type

from pydantic import BaseModel

from src.infra.cache import cache_key_llm, get_cache
from src.infra.quota_log import log_call
from src.infra.retry import with_api_retry


_DEFAULT_FIXTURE_DIR = Path("tests/fixtures/mock_responses")


class LLMClient:
    """Thin wrapper around `google.genai.Client` with mock + cache + retry."""

    def __init__(
        self,
        *,
        mock_mode: bool = False,
        fixture_dir: Path = _DEFAULT_FIXTURE_DIR,
        api_key: str | None = None,
    ) -> None:
        self.mock_mode = mock_mode
        self.fixture_dir = fixture_dir
        self._api_key = api_key
        self._real: Any = None  # lazy-instantiated genai.Client

    # -- real client lifecycle -----------------------------------------------

    def _get_real(self) -> Any:
        """Lazily construct the underlying `google.genai.Client`.

        Pass api_key explicitly when injected (settings.gemini_api_key from
        pydantic-settings) — pydantic-settings reads .env into Settings but
        doesn't push to os.environ, so google-genai can't auto-discover it.
        Falls back to env-var auto-discovery (GOOGLE_API_KEY) when api_key
        is None — useful for tests that monkeypatch the env directly.
        """
        if self._real is None:
            from google import genai

            if self._api_key:
                self._real = genai.Client(api_key=self._api_key)
            else:
                self._real = genai.Client()
        return self._real

    # -- retry-wrapped real callers ------------------------------------------

    @with_api_retry("gemini-text")
    def _real_generate_text(
        self,
        model: str,
        prompt: str,
        temperature: float,
        seed: int | None,
    ) -> Any:
        """Real `generate_content` text call. Returns the raw response."""
        from google.genai import types

        cfg_kwargs: dict[str, Any] = {"temperature": temperature}
        if seed is not None:
            cfg_kwargs["seed"] = seed
        cfg = types.GenerateContentConfig(**cfg_kwargs)
        return self._get_real().models.generate_content(
            model=model,
            contents=prompt,
            config=cfg,
        )

    @with_api_retry("gemini-structured")
    def _real_generate_structured(
        self,
        model: str,
        prompt: str,
        schema: Type[BaseModel],
        temperature: float,
        seed: int | None,
    ) -> Any:
        """Real `generate_content` structured-JSON call. Returns the raw response.

        `response_schema=schema` makes google-genai validate against the
        pydantic class; `resp.parsed` is the typed instance (RESEARCH.md A9).
        """
        from google.genai import types

        cfg_kwargs: dict[str, Any] = {
            "temperature": temperature,
            "response_mime_type": "application/json",
            "response_schema": schema,
        }
        if seed is not None:
            cfg_kwargs["seed"] = seed
        cfg = types.GenerateContentConfig(**cfg_kwargs)
        return self._get_real().models.generate_content(
            model=model,
            contents=prompt,
            config=cfg,
        )

    # -- public API ----------------------------------------------------------

    def generate_text(
        self,
        *,
        model: str,
        prompt: str,
        stage: str,
        temperature: float = 0.7,
        seed: int | None = 0,
        video_slug: str = "",
    ) -> str:
        """Plain-text generation. Mock mode reads `<stage>.txt` or `<stage>.json`.

        Cache key is `cache_key_llm(prompt, model, temperature, seed, stage)`.
        Cache hits short-circuit and log a `cached=True` quota record.
        """
        if self.mock_mode:
            p_txt = self.fixture_dir / f"{stage}.txt"
            p_json = self.fixture_dir / f"{stage}.json"
            if p_txt.exists():
                return p_txt.read_text(encoding="utf-8")
            if p_json.exists():
                data = json.loads(p_json.read_text(encoding="utf-8"))
                # `generate_text` returns the dominant string field. For
                # `metadata_basic.json` that's `title`. For arbitrary fixtures
                # we fall back to `text` then full JSON dump.
                if isinstance(data, dict):
                    if "title" in data:
                        return str(data["title"])
                    if "text" in data:
                        return str(data["text"])
                return json.dumps(data)
            raise FileNotFoundError(
                f"No mock fixture for stage={stage!r} at {self.fixture_dir}"
            )

        cache = get_cache()
        seed_val = 0 if seed is None else int(seed)
        key = cache_key_llm(prompt, model, temperature, seed_val, stage)
        if key in cache:
            log_call(
                model=model,
                stage=stage,
                video_slug=video_slug,
                tokens_in=0,
                tokens_out=0,
                success=True,
                cached=True,
            )
            return cache[key]

        resp = self._real_generate_text(model, prompt, temperature, seed)
        text = resp.text
        cache.set(key, text, expire=30 * 86400)
        usage = getattr(resp, "usage_metadata", None)
        log_call(
            model=model,
            stage=stage,
            video_slug=video_slug,
            tokens_in=int(getattr(usage, "prompt_token_count", 0) or 0),
            tokens_out=int(getattr(usage, "candidates_token_count", 0) or 0),
            success=True,
        )
        return text

    def generate_structured(
        self,
        *,
        model: str,
        prompt: str,
        stage: str,
        schema: Type[BaseModel],
        temperature: float = 0.7,
        seed: int | None = 0,
        video_slug: str = "",
    ) -> BaseModel:
        """JSON-schema-validated generation. Mock mode reads `<stage>.json`.

        Returns a parsed `schema` instance. On real path, prefers
        `resp.parsed` (set by google-genai when `response_schema=` is used);
        falls back to manual `model_validate_json(resp.text)`.
        """
        if self.mock_mode:
            p_json = self.fixture_dir / f"{stage}.json"
            if not p_json.exists():
                raise FileNotFoundError(
                    f"No mock fixture for stage={stage!r} at {p_json}"
                )
            data = json.loads(p_json.read_text(encoding="utf-8"))
            return schema.model_validate(data)

        cache = get_cache()
        seed_val = 0 if seed is None else int(seed)
        key = cache_key_llm(prompt, model, temperature, seed_val, stage)
        if key in cache:
            log_call(
                model=model,
                stage=stage,
                video_slug=video_slug,
                tokens_in=0,
                tokens_out=0,
                success=True,
                cached=True,
            )
            return schema.model_validate_json(cache[key])

        resp = self._real_generate_structured(
            model, prompt, schema, temperature, seed
        )
        parsed = getattr(resp, "parsed", None)
        if parsed is None:
            parsed = schema.model_validate_json(resp.text)
        # Cache the raw JSON text for cheap re-hydration on next run.
        cache.set(key, resp.text, expire=30 * 86400)
        usage = getattr(resp, "usage_metadata", None)
        log_call(
            model=model,
            stage=stage,
            video_slug=video_slug,
            tokens_in=int(getattr(usage, "prompt_token_count", 0) or 0),
            tokens_out=int(getattr(usage, "candidates_token_count", 0) or 0),
            success=True,
        )
        return parsed

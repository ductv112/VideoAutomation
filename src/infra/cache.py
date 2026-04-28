"""Content-addressed disk cache via diskcache per CONTEXT.md D-16..D-19.

- LLM key recipe: sha256(prompt + model + temperature + seed + stage)[:16]   (D-16)
- TTS key recipe: sha256(text + voice + speaking_rate)[:16]                  (D-19)
- 30-day default TTL  (D-18)
- Process-safe (SQLite WAL under the hood)                                   (G12 — picklable)

The Cache instance is a lazy module-level singleton — `get_cache()` returns
the same `diskcache.Cache` across calls within one process.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any, Callable

from diskcache import Cache

_cache: Cache | None = None


def get_cache(cache_dir: Path = Path("./cache")) -> Cache:
    """Return the process-singleton diskcache.Cache, lazy-initialized.

    The first call decides the cache directory; subsequent calls ignore the
    `cache_dir` argument and return the existing instance. Tests reset by
    monkeypatching the module-level `_cache` to None.
    """
    global _cache
    if _cache is None:
        cache_dir.mkdir(parents=True, exist_ok=True)
        _cache = Cache(str(cache_dir), size_limit=int(10e9))  # 10 GB cap
    return _cache


def cache_key_llm(
    prompt: str,
    model: str,
    temperature: float,
    seed: int,
    stage: str,
) -> str:
    """D-16: stable 16-char key for an LLM call.

    NOTE: D-16 specifies model_version too; google-genai doesn't surface a
    distinct version string, so callers should bake it into `model` if/when
    Google exposes one (e.g. "gemini-2.5-pro@2026-04").
    """
    h = hashlib.sha256()
    for part in (prompt, model, str(temperature), str(seed), stage):
        h.update(part.encode("utf-8"))
        h.update(b"|")
    return h.hexdigest()[:16]


def cache_key_tts(text: str, voice: str, speaking_rate: float) -> str:
    """D-19: stable 16-char key for a TTS synthesize call."""
    h = hashlib.sha256()
    h.update(text.encode("utf-8"))
    h.update(f"|{voice}|{speaking_rate}".encode("utf-8"))
    return h.hexdigest()[:16]


def cached_call(
    key: str,
    ttl_seconds: int,
    fn: Callable[..., Any],
    *args: Any,
    **kwargs: Any,
) -> Any:
    """Run `fn(*args, **kwargs)` only on cache miss.

    On hit: return the cached value without calling fn.
    On miss: call fn, store the result with TTL, return it.
    """
    cache = get_cache()
    if key in cache:
        return cache[key]
    result = fn(*args, **kwargs)
    cache.set(key, result, expire=ttl_seconds)
    return result

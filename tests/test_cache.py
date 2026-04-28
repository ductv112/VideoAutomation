"""Tests for src.infra.cache — diskcache + content-addressed keys per D-16..D-19.

Also includes light retry sanity tests (D-72 lists retry as optional).
"""

from __future__ import annotations

import time
from pathlib import Path

import httpx
import pytest

from src.infra.cache import (
    cache_key_llm,
    cache_key_tts,
    cached_call,
    get_cache,
)


@pytest.fixture
def fresh_cache(tmp_path: Path, monkeypatch):
    """Force the module-level singleton to point at a per-test cache dir."""
    import src.infra.cache as cache_mod

    monkeypatch.setattr(cache_mod, "_cache", None, raising=False)
    cache = get_cache(tmp_path / "cache")
    yield cache
    cache.close()
    monkeypatch.setattr(cache_mod, "_cache", None, raising=False)


# --- key derivation tests ---


def test_cache_key_llm_deterministic():
    a = cache_key_llm("hi", "gemini-2.5-pro", 0.7, 42, "script")
    b = cache_key_llm("hi", "gemini-2.5-pro", 0.7, 42, "script")
    assert a == b


def test_cache_key_llm_is_16_chars_hex():
    k = cache_key_llm("hi", "gemini-2.5-pro", 0.7, 42, "script")
    assert len(k) == 16
    int(k, 16)  # parses as hex


def test_cache_key_llm_changes_when_input_changes():
    base = cache_key_llm("hi", "gemini-2.5-pro", 0.7, 42, "script")
    assert cache_key_llm("hello", "gemini-2.5-pro", 0.7, 42, "script") != base
    assert cache_key_llm("hi", "gemini-2.5-flash", 0.7, 42, "script") != base
    assert cache_key_llm("hi", "gemini-2.5-pro", 0.8, 42, "script") != base
    assert cache_key_llm("hi", "gemini-2.5-pro", 0.7, 43, "script") != base
    assert cache_key_llm("hi", "gemini-2.5-pro", 0.7, 42, "plan") != base


def test_cache_key_tts_deterministic_and_distinguishing():
    a = cache_key_tts("hello world", "en-US-Neural2-J", 0.93)
    b = cache_key_tts("hello world", "en-US-Neural2-J", 0.93)
    assert a == b
    assert cache_key_tts("hello world!", "en-US-Neural2-J", 0.93) != a
    assert cache_key_tts("hello world", "en-US-Neural2-A", 0.93) != a
    assert cache_key_tts("hello world", "en-US-Neural2-J", 1.0) != a


# --- cached_call behavior ---


def test_cached_call_invokes_fn_on_miss(fresh_cache):
    calls = []

    def fn():
        calls.append(1)
        return "result-1"

    out = cached_call("k1", 60, fn)
    assert out == "result-1"
    assert len(calls) == 1


def test_cached_call_skips_fn_on_hit(fresh_cache):
    calls = []

    def fn():
        calls.append(1)
        return "result-1"

    cached_call("k2", 60, fn)
    cached_call("k2", 60, fn)  # second call must NOT invoke fn
    assert len(calls) == 1


def test_cached_call_ttl_expiry(fresh_cache):
    calls = []

    def fn():
        calls.append(1)
        return "v"

    cached_call("k_ttl", ttl_seconds=1, fn=fn)
    time.sleep(1.5)
    cached_call("k_ttl", ttl_seconds=1, fn=fn)
    assert len(calls) == 2  # expired → re-invoked


def test_get_cache_returns_singleton_within_process(tmp_path, monkeypatch):
    import src.infra.cache as cache_mod

    monkeypatch.setattr(cache_mod, "_cache", None, raising=False)
    a = get_cache(tmp_path / "c1")
    b = get_cache(tmp_path / "c2")  # path argument ignored after singleton init
    assert a is b
    a.close()
    monkeypatch.setattr(cache_mod, "_cache", None, raising=False)


# --- retry sanity tests (per <action> note: 1-2 tests embedded in test_cache.py) ---


def test_is_transient_retries_429():
    from src.infra.retry import _is_transient

    err = httpx.HTTPStatusError(
        "boom",
        request=httpx.Request("GET", "http://x"),
        response=httpx.Response(429),
    )
    assert _is_transient(err) is True


def test_is_transient_does_not_retry_400():
    from src.infra.retry import _is_transient

    err = httpx.HTTPStatusError(
        "bad",
        request=httpx.Request("GET", "http://x"),
        response=httpx.Response(400),
    )
    assert _is_transient(err) is False


def test_is_transient_retries_503():
    from src.infra.retry import _is_transient

    err = httpx.HTTPStatusError(
        "down",
        request=httpx.Request("GET", "http://x"),
        response=httpx.Response(503),
    )
    assert _is_transient(err) is True


def test_with_api_retry_reraises_after_5_attempts():
    from src.infra.retry import with_api_retry

    call_count = [0]

    @with_api_retry("test")
    def fail_always():
        call_count[0] += 1
        raise httpx.HTTPStatusError(
            "boom",
            request=httpx.Request("GET", "http://x"),
            response=httpx.Response(503),
        )

    with pytest.raises(httpx.HTTPStatusError):
        fail_always()
    assert call_count[0] == 5  # max attempts per D-21


def test_with_api_retry_does_not_retry_non_transient():
    from src.infra.retry import with_api_retry

    call_count = [0]

    @with_api_retry("test")
    def fail_400():
        call_count[0] += 1
        raise httpx.HTTPStatusError(
            "bad",
            request=httpx.Request("GET", "http://x"),
            response=httpx.Response(400),
        )

    with pytest.raises(httpx.HTTPStatusError):
        fail_400()
    assert call_count[0] == 1  # no retry on 400


def test_token_bucket_permits_burst_then_blocks():
    from src.infra.retry import TokenBucket

    bucket = TokenBucket(rate_per_sec=5, capacity=5)
    # 5 immediate takes succeed
    t0 = time.monotonic()
    for _ in range(5):
        bucket.take()
    elapsed_burst = time.monotonic() - t0
    assert elapsed_burst < 0.1, f"burst took {elapsed_burst:.3f}s — should be near-zero"

    # 6th take should block ~0.2s (1 token / 5 per sec = 0.2s)
    t1 = time.monotonic()
    bucket.take()
    elapsed_block = time.monotonic() - t1
    assert 0.1 < elapsed_block < 0.5, f"6th take blocked {elapsed_block:.3f}s — expected ~0.2s"

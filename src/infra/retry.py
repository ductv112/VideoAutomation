"""Retry decorator + token-bucket rate limiter per CONTEXT.md D-20..D-24.

Retry rules (D-20):
- Retry ONLY on 429 (rate limit) and 5xx (server side).
- NEVER retry on 4xx other than 429 (these are bugs, not transient).

Backoff (D-21): exponential 1s..60s + jitter, max 5 attempts, reraise.

Rate limiters (D-22..D-24):
- Gemini Pro:    5 RPM target  → TokenBucket(5/60, capacity=5)
- Gemini Flash: 15 RPM target  → TokenBucket(15/60, capacity=15)
- TTS:           5/sec         → TokenBucket(5,  capacity=5)
"""

from __future__ import annotations

import threading
import time
from typing import Any, Callable

import httpx
from loguru import logger
from tenacity import (
    retry,
    retry_if_exception,
    stop_after_attempt,
    wait_exponential,
    wait_random,
)


def _before_sleep_loguru(retry_state: Any) -> None:
    """Loguru-safe before-sleep callback.

    Replaces tenacity's before_sleep_log which uses %-style formatting via
    stdlib logging adapters and breaks on loguru when the exception message
    contains literal `{` / `}` (e.g. JSON error bodies from google-genai).
    """
    fn_name = getattr(retry_state.fn, "__name__", "?") if retry_state.fn else "?"
    sleep_for = (
        round(retry_state.next_action.sleep, 2)
        if retry_state.next_action
        else 0
    )
    exc = (
        retry_state.outcome.exception()
        if retry_state.outcome and retry_state.outcome.failed
        else None
    )
    # No format args — pass exception as plain string to avoid loguru's
    # brace-interpretation of JSON error bodies.
    logger.warning(
        "Retry {} for {}: sleeping {}s after {}",
        retry_state.attempt_number,
        fn_name,
        sleep_for,
        repr(exc) if exc else "(no exception)",
    )

# google-genai errors. Optional import — present in venv per Plan 01-01 install.
try:
    from google.genai import errors as genai_errors  # type: ignore
except Exception:  # pragma: no cover — defensive in case package layout shifts
    genai_errors = None  # type: ignore

# google-api-core errors used by google-cloud-texttospeech client. Pulled by
# google-cloud-texttospeech as a transitive dep.
try:
    from google.api_core import exceptions as gcloud_errors  # type: ignore
except Exception:  # pragma: no cover
    gcloud_errors = None  # type: ignore


def _is_transient(exc: BaseException) -> bool:
    """Tenacity predicate — retry only on 429 / 5xx (D-20).

    Covers all error families used in Phase 1+:
    - google.genai.errors.ClientError (only retry on code==429)
    - google.genai.errors.ServerError (any 5xx)
    - google.api_core.exceptions.{ResourceExhausted, ServiceUnavailable, DeadlineExceeded}
    - httpx.HTTPStatusError (status 429 OR 500-599)
    - httpx.TimeoutException, httpx.NetworkError
    """
    # google-genai
    if genai_errors is not None:
        if isinstance(exc, genai_errors.ClientError):
            return getattr(exc, "code", 0) == 429
        if isinstance(exc, genai_errors.ServerError):
            return True

    # google-api-core (used by google-cloud-texttospeech)
    if gcloud_errors is not None:
        if isinstance(
            exc,
            (
                gcloud_errors.ResourceExhausted,
                gcloud_errors.ServiceUnavailable,
                gcloud_errors.DeadlineExceeded,
            ),
        ):
            return True

    # httpx
    if isinstance(exc, httpx.HTTPStatusError):
        s = exc.response.status_code
        return s == 429 or 500 <= s < 600
    if isinstance(exc, (httpx.TimeoutException, httpx.NetworkError)):
        return True

    return False


def with_api_retry(label: str) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """Decorator factory — wrap an API call with retry on 429/5xx (D-20..D-21).

    Usage:
        @with_api_retry("gemini")
        def call(): ...

    `label` shows up in the before-sleep log line.
    """
    return retry(
        retry=retry_if_exception(_is_transient),
        # 1, 2, 4, 8, 16, ... capped at 60s + uniform 0..2s jitter
        wait=wait_exponential(multiplier=1, min=1, max=60) + wait_random(0, 2),
        stop=stop_after_attempt(5),
        before_sleep=_before_sleep_loguru,
        reraise=True,
    )


class TokenBucket:
    """Simple thread-safe token bucket — pre-API gate per D-22..D-24.

    `take()` blocks until at least one token is available, then consumes one.
    `rate_per_sec` is the refill rate; `capacity` is the burst budget.

    Examples:
        gemini_pro_bucket   = TokenBucket(5/60, capacity=5)    # 5 RPM
        gemini_flash_bucket = TokenBucket(15/60, capacity=15)  # 15 RPM
        tts_bucket          = TokenBucket(5,    capacity=5)    # 5/sec
    """

    def __init__(self, rate_per_sec: float, capacity: int):
        if rate_per_sec <= 0:
            raise ValueError("rate_per_sec must be positive")
        if capacity < 1:
            raise ValueError("capacity must be >= 1")
        self.rate = float(rate_per_sec)
        self.capacity = int(capacity)
        self.tokens: float = float(capacity)
        self.last = time.monotonic()
        self.lock = threading.Lock()

    def take(self) -> None:
        """Block until a token is available, then consume one."""
        with self.lock:
            now = time.monotonic()
            self.tokens = min(self.capacity, self.tokens + (now - self.last) * self.rate)
            self.last = now
            if self.tokens < 1:
                sleep_for = (1 - self.tokens) / self.rate
                time.sleep(sleep_for)
                self.tokens = 0.0
            else:
                self.tokens -= 1

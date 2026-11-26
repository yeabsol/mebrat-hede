"""Bounded retries with exponential backoff, jitter and Retry-After support.

We do NOT use the SDK's built-in retries (they are disabled with attempts=1)
because hidden retries would spend quota without being logged. Every attempt
goes through `call_with_retries`, which logs it to runs.jsonl.

Error categories decide whether a retry is worth it:
- auth, invalid_request, unsupported_model, quota_daily, safety -> never retry
- rate_limit (per-minute 429), server (5xx), timeout, network     -> retry
"""
from __future__ import annotations

import random
import time
from dataclasses import dataclass
from typing import Any, Callable

RETRYABLE = {"rate_limit", "server", "timeout", "network"}


@dataclass
class ProviderError(Exception):
    """Normalized provider failure. `message` must already be safe to log."""
    category: str
    message: str
    http_status: int | None = None
    retry_after_s: float | None = None
    reached_server: bool = True     # False only if the request never left this machine
    request_id: str | None = None

    def __str__(self) -> str:
        return f"[{self.category}] {self.message}"


def classify_http(status: int | None, body: str) -> str:
    text = (body or "").lower()
    if status in (401, 403):
        return "auth"
    if status == 404:
        return "unsupported_model"
    if status == 429:
        daily_markers = ("perday", "per day", "per_day", "requestsperday", "daily", "neurons")
        return "quota_daily" if any(m in text for m in daily_markers) else "rate_limit"
    if status in (400, 405, 409, 413, 422):
        if "not found" in text and "model" in text:
            return "unsupported_model"
        return "invalid_request"
    if status is not None and status >= 500:
        return "server"
    return "unknown"


def parse_retry_after(value: str | None) -> float | None:
    if not value:
        return None
    try:
        return max(0.0, float(value))
    except ValueError:
        return None  # HTTP-date form is rare for these APIs; fall back to backoff


def backoff_delay(attempt: int, base: float = 2.0, cap: float = 30.0) -> float:
    """Exponential backoff with full jitter: random in [0, min(cap, base*2^(attempt-1))]."""
    return random.uniform(0, min(cap, base * (2 ** (attempt - 1))))


def call_with_retries(
    fn: Callable[[int], Any],
    *,
    max_attempts: int,
    on_attempt: Callable[[int, Any, ProviderError | None, float], None],
    before_attempt: Callable[[int], None] | None = None,
    min_delay_s: float = 0.0,
    sleep: Callable[[float], None] = time.sleep,
) -> Any:
    """Run fn(attempt) up to max_attempts times.

    on_attempt(attempt, result, error, latency_s) is called after EVERY attempt
    (success or failure) so the caller can log it. before_attempt(attempt) runs
    first and may raise (e.g. budget exhausted) to stop before a request is sent.
    """
    last_error: ProviderError | None = None
    for attempt in range(1, max_attempts + 1):
        if before_attempt:
            before_attempt(attempt)
        t0 = time.perf_counter()
        try:
            result = fn(attempt)
        except ProviderError as err:
            latency = time.perf_counter() - t0
            on_attempt(attempt, None, err, latency)
            last_error = err
            if err.category not in RETRYABLE or attempt == max_attempts:
                raise
            delay = err.retry_after_s if err.retry_after_s is not None else backoff_delay(attempt)
            sleep(max(delay, min_delay_s))
            continue
        latency = time.perf_counter() - t0
        on_attempt(attempt, result, None, latency)
        return result
    raise last_error  # pragma: no cover  (loop always returns or raises)

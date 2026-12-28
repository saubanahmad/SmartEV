"""Shared rolling-window rate limiter and bounded retry helper for Gemini API calls."""

from __future__ import annotations

import re
import time
from collections import deque
from typing import Callable, TypeVar

T = TypeVar("T")


class DailyQuotaExhaustedError(RuntimeError):
    """Raised when the provider reports daily quota exhaustion."""


class RollingRateLimiter:
    """Thread-safe-enough single-process rolling 60-second RPM limiter."""

    def __init__(self, max_rpm: int = 12, window_seconds: float = 60.0) -> None:
        self.max_rpm = max_rpm
        self.window_seconds = window_seconds
        self._timestamps: deque[float] = deque()

    def wait_if_needed(self, sleep_fn: Callable[[float], None] = time.sleep, now_fn: Callable[[], float] = time.monotonic) -> float:
        now = now_fn()
        while self._timestamps and (now - self._timestamps[0]) >= self.window_seconds:
            self._timestamps.popleft()
        waited = 0.0
        if len(self._timestamps) >= self.max_rpm:
            waited = self.window_seconds - (now - self._timestamps[0]) + 0.5
            if waited > 0:
                sleep_fn(waited)
            now = now_fn()
            while self._timestamps and (now - self._timestamps[0]) >= self.window_seconds:
                self._timestamps.popleft()
        self._timestamps.append(now_fn())
        return waited


SHARED_RATE_LIMITER = RollingRateLimiter(max_rpm=12, window_seconds=60.0)


def is_daily_quota_error(message: str) -> bool:
    return "PerDay" in message or "daily" in message.lower()


def is_transient_api_error(message: str) -> bool:
    if is_daily_quota_error(message):
        return False
    return any(
        tok in message
        for tok in ("429", "RESOURCE_EXHAUSTED", "503", "UNAVAILABLE", "SSL", "UNEXPECTED_EOF", "Timeout")
    )


def extract_retry_delay_seconds(message: str, default: float = 20.0) -> float:
    m = re.search(r"retry in (\d+(?:\.\d+)?)s", message, re.IGNORECASE)
    return float(m.group(1)) + 2.0 if m else default


def call_with_retry(
    fn: Callable[[], T],
    max_retries: int = 3,
    limiter: RollingRateLimiter | None = SHARED_RATE_LIMITER,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> tuple[T, int]:
    """Execute fn() with rolling-window rate limiting and bounded transient retries."""
    retries = 0
    for attempt in range(max_retries + 1):
        if limiter is not None:
            limiter.wait_if_needed(sleep_fn=sleep_fn)
        try:
            return fn(), retries
        except Exception as exc:
            msg = str(exc)
            if is_daily_quota_error(msg):
                raise DailyQuotaExhaustedError(msg) from exc
            if not is_transient_api_error(msg) or attempt >= max_retries:
                raise
            retries += 1
            delay = extract_retry_delay_seconds(msg, default=15.0 * (2 ** attempt))
            sleep_fn(delay)
    raise RuntimeError("Unreachable retry loop exit")

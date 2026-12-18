"""Retry budget and circuit breaker."""
from __future__ import annotations


class RetryBudget:
    """Allow retries only while retries <= ratio * requests (plus a small floor)."""

    def __init__(self, ratio: float = 0.1, floor: int = 10):
        self.ratio, self.floor, self.requests, self.retries = ratio, floor, 0, 0

    def on_request(self) -> None:
        self.requests += 1

    def allow_retry(self) -> bool:
        if self.retries < self.floor + self.ratio * self.requests:
            self.retries += 1
            return True
        return False


class CircuitBreaker:
    def __init__(self, failures: int = 5, cooldown_s: float = 30):
        self.failures, self.cooldown, self.count, self.opened_at = failures, cooldown_s, 0, None

    def allow(self, now: float) -> bool:
        if self.opened_at is None:
            return True
        if now - self.opened_at >= self.cooldown:
            return True                      # half-open: let one probe through
        return False

    def record(self, ok: bool, now: float) -> None:
        if ok:
            self.count, self.opened_at = 0, None
        else:
            self.count += 1
            if self.count >= self.failures:
                self.opened_at = now

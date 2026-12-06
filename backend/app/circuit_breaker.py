"""Sliding-window 60-second circuit breaker with cross-provider failover.

Tracks rolling 60-second call outcomes (`deque` of `(timestamp, is_error)`) per
provider (`bedrock`, `vertex`, `openai`).

Default thresholds:
  - window_seconds = 60.0
  - min_calls = 10
  - error_threshold = 0.20  (>20% error rate trips to OPEN)
  - cooldown_seconds = 30.0 (after 30s transitions OPEN -> HALF_OPEN)

Failover chain order: bedrock -> vertex -> openai
"""

from __future__ import annotations

import threading
import time
from collections import deque
from dataclasses import dataclass, field
from typing import Any, Callable, Deque, Dict, List, Optional, Tuple

PROVIDER_FAILOVER_ORDER: Tuple[str, ...] = ("bedrock", "vertex", "openai")

PROVIDER_CANONICAL_ALIASES: Dict[str, str] = {
    "bedrock": "bedrock",
    "aws_bedrock": "bedrock",
    "vertex": "vertex",
    "google_vertex": "vertex",
    "openai": "openai",
    "open_weight": "open_weight",
}


def canonical_provider_key(provider: str) -> str:
    return PROVIDER_CANONICAL_ALIASES.get(provider.lower().strip(), provider.lower().strip())


@dataclass
class SlidingWindowCircuitBreaker:
    """Rolling-window circuit breaker for a single LLM provider."""

    provider: str
    window_seconds: float = 60.0
    min_calls: int = 10
    error_threshold: float = 0.20
    cooldown_seconds: float = 30.0
    clock: Callable[[], float] = field(default=time.monotonic, repr=False)

    state: str = "CLOSED"  # CLOSED | OPEN | HALF_OPEN
    opened_at: float = 0.0
    total_calls: int = 0
    total_errors: int = 0
    total_429s: int = 0
    total_5xxs: int = 0
    total_failovers: int = 0
    consecutive_failures: int = 0
    _outcomes: Deque[Tuple[float, bool]] = field(default_factory=deque, repr=False)
    _lock: threading.RLock = field(default_factory=threading.RLock, repr=False)

    def _prune(self, now: float) -> None:
        cutoff = now - self.window_seconds
        while self._outcomes and self._outcomes[0][0] < cutoff:
            self._outcomes.popleft()

    def window_stats(self, now: Optional[float] = None) -> Tuple[int, int, float]:
        with self._lock:
            ts = now if now is not None else self.clock()
            self._prune(ts)
            count = len(self._outcomes)
            errors = sum(1 for _, is_err in self._outcomes if is_err)
            rate = (errors / count) if count > 0 else 0.0
            return count, errors, rate

    def allow_request(self, now: Optional[float] = None) -> bool:
        with self._lock:
            ts = now if now is not None else self.clock()
            self._prune(ts)
            if self.state == "CLOSED":
                return True
            if self.state == "OPEN":
                if (ts - self.opened_at) >= self.cooldown_seconds:
                    self.state = "HALF_OPEN"
                    return True
                return False
            # HALF_OPEN probe allowed
            return True

    def record_success(self, now: Optional[float] = None) -> str:
        with self._lock:
            ts = now if now is not None else self.clock()
            self._prune(ts)
            self._outcomes.append((ts, False))
            self.total_calls += 1
            self.consecutive_failures = 0
            if self.state == "HALF_OPEN":
                # Reset window after successful recovery probe so stale errors don't immediately re-open
                self._outcomes.clear()
                self._outcomes.append((ts, False))
                self.state = "CLOSED"
            return self.state

    def record_error(
        self,
        status_code: int = 429,
        now: Optional[float] = None,
    ) -> str:
        with self._lock:
            ts = now if now is not None else self.clock()
            self._prune(ts)
            self._outcomes.append((ts, True))
            self.total_calls += 1
            self.total_errors += 1
            self.consecutive_failures += 1
            if status_code == 429:
                self.total_429s += 1
            elif status_code >= 500:
                self.total_5xxs += 1

            if self.state == "HALF_OPEN":
                self.state = "OPEN"
                self.opened_at = ts
                return self.state

            count = len(self._outcomes)
            errors = sum(1 for _, is_err in self._outcomes if is_err)
            error_rate = (errors / count) if count > 0 else 0.0
            if count >= self.min_calls and error_rate > self.error_threshold:
                self.state = "OPEN"
                self.opened_at = ts
            return self.state

    # Backwards-compatible alias
    def record_429(self, now: Optional[float] = None) -> str:
        return self.record_error(status_code=429, now=now)

    def reset(self) -> None:
        with self._lock:
            self._outcomes.clear()
            self.state = "CLOSED"
            self.opened_at = 0.0
            self.consecutive_failures = 0

    def snapshot(self, now: Optional[float] = None) -> Dict[str, Any]:
        with self._lock:
            ts = now if now is not None else self.clock()
            self._prune(ts)
            # Reflect cooldown transition in read-only snapshot view
            effective_state = self.state
            if effective_state == "OPEN" and (ts - self.opened_at) >= self.cooldown_seconds:
                effective_state = "HALF_OPEN"
            count = len(self._outcomes)
            errors = sum(1 for _, is_err in self._outcomes if is_err)
            err_rate = round((errors / count), 4) if count > 0 else 0.0
            return {
                "provider": self.provider,
                "state": effective_state,
                "window_seconds": self.window_seconds,
                "min_calls": self.min_calls,
                "error_threshold": self.error_threshold,
                "cooldown_seconds": self.cooldown_seconds,
                "window_calls": count,
                "window_errors": errors,
                "window_error_rate": err_rate,
                "consecutive_failures": self.consecutive_failures,
                "total_calls": self.total_calls,
                "total_errors": self.total_errors,
                "total_429s": self.total_429s,
                "total_5xxs": self.total_5xxs,
                "total_failovers": self.total_failovers,
            }


class CircuitBreakerRegistry:
    """Manages per-provider 60s sliding-window circuit breakers & failover ordering."""

    def __init__(
        self,
        window_seconds: float = 60.0,
        min_calls: int = 10,
        error_threshold: float = 0.20,
        cooldown_seconds: float = 30.0,
        clock: Callable[[], float] = time.monotonic,
        providers: Tuple[str, ...] = ("bedrock", "vertex", "openai", "open_weight"),
    ) -> None:
        self.window_seconds = window_seconds
        self.min_calls = min_calls
        self.error_threshold = error_threshold
        self.cooldown_seconds = cooldown_seconds
        self.clock = clock
        self._breakers: Dict[str, SlidingWindowCircuitBreaker] = {
            p: SlidingWindowCircuitBreaker(
                provider=p,
                window_seconds=window_seconds,
                min_calls=min_calls,
                error_threshold=error_threshold,
                cooldown_seconds=cooldown_seconds,
                clock=clock,
            )
            for p in providers
        }

    def get(self, provider: str) -> SlidingWindowCircuitBreaker:
        key = canonical_provider_key(provider)
        if key not in self._breakers:
            self._breakers[key] = SlidingWindowCircuitBreaker(
                provider=key,
                window_seconds=self.window_seconds,
                min_calls=self.min_calls,
                error_threshold=self.error_threshold,
                cooldown_seconds=self.cooldown_seconds,
                clock=self.clock,
            )
        return self._breakers[key]

    def failover_chain(self, primary_provider: Optional[str] = None) -> List[str]:
        base = list(PROVIDER_FAILOVER_ORDER)
        if primary_provider:
            key = canonical_provider_key(primary_provider)
            if key in base:
                base.remove(key)
                base.insert(0, key)
            else:
                base.insert(0, key)
        return base

    def reset_all(self) -> None:
        for breaker in self._breakers.values():
            breaker.reset()

    def snapshot(self, now: Optional[float] = None) -> Dict[str, Any]:
        return {k: b.snapshot(now=now) for k, b in self._breakers.items()}

"""Thread-safe sliding-window login rate limiter."""

import threading
import time
from collections import defaultdict, deque


class LoginRateLimiter:
    """Tracks failed login attempts per key within a sliding time window."""

    def __init__(self, max_attempts: int = 5, window_seconds: int = 300) -> None:
        self.max_attempts = max_attempts
        self.window_seconds = window_seconds
        self._attempts: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def _prune(self, key: str, now: float) -> deque[float]:
        bucket = self._attempts[key]
        cutoff = now - self.window_seconds
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()
        return bucket

    def is_blocked(self, key: str) -> tuple[bool, int]:
        """Return (blocked, retry_after_seconds)."""
        now = time.monotonic()
        with self._lock:
            bucket = self._prune(key, now)
            if len(bucket) >= self.max_attempts:
                retry_after = max(1, int(self.window_seconds - (now - bucket[0])))
                return True, retry_after
            return False, 0

    def record_failure(self, key: str) -> None:
        """Record a failed login attempt timestamp."""
        now = time.monotonic()
        with self._lock:
            bucket = self._prune(key, now)
            bucket.append(now)

    def reset(self, key: str) -> None:
        """Clear recorded failures on successful login."""
        with self._lock:
            self._attempts.pop(key, None)

    def clear_all(self) -> None:
        """Clear all tracked attempts (useful for tests)."""
        with self._lock:
            self._attempts.clear()

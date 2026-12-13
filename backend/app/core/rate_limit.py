"""In-process sliding-window rate limiting.

The limiter is intentionally dependency-free so local and test environments do
not require Redis. A multi-process deployment should move this state to Redis or
an API gateway; the interface (`hit`) is designed to make that swap easy.
"""

from __future__ import annotations

from collections import defaultdict, deque
from threading import Lock
from time import monotonic


class RateLimiter:
    def __init__(self, *, enabled: bool, limit: int, window_seconds: int) -> None:
        self.enabled = enabled
        self.limit = limit
        self.window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def hit(self, key: str, *, now: float | None = None) -> float | None:
        """Record a hit and return seconds to wait, or ``None`` if allowed.

        ``None`` means the request is within the limit. A positive float is the
        retry delay (``0`` means the caller may retry immediately).
        """
        if not self.enabled:
            return None

        timestamp = monotonic() if now is None else now
        cutoff = timestamp - self.window_seconds

        with self._lock:
            bucket = self._hits[key]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()

            if len(bucket) >= self.limit:
                return max(0.0, bucket[0] + self.window_seconds - timestamp)

            bucket.append(timestamp)
            return None

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()

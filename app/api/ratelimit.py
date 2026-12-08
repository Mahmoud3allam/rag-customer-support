"""In-memory rate limiting: at most N requests per time window, per visitor.

"Sliding window log": remember the timestamps of each visitor's recent requests; a new
request is allowed only if fewer than `limit` happened in the last `window` seconds.

Limitation (fine for one server process): the counts live in this process's memory, so
they reset on restart and aren't shared between several server instances. At larger scale
you'd keep them in Redis instead.

Swift analogy: a small class holding `[String: [Date]]`, with an injectable clock for tests.
"""

import time
from collections import defaultdict, deque
from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True)
class Limit:
    requests: int
    window_seconds: float


class RateLimiter:
    def __init__(self, limits: list[Limit], clock: Callable[[], float] = time.monotonic) -> None:
        self.limits = limits
        self.clock = clock  # injectable, so tests don't have to wait real minutes
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def retry_after(self, key: str) -> float:
        """0 if `key` may make a request now (and records it), else seconds to wait."""
        now = self.clock()
        hits = self._hits[key]
        longest = max(limit.window_seconds for limit in self.limits)
        while hits and now - hits[0] >= longest:  # forget hits older than every window
            hits.popleft()

        wait = 0.0
        for limit in self.limits:
            recent = [t for t in hits if now - t < limit.window_seconds]
            if len(recent) >= limit.requests:
                # Allowed again once the oldest hit in this window expires.
                wait = max(wait, limit.window_seconds - (now - recent[0]))
        if wait == 0:
            hits.append(now)
        return wait


# Chat: a person typing realistically never hits these; a script spamming the bot does.
CHAT_LIMITER = RateLimiter([Limit(8, 60), Limit(40, 3600)])

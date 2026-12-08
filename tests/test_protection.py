"""Rate limiter and origin check: pure logic with a fake clock (no waiting, no network)."""

from app.api.auth import origin_allowed
from app.api.ratelimit import Limit, RateLimiter


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def test_allows_up_to_the_limit_then_blocks() -> None:
    clock = FakeClock()
    limiter = RateLimiter([Limit(3, 60)], clock=clock)

    assert [limiter.retry_after("visitor") for _ in range(3)] == [0, 0, 0]
    assert limiter.retry_after("visitor") == 60  # 4th request: wait for the oldest to expire


def test_window_slides_and_visitors_are_separate() -> None:
    clock = FakeClock()
    limiter = RateLimiter([Limit(1, 60)], clock=clock)
    assert limiter.retry_after("a") == 0
    assert limiter.retry_after("b") == 0          # another visitor has their own budget
    assert limiter.retry_after("a") > 0
    clock.now += 61
    assert limiter.retry_after("a") == 0          # a minute later, allowed again


def test_longer_window_also_applies() -> None:
    clock = FakeClock()
    limiter = RateLimiter([Limit(10, 60), Limit(2, 3600)], clock=clock)
    limiter.retry_after("a")
    clock.now += 120
    limiter.retry_after("a")
    clock.now += 120
    assert limiter.retry_after("a") > 0           # 3rd within the hour, though minutes apart


def test_origin_check() -> None:
    allowed = ("https://mahmoudallam.dev", "https://www.mahmoudallam.dev")
    assert origin_allowed("https://mahmoudallam.dev", allowed)
    assert origin_allowed("https://MahmoudAllam.dev/", allowed)   # case and slash ignored
    assert not origin_allowed("https://evil.example", allowed)
    assert not origin_allowed(None, allowed)                     # no Origin header
    assert origin_allowed("https://anything.example", ())        # empty list = open

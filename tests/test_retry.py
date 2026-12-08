"""Retry tests with a fake operation: no Voyage, no database, no real waiting."""

import pytest
from voyageai import error as voyage_errors

from app.retrieval import resilience


class FlakyOperation:
    """Fails with the given errors first, then succeeds. Like a Swift test double/mock."""

    def __init__(self, errors: list[Exception]) -> None:
        self.errors = errors
        self.calls = 0

    def __call__(self) -> str:  # makes instances callable like functions
        self.calls += 1
        if self.errors:
            raise self.errors.pop(0)
        return "done"


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch: pytest.MonkeyPatch) -> None:
    """Replace time.sleep so tests don't actually wait 20+ seconds."""
    monkeypatch.setattr(resilience.time, "sleep", lambda seconds: None)


def test_retries_rate_limit_then_succeeds() -> None:
    operation = FlakyOperation([voyage_errors.RateLimitError("slow down")])

    result = resilience.call_with_retry(operation, delays=(1, 2))

    assert result == "done"
    assert operation.calls == 2


def test_gives_up_after_all_delays() -> None:
    operation = FlakyOperation([voyage_errors.RateLimitError("slow down")] * 3)

    with pytest.raises(voyage_errors.RateLimitError):
        resilience.call_with_retry(operation, delays=(1, 2))

    assert operation.calls == 3  # first try + 2 retries


def test_does_not_retry_permanent_errors() -> None:
    operation = FlakyOperation([voyage_errors.AuthenticationError("bad key")])

    with pytest.raises(voyage_errors.AuthenticationError):
        resilience.call_with_retry(operation, delays=(1, 2))

    assert operation.calls == 1

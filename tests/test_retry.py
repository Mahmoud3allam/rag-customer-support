"""Retry tests with a fake vector store: no Voyage, no database, no real waiting."""

import pytest
from langchain_core.documents import Document
from voyageai import error as voyage_errors

from app.ingestion import pipeline


class FakeVectorStore:
    """Fails with the given errors first, then succeeds. Like a Swift test double/mock."""

    def __init__(self, errors: list[Exception]) -> None:
        self.errors = errors
        self.calls = 0

    def add_documents(self, documents: list[Document], ids: list[str]) -> list[str]:
        self.calls += 1
        if self.errors:
            raise self.errors.pop(0)
        return ids


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch: pytest.MonkeyPatch) -> None:
    """Replace time.sleep so tests don't actually wait 20+ seconds."""
    monkeypatch.setattr(pipeline.time, "sleep", lambda seconds: None)


CHUNKS = [Document(page_content="hello", metadata={})]


def test_retries_rate_limit_then_succeeds() -> None:
    store = FakeVectorStore([voyage_errors.RateLimitError("slow down")])

    pipeline.add_with_retry(store, CHUNKS, ids=["1"], delays=(1, 2))

    assert store.calls == 2


def test_gives_up_after_all_delays() -> None:
    store = FakeVectorStore([voyage_errors.RateLimitError("slow down")] * 3)

    with pytest.raises(voyage_errors.RateLimitError):
        pipeline.add_with_retry(store, CHUNKS, ids=["1"], delays=(1, 2))

    assert store.calls == 3  # first try + 2 retries


def test_does_not_retry_permanent_errors() -> None:
    store = FakeVectorStore([voyage_errors.AuthenticationError("bad key")])

    with pytest.raises(voyage_errors.AuthenticationError):
        pipeline.add_with_retry(store, CHUNKS, ids=["1"], delays=(1, 2))

    assert store.calls == 1

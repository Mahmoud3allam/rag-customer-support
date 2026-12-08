"""Retry temporary Voyage failures (rate limit, timeout, server down) with growing waits.

Used by both ingestion (embedding chunks) and retrieval (embedding the question, reranking).
Swift analogy: a generic `func withRetry<T>(delays: [Int], _ body: () throws -> T) rethrows -> T`.
"""

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from typing import TypeVar

from voyageai import error as voyage_errors

from app.core.config import EMBED_RETRY_DELAYS

logger = logging.getLogger(__name__)

T = TypeVar("T")  # a generic type parameter, like Swift's <T>

# Temporary problems worth retrying. Anything else (bad key, bad input) fails immediately.
RETRYABLE_ERRORS = (
    voyage_errors.RateLimitError,
    voyage_errors.ServiceUnavailableError,
    voyage_errors.APIConnectionError,
    voyage_errors.Timeout,
)


def call_with_retry(operation: Callable[[], T], delays: tuple[int, ...] = EMBED_RETRY_DELAYS) -> T:
    """Run `operation()`; on a temporary Voyage error wait delays[0], retry, wait delays[1]..."""
    for attempt, delay in enumerate((*delays, None), start=1):
        try:
            return operation()
        except RETRYABLE_ERRORS as error:
            if delay is None:  # out of retries: let the caller handle it
                raise
            _log_retry(error, delay, attempt, len(delays))
            time.sleep(delay)
    raise AssertionError("unreachable")  # the loop always returns or raises


async def acall_with_retry(
    operation: Callable[[], Awaitable[T]], delays: tuple[int, ...] = EMBED_RETRY_DELAYS
) -> T:
    """Async version: `await asyncio.sleep` lets the server handle other requests while waiting."""
    for attempt, delay in enumerate((*delays, None), start=1):
        try:
            return await operation()
        except RETRYABLE_ERRORS as error:
            if delay is None:
                raise
            _log_retry(error, delay, attempt, len(delays))
            await asyncio.sleep(delay)
    raise AssertionError("unreachable")


def _log_retry(error: Exception, delay: int, attempt: int, total: int) -> None:
    logger.warning("Voyage: %s. Retrying in %ss (attempt %s of %s)...",
                   type(error).__name__, delay, attempt, total)

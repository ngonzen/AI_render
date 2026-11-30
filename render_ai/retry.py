from __future__ import annotations

import time
from typing import Callable, TypeVar

from .errors import TransientError

T = TypeVar("T")


def with_retry(
    fn: Callable[[], T],
    *,
    max_retries: int = 3,
    base_delay: float = 1.0,
    max_delay: float = 30.0,
    sleep: Callable[[float], None] = time.sleep,
) -> T:
    """Single retry layer: exponential backoff, honours Retry-After.

    Only TransientError is retried. UncertainTimeout and ProviderError propagate.
    """
    attempt = 0
    while True:
        try:
            return fn()
        except TransientError as exc:
            if attempt >= max_retries:
                raise
            delay = min(max_delay, base_delay * (2**attempt))
            if exc.retry_after is not None:
                delay = max(delay, min(exc.retry_after, max_delay * 4))
            sleep(delay)
            attempt += 1

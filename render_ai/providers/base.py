"""Provider contracts. The pipeline only depends on these; SDK details stay inside adapters."""
from __future__ import annotations

import email.utils
import time
from dataclasses import dataclass
from typing import Protocol

from ..errors import ProviderError, TransientError, UncertainTimeout

DIRECTION_FIELDS = ("name", "intent", "palette", "materials", "surfaces", "lighting", "assumptions", "open_questions")


@dataclass(frozen=True)
class ImageInput:
    data: bytes
    role: str  # e.g. "lineart-target", "concept", "material-sample"
    name: str = "image.png"


class TextProvider(Protocol):
    def propose_directions(self, brief: dict, refs: list[ImageInput], n: int = 3) -> list[dict]: ...


class ImageProvider(Protocol):
    def generate(self, prompt: str, size: str = "auto") -> bytes: ...
    def edit(self, prompt: str, images: list[ImageInput], size: str = "auto") -> bytes: ...


class PostProvider(Protocol):
    def edit(self, prompt: str, images: list[ImageInput]) -> bytes: ...


@dataclass
class Providers:
    text: TextProvider
    concept: ImageProvider
    render: ImageProvider
    post: PostProvider
    live: bool = False


def validate_direction(d: object) -> dict:
    """Contract check at the SDK boundary: a direction must have every required field."""
    if not isinstance(d, dict):
        raise ProviderError("Direction is not an object.")
    missing = [k for k in DIRECTION_FIELDS if k not in d]
    if missing:
        raise ProviderError(f"Direction missing fields: {', '.join(missing)}")
    if not str(d["name"]).strip():
        raise ProviderError("Direction has an empty name.")
    if not isinstance(d["palette"], list) or not d["palette"]:
        raise ProviderError("Direction palette must be a non-empty list.")
    return d


def parse_retry_after(value: str | None, *, now: float | None = None) -> float | None:
    """Retry-After may be delta-seconds or an HTTP date."""
    if not value:
        return None
    value = value.strip()
    try:
        return max(0.0, float(value))
    except ValueError:
        pass
    try:
        dt = email.utils.parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None
    return max(0.0, dt.timestamp() - (now if now is not None else time.time()))


def map_sdk_error(exc: BaseException) -> BaseException:
    """Translate SDK exceptions without importing the SDKs (works with stubs too).

    - 429 / 5xx -> TransientError (retried, Retry-After honoured)
    - timeouts and connection errors -> UncertainTimeout: the request may already have been processed and
      billed, so the user decides (never an automatic second paid call)
    - everything else -> ProviderError (not retried)
    """
    name = type(exc).__name__
    status = getattr(exc, "status_code", None)
    headers = getattr(getattr(exc, "response", None), "headers", None) or getattr(exc, "headers", None) or {}
    retry_after = parse_retry_after(headers.get("retry-after") if hasattr(headers, "get") else None)
    if "Timeout" in name or isinstance(exc, (TimeoutError, ConnectionError)) or "APIConnection" in name \
            or "ConnectionError" in name:
        return UncertainTimeout(f"Timed out; result unknown ({name}).")
    if status == 429 or (isinstance(status, int) and status >= 500) or "RateLimit" in name:
        return TransientError(f"{name} (status {status})", retry_after=retry_after)
    return ProviderError(f"{name}: {str(exc)[:300]}")

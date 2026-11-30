class RenderAIError(Exception):
    """Base class."""


class ConfigError(RenderAIError):
    """Missing key or bad configuration."""


class ImageError(RenderAIError):
    """Unreadable, corrupt, oversized or unsupported image."""


class ProviderError(RenderAIError):
    """Provider returned an unusable response (text only, corrupt bytes, schema mismatch)."""


class TransientError(ProviderError):
    """Retryable failure (rate limit, 5xx, connection reset)."""

    def __init__(self, message: str, retry_after: float | None = None):
        super().__init__(message)
        self.retry_after = retry_after


class UncertainTimeout(ProviderError):
    """Timeout where the provider may still have produced (and billed) a result.

    Never retried automatically: the user decides whether to run again.
    """


class StateError(RenderAIError):
    """Operation not allowed in the current approval / dependency state."""


class ExportBlocked(StateError):
    def __init__(self, reasons: list[str]):
        super().__init__("; ".join(reasons))
        self.reasons = reasons

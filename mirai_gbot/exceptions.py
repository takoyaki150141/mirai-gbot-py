"""Exceptions raised by the mirai-gbot client."""

from __future__ import annotations

from typing import Optional


class MiraiError(Exception):
    """Base class for every error raised by this library."""


class APIConnectionError(MiraiError):
    """Raised when the server cannot be reached or the connection drops."""


class APIStatusError(MiraiError):
    """Raised when the server responds with an HTTP error status."""

    def __init__(self, message: str, status_code: int, body: str = "") -> None:
        super().__init__(message)
        self.status_code = status_code
        self.body = body

    def __str__(self) -> str:
        base = super().__str__()
        if self.body:
            preview = self.body.strip()
            if len(preview) > 500:
                preview = preview[:500] + "..."
            return "%s (status %d): %s" % (base, self.status_code, preview)
        return "%s (status %d)" % (base, self.status_code)


class RateLimitError(APIStatusError):
    """Raised on HTTP 429 after retries are exhausted."""


class ResponseParseError(MiraiError):
    """Raised when a response has an unexpected shape."""

    def __init__(self, message: str, body: Optional[str] = None) -> None:
        super().__init__(message)
        self.body = body

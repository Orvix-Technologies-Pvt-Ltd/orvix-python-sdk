class OrvixError(Exception):
    """Base exception for all Orvix SDK errors."""


class AuthenticationError(OrvixError):
    """Raised on invalid credentials or expired tokens."""


class APIError(OrvixError):
    """Raised when the API returns a non-successful status."""

    def __init__(self, message: str, status_code: int = None):
        self.status_code = status_code
        super().__init__(message)


class RateLimitError(OrvixError):
    """Raised when the API rate limit is exceeded (HTTP 429)."""

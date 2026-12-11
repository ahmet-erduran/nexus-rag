"""Domain errors. The API layer maps each one to a status code and a stable ``code``."""


class NexusError(Exception):
    status_code = 500
    code = "internal_error"

    def __init__(self, message: str, *, headers: dict[str, str] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.headers = headers


class NotFoundError(NexusError):
    """Also used when the caller lacks read access, so existence is not disclosed."""

    status_code = 404
    code = "not_found"


class ConflictError(NexusError):
    status_code = 409
    code = "conflict"


class PermissionDeniedError(NexusError):
    """The caller can see the resource but may not perform this action on it."""

    status_code = 403
    code = "permission_denied"


class AuthenticationError(NexusError):
    status_code = 401
    code = "unauthenticated"


class ValidationFailedError(NexusError):
    status_code = 422
    code = "validation_failed"


class FileRejectedError(NexusError):
    status_code = 415
    code = "file_rejected"


class FileTooLargeError(NexusError):
    status_code = 413
    code = "file_too_large"


class RateLimitedError(NexusError):
    status_code = 429
    code = "rate_limited"


class DocumentParseError(NexusError):
    """The file is of an accepted type but no usable text could be extracted."""

    status_code = 422
    code = "parse_failed"


class SearchUnavailableError(NexusError):
    status_code = 503
    code = "search_unavailable"


class ProviderError(NexusError):
    """An LLM provider failed. ``message`` is safe to show; details go to the log."""

    status_code = 502
    code = "provider_error"

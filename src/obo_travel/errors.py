"""Exceptions raised by the OBO Travel client.

Nothing in this package sleeps or retries. When an error says it is
retryable, the caller decides whether and when to call again.
"""

from typing import Any, Dict, Optional

__all__ = [
    "OboTravelError",
    "ToolError",
    "RateLimitedError",
    "InvalidInputError",
    "NotFoundError",
    "NoAvailabilityError",
    "OfferExpiredError",
    "PriceChangedError",
    "TransportError",
    "RETRYABLE_CODES",
    "NON_RETRYABLE_CODES",
    "tool_error_from_payload",
]

NON_RETRYABLE_CODES = frozenset(
    {
        "INVALID_INPUT",
        "INVALID_DATES",
        "INVALID_OCCUPANCY",
        "DESTINATION_NOT_FOUND",
        "DESTINATION_AMBIGUOUS",
        "HOTEL_NOT_FOUND",
        "UNSUPPORTED_CURRENCY",
    }
)

RETRYABLE_CODES = frozenset(
    {
        "NO_AVAILABILITY",
        "UPSTREAM_TIMEOUT",
        "UPSTREAM_ERROR",
        "RATE_LIMITED",
        "OFFER_EXPIRED",
        "PRICE_CHANGED",
        "TOOL_BUDGET_EXCEEDED",
        "INTERNAL",
    }
)


class OboTravelError(Exception):
    """Base class for every error raised by this package."""

    def __init__(
        self,
        message: str,
        code: str = "ERROR",
        retryable: bool = False,
        retry_after_seconds: Optional[int] = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.retryable = retryable
        self.retry_after_seconds = retry_after_seconds

    def __str__(self) -> str:
        return "{}: {}".format(self.code, self.message)


class ToolError(OboTravelError):
    """A tool answered with ``isError: true``."""

    def __init__(
        self,
        code: str,
        message: str,
        retryable: Optional[bool] = None,
        suggested_action: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None,
        correlation_id: Optional[str] = None,
        retry_after_seconds: Optional[int] = None,
    ) -> None:
        if retryable is None:
            retryable = code in RETRYABLE_CODES
        super().__init__(
            message,
            code=code,
            retryable=bool(retryable),
            retry_after_seconds=retry_after_seconds,
        )
        self.suggested_action = suggested_action
        self.details = details if isinstance(details, dict) else {}
        self.correlation_id = correlation_id


class RateLimitedError(ToolError):
    """A request limit was hit. ``retry_after_seconds`` says when to try again."""


class InvalidInputError(ToolError):
    """The arguments were rejected (input, dates, occupancy, currency, ambiguous destination)."""


class NotFoundError(ToolError):
    """The destination or hotel was not found."""


class NoAvailabilityError(ToolError):
    """No rooms were available for the stay asked for."""


class OfferExpiredError(ToolError):
    """The offer id is no longer valid. Fetch fresh offers."""


class PriceChangedError(ToolError):
    """The price changed since the search. Fetch fresh offers."""


class TransportError(OboTravelError):
    """An HTTP, network or JSON-RPC level failure (not a tool error)."""

    def __init__(
        self,
        message: str,
        code: str = "TRANSPORT_ERROR",
        status: Optional[int] = None,
        rpc_code: Optional[int] = None,
        retryable: bool = False,
        retry_after_seconds: Optional[int] = None,
    ) -> None:
        super().__init__(
            message,
            code=code,
            retryable=retryable,
            retry_after_seconds=retry_after_seconds,
        )
        self.status = status
        self.rpc_code = rpc_code


_CLASS_BY_CODE = {
    "RATE_LIMITED": RateLimitedError,
    "INVALID_INPUT": InvalidInputError,
    "INVALID_DATES": InvalidInputError,
    "INVALID_OCCUPANCY": InvalidInputError,
    "UNSUPPORTED_CURRENCY": InvalidInputError,
    "DESTINATION_AMBIGUOUS": InvalidInputError,
    "DESTINATION_NOT_FOUND": NotFoundError,
    "HOTEL_NOT_FOUND": NotFoundError,
    "NO_AVAILABILITY": NoAvailabilityError,
    "OFFER_EXPIRED": OfferExpiredError,
    "PRICE_CHANGED": PriceChangedError,
}


def _int_or_none(value: Any) -> Optional[int]:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return int(value)
    if isinstance(value, str) and value.strip().isdigit():
        return int(value.strip())
    return None


def tool_error_from_payload(
    error: Any,
    correlation_id: Optional[str] = None,
    retry_after_header: Optional[str] = None,
) -> ToolError:
    """Build the right ToolError subclass from a ``structuredContent.error`` dict.

    Unknown codes become a plain ToolError.
    """
    if not isinstance(error, dict):
        error = {}
    code = str(error.get("code") or "UNKNOWN_ERROR")
    message = str(error.get("message") or "The tool returned an error.")
    details = error.get("details") if isinstance(error.get("details"), dict) else {}
    retry_after = _int_or_none(details.get("retry_after_seconds"))
    if retry_after is None:
        retry_after = _int_or_none(retry_after_header)
    retryable = error.get("retryable")
    cls = _CLASS_BY_CODE.get(code, ToolError)
    return cls(
        code=code,
        message=message,
        retryable=retryable if isinstance(retryable, bool) else None,
        suggested_action=error.get("suggested_action"),
        details=details,
        correlation_id=correlation_id,
        retry_after_seconds=retry_after,
    )

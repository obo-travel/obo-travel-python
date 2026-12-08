"""Python client for the OBO Travel public, read only hotel search MCP server.

There is no booking function: results carry signed links to book on the
website. Pass those links on unchanged.
"""

from ._version import __version__
from .client import DEFAULT_BASE_URL, OboTravelClient
from .errors import (
    InvalidInputError,
    NoAvailabilityError,
    NotFoundError,
    OboTravelError,
    OfferExpiredError,
    PriceChangedError,
    RateLimitedError,
    ToolError,
    TransportError,
)
from .models import (
    BookingLink,
    Destination,
    Freshness,
    HotelResult,
    Money,
    Offer,
    Price,
    ToolResult,
    Weekend,
)

__all__ = [
    "__version__",
    "DEFAULT_BASE_URL",
    "OboTravelClient",
    "OboTravelError",
    "ToolError",
    "RateLimitedError",
    "InvalidInputError",
    "NotFoundError",
    "NoAvailabilityError",
    "OfferExpiredError",
    "PriceChangedError",
    "TransportError",
    "BookingLink",
    "Destination",
    "Freshness",
    "HotelResult",
    "Money",
    "Offer",
    "Price",
    "ToolResult",
    "Weekend",
]

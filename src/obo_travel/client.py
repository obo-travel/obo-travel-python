"""A small client for the OBO Travel public hotel search MCP server.

Standard library only. One HTTP POST per call, no retries, no sleeping, no
loops over dates or pages. This client has no booking, payment or account
function. Booking and payment happen on the website through the links in
each result, which must be passed on exactly as received.
"""

import http.client
import itertools
import json
import socket
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional, Sequence, Union

from ._version import __version__
from .errors import (
    RateLimitedError,
    TransportError,
    _int_or_none,
    tool_error_from_payload,
)
from .models import (
    BookingLink,
    Deals,
    DestinationSearch,
    BrandHotels,
    FlexibleDates,
    HotelComparison,
    HotelDetails,
    HotelOffers,
    HotelSearch,
    OfferPolicies,
    PriceCalendar,
    ToolResult,
    TripIdeas,
    TripPlan,
    Weekends,
)

__all__ = ["OboTravelClient", "DEFAULT_BASE_URL", "PROTOCOL_VERSIONS"]

DEFAULT_BASE_URL = "https://onebookingonline.com/mcp"
PROTOCOL_VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")

_UNSET: Any = object()

#: Largest response body the client reads, in bytes.
MAX_RESPONSE_BYTES = 8 * 1024 * 1024

_LOOPBACK_HOSTS = ("localhost", "127.0.0.1", "::1")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Never follow redirects: a 3xx surfaces as an HTTPError.

    urllib would otherwise send the X-OBO-Key header on to the new location.
    """

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[override]
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)


def _is_rpc_error(payload: Any) -> bool:
    """True for a JSON-RPC error answer, not for any JSON body with an "error" key."""
    if not isinstance(payload, dict) or not isinstance(payload.get("error"), dict):
        return False
    code = payload["error"].get("code")
    return "jsonrpc" in payload or (isinstance(code, int) and not isinstance(code, bool))


def _read_limited(stream: Any, limit: int) -> bytes:
    """Read at most ``limit`` bytes; raise TransportError when there is more."""
    data = stream.read(limit + 1)
    if len(data) > limit:
        raise TransportError(
            "The server answer is larger than {} bytes.".format(limit),
            code="INVALID_RESPONSE",
        )
    return data

Rooms = Union[int, Sequence[Dict[str, Any]], None]


def _clean(arguments: Dict[str, Any]) -> Dict[str, Any]:
    """Drop arguments whose value is None."""
    return {k: v for k, v in arguments.items() if v is not None}


def _occupancy(
    adults: Optional[int],
    children: Optional[int],
    children_ages: Optional[Sequence[int]],
    rooms: Rooms,
) -> Dict[str, Any]:
    return {
        "adults": adults,
        "children": children,
        "children_ages": list(children_ages) if children_ages is not None else None,
        "rooms": list(rooms) if isinstance(rooms, (list, tuple)) else rooms,
    }


class OboTravelClient:
    """Client for the OBO Travel MCP server.

    ``api_key`` is optional. When given it is sent in the ``X-OBO-Key``
    header so the request limits count per key instead of per address. It is
    sent only over https, or over http to localhost for tests. It is not shown
    in ``repr()`` or in error messages. The key is kept on the object in a
    private attribute; do not dump the object's attributes into logs.
    """

    def __init__(
        self,
        base_url: str = DEFAULT_BASE_URL,
        api_key: Optional[str] = None,
        timeout: float = 30.0,
        user_agent: Optional[str] = None,
        source_context: Optional[str] = "github-python",
    ) -> None:
        parsed = urllib.parse.urlsplit(base_url or "")
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise ValueError("base_url must be an http or https URL")
        if api_key and parsed.scheme == "http" and parsed.hostname not in _LOOPBACK_HOSTS:
            raise ValueError("an API key needs an https base_url")
        self.base_url = base_url
        self.timeout = timeout
        self.user_agent = user_agent or "obo-travel-python/{}".format(__version__)
        self.source_context = source_context
        self.__api_key = api_key or None
        self._ids = itertools.count(1)
        self.max_response_bytes = MAX_RESPONSE_BYTES

    def __repr__(self) -> str:
        return "OboTravelClient(base_url={!r}, api_key={})".format(
            self.base_url, "'***'" if self.__api_key else "None"
        )

    @property
    def has_api_key(self) -> bool:
        return self.__api_key is not None

    # ------------------------------------------------------------------
    # Transport
    # ------------------------------------------------------------------

    def _headers(self) -> Dict[str, str]:
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": self.user_agent,
        }
        if self.__api_key:
            headers["X-OBO-Key"] = self.__api_key
        return headers

    def _post(self, message: Dict[str, Any]):
        """Send one JSON-RPC message. Returns (payload or None, headers)."""
        body = json.dumps(message).encode("utf-8")
        request = urllib.request.Request(
            self.base_url, data=body, headers=self._headers(), method="POST"
        )
        try:
            with _OPENER.open(request, timeout=self.timeout) as response:
                status = response.status
                headers = response.headers
                raw = _read_limited(response, self.max_response_bytes)
        except urllib.error.HTTPError as exc:
            self._raise_http_error(exc)
        except (socket.timeout, TimeoutError):
            raise TransportError(
                "The request timed out.", code="TIMEOUT", retryable=True
            ) from None
        except urllib.error.URLError as exc:
            reason = exc.reason
            if isinstance(reason, (socket.timeout, TimeoutError)):
                raise TransportError(
                    "The request timed out.", code="TIMEOUT", retryable=True
                ) from None
            raise TransportError(
                "Could not reach the server: {}".format(type(reason).__name__),
                code="NETWORK_ERROR",
                retryable=True,
            ) from None
        except http.client.HTTPException as exc:
            raise TransportError(
                "The connection failed: {}".format(type(exc).__name__),
                code="NETWORK_ERROR",
                retryable=True,
            ) from None
        except OSError as exc:
            raise TransportError(
                "Could not reach the server: {}".format(type(exc).__name__),
                code="NETWORK_ERROR",
                retryable=True,
            ) from None

        if status == 202 or not raw:
            return None, headers
        try:
            payload = json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            raise TransportError(
                "The server answered with invalid JSON.",
                code="INVALID_RESPONSE",
                status=status,
            ) from None
        if not isinstance(payload, dict):
            raise TransportError(
                "The server answered with an unexpected JSON value.",
                code="INVALID_RESPONSE",
                status=status,
            )
        return payload, headers

    def _raise_http_error(self, exc: "urllib.error.HTTPError") -> None:
        status = exc.code
        retry_after = _int_or_none(exc.headers.get("Retry-After") if exc.headers else None)
        try:
            payload = json.loads(_read_limited(exc, self.max_response_bytes).decode("utf-8"))
        except Exception:
            payload = None
        if _is_rpc_error(payload):
            self._raise_rpc_error(payload["error"], status=status, retry_after=retry_after)
        if status == 401:
            raise TransportError(
                "The API key was not accepted (HTTP 401).",
                code="INVALID_API_KEY",
                status=status,
                retryable=False,
            ) from None
        if status == 503:
            raise TransportError(
                "The server is unavailable (HTTP 503).",
                code="UNAVAILABLE",
                status=status,
                retryable=True,
                retry_after_seconds=retry_after,
            ) from None
        if status == 429:
            raise RateLimitedError(
                code="RATE_LIMITED",
                message="Too many requests (HTTP 429).",
                retryable=True,
                retry_after_seconds=retry_after,
            ) from None
        raise TransportError(
            "HTTP {} from the server.".format(status),
            code="HTTP_ERROR",
            status=status,
            retryable=status >= 500,
            retry_after_seconds=retry_after,
        ) from None

    def _raise_rpc_error(
        self,
        error: Dict[str, Any],
        status: Optional[int] = None,
        retry_after: Optional[int] = None,
    ) -> None:
        rpc_code = error.get("code")
        message = str(error.get("message") or "JSON-RPC error")
        data = error.get("data") if isinstance(error.get("data"), dict) else {}
        if rpc_code == -32000 and data.get("code") == "RATE_LIMITED":
            seconds = _int_or_none(data.get("retry_after_seconds"))
            raise RateLimitedError(
                code="RATE_LIMITED",
                message=message,
                retryable=True,
                details=data,
                retry_after_seconds=seconds if seconds is not None else retry_after,
            ) from None
        raise TransportError(
            message,
            code=str(data.get("code") or "RPC_ERROR"),
            status=status,
            rpc_code=rpc_code if isinstance(rpc_code, int) else None,
            retry_after_seconds=_int_or_none(data.get("retry_after_seconds")) or retry_after,
        ) from None

    def _rpc(self, method: str, params: Optional[Dict[str, Any]] = None):
        message: Dict[str, Any] = {"jsonrpc": "2.0", "id": next(self._ids), "method": method}
        if params is not None:
            message["params"] = params
        payload, headers = self._post(message)
        if payload is None:
            raise TransportError(
                "The server sent no answer to a request.", code="INVALID_RESPONSE"
            )
        if isinstance(payload.get("error"), dict):
            self._raise_rpc_error(
                payload["error"], retry_after=_int_or_none(headers.get("Retry-After"))
            )
        result = payload.get("result")
        if not isinstance(result, dict):
            raise TransportError(
                "The server answer has no result object.", code="INVALID_RESPONSE"
            )
        return result, headers

    # ------------------------------------------------------------------
    # Protocol methods
    # ------------------------------------------------------------------

    def initialize(self, protocol_version: str = PROTOCOL_VERSIONS[0]) -> Dict[str, Any]:
        """Optional handshake. Returns protocolVersion, serverInfo and instructions."""
        result, _ = self._rpc(
            "initialize",
            {
                "protocolVersion": protocol_version,
                "capabilities": {},
                "clientInfo": {"name": "obo-travel-python", "version": __version__},
            },
        )
        return result

    def ping(self) -> Dict[str, Any]:
        result, _ = self._rpc("ping")
        return result

    def list_tools(self) -> List[Dict[str, Any]]:
        """The server's tool list (name, description, inputSchema, ...)."""
        result, _ = self._rpc("tools/list")
        tools = result.get("tools")
        return [t for t in tools if isinstance(t, dict)] if isinstance(tools, list) else []

    def call_tool(self, name: str, arguments: Optional[Dict[str, Any]] = None) -> ToolResult:
        """Call any tool by name. Raises a ToolError subclass when ``isError`` is true."""
        result, headers = self._rpc(
            "tools/call", {"name": name, "arguments": _clean(dict(arguments or {}))}
        )
        parsed = ToolResult.parse(name, result)
        if result.get("isError") is True:
            raise tool_error_from_payload(
                parsed.structured.get("error"),
                correlation_id=parsed.correlation_id,
                retry_after_header=headers.get("Retry-After"),
            )
        return parsed

    # ------------------------------------------------------------------
    # Catalogue tools (no live price search)
    # ------------------------------------------------------------------

    def search_destinations(
        self,
        query: Optional[str] = None,
        country: Optional[str] = None,
        latitude: Optional[float] = None,
        longitude: Optional[float] = None,
        limit: Optional[int] = None,
    ) -> DestinationSearch:
        args = {
            "query": query,
            "country": country,
            "latitude": latitude,
            "longitude": longitude,
            "limit": limit,
        }
        return DestinationSearch.parse(self.call_tool("search_destinations", args).structured)

    def get_hotel_details(self, hotel_id: str) -> HotelDetails:
        return HotelDetails.parse(
            self.call_tool("get_hotel_details", {"hotel_id": hotel_id}).structured
        )

    def get_trip_ideas(self, theme: Optional[str] = None) -> TripIdeas:
        return TripIdeas.parse(self.call_tool("get_trip_ideas", {"theme": theme}).structured)

    def list_brand_hotels(
        self,
        brand: str,
        country: Optional[str] = None,
        region: Optional[str] = None,
        currency: Optional[str] = None,
    ) -> BrandHotels:
        args = {"brand": brand, "country": country, "region": region, "currency": currency}
        return BrandHotels.parse(self.call_tool("list_brand_hotels", args).structured)

    def find_cheapest_weekends(
        self,
        destination: Optional[str] = None,
        destination_id: Optional[str] = None,
        weeks: Optional[int] = None,
        currency: Optional[str] = None,
    ) -> Weekends:
        args = {
            "destination": destination,
            "destination_id": destination_id,
            "weeks": weeks,
            "currency": currency,
        }
        return Weekends.parse(self.call_tool("find_cheapest_weekends", args).structured)

    def get_booking_link(
        self,
        offer_id: Optional[str] = None,
        hotel_id: Optional[str] = None,
        destination: Optional[str] = None,
        destination_id: Optional[str] = None,
        check_in: Optional[str] = None,
        check_out: Optional[str] = None,
        adults: Optional[int] = None,
        children: Optional[int] = None,
        children_ages: Optional[Sequence[int]] = None,
        rooms: Rooms = None,
        currency: Optional[str] = None,
        source_context: Optional[str] = _UNSET,
        hotel_token: Optional[str] = None,
    ) -> BookingLink:
        """A link to book on the website. Pass the URL on exactly as received.

        ``source_context`` defaults to the client's value; pass None to send none.
        """
        if source_context is _UNSET:
            source_context = self.source_context
        args = {
            "offer_id": offer_id,
            "hotel_id": hotel_id,
            "hotel_token": hotel_token,
            "destination": destination,
            "destination_id": destination_id,
            "check_in": check_in,
            "check_out": check_out,
            "currency": currency,
            "source_context": source_context,
        }
        args.update(_occupancy(adults, children, children_ages, rooms))
        return BookingLink.parse(self.call_tool("get_booking_link", args).structured)

    # ------------------------------------------------------------------
    # Live tools (each call runs a live price search and is rate limited)
    # ------------------------------------------------------------------

    def search_hotels(
        self,
        check_in: str,
        check_out: str,
        destination: Optional[str] = None,
        destination_id: Optional[str] = None,
        latitude: Optional[float] = None,
        longitude: Optional[float] = None,
        max_distance_km: Optional[float] = None,
        min_stars: Optional[int] = None,
        star_ratings: Optional[Sequence[int]] = None,
        max_total_price: Optional[float] = None,
        min_total_price: Optional[float] = None,
        guest_rating_min: Optional[float] = None,
        meal_plan: Optional[str] = None,
        refundable_only: Optional[bool] = None,
        hotel_name: Optional[str] = None,
        brand: Optional[str] = None,
        neighborhood: Optional[str] = None,
        amenities: Optional[Sequence[str]] = None,
        currency: Optional[str] = None,
        country: Optional[str] = None,
        sort: Optional[str] = None,
        limit: Optional[int] = None,
        offset: Optional[int] = None,
        adults: Optional[int] = None,
        children: Optional[int] = None,
        children_ages: Optional[Sequence[int]] = None,
        rooms: Rooms = None,
    ) -> HotelSearch:
        """Live price search. One page per call: use ``next_offset`` yourself."""
        args = {
            "check_in": check_in,
            "check_out": check_out,
            "destination": destination,
            "destination_id": destination_id,
            "latitude": latitude,
            "longitude": longitude,
            "max_distance_km": max_distance_km,
            "min_stars": min_stars,
            "star_ratings": list(star_ratings) if star_ratings is not None else None,
            "max_total_price": max_total_price,
            "min_total_price": min_total_price,
            "guest_rating_min": guest_rating_min,
            "meal_plan": meal_plan,
            "refundable_only": refundable_only,
            "hotel_name": hotel_name,
            "brand": brand,
            "neighborhood": neighborhood,
            "amenities": list(amenities) if amenities is not None else None,
            "currency": currency,
            "country": country,
            "sort": sort,
            "limit": limit,
            "offset": offset,
        }
        args.update(_occupancy(adults, children, children_ages, rooms))
        return HotelSearch.parse(self.call_tool("search_hotels", args).structured)

    def get_hotel_offers(
        self,
        hotel_id: str,
        check_in: str,
        check_out: str,
        adults: Optional[int] = None,
        children: Optional[int] = None,
        children_ages: Optional[Sequence[int]] = None,
        rooms: Rooms = None,
        currency: Optional[str] = None,
        refundable_only: Optional[bool] = None,
        meal_plan: Optional[str] = None,
    ) -> HotelOffers:
        """Live room offers for one hotel. Offer ids expire after about 30 minutes."""
        args = {
            "hotel_id": hotel_id,
            "check_in": check_in,
            "check_out": check_out,
            "currency": currency,
            "refundable_only": refundable_only,
            "meal_plan": meal_plan,
        }
        args.update(_occupancy(adults, children, children_ages, rooms))
        return HotelOffers.parse(self.call_tool("get_hotel_offers", args).structured)

    def get_offer_policies(self, offer_id: str, currency: Optional[str] = None) -> OfferPolicies:
        """Live check of one offer: confirmed price, cancellation and payment terms."""
        args = {"offer_id": offer_id, "currency": currency}
        return OfferPolicies.parse(self.call_tool("get_offer_policies", args).structured)

    def get_price_calendar(
        self,
        hotel_id: str,
        start_date: str,
        end_date: Optional[str] = None,
        adults: Optional[int] = None,
        currency: Optional[str] = None,
    ) -> PriceCalendar:
        """Live nightly prices for one hotel across a date range."""
        args = {
            "hotel_id": hotel_id,
            "start_date": start_date,
            "end_date": end_date,
            "adults": adults,
            "currency": currency,
        }
        return PriceCalendar.parse(self.call_tool("get_price_calendar", args).structured)

    def find_deals(
        self,
        destination: str,
        nights: Optional[int] = None,
        adults: Optional[int] = None,
        children: Optional[int] = None,
        children_ages: Optional[Sequence[int]] = None,
        rooms: Rooms = None,
        currency: Optional[str] = None,
    ) -> Deals:
        """Live price search, rate limited."""
        args = {"destination": destination, "nights": nights, "currency": currency}
        args.update(_occupancy(adults, children, children_ages, rooms))
        return Deals.parse(self.call_tool("find_deals", args).structured)

    def plan_trips(
        self,
        budget: float,
        currency: Optional[str] = None,
        travellers: Optional[int] = None,
        children: Optional[int] = None,
        child_ages: Optional[Sequence[int]] = None,
        rooms: Optional[int] = None,
        nights: Optional[int] = None,
        when: Optional[str] = None,
        min_stars: Optional[int] = None,
        flex_nights: Optional[bool] = None,
        board: Optional[str] = None,
        refundable_only: Optional[bool] = None,
        vibes: Optional[Sequence[str]] = None,
        destinations: Optional[Sequence[str]] = None,
        free_text: Optional[str] = None,
        near_lat: Optional[float] = None,
        near_lng: Optional[float] = None,
        radius_km: Optional[int] = None,
        near_label: Optional[str] = None,
    ) -> TripPlan:
        """Live price search, rate limited."""
        args = {
            "budget": budget,
            "currency": currency,
            "travellers": travellers,
            "children": children,
            "child_ages": list(child_ages) if child_ages is not None else None,
            "rooms": rooms,
            "nights": nights,
            "when": when,
            "min_stars": min_stars,
            "flex_nights": flex_nights,
            "board": board,
            "refundable_only": refundable_only,
            "vibes": list(vibes) if vibes is not None else None,
            "destinations": list(destinations) if destinations is not None else None,
            "free_text": free_text,
            "near_lat": near_lat,
            "near_lng": near_lng,
            "radius_km": radius_km,
            "near_label": near_label,
        }
        return TripPlan.parse(self.call_tool("plan_trips", args).structured)

    def compare_hotels(
        self,
        hotel_ids: Sequence[str],
        check_in: str,
        check_out: str,
        adults: Optional[int] = None,
        children: Optional[int] = None,
        children_ages: Optional[Sequence[int]] = None,
        rooms: Rooms = None,
        currency: Optional[str] = None,
        refundable_only: Optional[bool] = None,
        meal_plan: Optional[str] = None,
        latitude: Optional[float] = None,
        longitude: Optional[float] = None,
        point_label: Optional[str] = None,
    ) -> HotelComparison:
        """Live comparison of 2 to 4 hotels for the same stay."""
        args = {
            "hotel_ids": list(hotel_ids),
            "check_in": check_in,
            "check_out": check_out,
            "currency": currency,
            "refundable_only": refundable_only,
            "meal_plan": meal_plan,
            "latitude": latitude,
            "longitude": longitude,
            "point_label": point_label,
        }
        args.update(_occupancy(adults, children, children_ages, rooms))
        return HotelComparison.parse(self.call_tool("compare_hotels", args).structured)

    def search_flexible_dates(
        self,
        earliest_check_in: str,
        latest_check_out: str,
        hotel_id: Optional[str] = None,
        destination: Optional[str] = None,
        destination_id: Optional[str] = None,
        nights: Optional[int] = None,
        adults: Optional[int] = None,
        children: Optional[int] = None,
        children_ages: Optional[Sequence[int]] = None,
        rooms: Rooms = None,
        currency: Optional[str] = None,
        max_total_price: Optional[float] = None,
        weekends_only: Optional[bool] = None,
        min_stars: Optional[int] = None,
        guest_rating_min: Optional[float] = None,
        hotel_token: Optional[str] = None,
    ) -> FlexibleDates:
        """Live price search, rate limited. The server picks the windows."""
        args = {
            "earliest_check_in": earliest_check_in,
            "latest_check_out": latest_check_out,
            "hotel_id": hotel_id,
            "hotel_token": hotel_token,
            "destination": destination,
            "destination_id": destination_id,
            "nights": nights,
            "currency": currency,
            "max_total_price": max_total_price,
            "weekends_only": weekends_only,
            "min_stars": min_stars,
            "guest_rating_min": guest_rating_min,
        }
        args.update(_occupancy(adults, children, children_ages, rooms))
        return FlexibleDates.parse(self.call_tool("search_flexible_dates", args).structured)

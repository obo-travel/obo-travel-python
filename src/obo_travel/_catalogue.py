"""A static copy of the server's tool definitions, bundled for offline use.

Written by hand from the public tool reference. The server's own
``tools/list`` answer is the source of truth; ask for it with
``tool_definitions(client=...)`` when you want the live list.
"""

from typing import Any, Dict, List, Sequence

_DATE = {"type": "string", "format": "date", "description": "YYYY-MM-DD"}
_CURRENCY = {
    "type": "string",
    "description": "ISO 4217 currency code, default USD.",
    "minLength": 3,
    "maxLength": 3,
}
_HOTEL_ID = {"type": "string", "description": "Opaque hotel id from an earlier result."}
_DESTINATION = {"type": "string", "description": "A place name, for example a city."}
_DESTINATION_ID = {
    "type": "string",
    "description": "A destination_id from search_destinations.",
}

_OCCUPANCY: Dict[str, Any] = {
    "adults": {"type": "integer", "minimum": 1, "maximum": 8, "description": "Adults per room."},
    "children": {"type": "integer", "minimum": 0, "maximum": 4, "description": "Children per room."},
    "children_ages": {
        "type": "array",
        "items": {"type": "integer", "minimum": 0, "maximum": 17},
        "description": "Age of each child.",
    },
    "rooms": {
        "description": "Number of rooms, or one entry per room.",
        "oneOf": [
            {"type": "integer", "minimum": 1},
            {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "adults": {"type": "integer", "minimum": 1, "maximum": 8},
                        "children": {
                            "type": "array",
                            "items": {"type": "integer", "minimum": 0, "maximum": 17},
                        },
                    },
                    "required": ["adults"],
                },
            },
        ],
    },
}


def _schema(properties: Dict[str, Any], required: Sequence[str] = ()) -> Dict[str, Any]:
    schema: Dict[str, Any] = {"type": "object", "properties": properties}
    if required:
        schema["required"] = list(required)
    return schema


TOOLS: List[Dict[str, Any]] = [
    {
        "name": "search_destinations",
        "description": (
            "Resolve a place name or coordinates to destination candidates with a "
            "destination_id and a search link. No live prices."
        ),
        "input_schema": _schema(
            {
                "query": {"type": "string", "minLength": 2, "maxLength": 80},
                "country": {"type": "string", "description": "ISO 3166 alpha-2 country code."},
                "latitude": {"type": "number"},
                "longitude": {"type": "number"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 12, "default": 8},
            }
        ),
    },
    {
        "name": "search_hotels",
        "description": (
            "Live price search for hotels in a destination or near a point for given "
            "dates and occupancy. Returns hotels with prices and booking links. Rate limited."
        ),
        "input_schema": _schema(
            dict(
                {
                    "check_in": _DATE,
                    "check_out": _DATE,
                    "destination": _DESTINATION,
                    "destination_id": _DESTINATION_ID,
                    "latitude": {"type": "number"},
                    "longitude": {"type": "number"},
                    "max_distance_km": {"type": "number"},
                    "min_stars": {"type": "integer", "minimum": 0, "maximum": 5},
                    "star_ratings": {"type": "array", "items": {"type": "integer"}},
                    "max_total_price": {"type": "number"},
                    "min_total_price": {"type": "number"},
                    "guest_rating_min": {"type": "number"},
                    "meal_plan": {"type": "string"},
                    "refundable_only": {"type": "boolean"},
                    "hotel_name": {"type": "string"},
                    "brand": {"type": "string"},
                    "neighborhood": {"type": "string"},
                    "amenities": {"type": "array", "items": {"type": "string"}},
                    "currency": _CURRENCY,
                    "country": {"type": "string"},
                    "sort": {"type": "string"},
                    "limit": {"type": "integer", "minimum": 1, "maximum": 30, "default": 15},
                    "offset": {"type": "integer", "minimum": 0},
                },
                **_OCCUPANCY
            ),
            ["check_in", "check_out"],
        ),
    },
    {
        "name": "get_hotel_details",
        "description": (
            "Static details of one hotel: name, stars, guest rating, address, "
            "coordinates, facilities and room types. No live prices."
        ),
        "input_schema": _schema({"hotel_id": _HOTEL_ID}, ["hotel_id"]),
    },
    {
        "name": "get_hotel_offers",
        "description": (
            "Live room offers for one hotel and stay, with price, board, cancellation "
            "and a booking link per offer. Offer ids expire after about 30 minutes. Rate limited."
        ),
        "input_schema": _schema(
            dict(
                {
                    "hotel_id": _HOTEL_ID,
                    "check_in": _DATE,
                    "check_out": _DATE,
                    "currency": _CURRENCY,
                    "refundable_only": {"type": "boolean"},
                    "meal_plan": {"type": "string"},
                },
                **_OCCUPANCY
            ),
            ["hotel_id", "check_in", "check_out"],
        ),
    },
    {
        "name": "get_offer_policies",
        "description": (
            "Live check of one offer: confirmed price, whether it changed since the "
            "search, cancellation penalties and payment terms. Rate limited."
        ),
        "input_schema": _schema(
            {
                "offer_id": {"type": "string", "pattern": "^[0-9a-f]{24}$"},
                "currency": _CURRENCY,
            },
            ["offer_id"],
        ),
    },
    {
        "name": "get_price_calendar",
        "description": (
            "Live nightly prices for one hotel across a date range. Counts once per "
            "calendar month touched. Rate limited."
        ),
        "input_schema": _schema(
            {
                "hotel_id": _HOTEL_ID,
                "start_date": _DATE,
                "end_date": _DATE,
                "adults": {"type": "integer", "minimum": 1, "maximum": 8},
                "currency": _CURRENCY,
            },
            ["hotel_id", "start_date"],
        ),
    },
    {
        "name": "find_deals",
        "description": (
            "Live scan of upcoming short stays in a destination for the lowest prices. "
            "Counts as 3 live calls. Rate limited."
        ),
        "input_schema": _schema(
            dict(
                {
                    "destination": _DESTINATION,
                    "nights": {"type": "integer", "minimum": 1, "maximum": 7, "default": 2},
                    "currency": _CURRENCY,
                },
                **_OCCUPANCY
            ),
            ["destination"],
        ),
    },
    {
        "name": "plan_trips",
        "description": (
            "Live trip planner: hotel stays that fit a total budget, with reasons and "
            "booking links. Counts as 3 live calls. Rate limited."
        ),
        "input_schema": _schema(
            {
                "budget": {"type": "number", "minimum": 50, "maximum": 100000},
                "currency": _CURRENCY,
                "travellers": {"type": "integer", "minimum": 1, "maximum": 30},
                "children": {"type": "integer", "minimum": 0},
                "child_ages": {"type": "array", "items": {"type": "integer", "minimum": 0, "maximum": 17}},
                "rooms": {"type": "integer", "minimum": 1},
                "nights": {"type": "integer", "minimum": 1, "maximum": 30},
                "when": {"type": "string", "description": "When to travel."},
                "min_stars": {"type": "integer", "enum": [0, 3, 4, 5]},
                "flex_nights": {"type": "boolean"},
                "board": {"type": "string"},
                "refundable_only": {"type": "boolean"},
                "vibes": {"type": "array", "items": {"type": "string"}},
                "destinations": {"type": "array", "items": {"type": "string"}},
                "free_text": {"type": "string"},
            },
            ["budget"],
        ),
    },
    {
        "name": "get_trip_ideas",
        "description": (
            "Destination ideas for a theme, each with a reason and a search link. "
            "No live prices."
        ),
        "input_schema": _schema({"theme": {"type": "string"}}),
    },
    {
        "name": "list_brand_hotels",
        "description": (
            "Hotels of one brand, grouped by country and region, with from prices and "
            "links. No live price search."
        ),
        "input_schema": _schema(
            {
                "brand": {"type": "string"},
                "country": {"type": "string"},
                "region": {"type": "string"},
                "currency": _CURRENCY,
            },
            ["brand"],
        ),
    },
    {
        "name": "compare_hotels",
        "description": (
            "Live side by side prices for 2 to 4 hotels and the same stay, with the "
            "cheapest refundable option of each. Rate limited."
        ),
        "input_schema": _schema(
            dict(
                {
                    "hotel_ids": {
                        "type": "array",
                        "items": {"type": "string"},
                        "minItems": 2,
                        "maxItems": 4,
                    },
                    "check_in": _DATE,
                    "check_out": _DATE,
                    "currency": _CURRENCY,
                    "refundable_only": {"type": "boolean"},
                    "meal_plan": {"type": "string"},
                    "latitude": {"type": "number"},
                    "longitude": {"type": "number"},
                    "point_label": {"type": "string"},
                },
                **_OCCUPANCY
            ),
            ["hotel_ids", "check_in", "check_out"],
        ),
    },
    {
        "name": "search_flexible_dates",
        "description": (
            "Live search for the lowest priced dates of a stay inside a window, for one "
            "hotel or a destination. Counts as 3 live calls. Rate limited."
        ),
        "input_schema": _schema(
            dict(
                {
                    "earliest_check_in": _DATE,
                    "latest_check_out": _DATE,
                    "hotel_id": _HOTEL_ID,
                    "destination": _DESTINATION,
                    "destination_id": _DESTINATION_ID,
                    "nights": {"type": "integer", "minimum": 1, "maximum": 14},
                    "currency": _CURRENCY,
                    "max_total_price": {"type": "number"},
                    "weekends_only": {"type": "boolean"},
                    "min_stars": {"type": "integer", "minimum": 0, "maximum": 5},
                    "guest_rating_min": {"type": "number"},
                },
                **_OCCUPANCY
            ),
            ["earliest_check_in", "latest_check_out"],
        ),
    },
    {
        "name": "find_cheapest_weekends",
        "description": (
            "The lowest priced upcoming weekends for a destination, from prices the "
            "site already tracks. No live price search."
        ),
        "input_schema": _schema(
            {
                "destination": _DESTINATION,
                "destination_id": _DESTINATION_ID,
                "weeks": {"type": "integer", "minimum": 1, "maximum": 26},
                "currency": _CURRENCY,
            }
        ),
    },
    {
        "name": "get_booking_link",
        "description": (
            "A signed link to book on the website for an offer, a hotel or a "
            "destination and stay. Pass the link on unchanged. No live price search."
        ),
        "input_schema": _schema(
            dict(
                {
                    "offer_id": {"type": "string", "pattern": "^[0-9a-f]{24}$"},
                    "hotel_id": _HOTEL_ID,
                    "destination": _DESTINATION,
                    "destination_id": _DESTINATION_ID,
                    "check_in": _DATE,
                    "check_out": _DATE,
                    "currency": _CURRENCY,
                    "source_context": {
                        "type": "string",
                        "maxLength": 40,
                        "pattern": "^[a-z0-9_.-]*$",
                    },
                },
                **_OCCUPANCY
            ),
        ),
    },
]

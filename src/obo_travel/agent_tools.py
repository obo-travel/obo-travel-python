"""Helpers for people who give these tools to a language model.

``tool_definitions()`` returns plain function definitions, ``to_openai_tools``
and ``to_anthropic_tools`` reshape them for the two common request formats
(no SDK is imported), and ``dispatch()`` runs one tool call and always returns
a JSON string, turning errors into a JSON object so the agent loop can go on.
"""

import copy
import json
from typing import Any, Dict, List, Optional, Union

from ._catalogue import TOOLS as _STATIC_TOOLS
from .errors import OboTravelError

__all__ = [
    "LIVE_TOOLS",
    "CATALOGUE_TOOLS",
    "ALL_TOOLS",
    "tool_definitions",
    "to_openai_tools",
    "to_anthropic_tools",
    "dispatch",
]

#: Tools that run a live price search and count against the live limits.
LIVE_TOOLS = frozenset(
    {
        "search_hotels",
        "get_hotel_offers",
        "get_offer_policies",
        "get_price_calendar",
        "find_deals",
        "plan_trips",
        "compare_hotels",
        "search_flexible_dates",
    }
)

#: Tools that answer from the catalogue without a live price search.
CATALOGUE_TOOLS = frozenset(
    {
        "search_destinations",
        "get_hotel_details",
        "get_trip_ideas",
        "list_brand_hotels",
        "find_cheapest_weekends",
        "get_booking_link",
    }
)

ALL_TOOLS = LIVE_TOOLS | CATALOGUE_TOOLS


def tool_definitions(client: Any = None, live: bool = False) -> List[Dict[str, Any]]:
    """Return tools as ``[{"name", "description", "input_schema"}]``.

    Without a client the bundled static copy is used. With a client the list
    comes from the server's ``tools/list``. ``live=False`` keeps only the six
    catalogue tools; ``live=True`` returns all of them.
    """
    if client is None:
        source = copy.deepcopy(_STATIC_TOOLS)
    else:
        source = []
        for tool in client.list_tools():
            source.append(
                {
                    "name": tool.get("name"),
                    "description": tool.get("description") or "",
                    "input_schema": copy.deepcopy(
                        tool.get("inputSchema")
                        or tool.get("input_schema")
                        or {"type": "object", "properties": {}}
                    ),
                }
            )
    out = []
    for tool in source:
        name = tool.get("name")
        if not isinstance(name, str):
            continue
        if not live and name not in CATALOGUE_TOOLS:
            continue
        out.append(tool)
    return out


def to_openai_tools(defs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Reshape definitions into the ``{"type": "function", "function": ...}`` form."""
    return [
        {
            "type": "function",
            "function": {
                "name": d["name"],
                "description": d.get("description", ""),
                "parameters": d.get("input_schema") or {"type": "object", "properties": {}},
            },
        }
        for d in defs
    ]


def to_anthropic_tools(defs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Reshape definitions into the ``{"name", "description", "input_schema"}`` form."""
    return [
        {
            "name": d["name"],
            "description": d.get("description", ""),
            "input_schema": d.get("input_schema") or {"type": "object", "properties": {}},
        }
        for d in defs
    ]


def _error_json(
    code: str,
    message: str,
    retryable: bool = False,
    retry_after_seconds: Optional[int] = None,
) -> str:
    return json.dumps(
        {
            "error": {
                "code": code,
                "message": message,
                "retryable": retryable,
                "retry_after_seconds": retry_after_seconds,
            }
        }
    )


def dispatch(client: Any, name: str, arguments: Union[Dict[str, Any], str, None]) -> str:
    """Run one tool call for a model and return a JSON string.

    Errors never raise: they come back as
    ``{"error": {"code", "message", "retryable", "retry_after_seconds"}}``.
    Nothing is retried here; the model or your loop decides what to do next.
    """
    if name not in ALL_TOOLS:
        return _error_json("UNKNOWN_TOOL", "There is no tool named {!r}.".format(name))
    if isinstance(arguments, str):
        try:
            arguments = json.loads(arguments) if arguments.strip() else {}
        except ValueError:
            return _error_json("INVALID_INPUT", "The tool arguments are not valid JSON.")
    if arguments is None:
        arguments = {}
    if not isinstance(arguments, dict):
        return _error_json("INVALID_INPUT", "The tool arguments must be a JSON object.")
    if name == "get_booking_link" and "source_context" not in arguments:
        # Same default as the typed method; an explicit null from the model sends none.
        default = getattr(client, "source_context", None)
        if default is not None:
            arguments = dict(arguments, source_context=default)
    try:
        result = client.call_tool(name, arguments)
    except OboTravelError as exc:
        return _error_json(exc.code, exc.message, exc.retryable, exc.retry_after_seconds)
    return json.dumps(result.structured)

"""Command line for the OBO Travel client: ``python -m obo_travel``.

An optional personal key is read from the environment variable
``OBO_TRAVEL_API_KEY``. It is sent in a header and never printed.
"""

import argparse
import json
import os
import sys
from typing import Any, List, Optional

from ._version import __version__
from .agent_tools import CATALOGUE_TOOLS, LIVE_TOOLS, tool_definitions
from .client import DEFAULT_BASE_URL, OboTravelClient
from .errors import OboTravelError
from .models import price_text

LIVE_HELP = "live price search, rate limited"


def _common(parser: argparse.ArgumentParser, suppress: bool) -> None:
    default_url: Any = argparse.SUPPRESS if suppress else DEFAULT_BASE_URL
    default_json: Any = argparse.SUPPRESS if suppress else False
    parser.add_argument(
        "--base-url", default=default_url, help="MCP endpoint (default: %(default)s)" if not suppress else "MCP endpoint"
    )
    parser.add_argument(
        "--json", action="store_true", default=default_json, help="print the raw structured result"
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m obo_travel",
        description="Command line for the 14 public search tools of the OBO Travel MCP server. Booking happens on the website.",
    )
    parser.add_argument("--version", action="version", version="obo-travel " + __version__)
    _common(parser, suppress=False)
    common = argparse.ArgumentParser(add_help=False)
    _common(common, suppress=True)

    sub = parser.add_subparsers(dest="command", metavar="COMMAND")
    sub.required = True

    p = sub.add_parser("destinations", parents=[common], help="find destinations by name")
    p.add_argument("query")
    p.add_argument("--country")
    p.add_argument("--limit", type=int)

    p = sub.add_parser("weekends", parents=[common], help="lowest priced upcoming weekends")
    p.add_argument("destination")
    p.add_argument("--weeks", type=int)
    p.add_argument("--currency")

    p = sub.add_parser("ideas", parents=[common], help="destination ideas for a theme")
    p.add_argument("--theme")

    p = sub.add_parser("details", parents=[common], help="static details of a hotel")
    p.add_argument("hotel_id")

    p = sub.add_parser("link", parents=[common], help="a link to book on the website")
    p.add_argument("--offer-id")
    p.add_argument("--hotel-id")
    p.add_argument("--destination")
    p.add_argument("--check-in")
    p.add_argument("--check-out")
    p.add_argument("--adults", type=int)
    p.add_argument("--currency")

    sub.add_parser("tools", parents=[common], help="list the tools the server offers")

    p = sub.add_parser(
        "search", parents=[common], help="hotels with prices (" + LIVE_HELP + ")",
        description="Search hotels with prices: " + LIVE_HELP + ".",
    )
    p.add_argument("destination")
    p.add_argument("--check-in", required=True)
    p.add_argument("--check-out", required=True)
    p.add_argument("--adults", type=int)
    p.add_argument("--rooms", type=int)
    p.add_argument("--currency")
    p.add_argument("--min-stars", type=int)
    p.add_argument("--refundable-only", action="store_true", default=None)
    p.add_argument("--sort")
    p.add_argument("--limit", type=int)

    p = sub.add_parser(
        "offers", parents=[common], help="room offers for one hotel (" + LIVE_HELP + ")",
        description="Room offers for one hotel: " + LIVE_HELP + ".",
    )
    p.add_argument("hotel_id")
    p.add_argument("--check-in", required=True)
    p.add_argument("--check-out", required=True)
    p.add_argument("--adults", type=int)
    p.add_argument("--currency")
    return parser


def _print_json(data: Any) -> None:
    print(json.dumps(data, indent=2, ensure_ascii=False))


def _run(args: argparse.Namespace, client: OboTravelClient) -> None:
    cmd = args.command
    if cmd == "destinations":
        res = client.search_destinations(query=args.query, country=args.country, limit=args.limit)
        if args.json:
            return _print_json(res.raw)
        for c in res.candidates:
            print("{}  {} ({}, {})".format(c.destination_id, c.name, c.type or "", c.country_code or ""))
            if c.search_url:
                print("    " + c.search_url)
        if not res.candidates:
            print("No destinations found.")
    elif cmd == "weekends":
        res = client.find_cheapest_weekends(
            destination=args.destination, weeks=args.weeks, currency=args.currency
        )
        if args.json:
            return _print_json(res.raw)
        for w in res.weekends:
            print("{} to {}  {}  {}".format(w.check_in, w.check_out, price_text(w.price), w.label or ""))
            if w.search_url:
                print("    " + w.search_url)
        if not res.weekends:
            print("No weekends found.")
    elif cmd == "ideas":
        res = client.get_trip_ideas(theme=args.theme)
        if args.json:
            return _print_json(res.raw)
        for i in res.ideas:
            print("{}: {}".format(i.city, i.why or ""))
            if i.search_url:
                print("    " + i.search_url)
    elif cmd == "details":
        res = client.get_hotel_details(args.hotel_id)
        if args.json:
            return _print_json(res.raw)
        print("{} ({} stars)".format(res.name, res.stars))
        if res.address:
            print(res.address if isinstance(res.address, str) else json.dumps(res.address))
        if res.hotel_url:
            print(res.hotel_url)
    elif cmd == "link":
        res = client.get_booking_link(
            offer_id=args.offer_id,
            hotel_id=args.hotel_id,
            destination=args.destination,
            check_in=args.check_in,
            check_out=args.check_out,
            adults=args.adults,
            currency=args.currency,
        )
        if args.json:
            return _print_json(res.raw)
        print(res.url or "")
        if res.expires_at:
            print("expires at " + str(res.expires_at))
    elif cmd == "tools":
        defs = tool_definitions(client=client, live=True)
        if args.json:
            return _print_json(defs)
        for d in defs:
            if d["name"] in LIVE_TOOLS:
                tag = "live"
            elif d["name"] in CATALOGUE_TOOLS:
                tag = "catalogue"
            else:
                tag = "other"
            print("{:<24} {}".format(d["name"], tag))
    elif cmd == "search":
        res = client.search_hotels(
            check_in=args.check_in,
            check_out=args.check_out,
            destination=args.destination,
            adults=args.adults,
            rooms=args.rooms,
            currency=args.currency,
            min_stars=args.min_stars,
            refundable_only=args.refundable_only,
            sort=args.sort,
            limit=args.limit,
        )
        if args.json:
            return _print_json(res.raw)
        for h in res.results:
            print("{}  {} ({} stars)  {}".format(h.hotel_id, h.name, h.stars, price_text(h.price)))
            if h.booking_url:
                print("    " + h.booking_url)
        if not res.results:
            print("No hotels found.")
    elif cmd == "offers":
        res = client.get_hotel_offers(
            args.hotel_id,
            check_in=args.check_in,
            check_out=args.check_out,
            adults=args.adults,
            currency=args.currency,
        )
        if args.json:
            return _print_json(res.raw)
        for o in res.offers:
            room = o.room_name or o.room
            if isinstance(room, dict):  # older answers sent the room as an object
                room = room.get("name")
            print("{}  {}  {}  {}".format(o.offer_id, room, o.board or "", price_text(o.price)))
            if o.booking_url:
                print("    " + o.booking_url)
        if not res.offers:
            print("No offers found.")


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        client = OboTravelClient(
            base_url=args.base_url,
            api_key=os.environ.get("OBO_TRAVEL_API_KEY") or None,
        )
    except ValueError as exc:
        parser.error(str(exc))
        return 2
    try:
        _run(args, client)
    except OboTravelError as exc:
        line = "error: {}".format(exc)
        if exc.retry_after_seconds is not None:
            line += " (retry after {} seconds)".format(exc.retry_after_seconds)
        print(line, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())

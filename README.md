# obo-travel-python

A small Python client for the OBO Travel public MCP server, a read only hotel search service run by One Booking Online. It gives you typed methods for the 14 public search tools, ready made tool definitions for language model agents, and a command line, using only the standard library.

```bash
pip install git+https://github.com/obo-travel/obo-travel-python
```

> **Warning:** this package is not on PyPI. Install it only from the GitHub address shown above. A package named `obo-travel` on PyPI or any other registry is not ours.

```python
from obo_travel import OboTravelClient
from obo_travel.models import price_text

client = OboTravelClient()
place = client.search_destinations(query="Lisbon").candidates[0]
print(place.name, place.destination_id)

weekends = client.find_cheapest_weekends(destination_id=place.destination_id, weeks=8)
for w in weekends.weekends[:3]:
    print(w.check_in, "to", w.check_out, price_text(w.price))
    # totals are indicative, from tracked prices: confirm with search_hotels
```

Against the mock server in `tests/` it prints (real answers differ):

```text
Lisbon d_example_lisbon
2027-05-14 to 2027-05-16 180 USD
2027-05-21 to 2027-05-23 200 USD
```

Both calls above are catalogue tools: they answer from data the site already holds and do not run a live price search. Python 3.9 or newer, no dependencies. See [the server's page](https://onebookingonline.com/mcp) for an overview; the arguments of every tool are in `client.list_tools()` and in llms-full.txt.

## The client

```python
from obo_travel import OboTravelClient

client = OboTravelClient(
    api_key=None,            # optional personal key, sent as X-OBO-Key
    timeout=30.0,
    source_context="github-python",  # sent by get_booking_link, None to send nothing
)
```

- One method per tool, keyword arguments, `None` values left out of the request.
- Each method returns a small dataclass (`DestinationSearch`, `HotelSearch`, `HotelOffers`, `Weekends`, `BookingLink` and so on). Prices are `Price` objects with `total` and `nightly` as `Money(amount, currency)`. Every object keeps the full answer in `.raw`, and unknown fields are ignored, so new server fields never break your code.
- `client.call_tool(name, arguments)` is the generic path. It returns a `ToolResult` with `.structured` (the typed JSON object), `.text` and `.correlation_id`.
- `client.list_tools()`, `client.ping()` and `client.initialize()` are there too. You do not need to call `initialize()` first: the server is stateless.
- Occupancy: `adults` (1 to 8 per room), `children` (0 to 4 per room), `children_ages`, and `rooms` as a number or a list like `[{"adults": 2, "children": [7]}]`.
- Every result carries links to book on the website (`booking_url`, `hotel_url`, `search_url`, `planner_url`). Show or pass them on exactly as received.

## Agent tools

`obo_travel.agent_tools` is for people who hand these tools to a language model.

```python
import json
from obo_travel import OboTravelClient
from obo_travel.agent_tools import dispatch, to_anthropic_tools, to_openai_tools, tool_definitions

client = OboTravelClient()
defs = tool_definitions(live=False)    # the six catalogue tools; live=True for all 14
tools = to_anthropic_tools(defs)       # or to_openai_tools(defs); plain dicts, no SDK import

messages = [{"role": "user", "content": "When is the cheapest weekend in Lisbon?"}]
for _ in range(6):                     # a step budget for the model
    reply = my_model(messages, tools)  # your model call
    if reply.tool_call is None:
        print(reply.text)
        break
    result = dispatch(client, reply.tool_call.name, reply.tool_call.arguments)
    messages.append({"role": "tool", "content": result})  # always a JSON string
```

- `tool_definitions()` reads a static copy bundled with the package. Pass `client=` to fetch the server's own `tools/list` instead.
- `dispatch()` never raises for tool or transport errors. It returns `{"error": {"code", "message", "retryable", "retry_after_seconds"}}` as JSON so your loop can go on and the model can read what went wrong.
- `LIVE_TOOLS` and `CATALOGUE_TOOLS` are sets of tool names. Catalogue tools do not run a live price search.
- `examples/agent_loop.py` is a complete loop with a stub model you can run as is.
- The text the server offers to assistants is at [llms-full.txt](https://onebookingonline.com/llms-full.txt); you can add it to your system prompt.

## Command line

```bash
python -m obo_travel destinations Lisbon
python -m obo_travel weekends Lisbon --weeks 8 --currency EUR
python -m obo_travel ideas --theme beach
python -m obo_travel details h_example_001
python -m obo_travel link --hotel-id h_example_001 --check-in 2027-05-12 --check-out 2027-05-15
python -m obo_travel tools

# live price search, rate limited
python -m obo_travel search Lisbon --check-in 2027-05-12 --check-out 2027-05-15 --adults 2
python -m obo_travel offers h_example_001 --check-in 2027-05-12 --check-out 2027-05-15
```

Add `--json` to print the raw structured result and `--base-url` to point at another endpoint. An optional personal key is read from the `OBO_TRAVEL_API_KEY` environment variable; it is never printed.

## Tools

| Tool | What you get back | Live |
| --- | --- | --- |
| `search_destinations` | Places matching a name or a point, each with a `destination_id` and a search link | no |
| `get_hotel_details` | Name, stars, rating, address, facilities and room types of one hotel | no |
| `get_trip_ideas` | Destination ideas for a theme, with reasons and search links | no |
| `list_brand_hotels` | Hotels of one brand by country and region, with from prices | no |
| `find_cheapest_weekends` | The lowest priced upcoming weekends for a place; indicative totals from tracked prices, confirm with `search_hotels` | no |
| `get_booking_link` | A link to book an offer, a hotel or a stay on the website | no |
| `search_hotels` | Hotels with prices for your dates and guests, one page per call | yes |
| `get_hotel_offers` | Room offers of one hotel with price, board, cancellation and a link each | yes |
| `get_offer_policies` | The confirmed price and cancellation and payment terms of one offer | yes |
| `get_price_calendar` | Nightly prices of one hotel across a date range | yes |
| `compare_hotels` | Prices of 2 to 4 hotels side by side for the same stay | yes |
| `find_deals` | Low priced short stays coming up in a place | yes |
| `plan_trips` | Stays that fit a total budget, with reasons | yes |
| `search_flexible_dates` | The lowest priced dates for a stay inside a window | yes |

"Live" tools run a live price search and count against the live limits. Some tools count as more than one live call; the limits section of llms-full.txt has the details. Offer ids expire after about 30 minutes.

## Errors and limits

Tool errors raise a subclass of `ToolError` with `code`, `message`, `retryable`, `suggested_action`, `details` and `correlation_id`. HTTP, network and JSON-RPC failures raise `TransportError`. All of them derive from `OboTravelError` and carry `retry_after_seconds` when the server sent one.

| Situation | Exception | Retryable |
| --- | --- | --- |
| `INVALID_INPUT`, `INVALID_DATES`, `INVALID_OCCUPANCY`, `DESTINATION_AMBIGUOUS` | `InvalidInputError` | no |
| `UNSUPPORTED_CURRENCY` | `InvalidInputError` | as the server says |
| `DESTINATION_NOT_FOUND`, `HOTEL_NOT_FOUND` | `NotFoundError` | no |
| `RATE_LIMITED` | `RateLimitedError` | yes, after `retry_after_seconds` |
| `NO_AVAILABILITY`, `OFFER_EXPIRED`, `PRICE_CHANGED` | `NoAvailabilityError`, `OfferExpiredError`, `PriceChangedError` | yes |
| `OFFER_NOT_AVAILABLE`, `UPSTREAM_TIMEOUT`, `UPSTREAM_ERROR`, `TOOL_BUDGET_EXCEEDED`, `INTERNAL`, unknown codes | `ToolError` | as the server says |
| `INVALID_API_KEY` (HTTP 401, the key was not accepted) | `TransportError` | no |
| HTTP 503, network errors, bad JSON | `TransportError` | 503 and network: yes |

Limits per IP address: 30 requests a minute and 500 a day in all; live tools 10 a minute and 150 a day. Some tools count as more than one live call; the limits section of llms-full.txt has the details. A personal key, created on the website's developer page by a logged in user, makes the limits count per key instead. The client sends the key only over https (or to localhost for tests).

The client never retries and never sleeps. When you get a retryable error, deciding whether and when to call again is up to you.

## What this does not do

- This client has no booking, payment or account function. Booking happens on [One Booking Online](https://onebookingonline.com) through the links in each result.
- No retries, no background threads, no loops over dates or pages, no caching.

## Development

```bash
python -m unittest discover -s tests -v
```

The tests start a mock MCP server on 127.0.0.1 (`tests/mock_server.py`) that answers from invented fixtures in `tests/fixtures/`. They never reach the real server. `examples/live_search.py` makes one real live price search: run it by hand only.

## Licence

MIT. See `LICENSE`.

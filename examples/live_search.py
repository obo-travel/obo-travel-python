# Run this by hand only. It makes ONE live price search (search_hotels),
# which counts against the live limits (10 a minute, 150 a day per address).
# The tests never run it against the real server.
"""One live hotel search.

    python examples/live_search.py --destination Lisbon --check-in 2027-05-12 --check-out 2027-05-15
"""

import argparse
import os

from obo_travel import OboTravelClient, OboTravelError
from obo_travel.client import DEFAULT_BASE_URL
from obo_travel.models import price_text


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL)
    parser.add_argument("--destination", default="Lisbon")
    parser.add_argument("--check-in", required=True)
    parser.add_argument("--check-out", required=True)
    parser.add_argument("--adults", type=int, default=2)
    parser.add_argument("--currency", default="USD")
    args = parser.parse_args()

    client = OboTravelClient(
        base_url=args.base_url,
        api_key=os.environ.get("OBO_TRAVEL_API_KEY") or None,
    )
    try:
        result = client.search_hotels(
            check_in=args.check_in,
            check_out=args.check_out,
            destination=args.destination,
            adults=args.adults,
            currency=args.currency,
            limit=10,
        )
    except OboTravelError as exc:
        print("error: {}".format(exc))
        if exc.retry_after_seconds is not None:
            print("the server asks to wait {} seconds".format(exc.retry_after_seconds))
        return

    for hotel in result.results:
        print("{} ({} stars): {}".format(hotel.name, hotel.stars, price_text(hotel.price)))
        print("  book on the website: {}".format(hotel.booking_url))
    if result.partial:
        print("Some results may be missing (partial answer).")


if __name__ == "__main__":
    main()

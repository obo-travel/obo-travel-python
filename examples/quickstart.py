"""Quickstart: catalogue tools only, no live price search.

Resolves "Lisbon" to a destination, prints the lowest priced upcoming
weekends and the search link. Links are signed: pass them on unchanged.

    python examples/quickstart.py
"""

import argparse

from obo_travel import OboTravelClient
from obo_travel.client import DEFAULT_BASE_URL
from obo_travel.models import price_text


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL)
    args = parser.parse_args()

    client = OboTravelClient(base_url=args.base_url)

    found = client.search_destinations(query="Lisbon", limit=3)
    if not found.candidates:
        print("No destination found.")
        return
    place = found.candidates[0]
    print("Destination: {} ({})".format(place.name, place.destination_id))

    weekends = client.find_cheapest_weekends(destination_id=place.destination_id, weeks=8)
    for w in weekends.weekends:
        print("  {} to {}: {}".format(w.check_in, w.check_out, price_text(w.price)))

    print("Search link: {}".format(place.search_url))


if __name__ == "__main__":
    main()

import unittest

from support import MockTestCase, load_fixture

from obo_travel import OboTravelClient, __version__
from obo_travel.models import Money, Price

BOOKING_URL = load_fixture("search_hotels")["results"][0]["booking_url"]
OFFER_ID = "0123456789abcdef01234567"


class ToolMethodTests(MockTestCase):
    def assertToolCall(self, name, arguments):
        body = self.last_call()
        self.assertEqual(body["jsonrpc"], "2.0")
        self.assertEqual(body["method"], "tools/call")
        self.assertIsInstance(body["id"], int)
        self.assertEqual(body["params"], {"name": name, "arguments": arguments})
        self.assertEqual(len(self.server.requests), 1)

    def test_search_destinations(self):
        res = self.client.search_destinations(query="Lisbon", country="PT", limit=3)
        self.assertToolCall("search_destinations", {"query": "Lisbon", "country": "PT", "limit": 3})
        self.assertEqual(res.query, "Lisbon")
        self.assertEqual(res.count, 2)
        self.assertEqual(res.candidates[0].destination_id, "d_example_lisbon")
        self.assertEqual(res.candidates[0].country_code, "PT")
        self.assertEqual(res.candidates[0].raw["name"], "Lisbon")
        self.assertEqual(res.candidates[0].country, "Portugal")
        self.assertEqual(res.candidates[0].region, "Lisbon District")
        self.assertEqual(res.candidates[0].raw["aliases"], ["Lisboa"])
        hotel = res.candidates[1]
        self.assertEqual(hotel.type, "hotel")
        self.assertEqual(hotel.hotel_id, "h_example_001")
        self.assertEqual(hotel.stars, 4)
        self.assertIsNone(res.translated_query)
        self.assertFalse(res.incomplete)

    def test_search_hotels(self):
        res = self.client.search_hotels(
            check_in="2027-05-12",
            check_out="2027-05-15",
            destination="Lisbon",
            adults=2,
            rooms=1,
            min_stars=3,
            refundable_only=False,
            amenities=("wifi",),
        )
        self.assertToolCall(
            "search_hotels",
            {
                "check_in": "2027-05-12",
                "check_out": "2027-05-15",
                "destination": "Lisbon",
                "adults": 2,
                "rooms": 1,
                "min_stars": 3,
                "refundable_only": False,
                "amenities": ["wifi"],
            },
        )
        self.assertEqual(len(res.results), 2)
        first = res.results[0]
        self.assertEqual(first.hotel_id, "h_example_001")
        self.assertEqual(first.name, "Harbour View Hotel")
        self.assertIsInstance(first.price, Price)
        self.assertEqual(first.price.total, Money(300, "USD"))
        self.assertEqual(first.freshness.source, "live")
        self.assertEqual(first.booking_url, BOOKING_URL)
        self.assertEqual(first.city, "Lisbon")
        self.assertEqual(first.country, "Portugal")
        self.assertEqual(first.guest_rating, {"score": 8.5, "count": 100})
        self.assertEqual(first.distance_km, 1.2)
        self.assertEqual(first.recommendation["score"], 82)
        self.assertTrue(first.raw["refundable_available"])
        self.assertEqual(first.raw["total_price"], 300)
        second = res.results[1]
        self.assertEqual(second.hotel_id, "h_example_002")
        self.assertIsNone(second.guest_rating)
        self.assertIsNone(second.recommendation)
        self.assertIsNone(second.freshness.quoted_at)
        self.assertIsNone(second.freshness.age_seconds)
        self.assertEqual(res.nights, 3)
        self.assertIsNone(res.next_offset)

    def test_rooms_as_list(self):
        self.client.search_hotels(
            check_in="2027-05-12",
            check_out="2027-05-15",
            destination_id="d_example_lisbon",
            rooms=[{"adults": 2, "children": [5]}],
        )
        args = self.last_call()["params"]["arguments"]
        self.assertEqual(args["rooms"], [{"adults": 2, "children": [5]}])

    def test_hotel_token_through_call_tool(self):
        self.client.call_tool("get_hotel_offers", {"hotel_token": "h_example_001", "check_in": "2027-05-12", "check_out": "2027-05-15"})
        self.assertEqual(self.last_call()["params"]["arguments"]["hotel_token"], "h_example_001")

    def test_hotel_token_arguments(self):
        self.client.search_flexible_dates("2027-05-01", "2027-05-31", hotel_token="h_example_001")
        self.assertEqual(
            self.last_call()["params"]["arguments"],
            {"earliest_check_in": "2027-05-01", "latest_check_out": "2027-05-31", "hotel_token": "h_example_001"},
        )
        self.server.requests.clear()
        self.client.get_booking_link(hotel_token="h_example_001", source_context="Paris_Trip")
        self.assertToolCall("get_booking_link", {"hotel_token": "h_example_001", "source_context": "Paris_Trip"})

    def test_get_hotel_details(self):
        res = self.client.get_hotel_details("h_example_001")
        self.assertToolCall("get_hotel_details", {"hotel_id": "h_example_001"})
        self.assertEqual(res.name, "Harbour View Hotel")
        self.assertEqual(res.stars, 4)
        self.assertEqual(len(res.rooms), 2)
        self.assertEqual(res.rooms[0], {"name": "Double Room"})
        self.assertIn("Free WiFi", res.facilities)
        self.assertEqual(res.coordinates, {"lat": 38.70, "lng": -9.13})
        self.assertTrue(res.description)
        self.assertEqual(res.image_count, 12)
        self.assertIsNone(res.check_in_time)
        self.assertIsNone(res.check_out_time)

    def test_get_hotel_offers(self):
        res = self.client.get_hotel_offers(
            "h_example_001", check_in="2027-05-12", check_out="2027-05-15", adults=2, currency="EUR"
        )
        self.assertToolCall(
            "get_hotel_offers",
            {
                "hotel_id": "h_example_001",
                "check_in": "2027-05-12",
                "check_out": "2027-05-15",
                "adults": 2,
                "currency": "EUR",
            },
        )
        first, second = res.offers
        self.assertEqual(first.offer_id, OFFER_ID)
        self.assertEqual(first.room, "Double Room")
        self.assertEqual(first.room_name, "Double Room")
        self.assertTrue(first.refundable)
        self.assertEqual(first.free_cancellation_until, "2027-05-09")
        self.assertEqual(first.cancellation["kind"], "free_cancellation")
        self.assertEqual(first.payment["timing"], "reserve_now_pay_later")
        self.assertEqual(first.availability["status"], "available")
        self.assertIs(first.price.taxes_included, False)
        self.assertEqual(first.price.extra_charges[0]["payable_at"], "property")
        self.assertFalse(second.refundable)
        self.assertIsNone(second.free_cancellation_until)
        self.assertEqual(second.cancellation["kind"], "non_refundable")
        self.assertIsNone(second.price.taxes_included)
        self.assertIsNone(second.price.fees_included)
        self.assertTrue(res.available)
        self.assertEqual(res.cheapest_total, {"amount": 300, "currency": "USD"})
        self.assertEqual(res.offer_expires_at, "2027-05-01T10:30:00Z")

    def test_get_offer_policies(self):
        res = self.client.get_offer_policies(OFFER_ID)
        self.assertToolCall("get_offer_policies", {"offer_id": OFFER_ID})
        self.assertTrue(res.free_cancellation)
        self.assertFalse(res.price_changed_since_search)
        self.assertEqual(res.confirmed_price["total_price"], 300)
        self.assertNotIn("amount", res.confirmed_price)
        self.assertEqual([p["kind"] for p in res.penalties], ["percent", "nights"])
        self.assertEqual(res.penalties[0]["fee_money"], {"amount": 150, "currency": "USD"})
        self.assertIsNone(res.penalties[1]["to"])
        self.assertEqual(res.hotel["hotel_id"], "h_example_001")
        self.assertEqual(res.room, "Double Room")
        self.assertEqual(res.nights, 3)
        self.assertEqual(res.cancellation_deadline, "2027-05-09")
        self.assertEqual(res.cancellation["kind"], "free_cancellation")
        self.assertEqual(len(res.restrictions), 1)
        self.assertEqual(res.payment["timing"], "pay_now")
        self.assertTrue(res.note)

    def test_get_price_calendar(self):
        res = self.client.get_price_calendar("h_example_001", start_date="2027-05-01", end_date="2027-05-05")
        self.assertToolCall(
            "get_price_calendar",
            {"hotel_id": "h_example_001", "start_date": "2027-05-01", "end_date": "2027-05-05"},
        )
        self.assertEqual(res.nights["2027-05-03"], 90)
        self.assertEqual(res.nights_with_prices, 3)

    def test_find_deals(self):
        res = self.client.find_deals("Lisbon", nights=2)
        self.assertToolCall("find_deals", {"destination": "Lisbon", "nights": 2})
        self.assertEqual(res.deals[0].hotel_id, "h_example_001")
        self.assertEqual(res.windows_checked, ["2027-05-12", "2027-05-19"])
        self.assertEqual(res.windows_skipped, ["2027-05-26"])
        self.assertEqual(res.destination, "Lisbon")
        self.assertEqual(res.nights, 2)
        self.assertTrue(res.note)
        self.assertEqual(res.deals[0].board, "Room only")
        self.assertEqual(res.deals[0].raw["hotel_token"], "h_example_001")
        self.assertEqual(res.deals[0].raw["total_price"], 200)

    def test_plan_trips(self):
        res = self.client.plan_trips(
            1000, currency="USD", travellers=2, vibes=["beach"],
            near_lat=38.72, near_lng=-9.14, radius_km=150, near_label="Lisbon",
        )
        self.assertToolCall(
            "plan_trips",
            {
                "budget": 1000, "currency": "USD", "travellers": 2, "vibes": ["beach"],
                "near_lat": 38.72, "near_lng": -9.14, "radius_km": 150, "near_label": "Lisbon",
            },
        )
        self.assertEqual(res.offers[0].name, "Example Garden Suites")
        self.assertFalse(res.offers[0].over_budget)
        self.assertTrue(res.planner_url.startswith("https://"))

    def test_get_trip_ideas(self):
        res = self.client.get_trip_ideas(theme="city_break")
        self.assertToolCall("get_trip_ideas", {"theme": "city_break"})
        self.assertEqual(res.theme, "city_break")
        self.assertEqual(res.ideas[0].city, "Lisbon")
        self.assertIn("beach", res.available_themes)

    def test_get_trip_ideas_without_theme(self):
        self.client.get_trip_ideas()
        self.assertToolCall("get_trip_ideas", {})

    def test_list_brand_hotels(self):
        res = self.client.list_brand_hotels("Example Collection", country="PT")
        self.assertToolCall("list_brand_hotels", {"brand": "Example Collection", "country": "PT"})
        self.assertEqual(res.brand.name, "Example Collection")
        self.assertEqual(res.brand.slug, "example-collection")
        self.assertEqual(res.brand.raw["hotels_on_obo"], 2)
        self.assertTrue(res.threshold)
        self.assertEqual(res.from_price, {"amount": 80, "currency": "USD"})
        self.assertEqual(res.regions[0]["label"], "Europe")
        self.assertEqual(res.countries[0]["code"], "PT")
        self.assertEqual(len(res.hotels), 1)

    def test_brand_as_plain_string(self):
        from obo_travel.models import BrandHotels

        res = BrandHotels.parse({"brand": "Example Collection"})
        self.assertEqual(res.brand.name, "Example Collection")
        self.assertIsNone(res.brand.slug)

    def test_compare_hotels(self):
        res = self.client.compare_hotels(
            ["h_example_001", "h_example_002"], check_in="2027-05-12", check_out="2027-05-15"
        )
        self.assertToolCall(
            "compare_hotels",
            {
                "hotel_ids": ["h_example_001", "h_example_002"],
                "check_in": "2027-05-12",
                "check_out": "2027-05-15",
            },
        )
        self.assertEqual(len(res.comparison), 2)
        self.assertEqual(res.comparison[1].cheapest_offer_id, "89abcdef0123456789abcdef")
        self.assertEqual(res.shared_amenities, ["Free WiFi"])

    def test_search_flexible_dates(self):
        res = self.client.search_flexible_dates(
            "2027-05-01", "2027-05-31", hotel_id="h_example_001", nights=3, weekends_only=True
        )
        self.assertToolCall(
            "search_flexible_dates",
            {
                "earliest_check_in": "2027-05-01",
                "latest_check_out": "2027-05-31",
                "hotel_id": "h_example_001",
                "nights": 3,
                "weekends_only": True,
            },
        )
        self.assertEqual(res.mode, "hotel")
        self.assertEqual(res.results[0].nights, 3)
        self.assertEqual(res.median_total, 330)

    def test_find_cheapest_weekends(self):
        res = self.client.find_cheapest_weekends(destination="Lisbon", weeks=8, currency="USD")
        self.assertToolCall(
            "find_cheapest_weekends", {"destination": "Lisbon", "weeks": 8, "currency": "USD"}
        )
        self.assertEqual(len(res.weekends), 2)
        self.assertEqual(res.weekends[0].price.total.amount, 180)
        self.assertEqual(res.weekends[0].saving_pct, 20)
        self.assertEqual(res.destination, "Lisbon")
        self.assertEqual(res.country, "Portugal")
        self.assertTrue(res.note)
        self.assertEqual(res.weekends[0].raw["total_price"], 180)

    def test_get_booking_link(self):
        res = self.client.get_booking_link(offer_id=OFFER_ID)
        self.assertToolCall(
            "get_booking_link", {"offer_id": OFFER_ID, "source_context": "github-python"}
        )
        self.assertEqual(res.url, BOOKING_URL)
        self.assertEqual(res.room_name, "Double Room")
        self.assertTrue(res.revalidate)


class ProtocolTests(MockTestCase):
    def test_initialize(self):
        res = self.client.initialize()
        body = self.last_call()
        self.assertEqual(body["method"], "initialize")
        self.assertEqual(body["params"]["protocolVersion"], "2025-06-18")
        self.assertEqual(res["protocolVersion"], "2025-06-18")
        self.assertIn("serverInfo", res)
        self.assertIn("instructions", res)

    def test_initialize_older_version(self):
        res = self.client.initialize("2024-11-05")
        self.assertEqual(res["protocolVersion"], "2024-11-05")

    def test_ping(self):
        self.assertEqual(self.client.ping(), {})
        self.assertEqual(self.last_call()["method"], "ping")
        self.assertNotIn("params", self.last_call())

    def test_list_tools(self):
        tools = self.client.list_tools()
        self.assertEqual(len(tools), 14)
        self.assertEqual(self.last_call()["method"], "tools/list")

    def test_call_tool_generic(self):
        res = self.client.call_tool("search_destinations", {"query": "Lisbon", "country": None})
        self.assertEqual(self.last_call()["params"]["arguments"], {"query": "Lisbon"})
        self.assertEqual(res.structured["query"], "Lisbon")
        self.assertEqual(res.correlation_id, "corr_mock_0001")
        self.assertIn("Lisbon", res.text)

    def test_ids_increase(self):
        self.client.ping()
        self.client.ping()
        ids = [b["id"] for b in self.server.calls()]
        self.assertEqual(len(set(ids)), 2)

    def test_headers(self):
        self.client.ping()
        headers = self.last_headers()
        self.assertEqual(headers["content-type"], "application/json")
        self.assertEqual(headers["user-agent"], "obo-travel-python/" + __version__)
        self.assertNotIn("x-obo-key", headers)
        self.assertEqual(self.server.requests[-1]["path"], "/mcp")

    def test_custom_user_agent(self):
        client = OboTravelClient(base_url=self.server.url, user_agent="my-app/1.0")
        client.ping()
        self.assertEqual(self.last_headers()["user-agent"], "my-app/1.0")


class NoneArgumentTests(MockTestCase):
    def test_none_values_are_dropped(self):
        self.client.search_hotels(
            check_in="2027-05-12",
            check_out="2027-05-15",
            destination="Lisbon",
            destination_id=None,
            currency=None,
            adults=None,
            children_ages=None,
            rooms=None,
        )
        args = self.last_call()["params"]["arguments"]
        self.assertEqual(
            args, {"check_in": "2027-05-12", "check_out": "2027-05-15", "destination": "Lisbon"}
        )
        for value in args.values():
            self.assertIsNotNone(value)

    def test_false_and_zero_are_kept(self):
        self.client.search_hotels(
            check_in="2027-05-12", check_out="2027-05-15", destination="Lisbon",
            refundable_only=False, offset=0, children=0,
        )
        args = self.last_call()["params"]["arguments"]
        self.assertIs(args["refundable_only"], False)
        self.assertEqual(args["offset"], 0)
        self.assertEqual(args["children"], 0)


class BaseUrlTests(unittest.TestCase):
    def test_rejects_other_schemes(self):
        for url in ("ftp://example.com/mcp", "file:///mcp", "example.com/mcp", "", "http://"):
            with self.assertRaises(ValueError):
                OboTravelClient(base_url=url)

    def test_accepts_http_and_https(self):
        OboTravelClient(base_url="http://127.0.0.1:1/mcp")
        OboTravelClient(base_url="https://example.com/mcp")

    def test_default(self):
        self.assertEqual(OboTravelClient().base_url, "https://onebookingonline.com/mcp")


class TolerantParsingTests(unittest.TestCase):
    def test_missing_and_odd_fields(self):
        from obo_travel import models

        self.assertEqual(models.HotelSearch.parse({}).results, [])
        self.assertEqual(models.HotelSearch.parse(None).results, [])
        self.assertEqual(models.Weekends.parse({"weekends": "nope"}).weekends, [])
        hotel = models.HotelResult.parse({"price": 120, "extra": 1})
        self.assertEqual(hotel.price, 120)
        self.assertEqual(hotel.raw["extra"], 1)
        self.assertIsNone(models.Freshness.parse("x"))
        # without a query the server lists cities under "destinations"
        listing = models.DestinationSearch.parse({"destinations": [{"destination_id": "d_example_lisbon", "name": "Lisbon"}]})
        self.assertEqual([c.name for c in listing.candidates], ["Lisbon"])
        both = models.DestinationSearch.parse({"candidates": [], "destinations": [{"name": "Lisbon"}]})
        self.assertEqual(both.candidates, [])
        # older answers name the id hotel_token
        self.assertEqual(models.HotelResult.parse({"hotel_token": "h_example_002"}).hotel_id, "h_example_002")
        # an older offer shape with the room as an object still parses
        self.assertEqual(models.Offer.parse({"room": {"name": "Double Room"}}).room, {"name": "Double Room"})


if __name__ == "__main__":
    unittest.main()

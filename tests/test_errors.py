import unittest

from support import MockTestCase

from obo_travel import (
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


class ToolErrorTests(MockTestCase):
    def test_rate_limited_tool(self):
        self.server.mode = "rate_limited"
        with self.assertRaises(RateLimitedError) as ctx:
            self.client.search_destinations(query="Lisbon")
        err = ctx.exception
        self.assertIsInstance(err, ToolError)
        self.assertEqual(err.code, "RATE_LIMITED")
        self.assertEqual(err.retry_after_seconds, 30)
        self.assertTrue(err.retryable)
        self.assertEqual(err.correlation_id, "corr_mock_error")
        self.assertEqual(len(self.server.requests), 1, "the client must not retry")

    def test_rate_limited_header_only(self):
        self.server.mode = "tool_error"
        self.server.error_code = "RATE_LIMITED"
        self.server.error_details = {}
        with self.assertRaises(RateLimitedError) as ctx:
            self.client.get_trip_ideas()
        self.assertIsNone(ctx.exception.retry_after_seconds)

    def test_rate_limited_rpc(self):
        self.server.mode = "rate_limited"
        with self.assertRaises(RateLimitedError) as ctx:
            self.client.list_tools()
        self.assertEqual(ctx.exception.retry_after_seconds, 42)
        self.assertEqual(len(self.server.requests), 1)

    def test_codes_map_to_classes(self):
        cases = {
            "INVALID_INPUT": (InvalidInputError, False),
            "INVALID_DATES": (InvalidInputError, False),
            "INVALID_OCCUPANCY": (InvalidInputError, False),
            "UNSUPPORTED_CURRENCY": (InvalidInputError, False),
            "DESTINATION_AMBIGUOUS": (InvalidInputError, False),
            "DESTINATION_NOT_FOUND": (NotFoundError, False),
            "HOTEL_NOT_FOUND": (NotFoundError, False),
            "NO_AVAILABILITY": (NoAvailabilityError, True),
            "OFFER_EXPIRED": (OfferExpiredError, True),
            "PRICE_CHANGED": (PriceChangedError, True),
            "UPSTREAM_TIMEOUT": (ToolError, True),
            "UPSTREAM_ERROR": (ToolError, True),
            "TOOL_BUDGET_EXCEEDED": (ToolError, True),
            "INTERNAL": (ToolError, True),
            "SOMETHING_NEW_2030": (ToolError, False),
        }
        self.server.mode = "tool_error"
        for code, (cls, retryable) in cases.items():
            with self.subTest(code=code):
                self.server.requests.clear()
                self.server.error_code = code
                with self.assertRaises(cls) as ctx:
                    self.client.get_hotel_details("h_example_001")
                err = ctx.exception
                self.assertIs(type(err), cls)
                self.assertEqual(err.code, code)
                self.assertEqual(err.retryable, retryable)
                self.assertEqual(err.suggested_action, "Mock suggested action.")
                self.assertIsInstance(err.details, dict)
                self.assertEqual(len(self.server.requests), 1)

    def test_unknown_code_from_payload_without_server_flag(self):
        from obo_travel.errors import tool_error_from_payload

        err = tool_error_from_payload({"code": "UPSTREAM_TIMEOUT", "message": "slow"})
        self.assertTrue(err.retryable)
        err = tool_error_from_payload(None)
        self.assertEqual(err.code, "UNKNOWN_ERROR")
        self.assertIs(type(err), ToolError)


class TransportErrorTests(MockTestCase):
    def test_http_503(self):
        self.server.mode = "http503"
        with self.assertRaises(TransportError) as ctx:
            self.client.ping()
        err = ctx.exception
        self.assertEqual(err.status, 503)
        self.assertEqual(err.code, "UNAVAILABLE")
        self.assertEqual(err.retry_after_seconds, 120)
        self.assertTrue(err.retryable)
        self.assertEqual(len(self.server.requests), 1, "the client must not retry")

    def test_http_503_with_plain_json_body(self):
        self.server.mode = "http503json"
        with self.assertRaises(TransportError) as ctx:
            self.client.search_destinations(query="Lisbon")
        err = ctx.exception
        self.assertEqual(err.code, "UNAVAILABLE")
        self.assertEqual(err.status, 503)
        self.assertTrue(err.retryable)
        self.assertEqual(err.retry_after_seconds, 60)
        self.assertIsNone(err.rpc_code)
        self.assertEqual(len(self.server.requests), 1)

    def test_rpc_error_detection(self):
        from obo_travel.client import _is_rpc_error

        self.assertTrue(_is_rpc_error({"jsonrpc": "2.0", "error": {"code": "X"}}))
        self.assertTrue(_is_rpc_error({"error": {"code": -32700}}))
        self.assertFalse(_is_rpc_error({"error": {"code": "UNAVAILABLE"}}))
        self.assertFalse(_is_rpc_error({"error": {"code": True}}))
        self.assertFalse(_is_rpc_error({"error": "text"}))
        self.assertFalse(_is_rpc_error(None))

    def test_http_exception_is_network_error(self):
        import http.client
        from unittest import mock

        from obo_travel import client as client_module

        for exc in (http.client.IncompleteRead(b""), http.client.BadStatusLine("x")):
            with self.subTest(exc=type(exc).__name__):
                with mock.patch.object(client_module._OPENER, "open", side_effect=exc):
                    with self.assertRaises(TransportError) as ctx:
                        self.client.ping()
                self.assertEqual(ctx.exception.code, "NETWORK_ERROR")
                self.assertTrue(ctx.exception.retryable)

    def test_http_503_on_tool(self):
        self.server.mode = "http503"
        with self.assertRaises(TransportError):
            self.client.search_hotels(check_in="2027-05-12", check_out="2027-05-15", destination="Lisbon")
        self.assertEqual(len(self.server.requests), 1)

    def test_malformed_json(self):
        self.server.mode = "malformed"
        with self.assertRaises(TransportError) as ctx:
            self.client.search_destinations(query="Lisbon")
        self.assertEqual(ctx.exception.code, "INVALID_RESPONSE")
        self.assertEqual(len(self.server.requests), 1)

    def test_unknown_method(self):
        with self.assertRaises(TransportError) as ctx:
            self.client._rpc("no/such/method")
        self.assertEqual(ctx.exception.rpc_code, -32601)

    def test_http_400_parse_error(self):
        import urllib.request

        request = urllib.request.Request(
            self.server.url, data=b"{bad", headers={"Content-Type": "application/json"}, method="POST"
        )
        with self.assertRaises(Exception) as ctx:
            urllib.request.urlopen(request, timeout=5)
        self.assertEqual(getattr(ctx.exception, "code", None), 400)

    def test_http_400_through_client(self):
        self.server.mode = "http400"
        with self.assertRaises(TransportError) as ctx:
            self.client.ping()
        self.assertEqual(ctx.exception.status, 400)
        self.assertEqual(ctx.exception.rpc_code, -32700)
        self.assertEqual(len(self.server.requests), 1)

    def test_batch_is_invalid_request(self):
        import json
        import urllib.error
        import urllib.request

        request = urllib.request.Request(
            self.server.url, data=b"[]", headers={"Content-Type": "application/json"}, method="POST"
        )
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            urllib.request.urlopen(request, timeout=5)
        self.assertEqual(ctx.exception.code, 400)
        self.assertEqual(json.loads(ctx.exception.read())["error"]["code"], -32600)

    def test_connection_refused(self):
        from obo_travel import OboTravelClient
        import socket

        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        sock.close()
        client = OboTravelClient(base_url="http://127.0.0.1:{}/mcp".format(port), timeout=2)
        with self.assertRaises(TransportError) as ctx:
            client.ping()
        self.assertEqual(ctx.exception.code, "NETWORK_ERROR")

    def test_all_errors_share_a_base(self):
        for cls in (ToolError, RateLimitedError, TransportError, InvalidInputError, NotFoundError, OfferExpiredError):
            self.assertTrue(issubclass(cls, OboTravelError))


if __name__ == "__main__":
    unittest.main()

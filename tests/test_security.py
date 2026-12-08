import unittest

from support import FAKE_KEY, MockTestCase

from obo_travel import OboTravelClient, OboTravelError


class ApiKeyTests(MockTestCase):
    def setUp(self):
        super().setUp()
        self.keyed = OboTravelClient(base_url=self.server.url, api_key=FAKE_KEY)

    def test_key_sent_in_header(self):
        self.keyed.search_destinations(query="Lisbon")
        self.assertEqual(self.last_headers()["x-obo-key"], FAKE_KEY)

    def test_key_not_in_body(self):
        self.keyed.search_destinations(query="Lisbon")
        self.assertNotIn(FAKE_KEY, repr(self.last_call()))

    def test_no_header_without_key(self):
        self.client.search_destinations(query="Lisbon")
        self.assertNotIn("x-obo-key", self.last_headers())

    def test_key_not_in_repr_or_str(self):
        # The key lives in a private attribute; only repr and str are promised clean.
        self.assertNotIn(FAKE_KEY, repr(self.keyed))
        self.assertNotIn(FAKE_KEY, str(self.keyed))
        self.assertTrue(self.keyed.has_api_key)

    def test_key_not_in_errors(self):
        for mode in ("rate_limited", "tool_error", "http503", "malformed"):
            with self.subTest(mode=mode):
                self.server.mode = mode
                try:
                    self.keyed.search_destinations(query="Lisbon")
                except OboTravelError as exc:
                    for text in (str(exc), repr(exc), repr(exc.args), repr(getattr(exc, "details", ""))):
                        self.assertNotIn(FAKE_KEY, text)
                    self.assertIsNone(exc.__cause__)
                else:
                    self.fail("expected an error in mode " + mode)

    def test_key_not_in_network_error(self):
        import socket

        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        sock.close()
        client = OboTravelClient(
            base_url="http://127.0.0.1:{}/mcp".format(port), api_key=FAKE_KEY, timeout=2
        )
        with self.assertRaises(OboTravelError) as ctx:
            client.ping()
        self.assertNotIn(FAKE_KEY, str(ctx.exception))
        self.assertNotIn(FAKE_KEY, repr(ctx.exception))


class KeyTransportTests(MockTestCase):
    def test_key_needs_https_for_remote_hosts(self):
        for url in ("http://example.com/mcp", "http://10.0.0.1/mcp", "http://[2001:db8::1]/mcp"):
            with self.subTest(url=url), self.assertRaises(ValueError) as ctx:
                OboTravelClient(base_url=url, api_key=FAKE_KEY)
            self.assertNotIn(FAKE_KEY, str(ctx.exception))
            self.assertIn("https", str(ctx.exception))

    def test_key_allowed_on_https_and_loopback(self):
        OboTravelClient(base_url="https://example.com/mcp", api_key=FAKE_KEY)
        for url in ("http://localhost:8080/mcp", "http://127.0.0.1:8080/mcp", "http://[::1]:8080/mcp"):
            OboTravelClient(base_url=url, api_key=FAKE_KEY)

    def test_http_without_key_is_allowed(self):
        OboTravelClient(base_url="http://example.com/mcp")

    def test_redirect_is_not_followed(self):
        from obo_travel import TransportError

        client = OboTravelClient(base_url=self.server.url, api_key=FAKE_KEY)
        self.server.mode = "redirect"
        with self.assertRaises(TransportError) as ctx:
            client.search_destinations(query="Lisbon")
        err = ctx.exception
        self.assertEqual(err.code, "HTTP_ERROR")
        self.assertEqual(err.status, 302)
        self.assertFalse(err.retryable)
        self.assertEqual(len(self.server.requests), 1)
        self.assertEqual(self.server.requests[0]["path"], "/mcp")
        for record in self.server.requests:
            if record["path"] != "/mcp":
                self.assertNotIn(FAKE_KEY, repr(record["headers"]))


class InvalidKeyTests(MockTestCase):
    def test_http_401_is_invalid_api_key(self):
        from obo_travel import TransportError

        client = OboTravelClient(base_url=self.server.url, api_key=FAKE_KEY)
        self.server.mode = "http401"
        with self.assertRaises(TransportError) as ctx:
            client.search_destinations(query="Lisbon")
        err = ctx.exception
        self.assertEqual(err.code, "INVALID_API_KEY")
        self.assertEqual(err.status, 401)
        self.assertFalse(err.retryable)
        self.assertEqual(len(self.server.requests), 1)
        for text in (str(err), repr(err), repr(err.args)):
            self.assertNotIn(FAKE_KEY, text)


class ResponseLimitTests(MockTestCase):
    def test_helper(self):
        import io

        from obo_travel.client import _read_limited
        from obo_travel import TransportError

        self.assertEqual(_read_limited(io.BytesIO(b"12345"), 5), b"12345")
        with self.assertRaises(TransportError) as ctx:
            _read_limited(io.BytesIO(b"123456"), 5)
        self.assertEqual(ctx.exception.code, "INVALID_RESPONSE")

    def test_default_cap(self):
        from obo_travel.client import MAX_RESPONSE_BYTES

        self.assertEqual(MAX_RESPONSE_BYTES, 8 * 1024 * 1024)
        self.assertEqual(self.client.max_response_bytes, MAX_RESPONSE_BYTES)

    def test_oversized_answer(self):
        from obo_travel import TransportError

        self.client.max_response_bytes = 1000  # tools/list is larger than this
        with self.assertRaises(TransportError) as ctx:
            self.client.list_tools()
        self.assertEqual(ctx.exception.code, "INVALID_RESPONSE")
        self.assertEqual(len(self.server.requests), 1)


class SourceContextTests(MockTestCase):
    def test_default(self):
        self.client.get_booking_link(hotel_id="h_example_001")
        self.assertEqual(self.last_call()["params"]["arguments"]["source_context"], "github-python")

    def test_override(self):
        self.client.get_booking_link(hotel_id="h_example_001", source_context="my_app.v2")
        self.assertEqual(self.last_call()["params"]["arguments"]["source_context"], "my_app.v2")

    def test_off_per_call(self):
        self.client.get_booking_link(hotel_id="h_example_001", source_context=None)
        self.assertNotIn("source_context", self.last_call()["params"]["arguments"])

    def test_off_on_client(self):
        client = OboTravelClient(base_url=self.server.url, source_context=None)
        client.get_booking_link(hotel_id="h_example_001")
        self.assertNotIn("source_context", self.last_call()["params"]["arguments"])

    def test_client_default_changed(self):
        client = OboTravelClient(base_url=self.server.url, source_context="my-app")
        client.get_booking_link(hotel_id="h_example_001")
        self.assertEqual(self.last_call()["params"]["arguments"]["source_context"], "my-app")

    def test_only_booking_link_sends_it(self):
        self.client.search_destinations(query="Lisbon")
        self.assertNotIn("source_context", self.last_call()["params"]["arguments"])


if __name__ == "__main__":
    unittest.main()

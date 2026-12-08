"""Shared test setup: puts src/ on the path and runs one mock server per class."""

import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "src")
TESTS = os.path.join(ROOT, "tests")
for path in (SRC, TESTS):
    if path not in sys.path:
        sys.path.insert(0, path)

from mock_server import MockMcpServer, load_fixture  # noqa: E402
from obo_travel import OboTravelClient  # noqa: E402

FAKE_KEY = "obo_test_key_do_not_print_abc123"


class MockTestCase(unittest.TestCase):
    server: MockMcpServer

    @classmethod
    def setUpClass(cls) -> None:
        cls.server = MockMcpServer().start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.stop()

    def setUp(self) -> None:
        self.server.reset()
        self.client = OboTravelClient(base_url=self.server.url)

    def last_call(self):
        return self.server.calls()[-1]

    def last_headers(self):
        return {k.lower(): v for k, v in self.server.requests[-1]["headers"].items()}

    def subprocess_env(self, **extra):
        env = dict(os.environ)
        env.pop("OBO_TRAVEL_API_KEY", None)
        env["PYTHONPATH"] = SRC + os.pathsep + env.get("PYTHONPATH", "")
        env.update(extra)
        return env


__all__ = ["MockTestCase", "load_fixture", "FAKE_KEY", "ROOT", "SRC"]

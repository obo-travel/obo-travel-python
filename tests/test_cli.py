import contextlib
import io
import json
import os
import subprocess
import sys
import unittest
from unittest import mock

from support import FAKE_KEY, ROOT, MockTestCase

from obo_travel.cli import build_parser, main


class CliTests(MockTestCase):
    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(["--base-url", self.server.url] + list(argv))
        return code, out.getvalue(), err.getvalue()

    def test_destinations(self):
        code, out, _ = self.run_cli("destinations", "Lisbon")
        self.assertEqual(code, 0)
        self.assertIn("d_example_lisbon", out)
        self.assertEqual(self.last_call()["params"]["name"], "search_destinations")

    def test_destinations_json(self):
        code, out, _ = self.run_cli("destinations", "Lisbon", "--json")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["query"], "Lisbon")

    def test_base_url_after_command(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = main(["ideas", "--base-url", self.server.url, "--theme", "beach"])
        self.assertEqual(code, 0)
        self.assertEqual(self.last_call()["params"]["arguments"], {"theme": "beach"})

    def test_weekends(self):
        code, out, _ = self.run_cli("weekends", "Lisbon", "--weeks", "4", "--currency", "EUR")
        self.assertEqual(code, 0)
        self.assertEqual(
            self.last_call()["params"]["arguments"],
            {"destination": "Lisbon", "weeks": 4, "currency": "EUR"},
        )
        self.assertIn("2027-05-14 to 2027-05-16", out)

    def test_details(self):
        code, out, _ = self.run_cli("details", "h_example_001")
        self.assertEqual(code, 0)
        self.assertIn("Harbour View Hotel", out)

    def test_link(self):
        code, out, _ = self.run_cli("link", "--hotel-id", "h_example_001", "--check-in", "2027-05-12", "--check-out", "2027-05-15")
        self.assertEqual(code, 0)
        args = self.last_call()["params"]["arguments"]
        self.assertEqual(args["hotel_id"], "h_example_001")
        self.assertEqual(args["source_context"], "github-python")
        self.assertIn("harbour-view-hotel", out)

    def test_tools(self):
        code, out, _ = self.run_cli("tools")
        self.assertEqual(code, 0)
        lines = out.strip().splitlines()
        self.assertEqual(len(lines), 14)
        labels = {line.split()[0]: line.split()[1] for line in lines}
        self.assertEqual(labels["search_hotels"], "live")
        self.assertEqual(labels["search_destinations"], "catalogue")

    def test_tools_other_label(self):
        from unittest import mock as umock

        extra = [{"name": "some_new_tool", "description": "", "inputSchema": {"type": "object"}}]
        with umock.patch("obo_travel.client.OboTravelClient.list_tools", return_value=extra):
            code, out, _ = self.run_cli("tools")
        self.assertEqual(code, 0)
        self.assertEqual(out.split(), ["some_new_tool", "other"])

    def test_search(self):
        code, out, _ = self.run_cli("search", "Lisbon", "--check-in", "2027-05-12", "--check-out", "2027-05-15", "--adults", "2")
        self.assertEqual(code, 0)
        self.assertEqual(self.last_call()["params"]["name"], "search_hotels")
        self.assertIn("Harbour View Hotel", out)

    def test_offers(self):
        code, out, _ = self.run_cli("offers", "h_example_001", "--check-in", "2027-05-12", "--check-out", "2027-05-15")
        self.assertEqual(code, 0)
        self.assertIn("0123456789abcdef01234567", out)

    def test_live_help_text(self):
        out = io.StringIO()
        for command in ("search", "offers"):
            with contextlib.redirect_stdout(out), self.assertRaises(SystemExit):
                main([command, "--help"])
        self.assertEqual(out.getvalue().count("live price search, rate limited"), 2)
        self.assertIn("live price search", build_parser().format_help())

    def test_error_exit_code(self):
        self.server.mode = "rate_limited"
        code, out, err = self.run_cli("destinations", "Lisbon")
        self.assertEqual(code, 1)
        self.assertIn("RATE_LIMITED", err)
        self.assertIn("30", err)
        self.assertEqual(len(self.server.requests), 1)

    def test_key_from_environment_is_sent_and_never_printed(self):
        with mock.patch.dict(os.environ, {"OBO_TRAVEL_API_KEY": FAKE_KEY}):
            code, out, err = self.run_cli("destinations", "Lisbon")
            self.assertEqual(code, 0)
            self.assertEqual(self.last_headers()["x-obo-key"], FAKE_KEY)
            self.server.mode = "tool_error"
            code, out2, err2 = self.run_cli("destinations", "Lisbon", "--json")
        self.assertEqual(code, 1)
        for text in (out, err, out2, err2):
            self.assertNotIn(FAKE_KEY, text)

    def test_python_dash_m(self):
        proc = subprocess.run(
            [sys.executable, "-m", "obo_travel", "--base-url", self.server.url, "ideas"],
            cwd=ROOT,
            env=self.subprocess_env(OBO_TRAVEL_API_KEY=FAKE_KEY),
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("Lisbon", proc.stdout)
        self.assertNotIn(FAKE_KEY, proc.stdout + proc.stderr)


if __name__ == "__main__":
    unittest.main()

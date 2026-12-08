import os
import subprocess
import sys
import unittest

from support import ROOT, MockTestCase

EXAMPLES = os.path.join(ROOT, "examples")


class ExampleTests(MockTestCase):
    def run_example(self, name):
        proc = subprocess.run(
            [sys.executable, os.path.join(EXAMPLES, name), "--base-url", self.server.url],
            cwd=ROOT,
            env=self.subprocess_env(),
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return proc.stdout

    def test_quickstart(self):
        out = self.run_example("quickstart.py")
        self.assertIn("Destination: Lisbon (d_example_lisbon)", out)
        self.assertIn("2027-05-14 to 2027-05-16: 180 USD", out)
        self.assertIn("Search link: https://", out)
        names = [b["params"]["name"] for b in self.server.calls()]
        self.assertEqual(names, ["search_destinations", "find_cheapest_weekends"])

    def test_agent_loop(self):
        out = self.run_example("agent_loop.py")
        names = [b["params"]["name"] for b in self.server.calls()]
        self.assertEqual(names, ["search_destinations", "find_cheapest_weekends"])
        self.assertIn("2027-05-14 to 2027-05-16 at 180 USD", out)

    def test_live_search_is_marked_as_manual(self):
        with open(os.path.join(EXAMPLES, "live_search.py"), encoding="utf-8") as fh:
            head = fh.read(400)
        self.assertIn("Run this by hand", head)
        self.assertIn("live price search", head)


if __name__ == "__main__":
    unittest.main()

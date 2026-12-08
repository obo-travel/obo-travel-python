"""Checks over the whole repository text, not over behaviour."""

import os
import re
import unittest

from support import ROOT

from obo_travel import __version__

EM_DASH = chr(0x2014)
EN_DASH = chr(0x2013)
TEXT_SUFFIXES = (".py", ".md", ".json", ".toml", ".yml", ".yaml", ".txt", ".cfg", ".typed", "")
SKIP_DIRS = {".git", "__pycache__", "build", "dist", ".eggs", ".venv", "venv"}

ALLOWED_EMAIL = "support" + "@" + "onebookingonline.com"
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


def repo_files():
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.endswith(".egg-info")]
        for filename in filenames:
            path = os.path.join(dirpath, filename)
            if os.path.splitext(filename)[1] in TEXT_SUFFIXES:
                yield path


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def package_sources():
    pkg = os.path.join(ROOT, "src", "obo_travel")
    for filename in sorted(os.listdir(pkg)):
        if filename.endswith(".py"):
            yield os.path.join(pkg, filename)


class HygieneTests(unittest.TestCase):
    def test_no_em_or_en_dashes(self):
        bad = [os.path.relpath(p, ROOT) for p in repo_files() if EM_DASH in read(p) or EN_DASH in read(p)]
        self.assertEqual(bad, [], "files with an em or en dash")

    def test_only_one_email_address(self):
        for path in repo_files():
            for found in EMAIL_RE.findall(read(path)):
                self.assertEqual(found, ALLOWED_EMAIL, os.path.relpath(path, ROOT))

    def test_no_sleep_and_no_retry_loop_in_package(self):
        for path in package_sources():
            text = read(path)
            name = os.path.relpath(path, ROOT)
            self.assertNotIn("sleep(", text, name)
            self.assertNotIn("import time", text, name)
            patterns = (
                r"while\s+True",
                r"while\s+\w*(retr|attempt)",
                r"for\s+\w+\s+in\s+range\(",
                r"\b(max_retries|retry_count|backoff|attempts?)\s*[=+<]",
            )
            for pattern in patterns:
                self.assertIsNone(re.search(pattern, text), "{} matches {}".format(name, pattern))

    def test_standard_library_only(self):
        for path in package_sources():
            text = read(path)
            for lib in ("requests", "httpx", "aiohttp", "urllib3"):
                self.assertNotRegex(text, r"^\s*(import|from)\s+{}\b".format(lib), path)

    def test_only_urllib_does_http(self):
        client = read(os.path.join(ROOT, "src", "obo_travel", "client.py"))
        self.assertIn("urllib.request.build_opener(_NoRedirect)", client)
        self.assertIn("_OPENER.open(", client)
        self.assertNotIn("urlopen(", client)
        self.assertNotIn("ssl._create_unverified_context", client)
        self.assertNotIn("CERT_NONE", client)

    def test_no_claims_about_link_signatures(self):
        word = "sig" + "ned"
        paths = [os.path.join(ROOT, "README.md")]
        for dirpath, _dirnames, filenames in os.walk(os.path.join(ROOT, "src")):
            paths.extend(os.path.join(dirpath, f) for f in filenames if f.endswith(".py"))
        for path in paths:
            self.assertNotIn(word, read(path).lower(), os.path.relpath(path, ROOT))

    def test_readme_link_budget(self):
        readme = read(os.path.join(ROOT, "README.md"))
        self.assertEqual(readme.count("onebookingonline.com"), 3)

    def test_version_matches_pyproject(self):
        pyproject = read(os.path.join(ROOT, "pyproject.toml"))
        self.assertIn('version = "{}"'.format(__version__), pyproject)

    def test_workflow_has_no_schedule(self):
        wf = read(os.path.join(ROOT, ".github", "workflows", "tests.yml"))
        self.assertNotIn("schedule", wf)
        self.assertIn("contents: read", wf)


if __name__ == "__main__":
    unittest.main()

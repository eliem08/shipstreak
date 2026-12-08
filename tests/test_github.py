"""GitHub import (fake API, network blocked) and the team board page."""

import contextlib
import io
import os
import tempfile
import unittest
import urllib.error
from datetime import datetime, timedelta, timezone
from unittest import mock

from shipstreak.__main__ import main
from shipstreak.github import GitHubError, commits, repositories

NOW = datetime.now(timezone.utc)


def iso(days_ago):
    return (NOW - timedelta(days=days_ago)).strftime("%Y-%m-%dT%H:%M:%SZ")


def item(sha, msg, login, email, days, parents=1):
    return {
        "sha": sha,
        "author": {"login": login} if login else None,
        "parents": [{}] * parents,
        "commit": {"message": msg, "author": {"name": login or "Anon", "email": email, "date": iso(days)}},
    }


API = {
    "/orgs/acme/repos?type=sources": [
        {"full_name": "acme/api", "fork": False, "archived": False},
        {"full_name": "acme/fork", "fork": True, "archived": False},
        {"full_name": "acme/old", "fork": False, "archived": True},
    ],
    "/repos/acme/api/tags": [{"name": "v1.2.0", "commit": {"sha": "c3"}}],
    "/repos/acme/api/commits": [
        item("c1", "feat: login", "sam", "sam@work.com", 2),
        item("c2", "chore: tidy", "sam", "sam@home.net", 3),  # another email, same account
        item("c3", "bump version", "ana", "ana@work.com", 4),  # tagged: a ship
        item("c4", "Merge pull request #7 from acme/x", "ana", "ana@work.com", 5, parents=2),
    ],
}


def fake_get(path, token=None):
    base = path.split("&per_page")[0].split("?per_page")[0]
    if base.startswith("/repos/acme/api/commits"):
        base = "/repos/acme/api/commits"
    if "page=2" in path:
        return []
    if base not in API:
        raise GitHubError(f"not found on GitHub: {base}")
    return API[base]


class GitHubTests(unittest.TestCase):
    def setUp(self):
        self.net = mock.patch("urllib.request.urlopen", side_effect=AssertionError("no network"))
        self.net.start()

    def tearDown(self):
        self.net.stop()

    def test_org_import_skips_forks_and_archives_and_merges_identities(self):
        self.assertEqual(repositories("acme", get=fake_get), ["acme/api"])
        cs = commits("acme", weeks=4, token="t", get=fake_get)
        self.assertEqual(len(cs), 4)
        sam = [c for c in cs if c.author == "sam"]
        self.assertEqual({c.email for c in sam}, {"sam@github"})  # two emails, one person
        ships = {c.sha for c in cs if c.is_ship}
        self.assertEqual(ships, {"c1", "c3", "c4"})  # feat, tagged release, merged PR

    def test_refusals_and_rate_limit(self):
        with self.assertRaises(GitHubError):
            repositories("../etc", get=fake_get)

        def limited(req, timeout=None):
            raise urllib.error.HTTPError(req.full_url, 403, "rate", {"X-RateLimit-Remaining": "0"}, io.BytesIO())

        with (
            mock.patch("shipstreak.github.urllib.request.urlopen", side_effect=limited),
            self.assertRaisesRegex(GitHubError, "rate limit"),
        ):
            from shipstreak.github import _get

            _get("/orgs/acme/repos")

    def test_board_page_from_github(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "b.html")
            buf = io.StringIO()
            with mock.patch("shipstreak.github._get", fake_get), contextlib.redirect_stdout(buf):
                code = main(["board", "--github", "acme", "--weeks", "2", "--out", out])
            self.assertEqual(code, 0, buf.getvalue())
            with open(out, encoding="utf-8") as fh:
                page = fh.read()
            self.assertIn("ana", page)
            self.assertIn("Team ships per week", page)
            self.assertEqual(page.count('class="bar"'), 3)  # every week in the window, empty ones too
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main(["board"]), 2)


if __name__ == "__main__":
    unittest.main()

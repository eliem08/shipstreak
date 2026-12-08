"""Commits straight from GitHub's REST API: a whole organisation, a user, or one repository.

    shipstreak board --github my-org --weeks 4
    shipstreak streak --github my-org/api --author sam

Set GITHUB_TOKEN for private repositories and a higher rate limit (5,000 requests an hour instead of 60).
Forks and archived repositories are skipped. Limits per run: 100 repositories, 1,000 commits each.

One difference from local history: the commit-list API does not say how many files a commit changed, so a
`feat:` commit read from GitHub counts as a ship even if it was empty. Tags still mark ships.
"""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

from .core import Commit, _parse_iso

API = "https://api.github.com"
# owners follow GitHub's username rules; a repository name may hold dots but cannot be . or ..
NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]{0,38}(/(?!\.{1,2}$)[A-Za-z0-9_.-]{1,100})?$")
MAX_REPOS, MAX_PAGES = 100, 10


class GitHubError(RuntimeError):
    pass


def _get(path: str, token: str | None = None):
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "shipstreak",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(API + path, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        with e:
            remaining = e.headers.get("X-RateLimit-Remaining")
        if e.code == 403 and remaining == "0":
            raise GitHubError("GitHub rate limit reached; set GITHUB_TOKEN or wait an hour") from None
        if e.code == 404:
            raise GitHubError(f"not found on GitHub: {path.split('?')[0]} (private? set GITHUB_TOKEN)") from None
        if e.code == 409:
            return []  # an empty repository
        raise GitHubError(f"GitHub answered {e.code} for {path.split('?')[0]}") from None
    except (urllib.error.URLError, OSError) as e:
        raise GitHubError(f"could not reach GitHub: {e}") from None


def _pages(path: str, token, get, limit_pages=MAX_PAGES):
    sep = "&" if "?" in path else "?"
    for page in range(1, limit_pages + 1):
        items = get(f"{path}{sep}per_page=100&page={page}", token)
        if not isinstance(items, list) or not items:
            return
        yield from items
        if len(items) < 100:
            return


def repositories(spec: str, token=None, get=None) -> list[str]:
    """'owner/repo' -> [it]; 'org' or 'user' -> its own (non-fork, non-archived) repositories."""
    get = get or _get
    if not NAME.match(spec):
        raise GitHubError(f"{spec!r} is not a GitHub organisation, user or owner/repo")
    if "/" in spec:
        return [spec]
    try:
        items = list(_pages(f"/orgs/{spec}/repos?type=sources", token, get, MAX_REPOS // 100))
    except GitHubError:
        items = list(_pages(f"/users/{spec}/repos?type=owner", token, get, MAX_REPOS // 100))
    return [r["full_name"] for r in items if not r.get("fork") and not r.get("archived")][:MAX_REPOS]


def commits(spec: str, weeks: int = 26, token: str | None = None, get=None) -> list[Commit]:
    get = get or _get
    token = token if token is not None else os.environ.get("GITHUB_TOKEN") or None
    since = (datetime.now(timezone.utc) - timedelta(weeks=weeks)).strftime("%Y-%m-%dT%H:%M:%SZ")
    out = []
    for full in repositories(spec, token, get):
        q = urllib.parse.quote(full, safe="/")
        tags: dict[str, list[str]] = {}
        for t in _pages(f"/repos/{q}/tags", token, get, 2):
            tags.setdefault((t.get("commit") or {}).get("sha", ""), []).append(t.get("name", ""))
        for item in _pages(f"/repos/{q}/commits?since={since}", token, get):
            c = item.get("commit") or {}
            who = c.get("author") or {}
            if not who.get("date"):
                continue
            out.append(
                Commit(
                    sha=item.get("sha", ""),
                    author=who.get("name") or (item.get("author") or {}).get("login") or "?",
                    # one person, many commit emails: group by the GitHub account the commit is linked to
                    email=f"{login}@github"
                    if (login := (item.get("author") or {}).get("login"))
                    else who.get("email") or "",
                    when=_parse_iso(who["date"]),
                    subject=(c.get("message") or "").splitlines()[0] if c.get("message") else "",
                    repo=full,
                    files=1,  # unknown from this API; see the module note
                    is_merge=len(item.get("parents") or []) > 1,
                    tags=tags.get(item.get("sha", ""), []),
                )
            )
    return out

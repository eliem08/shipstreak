import argparse
import csv
import os
import sys
from datetime import date, timedelta

from .core import Kudos, export_log, leaderboard, read_repo, records, streaks, summary, weekly


def _load(repos, github=(), weeks=26):
    from .github import GitHubError
    from .github import commits as gh_commits

    commits = []
    for spec in github or ():
        try:
            commits += gh_commits(spec, weeks)
        except GitHubError as e:
            raise ValueError(str(e)) from None
    for r in repos:
        try:
            commits += read_repo(r)
        except RuntimeError as e:
            print(f"skip {e}", file=sys.stderr)
    return commits


def build_parser():
    ap = argparse.ArgumentParser(prog="shipstreak")
    sub = ap.add_subparsers(dest="cmd", required=True)
    src = "git repo folders, or files from `shipstreak export`"
    gh = "a GitHub organisation, user or owner/repo to read through the API (repeatable)"
    for name in ("week", "streak"):
        p = sub.add_parser(name)
        p.add_argument("repos", nargs="*", help=src)
        p.add_argument("--author")
        p.add_argument("--github", action="append", default=[], help=gh)
    b = sub.add_parser("board")
    b.add_argument("repos", nargs="*", help=src)
    b.add_argument("--weeks", type=int, default=4)
    b.add_argument("--github", action="append", default=[], help=gh)
    b.add_argument("--out", help="also write a one-file team leaderboard page")
    ex = sub.add_parser("export", help="write a repo's history to stdout, ready to upload to the web app")
    ex.add_argument("repo")
    ex.add_argument("--since", help="e.g. 2026-01-01 or '12 weeks ago'")
    ex.set_defaults(web=False)  # reads the local disk: CLI only, never exposed by the hosted API
    k = sub.add_parser("kudos")
    k.add_argument("frm")
    k.add_argument("to")
    k.add_argument("--week", default=f"{date.today().isocalendar()[0]}-W{date.today().isocalendar()[1]:02d}")
    k.add_argument("--store", default="kudos.json")
    return ap


def _run(argv=None):
    ap = build_parser()
    a = ap.parse_args(argv)
    if a.cmd == "kudos":
        kd = Kudos(a.store)
        kd.give(a.frm, a.to, a.week)
        print(f"{a.to} has {kd.count(a.to, a.week)} kudos for {a.week}")
        return 0
    if a.cmd == "export":
        sys.stdout.write(export_log(a.repo, a.since))
        return 0
    if not a.repos and not a.github:
        raise ValueError("give repo folders, exported histories, or --github")
    if a.cmd == "board" and not 1 <= a.weeks <= 104:
        raise ValueError("--weeks must be between 1 and 104")
    commits = _load(a.repos, a.github, a.weeks + 1 if a.cmd == "board" else 26)
    if a.cmd == "board":
        board = leaderboard(commits, date.today() - timedelta(weeks=a.weeks))
        if a.out:
            from .board_html import render

            with open(a.out, "w", encoding="utf-8") as fh:
                fh.write(render(board, commits, a.weeks))
            print(f"wrote {a.out}")
        for i, r in enumerate(board, 1):
            print(
                f"{i:>2}. {r['author']:<24} {r['ships']:>4} ships  {r['active_days']:>3} days  {r['commits']:>5} commits"
            )
        return 0
    weeks = weekly(commits, a.author)
    st = streaks(weeks, date.today())
    if a.cmd == "streak":
        print(f"current streak {st['current']} weeks, longest {st['longest']}, {st['weeks_shipped']} weeks with ships")
        rec = records(weeks)
        if rec:
            print(
                f"PRs: most ships {rec['most_ships'][1]} ({rec['most_ships'][0]}), most active days {rec['most_active_days'][1]} ({rec['most_active_days'][0]})"
            )
        return 0
    if not weeks:
        print("no commits found")
        return 1
    key = list(weeks)[-1]
    print(summary(key, weeks[key], st))
    return 0


def main(argv=None):
    """Run the CLI; a bad input file or argument exits 2 with a one-line error instead of a traceback.

    Set AGENT_ECONOMY_DEBUG=1 to see the full traceback.
    """
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    try:
        return _run(argv)
    except (OSError, ValueError, KeyError, csv.Error) as e:
        if os.environ.get("AGENT_ECONOMY_DEBUG"):
            raise
        msg = e.args[0] if isinstance(e, KeyError) and e.args else e
        print(f"error: {msg}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())

"""A one-file team leaderboard page: who shipped what over the last weeks, and the team's weekly rhythm."""

from __future__ import annotations

import html
from datetime import date, datetime, timedelta, timezone

from .core import weekly

E = html.escape


def render(board: list[dict], commits: list, weeks: int, title: str = "Shipping board") -> str:
    team = weekly(commits)
    today = date.today()
    keys = []
    for i in range(weeks, -1, -1):  # every week in the window, including ones with no commits at all
        y, w, _ = (today - timedelta(weeks=i)).isocalendar()
        keys.append(f"{y}-W{w:02d}")
    recent = [(k, team.get(k, {"ships": 0})) for k in dict.fromkeys(keys)]
    top = max((v["ships"] for _, v in recent), default=0) or 1
    bars = "".join(
        f'<div class="bar"><span>{E(k)}</span><div class="track"><i style="width:{v["ships"] / top * 100:.1f}%">'
        f"</i></div><b>{v['ships']}</b></div>"
        for k, v in recent
    )
    best = max((r["ships"] for r in board), default=0) or 1
    rows = "".join(
        f"<tr><td class=n>{i}</td><td>{E(r['author'])}</td><td class=n>{r['ships']}</td>"
        f"<td><div class=track><i style='width:{r['ships'] / best * 100:.1f}%'></i></div></td>"
        f"<td class=n>{r['active_days']}</td><td class=n>{r['commits']}</td></tr>"
        for i, r in enumerate(board, 1)
    )
    repos = sorted({c.repo for c in commits if c.repo})
    made = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    total = sum(r["ships"] for r in board)
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{E(title)}</title><style>
:root{{--bg:#fff;--fg:#1d2330;--mute:#6b7380;--line:#e4e7ec;--bar:#1f9d6b;--track:#eef0f3}}
@media (prefers-color-scheme:dark){{:root{{--bg:#12151b;--fg:#e6e9ef;--mute:#98a1ae;--line:#2a303a;--track:#222833}}}}
body{{margin:0;background:var(--bg);color:var(--fg);font:14px/1.5 system-ui,-apple-system,Segoe UI,sans-serif}}
main{{max-width:900px;margin:0 auto;padding:24px 16px 48px}}h1{{font-size:22px;margin:0 0 4px}}h2{{font-size:16px;margin:26px 0 8px}}
.sub{{color:var(--mute);font-size:12.5px}}table{{border-collapse:collapse;width:100%}}
th,td{{text-align:left;padding:7px 8px;border-bottom:1px solid var(--line)}}th{{color:var(--mute);font-weight:500}}
.n{{text-align:right;font-variant-numeric:tabular-nums}}.track{{height:10px;background:var(--track);border-radius:3px;min-width:60px}}
.track i{{display:block;height:100%;background:var(--bar);border-radius:3px}}
.bar{{display:grid;grid-template-columns:90px 1fr 40px;gap:8px;align-items:center;margin:4px 0}}.bar b{{text-align:right}}
</style></head><body><main><h1>{E(title)}</h1>
<div class=sub>Last {weeks} week(s): {total} ships by {len(board)} {"person" if len(board) == 1 else "people"} across {len(repos)} repositories. Generated {made}.
A ship is a feat/fix/perf commit, a tagged release or a merged pull request.</div>
<h2>Leaderboard</h2><table><tr><th class=n>#</th><th>Person</th><th class=n>Ships</th><th></th><th class=n>Active days</th>
<th class=n>Commits</th></tr>{rows or "<tr><td colspan=6>No commits in this period.</td></tr>"}</table>
<h2>Team ships per week</h2>{bars or "<p class=sub>No ships yet.</p>"}</main></body></html>
"""

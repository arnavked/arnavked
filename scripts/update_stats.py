#!/usr/bin/env python3
"""Generate assets/stats.svg (terminal-style GitHub stats card) from live GitHub data.

Needs only the Python standard library.
  python scripts/update_stats.py --user YOUR_LOGIN        # uses GH_TOKEN / GITHUB_TOKEN
  python scripts/update_stats.py --demo                   # sample data, no network
"""
import argparse, datetime as dt, json, os, sys, urllib.request
from collections import Counter
from html import escape

API = "https://api.github.com/graphql"

# ----------------------------------------------------------------- data
def gql(query, variables, token):
    req = urllib.request.Request(
        API,
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={"Authorization": f"bearer {token}", "Content-Type": "application/json",
                 "User-Agent": "profile-stats-card"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.load(r)
    if "errors" in data:
        raise RuntimeError(data["errors"])
    return data["data"]

REPOS_Q = """
query($login:String!){
  user(login:$login){
    createdAt
    repositories(first:100, ownerAffiliations:OWNER, isFork:false, privacy:PUBLIC,
                 orderBy:{field:PUSHED_AT, direction:DESC}){
      nodes{
        stargazerCount isArchived
        languages(first:10, orderBy:{field:SIZE, direction:DESC}){ edges{ size node{ name color } } }
        repositoryTopics(first:12){ nodes{ topic{ name } } }
      }
    }
  }
}"""

CAL_Q = """
query($login:String!, $from:DateTime!, $to:DateTime!){
  user(login:$login){
    contributionsCollection(from:$from, to:$to){
      contributionCalendar{ weeks{ contributionDays{ date contributionCount } } }
    }
  }
}"""

def fetch(login, token, exclude):
    u = gql(REPOS_Q, {"login": login}, token)["user"]
    created = dt.datetime.fromisoformat(u["createdAt"].replace("Z", "+00:00"))
    repos = [r for r in u["repositories"]["nodes"] if not r["isArchived"]]

    langs, colors, topics = Counter(), {}, Counter()
    for r in repos:
        for e in r["languages"]["edges"]:
            n = e["node"]["name"]
            if n in exclude:
                continue
            langs[n] += e["size"]
            colors[n] = e["node"]["color"] or "#8b949e"
        for t in r["repositoryTopics"]["nodes"]:
            topics[t["topic"]["name"]] += 1
    total_bytes = sum(langs.values()) or 1
    lang_list = [(n, colors[n], 100 * b / total_bytes) for n, b in langs.most_common()]

    # contribution calendar, one query per year (API limit: 1 year per query)
    now = dt.datetime.now(dt.timezone.utc)
    days = {}
    for year in range(created.year, now.year + 1):
        start = max(created, dt.datetime(year, 1, 1, tzinfo=dt.timezone.utc))
        end = min(now, dt.datetime(year, 12, 31, 23, 59, 59, tzinfo=dt.timezone.utc))
        d = gql(CAL_Q, {"login": login, "from": start.strftime("%Y-%m-%dT%H:%M:%SZ"),
                        "to": end.strftime("%Y-%m-%dT%H:%M:%SZ")}, token)
        for w in d["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]:
            for day in w["contributionDays"]:
                days[dt.date.fromisoformat(day["date"])] = day["contributionCount"]
    return dict(created=created.date(), days=days, langs=lang_list, topics=topics.most_common(),
                repos=len(repos), stars=sum(r["stargazerCount"] for r in repos))

def streaks(days, today):
    ds = sorted(days)
    longest, run, run_start, best = 0, 0, None, (None, None)
    for d in ds:
        if days[d] > 0:
            if run == 0:
                run_start = d
            run += 1
            if run > longest:
                longest, best = run, (run_start, d)
        else:
            run = 0
    i = len(ds) - 1
    if i >= 0 and ds[i] == today and days[ds[i]] == 0:
        i -= 1  # today isn't over yet
    cur, end = 0, (ds[i] if i >= 0 else None)
    while i >= 0 and days[ds[i]] > 0:
        cur += 1
        i -= 1
    cur_start = ds[i + 1] if cur else None
    last_active = max((d for d in ds if days[d] > 0), default=None)
    return dict(total=sum(days.values()), cur=cur, cur_range=(cur_start, end if cur else None),
                longest=longest, longest_range=best, last_active=last_active)

# ----------------------------------------------------------------- drawing
CSS = """
    text{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,"Liberation Mono",monospace;font-size:14px;fill:#c9d1d9}
    .dim{fill:#6e7681}.bold{font-weight:700;fill:#f0f6fc}.ok{fill:#3fb950}.blue{fill:#58a6ff}
    .big{font-size:32px;font-weight:700;fill:#f0f6fc}.orange{fill:#f78166}
    .prompt{fill:#3fb950;font-weight:700}
    .cursor{fill:#3fb950;animation:blink 1s steps(1) infinite}@keyframes blink{50%{opacity:0}}
    .l{animation:show .01s backwards}@keyframes show{from{opacity:0}to{opacity:1}}
    .grow{transform-box:fill-box;transform-origin:left center;animation:grow 1s ease-out backwards}
    @keyframes grow{from{transform:scaleX(0)}to{transform:scaleX(1)}}
"""

def fd(d):  # "Dec 9"
    return f"{d:%b} {d.day}"

def draw(login, s, updated):
    W = 760
    o = []
    def t(x, y, d, body, cls="", extra="", style=""):
        o.append(f'<text x="{x}" y="{y}" class="l {cls}" style="animation-delay:{d:.2f}s;{style}" xml:space="preserve" {extra}>{body}</text>')
    P = lambda cmd: f'<tspan class="prompt">{escape(login)}@github</tspan><tspan class="dim">:</tspan><tspan class="blue">~</tspan><tspan class="dim">$</tspan> {cmd}'
    st = s["streak"]

    t(24, 70, 0.1, P(f"./stats --user {escape(login)}"))
    t(736, 70, 0.1, f'{s["repos"]} public repos · {s["stars"]} ★', "dim", 'text-anchor="end"', "font-size:12px")

    # three tiles
    cols = [127, 380, 633]
    o.append('<line x1="253" y1="96" x2="253" y2="218" stroke="#30363d"/><line x1="507" y1="96" x2="507" y2="218" stroke="#30363d"/>')
    o.append('<circle cx="380" cy="128" r="34" fill="none" stroke="#f78166" stroke-width="4"/>')
    cur_sub = (f'{fd(st["cur_range"][0])} - {fd(st["cur_range"][1])}' if st["cur"]
               else (f'last: {fd(st["last_active"])}' if st["last_active"] else "no contributions yet"))
    lng = st["longest_range"]
    lng_sub = f"{fd(lng[0])} - {fd(lng[1])}" if lng[0] else "-"
    tiles = [
        (st["total"], "Total Contributions", f'{s["created"]:%b} {s["created"].day}, {s["created"].year} - Present', ""),
        (st["cur"], "Current Streak", cur_sub, "orange"),
        (st["longest"], "Longest Streak", lng_sub, ""),
    ]
    for i, (num, label, sub, c) in enumerate(tiles):
        d = 0.3 + 0.2 * i
        t(cols[i], 140, d, f"{num:,}", f"big {c}", 'text-anchor="middle"')
        t(cols[i], 190, d, label, f"bold {c}", 'text-anchor="middle"')
        t(cols[i], 210, d, sub, "dim", 'text-anchor="middle"', "font-size:12px")

    # languages
    langs = s["langs"][:6]
    y = 256
    t(24, y, 1.0, P(f"./languages --top {max(len(langs),1)}"))
    y += 30
    top = langs[0][2] if langs else 1
    for i, (name, color, pct) in enumerate(langs):
        d = 1.2 + 0.15 * i
        t(24, y, d, escape(name), "bold")
        o.append(f'<rect x="170" y="{y-11}" width="400" height="12" rx="3" fill="#21262d"/>')
        o.append(f'<rect x="170" y="{y-11}" width="{400*pct/top:.1f}" height="12" rx="3" fill="{escape(color)}" '
                 f'class="grow" style="animation-delay:{d:.2f}s"/>')
        t(590, y, d, f"{pct:4.1f}%", "dim")
        y += 26
    if not langs:
        t(24, y, 1.2, "no language data yet", "dim"); y += 26

    # tools (repo topics)
    y += 14
    t(24, y, 2.2, P("./tools --from-topics"))
    y += 18
    x = 24
    topics = s["topics"][:18]
    if not topics:
        y += 14
        t(24, y, 2.4, "add topics to your repos (Settings → About → Topics) and they show up here", "dim")
        y += 10
    for i, (name, _) in enumerate(topics):
        w = len(name) * 7.4 + 24
        if x + w > W - 24:
            x, y = 24, y + 34
        o.append(f'<g class="l" style="animation-delay:{2.4+0.05*i:.2f}s"><rect x="{x}" y="{y}" width="{w:.0f}" height="24" rx="12" fill="#161b22" stroke="#30363d"/>'
                 f'<text x="{x+12}" y="{y+16}" style="font-size:12px">{escape(name)}</text></g>')
        x += w + 8
    y += 30

    y += 34
    t(24, y, 3.2, f"last updated {updated:%Y-%m-%d} UTC · auto-generated by GitHub Actions ", "dim", "", "font-size:11px")
    H = y + 22
    head = f'''<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="GitHub stats for {escape(login)}">
<style>{CSS}</style>
<rect width="{W}" height="{H}" rx="12" fill="#0d1117"/>
<rect width="{W}" height="38" rx="12" fill="#161b22"/><rect y="26" width="{W}" height="12" fill="#161b22"/>
<circle cx="22" cy="19" r="6" fill="#ff5f56"/><circle cx="42" cy="19" r="6" fill="#ffbd2e"/><circle cx="62" cy="19" r="6" fill="#27c93f"/>
<text x="{W//2}" y="24" text-anchor="middle" class="dim" style="font-size:12px">{escape(login)}@github: ~ — stats.sh</text>
'''
    return head + "\n".join(o) + "\n</svg>\n"

# ----------------------------------------------------------------- main
def demo_data():
    import random
    random.seed(4)
    today = dt.datetime.now(dt.timezone.utc).date()
    start = today - dt.timedelta(days=800)
    days = {start + dt.timedelta(n): (random.choice([0, 0, 1, 2, 4, 7]) if n % 11 else 0) for n in range(801)}
    for n in range(1, 6):
        days[today - dt.timedelta(n)] = 3
    return dict(created=start, days=days, repos=14, stars=23,
                langs=[("Python", "#3572A5", 41.2), ("C++", "#f34b7d", 22.5), ("JavaScript", "#f1e05a", 14.8),
                       ("TypeScript", "#3178c6", 9.1), ("MATLAB", "#e16737", 7.0), ("Shell", "#89e051", 3.9)],
                topics=[(n, 1) for n in ["computer-vision", "pytorch", "opencv", "embedded", "stm32", "signal-processing",
                                         "pyqt6", "react", "nextjs", "tensorflow", "fpga", "latex"]])

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--user", default=os.environ.get("GH_USER"))
    ap.add_argument("--out", default="assets/stats.svg")
    ap.add_argument("--exclude", nargs="*", default=os.environ.get("EXCLUDE_LANGS", "").split(",") if os.environ.get("EXCLUDE_LANGS") else [],
                    help="languages to ignore, e.g. 'Jupyter Notebook' HTML")
    ap.add_argument("--demo", action="store_true")
    a = ap.parse_args()

    now = dt.datetime.now(dt.timezone.utc)
    if a.demo:
        s, login = demo_data(), a.user or "you"
    else:
        token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
        if not (a.user and token):
            sys.exit("need --user and a GH_TOKEN / GITHUB_TOKEN env var (or use --demo)")
        s, login = fetch(a.user, token, set(a.exclude)), a.user
    s["streak"] = streaks(s["days"], now.date())
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    open(a.out, "w", encoding="utf-8").write(draw(login, s, now))
    print("wrote", a.out)

if __name__ == "__main__":
    main()

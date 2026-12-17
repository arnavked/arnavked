#!/usr/bin/env python3
"""Build the whole profile (cards, buttons, README) from profile.json + live GitHub data.

  python scripts/update_stats.py                 # uses GH_TOKEN / GITHUB_TOKEN
  python scripts/update_stats.py --demo          # sample data, no network
Edit profile.json (text, links); never edit README.md or assets/*.svg by hand.
Standard library only.
"""
import argparse, datetime as dt, json, os, re, sys, textwrap, urllib.request
from collections import Counter
from html import escape

API = "https://api.github.com/graphql"
CW = 7.2   # char width at 12px mono, scaled below

# ================================================================ GitHub data
def gql(query, variables, token):
    req = urllib.request.Request(API, data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={"Authorization": f"bearer {token}", "Content-Type": "application/json", "User-Agent": "profile-builder"})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.load(r)
    if "errors" in data:
        raise RuntimeError(data["errors"])
    return data["data"]

REPOS_Q = """
query($login:String!){ user(login:$login){
  createdAt followers{totalCount} following{totalCount}
  repositories(first:100, ownerAffiliations:OWNER, isFork:false, privacy:PUBLIC, orderBy:{field:PUSHED_AT, direction:DESC}){
    nodes{ stargazerCount isArchived
      languages(first:10, orderBy:{field:SIZE, direction:DESC}){ edges{ size node{ name color } } }
      repositoryTopics(first:12){ nodes{ topic{ name } } } } } } }"""
CAL_Q = """
query($login:String!, $from:DateTime!, $to:DateTime!){ user(login:$login){
  contributionsCollection(from:$from, to:$to){ contributionCalendar{ weeks{ contributionDays{ date contributionCount } } } } } }"""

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
            langs[n] += e["size"]; colors[n] = e["node"]["color"] or "#8b949e"
        for t in r["repositoryTopics"]["nodes"]:
            topics[t["topic"]["name"]] += 1
    tb = sum(langs.values()) or 1
    now = dt.datetime.now(dt.timezone.utc)
    days = {}
    for year in range(created.year, now.year + 1):
        a = max(created, dt.datetime(year, 1, 1, tzinfo=dt.timezone.utc))
        b = min(now, dt.datetime(year, 12, 31, 23, 59, 59, tzinfo=dt.timezone.utc))
        d = gql(CAL_Q, {"login": login, "from": a.strftime("%Y-%m-%dT%H:%M:%SZ"), "to": b.strftime("%Y-%m-%dT%H:%M:%SZ")}, token)
        for w in d["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]:
            for x in w["contributionDays"]:
                days[dt.date.fromisoformat(x["date"])] = x["contributionCount"]
    return dict(created=created.date(), days=days, langs=[(n, colors[n], 100 * b / tb) for n, b in langs.most_common()],
                topics=topics.most_common(), repos=len(repos), stars=sum(r["stargazerCount"] for r in repos),
                followers=u["followers"]["totalCount"], following=u["following"]["totalCount"])

def demo_data():
    import random; random.seed(4)
    today = dt.datetime.now(dt.timezone.utc).date(); start = today - dt.timedelta(days=800)
    days = {start + dt.timedelta(n): (random.choice([0, 0, 1, 2, 4, 7]) if n % 11 else 0) for n in range(801)}
    for n in range(1, 6): days[today - dt.timedelta(n)] = 3
    return dict(created=start, days=days, repos=14, stars=3, followers=1, following=2,
        langs=[("Python", "#3572A5", 41.2), ("TypeScript", "#3178c6", 22.5), ("JavaScript", "#f1e05a", 14.8), ("CSS", "#663399", 9.1), ("HTML", "#e34c26", 7.0), ("Shell", "#89e051", 3.9)],
        topics=[(n, 1) for n in ["computer-vision", "pytorch", "opencv", "embedded", "signal-processing", "react", "nextjs", "tensorflow"]])

def streaks(days, today):
    ds = sorted(days); longest, run, rs, best = 0, 0, None, (None, None)
    for d in ds:
        if days[d] > 0:
            if run == 0: rs = d
            run += 1
            if run > longest: longest, best = run, (rs, d)
        else: run = 0
    i = len(ds) - 1
    if i >= 0 and ds[i] == today and days[ds[i]] == 0: i -= 1
    end = ds[i] if i >= 0 else None; cur = 0
    while i >= 0 and days[ds[i]] > 0: cur += 1; i -= 1
    return dict(total=sum(days.values()), cur=cur, cur_range=(ds[i + 1] if cur else None, end if cur else None),
                longest=longest, longest_range=best, last_active=max((d for d in ds if days[d] > 0), default=None))

# ================================================================ SVG kit (one style for everything)
CSS = """
 text{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,"Liberation Mono",monospace;font-size:14px;fill:#c9d1d9}
 .dim{fill:#6e7681}.bold{font-weight:700;fill:#f0f6fc}.ok{fill:#3fb950}.warn{fill:#d29922}.fail{fill:#f85149}
 .blue{fill:#58a6ff}.purple{fill:#bc8cff}.orange{fill:#f78166}.prompt{fill:#3fb950;font-weight:700}
 .big{font-size:32px;font-weight:700;fill:#f0f6fc}
 .cursor{fill:#3fb950;animation:blink 1s steps(1) infinite}@keyframes blink{50%{opacity:0}}
 .l{animation:show .01s backwards}@keyframes show{from{opacity:0}to{opacity:1}}
 .grow{transform-box:fill-box;transform-origin:left center;animation:grow 1s ease-out backwards}
 .ring{animation:ring 1.2s ease-out backwards}@keyframes ring{from{stroke-dasharray:0 999}to{stroke-dasharray:var(--c) 999}}
 @keyframes grow{from{transform:scaleX(0)}to{transform:scaleX(1)}}
"""
def T(x, y, body, cls="", d=0.0, attrs="", style=""):
    anim = f"animation-delay:{d:.2f}s;" if d else ""
    return f'<text x="{x}" y="{y}" class="l {cls}" style="{anim}{style}" xml:space="preserve" {attrs}>{body}</text>'

def P(host, cmd):
    return f'<tspan class="prompt">{escape(host)}</tspan><tspan class="dim">:</tspan><tspan class="blue">~</tspan><tspan class="dim">$</tspan> {cmd}'

def window(W, H, title, body, aria, extra_css="", r=12, bar=38, left_title=False):
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="{escape(aria)}">
<style>{CSS}{extra_css}</style>
<rect width="{W}" height="{H}" rx="{r}" fill="#0d1117"/>
<rect width="{W}" height="{bar}" rx="{r}" fill="#161b22"/><rect y="{bar-12}" width="{W}" height="12" fill="#161b22"/>
<circle cx="22" cy="{bar//2}" r="6" fill="#ff5f56"/><circle cx="42" cy="{bar//2}" r="6" fill="#ffbd2e"/><circle cx="62" cy="{bar//2}" r="6" fill="#27c93f"/>
<text x="{76 if left_title else W//2}" y="{bar//2+5}" text-anchor="{'start' if left_title else 'middle'}" class="dim" style="font-size:12px">{escape(title)}</text>
{body}
</svg>
'''

def fd(d): return f"{d:%b} {d.day}"
def host(cfg): return f'{cfg["login"]}@github'

# ---- pixel-art animated hero
FONT = {
 "A":"01110 10001 10001 11111 10001 10001 10001","B":"11110 10001 10001 11110 10001 10001 11110","C":"01110 10001 10000 10000 10000 10001 01110",
 "D":"11110 10001 10001 10001 10001 10001 11110","E":"11111 10000 10000 11110 10000 10000 11111","F":"11111 10000 10000 11110 10000 10000 10000",
 "G":"01110 10001 10000 10111 10001 10001 01111","H":"10001 10001 10001 11111 10001 10001 10001","I":"01110 00100 00100 00100 00100 00100 01110",
 "J":"00111 00010 00010 00010 00010 10010 01100","K":"10001 10010 10100 11000 10100 10010 10001","L":"10000 10000 10000 10000 10000 10000 11111",
 "M":"10001 11011 10101 10101 10001 10001 10001","N":"10001 11001 10101 10011 10001 10001 10001","O":"01110 10001 10001 10001 10001 10001 01110",
 "P":"11110 10001 10001 11110 10000 10000 10000","Q":"01110 10001 10001 10001 10101 10010 01101","R":"11110 10001 10001 11110 10100 10010 10001",
 "S":"01111 10000 10000 01110 00001 00001 11110","T":"11111 00100 00100 00100 00100 00100 00100","U":"10001 10001 10001 10001 10001 10001 01110",
 "V":"10001 10001 10001 10001 10001 01010 00100","W":"10001 10001 10001 10101 10101 11011 10001","X":"10001 10001 01010 00100 01010 10001 10001",
 "Y":"10001 10001 01010 00100 00100 00100 00100","Z":"11111 00001 00010 00100 01000 10000 11111"}

def pix_text(text, x, y, sc, fill, extra=""):
    out, cx = [], x
    for ch in text.upper():
        g = FONT.get(ch)
        if g:
            for r, row in enumerate(g.split()):
                c = 0
                while c < 5:
                    if row[c] == "1":
                        e = c
                        while e < 5 and row[e] == "1": e += 1
                        out.append(f'<rect x="{cx+c*sc}" y="{y+r*sc}" width="{(e-c)*sc}" height="{sc}"/>'); c = e
                    else: c += 1
        cx += 6 * sc
    return f'<g fill="{fill}" {extra}>{"".join(out)}</g>', cx

def hero(cfg):
    """Graph-paper banner: the name in plotter-style pixels over a scrolling EEG trace with one event."""
    import math, random
    W, H, N, CW = 760, 300, 190, 4            # N columns of CW px = one 760px tile
    PAPER, MINOR, MAJOR, INK, MARK = "#e9eef2", "#d5dde5", "#b7c4d1", "#16202e", "#c8372d"
    rnd = random.Random(11)
    ys, prev, ink, mark = [], None, [], []
    for i in range(N):
        v = 14 * math.sin(2 * math.pi * 3 * i / N) + 9 * math.sin(2 * math.pi * 11 * i / N + 1) + 4 * math.sin(2 * math.pi * 29 * i / N) + rnd.uniform(-3, 3)
        if 118 <= i <= 146:                    # the event: fast, growing oscillation
            v += 34 * (1 - abs(i - 132) / 15) * math.sin(i * 1.9)
        y = round(v / CW) * CW
        ys.append(y)
    for i, y in enumerate(ys):
        p = ys[i - 1]                          # i-1 wraps to the last column, so the tile joins seamlessly
        top, h = min(p, y), abs(p - y) + CW
        (mark if 118 <= i <= 146 else ink).append(f'<rect x="{i*CW}" y="{top}" width="{CW}" height="{h}"/>')
    tile = f'<g fill="{INK}">{"".join(ink)}</g><g fill="{MARK}">{"".join(mark)}</g>'
    name, _ = pix_text(cfg["name"], 40, 40, 7, INK)
    css = ('.hero text{font-family:-apple-system,"Segoe UI",Helvetica,Arial,sans-serif}'
           '.trace{animation:scroll 28s linear infinite}@keyframes scroll{to{transform:translateX(-760px)}}'
           '@media (prefers-reduced-motion:reduce){.trace{animation:none}}')
    defs = (f'<pattern id="mi" width="16" height="16" patternUnits="userSpaceOnUse"><path d="M16 0H0V16" fill="none" stroke="{MINOR}" stroke-width="1"/></pattern>'
            f'<pattern id="ma" width="80" height="80" patternUnits="userSpaceOnUse"><rect width="80" height="80" fill="url(#mi)"/><path d="M80 0H0V80" fill="none" stroke="{MAJOR}" stroke-width="1.5"/></pattern>')
    body = (f'<rect width="{W}" height="{H}" fill="{PAPER}"/><rect width="{W}" height="{H}" fill="url(#ma)"/>'
            f'<g shape-rendering="crispEdges">{name}</g>'
            f'<text x="40" y="122" style="font-size:18px;fill:{INK}">{escape(cfg["pitch"])}</text>'
            f'<g shape-rendering="crispEdges" transform="translate(0,216)"><g class="trace">{tile}<g transform="translate(760,0)">{tile}</g></g></g>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="{escape(cfg["name"])}. {escape(cfg["pitch"])}" class="hero">'
            f'<style>{css}</style><defs>{defs}<clipPath id="c"><rect width="{W}" height="{H}" rx="6"/></clipPath></defs><g clip-path="url(#c)">{body}</g></svg>\n')

# ---- merged about + stats card
def about(cfg, s, updated):
    W, h, st, o = 760, cfg["login"] + "@github", s["streak"], []
    o.append(T(24, 70, P(h, "whoami"), "", .1))
    o.append(T(736, 70, f'{s["repos"]} public repos · {s["stars"]} ★ · {s["followers"]} follower{"" if s["followers"]==1 else "s"}', "dim", .1, 'text-anchor="end"', "font-size:12px"))
    o.append(T(24, 98, f'<tspan class="bold">{escape(cfg["name"])}</tspan><tspan class="dim"> · @{escape(cfg["login"])}</tspan>', "", .3))
    y = 122
    for line in textwrap.wrap(cfg["about"], 90):
        o.append(T(24, y, escape(line), "", .5)); y += 22
    ty = y + 18                                   # ring block top
    cur_sub = (f'{fd(st["cur_range"][0])} - {fd(st["cur_range"][1])}' if st["cur"] else (f'last: {fd(st["last_active"])}' if st["last_active"] else "no contributions yet"))
    lg = st["longest_range"]
    R, C = 40, 2 * 3.14159265 * 40
    tiles = [(st["total"], "Contributions", f'since {s["created"]:%b %Y}', "#58a6ff", 1.0),
             (st["cur"], "Current Streak", cur_sub, "#f78166", (st["cur"] / st["longest"]) if st["longest"] else 0),
             (st["longest"], "Longest Streak", f"{fd(lg[0])} - {fd(lg[1])}" if lg[0] else "-", "#bc8cff", 1.0)]
    for i, (num, label, sub, col, frac) in enumerate(tiles):
        cx, cy, d = [127, 380, 633][i], ty + 46, .7 + .2 * i
        frac = max(0.0, min(1.0, frac))
        o.append(f'<circle cx="{cx}" cy="{cy}" r="{R}" fill="none" stroke="#21262d" stroke-width="7"/>')
        if frac > 0:
            o.append(f'<circle cx="{cx}" cy="{cy}" r="{R}" fill="none" stroke="{col}" stroke-width="7" stroke-linecap="round" stroke-dasharray="{C*frac:.1f} {C:.1f}" transform="rotate(-90 {cx} {cy})" class="ring" style="animation-delay:{d:.2f}s;--c:{C*frac:.1f}"/>')
        o.append(T(cx, cy + 9, f"{num:,}", "bold", d, 'text-anchor="middle"', f"font-size:{25 if len(f'{num:,}') < 5 else 20}px"))
        o.append(T(cx, ty + 118, label, "bold", d, 'text-anchor="middle"', f"fill:{col}"))
        o.append(T(cx, ty + 136, sub, "dim", d, 'text-anchor="middle"', "font-size:12px"))
    y = ty + 176
    o.append(T(24, y, "TOP LANGUAGES", "dim", 1.3, "", "font-size:11px;letter-spacing:2px"))
    o.append(T(410, y, "TOOLBOX", "dim", 1.3, "", "font-size:11px;letter-spacing:2px"))
    langs, ly = s["langs"][:5], y + 26
    top = langs[0][2] if langs else 1
    for i, (name, color, pct) in enumerate(langs):
        d = 1.4 + .12 * i
        o.append(T(24, ly, escape(trunc(name, 12)), "bold", d))
        o.append(f'<rect x="130" y="{ly-11}" width="180" height="12" rx="3" fill="#21262d"/><rect x="130" y="{ly-11}" width="{max(180*pct/top,3):.1f}" height="12" rx="3" fill="{escape(color)}" class="grow" style="animation-delay:{d:.2f}s"/>')
        o.append(T(320, ly, f"{pct:4.1f}%", "dim", d, "", "font-size:12px")); ly += 26
    cx, cy = 410, y + 12
    for i, (name, _) in enumerate(s["topics"][:12]):
        w = len(name) * 7.4 + 24
        if cx + w > W - 24: cx, cy = 410, cy + 32
        o.append(f'<g class="l" style="animation-delay:{1.6+.05*i:.2f}s"><rect x="{cx:.0f}" y="{cy}" width="{w:.0f}" height="24" rx="12" fill="#161b22" stroke="#30363d"/><text x="{cx+12:.0f}" y="{cy+16}" style="font-size:12px">{escape(name)}</text></g>')
        cx += w + 8
    if not s["topics"]:
        o.append(T(410, y + 30, "add Topics to your repos", "dim", 1.6, "", "font-size:12px"))
    y = max(ly, cy + 40) + 8
    o.append(T(24, y, f"updated {updated:%Y-%m-%d} UTC · auto-generated by GitHub Actions", "dim", 2.2, "", "font-size:11px"))
    return window(W, y + 22, f"{h}: ~ — about", "\n".join(o), f'About and GitHub stats for {cfg["login"]}')

# ---- helpers
def slug(s): return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")
def trunc(s, n): return s if len(s) <= n else s[:n-1] + "…"

# ================================================================ README
def readme(cfg):
    login = cfg["login"]; by = {p["repo"]: p for p in cfg["projects"]}
    work = "\n".join(f'- **[{p.get("title", p["repo"]).replace("-", " ")}](https://github.com/{login}/{p["repo"]})**: {p["desc"]} <sub>{p["stack"]}</sub>'
                     for p in (by[r] for r in cfg["selected"]))
    li = cfg["linkedin"]["url"]
    return f"""<!-- Generated by scripts/update_stats.py from profile.json. Edit profile.json, not this file. -->
<img src="assets/hero.svg" alt="{escape(cfg["name"])}. {escape(cfg["pitch"])}" width="100%">

[LinkedIn]({li}) · [Email](mailto:{cfg["email"]}) · {escape(cfg["location"])}

### Selected work

{work}

More in the pinned repositories below.

### Tools

{escape(", ".join(cfg["skills"]))}

<img src="assets/about.svg" alt="GitHub activity" width="100%">
"""

# ================================================================ main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="profile.json"); ap.add_argument("--root", default=".")
    ap.add_argument("--user"); ap.add_argument("--demo", action="store_true")
    ap.add_argument("--exclude", nargs="*", default=[x for x in os.environ.get("EXCLUDE_LANGS", "").split(",") if x])
    a = ap.parse_args()
    cfg = json.load(open(os.path.join(a.root, a.config), encoding="utf-8"))
    if a.user: cfg["login"] = a.user
    now = dt.datetime.now(dt.timezone.utc)
    if a.demo: s = demo_data()
    else:
        tok = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
        if not tok: sys.exit("set GH_TOKEN / GITHUB_TOKEN (or use --demo)")
        s = fetch(cfg["login"], tok, set(a.exclude))
    s["streak"] = streaks(s["days"], now.date())

    def w(path, text):
        full = os.path.join(a.root, path); os.makedirs(os.path.dirname(full), exist_ok=True)
        open(full, "w", encoding="utf-8").write(text)
    w("assets/hero.svg", hero(cfg)); w("assets/about.svg", about(cfg, s, now))
    w("README.md", readme(cfg))
    print("built profile")

if __name__ == "__main__":
    main()

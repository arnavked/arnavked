#!/usr/bin/env python3
"""Build the whole profile (cards, buttons, README) from profile.json + live GitHub data.

  python scripts/update_stats.py                 # uses GH_TOKEN / GITHUB_TOKEN
  python scripts/update_stats.py --demo          # sample data, no network
Edit profile.json (text, projects, links); never edit README.md or assets/*.svg by hand.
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

def sprite(rows, pal, sc):
    out = []
    for r, row in enumerate(rows):
        for c, k in enumerate(row):
            if k in pal: out.append(f'<rect x="{c*sc}" y="{r*sc}" width="{sc}" height="{sc}" fill="{pal[k]}"/>')
    return "".join(out)

def hero(cfg):
    W, H, G = 760, 372, 208          # canvas, ground line
    name = cfg["name"]
    css = ('.hero text{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace}'
           '.tw{animation:tw 2.4s steps(1) infinite}@keyframes tw{50%{opacity:.15}}'
           '.cl{animation:cl 48s linear infinite}@keyframes cl{from{transform:translateX(0)}to{transform:translateX(-900px)}}'
           '.gr{animation:gr .8s linear infinite}@keyframes gr{to{transform:translateX(-40px)}}'
           '.coin{animation:coin 5s linear infinite}@keyframes coin{0%{transform:translateX(0);opacity:1}88%{transform:translateX(-600px);opacity:1}100%{transform:translateX(-640px);opacity:0}}'
           '.fa{animation:fa .4s steps(1) infinite}.fb{animation:fb .4s steps(1) infinite}'
           '@keyframes fa{0%{opacity:1}50%{opacity:0}}@keyframes fb{0%{opacity:0}50%{opacity:1}}'
           '.bob{animation:bob .4s steps(1) infinite}@keyframes bob{0%{transform:translateY(0)}50%{transform:translateY(-4px)}}'
           '.cur{animation:blink 1s steps(1) infinite}.pop{animation:show .01s backwards}')
    o = [f'<rect width="{W}" height="{H}" fill="#0b1020"/>', f'<rect y="120" width="{W}" height="{G-120}" fill="#0f1730"/>', f'<rect y="170" width="{W}" height="{G-170}" fill="#131d3a"/>']
    # stars
    for i, (x, y) in enumerate([(30,20),(120,60),(250,16),(330,70),(470,24),(560,58),(640,14),(720,72),(690,110),(400,100),(180,104),(60,130)]):
        o.append(f'<rect class="tw" x="{x}" y="{y}" width="3" height="3" fill="#cdd9ff" style="animation-delay:{(i*0.37)%2.4:.2f}s"/>')
    # clouds (blocky, slow parallax)
    cloud = lambda: '<rect x="0" y="8" width="64" height="12"/><rect x="8" y="0" width="32" height="8"/><rect x="40" y="4" width="16" height="4"/>'
    for i, (x, y) in enumerate([(100, 96), (520, 130), (860, 90), (1200, 140)]):
        o.append(f'<g class="cl" style="animation-delay:{-12*i}s" fill="#18234a"><g transform="translate({x},{y})">{cloud()}</g></g>')
    # name
    shadow, _ = pix_text(name, 44, 52, 6, "#3b2a8a")
    txt, endx = pix_text(name, 40, 48, 6, "url(#pg)", 'class="pop" style="animation-delay:.2s"')
    o.append(f'<g shape-rendering="crispEdges">{shadow}{txt}<rect class="cur" x="{endx+6}" y="48" width="18" height="42" fill="#3fb950"/></g>')
    o.append(f'<text x="40" y="28" style="font-size:12px;letter-spacing:3px;fill:#8b9bd0">PLAYER 1 · {escape(cfg["tagline"]).upper()} · {escape(cfg["location"]).upper()}</text>')
    o.append(f'<text x="40" y="124" style="font-size:17px;font-weight:700;fill:#f0f6fc" class="pop">{escape(cfg["role"])}</text>')
    o.append(f'<text x="40" y="148" style="font-size:13px;fill:#9aa7cf" class="pop">{escape(cfg["pitch"])}</text>')
    # ground
    o.append(f'<g shape-rendering="crispEdges"><rect y="{G}" width="{W}" height="{H-G}" fill="#1a1426"/><rect y="{G}" width="{W}" height="8" fill="#3fb950"/><rect y="{G+8}" width="{W}" height="4" fill="#2a7a3a"/>')
    o.append('<g class="gr" fill="#56d364">' + "".join(f'<rect x="{x}" y="{G-4}" width="4" height="4"/><rect x="{x+4}" y="{G-8}" width="4" height="8"/>' for x in range(0, W + 80, 40)) + '</g>')
    # coins collected by runner
    coin = sprite([".yyy.","yyyyy","yyYyy","yyyyy",".yyy."], {"y": "#ffd23f", "Y": "#c99a00"}, 4)
    for i in range(4):
        o.append(f'<g class="coin" style="animation-delay:{-1.25*i:.2f}s"><g transform="translate(800,{G-34})">{coin}</g></g>')
    # runner
    pal = {"h": "#bc8cff", "s": "#ffd2a6", "e": "#1b1f2a", "b": "#58a6ff", "l": "#e6edf3", "k": "#7d8590"}
    top = ["..hhhh..", ".hhhhhh.", ".hssssh.", ".sesses.", "..ssss..", ".bbbbbb.", "sbbbbbbs", ".bbbbbb."]
    fa = sprite(top + ["..l..l..", ".kk..kk."], pal, 5); fb = sprite(top + ["...ll...", "...kk..."], pal, 5)
    o.append(f'<g class="bob"><g transform="translate(70,{G-50})"><g class="fa">{fa}</g><g class="fb">{fb}</g></g></g>')
    o.append('</g>')
    # highlight tiles (underground)
    tw, y0, gap = (W - 80 - 2 * 14) / 3, G + 24, 14
    for i, hl in enumerate(cfg["highlights"][:3]):
        x = 40 + i * (tw + gap); col = hl.get("color", "#58a6ff")
        o.append(f'<g class="pop" style="animation-delay:{.6+.2*i:.2f}s" shape-rendering="crispEdges"><rect x="{x:.0f}" y="{y0}" width="{tw:.0f}" height="88" fill="#0d1117" stroke="{col}" stroke-width="2"/><rect x="{x:.0f}" y="{y0}" width="{tw:.0f}" height="4" fill="{col}"/></g>')
        o.append(f'<text x="{x+14:.0f}" y="{y0+26}" style="font-size:13px;font-weight:700;fill:#f0f6fc" class="pop">{escape(hl["title"])}</text>')
        for j, ln in enumerate(textwrap.wrap(hl["text"], 30)[:3]):
            o.append(f'<text x="{x+14:.0f}" y="{y0+44+j*14}" style="font-size:11px;fill:#8b949e" class="pop">{escape(ln)}</text>')
    x, y = 40, H - 38
    for i, chip in enumerate(cfg["skills"]):
        w = len(chip) * 7.4 + 20
        o.append(f'<g class="pop" style="animation-delay:{1.2+.06*i:.2f}s"><rect x="{x:.0f}" y="{y}" width="{w:.0f}" height="22" fill="#0d1117" stroke="#3d444d" stroke-width="2" shape-rendering="crispEdges"/><text x="{x+10:.0f}" y="{y+15}" style="font-size:12px">{escape(chip)}</text></g>')
        x += w + 8
    o.append(f'<text x="{W-40}" y="{H-22}" text-anchor="end" style="font-size:12px;fill:#d29922">▲ learning: {escape(cfg["learning"])}</text>')
    defs = '<defs><linearGradient id="pg" gradientUnits="userSpaceOnUse" x1="40" x2="480"><stop offset="0" stop-color="#58a6ff"/><stop offset=".55" stop-color="#bc8cff"/><stop offset="1" stop-color="#f78166"/></linearGradient><clipPath id="c"><rect width="%d" height="%d" rx="12"/></clipPath></defs>' % (W, H)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="{escape(name)} — {escape(cfg["role"])}" class="hero"><style>{CSS}{css}</style>{defs}'
            f'<g clip-path="url(#c)">{"".join(o)}</g><rect x=".5" y=".5" width="{W-1}" height="{H-1}" rx="12" fill="none" stroke="#30363d"/></svg>\n')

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

# ---- projects header + cards
def slug(s): return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")
def trunc(s, n): return s if len(s) <= n else s[:n-1] + "…"

def project_card(p):
    W, H = 380, 164
    lines = textwrap.wrap(p["desc"], 45)
    if len(lines) > 3: lines = lines[:3]; lines[-1] = trunc(lines[-1], 43) + "…" if not lines[-1].endswith("…") else lines[-1]
    o = [T(20, 56, escape(trunc(p.get("title", p["repo"]), 30)), "bold", 0, "", "font-size:15px"), T(W - 20, 56, "↗", "dim", 0, 'text-anchor="end"')]
    for i, ln in enumerate(lines): o.append(T(20, 80 + i * 18, escape(ln), "", 0, "", "font-size:12px"))
    x, y = 20, H - 36
    for chip in [c.strip() for c in p["stack"].split(",")]:
        w = len(chip) * 6.7 + 18
        if x + w > W - 16: break
        o.append(f'<rect x="{x}" y="{y}" width="{w:.0f}" height="20" rx="10" fill="#161b22" stroke="#30363d"/><text x="{x+9}" y="{y+14}" style="font-size:11px">{escape(chip)}</text>')
        x += w + 6
    return window(W, H, f'~/projects/{trunc(p["repo"], 34)}', "\n".join(o), p["repo"], r=10, bar=30, left_title=True)

def featured_card(p, accent):
    W, H = 250, 200
    lines = textwrap.wrap(p["desc"], 29)[:4]
    o = [f'<rect x="1" y="1" width="{W-2}" height="{H-2}" rx="10" fill="#0d1117" stroke="#30363d"/><rect x="1" y="1" width="{W-2}" height="4" rx="2" fill="{accent}"/>',
         T(18, 34, "★ FEATURED", "dim", 0, "", "font-size:10px;letter-spacing:2px"),
         T(18, 62, escape(trunc(p.get("title", p["repo"]), 20)), "bold", 0, "", "font-size:17px")]
    for i, ln in enumerate(lines): o.append(T(18, 88 + i * 18, escape(ln), "", 0, "", "font-size:12px;fill:#8b949e"))
    x, y = 18, H - 36
    for chip in [c.strip() for c in p["stack"].split(",")]:
        w = len(chip) * 6.7 + 18
        if x + w > W - 14: break
        o.append(f'<rect x="{x}" y="{y}" width="{w:.0f}" height="20" rx="10" fill="#161b22" stroke="#30363d"/><text x="{x+9}" y="{y+14}" style="font-size:11px">{escape(chip)}</text>')
        x += w + 6
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="{escape(p["repo"])}"><style>{CSS}</style>' + "\n".join(o) + '</svg>\n')

# ---- buttons
def button(label, primary=False):
    w = int(len(label) * 8.6 + 40)
    stroke = "#3fb950" if primary else "#30363d"; fill = "#3fb950" if primary else "#c9d1d9"
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="40" viewBox="0 0 {w} 40" role="img" aria-label="{escape(label)}"><style>{CSS}</style>'
            f'<rect x="1" y="1" width="{w-2}" height="38" rx="8" fill="#0d1117" stroke="{stroke}" stroke-width="1.5"/>'
            f'<text x="{w//2}" y="25" text-anchor="middle" class="bold" style="fill:{fill}">{escape(label)}</text></svg>\n')

# ---- contact
def contact(cfg):
    h = cfg["login"] + "@github"
    rows = [("linkedin", cfg["linkedin"]["url"].replace("https://www.", "").replace("https://", "")), ("github", f'github.com/{cfg["login"]}'), ("email", cfg["email"])]
    o = [T(24, 70, P(h, "./contact --list"), "", .1)]
    for i, (k, v) in enumerate(rows): o.append(T(24, 98 + i * 24, f'<tspan class="dim">{k:<10}</tspan>{escape(v)}', "", .3 + .2 * i))
    return window(760, 98 + 3 * 24 + 18, f"{h}: ~ — contact.sh", "\n".join(o), "Contact")

# ================================================================ README
def readme(cfg):
    a = lambda href, img, alt, w="": f'<a href="{escape(href, quote=True)}"><img src="{img}" alt="{escape(alt, quote=True)}"{w}></a>'
    nav = " ".join([a("#about", "assets/nav_about.svg", "About"), a("#projects", "assets/nav_projects.svg", "Projects"), a("#contact", "assets/nav_contact.svg", "Contact")])
    feat = [p for p in cfg["projects"] if p["repo"] in cfg.get("featured", [])]
    rest = [p for p in cfg["projects"] if p not in feat]
    link = lambda p: p.get("link") or f'https://github.com/{cfg["login"]}/{p["repo"]}'
    featrow = "\n".join(a(link(p), f'assets/featured/{slug(p["repo"])}.svg', p["repo"], ' width="32%"') for p in feat)
    grid = "\n".join(a(link(p), f'assets/projects/{slug(p["repo"])}.svg', p["repo"], ' width="48%"') for p in rest)
    cbtn = " ".join([a(cfg["linkedin"]["url"], "assets/btn_linkedin.svg", "LinkedIn"), a(f'https://github.com/{cfg["login"]}', "assets/btn_github.svg", "GitHub"),
                     a(f'mailto:{cfg["email"]}', "assets/btn_email.svg", "Email")])
    return f'''<!-- Generated by scripts/update_stats.py from profile.json. Edit profile.json, not this file. -->
<p align="center"><img src="assets/hero.svg" alt="{escape(cfg["name"])} — {escape(cfg["role"])}" width="100%"></p>
<p align="center">{nav}</p>

<a name="about"></a>
<p align="center"><img src="assets/about.svg" alt="About and GitHub stats" width="100%"></p>

<a name="projects"></a>
<p align="center">
{featrow}
</p>
<p align="center">
{grid}
</p>

<a name="contact"></a>
<p align="center"><img src="assets/contact.svg" alt="Contact" width="100%"></p>
<p align="center">{cbtn}</p>
'''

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
    w("assets/contact.svg", contact(cfg))
    for f, label, prim in [("nav_about", "About", False), ("nav_projects", "Projects", False), ("nav_contact", "Contact", False),
                           ("btn_linkedin", "LinkedIn", False), ("btn_github", "GitHub", False), ("btn_email", "Email", False)]:
        w(f"assets/{f}.svg", button(label, prim))
    accents = ["#bc8cff", "#f78166", "#58a6ff"]
    for p in cfg["projects"]:
        if p["repo"] in cfg.get("featured", []):
            w(f'assets/featured/{slug(p["repo"])}.svg', featured_card(p, accents[cfg["featured"].index(p["repo"]) % 3]))
        else:
            w(f'assets/projects/{slug(p["repo"])}.svg', project_card(p))
    w("README.md", readme(cfg))
    print("built", len(cfg["projects"]), "project cards + sections")

if __name__ == "__main__":
    main()

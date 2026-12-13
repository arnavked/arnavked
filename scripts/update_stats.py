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

# ---- hero banner (replaces boot + start.exe)
def hero(cfg):
    W, H = 760, 330
    name = escape(cfg["name"]); size = max(30, min(52, int(640 / (len(cfg["name"]) * 0.66))))
    o = [f'<text x="40" y="92" class="tt" style="font-size:{size}px">{name}</text>',
         T(40, 124, escape(cfg["role"]), "bold", .3, "", "font-size:16px"),
         T(40, 150, escape(cfg["pitch"]), "dim", .5, "", "font-size:13px")]
    tw, x0, y0, gap = (W - 80 - 2 * 14) / 3, 40, 178, 14
    for i, hl in enumerate(cfg["highlights"][:3]):
        x = x0 + i * (tw + gap); d = .7 + .2 * i
        o.append(f'<g class="l" style="animation-delay:{d:.2f}s"><rect x="{x:.0f}" y="{y0}" width="{tw:.0f}" height="84" rx="10" fill="#161b22" stroke="#30363d"/>'
                 f'<rect x="{x:.0f}" y="{y0}" width="4" height="84" rx="2" fill="{hl.get("color", "#58a6ff")}"/>'
                 f'<text x="{x+18:.0f}" y="{y0+24}" class="bold" style="font-size:14px">{escape(hl["title"])}</text>')
        for j, ln in enumerate(textwrap.wrap(hl["text"], 28)[:3]):
            o.append(f'<text x="{x+18:.0f}" y="{y0+44+j*16}" style="font-size:12px;fill:#8b949e">{escape(ln)}</text>')
        o.append('</g>')
    x, y = 40, 286
    for i, chip in enumerate(cfg["skills"]):
        w = len(chip) * 7.4 + 22
        o.append(f'<g class="l" style="animation-delay:{1.4+.06*i:.2f}s"><rect x="{x:.0f}" y="{y}" width="{w:.0f}" height="24" rx="12" fill="#0d1117" stroke="#3d444d"/>'
                 f'<text x="{x+11:.0f}" y="{y+16}" style="font-size:12px">{escape(chip)}</text></g>')
        x += w + 8
    css = ('.tt{font-weight:900;letter-spacing:1px;fill:url(#g)}.pulse{animation:blink 1.6s steps(1) infinite}'
           '.bar{transform-box:fill-box;transform-origin:left center;animation:grow 1.2s ease-out backwards}')
    body = ('<defs><linearGradient id="g" x1="0" x2="1"><stop offset="0" stop-color="#58a6ff"/><stop offset=".55" stop-color="#bc8cff"/><stop offset="1" stop-color="#f78166"/></linearGradient>'
            '<radialGradient id="glow" cx=".85" cy="0" r=".9"><stop offset="0" stop-color="#bc8cff" stop-opacity=".18"/><stop offset="1" stop-color="#0d1117" stop-opacity="0"/></radialGradient></defs>'
            f'<rect width="{W}" height="{H}" rx="12" fill="url(#glow)"/>'
            '<rect x="40" y="26" width="8" height="8" rx="4" class="ok pulse" fill="#3fb950"/>'
            f'<text x="56" y="35" class="dim" style="font-size:12px;letter-spacing:2px">{escape(cfg["tagline"]).upper()} · {escape(cfg["location"]).upper()}</text>'
            '<rect x="40" y="102" width="0" height="0"/>' + "\n".join(o) +
            f'<text x="{W-40}" y="{H-26}" text-anchor="end" style="font-size:12px;fill:#d29922" class="l" >▲ learning: {escape(cfg["learning"])}</text>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="{name} — {escape(cfg["role"])}">'
            f'<style>{CSS}{css}</style><rect x=".5" y=".5" width="{W-1}" height="{H-1}" rx="12" fill="#0d1117" stroke="#30363d"/>{body}</svg>\n')

# ---- merged about + stats card
def about(cfg, s, updated):
    W, h, st, o = 760, cfg["login"] + "@github", s["streak"], []
    o.append(T(24, 70, P(h, "whoami"), "", .1))
    o.append(T(736, 70, f'{s["repos"]} public repos · {s["stars"]} ★ · {s["followers"]} follower{"" if s["followers"]==1 else "s"}', "dim", .1, 'text-anchor="end"', "font-size:12px"))
    o.append(T(24, 98, f'<tspan class="bold">{escape(cfg["name"])}</tspan><tspan class="dim"> · @{escape(cfg["login"])}</tspan>', "", .3))
    y = 122
    for line in textwrap.wrap(cfg["about"], 90):
        o.append(T(24, y, escape(line), "", .5)); y += 22
    ty = y + 22                                   # tile block top
    o.append(f'<line x1="253" y1="{ty}" x2="253" y2="{ty+96}" stroke="#30363d"/><line x1="507" y1="{ty}" x2="507" y2="{ty+96}" stroke="#30363d"/>')
    cur_sub = (f'{fd(st["cur_range"][0])} - {fd(st["cur_range"][1])}' if st["cur"] else (f'last: {fd(st["last_active"])}' if st["last_active"] else "no contributions yet"))
    lg = st["longest_range"]
    tiles = [(st["total"], "Contributions", f'since {s["created"]:%b %Y}', ""), (st["cur"], "Current Streak", cur_sub, "orange"),
             (st["longest"], "Longest Streak", f"{fd(lg[0])} - {fd(lg[1])}" if lg[0] else "-", "")]
    for i, (num, label, sub, c) in enumerate(tiles):
        cx, d = [127, 380, 633][i], .7 + .2 * i
        o.append(T(cx, ty + 40, f"{num:,}", f"big {c}", d, 'text-anchor="middle"'))
        o.append(T(cx, ty + 68, label, f"bold {c}", d, 'text-anchor="middle"'))
        o.append(T(cx, ty + 86, sub, "dim", d, 'text-anchor="middle"', "font-size:12px"))
    y = ty + 134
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
def projects_header(cfg):
    h = cfg["login"] + "@github"
    body = T(24, 70, P(h, "ls ~/projects | wc -l"), "", .1) + T(24, 96, f'{len(cfg["projects"])} projects  ·  <tspan class="dim">click a card to open the repo</tspan>', "bold", .3)
    return window(760, 124, f"{h}: ~ — projects.sh", body, "Projects")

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
<p align="center"><img src="assets/projects_header.svg" alt="Projects" width="100%"></p>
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
    w("assets/projects_header.svg", projects_header(cfg)); w("assets/contact.svg", contact(cfg))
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

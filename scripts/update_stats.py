#!/usr/bin/env python3
"""Build the whole terminal-style profile (cards, buttons, README) from profile.json + live GitHub data.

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

# ---- boot card
def boot(cfg):
    n, o, y, d = cfg["name"], [], 70, 0.2
    o.append(T(24, y, f'{escape(n)} OS v1.0 (codename: {escape(cfg["codename"])}) — x86_64 human', "bold", d)); y += 34; d += .4
    o.append(T(24, y, '<tspan class="dim">[    0.000]</tspan> Booting from <tspan class="blue">/dev/chai</tspan> ...', "", d)); y += 26; d += .4
    o.append(T(24, y, '<tspan class="dim">[    0.042]</tspan> Detected 1x human  ·  class: student  ·  hair: <tspan class="purple">yes</tspan>', "", d)); y += 26; d += .4
    t = 0.137
    cls = {"OK": "ok", "LEARNING": "warn", "FAILED": "fail"}
    for mod, st in cfg["boot_modules"] + [["sleep_8h", "FAILED"]]:
        what = "Sleeping 8 hours per night" if mod == "sleep_8h" else f"Loading module {escape(mod)}.ko"
        o.append(T(24, y, f'<tspan class="dim">[{t:9.3f}]</tspan> {what}', "", d))
        o.append(T(560, y, f"[ {st} ]" if st != "FAILED" else "[FAILED]", cls.get(st, "ok"), d)); y += 26; d += .4; t += .21
    o.append(T(24, y, f'<tspan class="dim">[{t:9.3f}]</tspan> <tspan class="dim">non-fatal. refilling mug and continuing anyway.</tspan>', "", d)); y += 42; d += .4
    o.append(T(24, y, P(f'{cfg["login"]}@host', "whoami"), "", d)); y += 24; d += .4
    o.append(T(24, y, f'{escape(n)} — {escape(cfg.get("headline") or trunc(cfg["about"], 70))}', "bold", d)); y += 24; d += .4
    o.append(T(24, y, P(f'{cfg["login"]}@host', 'scroll ↓ <tspan class="cursor">█</tspan>'), "", d)); y += 30
    return window(760, y, f'{cfg["login"]}@host: ~ — tty1', "\n".join(o), "Terminal boot sequence")

# ---- "press start" card
def start(cfg):
    name = escape(cfg["name"]); size = max(28, min(54, int(620 / (len(cfg["name"]) * 0.72))))
    stars = "".join(f'<rect class="star" x="{x}" y="{y}" width="3" height="3" style="animation-delay:{dl}s"/>' for x, y, dl in
                    [(60, 52, 0), (190, 82, .5), (420, 46, 1), (610, 72, .3), (700, 140, 1.4), (90, 150, .8)])
    css = f'.tt{{font-size:{size}px;font-weight:900;letter-spacing:6px}}.star{{fill:#fff;animation:tw 2s steps(1) infinite}}@keyframes tw{{50%{{opacity:.2}}}}.sel{{animation:blink 1s steps(1) infinite}}'
    body = f'''{stars}
<text x="384" y="{112}" text-anchor="middle" class="tt" style="fill:#7a1f1f">{name}</text>
<text x="380" y="{108}" text-anchor="middle" class="tt" style="fill:#ff4d4d">{name}</text>
<text x="380" y="138" text-anchor="middle" class="dim" style="font-size:14px">- {escape(cfg["tagline"])} -</text>
<text x="300" y="190" class="ok sel" style="font-size:20px">▶</text>
<text x="332" y="190" class="bold" style="font-size:20px">Start Game</text>
<text x="332" y="222" class="dim" style="font-size:20px">Projects</text>
<text x="332" y="254" class="dim" style="font-size:20px">Contact</text>
<rect y="282" width="760" height="38" fill="#2d6a2d"/>
<g fill="#3f8f3f"><rect x="0" y="276" width="40" height="8"/><rect x="60" y="272" width="30" height="12"/><rect x="130" y="278" width="50" height="6"/><rect x="230" y="274" width="36" height="10"/><rect x="330" y="278" width="44" height="6"/><rect x="430" y="272" width="30" height="12"/><rect x="520" y="276" width="52" height="8"/><rect x="620" y="274" width="34" height="10"/><rect x="700" y="278" width="60" height="6"/></g>
<text x="16" y="306" class="dim" style="font-size:12px">© {dt.date.today().year} {name}</text>'''
    return window(760, 320, f'{cfg["login"]}@host: ~ — start.exe', body, "Press start menu", extra_css=css)

# ---- about card
def about(cfg, s):
    h, o, y = cfg["login"] + "@host", [], 70
    o.append(T(24, y, P(h, "whoami"), "", .1)); y += 26
    o.append(T(24, y, f'<tspan class="bold">{escape(cfg["name"])}</tspan><tspan class="dim"> · @{escape(cfg["login"])} · {escape(cfg["location"])}</tspan>', "", .3)); y += 40
    o.append(T(24, y, P(h, "cat about.txt"), "", .5)); y += 26
    for line in textwrap.wrap(cfg["about"], 84):
        o.append(T(24, y, escape(line), "", .7)); y += 22
    y += 18
    o.append(T(24, y, P(h, "cat links.txt"), "", .9)); y += 26
    o.append(T(24, y, f'<tspan class="dim">github    </tspan>{s["repos"]} public repositories · {s["followers"]} follower{"" if s["followers"]==1 else "s"} · following {s["following"]}', "", 1.1)); y += 24
    o.append(T(24, y, f'<tspan class="dim">linkedin  </tspan>{escape(cfg["linkedin"]["label"])}', "", 1.3)); y += 34
    return window(760, y, f'{h}: ~ — about.txt', "\n".join(o), "About me")

# ---- stats card
def stats(cfg, s, updated):
    W, h, st, o = 760, cfg["login"] + "@github", s["streak"], []
    o.append(T(24, 70, P(h, f'./stats --user {escape(cfg["login"])}'), "", .1))
    o.append(T(736, 70, f'{s["repos"]} public repos · {s["stars"]} ★', "dim", .1, 'text-anchor="end"', "font-size:12px"))
    o.append('<line x1="253" y1="96" x2="253" y2="218" stroke="#30363d"/><line x1="507" y1="96" x2="507" y2="218" stroke="#30363d"/>'
             '<circle cx="380" cy="128" r="34" fill="none" stroke="#f78166" stroke-width="4"/>')
    cur_sub = (f'{fd(st["cur_range"][0])} - {fd(st["cur_range"][1])}' if st["cur"] else (f'last: {fd(st["last_active"])}' if st["last_active"] else "no contributions yet"))
    lg = st["longest_range"]
    tiles = [(st["total"], "Total Contributions", f'{s["created"]:%b} {s["created"].day}, {s["created"].year} - Present', ""),
             (st["cur"], "Current Streak", cur_sub, "orange"), (st["longest"], "Longest Streak", f"{fd(lg[0])} - {fd(lg[1])}" if lg[0] else "-", "")]
    for i, (num, label, sub, c) in enumerate(tiles):
        cx, d = [127, 380, 633][i], .3 + .2 * i
        o.append(T(cx, 140, f"{num:,}", f"big {c}", d, 'text-anchor="middle"'))
        o.append(T(cx, 190, label, f"bold {c}", d, 'text-anchor="middle"'))
        o.append(T(cx, 210, sub, "dim", d, 'text-anchor="middle"', "font-size:12px"))
    langs, y = s["langs"][:6], 256
    o.append(T(24, y, P(h, f"./languages --top {max(len(langs),1)}"), "", 1.0)); y += 30
    top = langs[0][2] if langs else 1
    for i, (name, color, pct) in enumerate(langs):
        d = 1.2 + .15 * i
        o.append(T(24, y, escape(name), "bold", d))
        o.append(f'<rect x="170" y="{y-11}" width="400" height="12" rx="3" fill="#21262d"/><rect x="170" y="{y-11}" width="{max(400*pct/top,3):.1f}" height="12" rx="3" fill="{escape(color)}" class="grow" style="animation-delay:{d:.2f}s"/>')
        o.append(T(590, y, f"{pct:4.1f}%", "dim", d)); y += 26
    y += 14
    o.append(T(24, y, P(h, "./tools --from-topics"), "", 2.2)); y += 18
    x, topics = 24, s["topics"][:18]
    if not topics:
        y += 14; o.append(T(24, y, "add topics to your repos (repo page → About → Topics) and they show up here", "dim", 2.4)); y += 10
    for i, (name, _) in enumerate(topics):
        w = len(name) * 7.4 + 24
        if x + w > W - 24: x, y = 24, y + 34
        o.append(f'<g class="l" style="animation-delay:{2.4+.05*i:.2f}s"><rect x="{x}" y="{y}" width="{w:.0f}" height="24" rx="12" fill="#161b22" stroke="#30363d"/><text x="{x+12}" y="{y+16}" style="font-size:12px">{escape(name)}</text></g>')
        x += w + 8
    y += 64
    o.append(T(24, y, f"last updated {updated:%Y-%m-%d} UTC · auto-generated by GitHub Actions", "dim", 3.2, "", "font-size:11px"))
    return window(W, y + 22, f"{h}: ~ — stats.sh", "\n".join(o), f'GitHub stats for {cfg["login"]}')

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
    nav = " ".join([a("#skills", "assets/nav_start.svg", "Start Game"), a("#projects", "assets/nav_projects.svg", "Projects"),
                    a("#contact", "assets/nav_contact.svg", "Contact"), a("#about", "assets/nav_about.svg", "About")])
    grid = "\n".join(a(p.get("link") or f'https://github.com/{cfg["login"]}/{p["repo"]}', f'assets/projects/{slug(p["repo"])}.svg', p["repo"], ' width="48%"') for p in cfg["projects"])
    cbtn = " ".join([a(cfg["linkedin"]["url"], "assets/btn_linkedin.svg", "LinkedIn"), a(f'https://github.com/{cfg["login"]}', "assets/btn_github.svg", "GitHub"),
                     a(f'mailto:{cfg["email"]}', "assets/btn_email.svg", "Email")])
    return f'''<!-- Generated by scripts/update_stats.py from profile.json. Edit profile.json, not this file. -->
<p align="center"><img src="assets/boot.svg" alt="Boot sequence" width="100%"></p>
<p align="center">{a("#skills", "assets/start.svg", "Start Game", ' width="100%"')}</p>
<p align="center">{nav}</p>

<a name="about"></a>
<p align="center"><img src="assets/about.svg" alt="About" width="100%"></p>

<a name="skills"></a>
<p align="center"><img src="assets/stats.svg" alt="GitHub stats" width="100%"></p>

<a name="projects"></a>
<p align="center"><img src="assets/projects_header.svg" alt="Projects" width="100%"></p>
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
    w("assets/boot.svg", boot(cfg)); w("assets/start.svg", start(cfg)); w("assets/about.svg", about(cfg, s))
    w("assets/stats.svg", stats(cfg, s, now)); w("assets/projects_header.svg", projects_header(cfg)); w("assets/contact.svg", contact(cfg))
    for f, label, prim in [("nav_start", "▶ Start Game", True), ("nav_projects", "Projects", False), ("nav_contact", "Contact", False), ("nav_about", "About", False),
                           ("btn_linkedin", "LinkedIn", False), ("btn_github", "GitHub", False), ("btn_email", "Email", False)]:
        w(f"assets/{f}.svg", button(label, prim))
    for p in cfg["projects"]: w(f'assets/projects/{slug(p["repo"])}.svg', project_card(p))
    w("README.md", readme(cfg))
    print("built", len(cfg["projects"]), "project cards + sections")

if __name__ == "__main__":
    main()

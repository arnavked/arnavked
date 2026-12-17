#!/usr/bin/env python3
"""Build the profile images (hero, GitHub activity, project diagrams) from profile.json + live GitHub data.

  python scripts/update_stats.py                 # uses GH_TOKEN / GITHUB_TOKEN
  python scripts/update_stats.py --demo          # sample data, no network
README.md is written by hand; assets/*.svg are generated: edit this script or profile.json, not the SVGs.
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

# ================================================================ SVG kit: amber on ink, pixel display type, serif voice
BG, PANEL, LINE, BONE, MUTED, AMBER, TEAL = "#0e1217", "#151b23", "#2a3547", "#e9e4d6", "#8b93a1", "#f0a93b", "#52b3a8"
MONO = 'ui-monospace,SFMono-Regular,Menlo,Consolas,"Liberation Mono",monospace'
SERIF = "Georgia,'Times New Roman',serif"
CSS = (f'text{{font-family:{MONO};fill:{BONE}}}.m{{fill:{MUTED}}}.a{{fill:{AMBER}}}'
       '.scroll{animation:scroll 26s linear infinite}@keyframes scroll{to{transform:translateX(-760px)}}'
       '.pin{animation:pin 2.4s steps(1) infinite}@keyframes pin{50%{opacity:.25}}'
       '.cur{animation:cur 1s steps(1) infinite}@keyframes cur{50%{opacity:0}}'
       '@media (prefers-reduced-motion:reduce){.scroll,.pin,.cur{animation:none}}')

FONT = {
 "A":"01110 10001 10001 11111 10001 10001 10001","B":"11110 10001 10001 11110 10001 10001 11110","C":"01110 10001 10000 10000 10000 10001 01110",
 "D":"11110 10001 10001 10001 10001 10001 11110","E":"11111 10000 10000 11110 10000 10000 11111","F":"11111 10000 10000 11110 10000 10000 10000",
 "G":"01110 10001 10000 10111 10001 10001 01111","H":"10001 10001 10001 11111 10001 10001 10001","I":"01110 00100 00100 00100 00100 00100 01110",
 "J":"00111 00010 00010 00010 00010 10010 01100","K":"10001 10010 10100 11000 10100 10010 10001","L":"10000 10000 10000 10000 10000 10000 11111",
 "M":"10001 11011 10101 10101 10001 10001 10001","N":"10001 11001 10101 10011 10001 10001 10001","O":"01110 10001 10001 10001 10001 10001 01110",
 "P":"11110 10001 10001 11110 10000 10000 10000","Q":"01110 10001 10001 10001 10101 10010 01101","R":"11110 10001 10001 11110 10100 10010 10001",
 "S":"01111 10000 10000 01110 00001 00001 11110","T":"11111 00100 00100 00100 00100 00100 00100","U":"10001 10001 10001 10001 10001 10001 01110",
 "V":"10001 10001 10001 10001 10001 01010 00100","W":"10001 10001 10001 10101 10101 11011 10001","X":"10001 10001 01010 00100 01010 10001 10001",
 "Y":"10001 10001 01010 00100 00100 00100 00100","Z":"11111 00001 00010 00100 01000 10000 11111",
 "0":"01110 10001 10011 10101 11001 10001 01110","1":"00100 01100 00100 00100 00100 00100 01110","2":"01110 10001 00001 00010 00100 01000 11111",
 "3":"11110 00001 00001 01110 00001 00001 11110","4":"00010 00110 01010 10010 11111 00010 00010","5":"11111 10000 11110 00001 00001 10001 01110",
 "6":"00110 01000 10000 11110 10001 10001 01110","7":"11111 00001 00010 00100 01000 01000 01000","8":"01110 10001 10001 01110 10001 10001 01110",
 "9":"01110 10001 10001 01111 00001 00010 01100"}

def pix_text(text, x, y, sc, fill):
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
    return f'<g fill="{fill}">{"".join(out)}</g>', cx - sc

def svg(W, H, body, aria, defs="", border=True):
    frame = f'<rect x=".5" y=".5" width="{W-1}" height="{H-1}" fill="none" stroke="{LINE}"/>' if border else ""
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" aria-label="{escape(aria)}">'
            f'<style>{CSS}</style><defs>{defs}</defs><rect width="{W}" height="{H}" fill="{BG}"/>{body}{frame}</svg>\n')

def fd(d): return f"{d:%b} {d.day}"

# ---- hero: raw signal on the left of the filter line, cleaned signal on the right
def hero(cfg):
    import math, random
    W, H, N, CW, MID = 760, 320, 190, 4, 380
    rnd = random.Random(5)
    clean, raw = [], []
    for i in range(N):
        c = 13 * math.sin(2 * math.pi * 3 * i / N) + 7 * math.sin(2 * math.pi * 7 * i / N + 1)
        clean.append(round(c / CW) * CW)
        raw.append(round((c + rnd.uniform(-7, 7) + 6 * math.sin(2 * math.pi * 43 * i / N)) / CW) * CW)
    def tile(ys, col):
        rects = []
        for i, y in enumerate(ys):
            p = ys[i - 1]
            rects.append(f'<rect x="{i*CW}" y="{min(p, y)}" width="{CW}" height="{abs(p-y)+CW}"/>')
        g = f'<g fill="{col}">{"".join(rects)}</g>'
        return f'<g class="scroll">{g}<g transform="translate(760,0)">{g}</g></g>'
    name, endx = pix_text(cfg["name"], 40, 44, 7, BONE)
    shadow, _ = pix_text(cfg["name"], 44, 48, 7, "#5a3d10")
    chip = ["..p.p.p.p..", ".bbbbbbbbb.", "pbbbbbbbbbp", ".bbbbbbbbb.", "pbbaabbbbbp", ".bbaabbbbb.", "pbbbbbbbbbp", ".bbbbbbbbb.", "..p.p.p.p.."]
    pal = {"b": "#222c3a", "a": AMBER}
    cells = []
    for r, row in enumerate(chip):
        for c, k in enumerate(row):
            if k == "p":
                d = (r * 3 + c) % 5 * .45
                cells.append(f'<rect class="pin" x="{c*6}" y="{r*6}" width="6" height="6" fill="{AMBER}" style="animation-delay:{d:.2f}s"/>')
            elif k in pal: cells.append(f'<rect x="{c*6}" y="{r*6}" width="6" height="6" fill="{pal[k]}"/>')
    body = (f'<rect width="{W}" height="{H}" fill="url(#sl)"/>'
            f'<g shape-rendering="crispEdges">{shadow}{name}<rect class="cur" x="{endx+10}" y="44" width="20" height="49" fill="{AMBER}"/></g>'
            f'<g shape-rendering="crispEdges" transform="translate(660,40)">{"".join(cells)}</g>'
            f'<text x="40" y="150" style="font-family:{SERIF};font-style:italic;font-size:30px">{escape(cfg["tagline"])}</text>'
            f'<text x="40" y="180" class="m" style="font-size:13px">{escape(cfg["headline"])}</text>'
            f'<g shape-rendering="crispEdges" transform="translate(0,246)"><g clip-path="url(#l)">{tile(raw, "#5d6675")}</g><g clip-path="url(#r)">{tile(clean, AMBER)}</g>'
            f'<rect x="{MID-1}" y="-34" width="2" height="68" fill="{LINE}"/></g>')
    defs = (f'<pattern id="sl" width="4" height="4" patternUnits="userSpaceOnUse"><rect width="4" height="1" fill="#fff" opacity=".03"/></pattern>'
            f'<clipPath id="l"><rect x="0" y="-40" width="{MID}" height="80"/></clipPath><clipPath id="r"><rect x="{MID}" y="-40" width="{W-MID}" height="80"/></clipPath>')
    return svg(W, H, body, f'{cfg["name"]}. {cfg["tagline"]}', defs)

# ---- diagrams for featured projects
def node(x, y, w, h, lines, hl=False):
    o = f'<rect x="{x:.0f}" y="{y}" width="{w:.0f}" height="{h}" fill="{"#2a2112" if hl else PANEL}" stroke="{AMBER if hl else LINE}" stroke-width="{2 if hl else 1}"/>'
    for i, ln in enumerate(lines):
        ty = y + h / 2 + 4 - (len(lines) - 1) * 7 + i * 14
        o += f'<text x="{x+w/2:.0f}" y="{ty:.0f}" text-anchor="middle" style="font-size:11px">{escape(ln)}</text>'
    return o

def pipeline(nodes, aria):
    W, H, M = 760, 92, 24
    ws = [max(len(l) for l in n[0]) * 6.8 + 22 for n in nodes]
    gap = (W - 2 * M - sum(ws)) / (len(nodes) - 1)
    assert gap >= 16, f"pipeline too wide: {aria}"
    x, o = M, []
    for (lines, hl), w in zip(nodes, ws):
        o.append(node(x, 24, w, 44, lines, hl)); x += w
        if x < W - M - 1:
            o.append(f'<path d="M{x+gap/2-4:.0f} 42v8l8 -4z" fill="{MUTED}"/>'); x += gap
    return svg(W, H, "".join(o), aria)

def bars(rows, vmax, unit, aria, dec=2):
    W, H, L = 760, 28 + 32 * len(rows), 210
    o = []
    for i, (label, v, hl) in enumerate(rows):
        y = 18 + i * 32; w = (W - L - 120) * v / vmax
        o.append(f'<text x="24" y="{y+13}" style="font-size:12px" class="{"a" if hl else "m"}">{escape(label)}</text>'
                 f'<rect x="{L}" y="{y}" width="{w:.0f}" height="18" fill="{AMBER if hl else "#3a4658"}"/>'
                 f'<text x="{L+w+10:.0f}" y="{y+13}" style="font-size:12px">{v:.{dec}f} {unit}</text>')
    return svg(W, H, "".join(o), aria)

DIAGRAMS = {
 "neuroguard": lambda: pipeline([(["EEG .edf", "at 256 Hz"], 0), (["Notch +", "0.5-40 Hz"], 0), (["2 s windows", "50% overlap"], 0), (["CNN +", "LSTM"], 1), (["Per-patient", "MAD threshold"], 1), (["Alert +", "PDF report"], 0)], "NeuroGuard pipeline from EEG file to alert"),
 "vrp-scribformer": lambda: bars([("ScribFormer (paper)", .888, 0), ("VRP-ScribFormer (paper)", .907, 0), ("This reproduction", .839, 1)], 1, "Dice", "Average Dice on ACDC: this reproduction 0.839, paper results 0.888 and 0.907", 3),
 "timbre": lambda: bars([("Before correction", 3.99, 0), ("After 10-band fit", .75, 1)], 4, "dB RMS", "Sennheiser HD 600 against the Harman target: 3.99 dB RMS before, 0.75 dB after"),
 "omni-lora": lambda: pipeline([(["Prompt +", "persona"], 0), (["set_adapter()", "1 of 3 LoRA"], 1), (["Frozen 4-bit", "Qwen2.5-7B"], 0), (["Streamed", "reply"], 0)], "Omni-LoRA: one frozen base model with swappable LoRA adapters"),
 "rehearsal": lambda: pipeline([(["Persona +", "scenario"], 0), (["Resume excerpts", "(up to 3)"], 0), (["Next.js", "chat route"], 0), (["Hosted model", "via AI SDK"], 0), (["Feedback on", "transcript"], 1)], "Rehearsal: from scenario to feedback"),
 "context-flow": lambda: pipeline([(["Meeting", "transcript"], 0), (["Gemini", "recap draft"], 0), (["Human review", "and approve"], 1), (["Decisions + tasks", "in PostgreSQL"], 0)], "ContextFlow: transcript to approved recap"),
}

# ---- GitHub activity (live numbers from the API)
def activity(cfg, s, updated):
    W, H, st = 760, 168, s["streak"]
    o = []
    for i, (num, label) in enumerate([(s["repos"], "public repositories"), (st["total"], "contributions since " + str(s["created"].year)), (st["cur"], "day current streak")]):
        x = 28 + i * 168
        n, _ = pix_text(str(num), x, 28, 4, AMBER if i == 1 else BONE)
        o.append(f'<g>{n}</g><text x="{x}" y="86" class="m" style="font-size:11px">{escape(label)}</text>')
    langs = s["langs"][:5]; cols = [AMBER, TEAL, BONE, "#6b7585", "#3a4658"]
    o.append(f'<text x="28" y="118" style="font-size:12px">Languages by code written</text>')
    tot = sum(p for _, _, p in langs) or 1; x = 28; bw = W - 56
    for (name, _, pct), c in zip(langs, cols):
        w = bw * pct / tot; o.append(f'<rect x="{x:.0f}" y="128" width="{max(w-2,1):.0f}" height="10" fill="{c}"/>'); x += w
    x = 28
    for (name, _, pct), c in zip(langs, cols):
        o.append(f'<rect x="{x}" y="150" width="8" height="8" fill="{c}"/><text x="{x+14}" y="158" class="m" style="font-size:11px">{escape(name)} {pct:.0f}%</text>'); x += len(name) * 6.6 + 62
    o.append(f'<text x="{W-24}" y="24" text-anchor="end" class="m" style="font-size:10px">updated {updated:%Y-%m-%d} UTC</text>')
    return svg(W, H, "".join(o), f'GitHub activity for {cfg["login"]}')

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
    w("assets/hero.svg", hero(cfg)); w("assets/activity.svg", activity(cfg, s, now))
    for k, f in DIAGRAMS.items(): w(f"assets/projects/{k}.svg", f())
    print("built hero, activity and", len(DIAGRAMS), "project diagrams")

if __name__ == "__main__":
    main()

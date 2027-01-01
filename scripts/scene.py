#!/usr/bin/env python3
"""Draws a pixel room that follows your GitHub life:
  window    real weather and day/night where you live
  monitor   your latest public commits
  bookcase  one book per public project
  trophies  your GitHub achievements
  avatar    awake with ideas when you are active, asleep when you are not
  bird      hatches and grows with your active days this year
GitHub shows README pictures as flat images, so nothing inside one can react to the
cursor. The room is therefore also saved as side-by-side slices, each with its own
link and hover text, and the block between the room markers in README.md is rewritten
to match. The workflow publishes assets/ to the "room" branch.
Standard library only. Run locally: python3 scripts/scene.py --user YOUR_USERNAME
"""
import argparse, base64, json, os, random, re, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone
from html import escape, unescape
from pathlib import Path

# ---- edit these -----------------------------------------------------------
NAME = "TEMMAH VANARIU"
INTRO = [  # shown on the monitor until you have public commits
    "$ whoami", "platform + full stack", "$ cat location.txt",
    "Port Moresby, PNG", "$ ls ideas/", "agriservis  coders-club",
    "smart-attendance", "$ git status", "always building",
]
# The window uses the Location on your GitHub profile. This is the backup:
CITY, LAT, LON, UTC_OFFSET = "Port Moresby", -9.44, 147.18, 10
# Trophies are read from your profile page. If that ever fails, list them here,
# e.g. {"Quickdraw": 1, "Pull Shark": 2}  (the number is the x2 / x3 / x4 tier)
BADGES = {}
# Projects to show as books even though their repo is private or not on GitHub.
# These names are public in this file, so leave out client and work projects.
EXTRA_BOOKS = [("AgriServis", None), ("Smart Attendance", "TypeScript"), ("PNG Coders Club", "JavaScript")]
# Active days this year needed for each bird stage
STAGES = [(0, "EGG"), (3, "CHICK"), (20, "FLEDGLING"), (50, "YOUNG BIRD"),
          (100, "ADULT"), (180, "FULL DISPLAY")]
AWAKE_DAYS = 1  # avatar stays awake if you were active today or yesterday
NAP_AFTER = 7   # the bird naps after this many quiet days
# ---------------------------------------------------------------------------

P = 4                    # one pixel = 4 SVG units
W, H = 250, 120          # scene size in pixels
SLICES = {"room": (0, 150), "trophies": (150, 193), "bookcase": (193, 250)}  # x from, x to
LANG = {"TypeScript": "#3178c6", "JavaScript": "#f1d84b", "Python": "#4b8bbe",
        "HTML": "#e34c26", "CSS": "#8a5cc7", "PHP": "#7a86b8", "Java": "#c9822b",
        "Dart": "#1fb5a8", "Shell": "#89e051", "HCL": "#844fba", "Kotlin": "#b07cff"}
FONT = {
 "A":"01110 10001 10001 11111 10001 10001 10001","B":"11110 10001 10001 11110 10001 10001 11110",
 "C":"01111 10000 10000 10000 10000 10000 01111","D":"11110 10001 10001 10001 10001 10001 11110",
 "E":"11111 10000 10000 11110 10000 10000 11111","F":"11111 10000 10000 11110 10000 10000 10000",
 "G":"01111 10000 10000 10011 10001 10001 01111","H":"10001 10001 10001 11111 10001 10001 10001",
 "I":"11111 00100 00100 00100 00100 00100 11111","J":"00111 00010 00010 00010 00010 10010 01100",
 "K":"10001 10010 10100 11000 10100 10010 10001","L":"10000 10000 10000 10000 10000 10000 11111",
 "M":"10001 11011 10101 10101 10001 10001 10001","N":"10001 11001 10101 10011 10001 10001 10001",
 "O":"01110 10001 10001 10001 10001 10001 01110","P":"11110 10001 10001 11110 10000 10000 10000",
 "Q":"01110 10001 10001 10001 10101 10010 01101","R":"11110 10001 10001 11110 10100 10010 10001",
 "S":"01111 10000 10000 01110 00001 00001 11110","T":"11111 00100 00100 00100 00100 00100 00100",
 "U":"10001 10001 10001 10001 10001 10001 01110","V":"10001 10001 10001 10001 10001 01010 00100",
 "W":"10001 10001 10001 10101 10101 11011 10001","X":"10001 01010 00100 00100 00100 01010 10001",
 "Y":"10001 01010 00100 00100 00100 00100 00100","Z":"11111 00001 00010 00100 01000 10000 11111"}

def get(url, body=None, raw=False):
    h = {"User-Agent": "profile-scene"}
    if url.startswith("https://api.github.com/") and os.getenv("GITHUB_TOKEN"):
        h["Authorization"] = "Bearer " + os.environ["GITHUB_TOKEN"]
    data = json.dumps(body).encode() if body else None
    with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=h), timeout=20) as r:
        if raw == "bytes": return r.read()
        return r.read().decode("utf-8", "replace") if raw else json.load(r)

def attempt(what, fn, default):
    """One failed lookup should never break the whole picture."""
    try:
        return fn()
    except Exception as e:
        print(f"{what} lookup skipped: {e}")
        return default

def projects(user):
    """Every PUBLIC, non-fork repo, most recently pushed first."""
    repos, page = [], 1
    while page <= 5:
        got = get(f"https://api.github.com/users/{user}/repos?sort=pushed&per_page=100&page={page}")
        repos += got; page += 1
        if len(got) < 100: break
    return [r for r in repos if not r["fork"] and r["name"].lower() != user.lower()]

def commits(user, repos):
    out = []
    for r in repos[:10]:
        for c in attempt(r["name"], lambda: get(f"https://api.github.com/repos/{r['full_name']}/commits?author={user}&per_page=6"), []):
            msg = (c["commit"]["message"].splitlines() or [""])[0]
            out.append((c["commit"]["author"]["date"], f"{r['name']}: {msg}"))
    return [t for _, t in sorted(out, reverse=True)[:12]]

def achievements(user):
    """GitHub has no API for these, so read them off the public profile page."""
    page, found = get(f"https://github.com/{user}", raw=True), {}
    for part in page.split('alt="Achievement: ')[1:]:
        name = unescape(part.split('"')[0])
        tier = re.search(r">\s*x(\d)\s*<", part[:800])
        found[name] = max(found.get(name, 1), int(tier[1]) if tier else 1)
    return found

def badge_art(user):
    """The real badge pictures, embedded because an SVG in a README cannot load other files."""
    page, art = get(f"https://github.com/{user}", raw=True), {}
    for tag in re.findall(r'<img [^>]*alt="Achievement: [^>]*>', page):
        name = unescape(re.search(r'alt="Achievement: ([^"]*)"', tag)[1])
        src = re.search(r'src="(https://github\.githubassets\.com/[^"]+\.png)"', tag)
        if src and name not in art:
            png = attempt(f"{name} picture", lambda: get(src[1], raw="bytes"), None)
            if png: art[name] = "data:image/png;base64," + base64.b64encode(png).decode()
    return art

def badge_label(name, tier):
    return name + (f" x{tier}" if tier > 1 else "")

def activity(user):
    """(active days this year, days since the last active one)."""
    now = datetime.now(timezone(timedelta(hours=UTC_OFFSET)))
    q = """query($u:String!,$f:DateTime!,$t:DateTime!,$a:DateTime!,$b:DateTime!){user(login:$u){
           year:contributionsCollection(from:$f,to:$t){...c} recent:contributionsCollection(from:$a,to:$b){...c}}}
           fragment c on ContributionsCollection{contributionCalendar{weeks{contributionDays{date contributionCount}}}}"""
    utc = datetime.now(timezone.utc); iso = "%Y-%m-%dT%H:%M:%SZ"
    d = get("https://api.github.com/graphql", {"query": q, "variables": {
        "u": user, "f": f"{now.year}-01-01T00:00:00Z", "t": f"{now.year}-12-31T23:59:59Z",
        "a": (utc - timedelta(days=30)).strftime(iso), "b": utc.strftime(iso)}})["data"]["user"]
    def days(part):
        return {x["date"] for w in d[part]["contributionCalendar"]["weeks"] for x in w["contributionDays"] if x["contributionCount"]}
    this_year = [x for x in days("year") if x.startswith(str(now.year))]
    recent = days("recent")     # looks back over New Year too
    quiet = max(0, (now.date() - datetime.fromisoformat(max(recent)).date()).days) if recent else 31
    return len(this_year), quiet

def place(user):
    loc = (get(f"https://api.github.com/users/{user}").get("location") or "").split(",")[0].strip()
    if not loc or loc.lower() == CITY.lower():
        return CITY, LAT, LON
    g = get("https://geocoding-api.open-meteo.com/v1/search?count=1&name=" + urllib.parse.quote(loc)).get("results")
    return (g[0]["name"], g[0]["latitude"], g[0]["longitude"]) if g else (CITY, LAT, LON)

def weather(lat, lon):
    c = get(f"https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}"
            "&current=temperature_2m,weather_code,is_day")["current"]
    w = c["weather_code"]
    sky = "STORM" if w >= 95 else "RAIN" if w >= 51 else "CLOUDY" if w in (3, 45, 48) else "CLEAR"
    return bool(c["is_day"]), sky, round(c["temperature_2m"])

def draw(lines, books, badges, art, active, quiet, city, day, sky_now, temp):
    rain, dull = sky_now in ("RAIN", "STORM"), sky_now != "CLEAR"
    o = []
    def r(x, y, w, h, c, extra=""):
        o.append(f'<rect x="{x*P:g}" y="{y*P:g}" width="{w*P:g}" height="{h*P:g}" fill="{c}"{" "+extra if extra else ""}/>')
    def sprite(x, y, rows, pal):
        for j, row in enumerate(rows):
            i = 0
            while i < len(row):
                n = i
                while n < len(row) and row[n] == row[i]: n += 1
                if row[i] in pal: r(x+i, y+j, n-i, 1, pal[row[i]])
                i = n
    rnd = random.Random(7)

    # room
    r(0, 0, W, 92, "#2b2440")
    for x in range(0, W, 10): r(x, 0, 1, 92, "#30294a")
    r(0, 90, W, 2, "#1c172c")
    r(0, 92, W, 28, "#6b3f2e")
    for y in (99, 107): r(0, y, W, 1, "#563023")
    for x, y in ((30,92),(96,92),(170,92),(230,92),(60,100),(140,100),(205,100),(20,108),(110,108),(185,108)): r(x, y, 1, 7, "#563023")

    # window: harbour and stilt houses
    sky = ["#4fb3e8","#74c6ee","#a5dcf2"] if day else ["#12204a","#1c2f63","#2b4580"]
    sea, sea2 = ("#1f86b5","#58b4d6") if day else ("#10305a","#2c5c92")
    if dull and day: sky = ["#6d8799","#8199a8","#9db0bb"]
    hill = "#3b7a57" if day else "#17323f"
    o.append(f'<clipPath id="w"><rect x="{10*P}" y="{22*P}" width="{66*P}" height="{44*P}"/></clipPath>')
    r(7, 19, 72, 50, "#8a5a3c"); r(7, 69, 72, 2, "#a8714c")
    o.append('<g clip-path="url(#w)">')
    for i, c in enumerate(sky): r(10, 22+i*9, 66, 9, c)
    if not day and not dull:
        for _ in range(22): r(rnd.randint(11,74), rnd.randint(23,40), 1, 1, "#fff6d8", f'class="tw" style="animation-delay:-{rnd.random()*4:.1f}s"')
    if dull: pass
    elif day: r(59, 26, 8, 8, "#ffe27a"); r(58, 27, 10, 6, "#ffe27a")
    else: r(60, 26, 6, 8, "#fdf3cf"); r(59, 27, 8, 6, "#fdf3cf"); r(62, 28, 2, 2, "#e0d3a3")
    o.append('<g class="cloud">')
    cc = "#ffffff" if day else "#3c568f"
    for x, y in ((8,27),(38,33)) + (((22,24),(54,26),(4,34)) if dull else ()): r(x+2, y, 8, 2, cc); r(x, y+2, 14, 2, cc)
    o.append('</g>')
    for i, h in enumerate((3,5,7,8,7,6,4,3,4,6,7,5,4,2)): r(10+i*5, 49-h, 5, h, hill)
    r(10, 49, 66, 17, sea)
    for _ in range(16): r(rnd.randint(10,70), rnd.randint(50,65), rnd.randint(3,6), 1, sea2, f'class="wave" style="animation-delay:-{rnd.random()*3:.1f}s"')
    for x, y, wall in ((14,46,"#c4754a"),(29,48,"#4f9a94"),(44,46,"#c9a24a")):
        r(x+1, y, 11, 1, "#5d4a52"); r(x, y+1, 13, 2, "#79616a"); r(x+1, y+3, 11, 5, wall)
        r(x+3, y+4, 2, 2, "#e8f4f8" if day else "#ffd66b"); r(x+8, y+4, 2, 4, "#4a2f28")
        r(x-1, y+8, 15, 1, "#6e4a36")
        for k in (0, 5, 11): r(x+k, y+9, 1, 5, "#4a3026")
    r(68, 38, 2, 26, "#6b4a33"); r(69, 46, 1, 8, "#85603f")
    leaf = "#3f9b4f" if day else "#215a47"
    o.append('<g class="sway">')
    for x, y, w in ((62,37,14),(59,38,6),(58,39,3),(73,38,5),(63,35,5),(71,35,5),(61,34,3),(75,36,3),(65,39,3),(71,39,3),(64,40,2),(73,40,2)): r(x, y, w, 1 if w>5 else 2, leaf)
    o.append('</g>')
    if sky_now == "STORM":
        o.append('<g class="bolt">')
        for x, y, w in ((34,25,3),(33,28,3),(32,31,4),(34,33,2),(33,35,2),(32,38,1)): r(x, y, w, 3, "#fff3a8")
        o.append('</g>')
    if rain:
        o.append('<g class="rain">')
        for _ in range(60): r(rnd.randint(10,75), rnd.randint(-22,66), .5, 3, "#cfe6f5", 'opacity=".7"')
        o.append('</g>')
    o.append('</g>')
    r(42, 22, 2, 44, "#8a5a3c"); r(10, 43, 66, 1, "#8a5a3c")

    # name sign
    name = "".join(c for c in NAME.upper() if c in FONT or c == " ")
    tw = len(name)*6-1; sx = (W-tw)//2
    r(sx-5, 3, tw+10, 13, "#15111f"); r(sx-4, 4, tw+8, 11, "#f6c945"); r(sx-3, 5, tw+6, 9, "#15111f")
    for i, c in enumerate(name):
        if c != " ": sprite(sx+i*6, 6, FONT[c].split(), {"1": "#ffe08a"})

    # bookcase, one book per project
    r(194, 18, 50, 91, "#4f2f22"); r(196, 20, 46, 86, "#2a1a1c")
    r(193, 16, 52, 3, "#a8714c"); r(194, 106, 50, 3, "#8a5a3c")
    rows, per = 5, 9
    shown = books[:rows*per - (len(books) > rows*per)]
    for j in range(rows):
        base = 36 + j*17.5//1
        r(196, base, 46, 2, "#8a5a3c")
        for i, (title, lang) in enumerate(shown[j*per:(j+1)*per]):
            o.append(f'<g class="hot"><title>{escape(title)}</title>')
            b = random.Random(title); h = b.randint(10, 14); x = 197 + i*5; c = LANG.get(lang, "#b9a6d8")
            r(x, base-h, 4, h, c); r(x+3, base-h, 1, h, "#000", 'opacity=".22"')
            r(x, base-h+2, 3, 1, "#fff", 'opacity=".7"')
            if b.random() < .5: r(x, base-3, 3, 1, "#fff", 'opacity=".4"')
            if j == i == 0: r(x+1, base-h-2, 1, 4, "#ff5a4f")      # bookmark: latest project
            o.append('</g>')
    if len(books) > len(shown):
        o.append(f'<text x="{239.5*P}" y="{105*P}" text-anchor="middle" fill="#ffe08a">+{len(books)-len(shown)}</text>')

    # trophy shelves, one badge per GitHub achievement (a cup if its picture is missing)
    metal = {1: ("#c98a5a","#e8b48a"), 2: ("#cd7f32","#f0ab68"), 3: ("#b8c4d4","#eef4fb"), 4: ("#f2b92e","#ffe78f")}
    for j in range(2):
        r(150, 32+j*14, 38, 2, "#a8714c"); r(153, 34+j*14, 1, 2, "#6b3f2e"); r(184, 34+j*14, 1, 2, "#6b3f2e")
    for i, (title, tier) in enumerate(list(badges.items())[:8]):
        x, y = 152 + (i%4)*9, 21 + (i//4)*14
        o.append(f'<g class="hot"><title>{escape(badge_label(title, tier))}</title>')
        if title in art:
            o.append(f'<image x="{(x-1)*P}" y="{(y+2)*P}" width="{9*P}" height="{9*P}" href="{art[title]}"/></g>')
            continue
        c, hi = metal[min(4, max(1, tier))]
        gem = ("#58c7f0","#ef5f8f","#7fe0a0","#a98bf0","#ff8a4c")[sum(map(ord, title)) % 5]
        r(x+1, y, 5, 5, c); r(x, y+1, 7, 1, c); r(x, y+2, 1, 1, c); r(x+6, y+2, 1, 1, c)
        r(x+1, y, 1, 4, hi); r(x+3, y+1, 1, 2, gem); r(x+3, y+5, 1, 3, c); r(x+2, y+8, 3, 1, c); r(x+1, y+9, 5, 2, "#8d5f86"); r(x+2, y+9, 3, 1, hi)
        if tier > 2: r(x+5, y-1, 1, 1, "#fff", f'class="tw" style="animation-delay:-{i*.7:.1f}s"')
        o.append('</g>')

    # woven bag on a hook
    bx, by = 172, 52
    r(bx+6, by-2, 2, 2, "#d8cfe8")
    for k in range(6): r(bx+6-k, by+k*2, 1, 2, "#d9483b"); r(bx+7+k, by+k*2, 1, 2, "#d9483b")
    for j in range(16):
        for i in range(14):
            if j > 13 and (i < j-13 or i > 26-j): continue
            k = (abs(i-6.5)+j) % 8
            r(bx+i, by+12+j, 1, 1, "#f6c945" if k<2 else "#1d1a26" if k<4 else "#d9483b" if k<6 else "#3aa17e")

    # desk
    r(84, 74, 84, 3, "#b67b50"); r(84, 77, 84, 2, "#855437")
    r(88, 79, 4, 26, "#855437"); r(160, 79, 4, 26, "#855437")
    r(136, 79, 24, 9, "#9a6443"); r(137, 80, 22, 7, "#855437"); r(146, 83, 4, 1, "#f6c945")
    # monitor
    r(92, 24, 54, 41, "#0e0c16"); r(93, 25, 52, 39, "#3b3552"); r(95, 27, 48, 34, "#0d1b1e")
    r(116, 65, 6, 6, "#3b3552"); r(109, 71, 20, 3, "#3b3552")
    o.append(f'<clipPath id="m"><rect x="{95*P}" y="{27*P}" width="{48*P}" height="{34*P}"/></clipPath><g clip-path="url(#m)"><g class="scroll">')
    lh = 17; loop = len(lines)*lh
    cut = lambda t: t if len(t) <= 23 else t[:22]+"…"
    for rep in range(-(-(loop+34*P)//loop)+1):
        for i, t in enumerate(lines):
            o.append(f'<text x="{97*P}" y="{27*P+15+rep*loop+i*lh}" fill="{"#f6c945" if t.startswith("$") else "#7ff0b2"}">{escape(cut(t))}</text>')
    o.append('</g></g>')
    # keyboard, mug
    r(102, 72, 26, 2, "#cfc6e2"); 
    for k in range(8): r(103+k*3, 72, 2, 1, "#8f84ab")
    r(93, 68, 6, 6, "#e8603c"); r(99, 69, 2, 1, "#e8603c"); r(100, 70, 1, 2, "#e8603c"); r(99, 72, 2, 1, "#e8603c")
    for k in range(3): r(94+k*2, 66-k%2, 1, 2, "#fff", f'class="steam" style="animation-delay:-{k*.8}s"')

    # mini server, on the desk
    r(150, 52, 17, 22, "#15111f"); r(151, 53, 15, 20, "#37304d")
    for j in range(4):
        y = 54+j*4.75//1; r(152, y, 13, 3, "#1d182b"); r(160, y+1, 4, 1, "#4a4168")
        for k, c in enumerate(("#58e08c","#f6c945","#58c7f0")): r(153+k*2, y+1, 1, 1, c, f'class="led" style="animation-delay:-{rnd.random()*2:.1f}s"')

    # office chair and avatar
    awake = quiet <= AWAKE_DAYS
    ch, ch2, ch3 = "#7f63d6", "#5f47ad", "#1b1724"
    r(115, 79, 22, 17, ch2); r(116, 78, 20, 17, ch); r(114, 82, 1, 11, ch2); r(137, 82, 1, 11, ch2)
    r(124.5, 100, 3, 9, "#4a4459"); r(116, 109, 20, 2, ch3); r(115, 111, 3, 2, ch3); r(124.5, 111, 3, 2, ch3); r(134, 111, 3, 2, ch3)
    r(114, 96, 24, 4, ch); r(114, 99, 24, 1, ch2)
    sk, sk2, tee, tee2 = "#9a6244", "#7d4b35", "#17141d", "#2f2a3a"
    for x in (119, 128):                                    # legs
        r(x, 95, 5, 4, "#41628f"); r(x, 99, 5, 8, "#35527a"); r(x-.5, 107, 6, 2, "#f1ecf7"); r(x-.5, 109, 6, 1, "#b9aecb")
    r(119, 83, 14, 13, tee); r(117, 84, 18, 5, tee); r(119, 89, 1, 6, tee2); r(132, 89, 1, 6, tee2)
    r(117, 89, 2, 4, sk); r(111, 91, 4, 1, ch3); r(137, 91, 4, 1, ch3); r(112, 92, 1, 4, ch3); r(139, 92, 1, 4, ch3)
    r(117, 93, 7, 2, sk)
    if not awake: r(133, 89, 2, 4, sk); r(127, 93, 8, 2, sk)
    r(124, 81, 4, 3, sk2)
    # head: a cloud of curls with a soft rim, then the face
    curls = ((8,8,5.2),(13,6,5.8),(19,7.5,5.4),(22.5,12,4.6),(22,16.5,4.2),(4.5,13,4.6),(5,17.5,4.2),(9,19,3.6),(19,19,3.6))
    hair = {(x, y) for x in range(-1, 29) for y in range(-1, 25) if any((x-a)**2+(y-b)**2 <= q*q for a, b, q in curls)}
    face = {(x, y) for x in range(28) for y in range(24) if ((x-13.5)/6.6)**2+((y-14)/6.2)**2 <= 1}
    fringe = {7:13, 8:12, 9:11, 10:11, 11:11, 12:10, 13:9, 14:10, 15:11, 16:11, 17:11, 18:12, 19:13, 20:14}
    px = {}
    for x, y in hair:
        edge = any((x+a, y+b) not in hair for a, b in ((1,0),(-1,0),(0,1),(0,-1)))
        px[x, y] = "#6a473f" if edge else "#33211f"
    for x, y in ((6,6),(7,5),(8,5),(12,3),(13,3),(20,5),(21,6),(3,12),(3,13),(24,12),(24,13),(5,18),(22,18),(10,7),(17,6)): px[x, y] = "#8b6358"
    for x, y in face:
        if y >= fringe.get(x, 12): px[x, y] = sk2 if y == fringe.get(x, 12) or y > 18 else sk
    for x, y in ((20,14),(21,14),(20,15),(21,15),(20,16)): px[x, y] = sk2 if x == 20 else sk      # ear
    for x, y in ((8,16),(9,16),(17,16),(18,16),(19,16)): px[x, y] = "#b5584c"                     # blush
    px[13, 18] = px[14, 18] = "#5a2b28"
    for x, y in ((14,1),(15,0),(16,-1),(17,-1),(18,0)): px[x, y] = "#6a473f"                      # loose curl
    hx, hy = 113, 62 if awake else 63
    o.append(f'<g class="{"think" if awake else "breathe"}">')
    for y in sorted({b for _, b in px}):                    # merge runs to keep the file small
        x = -1
        while x < 29:
            c, n = px.get((x, y)), 1
            while c and px.get((x+n, y)) == c: n += 1
            if c: r(hx+x, hy+y, n, 1, c)
            x += n
    if awake:
        for x in (10, 16): r(hx+x, hy+13, 2, 3, "#1a0f10"); r(hx+x+1, hy+13, 1, 1, "#fff")
        for x in (10, 16): r(hx+x, hy+13, 2, 2, sk, 'class="blink"')
    else:
        for x in (9, 16): r(hx+x, hy+14, 1, 1, "#1a0f10"); r(hx+x+1, hy+15, 2, 1, "#1a0f10"); r(hx+x+3, hy+14, 1, 1, "#1a0f10")
    o.append('</g>')
    if awake: r(133, 86, 3, 6, sk); r(131, 82, 3, 5, sk); r(129, 81, 4, 2, sk)      # hand on chin
    # thought bubble
    bub = "#fbf7ff"
    r(138, 64, 1, 1, bub); r(139, 61.5, 2, 2, bub)
    r(138, 46, 12, 14, bub); r(137, 47, 14, 12, bub)
    if awake:
        o.append('<g class="load">')
        for k in range(3): r(139.5+k*3.5, 52, 2, 2, "#7f63d6", f'class="dot" style="animation-delay:{k*.25}s"')
        o.append('</g><g class="idea">')
        r(142, 48, 4, 1, "#f2b01e"); r(141, 49, 6, 4, "#f2b01e"); r(142, 53, 4, 1, "#f2b01e"); r(142, 49, 2, 2, "#fff0a8")
        r(142.5, 54, 3, 1, "#8f84ab"); r(142.5, 55.5, 3, 1, "#8f84ab")
        r(139, 50, 1, 1, "#f2b01e"); r(148, 50, 1, 1, "#f2b01e"); r(139, 47.5, 1, 1, "#f2b01e"); r(148, 47.5, 1, 1, "#f2b01e")
        o.append('</g>')
    else:
        for k, (x, y, rows) in enumerate(((138, 54, "1111 0010 0100 1111"), (143, 47, "111111 000011 000110 001100 011000 111111"))):
            o.append(f'<g class="zz" style="animation-delay:{k*.5}s">'); sprite(x, y, rows.split(), {"1": "#5f47ad"}); o.append('</g>')

    # the bird: grows with active days this year, never shrinks until New Year
    stage = max(i for i, (n, _) in enumerate(STAGES) if active >= n)
    nap = stage > 0 and quiet > NAP_AFTER
    r(26, 113, 32, 2, "#4a2f28"); r(41, 101, 2, 13, "#855437"); r(24, 99, 36, 2, "#a8714c")
    pal = {"Y":"#ffd84a","K":"#15111f","B":"#a9c3d6","G":"#1fa56b","M":"#8a3b2a","D":"#6b2c22","L":"#3c2a2a",
           "N":"#9a7350","n":"#7c5a3e","C":"#d9bb8c","E":"#f4ead2","e":"#d8c6a0","S":"#b98d4f","s":"#8d6836"}
    if nap: pal["K"] = pal["D"]
    if stage < 2:
        sprite(32, 94, ["S.sSsSsSsSsSsSsSs.S", "SsSsSsSsSsSsSsSsSsS", ".sSsSsSsSsSsSsSsSs.", "..SsSsSsSsSsSsSsS..", "...sSsSsSsSsSsSs..."], pal)
    o.append(f'<g class="{"rock" if stage == 0 else "bob"}">')
    if stage == 0:
        sprite(37, 84, ["...EEE...","..EEEEE..",".EEEEEEe.",".EeEEEEe.","EEEEEEeee","EEEEEEEee","EEeEEEeee","EEEEEEeee",".EEEEeee.","..eeeee.."], pal)
    elif stage == 1:
        sprite(36, 83, ["....CC.....","...CCCC....","..CCCCCC...","..CCCKCCB..","..CCCCCBB..",".CCCCCCC...","CCNCCCCC...","CNNNCCCC...","CCNNCCC....",".CCCCCC....","..CCCC....."], pal)
    elif stage == 2:
        sprite(33, 84, ["........NNN....",".......NNNNN...",".......NNKNBB..",".......CCNB....","......NCCC.....","....NNNNCC.....","..NnnnNNNC.....","NNnnnNNNN......",
                        "nnnNNNNN.......","nn.NNNN........","n...NN.........","....L.L........","....L.L........","....L.L........","...LL.LL......."], pal)
    else:
        grown = stage >= 4
        if grown:       # plumes: arching curves from the lower back, longer at full display
            n, size = (7, 15) if stage == 4 else (15, 25)
            for a in range(n):
                t = a/(n-1); ex = 33 - size*(.95 - .55*t*t); ey = 96 - size*(.05 + .8*t)
                mx, my = 33 - size*.35, 92 - size*(.35 + .9*t)
                seen = set()
                for q in range(41):
                    u = q/40
                    X = round((1-u)**2*35 + 2*u*(1-u)*mx + u*u*ex); Y = round((1-u)**2*92 + 2*u*(1-u)*my + u*u*ey)
                    if (X, Y) in seen: continue
                    seen.add((X, Y)); r(X, Y, 1, 1, "#ffe0c0" if u > .88 else "#ff9a55" if a % 2 else "#f0602c")
        if not grown: pal.update({"G": "#7c5a3e", "M": "#94573a", "D": "#6f3f2b", "Y": "#c9a24a"})
        sprite(30, 80, ["............YYYY...","...........YYYYYY..","...........YYYKYBB.","...........GGGYYBBB","...........GGGGB...","..........MGGGG....",
                        ".........MMMGG.....","......MMMMMMMM.....","....MMDDMMMMMM.....","...MDDDDDMMMMM.....","..MDDDDDMMMMM......",".MDDDDMMMMMM.......",
                        "MDDMMMMMMMM........","DDD..MMMMM.........","DD.....MM..........","D.....L.L..........","......L.L..........","......L.L..........",".....LL.LL........."], pal)
    o.append('</g>')
    if nap:
        for k in range(3): o.append(f'<text class="steam" x="{(50+k*3)*P}" y="{(82-k*3)*P}" fill="#cdbfe8" style="animation-delay:-{k*.8}s;font-size:{11+k*3}px">z</text>')
    o.append(f'<text x="{62*P}" y="{100*P}" fill="#ffe08a">{STAGES[stage][1]}</text>')
    if stage + 1 < len(STAGES):
        lo, hi_ = STAGES[stage][0], STAGES[stage+1][0]
        r(62, 102, 24, 3, "#2b1813"); r(62.5, 102.5, 23*(active-lo)/(hi_-lo), 2, "#7ff0b2")
        note = f"{active}/{hi_} days"
    else:
        note = f"{active} days"
    o.append(f'<text x="{62*P}" y="{109*P}" fill="#e9cdb4" style="font-size:10.5px">{note}</text>')

    bits = [city.upper()[:16], "DAY" if day else "NIGHT"] + ([sky_now] if sky_now else []) + ([f"{temp}°C"] if temp is not None else [])
    o.append(f'<text x="{7*P}" y="{17.7*P}" fill="#cdbfe8" style="font-size:12px">{escape(" · ".join(bits))}</text>')
    css = f"""text{{font:700 11.5px ui-monospace,SFMono-Regular,Menlo,Consolas,'DejaVu Sans Mono',monospace;white-space:pre}}
.scroll{{animation:s {len(lines)*1.8:g}s linear infinite}}@keyframes s{{to{{transform:translateY(-{loop}px)}}}}
.hot:hover{{transform:translateY(-4px);filter:brightness(1.25)}}
.tw{{animation:t 4s steps(2) infinite}}@keyframes t{{50%{{opacity:.2}}}}
.led{{animation:t 1.7s steps(2) infinite}}
.wave{{animation:v 3s steps(3) infinite alternate}}@keyframes v{{to{{transform:translateX(12px)}}}}
.cloud{{animation:c 60s linear infinite alternate}}@keyframes c{{to{{transform:translateX(70px)}}}}
.sway{{animation:y 4s steps(2) infinite alternate}}@keyframes y{{to{{transform:translateX(4px)}}}}
.bob{{animation:b 2.4s steps(2) infinite alternate}}@keyframes b{{to{{transform:translateY(-4px)}}}}
.rock{{animation:k 3s steps(1) infinite;transform-box:fill-box;transform-origin:50% 100%}}@keyframes k{{80%{{transform:rotate(-5deg)}}87%{{transform:rotate(5deg)}}94%{{transform:none}}}}
.bolt{{opacity:0;animation:l 7s steps(1) infinite}}@keyframes l{{90%{{opacity:1}}92%{{opacity:0}}94%{{opacity:1}}97%{{opacity:0}}}}
.think{{animation:b 3.2s steps(2) infinite alternate}}.breathe{{animation:h 3.6s steps(2) infinite alternate}}@keyframes h{{to{{transform:translateY(4px)}}}}
.blink{{opacity:0;animation:n 4.5s steps(1) infinite}}@keyframes n{{94%{{opacity:1}}98%{{opacity:0}}}}
.idea{{animation:i 8s steps(1) infinite}}@keyframes i{{0%{{opacity:0}}50%{{opacity:1}}}}
.load{{opacity:0;animation:j 8s steps(1) infinite}}@keyframes j{{0%{{opacity:1}}50%{{opacity:0}}}}
.dot{{animation:d 1s steps(2) infinite}}@keyframes d{{50%{{transform:translateY(-6px)}}}}
.zz{{animation:z 3s steps(1) infinite}}@keyframes z{{0%{{opacity:.15}}25%{{opacity:1}}}}
.steam{{animation:e 2.4s steps(4) infinite}}@keyframes e{{0%{{opacity:.7}}to{{opacity:0;transform:translateY(-12px)}}}}
.rain{{animation:r .8s linear infinite}}@keyframes r{{to{{transform:translateY(88px)}}}}
@media (prefers-reduced-motion:reduce){{*{{animation:none!important}}}}"""
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W*P} {H*P}" role="img" aria-label="{escape(NAME.title())}: pixel room overlooking a harbour, with a pet bird that grows with GitHub activity">'
            f'<style>{css}</style><clipPath id="f"><rect width="{W*P}" height="{H*P}" rx="12"/></clipPath>'
            f'<g clip-path="url(#f)" shape-rendering="crispEdges">{"".join(o)}</g></svg>')

def crop(svg, x0, x1):
    return svg.replace(f'viewBox="0 0 {W*P} {H*P}"', f'viewBox="{x0*P} 0 {(x1-x0)*P} {H*P}"', 1)

def readme_block(user, books, badges):
    """Three images on one line with no spaces, so they join up into one picture."""
    base = f"https://raw.githubusercontent.com/{user}/{user}/room"
    listing = lambda head, items: "&#10;".join([head] + ["• " + escape(t) for t in items])
    about = {
        "room": (f"{base}/scene.svg", "Open the full room", f"{escape(NAME.title())}: an animated pixel room with a pet bird that grows with my GitHub activity"),
        "trophies": (f"https://github.com/{user}?tab=achievements",
                     listing("My GitHub achievements", [badge_label(*b) for b in badges.items()] or ["none yet"]), "Trophy shelf"),
        "bookcase": (f"https://github.com/{user}?tab=repositories", listing("My projects", [b[0] for b in books]), "Bookshelf"),
    }
    return '<p align="center">' + "".join(
        f'<a href="{href}" title="{tip}"><img src="{base}/{k}.svg" width="{(x1-x0)*100/W:g}%" align="top" alt="{alt}" title="{tip}"></a>'
        for k, (x0, x1) in SLICES.items() for href, tip, alt in [about[k]]) + "</p>"

if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--user", default=os.getenv("GITHUB_REPOSITORY_OWNER", ""))
    user = a.parse_args().user
    repos, lines, badges, art, (active, quiet), (city, lat, lon) = [], [], {}, {}, (0, 0), (CITY, LAT, LON)
    if user:
        repos = projects(user)          # if GitHub itself is down, stop and keep the old picture
        lines = commits(user, repos)
        active, quiet = activity(user)  # same here: never show a wrong bird
        badges = attempt("Achievements", lambda: achievements(user), {})
        art = attempt("Badge pictures", lambda: badge_art(user), {})
        city, lat, lon = attempt("Location", lambda: place(user), (CITY, LAT, LON))
    hour = datetime.now(timezone(timedelta(hours=UTC_OFFSET))).hour
    day, sky_now, temp = attempt("Weather", lambda: weather(lat, lon), (6 <= hour < 18, "", None))
    books = [(r["name"], r["language"]) for r in repos]
    have = {n.lower().replace("-", " ") for n, _ in books}
    books += [b for b in EXTRA_BOOKS if b[0].lower() not in have]
    print(f"{len(repos)} projects, {len(lines)} commits, {active} active days, badges: {badges or BADGES}")
    root = Path(__file__).resolve().parent.parent
    out = root/"assets"
    out.mkdir(exist_ok=True)
    svg = draw(lines or INTRO, books, badges or BADGES, art, active, quiet, city, day, sky_now or "CLEAR", temp)
    (out/"scene.svg").write_text(svg, encoding="utf-8")
    for name, (x0, x1) in SLICES.items():
        part = svg if name == "trophies" else re.sub(r"<image [^>]*/>", "", svg)    # badge art is heavy
        (out/f"{name}.svg").write_text(crop(part, x0, x1), encoding="utf-8")
    print("Wrote", out)
    # a failed badge lookup must not blank the hover text, so keep the old block then
    if user and (badges or BADGES):
        readme = root/"README.md"
        old = readme.read_text(encoding="utf-8")
        new = re.sub(r"(<!-- room:start -->\n).*?(\n<!-- room:end -->)",
                     lambda m: m[1] + readme_block(user, books, badges or BADGES) + m[2], old, flags=re.S)
        if new != old:
            readme.write_text(new, encoding="utf-8", newline="\n")
            print("Updated README.md")

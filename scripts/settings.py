#!/usr/bin/env python3
"""Makes the GitHub repo match .github/settings.json (About text, topics, labels).
  python3 scripts/settings.py            check the file and show what would change
  python3 scripts/settings.py --apply    make the changes (used by the workflow)
Labels use GITHUB_TOKEN. The About text and topics need a SETTINGS_TOKEN, because the
workflow's own token is not allowed to edit them. Labels not in the file are left alone.
"""
import json, os, re, sys, urllib.parse, urllib.request
from pathlib import Path

REPO = os.getenv("GITHUB_REPOSITORY") or "T-vanariu/T-vanariu"
API = f"https://api.github.com/repos/{REPO}"

def call(path="", method="GET", body=None, token=None):
    h = {"User-Agent": "repo-settings", "Accept": "application/vnd.github+json"}
    if token: h["Authorization"] = "Bearer " + token
    data = json.dumps(body).encode() if body is not None else None
    with urllib.request.urlopen(urllib.request.Request(API + path, data, h, method=method), timeout=20) as r:
        return json.load(r)

def problems(s):
    names = [l["name"].lower() for l in s["labels"]]
    if len(s["description"]) > 350: yield "description is over 350 characters"
    if len(s["topics"]) > 20: yield "more than 20 topics"
    if len(set(names)) != len(names): yield "duplicate label names"
    for t in s["topics"]:
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,49}", t): yield f"bad topic: {t}"
    for l in s["labels"]:
        if not re.fullmatch(r"[0-9a-f]{6}", l["color"]): yield f"bad color on label: {l['name']}"
        if len(l["name"]) > 50 or len(l["description"]) > 100: yield f"label text too long: {l['name']}"

def main(apply):
    want = json.loads((Path(__file__).resolve().parent.parent/".github"/"settings.json").read_text(encoding="utf-8"))
    bad = list(problems(want))
    if bad: sys.exit("settings.json: " + "; ".join(bad))
    token, admin = os.getenv("GITHUB_TOKEN"), os.getenv("SETTINGS_TOKEN")

    have = {l["name"].lower(): l for l in call("/labels?per_page=100", token=token)}
    for l in want["labels"]:
        old = have.get(l["name"].lower())
        if old and all(old[k] == l[k] for k in l): continue
        print("update" if old else "create", "label:", l["name"])
        if not apply: continue
        if old: call("/labels/" + urllib.parse.quote(old["name"], safe=""), "PATCH", {"new_name": l["name"], "color": l["color"], "description": l["description"]}, token)
        else: call("/labels", "POST", l, token)

    repo = call(token=token)
    about, topics = repo["description"] != want["description"], set(repo["topics"]) != set(want["topics"])
    if about: print("update About text:", want["description"])
    if topics: print("update topics:", ", ".join(want["topics"]))
    if apply and (about or topics):
        if not admin:
            print("::warning::About text and topics not applied: add a SETTINGS_TOKEN secret, or set them by hand.")
            return
        if about: call("", "PATCH", {"description": want["description"]}, admin)
        if topics: call("/topics", "PUT", {"names": want["topics"]}, admin)

if __name__ == "__main__":
    main("--apply" in sys.argv[1:])

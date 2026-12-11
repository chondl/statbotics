"""Bytes a visitor needs per focus page kind, from sizes.tsv (transfer bytes with
Accept-Encoding: gzip, deflate, br, zstd) and the live HTML saved in html/.
Scripts: every <script src> and stylesheet in the page's HTML except the nomodule
polyfills (a modern browser skips them). Data files: the sets listed below, from the
fetchers in frontend/src/api (see C-delivery.md for the reasoning).

Usage: python3 -I page_bytes.py DIR   (DIR holds sizes.tsv and html/)
"""
import csv
import os
import re
import sys

d = sys.argv[1]
rows = list(csv.DictReader(open(os.path.join(d, "sizes.tsv")), delimiter="\t"))
site = {}
data = {}
for r in rows:
    if r["origin"] == "site":
        site[r["label"]] = int(r["transfer_bytes"])
    else:
        data[r["label"]] = int(r["transfer_bytes"])
url_bytes = {}
for line in open(os.path.join(d, "urls.tsv")):
    o, label, url = line.rstrip("\n").split("\t")
    if o == "site" and label in site:
        url_bytes[url.replace("https://statbotics.popcornpenguins.com", "")] = site[label]

PAGES = {
    "home": ("live_index.html", "html /", ["home/listing", "home/live"]),
    "teams": ("live_teams.html", "html /teams", ["index manifest", "team_years/2027 top 100"]),
    "team (/team/254, season 2026 file)": ("live__shell_team.html", "html /team/254 (rewrite)",
             ["index manifest", "team part 0", "team/254", "team/254/2026"]),
    "event": ("live__shell_event.html", "html /event/2026cmptx (rewrite)", ["index manifest", "event/2026cmptx"]),
    "match": ("live__shell_match.html", "html /match/2026cmptx_f1m1 (rewrite)", ["index manifest", "event/2026cmptx"]),
}
NAV = ["index manifest", "teams/all", "events/all"]
print("| page kind | HTML | CSS | scripts (n) | site total | data before content drawn | total | navbar lists (not before content) |")
print("|---|---|---|---|---|---|---|---|")
for kind, (html, hlabel, files) in PAGES.items():
    text = open(os.path.join(d, "html", html)).read()
    js = [m for m in re.findall(r'<script[^>]*src="([^"]+)"[^>]*>', text)]
    tags = re.findall(r'<script[^>]*>', text)
    nomod = {re.search(r'src="([^"]+)"', t).group(1) for t in tags if "nomodule" in t and "src=" in t}
    js = [j for j in dict.fromkeys(js) if j not in nomod]
    css = list(dict.fromkeys(re.findall(r'<link[^>]*rel="stylesheet"[^>]*href="([^"]+)"', text)))
    missing = [u for u in js + css if u not in url_bytes]
    jsb = sum(url_bytes.get(u, 0) for u in js)
    cssb = sum(url_bytes.get(u, 0) for u in css)
    hb = site[hlabel]
    db = sum(data[f] for f in files)
    nav = sum(data[f] for f in NAV if f not in files)
    print(f"| {kind} | {hb:,} | {cssb:,} | {jsb:,} ({len(js)}) | {hb + cssb + jsb:,} | {db:,} | {hb + cssb + jsb + db:,} | {nav:,} |"
          + (f" missing sizes: {missing}" if missing else ""))

#!/usr/bin/env python3
"""Check at the end of a ship (community round 1, item 16).

Opens one page of each kind, for the live seasons and three past ones, in a real
browser (playwright-cli) and fails if

  * any request a page made went to the mirror's server (the API hostname), or
  * a page shows the status line for missing data, or renders no data marker (pages
    include team 254 and one listed inactive team chosen from teams/all), or
  * a page's HTML is not sent `public, max-age=14400`, or a `/_next/static/` file not
    `public, max-age=31536000, immutable`, or
  * a file of the previous shipped build (from the archive of carried build files,
    read through site_static.open_archive) answers other than 200 (only when --archive
    is given), or
  * with --commit, the server's `/info` `RELEASE_COMMIT` or the home page's
    `statbotics-release` meta names another commit (without it: `commit: not asked`), or
  * with --workers, Cloudflare's configuration lets a Worker run on a request a page
    makes: a Worker route on the site's or the data address's host names a Worker other
    than the site's own, or the site's Worker runs a script (it is assets-only). The rule
    reads the configuration once; it waits for nothing.

It reports; it does not roll back. Usage:

  ship_check.py --site https://statbotics.popcornpenguins.com \
      --api-host api-statbotics.popcornpenguins.com [--curr 2027 --trailing 2026] \
      [--archive gs://BUCKET/site-builds | r2://statbotics-private/site-builds] \
      [--workers] [--commit HEX]

Secrets: POPCORNPENGUINS_CLOUDFLARE_API_TOKEN and POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID
from the environment, only with --workers; a missing one fails naming it. Nothing is
printed from them.
"""
import argparse
import fnmatch
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib

import site_static

MISSING_TEXT = "Could not load this page's data"
SESSION = "shipcheck"
CF_API = "https://api.cloudflare.com/client/v4"
SITE_WORKER = "statbotics-site"
RELEASE_META = re.compile(r'<meta\s+name="statbotics-release"\s+content="([^"]*)"')


def cli(*args, timeout=90):
    r = subprocess.run(["playwright-cli", f"-s={SESSION}", *args], capture_output=True, text=True, timeout=timeout)
    return r.stdout


def evaluate(js):
    """The value an expression returns in the page, or None when playwright-cli printed no
    result. A result that is not JSON raises: the check cannot judge the page."""
    out = cli("eval", js)
    m = re.search(r'### Result\n(.*?)\n###', out + "\n###", re.S)
    if not m:
        return None
    v = json.loads(m.group(1))
    return json.loads(v) if isinstance(v, str) and v[:1] in "[{" else v


def cloudflare_env():
    """(token, account) from the environment; a missing one fails naming it."""
    for name in ("POPCORNPENGUINS_CLOUDFLARE_API_TOKEN", "POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID"):
        if name not in os.environ or not os.environ[name]:
            sys.exit(f"ship-check: {name} is not set")
    return os.environ["POPCORNPENGUINS_CLOUDFLARE_API_TOKEN"], os.environ["POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID"]


def worker_problems(scripts, site_host, data_host, site_worker=SITE_WORKER):
    """What in the account's Worker scripts (each with its routes) lets a Worker run on a
    request a page makes."""
    problems = []
    site = [s for s in scripts if s.get("id") == site_worker]
    if not site:
        problems.append(f"no Worker {site_worker} in the account")
    elif site[0].get("has_modules"):
        problems.append(f"the site's Worker {site_worker} runs a script; it must be assets-only")
    for s in scripts:
        for route in s.get("routes") or []:
            host = route.get("pattern", "").split("/")[0]
            script = route.get("script") or s.get("id")
            for page_host in (site_host, data_host):
                if fnmatch.fnmatch(page_host, host) and script != site_worker:
                    problems.append(f"Worker route {route.get('pattern')} on {page_host} names {script}")
    return problems


def worker_rule(site_host, data_host, site_worker=SITE_WORKER, token=None, account=None,
                opener=urllib.request.urlopen):
    """The Worker rule, from one read of Cloudflare's configuration. No wait."""
    if token is None or account is None:
        token, account = cloudflare_env()
    req = urllib.request.Request(f"{CF_API}/accounts/{urllib.parse.quote(account)}/workers/scripts",
                                 headers={"Authorization": "Bearer " + token})
    with opener(req, timeout=60) as r:
        answer = json.loads(r.read())
    if not answer.get("success"):
        return ["Cloudflare refused the Worker scripts list: "
                + "; ".join(str(e.get("message")) for e in answer.get("errors") or [])]
    return worker_problems(answer["result"], site_host, data_host, site_worker)


def commit_problems(fetch, site, api_host, commit, say=print):
    """With a commit, the server's /info RELEASE_COMMIT and the home page's release meta
    must name it; without one, says `commit: not asked`."""
    if commit is None:
        say("commit: not asked")
        return []
    problems = []
    status, _, body = fetch(f"https://{api_host}/info")
    served = json.loads(body).get("RELEASE_COMMIT") if status == 200 else None
    if served != commit:
        problems.append(f"https://{api_host}/info RELEASE_COMMIT is {served!r} (status {status}), want {commit}")
    status, _, body = fetch(site + "/")
    m = RELEASE_META.search(body) if status == 200 else None
    page = m.group(1) if m else None
    if page != commit:
        problems.append(f"{site}/ statbotics-release meta is {page!r} (status {status}), want {commit}")
    if not problems:
        say(f"commit: {commit[:12]} on the server and the pages")
    return problems


def read_builds(archive_url):
    """builds.json of the archive of carried build files, gs:// or r2://."""
    return site_static.open_archive(archive_url).read_builds()


def pages(curr, trailing, past):
    out = [("home", "/"), ("teams current", "/teams"), ("events current", "/events"), ("matches", "/matches"),
           ("compare", "/compare"), ("api page", "/docs/api")]
    for y in [trailing] + past:
        if y is None:
            continue
        out += [(f"teams {y}", f"/teams?year={y}"), (f"events {y}", f"/events?year={y}"),
                (f"noteworthy {y}", f"/matches?year={y}")]
    return out


HTML_CACHE = "public, max-age=14400"
STATIC_CACHE = "public, max-age=31536000, immutable"
HTML_PAGES = ["/", "/teams", "/team/254"]
STATIC_SRC = re.compile(r'["\'](/_next/static/[^"\'?#]+\.js)["\']')


def http_get(url):
    """(status, headers with lower-case names, body text) of one GET."""
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; ship-check)"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, {k.lower(): v for k, v in r.headers.items()}, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, {k.lower(): v for k, v in e.headers.items()}, ""


def hosting_problems(fetch, site, builds):
    """How the site's files are kept by browsers, and that carried build files are served.

    Fails when a page's HTML is not sent exactly HTML_CACHE, when a `/_next/static/` file
    is not sent exactly STATIC_CACHE, or when a file of the previous shipped build (one the
    newest shipped build does not also have) answers other than 200. `builds` is the
    archive's builds.json; with one shipped build there is no previous build to check.
    """
    problems = []
    static = None
    for path in HTML_PAGES:
        status, headers, body = fetch(site + path)
        cc = headers.get("cache-control")
        if status != 200 or cc != HTML_CACHE:
            problems.append(f"HTML {path}: status {status}, Cache-Control {cc!r} (want {HTML_CACHE!r})")
        if static is None:
            m = STATIC_SRC.search(body)
            static = m.group(1) if m else None
    if static is None:
        problems.append("the pages name no /_next/static/ script file")
    else:
        status, headers, _ = fetch(site + static)
        cc = headers.get("cache-control")
        if status != 200 or cc != STATIC_CACHE:
            problems.append(f"{static}: status {status}, Cache-Control {cc!r} (want {STATIC_CACHE!r})")

    shipped = sorted((b for b in builds if b.get("shipped_at")), key=lambda b: b["shipped_at"])
    if len(shipped) >= 2:
        prev, latest = shipped[-2], shipped[-1]
        only_prev = sorted(set(prev["files"]) - set(latest["files"]))
        if only_prev:
            path = f"/_next/static/{only_prev[0]}"
            status, _, _ = fetch(site + path)
            if status != 200:
                problems.append(f"{path} of the previous shipped build {prev['build_id']} answers {status}")
    return problems


TEAM_PART_STARTS = [0, 1000, 2000, 3000, 4000, 5000, 6000, 7000, 8000, 9000, 10000]
INACTIVE_TRIES = 20


def http_get_bytes(url):
    """(status, body bytes) of one GET. No answer at all raises."""
    req = urllib.request.Request(url, headers={"User-Agent": "ship-check"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, b""


def inactive_team(get, data, curr):
    """(team, None), a team teams/all lists as inactive, with no row in the season list of
    the current or (while the index names one) trailing season, whose team/{n} names at
    least one season, chosen from the live data; or (None, problem). Its page must draw
    that season:
    a page that shows the status line or "Team not found" for it means its team/{n} or the
    page's handling of it is broken. A candidate with no team/{n} is itself a problem
    (every listed team has one). Teams whose team/{n} holds no season are skipped: their
    page says "Team not found" by design."""
    def read(key):
        status, body = get(f"{data}/{key}.bin")
        return json.loads(zlib.decompress(body)) if status == 200 else None

    index = read("manifest")
    if index is None:
        return None, "manifest.bin cannot be read"
    teams_key = (index.get("blobs") or {}).get("teams/all")
    listed = read(teams_key) if teams_key else None
    if listed is None:
        return None, "teams/all cannot be read"
    live_rows = set()
    for y in [curr, index.get("trailing_year")]:
        key = (index.get("blobs") or {}).get(f"team_years/{y}") if y else None
        season = read(key) if key else None
        if key and season is None:
            return None, f"team_years/{y} cannot be read"
        live_rows |= {int(r["team"]) for r in (season or {}).get("team_years", [])}
    inactive = sorted(int(t["team"]) for t in listed
                      if t.get("active") is False and int(t["team"]) not in live_rows)
    # From the middle of the list outwards: an ordinary inactive team, not the edge cases
    # at either end (team 0, packed second-robot ids).
    mid = len(inactive) // 2
    order = sorted(inactive, key=lambda n: abs(inactive.index(n) - mid))[:INACTIVE_TRIES]
    parts = {}
    for n in order:
        start = max(s for s in TEAM_PART_STARTS if s <= n % 65536)
        if start not in parts:
            key = (index.get("team_parts") or {}).get(str(start))
            parts[start] = ((read(key) or {}).get("blobs") or {}) if key else {}
        key = parts[start].get(f"team/{n}")
        if not key:
            # Every listed team has its team/{n}: one without is the defect itself.
            return None, f"listed inactive team {n} has no team/{{n}} in its team part file"
        team = read(key)
        if team is None:
            return None, f"team/{n} ({key}) cannot be read"
        if team.get("team_years"):
            return n, None
    return None, f"none of {len(order)} inactive listed teams has a team/{{n}} with a season"


EVENTS = {2026: ("2026cancmp", "2026cancmp_qm10"), 2025: ("2025casf", "2025casf_qm10"),
          2019: ("2019casj", "2019casj_qm10"), 2010: ("2010sdc", "2010sdc_qm10"), 2003: ("2003ca", "2003ca_qm10")}
TEAM = 254


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--site", required=True)
    ap.add_argument("--api-host", required=True)
    ap.add_argument("--data-url", default="https://data-statbotics.popcornpenguins.com")
    ap.add_argument("--curr", type=int, default=2027)
    ap.add_argument("--trailing", type=int, default=2026)
    ap.add_argument("--past", default="2025,2019,2010")
    ap.add_argument("--workers", action="store_true", help="check the Worker rule (needs the Cloudflare token)")
    ap.add_argument("--site-worker", default=SITE_WORKER)
    ap.add_argument("--wait", type=float, default=6.0)
    ap.add_argument("--archive", help="archive of carried build files, gs://BUCKET/site-builds or r2://BUCKET/site-builds")
    ap.add_argument("--commit", help="the commit shipped; the server and the pages must name it")
    a = ap.parse_args()
    past = [int(y) for y in a.past.split(",") if y]

    failures = []
    if a.workers:
        site_host = urllib.parse.urlsplit(a.site).hostname
        data_host = urllib.parse.urlsplit(a.data_url).hostname
        for p in worker_rule(site_host, data_host, a.site_worker):
            failures.append(p)
            print(f"FAIL  workers  {p}")
        print(f"workers: rule checked on {site_host} and {data_host}")
    else:
        print("note: no --workers, so the Worker rule is not checked")
    for p in commit_problems(http_get, a.site, a.api_host, a.commit):
        failures.append(p)
        print(f"FAIL  commit  {p}")
    builds = read_builds(a.archive) if a.archive else []
    if not a.archive:
        print("note: no --archive, so no file of the previous shipped build is checked")
    for p in hosting_problems(http_get, a.site, builds):
        failures.append(p)
        print(f"FAIL  hosting  {p}")

    plist = pages(a.curr, a.trailing, past)
    plist.append((f"team {TEAM}", f"/team/{TEAM}"))
    gone, problem = inactive_team(http_get_bytes, a.data_url.rstrip("/"), a.curr)
    if problem:
        failures.append(f"inactive team: {problem}")
        print(f"FAIL  inactive team  {problem}")
    else:
        plist.append((f"inactive team {gone}", f"/team/{gone}"))
    for y in [a.trailing] + past:
        if y in EVENTS:
            ev, match = EVENTS[y]
            plist += [(f"event {ev}", f"/event/{ev}"), (f"match {match}", f"/match/{match}"),
                      (f"team {TEAM} in {y}", f"/team/{TEAM}/{y}")]

    cli("open", a.site + "/docs/api")
    for name, path in plist:
        cli("goto", a.site + path)
        time.sleep(a.wait)
        res = evaluate(
            "() => JSON.stringify({text: document.body.innerText.slice(0, 20000), "
            "urls: performance.getEntriesByType('resource').map(e => e.name)})")
        if not isinstance(res, dict):
            failures.append(f"{name} {path}: page did not load")
            print(f"FAIL  {name:24} {path}  (no result)")
            continue
        bad = [u for u in res["urls"] if a.api_host in u]
        problems = []
        if bad:
            problems.append(f"{len(bad)} request(s) to the mirror's server, first: {bad[0]}")
        if MISSING_TEXT in res["text"]:
            problems.append("shows the missing-data status line")
        if len(res["text"]) < 200:
            problems.append("page is nearly empty")
        if re.search(r"\b(Event|Team|Match|Page) not found\b", res["text"]):
            problems.append("shows a not-found state")
        if problems:
            failures.append(f"{name} {path}: " + "; ".join(problems))
            print(f"FAIL  {name:24} {path}  " + "; ".join(problems))
        else:
            print(f"ok    {name:24} {path}  ({len(res['urls'])} requests)")
    cli("close")

    if failures:
        print(f"\nSHIP CHECK FAILED: {len(failures)} problem(s)")
        for f in failures:
            print("  " + f)
        sys.exit(1)
    print("\nSHIP CHECK PASSED")


if __name__ == "__main__":
    main()

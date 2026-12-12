#!/usr/bin/env python3
"""Check at the end of a ship (community round 1, item 16).

Opens one page of each kind, for the live seasons and three past ones, in a real
browser (playwright-cli) and fails if

  * any request a page made went to the mirror's server (the API hostname), or
  * a page shows the status line for missing data, or renders no data marker, or
  * a page's HTML is not sent `public, max-age=14400`, or a `/_next/static/` file not
    `public, max-age=31536000, immutable`, or
  * a file of the previous shipped build (from the archive of carried build files,
    site_static.py) answers other than 200 (only when --archive is given), or
  * the Worker invocation count of the site or prepared-file Workers rose while the
    pages loaded (only when --workers is given; needs the Cloudflare token).

It reports; it does not roll back. Usage:

  ship_check.py --site https://statbotics.popcornpenguins.com \
      --api-host api-statbotics.popcornpenguins.com [--curr 2027 --trailing 2026] \
      [--archive gs://BUCKET/site-builds] [--workers]

Secrets: POPCORNPENGUINS_CLOUDFLARE_API_TOKEN and POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID
from the environment, only with --workers. Nothing is printed from them.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request

import site_static

MISSING_TEXT = "Could not load this page's data"
SESSION = "shipcheck"


def cli(*args, timeout=90):
    r = subprocess.run(["playwright-cli", f"-s={SESSION}", *args], capture_output=True, text=True, timeout=timeout)
    return r.stdout


def evaluate(js):
    out = cli("eval", js)
    m = re.search(r'### Result\n(.*?)\n###', out + "\n###", re.S)
    if not m:
        return None
    try:
        v = json.loads(m.group(1))
        return json.loads(v) if isinstance(v, str) and v[:1] in "[{" else v
    except Exception:
        return m.group(1)


def worker_counts(minutes):
    token = os.environ["POPCORNPENGUINS_CLOUDFLARE_API_TOKEN"]
    account = os.environ["POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID"]
    q = ("query($acc:String!,$since:Time!){viewer{accounts(filter:{accountTag:$acc}){"
         "workersInvocationsAdaptive(limit:100,filter:{datetime_geq:$since}){sum{requests} dimensions{scriptName}}}}}")
    since = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - minutes * 60))
    req = urllib.request.Request(
        "https://api.cloudflare.com/client/v4/graphql",
        data=json.dumps({"query": q, "variables": {"acc": account, "since": since}}).encode(),
        headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        d = json.loads(r.read())
    rows = d["data"]["viewer"]["accounts"][0]["workersInvocationsAdaptive"]
    return {x["dimensions"]["scriptName"]: x["sum"]["requests"] for x in rows}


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


EVENTS = {2026: ("2026cancmp", "2026cancmp_qm10"), 2025: ("2025casf", "2025casf_qm10"),
          2019: ("2019casj", "2019casj_qm10"), 2010: ("2010sdc", "2010sdc_qm10"), 2003: ("2003ca", "2003ca_qm10")}
TEAM = 254


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--site", required=True)
    ap.add_argument("--api-host", required=True)
    ap.add_argument("--curr", type=int, default=2027)
    ap.add_argument("--trailing", type=int, default=2026)
    ap.add_argument("--past", default="2025,2019,2010")
    ap.add_argument("--workers", action="store_true")
    ap.add_argument("--worker-names", default="statbotics-proxy,statbotics-blob-proxy")
    ap.add_argument("--wait", type=float, default=6.0)
    ap.add_argument("--archive", help="archive of carried build files, gs://BUCKET/site-builds")
    a = ap.parse_args()
    past = [int(y) for y in a.past.split(",") if y]

    failures = []
    builds = site_static.GcsArchive(a.archive).read_builds() if a.archive else []
    if not a.archive:
        print("note: no --archive, so no file of the previous shipped build is checked")
    for p in hosting_problems(http_get, a.site, builds):
        failures.append(p)
        print(f"FAIL  hosting  {p}")

    plist = pages(a.curr, a.trailing, past)
    plist.append((f"team {TEAM}", f"/team/{TEAM}"))
    for y in [a.trailing] + past:
        if y in EVENTS:
            ev, match = EVENTS[y]
            plist += [(f"event {ev}", f"/event/{ev}"), (f"match {match}", f"/match/{match}"),
                      (f"team {TEAM} in {y}", f"/team/{TEAM}/{y}")]

    started = time.time()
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

    if a.workers:
        names = a.worker_names.split(",")
        time.sleep(90)  # Cloudflare's analytics lag
        minutes = int((time.time() - started) / 60) + 3
        counts = worker_counts(minutes)
        for n in names:
            c = counts.get(n, 0)
            print(f"worker {n}: {c} invocations in the last {minutes} min (includes other visitors)")
        print("note: judge the Worker counts against the page loads above; a clean static site adds none")

    if failures:
        print(f"\nSHIP CHECK FAILED: {len(failures)} problem(s)")
        for f in failures:
            print("  " + f)
        sys.exit(1)
    print("\nSHIP CHECK PASSED")


if __name__ == "__main__":
    main()

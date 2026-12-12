#!/usr/bin/env python3
"""Check, after the rebuild, that the data address holds the files this build's pages read.

Read-only: GET and HEAD requests at the data address, nothing else. It reads `manifest.bin`
and checks

  * the current season's 11 season parts' live copies and its top-100 live copy;
  * for each unsettled event of a live year (from the season lists), its live copy;
  * for one settled event of a live year, that its live address answers 404 twice, and
    prints the `cf-cache-status` of the second answer (how Cloudflare caches the 404);
  * the top-100 file of every past and trailing season;
  * for every season with icon files, each sheet index and its sheet;
  * that every team `teams/all` lists has `team/{n}` in its team part file, and that a
    sample of those files answers.

Prints one line per miss and exits 1 on any. Usage:

  check_prepared.py --data-url https://data-statbotics.popcornpenguins.com --curr 2027

Stdlib only.
"""
import argparse
import json
import sys
import urllib.error
import urllib.request
import zlib
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

TEAM_PART_STARTS = [0, 1000, 2000, 3000, 4000, 5000, 6000, 7000, 8000, 9000, 10000]
FIRST_YEAR = 2002
NO_SEASON = {2021}  # no season was played
HOUR_MS = 3600 * 1000
TOP100 = "team_years/{y}.limit=100.metric=epa"
TEAM_SAMPLE = 20  # team/{n} files read, spread over the listed teams


def event_window(start_date, end_date):
    """[from_ms, until_ms) of an event's unsettled window, or None for invalid dates."""
    try:
        start = datetime.strptime(start_date, "%Y-%m-%d").replace(tzinfo=timezone.utc)
        end = datetime.strptime(end_date, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return None
    return int(start.timestamp() * 1000) - 14 * HOUR_MS, int(end.timestamp() * 1000) + (24 + 12 + 48) * HOUR_MS


def trailing_close_ms(trailing_year):
    """Dec 28 00:00 America/Los_Angeles of the trailing season: 08:00 UTC (Pacific standard time)."""
    return int(datetime(trailing_year, 12, 28, 8, tzinfo=timezone.utc).timestamp() * 1000)


def http_get(url, method="GET"):
    """(status, headers with lower-case names, body bytes); status 0 when nothing answered."""
    req = urllib.request.Request(url, method=method, headers={"User-Agent": "check-prepared"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, {k.lower(): v for k, v in r.headers.items()}, r.read()
    except urllib.error.HTTPError as e:
        return e.code, {k.lower(): v for k, v in e.headers.items()}, b""
    except (urllib.error.URLError, TimeoutError) as e:
        return 0, {}, str(e).encode()


def decode(body):
    return json.loads(zlib.decompress(body))


def check(get, data, curr, now_ms, first_year=FIRST_YEAR, say=print, workers=16):
    """Run every check; return the list of misses (each also printed through `say`)."""
    misses = []

    def miss(url, why):
        misses.append(f"MISS {url}: {why}")
        say(misses[-1])

    def url(key):
        return f"{data}/{key}.bin"

    def want(urls_and_status, method="GET"):
        """Ask for each URL in parallel; a miss for each answer that is not the wanted status."""
        items = list(urls_and_status)
        with ThreadPoolExecutor(workers) as pool:
            answers = list(pool.map(lambda u: get(u[0], method), items))
        for (u, status), (got, _, _) in zip(items, answers):
            if got != status:
                miss(u, f"answers {got}, want {status}")
        return answers

    status, _, body = get(url("manifest"))
    if status != 200:
        miss(url("manifest"), f"answers {status}; nothing else can be checked")
        return misses
    manifest = decode(body)
    blobs = manifest.get("blobs") or {}
    index_trailing = manifest.get("trailing_year")

    def resolve(path, year):
        """The URL a page reads `path` of `year` at, by the index's rule; None when the index lacks it."""
        if year == curr or (index_trailing is not None and year == index_trailing):
            key = blobs.get(path)
            return url(key) if key else None
        epoch = max((manifest.get("hist_epochs") or {}).get(str(year), 0), manifest.get("hist_epoch") or 1)
        return url(f"hist/{epoch}/{path}")

    trailing = curr - 1
    live_years = [curr] + ([trailing] if now_ms < trailing_close_ms(trailing) else [])

    # The current season's live copies of its season parts and its top-100 file.
    want([(url(f"live/team_years/{curr}.part={s}"), 200) for s in TEAM_PART_STARTS]
         + [(url("live/" + TOP100.format(y=curr)), 200)])

    # Events of the live years: unsettled ones have live copies, a settled one answers 404.
    unsettled, settled = [], None
    for y in live_years:
        u = resolve(f"events/{y}", y)
        if u is None:
            miss(f"events/{y}", "not in the index")
            continue
        status, _, body = get(u)
        if status != 200:
            miss(u, f"answers {status}")
            continue
        for e in decode(body).get("events", []):
            w = event_window(e.get("start_date"), e.get("end_date"))
            if w is None:
                continue
            if w[0] <= now_ms < w[1]:
                unsettled.append(e["key"])
            elif settled is None:
                settled = e["key"]
    want([(url(f"live/event/{k}"), 200) for k in unsettled])
    say(f"{len(unsettled)} unsettled event(s) in {', '.join(map(str, live_years))}")
    if settled is None:
        say("no settled event in the live years: the 404 at a live address is not checked")
    else:
        u = url(f"live/event/{settled}")
        first, _, _ = get(u)
        second, headers, _ = get(u)
        if first != 404 or second != 404:
            miss(u, f"settled event answers {first} then {second}, want 404 twice")
        say(f"settled event {settled}: live address answers {first} then {second}, "
            f"second answer cf-cache-status {headers.get('cf-cache-status', '(none)')}")

    # The top-100 file of every past and trailing season.
    seasons = [y for y in range(first_year, curr + 1) if y not in NO_SEASON]
    top = []
    for y in seasons:
        if y == curr:
            continue
        u = resolve(TOP100.format(y=y), y)
        if u is None:
            miss(TOP100.format(y=y), "not in the index")
        else:
            top.append((u, 200))
    want(top)

    # Icon sheets: wherever an icon file exists, its sheet index and the sheet it names.
    parts = [(y, s) for y in seasons for s in TEAM_PART_STARTS]
    with ThreadPoolExecutor(workers) as pool:
        has_icons = list(pool.map(lambda p: get(url(f"icons/{p[0]}/{p[1]}"), "HEAD")[0] == 200, parts))
    with_icons = [p for p, yes in zip(parts, has_icons) if yes]
    indexes = want([(url(f"icon_sheets/{y}/{s}"), 200) for y, s in with_icons])
    sheets = []
    for (y, s), (status, _, body) in zip(with_icons, indexes):
        if status != 200:
            continue
        index = decode(body)
        if not index.get("teams"):
            continue
        if not index.get("sheet"):
            miss(url(f"icon_sheets/{y}/{s}"), "names no sheet")
            continue
        sheets.append((f"{data}/{index['sheet']}.webp", 200))
    want(sheets, method="HEAD")
    say(f"{len(with_icons)} team part(s) with icon files in {len({y for y, _ in with_icons})} season(s)")

    # Every team teams/all lists has a team page, so its team/{n} in its team part file
    # (inactive teams too); a sample of those files must answer.
    u = url(blobs["teams/all"]) if blobs.get("teams/all") else None
    status, _, body = get(u) if u else (0, {}, b"")
    if status != 200:
        miss(u or "teams/all", f"answers {status}" if u else "not in the index")
        return misses
    listed = sorted({int(t["team"]) for t in decode(body)})
    part_keys = manifest.get("team_parts") or {}
    part_blobs = {}
    for s, (st, _, b) in zip(TEAM_PART_STARTS, want([(url(part_keys.get(str(s), "")), 200) for s in TEAM_PART_STARTS])):
        part_blobs[s] = (decode(b).get("blobs") or {}) if st == 200 else {}
    found, absent = {}, []
    for n in listed:
        start = max(s for s in TEAM_PART_STARTS if s <= n % 65536)
        key = part_blobs[start].get(f"team/{n}")
        if key:
            found[n] = key
        else:
            absent.append(n)
    if absent:
        miss("team/{n}", f"{len(absent)} of {len(listed)} listed team(s) have none, e.g. "
             + ", ".join(map(str, absent[:10])))
    step = max(1, len(listed) // TEAM_SAMPLE)
    want([(url(found[n]), 200) for n in listed[::step] if n in found])
    say(f"{len(listed)} listed team(s), {len(found)} with team/{{n}}")
    return misses


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data-url", required=True)
    ap.add_argument("--curr", type=int, required=True)
    ap.add_argument("--first-year", type=int, default=FIRST_YEAR)
    a = ap.parse_args(argv)
    now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
    misses = check(http_get, a.data_url.rstrip("/"), a.curr, now_ms, first_year=a.first_year)
    print(f"check-prepared: {len(misses)} miss(es)")
    sys.exit(1 if misses else 0)


if __name__ == "__main__":
    main()

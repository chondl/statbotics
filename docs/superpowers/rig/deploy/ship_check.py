#!/usr/bin/env python3
"""Check at the end of a ship (community round 1, item 16).

Opens one page of each kind, for the live seasons and three past ones, in a real
browser (playwright-cli) and fails if

  * any request a page made went to the mirror's server (the API hostname), or
  * a page shows the status line for missing data, or renders no data marker (pages
    include team 254 and one listed inactive team chosen from teams/all), or
  * a page's HTML is not sent `public, max-age=14400`, or a `/_next/static/` file not
    `public, max-age=31536000, immutable`, or
  * any file of any build the archive of carried build files lists (read through
    site_static.open_archive; only when --archive is given) answers other than 200, or
    with a Content-Type other than its kind's or a Cache-Control other than the year's
    immutable one: a tab open on any retained build loads every file its build names (with
    --commit, a 404 for a file only the build just shipped names is asked again every --poll
    seconds for at most --release-wait seconds, since the new version of the site reaches
    Cloudflare's locations one by one; the line `carried: N files new in build B answered 404
    at first …` says how many and for how long), or
  * with --commit, the server's `/info` `RELEASE_COMMIT` or the home page's
    `statbotics-release` meta does not name the commit within its bound: each is read every
    --poll seconds until it names the commit, for at most --release-wait seconds each
    (without --commit: `commit: not asked`). A new server instance answers its first
    requests 16-20 s late, and the site's new build reaches the home page about a minute
    after the upload; the line `commit: … on the server after N s and the pages after M s`
    says how long each took. Past the bound the check stops, saying what was served last
    and whether the reads timed out, or
  * with --workers, Cloudflare's configuration lets a Worker run on a request a page
    makes: a Worker route on the site's or the data address's host names a Worker other
    than the site's own, or the site's Worker runs a script (it is assets-only). The rule
    reads the configuration once; it waits for nothing.

Every other read is retried (http_reads.Reader: a timeout or a 429/5xx is tried again, a
404 is an answer). A read with no answer at its last try, or anything else the check cannot
judge, stops it with `SHIP CHECK FAILED: could not finish: <what was read, what was seen>`;
never a traceback. A page is judged once its content is drawn (the page's
`data-collector-start`) and it has made no new request for --quiet seconds (1), so a
request made just after drawing is judged too; that wait runs in the page and lasts at
most --wait seconds (6). A page not drawn by then is waited for until it is, at most
--page-wait seconds from its opening.

With --new-files OUT_DIR it is `files-check`, the step between the two-step upload's
versions, and does nothing else: every file of the new build (OUT_DIR/.own-static.json) is
asked at the site in whole rounds --poll seconds apart until every file answers 200 with
its type and keeping in --steady-rounds rounds in a row (3), for at most --release-wait
seconds; past the bound it ends `FILES CHECK FAILED: …; the new pages were
not uploaded …` (new_files_problems; DEPLOY.md section 10, "The two-step upload").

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
from concurrent.futures import ThreadPoolExecutor

import http_reads
import site_static

MISSING_TEXT = "Could not load this page's data"
SESSION = "shipcheck"
CF_API = "https://api.cloudflare.com/client/v4"
SITE_WORKER = "statbotics-site"
RELEASE_META = re.compile(r'<meta\s+name="statbotics-release"\s+content="([^"]*)"')

# The waits' settings (each a command-line option; the figures behind them are in DEPLOY.md,
# "The checks inside make ship").
RELEASE_WAIT_S = 180.0  # for the server's /info, then again for the home page, to name the commit
POLL_S = 5.0            # between two reads of the same address while waiting for the commit
READ_TIMEOUT_S = 45.0   # one read's wait for its answer (a new instance: 16-20 s, 23.7 s seen)
PAGE_WAIT_S = 20.0      # for a page's content to be drawn (the page's own bound is 10 s)
SETTLE_S = 6.0          # at most, for a page to be drawn and quiet (the former fixed wait)
QUIET_S = 1.0           # with no new request once drawn, so a request just after drawing is judged
STEADY_ROUNDS = 3       # files-check: whole rounds in a row in which every new file answers 200
TRIES = 3               # tries of every other read
WAITS_S = (2.0, 5.0)


class Unfinished(Exception):
    """The check cannot judge: what it read and what it saw. It stops the check."""


class NotServed(Exception):
    """The release was not served within its bound: what was served last. It stops the check."""


def cli(*args, timeout=90):
    try:
        r = subprocess.run(["playwright-cli", f"-s={SESSION}", *args], capture_output=True, text=True,
                           timeout=timeout)
    except subprocess.TimeoutExpired as e:
        raise Unfinished(f"playwright-cli {args[0]} gave no answer in {timeout} s") from e
    except FileNotFoundError as e:
        raise Unfinished("playwright-cli is not on the PATH; the pages cannot be opened") from e
    return r.stdout


def evaluate(js):
    """The value an expression returns in the page, or None when playwright-cli printed no
    result. A result that is not JSON raises: the check cannot judge the page."""
    out = cli("eval", js)
    m = re.search(r'### Result\n(.*?)\n###', out + "\n###", re.S)
    if not m:
        return None
    v = json.loads(m.group(1))
    return json.loads(v) if isinstance(v, str) and v[:1] in ("[", "{") else v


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


def worker_rule(site_host, data_host, read, site_worker=SITE_WORKER, token=None, account=None):
    """The Worker rule, from one read of Cloudflare's configuration (retried as every read
    is). No wait for anything to change."""
    if token is None or account is None:
        token, account = cloudflare_env()
    url = f"{CF_API}/accounts/{urllib.parse.quote(account)}/workers/scripts"
    status, _, body = read(url, "GET", {"Authorization": "Bearer " + token})
    answer = json.loads(body) if body[:1] == b"{" else {}
    if status != 200 or not answer.get("success"):
        errors = "; ".join(str(e.get("message")) for e in answer.get("errors") or []) or "no readable errors"
        return [f"Cloudflare refused the Worker scripts list (status {status}): {errors}"]
    return worker_problems(answer["result"], site_host, data_host, site_worker)


def server_commit(status, body):
    """The commit /info names: its RELEASE_COMMIT, or None when it answers no JSON object."""
    if status != 200 or body[:1] != b"{":
        return None
    return json.loads(body).get("RELEASE_COMMIT")


def page_commit(status, body):
    """The commit the home page's `statbotics-release` meta names, or None."""
    m = RELEASE_META.search(body.decode("utf-8", "replace")) if status == 200 else None
    return m.group(1) if m else None


def wait_for_commit(read, url, served, commit, what, bound_s, poll_s, clock=time.monotonic, sleep=time.sleep):
    """Read `url` (one try each, `read` raising http_reads.NoAnswer when it gets no answer)
    until `served(status, body)` names `commit`, for at most `bound_s` seconds; return the
    seconds it took. Past the bound raise NotServed: what was served at the last reads,
    and how many reads got no answer."""
    start = clock()
    seen, unanswered = [], 0
    for _ in range(int(bound_s / poll_s) + 2 if poll_s > 0 else 1):
        try:
            status, _, body = read(url)
        except http_reads.NoAnswer as e:
            unanswered += 1
            seen.append(e.seen[-1] if e.seen else "no answer")
        else:
            got = served(status, body)
            if got == commit:
                return clock() - start
            seen.append(f"{got!r} (status {status})")
        if clock() - start + poll_s > bound_s:
            break
        sleep(poll_s)
    raise NotServed(f"{url}: {what} not {commit} after {clock() - start:.0f} s (bound {bound_s:g} s, "
                    f"{len(seen)} reads, {unanswered} with no answer); last seen: {seen[-1]}")


def commit_problems(read, site, api_host, commit, bound_s=RELEASE_WAIT_S, poll_s=POLL_S,
                    clock=time.monotonic, sleep=time.sleep, say=print):
    """With a commit, waits (bounded) for the server's /info RELEASE_COMMIT and then the home
    page's release meta to name it; raises NotServed when one does not. Without a commit,
    says `commit: not asked`. Returns no problems: a commit not served stops the check."""
    if commit is None:
        say("commit: not asked")
        return []
    on_server = wait_for_commit(read, f"https://{api_host}/info", server_commit, commit,
                                "RELEASE_COMMIT", bound_s, poll_s, clock, sleep)
    on_pages = wait_for_commit(read, site + "/", page_commit, commit,
                               "the statbotics-release meta", bound_s, poll_s, clock, sleep)
    say(f"commit: {commit[:12]} on the server after {on_server:.0f} s and the pages after {on_pages:.0f} s")
    return []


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


def as_text(read):
    """A GET through `read` answering (status, headers, body text)."""
    def fetch(url):
        status, headers, body = read(url)
        return status, headers, body.decode("utf-8", "replace")
    return fetch


def as_bytes(read):
    """A GET through `read` answering (status, body bytes)."""
    def get(url):
        status, _, body = read(url)
        return status, body
    return get


def ask_again(ask, answers, late, bound_s, poll_s, clock, sleep, pool_map=map):
    """Ask each path of `late` again (`ask(path)` answering (path, status, headers)) every
    `poll_s` seconds while it answers 404, for at most `bound_s` seconds, updating `answers`
    (path: (status, headers)). Returns (paths still answering 404, seconds taken, rounds)."""
    waiting, start, rounds = list(late), clock(), 0
    for _ in range(int(bound_s / poll_s) + 1 if late and poll_s > 0 else 0):
        if not waiting or clock() - start + poll_s > bound_s:
            break
        sleep(poll_s)
        rounds += 1
        answers.update({p: (s, h) for p, s, h in pool_map(ask, waiting)})
        waiting = [p for p in waiting if answers[p][0] == 404]
    return waiting, clock() - start, rounds


def times(n):
    return f"{n} time{'' if n == 1 else 's'}"


def hosting_problems(fetch, site, new=frozenset(), bound_s=RELEASE_WAIT_S, poll_s=POLL_S,
                     clock=time.monotonic, sleep=time.sleep, say=print):
    """How the site's files are kept by browsers.

    Fails when a page's HTML is not sent exactly HTML_CACHE, or when a `/_next/static/` file
    is not sent exactly STATIC_CACHE. The script read is the first the pages name; when it
    is in `new` (paths under `_next/static/` new in the build just shipped) a 404 is asked
    again as the carried files' are (carried_problems).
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
        rel = static[len("/_next/static/"):]
        if status == 404 and rel in new:
            answers = {rel: (status, headers)}

            def ask(p):
                s, h, _ = fetch(site + static)
                return p, s, h
            waiting, took, rounds = ask_again(ask, answers, [rel], bound_s, poll_s, clock, sleep)
            status, headers = answers[rel]
            say(f"hosting: {static}, new in this build, answered 404 at first; asked again {times(rounds)} over "
                f"{took:.0f} s: " + ("still 404" if waiting else "served"))
        cc = headers.get("cache-control")
        if status != 200 or cc != STATIC_CACHE:
            problems.append(f"{static}: status {status}, Cache-Control {cc!r} (want {STATIC_CACHE!r})")
    return problems


# The Content-Type each kind of build file must be served with (seen at the site, Wed 12-16:
# 304 scripts text/javascript, 6 styles text/css, 20 fonts of each kind). A kind not named
# here must not be text/html, the 404 page's type.
FILE_TYPES = {"js": "text/javascript", "css": "text/css", "woff2": "font/woff2", "woff": "font/woff",
              "ttf": "font/ttf"}
CARRIED_WORKERS = 8


def new_in_shipped(builds, commit):
    """(build id, paths) of the files only the build marked with `commit` names: the files
    the version before this ship's upload lacks. (None, empty) without a commit or such build."""
    shipped = [b["build_id"] for b in builds if commit is not None and b.get("commit") == commit]
    if not shipped:
        return None, frozenset()
    owners = {}
    for b in builds:
        for p in b["files"]:
            owners.setdefault(p, []).append(b["build_id"])
    return shipped[-1], frozenset(p for p, o in owners.items() if o == [shipped[-1]])


def file_problems(where, path, status, headers):
    """What is wrong with one build file's answer: its status, Content-Type or keeping."""
    if status != 200:
        return [f"{where} answers {status}"]
    problems = []
    ctype = (headers.get("content-type") or "").split(";")[0].strip()
    want = FILE_TYPES.get(path.rsplit(".", 1)[-1])
    if (want and ctype != want) or (not want and ctype == "text/html"):
        problems.append(f"{where}: Content-Type {ctype!r} (want {want or 'not text/html'})")
    cc = headers.get("cache-control")
    if cc != STATIC_CACHE:
        problems.append(f"{where}: Cache-Control {cc!r} (want {STATIC_CACHE!r})")
    return problems


def asked_files(read, site, paths, waitable, bound_s, poll_s, clock, sleep, workers, where):
    """Ask each path under `/_next/static/` once with HEAD (several at once); a 404 for a
    path in `waitable` is asked again (ask_again). Returns (late, seconds, problems): late is
    {} when nothing was asked again, else {"paths", "waiting", "rounds"}."""
    def ask(path):
        status, headers, _ = read(f"{site}/_next/static/{urllib.parse.quote(path)}", "HEAD")
        return path, status, headers

    with ThreadPoolExecutor(max_workers=workers) as pool:
        start = clock()
        answers = {p: (s, h) for p, s, h in pool.map(ask, paths)}
        first = sorted(p for p in waitable if p in answers and answers[p][0] == 404)
        waiting, again, rounds = ask_again(ask, answers, first, bound_s, poll_s, clock, sleep, pool.map)
        took = clock() - start
    problems = []
    for path in sorted(answers):
        status, headers = answers[path]
        found = file_problems(where(path), path, status, headers)
        if status == 404 and path in first:
            found = [f"{found[0]}, still after {again:.0f} s of asking again (bound {bound_s:g} s)"]
        problems += found
    late = {"paths": first, "waiting": waiting, "rounds": rounds, "took": again} if first else {}
    return late, took, problems


OWN_LIST = ".own-static.json"  # the new build's id and files, written into the export by site_static.py stage


def new_files_problems(read, site, out_dir, bound_s=RELEASE_WAIT_S, poll_s=POLL_S, clock=time.monotonic,
                       sleep=time.sleep, say=print, workers=CARRIED_WORKERS, rounds_needed=None):
    """`files-check`, between the upload's two steps: every file of the new build (its
    `.own-static.json` in the export) is asked at the site with HEAD, in whole rounds
    `poll_s` seconds apart, until every file answers 200 in `rounds_needed` rounds in a row
    (any other answer starts the count again), for at most `bound_s` seconds; the last
    round is then judged as carried files are.

    Why whole rounds: both versions answer at once during a roll-out (Wed 12-16 08:33 PT:
    7 of 15 new scripts 404, 8 200, in one pass), so a file's first 200 proves only that one
    request reached step one's version. A round in which all of them answer 200 is unlikely
    while the previous version still answers a noticeable share of requests where asked,
    and several in a row more so. It proves nothing about locations this machine's requests
    do not reach; DEPLOY.md section 10, "The two-step upload"."""
    needed = STEADY_ROUNDS if rounds_needed is None else rounds_needed
    with open(os.path.join(out_dir, OWN_LIST)) as f:
        own = json.load(f)
    build_id, files = own["build_id"], sorted(own["files"])

    def ask(path):
        status, headers, _ = read(f"{site}/_next/static/{urllib.parse.quote(path)}", "HEAD")
        return path, status, headers

    start, answers, streak, best, rounds, ever = clock(), {}, 0, 0, 0, set()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for _ in range(int(bound_s / poll_s) + 2 if poll_s > 0 else 1):
            answers = {p: (s, h) for p, s, h in pool.map(ask, files)}
            rounds += 1
            bad = {p for p in files if answers[p][0] != 200}
            ever |= bad
            streak = 0 if bad else streak + 1
            best = max(best, streak)
            if streak >= needed or clock() - start + poll_s > bound_s:
                break
            sleep(poll_s)
    took = clock() - start
    where = f"of build {build_id}"
    problems = []
    for path in files:
        status, headers = answers[path]
        found = file_problems(f"/_next/static/{path} {where}", path, status, headers)
        if status != 200:
            found = [f"{found[0]} in the last round, after {took:.0f} s (bound {bound_s:g} s)"]
        problems += found
    if streak < needed:
        say(f"files: build {build_id}'s files did not answer 200 in {needed} whole rounds in a row within "
            f"{bound_s:g} s ({rounds} rounds, at most {best} in a row): the previous version still answers where "
            "asked")
        if not problems:
            problems.append(f"build {build_id}: its files answered 200 in at most {best} whole rounds in a row, "
                            f"not {needed}, within {bound_s:g} s")
    elif not problems:
        say(f"files: {len(files)} files {where} answered 200 with their type and a year's immutable keeping in "
            f"{needed} whole rounds in a row, {poll_s:g} s apart, after {took:.0f} s ({rounds} rounds)"
            + (f"; {len(ever)} answered 404 in an earlier round (the new version not yet in place where asked)"
               if ever else ""))
    return problems


def carried_problems(read, site, builds, commit=None, bound_s=RELEASE_WAIT_S, poll_s=POLL_S,
                     clock=time.monotonic, sleep=time.sleep, say=print, workers=CARRIED_WORKERS):
    """Every file of every build the archive lists (the retained builds, after `shipped`),
    asked with HEAD: each must answer 200 with its kind's Content-Type and STATIC_CACHE,
    so a tab open on any retained build can still load every script, style, worker and font
    its build names. `read(url, method)` answers (status, headers, body) and may be called
    from several threads (http_reads.Reader is).

    The roll-out: a new version of the site's Worker takes time to reach every location,
    and meanwhile a request may be served by the previous version, whose manifest lacks the
    files new in the build just shipped (Cloudflare, "Version skew"). So with `commit`, a
    404 for a file that only the build marked with that commit names is asked again every
    `poll_s` seconds, for at most `bound_s` seconds, and the line `carried: N files new in
    build B answered 404 at first …` says how many and for how long. Any other 404, and one
    still answering at the bound, is a problem."""
    owners = {}
    for b in builds:
        for p in b["files"]:
            owners.setdefault(p, []).append(b["build_id"])
    if not owners:
        say(f"carried: 0 files of {len(builds)} builds (the archive lists none)")
        return []
    shipped, new = new_in_shipped(builds, commit)
    late, took, problems = asked_files(read, site, sorted(owners), new, bound_s, poll_s, clock, sleep, workers,
                                       lambda p: f"/_next/static/{p} of build(s) {', '.join(owners[p])}")
    if late:
        waiting = late["waiting"]
        say(f"carried: {len(late['paths'])} file{'s' if len(late['paths']) != 1 else ''} new in build {shipped} "
            f"answered 404 at first (the new version not yet in place where asked); asked again "
            f"{times(late['rounds'])} over {late['took']:.0f} s: "
            + (f"{len(waiting)} still 404" if waiting else "all served"))
    if not problems:
        say(f"carried: {len(owners)} files of {len(builds)} builds answer 200 with their type and a "
            "year's immutable keeping")
    return problems


TEAM_PART_STARTS = [0, 1000, 2000, 3000, 4000, 5000, 6000, 7000, 8000, 9000, 10000]
INACTIVE_TRIES = 20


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


DRAWN = "() => document.documentElement.dataset.collectorStart || ''"


def wait_settled(evaluate, bound_s, quiet_s):
    """How the page's content start was marked, once it is marked and the page has made no new
    request for `quiet_s` seconds, so that a request a page makes just after drawing is still
    among those judged; at most `bound_s` seconds. None when it is not marked by then. The
    wait runs in the page (one call): polling from here costs a playwright-cli call a read."""
    js = (
        "() => new Promise(done => { const t0 = performance.now(); let n = -1, since = t0; "
        "const tick = () => { const now = performance.now(); "
        "const c = performance.getEntriesByType('resource').length; "
        "if (c !== n) { n = c; since = now; } "
        "const d = document.documentElement.dataset.collectorStart || ''; "
        f"if ((d && now - since >= {int(quiet_s * 1000)}) || now - t0 >= {int(bound_s * 1000)}) return done(d); "
        "setTimeout(tick, 100); }; tick(); })"
    )
    return evaluate(js) or None


def wait_drawn(evaluate, bound_s, poll_s=0.5, clock=time.monotonic, sleep=time.sleep):
    """How the page's content start was marked (`drawn`, or `bound` when the page's own 10 s
    bound passed first), read every `poll_s` for at most `bound_s` seconds; None when neither
    was marked within it. The page is judged either way: this only gives a slow page time."""
    start = clock()
    for _ in range(int(bound_s / poll_s) + 2 if poll_s > 0 else 1):
        state = evaluate(DRAWN)
        if state:
            return state
        if clock() - start + poll_s > bound_s:
            break
        sleep(poll_s)
    return None


def parse_args(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--site", required=True)
    ap.add_argument("--api-host", required=True)
    ap.add_argument("--data-url", default="https://data-statbotics.popcornpenguins.com")
    ap.add_argument("--curr", type=int, default=2027)
    ap.add_argument("--trailing", type=int, default=2026)
    ap.add_argument("--past", default="2025,2019,2010")
    ap.add_argument("--workers", action="store_true", help="check the Worker rule (needs the Cloudflare token)")
    ap.add_argument("--site-worker", default=SITE_WORKER)
    ap.add_argument("--wait", type=float, default=SETTLE_S,
                    help="seconds at most after a page opens for it to be drawn and quiet")
    ap.add_argument("--quiet", type=float, default=QUIET_S,
                    help="seconds with no new request, once drawn, before a page is judged")
    ap.add_argument("--page-wait", type=float, default=PAGE_WAIT_S,
                    help="seconds at most for a page's content to be drawn")
    ap.add_argument("--archive", help="archive of carried build files, gs://BUCKET/site-builds or r2://BUCKET/site-builds")
    ap.add_argument("--commit", help="the commit shipped; the server and the pages must name it")
    ap.add_argument("--release-wait", type=float, default=RELEASE_WAIT_S,
                    help="seconds at most for /info, then the home page, to name the commit")
    ap.add_argument("--poll", type=float, default=POLL_S, help="seconds between two reads while waiting")
    ap.add_argument("--read-timeout", type=float, default=READ_TIMEOUT_S, help="seconds a read waits for its answer")
    ap.add_argument("--new-files", metavar="OUT_DIR",
                    help="only `files-check`: ask the new build's files (OUT_DIR/.own-static.json) until served")
    ap.add_argument("--steady-rounds", type=int, default=STEADY_ROUNDS,
                    help="files-check: whole rounds in a row in which every new file must answer 200")
    return ap.parse_args(argv)


def run_new_files(a, clock=time.monotonic, sleep=time.sleep, transport=http_reads.urlopen_transport):
    """`files-check`: the new build's files, asked until served (new_files_problems)."""
    read = http_reads.Reader(tries=TRIES, waits=WAITS_S, timeout_s=a.read_timeout, transport=transport,
                             clock=clock, sleep=sleep)
    problems = new_files_problems(read, a.site, a.new_files, a.release_wait, a.poll, clock, sleep,
                                  rounds_needed=a.steady_rounds)
    print(read.summary("files-check reads"))
    return problems


def main(argv=None):
    a = parse_args(argv)
    if a.new_files:
        try:
            problems = run_new_files(a)
        except http_reads.NoAnswer as e:
            sys.exit(f"\nFILES CHECK FAILED: could not finish: {e}; the new pages were not uploaded, so the site "
                     "keeps the live build's pages")
        except (ValueError, KeyError, OSError) as e:
            sys.exit(f"\nFILES CHECK FAILED: could not finish ({type(e).__name__}: {e}); the new pages were not "
                     "uploaded, so the site keeps the live build's pages")
        if problems:
            sys.exit(f"\nFILES CHECK FAILED: {len(problems)} problem(s); the new pages were not uploaded, so the site "
                     "keeps the live build's pages:\n" + "\n".join("  " + p for p in problems))
        print("files-check: ok")
        return
    try:
        failures = run(a)
    except NotServed as e:
        sys.exit(f"\nSHIP CHECK FAILED: {e}")
    except (Unfinished, http_reads.NoAnswer) as e:
        sys.exit(f"\nSHIP CHECK FAILED: could not finish: {e}")
    except (ValueError, KeyError, zlib.error, OSError) as e:
        sys.exit(f"\nSHIP CHECK FAILED: could not finish: an answer the check cannot read "
                 f"({type(e).__name__}: {e})")
    if failures:
        print(f"\nSHIP CHECK FAILED: {len(failures)} problem(s)")
        for f in failures:
            print("  " + f)
        sys.exit(1)
    print("\nSHIP CHECK PASSED")


def run(a, clock=time.monotonic, sleep=time.sleep, transport=http_reads.urlopen_transport):
    """Every check; returns the problems found. Raises NotServed, Unfinished or
    http_reads.NoAnswer when it cannot go on."""
    past = [int(y) for y in a.past.split(",") if y]
    read = http_reads.Reader(tries=TRIES, waits=WAITS_S, timeout_s=a.read_timeout, transport=transport,
                             clock=clock, sleep=sleep)
    once = http_reads.Reader(tries=1, timeout_s=a.read_timeout, transport=transport, clock=clock, sleep=sleep)

    failures = []
    if a.workers:
        site_host = urllib.parse.urlsplit(a.site).hostname
        data_host = urllib.parse.urlsplit(a.data_url).hostname
        for p in worker_rule(site_host, data_host, read, a.site_worker):
            failures.append(p)
            print(f"FAIL  workers  {p}")
        print(f"workers: rule checked on {site_host} and {data_host}")
    else:
        print("note: no --workers, so the Worker rule is not checked")
    commit_problems(once, a.site, a.api_host, a.commit, a.release_wait, a.poll, clock, sleep)
    builds = read_builds(a.archive) if a.archive else []
    if not a.archive:
        print("note: no --archive, so no carried build file is checked")
    _, new = new_in_shipped(builds, a.commit)
    for p in hosting_problems(as_text(read), a.site, new, a.release_wait, a.poll, clock, sleep):
        failures.append(p)
        print(f"FAIL  hosting  {p}")
    for p in carried_problems(read, a.site, builds, a.commit, a.release_wait, a.poll, clock, sleep) if a.archive else []:
        failures.append(p)
        print(f"FAIL  carried  {p}")

    plist = pages(a.curr, a.trailing, past)
    plist.append((f"team {TEAM}", f"/team/{TEAM}"))
    gone, problem = inactive_team(as_bytes(read), a.data_url.rstrip("/"), a.curr)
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
        opened = clock()
        drawn = wait_settled(evaluate, a.wait, a.quiet)
        if not drawn:
            drawn = wait_drawn(evaluate, max(a.page_wait - (clock() - opened), 0), clock=clock, sleep=sleep)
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
            print(f"FAIL  {name:24} {path}  " + "; ".join(problems) + f"  (content start: {drawn or 'not marked'})")
        else:
            print(f"ok    {name:24} {path}  ({len(res['urls'])} requests)")
    cli("close")
    print(read.summary("ship-check reads"))
    return failures


if __name__ == "__main__":
    main()

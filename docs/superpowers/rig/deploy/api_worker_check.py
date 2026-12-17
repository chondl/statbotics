#!/usr/bin/env python3
"""The API Worker's check inside `make ship` (interfaces 11). Standard library only.

  api_worker_check.py --address https://<TEST_ADDRESS> --commit <release> \\
      --served-by <API_ADDRESSES_SERVED_BY> --api-host <primary API address> --legacy-host <legacy API address>

Three checks, all run, every problem named:

1. **The test address serves the release.** `GET <address>/v3/` until it answers 200 with
   `x-statbotics-release: <commit>`, every `--poll` seconds for at most `--release-wait`
   seconds. A new version of a Worker takes a moment to reach every location, and a custom
   domain's first deploy waits for its certificate, so one answer of the previous release
   is not a failure; the release not served at the bound is. Each read is tried again on a
   timeout or a 429/5xx (`http_reads.Reader`), so one slow or refused read decides nothing.
2. **The primary API address's route names the routing switch.** The Worker route
   `<api-host>/*` must name the Worker `--served-by` (API_ADDRESSES_SERVED_BY), read from the
   primary account's Worker scripts list (`GET /accounts/{account}/workers/scripts`, each
   script with its `routes`; seen in testdata/r2/workers-scripts.json, Mon 12-14). A route
   naming another Worker, or no route, fails.
3. **Each API address answers as the switch says** (phase 3, interfaces 16.2). With
   `statbotics-api-worker`, `GET <address>/v3/` at the primary and the legacy API address
   must carry the release's header within the bound, as at the test address. With
   `statbotics-proxy` the server answers both, so one read of each must carry no
   `x-statbotics-release`. The legacy API address is judged by its answer, read through its
   own address: its route is in the other Cloudflare account, which this check does not read.

Reads POPCORNPENGUINS_CLOUDFLARE_API_TOKEN and POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID from the
environment; a missing one fails naming it. The token is sent to Cloudflare only, in its
header, and never printed.
"""
import argparse
import json
import os
import sys
import time

from http_reads import NoAnswer, Reader, urlopen_transport

API = "https://api.cloudflare.com/client/v4"
TOKEN_VAR = "POPCORNPENGUINS_CLOUDFLARE_API_TOKEN"
ACCOUNT_VAR = "POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID"
RELEASE_HEADER = "x-statbotics-release"


def need(environ, name):
    """The value of a required environment variable; exits naming it when unset or empty."""
    if name not in environ or not environ[name]:
        sys.exit(f"api-worker-check: {name} is not set")
    return environ[name]


def route_problems(read, api, token, account, hosts, served_by, say):
    """One line per address of `hosts` whose route does not name `served_by`."""
    url = f"{api.rstrip('/')}/accounts/{account}/workers/scripts"
    status, _, body = read(url, headers={"Authorization": f"Bearer {token}"})
    if status != 200:
        return [f"the Worker scripts list: Cloudflare answered {status}: {body[:300].decode(errors='replace')}"]
    answer = json.loads(body)
    if answer.get("success") is not True:
        return [f"the Worker scripts list: Cloudflare answered 200 without success: {json.dumps(answer.get('errors'))}"]
    named = {}
    for script in answer["result"]:
        for route in script.get("routes") or []:
            named.setdefault(route["pattern"], []).append(route["script"])
    problems = []
    for host in hosts:
        pattern = f"{host}/*"
        scripts = named.get(pattern, [])
        if not scripts:
            problems.append(f"{pattern}: no Worker route (want one naming {served_by})")
        elif scripts != [served_by]:
            problems.append(f"{pattern} names {', '.join(scripts)}, not {served_by}")
        else:
            say(f"api-worker-check: {pattern} names {served_by}")
    return problems


def release_problem(read, address, commit, wait_s, poll_s, clock, sleep, say):
    """None when `<address>/v3/` serves the commit within the bound, else what was last seen."""
    url = f"{address.rstrip('/')}/v3/"
    start = clock()
    last = "none"
    for attempt in range(int(wait_s // poll_s) + 1):
        if attempt:
            sleep(poll_s)
        status, headers, _ = read(url)
        release = headers.get(RELEASE_HEADER)
        if status == 200 and release == commit:
            say(f"api-worker-check: {url} serves release {commit[:12]} (after {clock() - start:.0f} s, "
                f"{attempt + 1} read{'s' if attempt else ''})")
            return None
        last = f"{status}, release {release[:12] if release else '(no header)'}"
    return f"{url} did not serve release {commit[:12]} within {wait_s:g} s; last answer: {last}"


def server_problem(read, address, say):
    """None when `<address>/v3/` is the server's answer (200, no release header), else what it was."""
    url = f"{address.rstrip('/')}/v3/"
    status, headers, _ = read(url)
    release = headers.get(RELEASE_HEADER)
    if release:
        return f"{url} carries {RELEASE_HEADER} {release[:12]}: the API Worker answers it, not the server"
    if status != 200:
        return f"{url} answered {status}"
    say(f"api-worker-check: {url} is answered by the server (no {RELEASE_HEADER})")
    return None


def main(argv=None, *, transport=urlopen_transport, environ=os.environ, clock=time.monotonic, sleep=time.sleep):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--address", required=True, help="the test address, https://…")
    ap.add_argument("--commit", required=True, help="the release just shipped (40 hex)")
    ap.add_argument("--served-by", required=True, choices=("statbotics-proxy", "statbotics-api-worker"),
                    help="the routing switch: the Worker the primary API address's route must name")
    ap.add_argument("--api-host", required=True, help="the primary API address")
    ap.add_argument("--legacy-host", required=True, help="the legacy API address")
    ap.add_argument("--api", default=API, help=argparse.SUPPRESS)  # tests point it at a fake
    ap.add_argument("--release-wait", type=float, default=180.0,
                    help="seconds to wait for the release at the test address (default 180)")
    ap.add_argument("--poll", type=float, default=5.0, help="seconds between reads of the test address")
    a = ap.parse_args(argv)
    token, account = need(environ, TOKEN_VAR), need(environ, ACCOUNT_VAR)
    say = print
    read = Reader(tries=4, waits=(2.0, 5.0, 10.0), timeout_s=30.0, transport=transport, clock=clock, sleep=sleep)
    try:
        problems = route_problems(read, a.api, token, account, [a.api_host], a.served_by, say)
        problems.append(release_problem(read, a.address, a.commit, a.release_wait, a.poll, clock, sleep, say))
        for host in (a.api_host, a.legacy_host):
            if a.served_by == "statbotics-api-worker":
                problems.append(release_problem(read, f"https://{host}", a.commit, a.release_wait, a.poll,
                                                clock, sleep, say))
            else:
                problems.append(server_problem(read, f"https://{host}", say))
    except NoAnswer as e:
        sys.exit(f"api-worker-check: failed: {e}")
    problems = [p for p in problems if p]
    for p in problems:
        say(f"api-worker-check: failed: {p}")
    if problems:
        return 1
    say("api-worker-check: ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())

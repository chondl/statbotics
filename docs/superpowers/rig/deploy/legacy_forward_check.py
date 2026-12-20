#!/usr/bin/env python3
"""The legacy API address's forward, checked (server-on-Cloudflare interfaces, sections
16.2 and 16.4): the ship's step `legacy-forward-check`, directly after `upload-proxies` and
before the roll (its subject, both proxies and the API Worker, is live from then; a failure
stops the ship before the server or the pages change), and `make legacy-forward-check`.
Standard library only.

  legacy_forward_check.py --served-by <API_ADDRESSES_SERVED_BY> --legacy https://<legacy API address> \\
      --primary https://<primary API address> --test https://<test address> --project P --secret copy-token

With the routing switch at `statbotics-proxy`, sends test-forwarded requests through the
legacy API address: one `GET /v3/` aimed at the primary API address (its answer must be the
primary address's own, so the primary zone's route ran for a request from the legacy
account), then the set aimed at the test address: a small answer, a bulk page, a 404, a 422, a
`HEAD` and a preflight with an `Origin`, each compared with the test address asked directly.
With `statbotics-api-worker`, sends the same set as plain requests to the legacy API address
and compares each with the primary API address. A comparison is of status, body and headers
but the synthetic test's allowed list; a difference is asked of both again once (a publish
between the two asks is no difference when the second asks agree). Redirects are not
followed, and no request asks for compression, so bodies are compared as sent.

Then it reads back from Sentry the API Worker's `client-limits` lines of its own user agent
(`statbotics-legacy-forward-check/1`) written since it started: the check's direct requests
and its forwarded ones come from one address with one user agent, so the API Worker counted
one client when it took a forwarded request's client from its headers, and two when it
counted the legacy proxy. A line is written at the end of each five-minute interval and is
readable in Sentry about a minute later, so the read waits up to LINES_WAIT_S for the first
line, then LINES_SETTLE_S more for any other (each bound explained where it is set).

The copy token is read from Google's secret store into this process (only when the switch
is at the proxy, the one case it is sent) and sent in the forward-test header only; it is
never on a command line, in a file or in what is printed. SENTRY_AUTH_TOKEN is read from the
environment; a missing one fails before any request. Prints one line per request and
`legacy-forward-check: ok`, or `legacy-forward-check: failed` and exits 1.
"""
import argparse
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

from http_reads import NoAnswer, Reader

USER_AGENT = "statbotics-legacy-forward-check/1"
SERVED_BY = ("statbotics-proxy", "statbotics-api-worker")
ORIGIN = "https://example.org"
# The synthetic test's allowed headers (its document, "How results are classified"): each may
# differ between two addresses for a reason that is no fault.
ALLOWED = {"date", "server", "cf-ray", "alt-svc", "nel", "report-to", "cf-cache-status", "x-cloud-trace-context",
           "x-statbotics-release", "x-row-store-rows-read", "x-row-store-age-ms", "x-row-store-idle-ms",
           "server-timing"}
# The release's wait: the check runs seconds after the API Worker's upload, and a new version
# of a Worker takes time to reach every location, the previous one answering meanwhile
# (Cloudflare's "Version skew"; met by this check at the preparatory ship of Thu 2026-12-17).
# An answer naming another release is asked again every RELEASE_POLL_S for at most
# RELEASE_WAIT_S, the bound api-worker-check gives the same roll-out (DEPLOY.md §1).
RELEASE_WAIT_S = 180
RELEASE_POLL_S = 5
# The set (interfaces 16.4): method, path and query, extra headers.
SET = [("GET", "/v3/team/254", {}), ("GET", "/v3/matches?year=2026&limit=1000", {}), ("GET", "/v3/team/99999", {}),
       ("GET", "/v3/teams?limit=abc", {}), ("HEAD", "/v3/team/254", {}),
       ("OPTIONS", "/v3/team/254", {"Origin": ORIGIN, "Access-Control-Request-Method": "GET"})]
# The read-back's wait: the API Worker writes a client's client-limits line at the end of the
# five-minute interval (on the clock's five minutes) its requests fell in, so at most 300 s
# after the check's first request; Sentry makes a line readable about a minute after it
# accepts it; 30 s for a late read. A second client's line (the proxy's, the fault looked
# for) is written by the same interval's end, so 30 s after the first line settles it.
LINES_WAIT_S = 300 + 60 + 30
LINES_POLL_S = 15
LINES_SETTLE_S = 30
TIMEOUT_S = 60.0


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def no_redirect_transport(url, method, timeout_s, headers):
    """One request, a redirect answered as it comes: (status, lower-case headers, body)."""
    opener = urllib.request.build_opener(_NoRedirect)
    req = urllib.request.Request(url, method=method, headers=headers)
    try:
        with opener.open(req, timeout=timeout_s) as r:
            return r.status, {k.lower(): v for k, v in r.headers.items()}, r.read()
    except urllib.error.HTTPError as e:
        return e.code, {k.lower(): v for k, v in e.headers.items()}, e.read()


def read_token(run, project, secret):
    p = run(["gcloud", "--project", project, "secrets", "versions", "access", "latest", f"--secret={secret}"],
            capture_output=True, text=True)
    if p.returncode != 0 or not p.stdout:
        sys.exit(f"legacy-forward-check: Google's latest version of {secret} could not be read "
                 f"(exit {p.returncode}): {(p.stderr or '').strip()}")
    return p.stdout


def differences(a, b):
    """What differs between two answers, empty when they agree."""
    found = []
    if a[0] != b[0]:
        found.append(f"status {a[0]} != {b[0]}")
    for name in sorted((set(a[1]) | set(b[1])) - ALLOWED):
        if a[1].get(name) != b[1].get(name):
            found.append(f"header {name}: {a[1].get(name)!r} != {b[1].get(name)!r}")
    if a[2] != b[2]:
        found.append(f"body ({len(a[2])} bytes != {len(b[2])} bytes)")
    return found


def ask_this_release(read, release, first, second, clock, sleep, say, shown, started):
    """Both answers of a pair, asked until each that names a release (an API Worker's) names
    `release`: (pair, None), or (pair, the other release) when one still names another
    RELEASE_WAIT_S after `started`, the check's start (one roll-out for the whole set). An
    answer naming no release (the server's) is taken as it comes."""
    while True:
        pair = (read(*first), read(*second))
        other = next((r for r in (h.get("x-statbotics-release") for _, h, _ in pair)
                      if r is not None and r != release), None)
        if other is None:
            return pair, None
        if clock() - started + RELEASE_POLL_S > RELEASE_WAIT_S:
            return pair, other
        say(f"legacy-forward-check: {shown}: answered by release {other[:12]}, not {release[:12]}; "
            f"asked again in {RELEASE_POLL_S} s")
        sleep(RELEASE_POLL_S)


def sentry_lines(environ):
    """Reads the API Worker's client-limits lines of the check's user agent from Sentry."""
    import sentry_setup

    settings = sentry_setup.read_settings(sentry_setup.SETTINGS)
    api = sentry_setup.Sentry(settings["SENTRY_HOST"], environ["SENTRY_AUTH_TOKEN"], urllib.request.urlopen)
    mirror, why = sentry_setup.mirror_projects(api, settings)
    if mirror is None:
        sys.exit(f"legacy-forward-check: {why}")

    def read(since):
        minutes = int((time.time() - since) // 60) + 10
        status, body = sentry_setup._log_rows(api, mirror, minutes, query=f'event:client-limits user_agent:"{USER_AGENT}"',
                                              fields=["timestamp", "client", "user_agent"])
        if status != 200:
            sys.exit(f"legacy-forward-check: Sentry answered {sentry_setup.detail(status, body)}")
        return body["data"]
    return read


def own_clients(rows, since):
    return {r["client"] for r in rows if r["user_agent"] == USER_AGENT
            and datetime.fromisoformat(r["timestamp"].replace("Z", "+00:00")).timestamp() >= since}


def counted(lines, since, clock, sleep, say):
    """None when the API Worker counted one client for the check, else what is wrong."""
    clients = set()
    seen_at = None
    for attempt in range(LINES_WAIT_S // LINES_POLL_S + 1):
        if attempt:
            sleep(LINES_POLL_S)
        clients = own_clients(lines(since), since)
        if clients and seen_at is None:
            seen_at = clock()
        if len(clients) > 1:
            break
        if seen_at is not None and clock() - seen_at >= LINES_SETTLE_S:
            break
    if not clients:
        return f"no client-limits line of {USER_AGENT} read back within {LINES_WAIT_S} s"
    if len(clients) > 1:
        return (f"the API Worker counted {len(clients)} clients for {USER_AGENT} ({', '.join(sorted(clients))}): "
                "a forwarded request was counted as the proxy's, not the check's")
    say(f"legacy-forward-check: the API Worker counted one client for the check's user agent ({clients.pop()})")
    return None


def main(argv=None, *, transport=no_redirect_transport, run=subprocess.run, lines=None, environ=os.environ,
         clock=time.time, sleep=time.sleep):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--served-by", required=True, help="the routing switch, API_ADDRESSES_SERVED_BY")
    ap.add_argument("--legacy", required=True, help="the legacy API address, https://…")
    ap.add_argument("--primary", required=True, help="the primary API address, https://…")
    ap.add_argument("--test", required=True, help="the test address, https://…")
    ap.add_argument("--project", required=True)
    ap.add_argument("--secret", required=True, help="the copy token's name in Google's secret store")
    ap.add_argument("--release", required=True, help="the commit the ship deploys; only its answers are compared")
    a = ap.parse_args(argv)
    if a.served_by not in SERVED_BY:
        sys.exit(f"legacy-forward-check: --served-by must be one of {', '.join(SERVED_BY)}, not '{a.served_by}'")
    if "SENTRY_AUTH_TOKEN" not in environ or not environ["SENTRY_AUTH_TOKEN"]:
        sys.exit("legacy-forward-check: SENTRY_AUTH_TOKEN is not set")
    lines = lines or sentry_lines(environ)
    token = read_token(run, a.project, a.secret) if a.served_by == "statbotics-proxy" else None
    legacy, primary, test = (u.rstrip("/") for u in (a.legacy, a.primary, a.test))

    def say(line):
        print(line.replace(token, "[removed]") if token else line, flush=True)

    # (method, path, extra headers, forward-test target or None, the address compared with)
    if token is None:
        asks = [(m, p, h, None, primary) for m, p, h in SET]
    else:
        asks = [("GET", "/v3/", {}, "primary", primary)] + [(m, p, h, "test", test) for m, p, h in SET]
    read = Reader(tries=3, waits=(2.0, 5.0), timeout_s=TIMEOUT_S, transport=transport, clock=clock, sleep=sleep)
    since = clock()
    failed = False
    try:
        for method, path, extra, target, other in asks:
            headers = {"User-Agent": USER_AGENT, **extra}
            forwarded = dict(headers)
            if target is not None:
                forwarded.update({"x-statbotics-forward-test": token, "x-statbotics-forward-target": target})
            found = []
            shown = f"{method} {path} {'forwarded to ' + target if target else 'at the legacy address'} vs {other}"
            for _ in range(2):
                (via, direct), stale = ask_this_release(read, a.release, (legacy + path, method, forwarded),
                                                        (other + path, method, headers), clock, sleep, say, shown,
                                                        since)
                if stale is not None:
                    found = [f"still answered by release {stale[:12]} after {RELEASE_WAIT_S} s"]
                    break
                found = differences(via, direct)
                if not found:
                    break
            if found:
                failed = True
                say(f"legacy-forward-check: {shown}: {via[0]} differs: {'; '.join(found)}")
            else:
                say(f"legacy-forward-check: {shown}: {via[0]} equal")
    except NoAnswer as e:
        sys.exit(f"legacy-forward-check: failed: {e}")
    problem = counted(lines, since, clock, sleep, say)
    if problem:
        failed = True
        say(f"legacy-forward-check: {problem}")
    say("legacy-forward-check: failed" if failed else "legacy-forward-check: ok")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())

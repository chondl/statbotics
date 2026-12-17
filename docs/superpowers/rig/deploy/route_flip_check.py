#!/usr/bin/env python3
"""A route's Worker changed under requests (server-on-Cloudflare interfaces, sections 16.9
and 16.12): `make route-flip-check`. Standard library only.

  route_flip_check.py --zone popcornpenguins.com --host api-route-test-statbotics.popcornpenguins.com

With the route-test address's route naming `statbotics-proxy` (made once by `deploy.sh
route-test-address`), sends `GET /v3/` to the address RATE times a second: for LEAD_S, then
writes the route to `statbotics-api-worker` and sends for HOLD_S, then writes it back to the
proxy and sends for HOLD_S more. Each answer must be a Worker's: the proxy's (its `404 Not
found` for a host its map does not name) or the API Worker's (any answer carrying
`x-statbotics-release`). An answer that is neither (a Cloudflare 5xx or 52x) or no answer
fails the check, as does a change to the API Worker never seen or a route not seen to come
back. A request is never tried again: one try is the evidence. The route is left naming the
proxy: a write back that Cloudflare refuses is written once more, and a route left otherwise
is named.

Reads POPCORNPENGUINS_CLOUDFLARE_API_TOKEN from the environment; a missing one fails naming
it. The token is sent to Cloudflare only, in its header, and never printed. Prints one line
per answer that is not a Worker's (at most SHOWN), a summary and `route-flip-check: ok` or
`route-flip-check: failed`.
"""
import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

API = "https://api.cloudflare.com/client/v4"
TOKEN_VAR = "POPCORNPENGUINS_CLOUDFLARE_API_TOKEN"
# The synthetic test's prefix (api-worker/src/request_class.ts SYNTHETIC_AGENT_PREFIX): the
# API Worker counts these requests as the rig's, `synthetic`, left out of the cutover
# report's latency blocks, though the route-test address is no address it names.
USER_AGENT = "statbotics-synthetic-test/route-flip-check/1"
PROXY, API_WORKER = "statbotics-proxy", "statbotics-api-worker"
RATE = 10
LEAD_S = 5
HOLD_S = 30
TIMEOUT_S = 30.0
SHOWN = 20


def transport(url, method, timeout_s, headers, body=None):
    """One request with urllib: (status, lower-case headers, body bytes); an HTTP error status
    is returned as the answer, no answer raises."""
    req = urllib.request.Request(url, data=body.encode() if body is not None else None, method=method,
                                 headers={"User-Agent": USER_AGENT, **headers})
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as r:
            return r.status, {k.lower(): v for k, v in r.headers.items()}, r.read()
    except urllib.error.HTTPError as e:
        return e.code, {k.lower(): v for k, v in e.headers.items()}, e.read()


class Cloudflare:
    def __init__(self, send, api, token):
        self.send, self.api, self.token = send, api.rstrip("/"), token

    def call(self, method, path, body=None):
        """Cloudflare's `result`, or exits naming the call and Cloudflare's answer."""
        headers = {"Authorization": f"Bearer {self.token}"}
        if body is not None:
            headers["Content-Type"] = "application/json"
        status, _, raw = self.send(self.api + path, method, TIMEOUT_S, headers, None if body is None else json.dumps(body))
        answer = json.loads(raw) if raw[:1] == b"{" else {}
        if status != 200 or answer.get("success") is not True:
            return None, f"{method} {path}: Cloudflare answered {status}: {raw[:300].decode(errors='replace')}"
        return answer["result"], None


def whose(answer):
    """The Worker an answer is from, or None."""
    status, headers, body = answer
    if "x-statbotics-release" in headers:
        return API_WORKER
    if status == 404 and body == b"Not found":
        return PROXY
    return None


def main(argv=None, *, transport=transport, environ=os.environ, clock=time.monotonic, sleep=time.sleep):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--zone", required=True, help="the primary zone's name")
    ap.add_argument("--host", required=True, help="the route-test address")
    ap.add_argument("--api", default=API, help=argparse.SUPPRESS)  # tests point it at a fake
    ap.add_argument("--rate", type=int, default=RATE, help="requests a second (default 10)")
    ap.add_argument("--lead-s", type=int, default=LEAD_S, help="seconds of requests before the first write")
    ap.add_argument("--hold-s", type=int, default=HOLD_S, help="seconds of requests after each write")
    a = ap.parse_args(argv)
    if TOKEN_VAR not in environ or not environ[TOKEN_VAR]:
        sys.exit(f"route-flip-check: {TOKEN_VAR} is not set")
    cf = Cloudflare(transport, a.api, environ[TOKEN_VAR])
    zones, why = cf.call("GET", f"/zones?name={a.zone}")
    if why or not zones:
        sys.exit(f"route-flip-check: no zone {a.zone}: {why or 'none for this token'}")
    zone = zones[0]["id"]
    routes, why = cf.call("GET", f"/zones/{zone}/workers/routes")
    if why:
        sys.exit(f"route-flip-check: {why}")
    pattern = f"{a.host}/*"
    found = [r for r in routes if r["pattern"] == pattern]
    if not found:
        sys.exit(f"route-flip-check: no Worker route {pattern}; make it once with `deploy.sh route-test-address`")
    route = found[0]
    if route.get("script") != PROXY:
        sys.exit(f"route-flip-check: {pattern} names {route.get('script')}, not {PROXY}; nothing written")

    def write(script):
        _, why = cf.call("PUT", f"/zones/{zone}/workers/routes/{route['id']}", {"pattern": pattern, "script": script})
        if why is None:
            print(f"route-flip-check: {pattern} written to {script} at {clock() - start:.1f} s", flush=True)
        return why

    url = f"https://{a.host}/v3/"
    plan = [(a.lead_s, API_WORKER), (a.hold_s, PROXY), (a.hold_s, None)]
    problems, futures = [], []
    names = PROXY  # what the route names, as far as this check has written it
    start = clock()
    with ThreadPoolExecutor(max_workers=4 * a.rate) as pool:
        try:
            for seconds, then in plan:
                for _ in range(seconds * a.rate):
                    futures.append(pool.submit(transport, url, "GET", TIMEOUT_S, {"User-Agent": USER_AGENT}))
                    sleep(1.0 / a.rate)
                if then is not None:
                    why = write(then)
                    if why:
                        problems.append(why)
                        break
                    names = then
        finally:
            if names != PROXY:
                why = write(PROXY)
                if why:
                    why = write(PROXY)
                if why:
                    problems.append(f"{why}; the route {pattern} is left naming {names}: write it back by hand")
    counts = {PROXY: 0, API_WORKER: 0, None: 0}
    seen = []
    shown = 0
    for i, f in enumerate(futures):
        error = f.exception()
        by = None if error is not None else whose(f.result())
        counts[by] += 1
        seen.append(by)
        if by is None and shown < SHOWN:
            shown += 1
            what = f"no answer ({type(error).__name__}: {error})" if error is not None else f"{f.result()[0]}"
            print(f"route-flip-check: request {i + 1} at {i / a.rate:.1f} s: {what}, not a Worker's answer")
    print(f"route-flip-check: {len(futures)} requests, {counts[PROXY]} answered by {PROXY}, "
          f"{counts[API_WORKER]} by {API_WORKER}, {counts[None]} not a Worker's")
    if counts[None]:
        problems.append(f"{counts[None]} answers not a Worker's")
    if not problems:
        if API_WORKER not in seen:
            problems.append(f"the route's change to {API_WORKER} was never seen")
        elif PROXY not in seen[seen.index(API_WORKER):]:
            problems.append(f"the route's change back to {PROXY} was never seen")
    for p in problems:
        print(f"route-flip-check: {p}")
    print("route-flip-check: failed" if problems else "route-flip-check: ok")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())

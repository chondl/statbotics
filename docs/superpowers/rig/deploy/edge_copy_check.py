#!/usr/bin/env python3
"""The edge check: `make edge-copy-check` (the design's phase 1, "How it is verified"). Standard library only.

  edge_copy_check.py --data-url https://data-statbotics.popcornpenguins.com \\
      --bucket statbotics-site --zone popcornpenguins.com

Shows, on a test file no page reads, that Cloudflare's edge keeps its copy of a prepared file
until it is purged, and times the purge:

1. writes `test/edge-copy-check.bin` in the site bucket with
   `cache-control: public, s-maxage=86400, max-age=60`;
2. reads it at the data address until the edge answers from its copy (`cf-cache-status: HIT`
   with the written bytes), every `--poll` seconds for at most `--hold-wait` seconds;
3. writes new bytes to the same file and reads it once: the edge must still answer the old
   bytes;
4. purges the file's address from the zone's cache (`POST /zones/{zone}/purge_cache` with
   `files`), then reads until the new bytes arrive, for at most `--purge-wait` seconds, and
   prints the time from the purge to the new bytes;
5. deletes the test file, also after a failure.

A purge Cloudflare refuses fails naming the permission the deploy token lacks (Zone, Cache
Purge). Run it once the token may purge (the design's "What you need to do", item 2); it is a
measurement made by hand, never part of `make ship`.

The file is written through Cloudflare's R2 object interface (`r2_api.py`'s address) with its
`Cache-Control` given as a header. BELIEVED, not yet seen: that the interface stores that
header and the data address serves it; step 2 prints the `cache-control` served, so the first
run shows it.

Reads POPCORNPENGUINS_CLOUDFLARE_API_TOKEN and POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID from the
environment; a missing one fails naming it. The token is sent to Cloudflare's interface only.
"""
import argparse
import json
import os
import secrets
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

API = "https://api.cloudflare.com/client/v4"
TOKEN_VAR = "POPCORNPENGUINS_CLOUDFLARE_API_TOKEN"
ACCOUNT_VAR = "POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID"
KEY = "test/edge-copy-check.bin"
CACHE = "public, s-maxage=86400, max-age=60"
USER_AGENT = "statbotics-rig (edge copy check)"  # the data address refuses Python's default
TIMEOUT_S = 30.0


class CheckFailed(Exception):
    """The edge did not behave as the check requires; the message says what was seen."""


def need(environ, name):
    """The value of a required environment variable; exits naming it when unset or empty."""
    if name not in environ or not environ[name]:
        sys.exit(f"edge-copy-check: {name} is not set")
    return environ[name]


def fetch(opener, url, method="GET", data=None, headers=None):
    """(status, headers with lower-case names, body) of one request; an HTTP error is an answer."""
    req = urllib.request.Request(url, data=data, method=method, headers={"User-Agent": USER_AGENT, **(headers or {})})
    try:
        with opener(req, timeout=TIMEOUT_S) as r:
            return r.status, {k.lower(): v for k, v in r.headers.items()}, r.read()
    except urllib.error.HTTPError as e:
        return e.code, {k.lower(): v for k, v in (e.headers or {}).items()}, e.read()


class Cloudflare:
    def __init__(self, opener, api, token, account):
        self.opener, self.api, self.token, self.account = opener, api.rstrip("/"), token, account

    def call(self, method, path, data=None, headers=None):
        status, _, body = fetch(self.opener, self.api + path, method, data,
                                {"Authorization": f"Bearer {self.token}", **(headers or {})})
        return status, body

    def _object(self, bucket):
        return f"/accounts/{self.account}/r2/buckets/{bucket}/objects/" + urllib.parse.quote(KEY, safe="")

    def put(self, bucket, data):
        status, body = self.call("PUT", self._object(bucket), data,
                                 {"Content-Type": "application/octet-stream", "Cache-Control": CACHE})
        if status != 200:
            raise CheckFailed(f"writing {KEY} in {bucket}: Cloudflare answered {status}: {body[:300]!r}")

    def delete(self, bucket):
        status, body = self.call("DELETE", self._object(bucket))
        if status != 200:
            raise CheckFailed(f"deleting {KEY} in {bucket}: Cloudflare answered {status}: {body[:300]!r}")

    def zone_id(self, zone):
        status, body = self.call("GET", "/zones?" + urllib.parse.urlencode({"name": zone}))
        if status != 200 or not json.loads(body).get("result"):
            raise CheckFailed(f"no zone {zone} for this token (Cloudflare answered {status}: {body[:300]!r})")
        return json.loads(body)["result"][0]["id"]

    def purge(self, zone, url):
        status, body = self.call("POST", f"/zones/{self.zone_id(zone)}/purge_cache",
                                 json.dumps({"files": [url]}).encode(), {"Content-Type": "application/json"})
        if status != 200:
            raise CheckFailed(
                f"the purge was refused (Cloudflare answered {status}: {body[:300].decode(errors='replace')}): "
                f"the deploy token needs the permission Zone, Cache Purge on {zone}")


def wait_for(opener, url, want, wait_s, poll_s, clock, sleep, hit=False):
    """Read `url` until it answers `want` (and, with `hit`, from the edge's copy); the seconds it
    took and the cache-control served. None after the bound."""
    start = clock()
    for attempt in range(int(wait_s // poll_s) + 1):
        if attempt:
            sleep(poll_s)
        status, headers, body = fetch(opener, url)
        if status == 200 and body == want and (not hit or headers.get("cf-cache-status") == "HIT"):
            return clock() - start, headers.get("cache-control")
    return None


def check(cf, opener, a, clock, sleep, say):
    url = f"{a.data_url.rstrip('/')}/{KEY}"
    old = b"edge-copy-check old " + secrets.token_hex(8).encode()
    new = b"edge-copy-check new " + secrets.token_hex(8).encode()
    cf.put(a.bucket, old)
    held = wait_for(opener, url, old, a.hold_wait, a.poll, clock, sleep, hit=True)
    if held is None:
        raise CheckFailed(f"the edge never answered from its copy within {a.hold_wait:g} s ({url})")
    say(f"edge-copy-check: the edge answered from its copy {held[0]:.1f} s after the write "
        f"(cache-control served: {held[1]})")
    cf.put(a.bucket, new)
    status, headers, body = fetch(opener, url)
    if body != old:
        raise CheckFailed(f"the edge did not hold the old copy: after the rewrite it answered {status} "
                          f"({headers.get('cf-cache-status')}) with {'the new bytes' if body == new else repr(body[:60])}")
    say("edge-copy-check: after the rewrite the edge still answered the old copy")
    cf.purge(a.zone, url)
    purged = wait_for(opener, url, new, a.purge_wait, a.poll, clock, sleep)
    if purged is None:
        raise CheckFailed(f"the new bytes were not served within {a.purge_wait:g} s of the purge")
    say(f"edge-copy-check: the edge held the old copy until the purge; the new bytes {purged[0]:.1f} s after the purge")


def main(argv=None, *, opener=urllib.request.urlopen, environ=os.environ, clock=time.monotonic, sleep=time.sleep):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data-url", required=True, help="the data address, https://…")
    ap.add_argument("--bucket", required=True, help="the site bucket the data address serves")
    ap.add_argument("--zone", required=True, help="the data address's zone")
    ap.add_argument("--api", default=API, help=argparse.SUPPRESS)  # tests point it at a fake
    ap.add_argument("--hold-wait", type=float, default=60.0, help="seconds for the edge to hold its copy")
    ap.add_argument("--purge-wait", type=float, default=120.0, help="seconds for the new bytes after the purge")
    ap.add_argument("--poll", type=float, default=1.0, help="seconds between reads")
    a = ap.parse_args(argv)
    cf = Cloudflare(opener, a.api, need(environ, TOKEN_VAR), need(environ, ACCOUNT_VAR))
    try:
        try:
            check(cf, opener, a, clock, sleep, print)
        finally:
            cf.delete(a.bucket)
            print(f"edge-copy-check: {KEY} deleted")
    except CheckFailed as e:
        sys.exit(f"edge-copy-check: failed: {e}")
    print("edge-copy-check: ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())

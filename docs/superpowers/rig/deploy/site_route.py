#!/usr/bin/env python3
"""Show which Cloudflare Worker a hostname's Worker route points at (read-only).

The site's address is served through a Worker route (`<host>/*`) that points at the
static site (`statbotics-site`, an assets-only Worker: no script runs and no request is
billed). Decommissioning step 1 reads it; the command goes after the decommissioning.

  site_route.py show <host>

Reads POPCORNPENGUINS_CLOUDFLARE_API_TOKEN from the environment; never prints it.
"""
import json
import os
import sys
import urllib.error
import urllib.request

API = "https://api.cloudflare.com/client/v4"
ZONE_NAME = os.environ.get("CF_ZONE_NAME", "popcornpenguins.com")


def call(method, path, body=None):
    token = os.environ.get("POPCORNPENGUINS_CLOUDFLARE_API_TOKEN")
    if not token:
        sys.exit("ERROR: POPCORNPENGUINS_CLOUDFLARE_API_TOKEN is not set")
    req = urllib.request.Request(
        API + path, method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        try:
            return json.loads(e.read())
        except Exception:
            return {"success": False, "errors": [{"message": f"HTTP {e.code}"}]}


def zone_id():
    d = call("GET", f"/zones?name={ZONE_NAME}")
    return d["result"][0]["id"]


def find_route(zone, host):
    d = call("GET", f"/zones/{zone}/workers/routes")
    for r in d.get("result") or []:
        if r.get("pattern") == f"{host}/*":
            return r
    return None


def main():
    if len(sys.argv) != 3 or sys.argv[1] != "show":
        sys.exit(__doc__)
    host = sys.argv[2]
    route = find_route(zone_id(), host)
    print(f"{host}/* -> {route.get('script') if route else '(no route)'}")


if __name__ == "__main__":
    main()

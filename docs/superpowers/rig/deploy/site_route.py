#!/usr/bin/env python3
"""Point a hostname's Cloudflare Worker route at a Worker, or show where it points.

The site's address is served through a Worker route (`<host>/*`). Moving the site
from the reverse-proxy Worker (`statbotics-proxy`, which runs on every request) to
the static site (`statbotics-site`, an assets-only Worker: no script runs and no
request is billed) is one change of that route's script, and going back is the same
change in reverse.

  site_route.py show  <host>
  site_route.py point <host> <worker>      # creates the proxied placeholder record and the route if absent

Reads POPCORNPENGUINS_CLOUDFLARE_API_TOKEN and POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID
from the environment; prints neither.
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
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    cmd, host = sys.argv[1], sys.argv[2]
    zone = zone_id()
    route = find_route(zone, host)
    if cmd == "show":
        print(f"{host}/* -> {route.get('script') if route else '(no route)'}")
        return
    if cmd != "point" or len(sys.argv) < 4:
        sys.exit(__doc__)
    worker = sys.argv[3]
    if route is None:
        name = host[: -len(ZONE_NAME) - 1]
        d = call("POST", f"/zones/{zone}/dns_records", {"type": "AAAA", "name": name, "content": "100::", "proxied": True})
        if not d.get("success") and "already exists" not in json.dumps(d.get("errors")):
            sys.exit(f"ERROR creating the placeholder record: {d.get('errors')}")
        d = call("POST", f"/zones/{zone}/workers/routes", {"pattern": f"{host}/*", "script": worker})
    else:
        d = call("PUT", f"/zones/{zone}/workers/routes/{route['id']}", {"pattern": f"{host}/*", "script": worker})
    if not d.get("success"):
        sys.exit(f"ERROR: {d.get('errors')}")
    print(f"{host}/* -> {worker} (was {route.get('script') if route else 'no route'})")


if __name__ == "__main__":
    main()

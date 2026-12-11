"""Read-only: the account's Worker scripts with 'statbotics' in the name (whether each has
code or only assets), and Worker invocation counts per script over a recent window
(GraphQL analytics query; a query, it changes nothing). Token never printed.

Usage: python3 -I cf_workers.py SINCE_ISO UNTIL_ISO OUT.json
"""
import json
import os
import sys
import urllib.error
import urllib.request

TOKEN = os.environ.get("POPCORNPENGUINS_CLOUDFLARE_API_TOKEN")
ACCOUNT = os.environ.get("POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID")
if not TOKEN or not ACCOUNT:
    sys.exit("missing POPCORNPENGUINS_CLOUDFLARE_API_TOKEN or POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID")
API = "https://api.cloudflare.com/client/v4"


def call(path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(API + path, data=data, headers={
        "Authorization": "Bearer " + TOKEN, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        return {"http_error": e.code}


out = {}
scripts = call(f"/accounts/{ACCOUNT}/workers/scripts")
keep = ("id", "has_assets", "has_modules", "handlers", "modified_on", "usage_model", "placement_mode")
out["scripts"] = [{k: s.get(k) for k in keep} for s in (scripts.get("result") or [])
                  if "statbotics" in (s.get("id") or "")] or scripts
q = """query($a: String!, $s: Time!, $u: Time!) { viewer { accounts(filter: {accountTag: $a}) {
  workersInvocationsAdaptive(limit: 50, filter: {datetime_geq: $s, datetime_leq: $u}) {
    sum { requests } dimensions { scriptName } } } } }"""
out["invocations"] = call("/graphql", {"query": q, "variables": {"a": ACCOUNT, "s": sys.argv[1], "u": sys.argv[2]}})
out["window"] = [sys.argv[1], sys.argv[2]]
with open(sys.argv[3], "w") as f:
    json.dump(out, f, indent=1)
print(json.dumps(out, indent=1)[:3000])

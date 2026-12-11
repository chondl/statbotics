"""Read-only Cloudflare API inspection (GET requests only) of the zone
popcornpenguins.com, the Worker statbotics-site and the R2 bucket's custom domain.
The token comes from the environment and is never printed.

Usage: python3 -I cf_read.py OUT.json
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


def get(path):
    req = urllib.request.Request(API + path, headers={"Authorization": "Bearer " + TOKEN})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        try:
            body = json.loads(e.read())
        except Exception:
            body = None
        return {"http_error": e.code, "errors": (body or {}).get("errors")}


out = {}
zones = get("/zones?name=popcornpenguins.com")
zone = (zones.get("result") or [{}])[0].get("id")
out["zone_found"] = bool(zone)
if zone:
    s = get(f"/zones/{zone}/settings")
    keep = {"0rtt", "early_hints", "http2", "http3", "tls_1_3", "brotli", "rocket_loader",
            "email_obfuscation", "browser_cache_ttl", "cache_level", "always_use_https",
            "min_tls_version", "minify", "server_side_exclude", "speed_brain", "h2_prioritization",
            "polish", "mirage", "automatic_https_rewrites", "development_mode", "ipv6",
            "always_online", "origin_max_http_version", "fonts", "ssl"}
    if "result" in s:
        out["settings"] = {x["id"]: x.get("value") for x in s["result"] if x["id"] in keep}
    else:
        out["settings"] = s
    out["tiered_caching"] = get(f"/zones/{zone}/argo/tiered_caching")
    out["regional_tiered_cache"] = get(f"/zones/{zone}/cache/regional_tiered_cache")
    out["tiered_cache_smart_topology"] = get(f"/zones/{zone}/cache/tiered_cache_smart_topology_enable")
    for phase in ["http_request_cache_settings", "http_request_dynamic_redirect",
                  "http_request_transform", "http_response_headers_transform",
                  "http_response_compression"]:
        out["ruleset_" + phase] = get(f"/zones/{zone}/rulesets/phases/{phase}/entrypoint")
    out["web_analytics_rum"] = get(f"/accounts/{ACCOUNT}/rum/site_info/list")
    routes = get(f"/zones/{zone}/workers/routes")
    out["worker_routes"] = routes.get("result", routes)
out["r2_custom_domains"] = get(f"/accounts/{ACCOUNT}/r2/buckets/statbotics-site/domains/custom")
out["worker_domains"] = [d for d in (get(f"/accounts/{ACCOUNT}/workers/domains").get("result") or [])
                         if "statbotics" in (d.get("hostname") or "")]
with open(sys.argv[1], "w") as f:
    json.dump(out, f, indent=1)
print("written")

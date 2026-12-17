#!/usr/bin/env python3
"""Who calls the pipeline's paths through the API addresses (server-on-Cloudflare
interfaces, section 16.9; the plan's phase 3 "Before the cutover ship", line 7). Standard
library only.

  outside_callers.py --since <ISO> --project P --service statbotics-api --region us-central1

Reads the server's request logs since `--since`, read-only (`gcloud logging read`), for
`/v3/data/` and `/v3/site/update_curr_year`, the failure check (`/v3/data/failures`) left out,
and prints one line per remote network (Cloudflare's addresses, Google's, other) and user agent
with its count, the pipeline's, Cloud Scheduler's and the rig's user agents marked. From the
preparatory ship on, the pipeline's own calls, Cloud Scheduler's and the rig's reach the
server's own address directly, so a request that reached the server from Cloudflare's
addresses came through a proxy and is named an outside caller, whatever its user agent. The
two address lists are read from where Cloudflare and Google publish them.

Prints a last line with the counts and exits 1 when any outside caller is found.
"""
import argparse
import ipaddress
import json
import subprocess
import sys
import time
import urllib.parse
from collections import Counter

from http_reads import Reader, urlopen_transport

CLOUDFLARE_IPS = "https://api.cloudflare.com/client/v4/ips"
GOOGLE_IPS = "https://www.gstatic.com/ipranges/goog.json"
FAILURE_CHECK = "/v3/data/failures"
MARKS = (("statbotics-pipeline/", "the pipeline"), ("Google-Cloud-Scheduler", "Cloud Scheduler"),
         ("statbotics-rig", "the rig"))


def networks(read):
    """{"cloudflare": [nets], "google": [nets]} from the two published lists."""
    found = {}
    for name, url in (("cloudflare", CLOUDFLARE_IPS), ("google", GOOGLE_IPS)):
        status, _, body = read(url)
        if status != 200:
            sys.exit(f"outside-callers: {url} answered {status}")
        data = json.loads(body)
        if name == "cloudflare":
            cidrs = data["result"]["ipv4_cidrs"] + data["result"]["ipv6_cidrs"]
        else:
            cidrs = [p["ipv4Prefix"] if "ipv4Prefix" in p else p["ipv6Prefix"] for p in data["prefixes"]]
        found[name] = [ipaddress.ip_network(c) for c in cidrs]
    return found


def network_of(ip, nets):
    address = ipaddress.ip_address(ip)
    for name in ("cloudflare", "google"):
        if any(address.version == n.version and address in n for n in nets[name]):
            return name
    return "other"


def mark(ua):
    for prefix, name in MARKS:
        if ua.startswith(prefix):
            return name
    return None


def main(argv=None, *, run=subprocess.run, transport=urlopen_transport, sleep=time.sleep):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--since", required=True, help="ISO time, e.g. the preparatory ship's start")
    ap.add_argument("--project", required=True)
    ap.add_argument("--service", required=True)
    ap.add_argument("--region", required=True)
    a = ap.parse_args(argv)
    query = " AND ".join([
        'resource.type="cloud_run_revision"', f'resource.labels.service_name="{a.service}"',
        f'resource.labels.location="{a.region}"', f'logName="projects/{a.project}/logs/run.googleapis.com%2Frequests"',
        f'timestamp>="{a.since}"',
        '(httpRequest.requestUrl:"/v3/data/" OR httpRequest.requestUrl:"/v3/site/update_curr_year")'])
    p = run(["gcloud", "--project", a.project, "logging", "read", query, "--format=json", "--order=asc"],
            capture_output=True, text=True)
    if p.returncode != 0:
        sys.exit(f"outside-callers: gcloud logging read failed (exit {p.returncode}): {(p.stderr or '').strip()}")
    entries = json.loads(p.stdout or "[]")
    nets = networks(Reader(tries=3, waits=(2.0, 5.0), timeout_s=30.0, transport=transport, sleep=sleep))
    counts = Counter()
    left_out = 0
    for e in entries:
        req = e["httpRequest"]
        path = urllib.parse.urlsplit(req["requestUrl"]).path
        if path == FAILURE_CHECK:
            left_out += 1
            continue
        if not (path.startswith("/v3/data/") or path == "/v3/site/update_curr_year"):
            continue
        ua = req["userAgent"] if "userAgent" in req else ""
        counts[(network_of(req["remoteIp"], nets), ua)] += 1
    outside = 0
    for (net, ua), n in sorted(counts.items(), key=lambda kv: (kv[0][0], -kv[1], kv[0][1])):
        named = mark(ua)
        flag = " OUTSIDE CALLER" if net == "cloudflare" else ""
        outside += n if flag else 0
        print(f"outside-callers: {net} {n} {ua or '(no user agent)'}{f' ({named})' if named else ''}{flag}")
    print(f"outside-callers: {sum(counts.values())} requests for the pipeline's paths since {a.since}"
          f" ({left_out} of the failure check left out); {outside} from Cloudflare's addresses")
    return 1 if outside else 0


if __name__ == "__main__":
    sys.exit(main())

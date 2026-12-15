#!/usr/bin/env python3
"""The icon move's first check (F3.6): every icon file in Google's storage has a copy in
the site bucket with the same MD5.

Reads Google's `icons/` MD5s (`gcloud storage objects list`) and the site bucket's
`icons/` ETags (Cloudflare's object list), compares `icons/{year}/{start}` with
`icons/{year}/{start}.bin`, prints each file that differs or has no copy, and last
`N of M match`. Exits 1 unless every file matches. Read-only. Usage:

  icons_compare.py [--bucket statbotics-staging-site] [--site-bucket statbotics-site]

Secrets: POPCORNPENGUINS_CLOUDFLARE_API_TOKEN and POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID
from the environment; a missing one fails naming it. Nothing is printed from them.
Stdlib only, with `gcloud` on the path.
"""
import argparse
import base64
import json
import os
import subprocess
import sys
import urllib.parse
import urllib.request

CF_API = "https://api.cloudflare.com/client/v4"
PREFIX = "icons/"


def cloudflare_env():
    """(token, account) from the environment; a missing one fails naming it."""
    for name in ("POPCORNPENGUINS_CLOUDFLARE_API_TOKEN", "POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID"):
        if name not in os.environ or not os.environ[name]:
            sys.exit(f"icons-compare: {name} is not set")
    return os.environ["POPCORNPENGUINS_CLOUDFLARE_API_TOKEN"], os.environ["POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID"]


def run_command(args):
    return subprocess.run(args, capture_output=True, text=True, check=True).stdout


def google_md5s(bucket, run=run_command):
    """{name: hex MD5} of every object under icons/ in Google's bucket."""
    out = run(["gcloud", "storage", "objects", "list", f"gs://{bucket}/{PREFIX}**", "--format=json"])
    return {o["name"]: base64.b64decode(o["md5_hash"]).hex() for o in json.loads(out)}


def site_etags(bucket, token, account, opener=urllib.request.urlopen):
    """{key: ETag} of every object under icons/ in the R2 bucket, every page of the list."""
    etags, cursor = {}, None
    while True:
        query = {"prefix": PREFIX, "per_page": "1000"}
        if cursor:
            query["cursor"] = cursor
        req = urllib.request.Request(
            f"{CF_API}/accounts/{urllib.parse.quote(account)}/r2/buckets/{urllib.parse.quote(bucket)}/objects?"
            + urllib.parse.urlencode(query),
            headers={"Authorization": "Bearer " + token})
        with opener(req, timeout=60) as r:
            answer = json.loads(r.read())
        if not answer.get("success"):
            sys.exit("icons-compare: Cloudflare refused the object list: "
                     + "; ".join(str(e.get("message")) for e in answer.get("errors") or []))
        for o in answer["result"]:
            etags[o["key"]] = o["etag"].strip('"')
        info = answer.get("result_info") or {}
        if not info.get("is_truncated"):
            return etags
        cursor = info["cursor"]


def compare(bucket, site_bucket, run=run_command, opener=urllib.request.urlopen, token=None, account=None,
            say=print):
    """True when every Google icon file has a copy with the same MD5 (and there is at least one)."""
    if token is None or account is None:
        token, account = cloudflare_env()
    google = google_md5s(bucket, run)
    site = site_etags(site_bucket, token, account, opener)
    matched = 0
    for name in sorted(google):
        copy = site.get(name + ".bin")
        if copy is None:
            say(f"no copy: {name}")
        elif copy != google[name]:
            say(f"differs: {name} Google {google[name]}, site bucket {copy}")
        else:
            matched += 1
    say(f"{matched} of {len(google)} match")
    return bool(google) and matched == len(google)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--bucket", default="statbotics-staging-site", help="Google's bucket")
    ap.add_argument("--site-bucket", default="statbotics-site", help="the R2 site bucket")
    a = ap.parse_args(argv)
    sys.exit(0 if compare(a.bucket, a.site_bucket) else 1)


if __name__ == "__main__":
    main()

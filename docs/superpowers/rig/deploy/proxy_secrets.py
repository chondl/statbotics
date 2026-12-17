#!/usr/bin/env python3
"""The ship's first-part step `proxy-secrets` (server-on-Cloudflare interfaces, section
16.2). Standard library only.

  proxy_secrets.py --api-worker statbotics-api-worker --proxy statbotics-proxy

Before anything is built or uploaded, reads the bindings of the API Worker and of the proxy in
the primary account (the primary account's variables) and of the proxy in the legacy account
(the unprefixed variables), `GET /accounts/{account}/workers/scripts/{name}/settings`, and
fails, naming the Worker, when one holds no secret `COPY_TOKEN`. Every Worker is read, so one
run names every problem. It writes nothing, and no value of a secret is ever in an answer.

Prints `proxy-secrets: COPY_TOKEN in statbotics-api-worker, statbotics-proxy, legacy
statbotics-proxy`, or one `proxy-secrets: failed: …` line per problem and exits 1. The tokens
are sent to Cloudflare only, in their header, and never printed.
"""
import argparse
import json
import os
import sys
import time

from http_reads import NoAnswer, Reader, urlopen_transport

API = "https://api.cloudflare.com/client/v4"
SECRET = "COPY_TOKEN"
PRIMARY = ("POPCORNPENGUINS_CLOUDFLARE_API_TOKEN", "POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID")
LEGACY = ("CLOUDFLARE_API_TOKEN", "CLOUDFLARE_ACCOUNT_ID")


def problem(read, api, token, account, name, shown):
    """None when the Worker holds the secret, else what is wrong."""
    url = f"{api.rstrip('/')}/accounts/{account}/workers/scripts/{name}/settings"
    status, _, body = read(url, headers={"Authorization": f"Bearer {token}"})
    if status != 200:
        return f"{shown}: Cloudflare answered {status}: {body[:300].decode(errors='replace')}"
    answer = json.loads(body)
    if answer.get("success") is not True:
        return f"{shown}: Cloudflare answered 200 without success: {json.dumps(answer.get('errors'))}"
    held = [b for b in answer["result"]["bindings"] if b["name"] == SECRET and b["type"] == "secret_text"]
    return None if held else f"{shown} holds no {SECRET}"


def main(argv=None, *, transport=urlopen_transport, environ=os.environ, sleep=time.sleep):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--api-worker", required=True, help="the API Worker's name (primary account)")
    ap.add_argument("--proxy", required=True, help="the proxy Worker's name (both accounts)")
    ap.add_argument("--api", default=API, help=argparse.SUPPRESS)  # tests point it at a fake
    a = ap.parse_args(argv)
    missing = [n for n in PRIMARY + LEGACY if n not in environ or not environ[n]]
    if missing:
        sys.exit(f"proxy-secrets: {', '.join(missing)} is not set")
    pp = (environ[PRIMARY[0]], environ[PRIMARY[1]])
    legacy = (environ[LEGACY[0]], environ[LEGACY[1]])
    workers = [(pp, a.api_worker, a.api_worker), (pp, a.proxy, a.proxy), (legacy, a.proxy, f"legacy {a.proxy}")]
    read = Reader(tries=4, waits=(2.0, 5.0, 10.0), timeout_s=30.0, transport=transport, sleep=sleep)
    try:
        problems = [p for (token, account), name, shown in workers
                    if (p := problem(read, a.api, token, account, name, shown)) is not None]
    except NoAnswer as e:
        sys.exit(f"proxy-secrets: failed: {e}")
    for p in problems:
        print(f"proxy-secrets: failed: {p}")
    if problems:
        return 1
    print(f"proxy-secrets: {SECRET} in {', '.join(shown for _, _, shown in workers)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

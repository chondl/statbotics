#!/usr/bin/env python3
"""The first half of `make api-worker-sentry-test` (interfaces 7.1, 11). Standard library only.

  api_worker_sentry_test.py --address https://<TEST_ADDRESS> --project P --secret row-store-token

Reads Google's latest version of the row store's token into this process
(`gcloud secrets versions access latest`, its standard output captured, never echoed) and
sends `POST <address>/_row-store/main/sentry-test` with it in the `Authorization` header,
once: the API Worker then writes one `sentry-test` log line and one test error to Sentry's
server project and answers `200 {"sent": true}`. Anything else fails, naming the status and
the answer. The make target then reads the line back from Sentry. The token is never on a
command line, in a file or in what is printed.
"""
import argparse
import json
import subprocess
import sys

from http_reads import urlopen_transport

STORE = "main"
TIMEOUT_S = 30.0


def read_token(run, project, secret):
    p = run(["gcloud", "--project", project, "secrets", "versions", "access", "latest", f"--secret={secret}"],
            capture_output=True, text=True)
    if p.returncode != 0 or not p.stdout:
        sys.exit(f"api-worker-sentry-test: Google's latest version of {secret} could not be read "
                 f"(exit {p.returncode}): {(p.stderr or '').strip()}")
    return p.stdout


def main(argv=None, *, run=subprocess.run, transport=urlopen_transport):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--address", required=True, help="the test address, https://…")
    ap.add_argument("--project", required=True)
    ap.add_argument("--secret", required=True, help="the row store token's name in Google's secret store")
    a = ap.parse_args(argv)
    token = read_token(run, a.project, a.secret)
    url = f"{a.address.rstrip('/')}/_row-store/{STORE}/sentry-test"
    status, _, body = transport(url, "POST", TIMEOUT_S, {"Authorization": f"Bearer {token}"})
    said = body[:300].decode(errors="replace").replace(token, "[removed]")
    if status != 200 or json.loads(body) != {"sent": True}:
        sys.exit(f"api-worker-sentry-test: failed: the API Worker answered {status} {said}")
    print(f"api-worker-sentry-test: the API Worker answered {status} {said}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

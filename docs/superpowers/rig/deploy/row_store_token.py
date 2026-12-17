#!/usr/bin/env python3
"""The row store's token: `make row-store-token [ROTATE=1]` (interfaces 1 and 11). Standard library only.

  row_store_token.py --project P --secret row-store-token --worker statbotics-api-worker \\
      --wrangler "yarn --cwd <checkout>/api-worker -s wrangler" [--rotate]

Safe to run any number of times:

1. Google's half is `deploy.sh row-store-secret`, beside the other secret steps: when Secret
   Manager has no secret `--secret` it is created with a random value of 32 bytes, piped
   into `gcloud`'s standard input; `--rotate` (`ROTATE=1`) on a secret that exists adds a new
   version the same way; every run ensures the compute service account may read it.
   `make ship` must follow a rotation at once: the service reads `:latest` only at its roll.
2. When the Worker `--worker` exists in the primary account (its Worker scripts list), it
   reads Google's latest version into this process and gives it to `wrangler secret put
   ROW_STORE_TOKEN` through standard input. A Worker not yet deployed is left alone: the
   first `make ship` creates it, and this command run again then sets the secret.

It prints one line, `row-store-token: <created|exists>, granted, worker <set|absent>`, and
after a rotation a second saying a ship must follow. The token is never printed, never on a
command line and never in a file. A refused command stops it, naming the command.

Reads POPCORNPENGUINS_CLOUDFLARE_API_TOKEN and POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID (a missing
one fails naming it); every wrangler call sets CLOUDFLARE_API_TOKEN and CLOUDFLARE_ACCOUNT_ID
from them on its own command, because in this repository the unprefixed names are the legacy
account's.
"""
import argparse
import json
import os
import re
import shlex
import subprocess
import sys

from http_reads import Reader, urlopen_transport

API = "https://api.cloudflare.com/client/v4"
TOKEN_VAR = "POPCORNPENGUINS_CLOUDFLARE_API_TOKEN"
ACCOUNT_VAR = "POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID"
WORKER_SECRET = "ROW_STORE_TOKEN"
DEPLOY_SH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "deploy.sh")
SECRET_LINE = re.compile(r"^row-store-secret: (created|exists|rotated), granted$", re.M)


def need(environ, name):
    """The value of a required environment variable; exits naming it when unset or empty."""
    if name not in environ or not environ[name]:
        sys.exit(f"row-store-token: {name} is not set")
    return environ[name]


class Commands:
    """Runs deploy.sh, gcloud and wrangler, standard output captured; a refusal exits naming the
    command (never its standard input, and with any value read removed from what is printed)."""

    def __init__(self, run, project, wrangler, environ):
        self.run, self.project, self.environ = run, project, environ
        self.wrangler_cmd = shlex.split(wrangler)
        self.wrangler_env = dict(environ, CLOUDFLARE_API_TOKEN=environ[TOKEN_VAR],
                                 CLOUDFLARE_ACCOUNT_ID=environ[ACCOUNT_VAR])
        self.hidden = []

    def _call(self, args, shown, input=None, env=None):
        p = self.run(args, input=input, capture_output=True, text=True, env=env)
        if p.returncode != 0:
            said = (p.stderr or "").strip()
            for value in self.hidden:
                said = said.replace(value, "[removed]")
            sys.exit(f"row-store-token: `{shown}` failed (exit {p.returncode}): {said}")
        return p.stdout

    def deploy_step(self, step, **settings):
        return self._call([DEPLOY_SH, step], f"deploy.sh {step}", env=dict(self.environ, **settings))

    def gcloud(self, *args):
        return self._call(["gcloud", "--project", self.project, *args], "gcloud " + " ".join(args))

    def wrangler(self, *args, input=None):
        return self._call([*self.wrangler_cmd, *args], "wrangler " + " ".join(args), input=input,
                          env=self.wrangler_env)

    def hide(self, value):
        self.hidden.append(value)
        return value


def worker_exists(read, api, token, account, worker):
    url = f"{api.rstrip('/')}/accounts/{account}/workers/scripts"
    status, _, body = read(url, headers={"Authorization": f"Bearer {token}"})
    if status != 200:
        sys.exit(f"row-store-token: the Worker scripts list: Cloudflare answered {status}: "
                 f"{body[:300].decode(errors='replace')}")
    answer = json.loads(body)
    if answer.get("success") is not True:
        sys.exit(f"row-store-token: the Worker scripts list: {json.dumps(answer.get('errors'))}")
    return worker in [s["id"] for s in answer["result"]]


def main(argv=None, *, run=subprocess.run, transport=urlopen_transport, environ=os.environ):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--project", required=True)
    ap.add_argument("--secret", required=True, help="the secret's name in Google's secret store")
    ap.add_argument("--worker", required=True, help="the API Worker's name")
    ap.add_argument("--wrangler", required=True, help="the command that runs the Worker's pinned wrangler")
    ap.add_argument("--api", default=API, help=argparse.SUPPRESS)  # tests point it at a fake
    ap.add_argument("--rotate", action="store_true", help="add a new value (make ship must follow)")
    a = ap.parse_args(argv)
    token, account = need(environ, TOKEN_VAR), need(environ, ACCOUNT_VAR)
    cmd = Commands(run, a.project, a.wrangler, environ)

    said = cmd.deploy_step("row-store-secret", PROJECT_ID=a.project, ROW_STORE_TOKEN_SECRET=a.secret,
                           ROTATE="1" if a.rotate else "")
    m = SECRET_LINE.search(said)
    if not m:
        sys.exit(f"row-store-token: deploy.sh row-store-secret did not say what it did: {said[-300:]!r}")
    state = m.group(1)

    read = Reader(tries=3, waits=(2.0, 5.0), timeout_s=30.0, transport=transport)
    worker = "absent"
    if worker_exists(read, a.api, token, account, a.worker):
        latest = cmd.hide(cmd.gcloud("secrets", "versions", "access", "latest", f"--secret={a.secret}"))
        if not latest:
            sys.exit(f"row-store-token: Google's latest version of {a.secret} is empty")
        cmd.wrangler("secret", "put", WORKER_SECRET, "--name", a.worker, input=latest)
        worker = "set"

    print(f"row-store-token: {'created' if state == 'created' else 'exists'}, granted, worker {worker}")
    if state == "rotated":
        print("row-store-token: new version added; run `make ship` now: the service reads it only at its roll")
    return 0


if __name__ == "__main__":
    sys.exit(main())

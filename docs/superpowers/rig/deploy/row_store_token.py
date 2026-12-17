#!/usr/bin/env python3
"""The row store's token: `make row-store-token [ROTATE=1]` (interfaces 1 and 11). Standard library only.

  row_store_token.py --project P --secret row-store-token --worker statbotics-api-worker \\
      --wrangler "yarn --cwd <checkout>/api-worker -s wrangler" [--rotate]

Safe to run any number of times:

1. When Google's secret store has no secret `--secret`, it creates it with a random value of
   32 bytes (URL-safe base64), given to `gcloud` through standard input. `--rotate` on a
   secret that exists adds a new version the same way; `make ship` must follow at once,
   because the service reads `:latest` only at its roll.
2. Every run ensures the compute service account may read the secret
   (`roles/secretmanager.secretAccessor`).
3. When the Worker `--worker` exists in the primary account (its Worker scripts list), it
   reads Google's latest version into this process and gives it to `wrangler secret put
   ROW_STORE_TOKEN` through standard input. A Worker not yet deployed is left alone: the
   first `make ship` creates it, and this command run again then sets the secret.

It prints one line, `row-store-token: <created|exists>, granted, worker <set|absent>`, and
with `--rotate` a second saying a ship must follow. The token is never printed, never on a
command line and never in a file. A refused command stops it, naming the command.

Reads POPCORNPENGUINS_CLOUDFLARE_API_TOKEN and POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID (a missing
one fails naming it); every wrangler call sets CLOUDFLARE_API_TOKEN and CLOUDFLARE_ACCOUNT_ID
from them on its own command, because in this repository the unprefixed names are the legacy
account's.
"""
import argparse
import json
import os
import secrets
import shlex
import subprocess
import sys

from http_reads import Reader, urlopen_transport

API = "https://api.cloudflare.com/client/v4"
TOKEN_VAR = "POPCORNPENGUINS_CLOUDFLARE_API_TOKEN"
ACCOUNT_VAR = "POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID"
WORKER_SECRET = "ROW_STORE_TOKEN"
TOKEN_BYTES = 32


def need(environ, name):
    """The value of a required environment variable; exits naming it when unset or empty."""
    if name not in environ or not environ[name]:
        sys.exit(f"row-store-token: {name} is not set")
    return environ[name]


class Commands:
    """Runs gcloud and wrangler, standard output captured; a refusal exits naming the command
    (never its standard input, and with any value given removed from what is printed)."""

    def __init__(self, run, project, wrangler, environ):
        self.run, self.project, self.wrangler_cmd = run, project, shlex.split(wrangler)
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

    def gcloud(self, *args, input=None):
        return self._call(["gcloud", "--project", self.project, *args], "gcloud " + " ".join(args), input=input)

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

    listed = cmd.gcloud("secrets", "list", f"--filter=name:{a.secret}", "--format=value(name)")
    exists = a.secret in [line.strip().split("/")[-1] for line in listed.splitlines()]
    rotated = False
    if not exists:
        value = cmd.hide(secrets.token_urlsafe(TOKEN_BYTES))
        cmd.gcloud("secrets", "create", a.secret, "--replication-policy=automatic", "--data-file=-", input=value)
    elif a.rotate:
        value = cmd.hide(secrets.token_urlsafe(TOKEN_BYTES))
        cmd.gcloud("secrets", "versions", "add", a.secret, "--data-file=-", input=value)
        rotated = True

    number = cmd.gcloud("projects", "describe", a.project, "--format=value(projectNumber)").strip()
    if not number.isdigit():
        sys.exit(f"row-store-token: no project number read for {a.project} (got {number[:40]!r})")
    cmd.gcloud("secrets", "add-iam-policy-binding", a.secret,
               f"--member=serviceAccount:{number}-compute@developer.gserviceaccount.com",
               "--role=roles/secretmanager.secretAccessor")

    read = Reader(tries=3, waits=(2.0, 5.0), timeout_s=30.0, transport=transport)
    worker = "absent"
    if worker_exists(read, a.api, token, account, a.worker):
        latest = cmd.hide(cmd.gcloud("secrets", "versions", "access", "latest", f"--secret={a.secret}"))
        if not latest:
            sys.exit(f"row-store-token: Google's latest version of {a.secret} is empty")
        cmd.wrangler("secret", "put", WORKER_SECRET, "--name", a.worker, input=latest)
        worker = "set"

    print(f"row-store-token: {'exists' if exists else 'created'}, granted, worker {worker}")
    if rotated:
        print("row-store-token: new version added; run `make ship` now: the service reads it only at its roll")
    return 0


if __name__ == "__main__":
    sys.exit(main())

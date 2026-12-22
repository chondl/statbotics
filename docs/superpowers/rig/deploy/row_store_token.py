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

The copy token: `make copy-token [ROTATE=1]` (phase 2, interfaces 10 and 11), the same script
given `--proxy statbotics-proxy`:

  row_store_token.py --project P --secret copy-token --worker statbotics-api-worker \\
      --proxy statbotics-proxy --wrangler "…" [--rotate]

Google's half is `deploy.sh copy-secret`, which makes or rotates the secret as above and grants
it to no one. The token goes into three Workers, `wrangler secret put COPY_TOKEN` each: the API
Worker and the proxy of the primary account, and the proxy of the legacy account, whose wrangler
call keeps the unprefixed names, the legacy account's own (CLOUDFLARE_API_TOKEN and
CLOUDFLARE_ACCOUNT_ID are then required too). Each of the three must exist, read from its
account's Worker scripts list before any is changed: `secret put` on an absent Worker would make
a new one. It prints `copy-token: <created|exists|rotated>, set in statbotics-api-worker,
statbotics-proxy, legacy statbotics-proxy`; a Worker's secret takes effect at once, so no ship
need follow.

The match-day rehearsal Worker's token: `make matchday-token [ROTATE=1]`
(docs/superpowers/specs/2026-12-21-match-day-rehearsal-design.md, "The rehearsal Worker and its
address"), the same script given `--account`, the one Google account granted the secret:

  row_store_token.py --project P --secret matchday-row-store-token \\
      --worker statbotics-api-worker-matchday --account statbotics-matchday --wrangler "…" [--rotate]

It allows only the rehearsal token's own names: matchday.env's MATCHDAY_ROW_STORE_TOKEN_SECRET
and MATCHDAY_ACCOUNT, and the Worker `statbotics-api-worker-matchday`; any other name is refused
before anything runs. Without `--account`, a secret named `matchday-…` and the rehearsal Worker
are refused. So the rehearsal's token can never be put into production's Worker nor production's
token into the rehearsal's. Google's
half is `deploy.sh matchday-token-secret`: made or rotated as above, granted to the account
`--account` alone (never the compute account), the secret's policy read back naming no other
member. Then, as above, the value is put into `--worker` as ROW_STORE_TOKEN when that Worker
exists. It prints `row-store-token: <created|exists>, granted
to <account> only, worker <set|absent>`.
"""
import argparse
import json
import os
import re
import shlex
import subprocess
import sys

from http_reads import Reader, urlopen_transport
from matchday_isolation import MATCHDAY_ENV, read_env

API = "https://api.cloudflare.com/client/v4"
TOKEN_VAR = "POPCORNPENGUINS_CLOUDFLARE_API_TOKEN"
ACCOUNT_VAR = "POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID"
LEGACY_TOKEN_VAR = "CLOUDFLARE_API_TOKEN"
LEGACY_ACCOUNT_VAR = "CLOUDFLARE_ACCOUNT_ID"
WORKER_SECRET = "ROW_STORE_TOKEN"
COPY_SECRET = "COPY_TOKEN"
DEPLOY_SH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "deploy.sh")
SECRET_LINE = re.compile(r"^row-store-secret: (created|exists|rotated), granted$", re.M)
COPY_LINE = re.compile(r"^copy-secret: (created|exists|rotated)$", re.M)
# The rehearsal Worker, the ship's one rehearsal script name (matchday_worker.py).
REHEARSAL_WORKER = "statbotics-api-worker-matchday"


def rehearsal_names(matchday_env=MATCHDAY_ENV):
    """The one secret, account and Worker of the rehearsal's token: matchday.env's
    MATCHDAY_ROW_STORE_TOKEN_SECRET and MATCHDAY_ACCOUNT, and the rehearsal Worker."""
    env = read_env(matchday_env)
    return {"secret": env["MATCHDAY_ROW_STORE_TOKEN_SECRET"], "account": env["MATCHDAY_ACCOUNT"],
            "worker": REHEARSAL_WORKER}


def rehearsal_name(kind, name):
    """`name` when it is the rehearsal token's own `kind` of name; exits naming it otherwise."""
    if name != rehearsal_names()[kind]:
        sys.exit(f"row-store-token: the {kind} '{name}' is not a name of the match-day rehearsal; refused")
    return name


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

    def gcloud(self, *args, input=None):
        return self._call(["gcloud", "--project", self.project, *args], "gcloud " + " ".join(args), input=input)

    def wrangler(self, *args, input=None, legacy=False):
        """wrangler on the primary account, or with `legacy` on the legacy account, whose
        unprefixed names are its own."""
        env = dict(self.environ) if legacy else self.wrangler_env
        return self._call([*self.wrangler_cmd, *args], "wrangler " + " ".join(args), input=input, env=env)

    def hide(self, value):
        self.hidden.append(value)
        return value


def worker_names(read, api, token, account, name="row-store-token"):
    """The Worker names of an account's Worker scripts list."""
    url = f"{api.rstrip('/')}/accounts/{account}/workers/scripts"
    status, _, body = read(url, headers={"Authorization": f"Bearer {token}"})
    if status != 200:
        sys.exit(f"{name}: the Worker scripts list: Cloudflare answered {status}: "
                 f"{body[:300].decode(errors='replace')}")
    answer = json.loads(body)
    if answer.get("success") is not True:
        sys.exit(f"{name}: the Worker scripts list: {json.dumps(answer.get('errors'))}")
    return [s["id"] for s in answer["result"]]


def worker_exists(read, api, token, account, worker):
    return worker in worker_names(read, api, token, account)


def copy_token(a, cmd, read, environ):
    """`make copy-token`: the copy token made at Google and put into the three Workers."""
    said = cmd.deploy_step("copy-secret", PROJECT_ID=a.project, COPY_TOKEN_SECRET=a.secret,
                           ROTATE="1" if a.rotate else "")
    m = COPY_LINE.search(said)
    if not m:
        sys.exit(f"copy-token: deploy.sh copy-secret did not say what it did: {said[-300:]!r}")
    primary = worker_names(read, a.api, environ[TOKEN_VAR], environ[ACCOUNT_VAR], "copy-token")
    legacy = worker_names(read, a.api, environ[LEGACY_TOKEN_VAR], environ[LEGACY_ACCOUNT_VAR], "copy-token")
    targets = [(a.worker, False, a.worker), (a.proxy, False, a.proxy), (a.proxy, True, f"legacy {a.proxy}")]
    for worker, on_legacy, shown in targets:
        if worker not in (legacy if on_legacy else primary):
            account = "the legacy account's" if on_legacy else "the primary account's"
            sys.exit(f"copy-token: {account} {worker} does not exist; nothing was put into any Worker")
    latest = cmd.hide(cmd.gcloud("secrets", "versions", "access", "latest", f"--secret={a.secret}"))
    if not latest:
        sys.exit(f"copy-token: Google's latest version of {a.secret} is empty")
    for worker, on_legacy, _ in targets:
        cmd.wrangler("secret", "put", COPY_SECRET, "--name", worker, input=latest, legacy=on_legacy)
    print(f"copy-token: {m.group(1)}, set in {', '.join(shown for _, _, shown in targets)}")
    return 0


def main(argv=None, *, run=subprocess.run, transport=urlopen_transport, environ=os.environ):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--project", required=True)
    ap.add_argument("--secret", required=True, help="the secret's name in Google's secret store")
    ap.add_argument("--worker", required=True, help="the API Worker's name")
    ap.add_argument("--proxy", help="the proxy Workers' name: the copy token, put into the API Worker and both proxies")
    ap.add_argument("--wrangler", required=True, help="the command that runs the Worker's pinned wrangler")
    ap.add_argument("--api", default=API, help=argparse.SUPPRESS)  # tests point it at a fake
    ap.add_argument("--rotate", action="store_true",
                    help="add a new value (for the row store's token, make ship must follow)")
    ap.add_argument("--account", help="the one Google account granted the secret: the match-day rehearsal's token")
    a = ap.parse_args(argv)
    if a.account is not None:
        if a.proxy:
            sys.exit("row-store-token: --account and --proxy name two different tokens; give one")
        rehearsal_name("secret", a.secret)
        rehearsal_name("worker", a.worker)
        rehearsal_name("account", a.account)
    elif a.secret.startswith("matchday-") or a.worker == REHEARSAL_WORKER:
        sys.exit("row-store-token: the rehearsal's secrets and Worker are reached only with --account"
                 " (make matchday-token); refused")
    token, account = need(environ, TOKEN_VAR), need(environ, ACCOUNT_VAR)
    if a.proxy:
        need(environ, LEGACY_TOKEN_VAR)
        need(environ, LEGACY_ACCOUNT_VAR)
    cmd = Commands(run, a.project, a.wrangler, environ)
    read = Reader(tries=3, waits=(2.0, 5.0), timeout_s=30.0, transport=transport)
    if a.proxy:
        return copy_token(a, cmd, read, environ)

    if a.account is not None:
        said = cmd.deploy_step("matchday-token-secret", PROJECT_ID=a.project, MATCHDAY_TOKEN_SECRET=a.secret,
                               MATCHDAY_TOKEN_ACCOUNT=a.account, ROTATE="1" if a.rotate else "")
        m = re.search(rf"^matchday-token-secret: (created|exists|rotated), granted to {re.escape(a.account)} only$",
                      said, re.M)
        if not m:
            sys.exit(f"row-store-token: deploy.sh matchday-token-secret did not say what it did: {said[-300:]!r}")
    else:
        said = cmd.deploy_step("row-store-secret", PROJECT_ID=a.project, ROW_STORE_TOKEN_SECRET=a.secret,
                               ROTATE="1" if a.rotate else "")
        m = SECRET_LINE.search(said)
        if not m:
            sys.exit(f"row-store-token: deploy.sh row-store-secret did not say what it did: {said[-300:]!r}")
    state = m.group(1)

    worker = "absent"
    if worker_exists(read, a.api, token, account, a.worker):
        latest = cmd.hide(cmd.gcloud("secrets", "versions", "access", "latest", f"--secret={a.secret}"))
        if not latest:
            sys.exit(f"row-store-token: Google's latest version of {a.secret} is empty")
        cmd.wrangler("secret", "put", WORKER_SECRET, "--name", a.worker, input=latest)
        worker = "set"

    granted = "granted" if a.account is None else f"granted to {a.account} only"
    print(f"row-store-token: {'created' if state == 'created' else 'exists'}, {granted}, worker {worker}")
    if state == "rotated" and a.account is not None:
        print("row-store-token: new version added; the rehearsal pipeline reads it when its next run deploys it")
    elif state == "rotated":
        print("row-store-token: new version added; run `make ship` now: the service reads it only at its roll")
    return 0


if __name__ == "__main__":
    sys.exit(main())

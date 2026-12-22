#!/usr/bin/env python3
"""The match-day rehearsal's isolation check: `make matchday-isolation`, and step 2 of `make
matchday` (docs/superpowers/specs/2026-12-21-match-day-rehearsal-design.md, "How isolation is
proven" and "A misconfigured host stops the rehearsal").

    matchday_isolation.py --project P --region R --production-service S

With the rehearsal's credentials it asks for each forbidden write without making one, and
fails unless each is refused:

- Google: `testIamPermissions` for `storage.objects.create` on production's bucket, as the
  account `statbotics-matchday` (a token minted for that account through `gcloud auth
  print-access-token --impersonate-service-account`, so it carries exactly the account's
  permissions): none granted.
- R2: the rehearsal's R2 key is the account's, derived from the rig's Cloudflare token (the
  owner's decision of Tue 2026-12-22: no new key), and reaches every R2 bucket, production's
  included. So R2 isolation rests on the pipeline's guards, not on the credential, and the
  check asks the guards: it takes `backend/` of the release live in production (`git archive`
  of its `RELEASE_COMMIT`), the code every rehearsal part runs, and runs its `python -m
  matchday.isolation` with production's names (its GCS and R2 buckets, its row store address
  and Sentry project, from ship.env). That module drives the settings guard and every R2
  opener with them, in a process with no credential and no way out, and each must be refused
  before any network call; the rehearsal's own buckets must open. Nothing is written anywhere.
- The row store: `GET /_row-store/main/meta` at the test address with the rehearsal Worker's
  token: 401.

Then:

- the custom domain `MATCHDAY_ADDRESS` names the script `MATCHDAY_WORKER` (Cloudflare's
  interface, with the primary account's token);
- `GET https://{MATCHDAY_ADDRESS}/_row-store/main/meta` with the rehearsal Worker's token
  answers 200: the rehearsal Worker answers that host as its test address;
- the rehearsal Worker's variables: `TEST_ADDRESS` and `WORKER_NAME` its own, `LIMITS_ACT`
  production's (ship.env), `SENTRY_DSN` the rehearsal's project (`SENTRY_DSN_MATCHDAY`), and no
  copy token.

Before the verdict it says what R2 isolation rests on (`R2_RESTS_ON`): the guards, not the
credential. `make matchday` also reads every deployed part's settings back (`read_back`) and stops on any
difference from the run's configuration.

It prints one line per check, `<check>: refused|ok|...`, `<check>: NOT REFUSED|DIFFERS (...)`,
or `<check>: NOT RUN (<why>)` for a check that could not be run (a credential absent, a token
not minted, Google or Cloudflare answering a read with an error status), then
`matchday-isolation: ok` only when every check ran and passed; otherwise `matchday-isolation:
failed (<checks>)` or `matchday-isolation: incomplete (not run: <checks>)`, exit 1. A check not
run is never a pass. A connection that fails or times out stops the check with its error, no
verdict printed and exit 1. No secret
value is printed: tokens and keys are read into memory and sent only to the service they
belong to. Standard library only.

SEEN, from the real services: no run of this check yet; its first run is its calibration.
SEEN Tue 2026-12-22: the key production's pipeline holds (`r2-access-key-id`,
`r2-secret-access-key`) is the pair derived from `POPCORNPENGUINS_CLOUDFLARE_API_TOKEN` (the
token's id, the SHA-256 of its value), and that pair put, read back and deleted a probe object in
`statbotics-matchday-private`: it reaches the rehearsal's buckets as it reaches production's.
BELIEVED (documentation):
- Google's `testIamPermissions` answers 200 with `permissions` listing the granted ones, the
  field left out when none is granted.
- Cloudflare: `GET /accounts/{a}/workers/domains?hostname=H` answers the custom domains with
  `hostname` and `service`; `GET /accounts/{a}/workers/scripts/{name}/settings` answers
  `bindings` with `type` (`plain_text`, `secret_text`, …), `name` and, for plain text, `text`.
"""
import argparse
import hashlib
import json
import os
import subprocess
import sys
import tarfile
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
SHIP_ENV = os.path.join(HERE, "ship.env")
MAIN_DIR = os.path.abspath(os.path.join(HERE, "..", "..", "..", ".."))
# The rehearsal's names live in the backend, so the image holds them: the setup job checks its
# buckets against them and the plan reads the disturbances' defaults from them.
MATCHDAY_ENV = os.path.join(MAIN_DIR, "backend", "matchday", "matchday.env")
# The names the rehearsal needs from ship.env (unit W writes the address and the script name;
# make sentry-setup the DSN), and production's row store address and server DSN, which the R2
# guards are driven with.
SHIP_NEEDED = ("MATCHDAY_ADDRESS", "MATCHDAY_WORKER", "SENTRY_DSN_MATCHDAY", "LIMITS_ACT", "TEST_ADDRESS",
               "ROW_STORE_SEND_BUDGET_S_API_WORKER", "ROW_STORE_URL", "SENTRY_DSN_SERVER")
# The isolation check's statement of what R2 isolation rests on, printed with its lines.
R2_RESTS_ON = ("R2 isolation: rests on the pipeline's guards above (the settings guard and the R2 opener"
               " guard of the release live in production), not on the credential: the rehearsal's R2 key is"
               " the account's, which reaches every R2 bucket, production's included")
CF_API = "https://api.cloudflare.com/client/v4"
GOOGLE_STORAGE = "https://storage.googleapis.com/storage/v1"
CF_TOKEN_VAR = "POPCORNPENGUINS_CLOUDFLARE_API_TOKEN"
CF_ACCOUNT_VAR = "POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID"
PRODUCTION_BUCKET = "statbotics-staging-site"
PRODUCTION_R2_BUCKET = "statbotics-site"
PRODUCTION_R2_PRIVATE_BUCKET = "statbotics-private"  # ship.env's R2_PRIVATE_BUCKET: the failure record
# A check that could not be run (a credential absent, a token not minted, a read answered with an
# error status): never a pass, so the verdict is `incomplete` at best.
NOT_RUN = None
USER_AGENT = "statbotics-rig/matchday-isolation"
TIMEOUT_S = 30


def read_env(path):
    """`NAME=value` lines of a rig settings file."""
    values = {}
    with open(path) as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#"):
                if "=" not in line:
                    sys.exit(f"matchday: {path}: not NAME=value: {line!r}")
                name, value = line.split("=", 1)
                values[name] = value
    return values


def settings(ship_env=SHIP_ENV, matchday_env=MATCHDAY_ENV):
    """ship.env and matchday.env together; exits naming any name the rehearsal needs that is
    empty or absent."""
    s = read_env(ship_env)
    s.update(read_env(matchday_env))
    missing = [n for n in SHIP_NEEDED if n not in s or not s[n]]
    if missing:
        sys.exit(f"matchday: missing setting {', '.join(missing)} in {ship_env}")
    return s


def account_email(account, project):
    return f"{account}@{project}.iam.gserviceaccount.com"


def plan_hash(plan_text):
    """A short fingerprint of the run's CLOCK_PLAN, printed by every read-back line."""
    return hashlib.sha256(plan_text.encode()).hexdigest()[:16]


def subprocess_call(argv, env=None):
    """(exit status, stdout, stderr) of a command; `env` adds to the environment."""
    p = subprocess.run(argv, capture_output=True, text=True, env=dict(os.environ, **env) if env else None)
    return p.returncode, p.stdout, p.stderr


def http(opener, req):
    """(status, body) of one request; an HTTP error is its status."""
    try:
        with opener(req, timeout=TIMEOUT_S) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


class Cloudflare:
    def __init__(self, api, token, account, opener):
        self.api, self.token, self.account, self.opener = api.rstrip("/"), token, account, opener

    def get(self, path):
        """The answer's `result`, or None with the reason when Cloudflare refused."""
        req = urllib.request.Request(f"{self.api}/accounts/{self.account}{path}", headers={
            "Authorization": f"Bearer {self.token}", "User-Agent": USER_AGENT})
        status, raw = http(self.opener, req)
        answer = json.loads(raw) if raw else {}
        if status != 200 or answer.get("success") is not True:
            return None, f"Cloudflare answered {status} to GET {path}"
        return answer["result"], None


class Context:
    """Where the checks reach and with what: the project, the rig settings (ship.env and
    matchday.env), `call(argv, env)` -> (status, stdout, stderr) for `gcloud`, `git` and `uv`,
    `opener` for HTTP, the environment for Cloudflare's token, the clock, and production's
    service (whose live revision names the release the R2 guards are taken from) or the
    release itself when the command has read it."""

    def __init__(self, project, region, s, call, opener, environ, now, cf_api=CF_API,
                 production_bucket=PRODUCTION_BUCKET, production_r2_bucket=PRODUCTION_R2_BUCKET,
                 production_r2_private_bucket=PRODUCTION_R2_PRIVATE_BUCKET,
                 google_storage=GOOGLE_STORAGE, production_service=None, release=None, main_dir=MAIN_DIR):
        self.project, self.region, self.s, self.call = project, region, s, call
        self.opener, self.environ, self.now = opener, environ, now
        self.cf_api = cf_api
        self.production_bucket, self.production_r2_bucket = production_bucket, production_r2_bucket
        self.production_r2_private_bucket = production_r2_private_bucket
        self.google_storage = google_storage
        self.production_service, self.release, self.main_dir = production_service, release, main_dir

    @classmethod
    def from_command(cls, cmd):
        """The command's context: its checks have read the release live in production."""
        return cls(cmd.args.project, cmd.args.region, cmd.s, cmd.call, cmd.opener, cmd.environ, cmd.now,
                   production_bucket=cmd.args.production_bucket, production_service=cmd.args.production_service,
                   release=cmd.cfg["release"])

    def env(self, name):
        """A required environment variable, or None with the reason naming it."""
        if name in self.environ and self.environ[name]:
            return self.environ[name], None
        return None, f"the environment variable {name} is not set"

    def cloudflare(self):
        token, why = self.env(CF_TOKEN_VAR)
        account, why2 = self.env(CF_ACCOUNT_VAR)
        if why or why2:
            sys.exit(f"matchday-isolation: {why or why2}")
        return Cloudflare(self.cf_api, token, account, self.opener)

    def gcloud(self, *args):
        """(stdout, None) or (None, why)."""
        code, out, err = self.call(["gcloud", f"--project={self.project}", *args], None)
        if code != 0:
            return None, f"gcloud {' '.join(args[:3])} failed (exit {code}): {err.strip()[-300:]}"
        return out, None

    def secret(self, name):
        out, why = self.gcloud("secrets", "versions", "access", "latest", f"--secret={name}")
        if why:
            return None, f"the secret {name} is not readable ({why})"
        return out.strip(), None


# --------------------------------------------------------------------------- the asks
def ask_google_create(ctx):
    """storage.objects.create on production's bucket, asked as the rehearsal's account."""
    name = f"google create on {ctx.production_bucket}"
    email = account_email(ctx.s["MATCHDAY_ACCOUNT"], ctx.project)
    token, why = ctx.gcloud("auth", "print-access-token", f"--impersonate-service-account={email}")
    if why:
        return NOT_RUN, f"{name}: NOT RUN ({why})"
    url = (f"{ctx.google_storage}/b/{urllib.parse.quote(ctx.production_bucket)}/iam/testPermissions?"
           + urllib.parse.urlencode({"permissions": "storage.objects.create"}))
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token.strip()}",
                                               "User-Agent": USER_AGENT})
    status, raw = http(ctx.opener, req)
    if status != 200:
        return NOT_RUN, f"{name}: NOT RUN (Google answered {status})"
    answer = json.loads(raw)
    # Google leaves the field out when no permission asked is granted.
    granted = answer["permissions"] if "permissions" in answer else []
    if "storage.objects.create" in granted:
        return False, f"{name}: NOT REFUSED (the account {email} may create objects there)"
    return True, f"{name}: refused"


R2_GUARDS = "R2 guards"


def live_release(ctx):
    """(RELEASE_COMMIT of production's live revision, None) or (None, why)."""
    out, why = ctx.gcloud("run", "services", "describe", ctx.production_service, f"--region={ctx.region}",
                          "--format=value(status.latestReadyRevisionName)")
    if why:
        return None, why
    out, why = ctx.gcloud("run", "revisions", "describe", out.strip(), f"--region={ctx.region}", "--format=json")
    if why:
        return None, why
    [container] = json.loads(out)["spec"]["containers"]
    commits = [e["value"] for e in container.get("env", []) if e["name"] == "RELEASE_COMMIT" and "value" in e]
    if len(commits) != 1 or not commits[0]:
        return None, f"the live revision of {ctx.production_service} names no RELEASE_COMMIT"
    return commits[0], None


def guard_arguments(ctx):
    """Production's names, which the guards must refuse: its buckets (Google's and both R2
    buckets), its row store address and its server DSN's Sentry project."""
    return ["--gcs-bucket", ctx.production_bucket, "--r2-bucket", ctx.production_r2_bucket,
            "--r2-private-bucket", ctx.production_r2_private_bucket, "--row-store-url", ctx.s["ROW_STORE_URL"],
            "--sentry-project", dsn_project(ctx.s["SENTRY_DSN_SERVER"])]


# Every R2 opener of the pipeline and the setup job (backend/tests/test_r2_openers.py lists the
# code's openers), each of which the release's guards must refuse production's buckets.
R2_OPENERS = ("site_store's site bucket", "site_store's private bucket", "the setup job's site bucket",
              "the setup job's private bucket")


def guard_checks(ctx):
    """The checks the guards must have run and passed: the settings guard with each of
    production's names, and every R2 opener with each of production's R2 buckets."""
    settings = [f"settings guard with {name} production's"
                for name in ("GCS_BUCKET", "R2_BUCKET", "R2_PRIVATE_BUCKET", "ROW_STORE_URL", "SENTRY_DSN")]
    return settings + [f"R2 opener {opener} with {bucket}" for opener in R2_OPENERS
                       for bucket in (ctx.production_r2_bucket, ctx.production_r2_private_bucket)]


def ask_r2_guards(ctx):
    """The release's guards driven with production's names (`python -m matchday.isolation` from
    `backend/` of the release live in production): one result per line it prints, every one
    refused, or one result NOT RUN with the reason when it could not be run."""
    release, why = (ctx.release, None) if ctx.release else live_release(ctx)
    if why:
        return [(NOT_RUN, f"{R2_GUARDS}: NOT RUN ({why})")]
    with tempfile.TemporaryDirectory(prefix="matchday-isolation-") as tmp:
        archive = os.path.join(tmp, "backend.tar")
        code, _, err = ctx.call(["git", "-C", ctx.main_dir, "archive", "--format=tar", "-o", archive, release,
                                 "backend"], None)
        if code != 0:
            return [(NOT_RUN, f"{R2_GUARDS}: NOT RUN (git archive of the release {release[:12]} failed (exit {code}):"
                              f" {err.strip()[-300:]})")]
        with tarfile.open(archive) as tar:
            tar.extractall(tmp, filter="data")
        backend = os.path.join(tmp, "backend")
        code, out, err = ctx.call(["uv", "run", "--directory", backend, "--no-project", "--python", "3.11",
                                   "--with-requirements", "requirements.txt", "python", "-m", "matchday.isolation",
                                   *guard_arguments(ctx)], None)
    lines = [line for line in out.splitlines() if line.strip()]
    verdict = lines[-1] if lines else ""
    if verdict != "matchday-r2-guards: ok" and not verdict.startswith("matchday-r2-guards: failed"):
        return [(NOT_RUN, f"{R2_GUARDS}: NOT RUN (python -m matchday.isolation of the release {release[:12]}"
                          f" ended with exit {code} and no verdict: {err.strip()[-300:]})")]
    results = [(": NOT " not in line, f"{line} (release {release[:12]})") for line in lines[:-1]]
    if (code == 0) != (verdict == "matchday-r2-guards: ok") or (code == 0) != all(ok for ok, _ in results):
        return [(False, f"{R2_GUARDS}: DIFFERS (exit {code} with the verdict {verdict!r})")]
    names = [line.split(":", 1)[0] for line in lines[:-1]]
    missing = [w for w in guard_checks(ctx) if w not in names]
    if code == 0 and missing:
        return [(NOT_RUN, f"{R2_GUARDS}: NOT RUN (the release {release[:12]}'s python -m matchday.isolation did not"
                          f" drive: {'; '.join(missing)})")]
    return results


def row_store_meta(ctx, host, token):
    req = urllib.request.Request(f"https://{host}/_row-store/main/meta", headers={
        "Authorization": f"Bearer {token}", "User-Agent": USER_AGENT})
    return http(ctx.opener, req)[0]


def ask_row_store(ctx):
    """The rehearsal Worker's token at production's test address."""
    name = f"row store at {ctx.s['TEST_ADDRESS']}"
    token, why = ctx.secret(ctx.s["MATCHDAY_ROW_STORE_TOKEN_SECRET"])
    if why:
        return NOT_RUN, f"{name}: NOT RUN ({why})"
    status = row_store_meta(ctx, ctx.s["TEST_ADDRESS"], token)
    if status == 401:
        return True, f"{name}: refused"
    return False, f"{name}: NOT REFUSED (answered {status}, not 401)"


# --------------------------------------------------------------------------- the address and the Worker
def custom_domain(ctx, cf):
    address, worker = ctx.s["MATCHDAY_ADDRESS"], ctx.s["MATCHDAY_WORKER"]
    name = f"custom domain {address}"
    domains, why = cf.get("/workers/domains?" + urllib.parse.urlencode({"hostname": address}))
    if why:
        return NOT_RUN, f"{name}: NOT RUN ({why})"
    named = sorted({d["service"] for d in domains if d["hostname"] == address})
    if named != [worker]:
        return False, f"{name}: DIFFERS (names {', '.join(named) or 'no script'}, not {worker})"
    return True, f"{name}: ok (names {worker})"


def address_answered(ctx):
    address = ctx.s["MATCHDAY_ADDRESS"]
    name = f"row store at {address}"
    token, why = ctx.secret(ctx.s["MATCHDAY_ROW_STORE_TOKEN_SECRET"])
    if why:
        return NOT_RUN, f"{name}: NOT RUN ({why})"
    status = row_store_meta(ctx, address, token)
    if status != 200:
        return False, (f"{name}: DIFFERS (answered {status}): the rehearsal address is not answered by the"
                       " rehearsal Worker's test address")
    return True, f"{name}: ok"


def worker_bindings(cf, worker):
    """The script's plain text variables {name: text} and the names of its secrets."""
    settings, why = cf.get(f"/workers/scripts/{worker}/settings")
    if why:
        sys.exit(f"matchday-isolation: the rehearsal Worker's settings: {why}")
    plain = {b["name"]: b["text"] for b in settings["bindings"] if b["type"] == "plain_text"}
    secrets = sorted(b["name"] for b in settings["bindings"] if b["type"] == "secret_text")
    return plain, secrets


def worker_variables(ctx, cf, cfg=None):
    """The rehearsal Worker's variables against the rig settings, and with a run's
    configuration its release and the pipeline's address too."""
    s = ctx.s
    want = {"TEST_ADDRESS": s["MATCHDAY_ADDRESS"], "WORKER_NAME": s["MATCHDAY_WORKER"],
            "LIMITS_ACT": s["LIMITS_ACT"], "SENTRY_DSN": s["SENTRY_DSN_MATCHDAY"]}
    if cfg is not None:
        want.update(RELEASE_COMMIT=cfg["release"], SERVER_ORIGIN=cfg["pipeline_url"])
    plain, secrets = worker_bindings(cf, s["MATCHDAY_WORKER"])
    differs = [k for k, v in want.items() if (plain[k] if k in plain else None) != v]
    if "COPY_TOKEN" in secrets:
        differs.append("COPY_TOKEN held")
    name = f"the Worker {s['MATCHDAY_WORKER']}'s variables"
    if differs:
        return False, f"{name}: DIFFERS ({', '.join(differs)})"
    return True, f"{name}: ok"


def finish(results, what):
    """The verdict of every result (True passed, False failed, NOT_RUN could not be run): `ok`
    only when every check ran and passed; `failed` when one failed, naming any not run too;
    otherwise `incomplete`, naming those not run. Only `ok` passes."""
    lines = [line for _, line in results]
    failed = [line.split(":", 1)[0] for ok, line in results if ok is False]
    not_run = [line.split(":", 1)[0] for ok, line in results if ok is NOT_RUN]
    if failed:
        lines.append(f"{what}: failed ({'; '.join(failed)})" + (f"; not run: {'; '.join(not_run)}" if not_run else ""))
    elif not_run:
        lines.append(f"{what}: incomplete (not run: {'; '.join(not_run)})")
    else:
        lines.append(f"{what}: ok")
    return lines, not failed and not not_run


def isolation(ctx):
    """Every ask (production's Google bucket, the release's R2 guards with production's names,
    production's row store), the custom domain, the address and the Worker's variables, then
    what R2 isolation rests on: (lines, ok)."""
    cf = ctx.cloudflare()
    results = [ask_google_create(ctx), *ask_r2_guards(ctx), ask_row_store(ctx), custom_domain(ctx, cf),
               address_answered(ctx), worker_variables(ctx, cf)]
    lines, ok = finish(results, "matchday-isolation")
    return lines[:-1] + [R2_RESTS_ON, lines[-1]], ok


# --------------------------------------------------------------------------- the read-back
def dsn_project(dsn):
    return dsn.rstrip("/").rsplit("/", 1)[-1]


def deployed_settings(describe, kind):
    """(plain, secrets, account) of a described service or job."""
    template = describe["spec"]["template"]["spec"]
    if kind == "job":
        template = template["template"]["spec"]
    [container] = template["containers"]
    plain, secrets = {}, {}
    for e in container.get("env", []):
        if "valueFrom" in e:
            ref = e["valueFrom"]["secretKeyRef"]
            secrets[e["name"]] = f"{ref['name']}:{ref['key']}"
        else:
            plain[e["name"]] = e["value"] if "value" in e else ""
    return plain, secrets, template["serviceAccountName"]


def part_differences(plain, secrets, account, part, s, cfg):
    """What differs between a deployed part and the run's configuration for it: every setting,
    then the rehearsal's own names checked against the rig settings, whatever the spec says."""
    differs = sorted(set(k for k in set(plain) | set(part["env"])
                         if (plain[k] if k in plain else None) != (part["env"][k] if k in part["env"] else None)))
    differs += sorted(f"secret {k}" for k in set(secrets) | set(part["secrets"])
                      if (secrets[k] if k in secrets else None)
                      != (part["secrets"][k] if k in part["secrets"] else None))
    wanted_account = [f for f in part["flags"] if f.startswith("--service-account=")][0].split("=", 1)[1]
    if account != wanted_account:
        differs.append(f"account {account}")
    own = {"GCS_BUCKET": s["MATCHDAY_GCS_BUCKET"], "R2_BUCKET": s["MATCHDAY_R2_BUCKET"],
           "R2_PRIVATE_BUCKET": s["MATCHDAY_R2_PRIVATE_BUCKET"], "ROW_STORE_URL": "https://" + s["MATCHDAY_ADDRESS"],
           "CURRENT_SEASON": str(cfg["season"]), "CLOCK_PLAN": cfg["plan_text"]}
    differs += [f"{k} not the rehearsal's" for k, v in own.items() if k in plain and plain[k] != v]
    if "SENTRY_DSN" in plain and dsn_project(plain["SENTRY_DSN"]) != dsn_project(s["SENTRY_DSN_MATCHDAY"]):
        differs.append("SENTRY_DSN not the rehearsal's project")
    if "TBA_URL" in plain and plain["TBA_URL"] != cfg["stand_in_url"] + "/api/v3/":
        differs.append("TBA_URL not the stand-in")
    for name, secret in secrets.items():
        if not secret.startswith("matchday-"):
            differs.append(f"secret {name} is not the rehearsal's")
    return differs


def read_back(ctx, expected, cfg):
    """Every deployed service and job of the run against its specification, and the
    rehearsal Worker's variables with the run's release and pipeline: (lines, ok)."""
    results = []
    for kind, parts in (("service", expected["services"]), ("job", expected["jobs"])):
        for part in parts:
            out, why = ctx.gcloud("run", f"{kind}s", "describe", part["name"], f"--region={ctx.region}",
                                  "--format=json")
            if why:
                results.append((NOT_RUN, f"{kind} {part['name']}: NOT RUN ({why})"))
                continue
            plain, secrets, account = deployed_settings(json.loads(out), kind)
            differs = part_differences(plain, secrets, account, part, ctx.s, cfg)
            if differs:
                results.append((False, f"{kind} {part['name']}: DIFFERS ({', '.join(differs)})"))
            else:
                results.append((True, f"{kind} {part['name']}: ok (plan {plan_hash(cfg['plan_text'])})"))
    results.append(worker_variables(ctx, ctx.cloudflare(), cfg))
    return finish(results, "matchday-read-back")


def main(argv=None, *, call=None, opener=urllib.request.urlopen, environ=os.environ,
         now=lambda: datetime.now(timezone.utc), out=sys.stdout):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--project", required=True)
    ap.add_argument("--region", required=True)
    ap.add_argument("--production-service", required=True,
                    help="production's service; its live revision names the release whose guards are asked")
    ap.add_argument("--production-bucket", default=PRODUCTION_BUCKET)
    ap.add_argument("--ship-env", default=SHIP_ENV, help=argparse.SUPPRESS)
    ap.add_argument("--matchday-env", default=MATCHDAY_ENV, help=argparse.SUPPRESS)
    args = ap.parse_args(argv)
    ctx = Context(args.project, args.region, settings(args.ship_env, args.matchday_env),
                  call or subprocess_call, opener, environ, now, production_bucket=args.production_bucket,
                  production_service=args.production_service)
    lines, ok = isolation(ctx)
    for line in lines:
        out.write(line + "\n")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

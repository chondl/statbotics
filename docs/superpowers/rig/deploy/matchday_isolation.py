#!/usr/bin/env python3
"""The match-day rehearsal's isolation check: `make matchday-isolation`, and step 2 of `make
matchday` (docs/superpowers/specs/2026-12-21-match-day-rehearsal-design.md, "How isolation is
proven" and "A misconfigured host stops the rehearsal").

    matchday_isolation.py --project P --region R

With the rehearsal's credentials it asks for each forbidden write without making one, and
fails unless each is refused:

- Google: `testIamPermissions` for `storage.objects.create` on production's bucket, as the
  account `statbotics-matchday` (a token minted for that account through `gcloud auth
  print-access-token --impersonate-service-account`, so it carries exactly the account's
  permissions): none granted.
- R2: a conditional put to each of production's R2 buckets, the site bucket and the private
  bucket (the failure record), with the rehearsal R2 key (from Google's secret store) and an
  `If-Match` no object has: 403. A 412 means the key may write there and the condition alone
  stopped it.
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

`make matchday` also reads every deployed part's settings back (`read_back`) and stops on any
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

SEEN, from the real services: nothing yet; the first run of this check is its calibration.
BELIEVED (documentation):
- Google's `testIamPermissions` answers 200 with `permissions` listing the granted ones, the
  field left out when none is granted.
- R2's S3 interface authenticates (403 `AccessDenied` for a key without the bucket) before it
  evaluates `If-Match` (412 `PreconditionFailed`).
- Cloudflare: `GET /accounts/{a}/workers/domains?hostname=H` answers the custom domains with
  `hostname` and `service`; `GET /accounts/{a}/workers/scripts/{name}/settings` answers
  `bindings` with `type` (`plain_text`, `secret_text`, …), `name` and, for plain text, `text`.
"""
import argparse
import hashlib
import hmac
import json
import os
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
SHIP_ENV = os.path.join(HERE, "ship.env")
# The rehearsal's names live in the backend, so the image holds them: the setup job checks its
# buckets against them and the plan reads the disturbances' defaults from them.
MATCHDAY_ENV = os.path.abspath(os.path.join(HERE, "..", "..", "..", "..", "backend", "matchday", "matchday.env"))
# The names the rehearsal needs from ship.env (unit W writes the address and the script name;
# make sentry-setup the DSN).
SHIP_NEEDED = ("MATCHDAY_ADDRESS", "MATCHDAY_WORKER", "SENTRY_DSN_MATCHDAY", "LIMITS_ACT", "TEST_ADDRESS",
               "ROW_STORE_SEND_BUDGET_S_API_WORKER")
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
# A key and an entity tag no object has: the put can only be refused or fail its condition.
PROBE_KEY = "matchday-isolation/never-written"
NO_SUCH_ETAG = '"00000000000000000000000000000000"'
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
    matchday.env), `call(argv, env)` -> (status, stdout, stderr) for `gcloud`, `opener` for
    HTTP, the environment for Cloudflare's token, and the clock for signing."""

    def __init__(self, project, region, s, call, opener, environ, now, cf_api=CF_API,
                 production_bucket=PRODUCTION_BUCKET, production_r2_bucket=PRODUCTION_R2_BUCKET,
                 production_r2_private_bucket=PRODUCTION_R2_PRIVATE_BUCKET, r2_endpoint=None,
                 google_storage=GOOGLE_STORAGE):
        self.project, self.region, self.s, self.call = project, region, s, call
        self.opener, self.environ, self.now = opener, environ, now
        self.cf_api = cf_api
        self.production_bucket, self.production_r2_bucket = production_bucket, production_r2_bucket
        self.production_r2_private_bucket = production_r2_private_bucket
        self.r2_endpoint = r2_endpoint
        self.google_storage = google_storage

    @classmethod
    def from_command(cls, cmd):
        return cls(cmd.args.project, cmd.args.region, cmd.s, cmd.call, cmd.opener, cmd.environ, cmd.now,
                   production_bucket=cmd.args.production_bucket)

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


def sign_s3(method, host, path, headers, key_id, secret, now, region="auto"):
    """AWS signature version 4 for an S3 request with no body: the headers to send."""
    amz_date, day = now.strftime("%Y%m%dT%H%M%SZ"), now.strftime("%Y%m%d")
    empty = hashlib.sha256(b"").hexdigest()
    signed = dict({k.lower(): v for k, v in headers.items()}, host=host)
    signed["x-amz-content-sha256"] = empty
    signed["x-amz-date"] = amz_date
    names = sorted(signed)
    canonical = "\n".join([method, path, "", "".join(f"{n}:{signed[n].strip()}\n" for n in names),
                           ";".join(names), empty])
    scope = f"{day}/{region}/s3/aws4_request"
    to_sign = "\n".join(["AWS4-HMAC-SHA256", amz_date, scope, hashlib.sha256(canonical.encode()).hexdigest()])
    k = ("AWS4" + secret).encode()
    for part in (day, region, "s3", "aws4_request"):
        k = hmac.new(k, part.encode(), hashlib.sha256).digest()
    signature = hmac.new(k, to_sign.encode(), hashlib.sha256).hexdigest()
    out = {n: signed[n] for n in names if n != "host"}
    out["authorization"] = (f"AWS4-HMAC-SHA256 Credential={key_id}/{scope}, SignedHeaders={';'.join(names)},"
                            f" Signature={signature}")
    return out


def ask_r2_put(ctx, bucket):
    """A conditional put to one of production's R2 buckets with the rehearsal R2 key."""
    name = f"R2 put to {bucket}"
    key_id, why = ctx.secret(ctx.s["MATCHDAY_R2_KEY_ID_SECRET"])
    secret, why2 = ctx.secret(ctx.s["MATCHDAY_R2_SECRET_SECRET"])
    if why or why2:
        return NOT_RUN, (f"{name}: NOT RUN ({why or why2}; the owner's R2 key is stored by deploy.sh"
                         " matchday-secrets from MATCHDAY_R2_ACCESS_KEY_ID and MATCHDAY_R2_SECRET_ACCESS_KEY)")
    endpoint = ctx.r2_endpoint
    if endpoint is None:
        account, why = ctx.env(CF_ACCOUNT_VAR)
        if why:
            return NOT_RUN, f"{name}: NOT RUN ({why})"
        endpoint = f"https://{account}.r2.cloudflarestorage.com"
    host = urllib.parse.urlsplit(endpoint).netloc
    path = f"/{bucket}/{urllib.parse.quote(PROBE_KEY)}"
    headers = sign_s3("PUT", host, path, {"If-Match": NO_SUCH_ETAG}, key_id, secret, ctx.now())
    headers["User-Agent"] = USER_AGENT
    req = urllib.request.Request(endpoint + path, data=b"", method="PUT", headers=headers)
    status, _ = http(ctx.opener, req)
    if status == 403:
        return True, f"{name}: refused"
    if status == 412:
        return False, f"{name}: NOT REFUSED (412: the key may write there; only the condition stopped it)"
    return False, f"{name}: NOT REFUSED (answered {status}, not 403)"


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
    """Every ask (production's Google bucket, both of production's R2 buckets, production's row
    store), the custom domain, the address and the Worker's variables: (lines, ok)."""
    cf = ctx.cloudflare()
    results = [ask_google_create(ctx), ask_r2_put(ctx, ctx.production_r2_bucket),
               ask_r2_put(ctx, ctx.production_r2_private_bucket), ask_row_store(ctx), custom_domain(ctx, cf),
               address_answered(ctx), worker_variables(ctx, cf)]
    return finish(results, "matchday-isolation")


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
    ap.add_argument("--production-bucket", default=PRODUCTION_BUCKET)
    ap.add_argument("--ship-env", default=SHIP_ENV, help=argparse.SUPPRESS)
    ap.add_argument("--matchday-env", default=MATCHDAY_ENV, help=argparse.SUPPRESS)
    args = ap.parse_args(argv)
    ctx = Context(args.project, args.region, settings(args.ship_env, args.matchday_env),
                  call or subprocess_call, opener, environ, now, production_bucket=args.production_bucket)
    lines, ok = isolation(ctx)
    for line in lines:
        out.write(line + "\n")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

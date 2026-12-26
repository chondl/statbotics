#!/usr/bin/env python3
"""The rehearsal's watcher at Cloudflare and in Cloud Run (the watcher plan's unit 7), run by
deploy.sh's watcher steps and by matchday_command.py. Standard library only.

    matchday_watcher.py deploy --spec FILE --project P   # the starter with its container
    matchday_watcher.py data-address                     # the data address on the site bucket
    matchday_watcher.py holder --value required|none     # the rehearsal Worker's ROW_STORE_HOLDER
    matchday_watcher.py ready --bound-s S                # the grant's calendar names a ready watcher
    matchday_watcher.py address                          # the starter's address
    matchday_watcher.py remove                           # the starter and its container application

`deploy` writes the starter's configuration from watcher-starter/wrangler.toml (`starter_config`:
the `[[containers]]` entry with the pushed image's digest, the starter's settings as variables,
its workers.dev address on, so the conductor reaches it), deploys it with wrangler, then sets
every secret: the stand-in's key as TBA_AUTH_KEY, the deploy token as PURGE_TOKEN (the design's
"Credentials"), the rig's starter token as STARTER_REHEARSAL_TOKEN, and the container's R2 key
and row store token (`STARTER_SECRETS`), each value read from Google's secret store or the
environment and piped to wrangler's standard input, never printed or passed as an argument.

`holder` sets one variable of the rehearsal Worker without uploading its code: Cloudflare's
script settings, every other binding inherited (`{"type": "inherit"}`), then read back; a
binding lost or a value not taken fails it. The tick sends no holder (`none`); the watcher in
the rehearsal's containers holds the grant's write right and sends its number (`required`);
the plain process holds the right alone and sends none (`none`): `HOLDER`.

Every name acted on is the rehearsal's: `watcher_name` accepts the `statbotics-matchday…` and
`matchday-…` names and exactly the starter's and the data address the design names; the
rehearsal Worker is matchday_worker.py's `REHEARSAL_WORKER`; every bucket is matchday.env's.
"""
import argparse
import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import time
import tomllib
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import matchday_isolation as iso  # noqa: E402
import matchday_worker  # noqa: E402
import r2_api  # noqa: E402

REPO = HERE.parents[3]
STARTER_DIR = REPO / "watcher-starter"
SETTINGS_PY = REPO / "backend" / "src" / "settings.py"
WRANGLER = ["npx", "--yes", "wrangler@4"]
USER_AGENT = "statbotics-rig/1 (matchday_watcher)"
ZONE = "popcornpenguins.com"
CALENDAR_KEY = "watcher/calendar.json"
POLL_S = 10.0
# The stand-down's bound: the grant's next alarm (30 s), the watcher's cycle in progress, its
# writes, freeze and exit, or the grant's destroy of one not ended 180 s after its stop, then the
# next alarm's calendar; production's writer-switch has the same (STAND_DOWN_S).
STAND_DOWN_BOUND_S = 300.0
# A calendar older than this names a grant that does not cycle (writer_switch.CALENDAR_FRESH_S).
CALENDAR_FRESH_S = 150

# The two names outside the statbotics-matchday… rule the design gives the rehearsal's watcher
# ("Running beside production until the writer switch").
WATCHER_NAMES = ("statbotics-watcher-matchday", "data-matchday-statbotics.popcornpenguins.com")

# The rehearsal Worker's ROW_STORE_HOLDER for each pipeline of `make matchday`: the plain
# process sends no holder (the watcher's design details, "The row store"), so `required`
# would refuse every publish it opens (400 bad field: holder).
HOLDER = {"google": "none", "watcher": "none", "watcher-cloudflare": "required"}

# The plain process's WATCHER_GRANT (backend/src/watcher/config.py); in a container the grant
# sets it, with WATCHER_INSTANCE and WATCHER_DATA_URL, itself.
GRANT = {"watcher": "none"}

# The starter's own settings (watcher-starter/src/settings.ts), set as variables, and its
# secrets; the container's settings are also the starter's, listed in WATCHER_SETTING_NAMES.
STARTER_SECRETS = ("TBA_AUTH_KEY", "PURGE_TOKEN", "STARTER_REHEARSAL_TOKEN", "R2_ACCESS_KEY_ID",
                   "R2_SECRET_ACCESS_KEY", "ROW_STORE_TOKEN")
# What the starter holds that no container is given (settings.ts refuses them in the list).
STARTER_ONLY = ("PURGE_TOKEN", "STARTER_REHEARSAL_TOKEN")
# What the grant sets in a container itself at each start (settings.ts's GRANT_SET).
GRANT_SET = ("WATCHER_GRANT", "WATCHER_INSTANCE", "WATCHER_DATA_URL")


class Refused(Exception):
    pass


def watcher_name(name):
    if name == "statbotics-matchday" or name.startswith(("statbotics-matchday-", "matchday-")) \
            or name in WATCHER_NAMES:
        return name
    raise Refused(f"{name!r} is not a name of the match-day rehearsal; refused")


def parse_size(text):
    """`VCPUxMEMORY_MIBxDISK_MB` (matchday.env's MATCHDAY_WATCHER_SIZE) as (vcpu, mib, disk_mb)."""
    parts = text.split("x")
    if len(parts) != 3 or not all(p.isdigit() and int(p) > 0 for p in parts):
        raise Refused(f"size {text!r} is not VCPUxMEMORY_MIBxDISK_MB")
    return tuple(int(p) for p in parts)


def starter_instance(text):
    """The starter's WATCHER_INSTANCE_TYPE or NIGHTLY_INSTANCE_TYPE: {"vcpu", "memoryMib", "diskMb"}."""
    vcpu, mib, disk = parse_size(text)
    return json.dumps({"vcpu": vcpu, "memoryMib": mib, "diskMb": disk}, separators=(",", ":"))


def job_resources(text):
    """The plain process's Cloud Run job: the same processors and memory."""
    vcpu, mib, _ = parse_size(text)
    return [f"--cpu={vcpu}", f"--memory={mib}Mi"]


def backend_settings():
    """backend/src/settings.py (standard library only), read for the watcher's lists and its
    tunables' values, so the rig gives exactly what `--check watcher` names."""
    spec = importlib.util.spec_from_file_location("backend_settings", SETTINGS_PY)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def watcher_settings(s, cfg, pipeline):
    """A watcher's settings (plain {name: value}, secrets {name: Google secret name}): every
    setting `python3 -m src.settings --list watcher` names, the rehearsal's three, and the
    watcher's own. `cfg` holds `r2_account_id`, `watcher_release`, `season`, `plan_text`,
    `stand_in_url`."""
    b = backend_settings()
    env = {
        "PROD": "True",
        "R2_ACCOUNT_ID": cfg["r2_account_id"],
        "R2_BUCKET": s["MATCHDAY_R2_BUCKET"],
        "R2_PRIVATE_BUCKET": s["MATCHDAY_R2_PRIVATE_BUCKET"],
        "SENTRY_DSN": s["SENTRY_DSN_MATCHDAY"],
        "RELEASE_COMMIT": cfg["watcher_release"],
        "ROW_STORE_URL": "https://" + s["MATCHDAY_ADDRESS"],
        "ROW_STORE_SEND_BUDGET_S": s["ROW_STORE_SEND_BUDGET_S_API_WORKER"],
        "ROW_STORE_RECORDS": "r2",
        "CURRENT_SEASON": str(cfg["season"]),
        "CLOCK_PLAN": cfg["plan_text"],
        "TBA_URL": cfg["stand_in_url"] + "/api/v3/",
        # The rehearsal's value (matchday.env), the reference publish's too (matchday_command's
        # `pipeline_settings`); `--list watcher` names it, so the starter passes it on.
        "SEASON_WIDE_FIELDS": s["MATCHDAY_SEASON_WIDE_FIELDS"],
    }
    if pipeline == "watcher":
        # In a container the grant sets WATCHER_GRANT, WATCHER_INSTANCE and WATCHER_DATA_URL
        # itself at each start (watcher-starter/src/settings.ts, GRANT_SET); the plain process
        # takes WATCHER_GRANT alone, and its instance's name as an argument (`job_spec`).
        env["WATCHER_GRANT"] = GRANT[pipeline]
    env.update({n: b.TUNABLE_DEFAULTS[n] for n in b.WATCHER_TUNABLES})
    secrets = {"TBA_AUTH_KEY": s["MATCHDAY_TBA_KEY_SECRET"], "R2_ACCESS_KEY_ID": s["MATCHDAY_R2_KEY_ID_SECRET"],
               "R2_SECRET_ACCESS_KEY": s["MATCHDAY_R2_SECRET_SECRET"],
               "ROW_STORE_TOKEN": s["MATCHDAY_ROW_STORE_TOKEN_SECRET"]}
    lacking = sorted(set(b.WATCHER_PASSED) - set(env) - set(secrets))
    if lacking:
        raise Refused(f"the watcher's settings lack {', '.join(lacking)} (src.settings --list watcher)")
    return env, secrets


def job_spec(s, cfg, account):
    """The plain process (PIPELINE=watcher): a Cloud Run job of the rehearsal, one task that
    keeps its processor (a job is not throttled between requests), no retry."""
    env, secrets = watcher_settings(s, cfg, "watcher")
    return {"name": watcher_name(s["MATCHDAY_WATCHER_JOB"]), "env": env,
            "secrets": {k: v + ":latest" for k, v in secrets.items()},
            "flags": job_resources(s["MATCHDAY_WATCHER_SIZE"]) + [
                "--task-timeout=86400s", "--max-retries=0", f"--service-account={account}",
                "--command=python,-m,src.watcher", f"--args=--instance,{s['MATCHDAY_WATCHER_JOB']}"]}


def starter_vars(s, cfg):
    """The starter's variables: its own settings (settings.ts), the container's plain settings,
    and WATCHER_SETTING_NAMES, every container setting by name. `cfg` adds `zone_id` and
    `without_play` (the stopped stretch, JSON) to `watcher_settings`' keys."""
    env, secrets = watcher_settings(s, cfg, "watcher-cloudflare")
    out = dict(env)
    out.update({
        "DATA_ADDRESS": watcher_name(s["MATCHDAY_DATA_ADDRESS"]),
        "ZONE_ID": cfg["zone_id"],
        "WATCHER_INSTANCE_TYPE": starter_instance(s["MATCHDAY_WATCHER_SIZE"]),
        "NIGHTLY_INSTANCE_TYPE": starter_instance(s["MATCHDAY_NIGHTLY_SIZE"]),
        "WITHOUT_PLAY": cfg["without_play"],
        "WATCHER_SETTING_NAMES": ",".join(sorted(set(env) | set(secrets))),
    })
    for name in STARTER_ONLY + GRANT_SET:
        if name in out["WATCHER_SETTING_NAMES"].split(","):
            raise Refused(f"{name} is not passed from the starter's settings")
    return out


def starter_config(toml_path, image_ref, account, variables, s):
    """The configuration wrangler deploys: watcher-starter/wrangler.toml's, with the image's
    container entry, the variables and the workers.dev address. Refuses a script, a bucket or an
    image that is not the rehearsal's."""
    if "@sha256:" not in image_ref or f"/{s['MATCHDAY_STARTER']}@" not in image_ref:
        raise Refused(f"the image {image_ref!r} is not the starter's repository pinned by digest")
    with open(toml_path, "rb") as f:
        base = tomllib.load(f)
    kept = ("compatibility_date", "durable_objects", "migrations", "r2_buckets", "triggers", "observability")
    unknown = sorted(set(base) - set(kept) - {"name", "main", "workers_dev"})
    if unknown:
        raise Refused(f"{toml_path} holds {', '.join(unknown)}, which the deploy does not yet decide")
    if base["name"] != s["MATCHDAY_STARTER"]:
        raise Refused(f"{toml_path} names {base['name']!r}, not {s['MATCHDAY_STARTER']!r}")
    for bucket in base["r2_buckets"]:
        if bucket["bucket_name"] != s["MATCHDAY_R2_PRIVATE_BUCKET"]:
            raise Refused(f"{toml_path} binds the bucket {bucket['bucket_name']!r}, not the rehearsal's private one")
    out = {"name": watcher_name(base["name"]), "main": str(Path(toml_path).parent / base["main"]),
           "account_id": account, "workers_dev": True, "vars": dict(variables)}
    out.update({k: base[k] for k in kept})
    out["containers"] = [{"name": watcher_name(s["MATCHDAY_STARTER"]), "class_name": "WatcherInstance",
                          "scheduling_policy": "durable_object", "images": {"watcher": {"image": image_ref}}}]
    return out


# ----------------------------------------------------------------------------- Cloudflare
class Cloudflare:
    def __init__(self, token, account, opener=urllib.request.urlopen, api=iso.CF_API):
        self.token, self.account, self.opener, self.api = token, account, opener, api.rstrip("/")

    @classmethod
    def from_environment(cls):
        return cls(need(iso.CF_TOKEN_VAR), need(iso.CF_ACCOUNT_VAR))

    def call(self, method, path, body=None, content_type="application/json", account=True):
        """The answer's `result`; Refused naming Cloudflare's errors otherwise."""
        url = f"{self.api}/accounts/{self.account}{path}" if account else f"{self.api}{path}"
        req = urllib.request.Request(url, data=body, method=method, headers={
            "Authorization": f"Bearer {self.token}", "User-Agent": USER_AGENT})
        if body is not None:
            req.add_header("Content-Type", content_type)
        status, raw = iso.http(self.opener, req)
        answer = json.loads(raw) if raw else {}
        if not (200 <= status < 300 and answer.get("success") is True):
            raise Refused(f"Cloudflare answered {status} to {method} {path}: {json.dumps(answer.get('errors'))}")
        return answer["result"]

    def zone_id(self):
        zones = self.call("GET", f"/zones?name={ZONE}", account=False)
        if len(zones) != 1:
            raise Refused(f"no single zone {ZONE} for this token")
        return zones[0]["id"]


def need(name):
    if name not in os.environ or not os.environ[name]:
        raise Refused(f"{name} is not set")
    return os.environ[name]


def data_address(cf, s, say=print):
    """The rehearsal's data address on its site bucket, attached when absent (R2's custom
    domains: Cloudflare makes the zone's record). Its present state is read first."""
    bucket, domain = watcher_name(s["MATCHDAY_R2_BUCKET"]), watcher_name(s["MATCHDAY_DATA_ADDRESS"])
    listed = cf.call("GET", f"/r2/buckets/{bucket}/domains/custom")["domains"]
    mine = [d for d in listed if d["domain"] == domain]
    if not mine:
        body = json.dumps({"domain": domain, "zoneId": cf.zone_id(), "enabled": True, "minTLS": "1.2"}).encode()
        cf.call("POST", f"/r2/buckets/{bucket}/domains/custom", body)
        say(f"data-address: {domain} attached to {bucket}")
        mine = [d for d in cf.call("GET", f"/r2/buckets/{bucket}/domains/custom")["domains"] if d["domain"] == domain]
    if len(mine) != 1:
        raise Refused(f"{domain} is not listed on {bucket} after its attach")
    say(f"data-address: {domain} on {bucket}: enabled={mine[0].get('enabled')} status={mine[0].get('status')}")
    return mine[0]


def multipart(parts):
    """(body, content type) of a multipart form of (name, content type, bytes)."""
    boundary = uuid.uuid4().hex
    body = b""
    for name, ctype, data in parts:
        body += (f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"\r\n"
                 f"Content-Type: {ctype}\r\n\r\n").encode() + data + b"\r\n"
    return body + f"--{boundary}--\r\n".encode(), f"multipart/form-data; boundary={boundary}"


def set_holder(cf, worker, value, say=print):
    """The rehearsal Worker's ROW_STORE_HOLDER set to `value`, every other binding inherited,
    then read back: a binding gone or the value not taken is Refused."""
    if worker != matchday_worker.REHEARSAL_WORKER:
        raise Refused(f"{worker!r} is not the rehearsal Worker {matchday_worker.REHEARSAL_WORKER}")
    if value not in ("required", "none"):
        raise Refused(f"ROW_STORE_HOLDER {value!r} is neither required nor none")
    path = f"/workers/scripts/{worker}/settings"
    before = cf.call("GET", path)["bindings"]
    names = [(b["type"], b["name"]) for b in before]
    if ("plain_text", "ROW_STORE_HOLDER") not in names:
        raise Refused(f"{worker} holds no variable ROW_STORE_HOLDER (make ship deploys it)")
    current = [b["text"] for b in before if b["name"] == "ROW_STORE_HOLDER"][0]
    if current != value:
        bindings = [{"type": "plain_text", "name": b["name"], "text": value} if b["name"] == "ROW_STORE_HOLDER"
                    else {"type": "inherit", "name": b["name"]} for b in before]
        body, ctype = multipart([("settings", "application/json", json.dumps({"bindings": bindings}).encode())])
        cf.call("PATCH", path, body, ctype)
    after = cf.call("GET", path)["bindings"]
    lost = sorted(set(names) - {(b["type"], b["name"]) for b in after})
    taken = [b.get("text") for b in after if b["name"] == "ROW_STORE_HOLDER"]
    if lost or taken != [value]:
        raise Refused(f"{worker}'s settings after the change: lost {lost}, ROW_STORE_HOLDER {taken}")
    say(f"holder: {worker} ROW_STORE_HOLDER={value} (was {current}; {len(after)} bindings kept)")


def script_present(cf, s):
    """Whether the rehearsal's starter script, and so its grant, exists."""
    name = watcher_name(s["MATCHDAY_STARTER"])
    try:
        cf.call("GET", f"/workers/scripts/{name}/settings")
        return True
    except Refused as e:
        if '"code": 10007' not in str(e):
            raise
    return False


def stand_down(cf, bucket_api, s, bound_s=STAND_DOWN_BOUND_S, clock=time.monotonic, sleep=time.sleep,
               wall_ms=lambda: int(time.time() * 1000), say=print):
    """Before `remove`: deleting the starter does not stop its containers (a watcher went on
    cycling and billing 10.5 and 15 minutes after, the short measurement of Fri 2026-12-25).
    So a `stand-down` request goes on the rehearsal's request list; the grant stops its watcher
    (it finishes its writes and exits; one not ended 180 s after its stop is destroyed) and any
    nightly pass, gives no right, starts nothing, and its calendar says `stood_down` once none
    runs. Waits for a calendar written at or after the request that says so; Refused past
    `bound_s`, and the starter is then not removed. When no grant can answer (no script: a
    container application alone, or nothing; or a calendar older than CALENDAR_FRESH_S, as of
    a starter deployed without its secrets), nothing is asked or waited for."""
    last = calendar(bucket_api) if script_present(cf, s) else None
    if last is None or wall_ms() - last.get("written_ms", 0) > CALENDAR_FRESH_S * 1000:
        say("watcher-remove: no grant can answer a stand-down (no script, or no recent calendar): removed without one")
        return
    import requests_list
    from datetime import datetime, timezone

    asked_ms = wall_ms()
    asked = datetime.fromtimestamp(asked_ms / 1000, tz=timezone.utc)
    requests_list.add(bucket_api, requests_list.request("stand-down", None, "watcher-remove", asked))
    t0 = clock()
    while clock() - t0 < bound_s:
        last = calendar(bucket_api)
        if last is not None and last.get("stood_down") is True and last.get("written_ms", 0) >= asked_ms:
            say(f"watcher-remove: the starter stood down (calendar written_ms {last.get('written_ms')})")
            return
        sleep(POLL_S)
    raise Refused(f"the starter did not stand down within {bound_s:g} s (last calendar: stood_down="
                  f"{(last or {}).get('stood_down')}, watcher={json.dumps((last or {}).get('watcher'))}); it was not removed")


def remove(cf, s, say=print):
    """The starter and its container application removed (`deploy.sh watcher-remove`): the
    script with its Durable Objects, so no instance is started again, then the application,
    whose running instances stop with it. The image stays in the registry. What is absent is
    said so."""
    name = watcher_name(s["MATCHDAY_STARTER"])
    try:
        cf.call("DELETE", f"/workers/scripts/{name}?force=true")
        say(f"watcher-remove: Worker {name} deleted")
    except Refused as e:
        if '"code": 10007' not in str(e):
            raise
        say(f"watcher-remove: Worker {name} absent")
    apps = [a for a in cf.call("GET", "/containers/applications") if a.get("name") == name]
    for app in apps:
        cf.call("DELETE", f"/containers/applications/{app['id']}")
        say(f"watcher-remove: container application {name} deleted")
    if not apps:
        say(f"watcher-remove: container application {name} absent")


def starter_address(cf, s):
    sub = cf.call("GET", "/workers/subdomain")["subdomain"]
    return f"https://{watcher_name(s['MATCHDAY_STARTER'])}.{sub}.workers.dev"


# The arm at deploy (backend/tests/data/watcher_production_contract.json, `resources.starter.arm`),
# for production's starter (watcher_deploy.py) and the rehearsal's (`deploy`) alike: once the
# secrets are set, `POST /arm` at the starter's workers.dev address sets the grant's alarm at
# once, so its first cycle does not wait for the Worker's cron (seen 8.0 and 9.5 minutes after a
# deploy, Sat 2026-12-26). The bearer token is the hex SHA-256 of the prefix, the starter's name,
# a colon and the deploy token, which the starter holds as PURGE_TOKEN: no new credential, the
# token never sent, and the rehearsal's and production's starters never take each other's.
ARM_PATH = "/arm"
ARM_PREFIX = "statbotics-starter-arm:"
# A new workers.dev address may answer nothing, or 404, for a moment after the deploy that turns
# it on: asked again ARM_WAIT_S apart, within ARM_BOUND_S of wall time all told, each try's
# time-out the smaller of ARM_TRY_S and what is left (the contract's bound_s and try_s).
ARM_BOUND_S = 120.0
ARM_TRY_S = 5.0
ARM_WAIT_S = 5.0
# More tries than the bound can hold (each takes a wait): the bound ends the asking.
ARM_TRIES = 1000


def arm_token(deploy_token, starter):
    return hashlib.sha256(f"{ARM_PREFIX}{starter}:{deploy_token}".encode("utf-8")).hexdigest()


def _post(opener, req, timeout):
    """(status, body) of one request; an HTTP error is its status."""
    try:
        with opener(req, timeout=timeout) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def arm(address, deploy_token, starter, opener=urllib.request.urlopen, sleep=time.sleep, say=print,
        clock=time.monotonic):
    """The grant's alarm set at once (`POST /arm`); True when the starter set it, False when one
    was already set (a deploy over a running grant). A 401 (the token is not this starter's) is
    Refused at once; no answer or another status is asked again until ARM_BOUND_S of wall time
    has passed, time-outs included, then Refused naming the last answer."""
    req_headers = {"Authorization": f"Bearer {arm_token(deploy_token, starter)}", "User-Agent": USER_AGENT}
    deadline = clock() + ARM_BOUND_S
    last = "not asked"
    for attempt in range(ARM_TRIES):
        if attempt:
            sleep(min(ARM_WAIT_S, max(0.0, deadline - clock())))
        left = deadline - clock()
        if left <= 0:
            break
        req = urllib.request.Request(address.rstrip("/") + ARM_PATH, data=b"", method="POST", headers=req_headers)
        try:
            status, raw = _post(opener, req, min(ARM_TRY_S, left))
        except (urllib.error.URLError, OSError) as e:
            last = f"no answer ({getattr(e, 'reason', e)})"
            continue
        if status == 200:
            armed = json.loads(raw)["armed"]
            say("starter-arm: the grant's alarm set at once" if armed else "starter-arm: the grant's alarm was already set")
            return armed
        if status == 401:
            raise Refused(f"POST {ARM_PATH} at {address} answered 401: the token is not this starter's")
        last = f"answered {status}"
    raise Refused(f"POST {ARM_PATH} at {address}: {last}, after {ARM_BOUND_S:g} s")


def calendar(bucket_api):
    """The grant's `watcher/calendar.json` in the rehearsal's private bucket, or None."""
    raw = bucket_api.get(CALENDAR_KEY)
    return None if raw is None else json.loads(raw)


def wait_ready(bucket_api, bound_s, clock=time.monotonic, sleep=time.sleep, say=print):
    """The calendar's `watcher.ready`, which the grant sets once the instance's `GET /ready`
    answers 200: the watcher answers /ready through the starter. Refused past `bound_s`."""
    t0, last = clock(), None
    while clock() - t0 < bound_s:
        last = calendar(bucket_api)
        w = (last or {}).get("watcher")
        if w and w.get("ready"):
            say(f"ready: instance {w.get('instance')} release {w.get('release')} ready"
                f" (calendar written_ms {last.get('written_ms')})")
            return w
        sleep(POLL_S)
    raise Refused(f"no ready watcher in {CALENDAR_KEY} within {bound_s:g} s; last"
                  f" watcher={json.dumps((last or {}).get('watcher'))}; the starter's notes are in failures/starter.json")


# ----------------------------------------------------------------------------- the deploy
def secret_values(s, project, environ=os.environ, read=None):
    """Each starter secret's value: from Google's secret store under the rehearsal's names, the
    purge token from the environment (the deploy token)."""
    def google(name):
        out = subprocess.run(["gcloud", f"--project={project}", "secrets", "versions", "access", "latest",
                              f"--secret={watcher_name(name)}"], capture_output=True, text=True, timeout=120)
        if out.returncode != 0 or not out.stdout:
            raise Refused(f"the rehearsal's secret {name} could not be read: {out.stderr.strip()[-300:]}")
        return out.stdout
    read = read or google
    if iso.CF_TOKEN_VAR not in environ or not environ[iso.CF_TOKEN_VAR]:
        raise Refused(f"{iso.CF_TOKEN_VAR} is not set")
    return {"TBA_AUTH_KEY": read(s["MATCHDAY_TBA_KEY_SECRET"]), "PURGE_TOKEN": environ[iso.CF_TOKEN_VAR],
            "STARTER_REHEARSAL_TOKEN": read(s["MATCHDAY_STARTER_TOKEN_SECRET"]),
            "R2_ACCESS_KEY_ID": read(s["MATCHDAY_R2_KEY_ID_SECRET"]),
            "R2_SECRET_ACCESS_KEY": read(s["MATCHDAY_R2_SECRET_SECRET"]),
            "ROW_STORE_TOKEN": read(s["MATCHDAY_ROW_STORE_TOKEN_SECRET"])}


def wrangler(args, env, input_text=None):
    done = subprocess.run(WRANGLER + args, env=env, input=input_text, capture_output=True, text=True, timeout=900)
    if done.returncode != 0:
        raise Refused(f"wrangler {' '.join(args[:2])} failed (exit {done.returncode}):"
                      f" {(done.stdout + done.stderr).strip()[-1500:]}")
    return done.stdout


def deploy(spec, s, project, say=print):
    """The starter deployed from `spec` ({"image", "vars"}: matchday_command.py writes it),
    then its secrets; prints its address."""
    cf = Cloudflare.from_environment()
    config = starter_config(STARTER_DIR / "wrangler.toml", spec["image"], cf.account, spec["vars"], s)
    values = secret_values(s, project)
    env = dict(os.environ, CLOUDFLARE_API_TOKEN=cf.token, CLOUDFLARE_ACCOUNT_ID=cf.account)
    with tempfile.TemporaryDirectory(prefix="watcher-starter-") as work:
        path = Path(work) / "wrangler.json"
        path.write_text(json.dumps(config, indent=1))
        wrangler(["deploy", "--config", str(path)], env)
        say(f"watcher-deploy: {config['name']} deployed with {spec['image'].rsplit('@', 1)[1][:19]}")
        for name in STARTER_SECRETS:
            wrangler(["secret", "put", name, "--config", str(path)], env, input_text=values[name])
        say(f"watcher-deploy: secrets set: {', '.join(STARTER_SECRETS)}")
    address = starter_address(cf, s)
    say(f"watcher-deploy: address {address}")
    arm(address, cf.token, config["name"], say=say)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="command", required=True)
    d = sub.add_parser("deploy")
    d.add_argument("--spec", required=True)
    d.add_argument("--project", required=True)
    sub.add_parser("data-address")
    h = sub.add_parser("holder")
    h.add_argument("--value", required=True)
    r = sub.add_parser("ready")
    r.add_argument("--bound-s", type=float, required=True)
    sub.add_parser("address")
    sub.add_parser("remove")
    p = sub.add_parser("past-request")
    p.add_argument("--year", type=int, required=True)
    args = ap.parse_args(argv)
    s = iso.settings()
    try:
        if args.command == "deploy":
            with open(args.spec) as f:
                deploy(json.load(f), s, args.project)
        elif args.command == "data-address":
            data_address(Cloudflare.from_environment(), s)
        elif args.command == "holder":
            set_holder(Cloudflare.from_environment(), s["MATCHDAY_WORKER"], args.value)
        elif args.command == "ready":
            bucket = r2_api.from_environment(watcher_name(s["MATCHDAY_R2_PRIVATE_BUCKET"]))
            wait_ready(bucket, args.bound_s)
        elif args.command == "remove":
            cf = Cloudflare.from_environment()
            stand_down(cf, r2_api.from_environment(watcher_name(s["MATCHDAY_R2_PRIVATE_BUCKET"])), s)
            remove(cf, s)
        elif args.command == "past-request":
            # A past-season run asked of the rehearsal's grant, as `make reprocess-year` asks
            # production's under the watcher: a rehearsal shows a watcher, a nightly pass and a
            # past-season run at once by adding it a few minutes before 03:00 Pacific of a watch
            # day (DEPLOY.md §12). The stand-in answers the season from its past recordings.
            import requests_list

            bucket = r2_api.from_environment(watcher_name(s["MATCHDAY_R2_PRIVATE_BUCKET"]))
            made = requests_list.request("past-season", args.year, "matchday-past-request", datetime.now(timezone.utc))
            requests_list.add(bucket, made)
            print(f"matchday-watcher: past-request: {made['id']} for {args.year} on the rehearsal's request list")
        else:
            print(starter_address(Cloudflare.from_environment(), s))
    except Refused as e:
        sys.exit(f"matchday-watcher: {args.command}: {e}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

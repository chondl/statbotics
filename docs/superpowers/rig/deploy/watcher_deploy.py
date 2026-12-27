#!/usr/bin/env python3
"""Production's watcher at Cloudflare (the watcher-in-production design details, "Secrets and
settings of the production starter"; the plan's unit 2, interface 12; the contract
backend/tests/data/watcher_production_contract.json, `resources` and `starter_settings`).
Standard library only.

    watcher_deploy.py check-settings …   # the ship's watcher-image step, after the image is pushed:
                                         # `python3 -m src.settings --check watcher` over the
                                         # production container's settings
    watcher_deploy.py deploy …           # the ship's starter-deploy step

`deploy` reads the switch record (writer_state.py): a settled `watcher` deploys the production
starter `WATCHER_STARTER` with this release's image (the watcher-image step's reference) after
checking the container's settings; a settled `tick` checks that no production starter exists
and changes nothing; a record in progress is refused (writer-switch would have failed first).
writer_switch.py also deploys the starter at the switch's step `starter`, removes it on the way
back (`remove`, `present`), and sets the production API Worker's holder (`set_holder`).

Every name acted on is production's: the starter, its container application and image
repository `WATCHER_STARTER`, the private bucket `R2_PRIVATE_BUCKET` (both from ship.env, the one
home of them) and the data address the contract names; a rehearsal name (`statbotics-matchday…`,
`matchday-…`) or any other is refused before anything is called (`production_name`). The
rehearsal's deploy (matchday_watcher.py, deploy.sh) refuses these names in turn, so neither can
deploy the other. The one exception is `--mode rehearsal` (the switch rehearsal, `make
matchday-switch-rehearsal`), which runs this same deploy and writer_switch.py on exactly the
rehearsal's names (`rehearsal_names`, from backend/matchday/matchday.env) and refuses every
production name; its starter and containers are then given the rehearsal's own settings
(`--rehearsal-settings`), so each is a rehearsal process under the backend's guards.

The starter's own settings are never passed to a container: its CURRENT_SEASON (CURR_YEAR read
as text from backend/src/constants.py), its TBA_URL (TBA's own address, settings.TUNABLE_DEFAULTS)
and PURGE_TOKEN. Secrets are read from Google's secret store or derived from the deploy token
and piped to wrangler's standard input, never printed or passed as an argument.

SEEN Fri 2026-12-25 (testdata/cloudflare/, read-only GETs with the deploy token): a Worker's
settings GET answers 404, `success: false` and the one error code 10007 for a script that does
not exist (as its DELETE does, seen by the rehearsal's watcher-remove); the container
applications list answers 200 with `result: []` when there is none. Any other refusal ends the
step with its line (`Refused`). BELIEVED, not yet seen: deleting a container application stops
its instances, so the application list naming it no more means none runs (seen when the
rehearsal's watcher-remove deletes its application while an instance runs, before W2).
"""
import argparse
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import matchday_watcher as mw  # noqa: E402  (its Cloudflare client and multipart form)
import r2_api  # noqa: E402
import writer_state  # noqa: E402

REPO = HERE.parents[3]
SHIP_ENV = HERE / "ship.env"
CONTRACT = REPO / "backend" / "tests" / "data" / "watcher_production_contract.json"
CONSTANTS = REPO / "backend" / "src" / "constants.py"
STARTER_DIR = REPO / "watcher-starter"
TOKEN_VAR = "POPCORNPENGUINS_CLOUDFLARE_API_TOKEN"
ACCOUNT_VAR = "POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID"
# A placeholder for each secret in the settings check, which checks presence, never a value.
CHECKED_SECRET = "present-in-the-starter"
SEASON_WIDE = "SEASON_WIDE_FIELDS"
REHEARSAL_PREFIXES = ("statbotics-matchday", "matchday-")
MATCHDAY_ENV = REPO / "backend" / "matchday" / "matchday.env"
# The production mode acts on production's names only; the rehearsal mode (the switch rehearsal,
# make matchday-switch-rehearsal) on exactly the rehearsal's (`name`).
MODES = ("production", "rehearsal")
# What a rehearsal starter and its containers are given beyond production's settings
# (`--rehearsal-settings`, a JSON object): the rehearsal's season, clock plan and stand-in
# (each makes the container a rehearsal process), the stretches without play and the rehearsal's
# SEASON_WIDE_FIELDS (watcher-starter/src/settings.ts requires the first four of a rehearsal starter).
REHEARSAL_SETTINGS = ("CURRENT_SEASON", "CLOCK_PLAN", "TBA_URL", "WITHOUT_PLAY", "SEASON_WIDE_FIELDS")


# One refusal for this module and the Cloudflare client it calls (matchday_watcher.Cloudflare
# raises it for every answer that is not a success), so each caller's `except Refused` (this
# module's main, handover_check.py's, writer_switch.py's StepFailed) ends the step with its line.
Refused = mw.Refused


def ship_env(path=SHIP_ENV):
    values = {}
    for line in Path(path).read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            name, value = line.split("=", 1)
            values[name] = value
    return values


def contract():
    with open(CONTRACT) as f:
        return json.load(f)


def production_names():
    """The names production's switch may act on that have one home (ship.env, the contract): the
    starter (its script, container application and image repository), the private bucket, the
    data address, the API Worker and the row store's address. Every other production name (the
    site and Google buckets, the service, the jobs, the secrets, the Sentry DSN) is the Makefile's,
    and is held only to be no name of the rehearsal's (`name`)."""
    env = ship_env()
    return {"starter": env["WATCHER_STARTER"], "private_bucket": env["R2_PRIVATE_BUCKET"],
            "data_address": contract()["resources"]["starter"]["data_address"], "api_worker": env["API_WORKER"],
            "row_store_url": env["ROW_STORE_URL"]}


def rehearsal_names():
    """Every name the rehearsal mode allows, each exactly as backend/matchday/matchday.env (and
    for the rehearsal Worker and its Sentry DSN, ship.env) writes it: the writer switch run on
    the match-day rehearsal (`make matchday-switch-rehearsal`) acts on these and no other."""
    m, s = ship_env(MATCHDAY_ENV), ship_env()
    return {"starter": m["MATCHDAY_STARTER"], "private_bucket": m["MATCHDAY_R2_PRIVATE_BUCKET"],
            "site_bucket": m["MATCHDAY_R2_BUCKET"], "data_address": m["MATCHDAY_DATA_ADDRESS"],
            "api_worker": s["MATCHDAY_WORKER"], "google_bucket": m["MATCHDAY_GCS_BUCKET"],
            "service": m["MATCHDAY_PIPELINE_SERVICE"], "row_store_url": m["MATCHDAY_ROW_STORE_URL"],
            "sentry_dsn": s["SENTRY_DSN_MATCHDAY"], "adopt_job": m["MATCHDAY_ADOPT_JOB"],
            "return_job": m["MATCHDAY_RETURN_JOB"], "tba_secret": m["MATCHDAY_TBA_KEY_SECRET"],
            "row_store_secret": m["MATCHDAY_ROW_STORE_TOKEN_SECRET"],
            "starter_token_secret": m["MATCHDAY_STARTER_TOKEN_SECRET"], "account": m["MATCHDAY_ACCOUNT"]}


def rehearsal_like(name):
    """Whether `name` is, or looks like, one of the rehearsal's names."""
    return name.startswith(REHEARSAL_PREFIXES) or "matchday" in name or name in rehearsal_names().values()


def name(mode, kind, value):
    """`value` as the `kind` of name `mode` allows, or Refused before anything is called. In the
    rehearsal mode exactly the rehearsal's name (`rehearsal_names`), so every production name is
    refused; in the production mode no rehearsal name, and production's own where it has one home
    (`production_names`)."""
    if mode not in MODES:
        raise Refused(f"mode {mode!r} is not one of {', '.join(MODES)}")
    if mode == "rehearsal":
        want = rehearsal_names()[kind]
        if value != want:
            raise Refused(f"{value!r} is not the rehearsal's {kind} ({want}); refused in the rehearsal mode")
        return value
    if rehearsal_like(value):
        raise Refused(f"{value!r} is a name of the match-day rehearsal, not production's {kind}; refused")
    want = production_names().get(kind)
    if want is not None and value != want:
        raise Refused(f"{value!r} is not production's {kind} ({want}); refused")
    return value


def production_name(kind, value):
    return name("production", kind, value)


# The settings a Cloud Run part is given whose values are names of a mode (`env_names`).
ENV_KINDS = {"GCS_BUCKET": "google_bucket", "R2_BUCKET": "site_bucket", "R2_PRIVATE_BUCKET": "private_bucket",
             "ROW_STORE_URL": "row_store_url", "SENTRY_DSN": "sentry_dsn"}
# A process given any of these is a rehearsal process (backend/src/settings.py REHEARSAL_SETTINGS).
REHEARSAL_PROCESS = ("CLOCK_PLAN", "CURRENT_SEASON", "TBA_URL")


def env_names(mode, values, what):
    """A part's settings ({name: value}) held to `mode`: each name-valued setting by `name`, and
    in the rehearsal mode at least one rehearsal setting (the backend's guards then refuse every
    bucket, row store and Sentry project but the rehearsal's); in the production mode none."""
    for setting, kind in ENV_KINDS.items():
        if setting in values:
            name(mode, kind, values[setting])
    given = sorted(set(REHEARSAL_PROCESS) & set(values))
    if mode == "rehearsal" and not given:
        raise Refused(f"{what} carries none of {', '.join(REHEARSAL_PROCESS)}: it would not be a rehearsal process")
    if mode == "production" and given:
        raise Refused(f"{what} carries {', '.join(given)}, which would make a production part a rehearsal process")


def secret_names(mode, names, what):
    """Google secret names held to `mode`: the rehearsal's parts read only secrets named
    `matchday-*`; production's none of them."""
    for secret in names:
        if mode == "rehearsal" and not secret.startswith("matchday-"):
            raise Refused(f"{what} names the secret {secret!r}, not one of the rehearsal's (matchday-*)")
        if mode == "production" and secret.startswith("matchday-"):
            raise Refused(f"{what} names the rehearsal's secret {secret!r}")


def code_season():
    """CURR_YEAR as constants.py writes it (as settings._code_season reads it)."""
    m = re.search(r"^CURR_YEAR = ([0-9]{4})$", CONSTANTS.read_text(), re.M)
    if not m:
        raise Refused(f"no CURR_YEAR line in {CONSTANTS}")
    return m.group(1)


class Config:
    """What the deploy needs, from the ship's arguments (`add_arguments`)."""

    def __init__(self, **kw):
        self.__dict__.update(kw)

    @classmethod
    def from_args(cls, a):
        missing = [n for n in ("starter", "private_bucket", "site_bucket", "data_address", "watcher_size",
                               "nightly_size", "sentry_dsn", "row_store_url", "send_budget", "release", "backend_dir")
                   if getattr(a, n, None) in (None, "")]
        if missing:
            raise Refused(f"missing arguments: {', '.join('--' + m.replace('_', '-') for m in missing)}")
        mode = getattr(a, "mode", None) or "production"
        if mode not in MODES:
            raise Refused(f"mode {mode!r} is not one of {', '.join(MODES)}")
        rehearsal_file = getattr(a, "rehearsal_settings", None)
        token_secret = getattr(a, "starter_token_secret", None)
        if mode == "production" and (rehearsal_file or token_secret):
            raise Refused("--rehearsal-settings and --starter-token-secret are the rehearsal mode's; refused in"
                          " the production mode")
        rehearsal = None
        if mode == "rehearsal":
            if not rehearsal_file or not token_secret:
                raise Refused("the rehearsal mode needs --rehearsal-settings and --starter-token-secret")
            rehearsal = json.loads(Path(rehearsal_file).read_text())
            if sorted(rehearsal) != sorted(REHEARSAL_SETTINGS):
                raise Refused(f"{rehearsal_file} holds {sorted(rehearsal)}, not {sorted(REHEARSAL_SETTINGS)}")
            name(mode, "starter_token_secret", token_secret)
        for kind in ("site_bucket", "sentry_dsn", "row_store_url", "tba_secret", "row_store_secret"):
            name(mode, kind, getattr(a, kind))
        return cls(mode=mode, starter=name(mode, "starter", a.starter),
                   private_bucket=name(mode, "private_bucket", a.private_bucket),
                   data_address=name(mode, "data_address", a.data_address),
                   site_bucket=a.site_bucket, watcher_size=a.watcher_size, nightly_size=a.nightly_size,
                   sentry_dsn=a.sentry_dsn, row_store_url=a.row_store_url, send_budget=a.send_budget,
                   release=a.release, image_file=a.image_file, project=a.project, backend_dir=a.backend_dir,
                   wrangler=shlex.split(a.wrangler or "npx --yes wrangler@4"), api=a.api, workers_dev=a.workers_dev,
                   tba_secret=a.tba_secret, row_store_secret=a.row_store_secret, rehearsal=rehearsal,
                   starter_token_secret=token_secret)


def listed(cfg):
    """This release's `python3 -m src.settings --list watcher`: what the grant passes a container."""
    done = subprocess.run([sys.executable, "-m", "src.settings", "--list", "watcher"], cwd=cfg.backend_dir,
                          capture_output=True, text=True, timeout=120)
    if done.returncode != 0:
        raise Refused(f"src.settings --list watcher failed: {done.stderr.strip()[-400:]}")
    return done.stdout.split()


def container_settings(cfg, account, names):
    """(plain, secrets): the production container's settings, every name `names` (the release's
    `--list watcher`) holds, with production's values (the contract's `starter_settings.container`).
    `secrets` names each secret and where it comes from."""
    never = set(contract()["starter_settings"]["never_passed"])
    given = sorted(never & set(names))
    if given:
        raise Refused(f"src.settings --list watcher names {', '.join(given)}, which would make the production "
                      "container a rehearsal process (or pass it the starter's own); refused")
    b = mw.backend_settings()
    plain = {"PROD": "True", "R2_ACCOUNT_ID": account, "R2_BUCKET": cfg.site_bucket,
             "R2_PRIVATE_BUCKET": cfg.private_bucket, "SENTRY_DSN": cfg.sentry_dsn, "RELEASE_COMMIT": cfg.release,
             "ROW_STORE_URL": cfg.row_store_url, "ROW_STORE_SEND_BUDGET_S": cfg.send_budget,
             "ROW_STORE_RECORDS": "r2"}
    plain.update({n: b.TUNABLE_DEFAULTS[n] for n in b.WATCHER_TUNABLES})
    secrets = {"TBA_AUTH_KEY": ("google", cfg.tba_secret), "ROW_STORE_TOKEN": ("google", cfg.row_store_secret),
               "R2_ACCESS_KEY_ID": ("derived", "id"), "R2_SECRET_ACCESS_KEY": ("derived", "secret")}
    plain = {n: v for n, v in plain.items() if n in names}
    secrets = {n: v for n, v in secrets.items() if n in names}
    # The season-wide setting is never given to a production part: unset is production's value,
    # the release's default, for the tick and the watcher alike. A release before season-file
    # ship 3 lists it and writes the old fields embedded, as the tick does; ship 3 removes it.
    lacking = sorted(set(names) - set(plain) - set(secrets) - {SEASON_WIDE})
    if lacking:
        raise Refused(f"no production value for {', '.join(lacking)} (src.settings --list watcher)")
    if cfg.mode == "rehearsal":
        # A rehearsal container is a rehearsal process: its season, clock plan and stand-in, so
        # the backend's guards (settings.rehearsal_problems, the R2 guard) refuse every name but
        # the rehearsal's; and the rehearsal's SEASON_WIDE_FIELDS, as its tick writes.
        plain.update({n: cfg.rehearsal[n] for n in REHEARSAL_PROCESS})
        if SEASON_WIDE in names:
            plain[SEASON_WIDE] = cfg.rehearsal[SEASON_WIDE]
    env_names(cfg.mode, plain, "the container's settings")
    return plain, secrets


def check_settings(cfg, account, names, say=print):
    """`python3 -m src.settings --check watcher` in this release's backend over the production
    container's settings, each secret present by a placeholder; any line it prints fails it."""
    plain, secrets = container_settings(cfg, account, names)
    env = {"PATH": os.environ["PATH"], **plain, **{n: CHECKED_SECRET for n in secrets}}
    done = subprocess.run([sys.executable, "-m", "src.settings", "--check", "watcher"], cwd=cfg.backend_dir, env=env,
                          capture_output=True, text=True, timeout=120)
    if done.returncode != 0:
        raise Refused("src.settings --check watcher refused the production container's settings: "
                      + "; ".join((done.stdout + done.stderr).strip().splitlines()[-6:]))
    say(f"watcher-settings: the production container's {len(names)} settings pass src.settings --check watcher")
    return plain, secrets


def instance_type(text):
    return mw.starter_instance(text)


def starter_vars(cfg, account, zone_id, plain, secrets):
    """The starter's variables (the contract's `starter_settings.vars`) and the container's
    plain settings."""
    b = mw.backend_settings()
    out = dict(plain)
    if cfg.mode == "rehearsal":
        # A rehearsal starter (watcher-starter/src/settings.ts): the rehearsal's season, stand-in
        # and clock plan (in `plain`, passed to its containers too) and its stretches without play.
        own = {"CURRENT_SEASON": cfg.rehearsal["CURRENT_SEASON"], "TBA_URL": cfg.rehearsal["TBA_URL"],
               "WITHOUT_PLAY": cfg.rehearsal["WITHOUT_PLAY"]}
    else:
        own = {"CURRENT_SEASON": code_season(), "TBA_URL": b.TUNABLE_DEFAULTS["TBA_URL"]}
    out.update(own)
    out.update({"RELEASE_COMMIT": cfg.release, "DATA_ADDRESS": cfg.data_address, "ZONE_ID": zone_id,
                "WATCHER_INSTANCE_TYPE": instance_type(cfg.watcher_size),
                "NIGHTLY_INSTANCE_TYPE": instance_type(cfg.nightly_size),
                "WATCHER_SETTING_NAMES": ",".join(sorted(set(plain) | set(secrets)))})
    return out


def starter_config(cfg, image_ref, account, variables):
    """The configuration wrangler deploys: watcher-starter/wrangler.toml's bindings under
    production's names, the image by its digest, the variables. Refuses an image that is not the
    starter's repository pinned by digest."""
    if "@sha256:" not in image_ref or f"/{cfg.starter}@" not in image_ref:
        raise Refused(f"the image {image_ref!r} is not {cfg.starter}'s repository pinned by digest")
    with open(STARTER_DIR / "wrangler.toml", "rb") as f:
        base = tomllib.load(f)
    kept = ("compatibility_date", "durable_objects", "migrations", "triggers", "observability")
    unknown = sorted(set(base) - set(kept) - {"name", "main", "workers_dev", "r2_buckets"})
    if unknown:
        raise Refused(f"watcher-starter/wrangler.toml holds {', '.join(unknown)}, which the deploy does not yet decide")
    buckets = [dict(b, bucket_name=cfg.private_bucket) for b in base["r2_buckets"]]
    if [b["binding"] for b in buckets] != ["PRIVATE"]:
        raise Refused("watcher-starter/wrangler.toml must bind one bucket, PRIVATE")
    # The workers.dev address on: the deploy's arm reaches the starter there (`arm_starter`); the
    # starter answers it nothing but the arm, with its bearer token, and 404.
    out = {"name": cfg.starter, "main": str(STARTER_DIR / base["main"]), "account_id": account, "workers_dev": True,
           "vars": dict(variables), "r2_buckets": buckets}
    out.update({k: base[k] for k in kept})
    out["containers"] = [{"name": cfg.starter, "class_name": "WatcherInstance", "scheduling_policy": "durable_object",
                          "images": {"watcher": {"image": image_ref}}}]
    return out


def cloudflare(api=None):
    return mw.Cloudflare(need(TOKEN_VAR), need(ACCOUNT_VAR), api=api or mw.iso.CF_API)


def need(name):
    if name not in os.environ or not os.environ[name]:
        raise Refused(f"{name} is not set")
    return os.environ[name]


def _absent(e):
    """Whether a refusal is Cloudflare's answer for a script that does not exist: 404 with the one
    error code 10007 (seen for a settings GET Fri 2026-12-25, testdata/cloudflare/
    workers-settings-absent-*.json; for a DELETE by the rehearsal's watcher-remove)."""
    m = re.fullmatch(r"Cloudflare answered 404 to [A-Z]+ \S+: (.*)", str(e), re.S)
    if m is None:
        return False
    errors = json.loads(m.group(1)) or []
    return [x.get("code") for x in errors] == [10007]


def script_present(cf, starter, mode="production"):
    """Whether the mode's starter's script, and so its grant, exists."""
    starter = name(mode, "starter", starter)
    try:
        cf.call("GET", f"/workers/scripts/{starter}/settings")
        return True
    except mw.Refused as e:
        if not _absent(e):
            raise
    return False


def present(cf, starter, mode="production"):
    """Whether the mode's starter's script or its container application exists."""
    if script_present(cf, starter, mode):
        return True
    starter = name(mode, "starter", starter)
    return any(a.get("name") == starter for a in cf.call("GET", "/containers/applications"))


def remove(cf, starter, say=print, mode="production"):
    """The mode's starter's script (its Durable Objects with it) and its container application
    deleted; what is absent is said so."""
    starter = name(mode, "starter", starter)
    try:
        cf.call("DELETE", f"/workers/scripts/{starter}?force=true")
        say(f"starter-remove: Worker {starter} deleted")
    except mw.Refused as e:
        if not _absent(e):
            raise
        say(f"starter-remove: Worker {starter} absent")
    apps = [a for a in cf.call("GET", "/containers/applications") if a.get("name") == starter]
    for app in apps:
        cf.call("DELETE", f"/containers/applications/{app['id']}")
        say(f"starter-remove: container application {starter} deleted")


def set_holder(cf, worker, value, say=print, mode="production"):
    """The mode's API Worker's ROW_STORE_HOLDER set to `value` (production's API Worker, or the
    rehearsal Worker), every other binding inherited, then read back (as the rehearsal's holder
    step does for its Worker)."""
    worker = name(mode, "api_worker", worker)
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
        body, ctype = mw.multipart([("settings", "application/json", json.dumps({"bindings": bindings}).encode())])
        cf.call("PATCH", path, body, ctype)
    after = cf.call("GET", path)["bindings"]
    lost = sorted(set(names) - {(b["type"], b["name"]) for b in after})
    taken = [b.get("text") for b in after if b["name"] == "ROW_STORE_HOLDER"]
    if lost or taken != [value]:
        raise Refused(f"{worker}'s settings after the change: lost {lost}, ROW_STORE_HOLDER {taken}")
    say(f"holder: {worker} ROW_STORE_HOLDER={value} (was {current}; {len(after)} bindings kept)")


def secret_values(cfg, secrets, read_google=None):
    """Each secret's value (never printed): from Google's secret store, or derived from the deploy
    token (r2_api.py --derived-key); PURGE_TOKEN, the starter's own, is the deploy token."""
    def google(name):
        out = subprocess.run(["gcloud", f"--project={cfg.project}", "secrets", "versions", "access", "latest",
                              f"--secret={name}"], capture_output=True, text=True, timeout=120)
        if out.returncode != 0 or not out.stdout:
            raise Refused(f"the secret {name} could not be read from Google's secret store")
        return out.stdout
    read_google = read_google or google
    key = r2_api.R2Api(None, need(TOKEN_VAR), need(ACCOUNT_VAR), api=cfg.api)
    values = {}
    for setting, (where, what) in secrets.items():
        values[setting] = read_google(what) if where == "google" else key.derived_key(what)
    values["PURGE_TOKEN"] = need(TOKEN_VAR)
    if cfg.mode == "rehearsal":
        # The rehearsal starter's own bearer token for its rehearsal controls (settings.ts).
        values["STARTER_REHEARSAL_TOKEN"] = read_google(cfg.starter_token_secret)
    return values


def wrangler(cfg, args, input_text=None):
    env = dict(os.environ, CLOUDFLARE_API_TOKEN=need(TOKEN_VAR), CLOUDFLARE_ACCOUNT_ID=need(ACCOUNT_VAR))
    done = subprocess.run(cfg.wrangler + args, env=env, input=input_text, capture_output=True, text=True, timeout=900)
    if done.returncode != 0:
        raise Refused(f"wrangler {' '.join(args[:2])} failed (exit {done.returncode}):"
                      f" {(done.stdout + done.stderr).strip()[-1500:]}")
    return done.stdout


def image_ref(cfg):
    if not cfg.image_file or not os.path.isfile(cfg.image_file):
        raise Refused(f"no image reference at {cfg.image_file} (the watcher-image step writes it)")
    ref = Path(cfg.image_file).read_text().strip()
    if not ref:
        raise Refused(f"{cfg.image_file} is empty")
    return ref


def deploy_starter(cfg, say=print, grant_age=None):
    """The production starter deployed with this release's image, its container settings checked
    first, then every secret set, then armed (`arm_starter`; `grant_age`, under a settled watcher,
    gives the grant's calendar age)."""
    account = need(ACCOUNT_VAR)
    cf = cloudflare(cfg.api)
    ref = image_ref(cfg)
    names = listed(cfg)
    plain, secrets = check_settings(cfg, account, names, say)
    variables = starter_vars(cfg, account, cf.zone_id(), plain, secrets)
    config = starter_config(cfg, ref, account, variables)
    values = secret_values(cfg, secrets)
    with tempfile.TemporaryDirectory(prefix="watcher-starter-") as work:
        path = Path(work) / "wrangler.json"
        path.write_text(json.dumps(config, indent=1))
        wrangler(cfg, ["deploy", "--config", str(path)])
        say(f"starter-deploy: {cfg.starter} deployed with release {cfg.release[:12]} ({ref.rsplit('@', 1)[1][:19]})")
        for name in sorted(values):
            wrangler(cfg, ["secret", "put", name, "--config", str(path)], input_text=values[name])
        say(f"starter-deploy: secrets set: {', '.join(sorted(values))}")
    arm_starter(cf, cfg, say, grant_age)


def calendar_age_s(api, now_ms=None):
    """Seconds since the grant last wrote its calendar (`watcher/calendar.json`'s `written_ms`),
    or None when there is none."""
    import time

    raw = api.get(writer_state.CALENDAR_KEY)
    if raw is None:
        return None
    now_ms = time.time() * 1000 if now_ms is None else now_ms
    return (now_ms - json.loads(raw)["written_ms"]) / 1000


def arm_starter(cf, cfg, say=print, calendar_age_s=None):
    """The grant's alarm set at once after the deploy (`matchday_watcher.arm`, the contract's
    `resources.starter.arm`), at the starter's workers.dev address (`--workers-dev`, the account's
    subdomain read from Cloudflare), so the first alarm does not wait for the cron. A starter
    that does not answer within the bound fails the step, unless `calendar_age_s` (a deploy under
    a settled watcher) shows the grant cycling, its calendar written within CALENDAR_FRESH_S: the
    arm would change nothing there, and its next alarm takes the deploy (the review of pull
    request 207, L2)."""
    starter = name(cfg.mode, "starter", cfg.starter)
    sub = cf.call("GET", "/workers/subdomain")["subdomain"]
    try:
        mw.arm(cfg.workers_dev.format(starter=starter, subdomain=sub), need(TOKEN_VAR), starter, say=say)
    except mw.Refused as e:
        age = None if calendar_age_s is None else calendar_age_s()
        if age is None or age > writer_state.CALENDAR_FRESH_S:
            raise
        say(f"starter-arm: not answered ({e}); the grant cycles (its calendar written {age:.0f} s ago), so its"
            " next alarm takes the deploy")


def deploy(cfg, api, say=print):
    """The ship's starter-deploy step, by the switch record (the module's text)."""
    record = writer_state.read(api)[0]
    if (record["writer"], record["step"]) == ("tick", "settled"):
        whose = "production" if cfg.mode == "production" else "rehearsal"
        if present(cloudflare(cfg.api), cfg.starter, cfg.mode):
            raise Refused(f"a {whose} starter {cfg.starter} exists while the record is a settled tick")
        say(f"starter-deploy: no {whose} starter (the switch record is a settled tick)")
        return
    if (record["writer"], record["step"]) != ("watcher", "settled"):
        raise Refused(f"the switch record is {record['writer']} {record['step']}")
    deploy_starter(cfg, say, grant_age=lambda: calendar_age_s(api))


def add_arguments(ap, common=True):
    """The deploy's arguments, shared with writer_switch.py, which deploys the starter at the
    switch's step `starter` and has `--release`, `--project`, `--backend-dir` and `--api` of its
    own (`common=False`)."""
    ap.add_argument("--starter")
    ap.add_argument("--private-bucket")
    ap.add_argument("--site-bucket")
    ap.add_argument("--data-address")
    ap.add_argument("--watcher-size")
    ap.add_argument("--nightly-size")
    ap.add_argument("--sentry-dsn")
    ap.add_argument("--row-store-url")
    ap.add_argument("--send-budget")
    ap.add_argument("--image-file")
    ap.add_argument("--wrangler")
    # The starter's workers.dev address, where the deploy's arm is asked (`arm_starter`); tests
    # point it at a local fake.
    ap.add_argument("--workers-dev", default="https://{starter}.{subdomain}.workers.dev", help=argparse.SUPPRESS)
    ap.add_argument("--tba-secret", default="tba-auth-key")
    ap.add_argument("--row-store-secret", default="row-store-token")
    # The names the deploy (and writer_switch.py) may act on: production's, or exactly the
    # match-day rehearsal's (`name`); the rehearsal mode adds its starter's own settings.
    ap.add_argument("--mode", choices=MODES, default="production")
    ap.add_argument("--rehearsal-settings", help="the rehearsal mode's starter settings, a JSON file (REHEARSAL_SETTINGS)")
    ap.add_argument("--starter-token-secret", help="the rehearsal mode's starter token in Google's secret store")
    if common:
        ap.add_argument("--release")
        ap.add_argument("--project")
        ap.add_argument("--backend-dir")
        ap.add_argument("--api", default=mw.iso.CF_API, help=argparse.SUPPRESS)  # tests point it at a local fake


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("command", choices=("check-settings", "deploy"))
    ap.add_argument("--bucket", help="the private bucket, where the switch record is")
    # R2's S3 interface, where the switch record is read (r2_api.get_tagged); tests point it at
    # a local fake.
    ap.add_argument("--s3", help=argparse.SUPPRESS)
    add_arguments(ap)
    a = ap.parse_args(argv)
    try:
        cfg = Config.from_args(a)
        if a.command == "check-settings":
            check_settings(cfg, need(ACCOUNT_VAR), listed(cfg))
        else:
            if not a.bucket:
                ap.error("deploy needs --bucket")
            deploy(cfg, r2_api.from_environment(a.bucket, a.api, a.s3))
    except Refused as e:
        sys.exit(f"watcher-deploy: {a.command}: refused: {e}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

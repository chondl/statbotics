#!/usr/bin/env python3
"""The match-day rehearsal on the real infrastructure: `make matchday DAY=<day> [PIPELINE=google]`
(docs/superpowers/specs/2026-12-21-match-day-rehearsal-design.md, "The command").

    matchday_command.py --day DAY --pipeline google --project P --region R --production-service S

Its steps, in order; the first that fails stops the command with
`matchday: stopped at <step>: <why>` and exit 1, and nothing after it runs:

1. `checks`: the recording and the traffic file exist in the inputs bucket; the rehearsal's
   secrets exist (the R2 pair `deploy.sh matchday-secrets` derives from the rig's Cloudflare
   token among them); the release live in production holds `backend/matchday`, the four
   production changes and the isolation guards;
   `make matchday-local` held the whole day's volume figures for that release; the rehearsal
   Worker is at that release.
2. `isolation`: matchday_isolation.py's asks (each forbidden write refused, the release's R2
   guards refusing production's names), the custom domain check and the rehearsal Worker's
   variables.
3. `plan`: the day's window, the clock plan and the disturbances computed from the recording
   (backend `matchday.plan`), held: its `start_wall` a day ahead, so the rehearsal clock stays
   at the window's start until the step `start`.
4. `deploy`: the stand-in, its health read, then the rehearsal pipeline with both its
   addresses (`BACKEND_URL` in Cloud Run's project-number form, the same the rehearsal
   Worker's `SERVER_ORIGIN` holds, checked among the service's addresses), each from
   production's live image digest with production's flags and the live revision's settings
   but the design's table (`deploy.sh matchday-services`), then the jobs (`deploy.sh
   matchday-jobs`). These are the one deployment outside `make ship`; they create and change
   only the rehearsal's own services and jobs (DEPLOY.md, "The match-day rehearsal").
5. `read-back`: every deployed part's settings read back and compared with the run's
   configuration, and the rehearsal Worker's `SERVER_ORIGIN` with the pipeline's address.
6. `starting data`: the setup job (empty and past seasons), the conductor's morning (a tick a
   minute until the full cycle is done), the row store fill, whose check must be equal.
7. `start`: `start_wall` 30 minutes ahead, the run named by it, the three parts deployed again
   with that plan (settings only) and read back.
8. `day`: the conductor's job until the plan ends; refused if the start has passed.
9. `comparison`: the row store fill's check over every season (`python -m matchday.compare`, as
   the fill job), its lines written to `runs/{run}/comparison.txt`; a table not equal does not
   stop the command, the report fails rule 4 on it.
10. `report`: `python -m matchday.report` for the run; its exit status is the command's.

Once `deploy` has run, the stand-in is scaled to zero on every exit (`deploy.sh
matchday-scale-down`); the pipeline has no minimum and scales to zero by itself.

Every call to Google from this script goes through `gcloud --project`, and every backend module
it runs here (`Command.backend`: the plan, the report) is given `--project`; no secret value
passes through this script (the services read theirs from Google's secret store by reference).
Standard library only.
"""
import argparse
import json
import os
import sys
import tempfile
import urllib.request
from datetime import datetime, timedelta, timezone

import matchday_isolation as iso

HERE = os.path.dirname(os.path.abspath(__file__))
MAIN_DIR = os.path.abspath(os.path.join(HERE, "..", "..", "..", ".."))
DEPLOY_SH = os.path.join(HERE, "deploy.sh")
# Where `make matchday-local` keeps its folders and its records (backend matchday.contained).
LOCAL_ROOT = os.path.join(os.path.expanduser("~"), ".cache", "statbotics-matchday")

# The plan is held (its start a day ahead) while the parts are deployed and the starting data is
# made; the step `start` then sets the start this far ahead. In it come two service deploys
# (each a revision that must start and pass Cloud Run's health check, a few minutes at worst for
# the stand-in, which opens the whole recording before it listens), three job deploys and the
# read-back of every part: about 10 minutes when each takes its slow case, so 30 minutes leaves
# it three times over. Not measured yet: the first run's `start` line gives the real time.
HELD_FOR = timedelta(hours=24)
START_AHEAD = timedelta(minutes=30)
PIPELINES = ("google",)

# The settings the design's table gives the rehearsal pipeline in place of production's
# (design, "One image, settings only"). Every other setting of the live revision is copied.
PLAIN_REPLACED = ("GCS_BUCKET", "R2_BUCKET", "R2_PRIVATE_BUCKET", "TBA_URL", "ROW_STORE_URL", "BACKEND_URL",
                  "SENTRY_DSN", "CURRENT_SEASON", "CLOCK_PLAN", "ROW_STORE_SEND_BUDGET_S", "ROW_STORE_RECORDS")
SECRET_REPLACED = ("TBA_AUTH_KEY", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY", "ROW_STORE_TOKEN")

# The service flags read from the live revision (design: production's start command and flags).
FLAG_ANNOTATIONS = {
    "autoscaling.knative.dev/minScale": "--min-instances",
    "autoscaling.knative.dev/maxScale": "--max-instances",
}
# Cloud Run's meaning of an absent annotation (its documented defaults), so the rehearsal
# service is set to what production runs, not left at what an earlier run set.
ABSENT_MEANS = {"autoscaling.knative.dev/minScale": "0", "run.googleapis.com/cpu-throttling": "true",
                "run.googleapis.com/startup-cpu-boost": "false"}

# The stand-in: one instance, so its list of unrecorded paths is one list (design, "The stand-in").
STAND_IN_FLAGS = ["--cpu=1", "--memory=2Gi", "--min-instances=1", "--max-instances=1", "--concurrency=80",
                  "--timeout=300", "--allow-unauthenticated"]
CONDUCTOR_RESOURCES = ["--cpu=2", "--memory=2Gi"]
CONDUCTOR_TASK_TIMEOUT_S = 12 * 3600
SETUP_RESOURCES = ["--cpu=2", "--memory=4Gi"]
SETUP_TASK_TIMEOUT_S = 3600
FILL_TASK_TIMEOUT_S = 7200

# Read once the stand-in is deployed: Cloud Run sends it traffic only once it listens, and it
# opens its recording before it listens, so a deployed stand-in answers 200.
STAND_IN_HEALTH = "/_stand-in/health"


class Stop(Exception):
    """A step cannot go on; its text says why."""


account_email = iso.account_email
plan_hash = iso.plan_hash


def run_name(day, start_wall):
    """`{day}-{wall start}`, e.g. `2026-03-21-20270105T1600Z`."""
    return f"{day}-{start_wall.strftime('%Y%m%dT%H%MZ')}"


# ------------------------------------------------------------------------- the live revision
def revision_container(revision):
    [container] = revision["spec"]["containers"]
    return container


def revision_settings(revision):
    """The live revision's settings: (plain {name: value}, secrets {name: "secret:version"})."""
    plain, secrets = {}, {}
    for e in revision_container(revision).get("env", []):
        if "valueFrom" in e:
            ref = e["valueFrom"]["secretKeyRef"]
            secrets[e["name"]] = f"{ref['name']}:{ref['key']}"
        else:
            plain[e["name"]] = e["value"] if "value" in e else ""
    return plain, secrets


def revision_flags(revision):
    """Production's service flags, read from its live revision: processors, memory, time-out,
    requests per instance, instances, processor allocation and start-up boost."""
    c = revision_container(revision)
    annotations = revision["metadata"].get("annotations", {})

    def annotation(name):
        if name in annotations:
            return annotations[name]
        if name in ABSENT_MEANS:
            return ABSENT_MEANS[name]
        raise Stop(f"the live revision has no annotation {name}")

    limits = c["resources"]["limits"]
    flags = [f"--cpu={limits['cpu']}", f"--memory={limits['memory']}",
             f"--timeout={revision['spec']['timeoutSeconds']}",
             f"--concurrency={revision['spec']['containerConcurrency']}"]
    flags += [f"{flag}={annotation(name)}" for name, flag in FLAG_ANNOTATIONS.items()]
    flags.append("--cpu-throttling" if annotation("run.googleapis.com/cpu-throttling") == "true"
                 else "--no-cpu-throttling")
    flags.append("--cpu-boost" if annotation("run.googleapis.com/startup-cpu-boost") == "true" else "--no-cpu-boost")
    if "run.googleapis.com/execution-environment" in annotations:
        flags.append(f"--execution-environment={annotations['run.googleapis.com/execution-environment']}")
    # The pipeline's own background call and the conductor's tick reach it as production's
    # scheduler and self-calls reach the server: without credentials.
    flags.append("--allow-unauthenticated")
    return flags


def image_digest(revision):
    digest = revision["status"]["imageDigest"] if "imageDigest" in revision["status"] else ""
    if "@sha256:" not in digest:
        raise Stop(f"the live revision {revision['metadata']['name']} names no image digest")
    return digest


# ------------------------------------------------------------------------- the parts' specifications
def pipeline_settings(revision, s, cfg):
    """The rehearsal pipeline's settings: every one of the live revision's but the design's
    table. A production secret the table does not replace stops it, because the rehearsal's
    parts read only the secrets named `matchday-*`. One of them, the R2 pair, holds the
    account's R2 key, the same key production's pipeline holds: what keeps the rehearsal out of
    production's R2 buckets is the pipeline's guards (`src/settings.py`), which the isolation
    check asks."""
    plain, secrets = revision_settings(revision)
    others = sorted(set(secrets) - set(SECRET_REPLACED) - set(PLAIN_REPLACED))
    if others:
        raise Stop(f"the live revision holds secret setting(s) {', '.join(others)} that the rehearsal's"
                   " table does not replace; the design's table must name them")
    env = {k: v for k, v in plain.items() if k not in PLAIN_REPLACED and k not in SECRET_REPLACED}
    env.update({
        "GCS_BUCKET": s["MATCHDAY_GCS_BUCKET"],
        "R2_BUCKET": s["MATCHDAY_R2_BUCKET"],
        "R2_PRIVATE_BUCKET": s["MATCHDAY_R2_PRIVATE_BUCKET"],
        "TBA_URL": cfg["stand_in_url"] + "/api/v3/",
        "ROW_STORE_URL": "https://" + s["MATCHDAY_ADDRESS"],
        "BACKEND_URL": cfg["pipeline_url"],
        "SENTRY_DSN": s["SENTRY_DSN_MATCHDAY"],
        "CURRENT_SEASON": str(cfg["season"]),
        "CLOCK_PLAN": cfg["plan_text"],
        # The rehearsal pipeline answers no client itself (the rehearsal Worker does), so its
        # sends take the budget production uses once the API Worker answers: ship.env's
        # ROW_STORE_SEND_BUDGET_S_API_WORKER, whatever the routing switch names today.
        "ROW_STORE_SEND_BUDGET_S": s["ROW_STORE_SEND_BUDGET_S_API_WORKER"],
        # The tick and its jobs keep the row store's records in Google's storage, as
        # production's roll sets (the watcher's job keeps them in R2: `watcher_settings`).
        "ROW_STORE_RECORDS": "google",
    })
    rehearsal_secrets = {
        "TBA_AUTH_KEY": s["MATCHDAY_TBA_KEY_SECRET"] + ":latest",
        "R2_ACCESS_KEY_ID": s["MATCHDAY_R2_KEY_ID_SECRET"] + ":latest",
        "R2_SECRET_ACCESS_KEY": s["MATCHDAY_R2_SECRET_SECRET"] + ":latest",
        "ROW_STORE_TOKEN": s["MATCHDAY_ROW_STORE_TOKEN_SECRET"] + ":latest",
    }
    return env, rehearsal_secrets


def pipeline_url(s, cfg):
    """The rehearsal pipeline's address in Cloud Run's form from the service's name, the
    project's number and the region, known before the service exists: its `BACKEND_URL`, and
    the rehearsal Worker's `SERVER_ORIGIN` (the Makefile builds the same), so one form is used
    everywhere."""
    return f"https://{s['MATCHDAY_PIPELINE_SERVICE']}-{cfg['project_number']}.{cfg['region']}.run.app"


def stand_in_spec(revision, s, cfg):
    """The stand-in, the first part deployed: its address is read from Cloud Run after."""
    account = account_email(s["MATCHDAY_ACCOUNT"], cfg["project"])
    return {
        "name": s["MATCHDAY_STAND_IN_SERVICE"],
        "env": {"CLOCK_PLAN": cfg["plan_text"], "STAND_IN_DISTURBANCES": cfg["disturbances_text"],
                "STAND_IN_RECORDING": cfg["recording"]},
        "secrets": {"STAND_IN_KEY": s["MATCHDAY_TBA_KEY_SECRET"] + ":latest"},
        "flags": STAND_IN_FLAGS + [f"--service-account={account}", "--command=python,-m,matchday.stand_in"],
    }


def pipeline_spec(revision, s, cfg):
    """The rehearsal pipeline, deployed once the stand-in's address is known, with every setting
    it starts with (`BACKEND_URL` and `TBA_URL` among them: the image's settings check refuses a
    revision without `BACKEND_URL`)."""
    account = account_email(s["MATCHDAY_ACCOUNT"], cfg["project"])
    env, secrets = pipeline_settings(revision, s, cfg)
    return {"name": s["MATCHDAY_PIPELINE_SERVICE"], "env": env, "secrets": secrets,
            "flags": revision_flags(revision) + [f"--service-account={account}"]}


def services_spec(revision, s, cfg):
    """Both services, as the read-back expects them."""
    return {"image": cfg["image"], "services": [stand_in_spec(revision, s, cfg), pipeline_spec(revision, s, cfg)]}


def jobs_spec(revision, s, cfg):
    """What `deploy.sh matchday-jobs` deploys: the conductor's job, the setup job and the row
    store fill, each from the same image."""
    account = account_email(s["MATCHDAY_ACCOUNT"], cfg["project"])
    setup_account = account_email(s["MATCHDAY_SETUP_ACCOUNT"], cfg["project"])
    env, secrets = pipeline_settings(revision, s, cfg)
    limits = revision_container(revision)["resources"]["limits"]
    # The conductor's settings (matchday.conductor); its arguments are given at each execution
    # (`conductor_morning_args`, `conductor_day_args`).
    conductor = {
        "name": s["MATCHDAY_CONDUCTOR_JOB"],
        "env": {"CLOCK_PLAN": cfg["plan_text"], "STAND_IN_DISTURBANCES": cfg["disturbances_text"]},
        "secrets": {"ROW_STORE_TOKEN": s["MATCHDAY_ROW_STORE_TOKEN_SECRET"] + ":latest"},
        "flags": CONDUCTOR_RESOURCES + [f"--task-timeout={CONDUCTOR_TASK_TIMEOUT_S}s", "--max-retries=0",
                                        f"--service-account={account}", "--command=python,-m,matchday.conductor"],
    }
    if "R2_ACCOUNT_ID" not in env or not env["R2_ACCOUNT_ID"]:
        raise Stop("the live revision has no R2_ACCOUNT_ID, which the setup job needs")
    # The setup job's settings (matchday.setup); its buckets are arguments (`setup_args`).
    setup = {
        "name": s["MATCHDAY_SETUP_JOB"],
        # GCS_BUCKET because the pipeline modules it imports require it in production.
        "env": {"PROD": "True", "GCS_BUCKET": s["MATCHDAY_GCS_BUCKET"], "R2_ACCOUNT_ID": env["R2_ACCOUNT_ID"],
                "CURRENT_SEASON": str(cfg["season"])},
        # TBA_AUTH_KEY because the pipeline's modules it imports (the table index, the record
        # files) require it in production at their import: the stand-in's key, no production
        # credential; the setup job reads no TBA.
        "secrets": {"R2_ACCESS_KEY_ID": s["MATCHDAY_R2_KEY_ID_SECRET"] + ":latest",
                    "R2_SECRET_ACCESS_KEY": s["MATCHDAY_R2_SECRET_SECRET"] + ":latest",
                    "TBA_AUTH_KEY": s["MATCHDAY_TBA_KEY_SECRET"] + ":latest"},
        "flags": SETUP_RESOURCES + [f"--task-timeout={SETUP_TASK_TIMEOUT_S}s", "--max-retries=0",
                                    f"--service-account={setup_account}", "--command=python,-m,matchday.setup"],
    }
    # The fill job: the rehearsal pipeline's settings. Its module is the execution's argument:
    # the fill at the starting data, the run's comparison at the end.
    fill = {
        "name": s["MATCHDAY_FILL_JOB"], "env": env, "secrets": secrets,
        "flags": [f"--cpu={limits['cpu']}", f"--memory={limits['memory']}",
                  f"--task-timeout={FILL_TASK_TIMEOUT_S}s", "--max-retries=0", f"--service-account={account}",
                  "--command=python"],
    }
    return {"image": cfg["image"], "jobs": [conductor, setup, fill]}


def setup_args(s, cfg):
    """The setup job's arguments: production's bucket to copy from and the three to empty."""
    return ["--production", cfg["production_bucket"], "--rehearsal", s["MATCHDAY_GCS_BUCKET"],
            "--site", s["MATCHDAY_R2_BUCKET"], "--private", s["MATCHDAY_R2_PRIVATE_BUCKET"]]


def conductor_morning_args(cfg):
    return ["morning", "--pipeline-url", cfg["pipeline_url"], "--stand-in", cfg["stand_in_url"]]


def conductor_day_args(s, cfg):
    return ["run", "--run", cfg["run"], "--day", cfg["day"], "--address", s["MATCHDAY_ADDRESS"],
            "--pipeline", cfg["pipeline"], "--pipeline-url", cfg["pipeline_url"], "--stand-in", cfg["stand_in_url"],
            "--recording", cfg["recording"], "--inputs", s["MATCHDAY_INPUTS_BUCKET"],
            "--traffic", s["MATCHDAY_TRAFFIC_FILE"], "--multiplier", s["MATCHDAY_MULTIPLIER"],
            "--release", cfg["release"]]


FILL_ARGS = ["-m", "src.row_store.fill"]


def comparison_args(s, cfg):
    return ["-m", "matchday.compare", "--run", cfg["run"], "--inputs", s["MATCHDAY_INPUTS_BUCKET"]]


# ------------------------------------------------------------------------- the command
class Command:
    """The command's state and its calls out. `call(argv)` runs a command and answers
    (exit status, stdout, stderr); tests give a fake."""

    def __init__(self, args, s, call, now, say=print, opener=urllib.request.urlopen, environ=os.environ):
        self.args = args
        self.s = s
        self.call = call
        self.now = now
        self.say = say
        self.opener = opener
        self.environ = environ
        self.cfg = {"project": args.project, "region": args.region, "day": args.day,
                    "season": int(args.day[:4]), "production_bucket": args.production_bucket,
                    "pipeline": args.pipeline}
        self.revision = None
        self.deployed = False
        self.step = None

    def run(self, argv, what=None, env=None):
        code, out, err = self.call(argv, env)
        if code != 0:
            raise Stop(f"{what or ' '.join(argv[:4])} failed (exit {code}): {err.strip()[-400:]}")
        return out

    def gcloud(self, *args, what=None):
        return self.run(["gcloud", f"--project={self.args.project}", *args], what=what)

    def deploy_sh(self, step, spec):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            json.dump(spec, f)
        env = {"PROJECT_ID": self.args.project, "REGION": self.args.region, "MATCHDAY_SPEC": f.name}
        try:
            out = self.run(["bash", DEPLOY_SH, step], what=f"deploy.sh {step}", env=env)
        finally:
            os.unlink(f.name)
        self.say(out.rstrip())

    def service_url(self, name):
        url = self.gcloud("run", "services", "describe", name, f"--region={self.args.region}",
                          "--format=value(status.url)").strip()
        if not url.startswith("https://"):
            raise Stop(f"no address read for the service {name}")
        return url

    def service_urls(self, name):
        """Every address Cloud Run gives the service: `status.url` and the annotation
        `run.googleapis.com/urls` (which holds the project-number form)."""
        service = json.loads(self.gcloud("run", "services", "describe", name, f"--region={self.args.region}",
                                         "--format=json"))
        annotations = service["metadata"]["annotations"] if "annotations" in service["metadata"] else {}
        urls = json.loads(annotations["run.googleapis.com/urls"]) if "run.googleapis.com/urls" in annotations else []
        return sorted(set(urls) | {service["status"]["url"]})

    def execute(self, job, *args):
        flags = [f"--args={','.join(args)}"] if args else []
        return self.gcloud("run", "jobs", "execute", job, f"--region={self.args.region}", "--wait", *flags,
                           what=f"the job {job}{' ' + ' '.join(args) if args else ''}")

    def backend(self, *argv, what):
        """A backend module run on this machine. Each reaches Google's storage (the recording,
        the run's observations), so each is given the project the rig names: Google's client
        is never left to guess it from the machine."""
        if not self.args.project:
            raise Stop("PROJECT_ID is not set (the Google project the rehearsal's buckets are read in)")
        return self.run(["uv", "run", "--directory", os.path.join(MAIN_DIR, "backend"), "--no-project",
                         "--python", "3.11", "--with-requirements", "requirements.txt", "python", *argv,
                         "--project", self.args.project], what=what)


def live_revision(cmd):
    service = json.loads(cmd.gcloud("run", "services", "describe", cmd.args.production_service,
                                    f"--region={cmd.args.region}", "--format=json"))
    name = service["status"]["latestReadyRevisionName"]
    return json.loads(cmd.gcloud("run", "revisions", "describe", name, f"--region={cmd.args.region}",
                                 "--format=json"))


# The four production changes and the rehearsal's code, each a path the release must hold and
# a text in it (design, "The changes in production code").
RELEASE_HOLDS = (
    ("backend/matchday/__init__.py", None),
    ("backend/src/clock.py", "def now("),
    ("backend/src/settings.py", "CURRENT_SEASON"),
    ("backend/src/settings.py", "TBA_URL"),
    ("api-worker/src/cache.ts", "WORKER_NAME"),
    # The isolation guards the rehearsal's R2 access rests on, and the module the isolation
    # check drives them with (design, "How isolation is proven").
    ("backend/src/settings.py", "def rehearsal_problems("),
    ("backend/src/constants.py", "settings.refuse_outside_the_rehearsal()"),
    ("backend/src/google/site_store.py", "settings.rehearsal_r2_bucket(bucket)"),
    ("backend/matchday/isolation.py", None),
)


def release_holds(cmd, commit):
    """The names of what the release lacks, read from the checkout's git objects."""
    lacking = []
    for path, text in RELEASE_HOLDS:
        code, out, _ = cmd.call(["git", "-C", MAIN_DIR, "show", f"{commit}:{path}"], None)
        if code != 0 or (text is not None and text not in out):
            lacking.append(path if text is None else f"{text} in {path}")
    return lacking


def step_checks(cmd):
    s, inputs = cmd.s, f"gs://{cmd.s['MATCHDAY_INPUTS_BUCKET']}"
    if cmd.args.pipeline not in PIPELINES:
        raise Stop(f"PIPELINE={cmd.args.pipeline} is not built (phase 4 adds cloudflare); use google")
    recording = f"{inputs}/{s['MATCHDAY_RECORDINGS_PREFIX']}/{cmd.cfg['season']}/"
    cmd.cfg["recording"] = recording
    cmd.gcloud("storage", "ls", recording + "manifest.json", what=f"the recording {recording}manifest.json")
    cmd.gcloud("storage", "ls", f"{inputs}/{s['MATCHDAY_TRAFFIC_FILE']}", what="the traffic file")
    listed = cmd.gcloud("secrets", "list", "--filter=name:matchday-", "--format=value(name)").split()
    held = {n.rsplit("/", 1)[-1] for n in listed}
    r2 = [s["MATCHDAY_R2_KEY_ID_SECRET"], s["MATCHDAY_R2_SECRET_SECRET"]]
    if not set(r2) <= held:
        raise Stop("the rehearsal's R2 key is not stored (secrets " + ", ".join(sorted(set(r2) - held)) + "):"
                   " deploy.sh matchday-secrets derives it from POPCORNPENGUINS_CLOUDFLARE_API_TOKEN and stores it")
    others = [n for n in (s["MATCHDAY_TBA_KEY_SECRET"], s["MATCHDAY_ROW_STORE_TOKEN_SECRET"]) if n not in held]
    if others:
        raise Stop(f"secret(s) {', '.join(others)} absent (deploy.sh matchday-secrets; make matchday-token)")
    cmd.revision = live_revision(cmd)
    plain, _ = revision_settings(cmd.revision)
    if "RELEASE_COMMIT" not in plain or not plain["RELEASE_COMMIT"]:
        raise Stop("the live revision has no RELEASE_COMMIT")
    release = plain["RELEASE_COMMIT"]
    cmd.cfg["release"] = release
    cmd.cfg["image"] = image_digest(cmd.revision)
    lacking = release_holds(cmd, release)
    if lacking:
        raise Stop(f"the release live in production ({release[:12]}) lacks {', '.join(lacking)}")
    # The whole day's volume figures held contained for this release before any run on the real
    # infrastructure (design, "The volume figures"): `make matchday-local` writes the record only
    # when every bound holds.
    held = os.path.join(LOCAL_ROOT, cmd.args.day, f"held-{release}.json")
    if not os.path.exists(held):
        raise Stop(f"make matchday-local DAY={cmd.args.day} has not held for the release live in production"
                   f" ({release[:12]}): no {held}; run it from a checkout of that commit first")
    plain_vars, _ = iso.worker_bindings(iso.Context.from_command(cmd).cloudflare(), cmd.s["MATCHDAY_WORKER"])
    worker_release = plain_vars["RELEASE_COMMIT"] if "RELEASE_COMMIT" in plain_vars else "none"
    if worker_release != release:
        raise Stop(f"the rehearsal Worker is at release {worker_release}, production at {release}")
    cmd.say(f"checks: ok (release {release[:12]}, image {cmd.cfg['image'].rsplit('@', 1)[1][:19]})")


def step_isolation(cmd):
    lines, ok = iso.isolation(iso.Context.from_command(cmd))
    for line in lines:
        cmd.say(line)
    if not ok:
        raise Stop("a forbidden write was not refused, a check differs or a check could not run (lines above)")


def z(t):
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def with_start(plan_text, start):
    """The plan with its `start_wall` set to `start`: the segments are rehearsal times and do not
    move."""
    plan = json.loads(plan_text)
    plan["start_wall"] = z(start)
    return json.dumps(plan, separators=(",", ":"))


def step_plan(cmd):
    """The plan from the recording, held: its `start_wall` a day ahead, so the rehearsal clock
    stays at the window's start while the parts are deployed and the starting data is made
    (design, "The starting data and the empty state"). The step `start` sets the real start."""
    held = (cmd.now() + HELD_FOR).replace(second=0, microsecond=0)
    out = cmd.backend("-m", "matchday.plan", "--recording", cmd.cfg["recording"], "--day", cmd.args.day,
                      "--start", z(held), what="the plan from the recording")
    computed = json.loads(out)
    cmd.cfg.update(
        plan_text=json.dumps(computed["plan"], separators=(",", ":")),
        disturbances_text=json.dumps(computed["disturbances"], separators=(",", ":")),
        window=computed["window"], real_pace_hours=computed["real_pace_hours"])
    cmd.say(f"plan: window {computed['window'][0]} to {computed['window'][1]},"
            f" real pace {computed['real_pace_hours'][0]} to {computed['real_pace_hours'][1]},"
            f" held at the window's start until the starting data is made")


def deploy_parts(cmd):
    """The stand-in, its health, then the pipeline with its two addresses known, then the jobs;
    the pipeline's own address is checked to be the one its settings and the Worker name."""
    cmd.deploy_sh("matchday-services", {"image": cmd.cfg["image"],
                                        "services": [stand_in_spec(cmd.revision, cmd.s, cmd.cfg)]})
    cmd.cfg["stand_in_url"] = cmd.service_url(cmd.s["MATCHDAY_STAND_IN_SERVICE"])
    stand_in_health(cmd)
    cmd.deploy_sh("matchday-services", {"image": cmd.cfg["image"],
                                        "services": [pipeline_spec(cmd.revision, cmd.s, cmd.cfg)]})
    urls = cmd.service_urls(cmd.s["MATCHDAY_PIPELINE_SERVICE"])
    if cmd.cfg["pipeline_url"] not in urls:
        raise Stop(f"the pipeline's address {cmd.cfg['pipeline_url']} is not among the service's {urls}")
    cmd.deploy_sh("matchday-jobs", jobs_spec(cmd.revision, cmd.s, cmd.cfg))


def step_deploy(cmd):
    number = cmd.gcloud("projects", "describe", cmd.args.project, "--format=value(projectNumber)").strip()
    if not number.isdigit():
        raise Stop(f"no project number read for {cmd.args.project}")
    cmd.cfg["project_number"] = number
    cmd.cfg["pipeline_url"] = pipeline_url(cmd.s, cmd.cfg)
    cmd.deployed = True
    deploy_parts(cmd)


def step_start(cmd):
    """The run's start, once the starting data is made: `start_wall` `START_AHEAD` from now, the
    run named by it, the three parts deployed again with the plan (settings only, the same image),
    and their settings read back."""
    start = (cmd.now() + START_AHEAD).replace(second=0, microsecond=0)
    cmd.cfg.update(run=run_name(cmd.args.day, start), start_wall=z(start),
                   plan_text=with_start(cmd.cfg["plan_text"], start))
    deploy_parts(cmd)
    step_read_back(cmd)
    cmd.say(f"start: run {cmd.cfg['run']}, the rehearsal clock moves from {z(start)},"
            f" plan {plan_hash(cmd.cfg['plan_text'])}")


def step_day(cmd):
    """The conductor's run, refused when its start has already passed: a late start would send
    every overdue tick and request at once and judge a day that was not rehearsed."""
    start = datetime.fromisoformat(cmd.cfg["start_wall"].replace("Z", "+00:00"))
    if cmd.now() >= start:
        raise Stop(f"the run's start {cmd.cfg['start_wall']} has passed before the day began; start again")
    cmd.execute(cmd.s["MATCHDAY_CONDUCTOR_JOB"], *conductor_day_args(cmd.s, cmd.cfg))


def stand_in_health(cmd):
    """The stand-in's health read answers 200 once its recording is open; anything else stops
    the command (design, "How it fails")."""
    url = cmd.cfg["stand_in_url"] + STAND_IN_HEALTH
    status, body = iso.http(cmd.opener, urllib.request.Request(url, headers={"User-Agent": iso.USER_AGENT}))
    if status != 200:
        raise Stop(f"the stand-in's health read answered {status}: {body[:200]!r}")
    cmd.say(f"stand-in: {body.decode('utf-8', 'replace')[:200]}")


def step_read_back(cmd):
    expected = {"services": services_spec(cmd.revision, cmd.s, cmd.cfg)["services"],
                "jobs": jobs_spec(cmd.revision, cmd.s, cmd.cfg)["jobs"]}
    lines, ok = iso.read_back(iso.Context.from_command(cmd), expected, cmd.cfg)
    for line in lines:
        cmd.say(line)
    if not ok:
        raise Stop("a deployed setting differs from the run's configuration (lines above)")


def step_starting_data(cmd):
    cmd.execute(cmd.s["MATCHDAY_SETUP_JOB"], *setup_args(cmd.s, cmd.cfg))
    cmd.execute(cmd.s["MATCHDAY_CONDUCTOR_JOB"], *conductor_morning_args(cmd.cfg))
    cmd.execute(cmd.s["MATCHDAY_FILL_JOB"], *FILL_ARGS)
    cmd.say("starting data: emptied, past seasons copied, the morning built, the row store equal")


def step_comparison(cmd):
    """The comparison writes its lines to `runs/{run}/comparison.txt`, which the report judges
    (rule 4). A table not equal ends the job with exit 1; the command goes on to the report,
    which fails rule 4 naming the table, and a comparison that wrote nothing is too little
    evidence there."""
    job = cmd.s["MATCHDAY_FILL_JOB"]
    args = comparison_args(cmd.s, cmd.cfg)
    code, _, err = cmd.call(["gcloud", f"--project={cmd.args.project}", "run", "jobs", "execute", job,
                             f"--region={cmd.args.region}", "--wait", f"--args={','.join(args)}"], None)
    if code != 0:
        cmd.say(f"comparison: the job {job} ended with exit {code} ({err.strip()[-200:]});"
                " the report judges rule 4 from what it wrote")
    else:
        cmd.say("comparison: the row store equals the pipeline's tables")


def step_report(cmd):
    out = cmd.backend("-m", "matchday.report", "--run", cmd.cfg["run"],
                      "--inputs", f"gs://{cmd.s['MATCHDAY_INPUTS_BUCKET']}",
                      "--sentry-project", cmd.s["MATCHDAY_SENTRY_PROJECT"], what="the report (its verdict)")
    cmd.say(out.rstrip())


STEPS = (("checks", step_checks), ("isolation", step_isolation), ("plan", step_plan), ("deploy", step_deploy),
         ("read-back", step_read_back), ("starting data", step_starting_data), ("start", step_start),
         ("day", step_day),
         ("comparison", step_comparison), ("report", step_report))


def scale_down(cmd):
    cmd.run(["bash", DEPLOY_SH, "matchday-scale-down"], what="deploy.sh matchday-scale-down",
            env={"PROJECT_ID": cmd.args.project, "REGION": cmd.args.region})
    cmd.say("matchday: the stand-in scaled to zero")


def run_steps(cmd, steps=STEPS):
    """Each step in order; the first Stop ends the command naming its step."""
    try:
        for name, step in steps:
            cmd.step = name
            cmd.say(f"matchday: {name}")
            step(cmd)
    except Stop as stop:
        sys.exit(f"matchday: stopped at {cmd.step}: {stop}")
    finally:
        if cmd.deployed:
            scale_down(cmd)
    cmd.say("matchday: done")
    return 0


def unbuffered_output():
    """Each line written as it is printed. Make's output is a pipe (into the operator's log), and
    Python holds a pipe's output in blocks until the process ends: the first run's log stayed
    empty for the whole ten-hour day."""
    sys.stdout.reconfigure(line_buffering=True)
    sys.stderr.reconfigure(line_buffering=True)


def main(argv=None):
    unbuffered_output()
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--day", required=True)
    ap.add_argument("--pipeline", required=True)
    ap.add_argument("--project", required=True)
    ap.add_argument("--region", required=True)
    ap.add_argument("--production-service", required=True)
    ap.add_argument("--production-bucket", default="statbotics-staging-site")
    args = ap.parse_args(argv)
    cmd = Command(args, iso.settings(), iso.subprocess_call, lambda: datetime.now(timezone.utc))
    return run_steps(cmd)


if __name__ == "__main__":
    sys.exit(main())

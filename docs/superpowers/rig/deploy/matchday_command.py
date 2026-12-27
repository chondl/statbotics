#!/usr/bin/env python3
"""The match-day rehearsal on the real infrastructure: `make matchday DAY=<day> [PIPELINE=google]`
(docs/superpowers/specs/2026-12-21-match-day-rehearsal-design.md, "The command").

    matchday_command.py --day DAY --pipeline google --project P --region R --production-service S

Its steps, in order; the first that fails stops the command with
`matchday: stopped at <step>: <why>` and exit 1, and nothing after it runs:

1. `checks`: the recording and the traffic file exist in the inputs bucket, and each past
   season's recording matchday.env's `MATCHDAY_PAST_SEASONS` names in the rehearsal bucket's
   `recordings/` (`make matchday-record-past`); the rehearsal's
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

With a watcher PIPELINE (the watcher's plan, units 5 and 7) the steps are the same, with these
additions: `checks` asks the release for the watcher's code too (`WATCHER_HOLDS`); `plan` holds
the posting scenario, the stretch in which the watcher is stopped and the restart; `starting
data` sets the rehearsal Worker's holder setting (`none` through the fill, then
`matchday_watcher.HOLDER` of the pipeline) and copies the watcher's past seasons
(`src.watcher.seed_copy`, as the fill job); the conductor is given how it stops and restarts
the watcher; after `comparison`, `watcher lines` copies the watcher's `seen.jsonl` and
`written.jsonl` into the run.

- `watcher`: the watcher is a plain process, the Cloud Run job `MATCHDAY_WATCHER_JOB` from the
  same live image (`WATCHER_GRANT=none`, its row store records in R2), run at `start`.
- `watcher-cloudflare`: at `deploy`, the watcher's image is built from the release live in
  production and pushed (`deploy.sh watcher-image`) and the data address attached
  (`deploy.sh matchday-data-address`); at `start` the starter and its container application
  are deployed with the run's plan (`deploy.sh watcher-deploy`) and any running instance is
  stopped, so the grant starts one with the run's settings.

`--watcher-only --watcher-commit SHA` (`make matchday-watcher`) runs no rehearsal: with the
plan held at the window's start it builds the image at SHA, deploys the starter and waits until
the grant's calendar names a ready watcher (`WATCHER_ONLY_STEPS`).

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
import signal
import sys
import tempfile
import time
import urllib.request
from datetime import datetime, timedelta, timezone

import matchday_isolation as iso
import matchday_watcher as mw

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
# Where the rehearsal pipeline runs: the tick at Google; the watcher as a plain process, a
# Cloud Run job of the rehearsal (`watcher`); the watcher in the rehearsal's Cloudflare
# containers through its starter (`watcher-cloudflare`).
WATCHER_PIPELINES = ("watcher", "watcher-cloudflare")
PIPELINES = ("google",) + WATCHER_PIPELINES
# The rehearsal server's WATCHER_RUNS for each pipeline: the watcher sources its failure
# check judges (the plain process has no starter and runs no nightly pass).
WATCHER_RUNS = {"google": "none", "watcher": "plain", "watcher-cloudflare": "starter"}
# How long the standalone deploy (`--watcher-only`) waits for the grant's calendar to name a
# ready watcher: a start (12 s at most, measured Wed 2026-12-16) and a rebuild (about 2
# minutes believed, unit 1 measures it), several times over.
READY_BOUND_S = 900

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
        # Where the rehearsal's watcher runs, so its failure check judges the watcher's
        # sources there and nowhere else (backend/src/settings.py, WATCHER_RUNS), from the
        # start to the watcher's stop (`watcher_writes`); `none` before and after, while the
        # tick writes the starting data and the reference: under `starter` every writing route
        # and job entry refuses (409 watcher-writes), as production's server does under the
        # watcher, which stopped the morning's ticks of Fri 2026-12-25.
        "WATCHER_RUNS": WATCHER_RUNS[pipeline_of(cfg)] if cfg["watcher_writes"] else "none",
        # The rehearsal's value (matchday.env), the watcher's too (matchday_watcher's
        # `watcher_settings`): the fill job, which runs the reference publish, writes the files
        # the watcher's are compared with as the watcher writes them.
        "SEASON_WIDE_FIELDS": s["MATCHDAY_SEASON_WIDE_FIELDS"],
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


def past_recordings(s, season):
    """The stand-in's STAND_IN_PAST_RECORDINGS: each season matchday.env's MATCHDAY_PAST_SEASONS
    names (comma-separated, each before the run's season), its recording in the rehearsal
    bucket's recordings/ (backend `matchday.record_past` writes it there, the setup's emptying
    keeps it); `none` for none."""
    text = s["MATCHDAY_PAST_SEASONS"]
    if text == "none":
        return "none"
    seasons = text.split(",")
    if not all(y.isdigit() and len(y) == 4 and int(y) < season for y in seasons):
        raise Stop(f"MATCHDAY_PAST_SEASONS={text!r} in matchday.env is not `none` nor seasons before {season}"
                   " separated by commas")
    return ",".join(f"gs://{s['MATCHDAY_GCS_BUCKET']}/{s['MATCHDAY_RECORDINGS_PREFIX']}/{y}/" for y in seasons)


def stand_in_spec(revision, s, cfg):
    """The stand-in, the first part deployed: its address is read from Cloud Run after. It
    answers from the run's recording and the past seasons' recordings (`past_recordings`)."""
    account = account_email(s["MATCHDAY_ACCOUNT"], cfg["project"])
    return {
        "name": s["MATCHDAY_STAND_IN_SERVICE"],
        "env": {"CLOCK_PLAN": cfg["plan_text"], "STAND_IN_DISTURBANCES": cfg["disturbances_text"],
                "STAND_IN_RECORDING": cfg["recording"],
                "STAND_IN_PAST_RECORDINGS": past_recordings(s, cfg["season"])},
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
    conductor_secrets = {"ROW_STORE_TOKEN": s["MATCHDAY_ROW_STORE_TOKEN_SECRET"] + ":latest"}
    if pipeline_of(cfg) == "watcher-cloudflare":
        # The deliberate restart is asked of the starter with its rehearsal token.
        conductor_secrets["STARTER_REHEARSAL_TOKEN"] = s["MATCHDAY_STARTER_TOKEN_SECRET"] + ":latest"
    conductor = {
        "name": s["MATCHDAY_CONDUCTOR_JOB"],
        "env": {"CLOCK_PLAN": cfg["plan_text"], "STAND_IN_DISTURBANCES": cfg["disturbances_text"]},
        "secrets": conductor_secrets,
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
    jobs = [conductor, setup, fill]
    if pipeline_of(cfg) == "watcher":
        # The plain process, from the same image: the release live in production holds the
        # watcher (`WATCHER_HOLDS`).
        jobs.append(mw.job_spec(s, watcher_cfg(cfg, env["R2_ACCOUNT_ID"], cfg["release"]), account))
    return {"image": cfg["image"], "jobs": jobs}


def pipeline_of(cfg):
    return cfg["pipeline"] if "pipeline" in cfg else "google"


def watcher_cfg(cfg, r2_account_id, release):
    """What `matchday_watcher.watcher_settings` reads, from the run's configuration."""
    return {"r2_account_id": r2_account_id, "watcher_release": release, "season": cfg["season"],
            "plan_text": cfg["plan_text"], "stand_in_url": cfg["stand_in_url"],
            "zone_id": cfg["zone_id"] if "zone_id" in cfg else None,
            "without_play": without_play(cfg) if "stopped" in cfg else None}


def without_play(cfg):
    """The starter's WITHOUT_PLAY: the conductor's stopped stretch (rehearsal times, UTC)."""
    return json.dumps([cfg["stopped"]], separators=(",", ":"))


def setup_args(s, cfg):
    """The setup job's arguments: production's bucket to copy from, the three to empty, and the
    pipeline (a watcher run keeps the watcher's copy of past seasons in the private bucket)."""
    return ["--production", cfg["production_bucket"], "--rehearsal", s["MATCHDAY_GCS_BUCKET"],
            "--site", s["MATCHDAY_R2_BUCKET"], "--private", s["MATCHDAY_R2_PRIVATE_BUCKET"],
            "--pipeline", pipeline_of(cfg)]


def conductor_morning_args(cfg):
    return ["morning", "--pipeline-url", cfg["pipeline_url"], "--stand-in", cfg["stand_in_url"]]


def conductor_day_args(s, cfg):
    return ["run", "--run", cfg["run"], "--day", cfg["day"], "--address", s["MATCHDAY_ADDRESS"],
            "--pipeline", cfg["pipeline"], "--pipeline-url", cfg["pipeline_url"], "--stand-in", cfg["stand_in_url"],
            "--recording", cfg["recording"], "--inputs", s["MATCHDAY_INPUTS_BUCKET"],
            "--traffic", s["MATCHDAY_TRAFFIC_FILE"], "--multiplier", s["MATCHDAY_MULTIPLIER"],
            "--release", cfg["release"]] + conductor_watcher_args(s, cfg)


def conductor_watcher_args(s, cfg):
    """A watcher run's arguments of the conductor (`matchday.conductor run`): how it stops,
    starts and restarts the watcher, and where it reads the prepared files."""
    pipeline = pipeline_of(cfg)
    if pipeline == "watcher":
        return ["--watcher-job", s["MATCHDAY_WATCHER_JOB"], "--project", cfg["project"], "--region", cfg["region"]]
    if pipeline == "watcher-cloudflare":
        return ["--starter", cfg["starter_url"], "--data-address", s["MATCHDAY_DATA_ADDRESS"]]
    return []


FILL_ARGS = ["-m", "src.row_store.fill"]
# The rehearsal's row store emptied of the seasons without tables and the teams, after the
# setup and before the morning (`matchday.row_store_empty`), run as the fill job, which holds
# the rehearsal's row store token.
EMPTY_ARGS = ["-m", "matchday.row_store_empty"]
# The watcher's copy of the past seasons into the private bucket (unit 3's), from the
# rehearsal's tables the setup copied: run as the fill job, which holds Google's identity and
# the R2 key, as production's reprocess job does.
SEED_COPY_ARGS = ["-m", "src.watcher.seed_copy"]


def comparison_args(s, cfg):
    return ["-m", "matchday.compare", "--run", cfg["run"], "--inputs", s["MATCHDAY_INPUTS_BUCKET"]]


def watcher_lines_args(s, cfg):
    return ["-m", "matchday.watcher_lines", "--run", cfg["run"], "--inputs", s["MATCHDAY_INPUTS_BUCKET"],
            "--season", str(cfg["season"])]


# ------------------------------------------------------------------------- the command
class Command:
    """The command's state and its calls out. `call(argv)` runs a command and answers
    (exit status, stdout, stderr); tests give a fake."""

    def __init__(self, args, s, call, now, say=print, opener=urllib.request.urlopen, environ=os.environ,
                 sleep=time.sleep):
        self.sleep = sleep
        self.args = args
        self.s = s
        self.call = call
        self.now = now
        self.say = say
        self.opener = opener
        self.environ = environ
        self.cfg = {"project": args.project, "region": args.region, "day": args.day,
                    "season": int(args.day[:4]), "production_bucket": args.production_bucket,
                    "pipeline": args.pipeline,
                    # True from the step `start` to `watcher stop`: the parts then carry the
                    # pipeline's WATCHER_RUNS (`pipeline_settings`), else `none`.
                    "watcher_writes": False}
        self.revision = None
        self.deployed = False
        # Set before a watcher (its job, or the starter) is first started: from then on the
        # command's end stops it (`run_steps`).
        self.watcher_started = False
        self.step = None

    def cloudflare(self):
        """Cloudflare's interface with the rig's token (matchday_watcher.Cloudflare)."""
        for name in (iso.CF_TOKEN_VAR, iso.CF_ACCOUNT_VAR):
            if name not in self.environ or not self.environ[name]:
                raise Stop(f"{name} is not set")
        return mw.Cloudflare(self.environ[iso.CF_TOKEN_VAR], self.environ[iso.CF_ACCOUNT_VAR], self.opener)

    def run(self, argv, what=None, env=None):
        code, out, err = self.call(argv, env)
        if code != 0:
            raise Stop(f"{what or ' '.join(argv[:4])} failed (exit {code}): {err.strip()[-400:]}")
        return out

    def gcloud(self, *args, what=None):
        return self.run(["gcloud", f"--project={self.args.project}", *args], what=what)

    def deploy_sh(self, step, spec=None, **extra):
        """A deploy.sh step, given the spec (as MATCHDAY_SPEC) and `extra` settings; prints and
        answers its output."""
        env = {"PROJECT_ID": self.args.project, "REGION": self.args.region, **extra}
        path = None
        if spec is not None:
            with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
                json.dump(spec, f)
            path = env["MATCHDAY_SPEC"] = f.name
        try:
            out = self.run(["bash", DEPLOY_SH, step], what=f"deploy.sh {step}", env=env)
        finally:
            if path is not None:
                os.unlink(path)
        self.say(out.rstrip())
        return out

    def watcher_py(self, *args, what):
        """matchday_watcher.py on this machine (its reads: the starter's address)."""
        return self.run(["python3", os.path.join(HERE, "matchday_watcher.py"), *args], what=what)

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
    # The stand-in that serves past seasons' recordings beside the run's (STAND_IN_PAST_RECORDINGS).
    ("backend/matchday/stand_in/__main__.py", "STAND_IN_PAST_RECORDINGS"),
)
# What a watcher run needs of the release besides (the watcher plan's units 3 to 5): the watcher,
# its store and copy of past seasons, the conductor's controls and the watcher's line files.
WATCHER_HOLDS = (
    ("backend/src/watcher/__main__.py", None),
    ("backend/src/watcher/seed_copy.py", None),
    ("backend/src/settings.py", "ROW_STORE_RECORDS"),
    ("backend/matchday/control.py", None),
    ("backend/matchday/watcher_lines.py", None),
)


def release_holds(cmd, commit):
    """The names of what the release lacks, read from the checkout's git objects."""
    lacking = []
    holds = RELEASE_HOLDS + (WATCHER_HOLDS if cmd.args.pipeline in WATCHER_PIPELINES else ())
    for path, text in holds:
        code, out, _ = cmd.call(["git", "-C", MAIN_DIR, "show", f"{commit}:{path}"], None)
        if code != 0 or (text is not None and text not in out):
            lacking.append(path if text is None else f"{text} in {path}")
    return lacking


def step_checks(cmd):
    s, inputs = cmd.s, f"gs://{cmd.s['MATCHDAY_INPUTS_BUCKET']}"
    if cmd.args.pipeline not in PIPELINES:
        raise Stop(f"PIPELINE={cmd.args.pipeline} is not one of {', '.join(PIPELINES)}")
    recording = f"{inputs}/{s['MATCHDAY_RECORDINGS_PREFIX']}/{cmd.cfg['season']}/"
    cmd.cfg["recording"] = recording
    cmd.gcloud("storage", "ls", recording + "manifest.json", what=f"the recording {recording}manifest.json")
    past = past_recordings(s, cmd.cfg["season"])
    for location in ([] if past == "none" else past.split(",")):
        season = location.rstrip("/").rsplit("/", 1)[1]
        cmd.gcloud("storage", "ls", location + "manifest.json",
                   what=f"the past recording {location}manifest.json (make matchday-record-past SEASON={season} makes it)")
    cmd.gcloud("storage", "ls", f"{inputs}/{s['MATCHDAY_TRAFFIC_FILE']}", what="the traffic file")
    listed = cmd.gcloud("secrets", "list", "--filter=name:matchday-", "--format=value(name)").split()
    held = {n.rsplit("/", 1)[-1] for n in listed}
    r2 = [s["MATCHDAY_R2_KEY_ID_SECRET"], s["MATCHDAY_R2_SECRET_SECRET"]]
    if not set(r2) <= held:
        raise Stop("the rehearsal's R2 key is not stored (secrets " + ", ".join(sorted(set(r2) - held)) + "):"
                   " deploy.sh matchday-secrets derives it from POPCORNPENGUINS_CLOUDFLARE_API_TOKEN and stores it")
    wanted = [s["MATCHDAY_TBA_KEY_SECRET"], s["MATCHDAY_ROW_STORE_TOKEN_SECRET"]]
    if cmd.args.pipeline == "watcher-cloudflare":
        wanted.append(s["MATCHDAY_STARTER_TOKEN_SECRET"])
    others = [n for n in wanted if n not in held]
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
    # The watcher's contained run (`make matchday-local PIPELINE=watcher`) writes no such record:
    # its rules judge a stub watcher, not volume figures, so a watcher run is not held to it.
    held = os.path.join(LOCAL_ROOT, cmd.args.day, f"held-{release}.json")
    if cmd.args.pipeline == "google" and not os.path.exists(held):
        raise Stop(f"make matchday-local DAY={cmd.args.day} has not held for the release live in production"
                   f" ({release[:12]}): no {held}; run it from a checkout of that commit first")
    if cmd.args.short:
        short_checks(cmd)
    plain_vars, _ = iso.worker_bindings(iso.Context.from_command(cmd).cloudflare(), cmd.s["MATCHDAY_WORKER"])
    worker_release = plain_vars["RELEASE_COMMIT"] if "RELEASE_COMMIT" in plain_vars else "none"
    if worker_release != release:
        raise Stop(f"the rehearsal Worker is at release {worker_release}, production at {release}")
    cmd.say(f"checks: ok (release {release[:12]}, image {cmd.cfg['image'].rsplit('@', 1)[1][:19]})")


def short_held_path(cmd):
    """The short plan's held volume figures for the watcher's code at the image's commit: the
    file `python -m matchday.contained_watcher --short` writes (`held_name`), named by the git
    tree of `backend/src` at that commit."""
    code, tree, err = cmd.call(["git", "-C", MAIN_DIR, "rev-parse", f"{cmd.args.watcher_commit}:backend/src"], None)
    if code != 0:
        raise Stop(f"no backend/src at the commit {cmd.args.watcher_commit}: {err.strip()[-200:]}")
    name = f"held-short-{cmd.args.short.replace(':', '')}-{tree.strip()}.json"
    return os.path.join(LOCAL_ROOT, cmd.args.day, name)


def short_checks(cmd):
    """A short plan (the short measurement in a container) runs only the containers' watcher, at
    a commit the operator names, once the same short plan's contained run held its volume
    figures for that commit's watcher; the expected figures are kept for the run's stop rule."""
    if cmd.args.pipeline != "watcher-cloudflare":
        raise Stop("a short plan (SHORT=) measures the watcher in its containers: PIPELINE=watcher-cloudflare")
    if not cmd.args.watcher_commit:
        raise Stop("a short plan needs WATCHER_COMMIT=<full commit>, the commit the watcher's image is built at")
    held = short_held_path(cmd)
    if not os.path.exists(held):
        raise Stop(f"the short plan {cmd.args.short} has not held its volume figures for the watcher at"
                   f" {cmd.args.watcher_commit[:12]}: no {held}; run python -m matchday.contained_watcher --day"
                   f" {cmd.args.day} --short {cmd.args.short} --production … first")
    with open(held, encoding="utf-8") as f:
        cmd.cfg["expected_volume"] = json.load(f)["expected"]
    cmd.say(f"checks: the short plan {cmd.args.short} held for the watcher at {cmd.args.watcher_commit[:12]}"
            f" ({os.path.basename(held)})")


def image_commit(cmd):
    """The commit the containers' watcher image is built at and the starter names: the one the
    operator gave (`--watcher-commit`), else the release live in production."""
    return cmd.args.watcher_commit if cmd.args.watcher_commit else cmd.cfg["release"]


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
    watcher = ["--watcher"] if cmd.args.pipeline in WATCHER_PIPELINES else []
    short = ["--short", cmd.args.short] if cmd.args.short else []
    out = cmd.backend("-m", "matchday.plan", "--recording", cmd.cfg["recording"], "--day", cmd.args.day,
                      "--start", z(held), *watcher, *short, what="the plan from the recording")
    computed = json.loads(out)
    cmd.cfg.update(
        plan_text=json.dumps(computed["plan"], separators=(",", ":")),
        disturbances_text=json.dumps(computed["disturbances"], separators=(",", ":")),
        window=computed["window"], real_pace_hours=computed["real_pace_hours"])
    if watcher:
        # The stretch in which the watcher is stopped and the restart (rehearsal times).
        cmd.cfg.update(stopped=computed["stopped"], restart=computed["restart"])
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
    if cmd.args.pipeline == "watcher-cloudflare":
        prepare_cloudflare(cmd, image_commit(cmd))


def prepare_cloudflare(cmd, commit):
    """The watcher's image at `commit` (the release live in production in a run), the data
    address on the site bucket, and the starter's address and zone; the starter itself is
    deployed at `start`, with the run's plan."""
    cmd.cfg["watcher_image"] = build_watcher_image(cmd, commit)
    cmd.deploy_sh("matchday-data-address")
    cf = cmd.cloudflare()
    cmd.cfg["zone_id"] = cf.zone_id()
    cmd.cfg["starter_url"] = mw.starter_address(cf, cmd.s)


def build_watcher_image(cmd, commit):
    """The watcher's image at `commit`, pushed to the starter's repository (`deploy.sh
    watcher-image`); answers its reference with its digest."""
    out = cmd.deploy_sh("watcher-image", COMMIT=commit)
    # The reference is the build's last line; deploy.sh's `OK: watcher-image` follows it.
    refs = [line for line in out.splitlines() if line.startswith("registry.cloudflare.com/") and "@sha256:" in line]
    if len(refs) != 1:
        raise Stop(f"deploy.sh watcher-image printed no single image digest: {out.strip()[-300:]!r}")
    return refs[0]


def starter_spec(cmd, release):
    """What `deploy.sh watcher-deploy` deploys: the image and the starter's variables."""
    account = cmd.environ[iso.CF_ACCOUNT_VAR] if iso.CF_ACCOUNT_VAR in cmd.environ else ""
    if not account:
        raise Stop(f"{iso.CF_ACCOUNT_VAR} is not set (the R2 account the watcher's container writes)")
    return {"image": cmd.cfg["watcher_image"],
            "vars": mw.starter_vars(cmd.s, watcher_cfg(cmd.cfg, account, release))}


def deploy_starter(cmd, release):
    """The starter with the run's plan, then the running instance (if any) stopped, so the
    grant starts one with these settings at its next alarm: a deploy does not replace a
    running instance under the `durable_object` policy (measured Wed 2026-12-16)."""
    cmd.deploy_sh("watcher-deploy", starter_spec(cmd, release))
    status, body = restart_starter(cmd)
    if status not in (200, 409):
        raise Stop(f"the starter's restart answered {status}: {body[:200]!r}")
    cmd.say(f"starter: {'the running instance stopped' if status == 200 else 'no instance was running'};"
            " the grant starts one with this deploy's settings")


def restart_starter(cmd):
    token = cmd.run(["gcloud", f"--project={cmd.args.project}", "secrets", "versions", "access", "latest",
                     f"--secret={cmd.s['MATCHDAY_STARTER_TOKEN_SECRET']}"], what="the starter's rehearsal token")
    req = urllib.request.Request(cmd.cfg["starter_url"] + "/rehearsal/restart", data=b"", method="POST",
                                 headers={"Authorization": f"Bearer {token.strip()}", "User-Agent": iso.USER_AGENT})
    return iso.http(cmd.opener, req)


def set_holder(cmd):
    """The rehearsal Worker's holder setting for this run's pipeline (`matchday_watcher.HOLDER`)."""
    cmd.deploy_sh("matchday-holder", HOLDER=mw.HOLDER[cmd.args.pipeline])


def step_start(cmd):
    """The run's start, once the starting data is made: `start_wall` `START_AHEAD` from now, the
    run named by it, the three parts deployed again with the plan (settings only, the same image),
    and their settings read back."""
    start = (cmd.now() + START_AHEAD).replace(second=0, microsecond=0)
    cmd.cfg.update(run=run_name(cmd.args.day, start), start_wall=z(start),
                   plan_text=with_start(cmd.cfg["plan_text"], start), watcher_writes=True)
    deploy_parts(cmd)
    step_read_back(cmd)
    if cmd.args.pipeline in WATCHER_PIPELINES:
        cmd.watcher_started = True
    if cmd.args.pipeline == "watcher":
        # The plain process runs from now, its clock held at the window's start until the
        # run's start; the conductor stops it through the stretch and restarts it once.
        cmd.gcloud("run", "jobs", "execute", cmd.s["MATCHDAY_WATCHER_JOB"], f"--region={cmd.args.region}",
                   "--async", what=f"the job {cmd.s['MATCHDAY_WATCHER_JOB']}")
    elif cmd.args.pipeline == "watcher-cloudflare":
        deploy_starter(cmd, image_commit(cmd))
    cmd.say(f"start: run {cmd.cfg['run']}, the rehearsal clock moves from {z(start)},"
            f" plan {plan_hash(cmd.cfg['plan_text'])}")


def step_day(cmd):
    """The conductor's run, refused when its start has already passed: a late start would send
    every overdue tick and request at once and judge a day that was not rehearsed."""
    start = datetime.fromisoformat(cmd.cfg["start_wall"].replace("Z", "+00:00"))
    if cmd.now() >= start:
        raise Stop(f"the run's start {cmd.cfg['start_wall']} has passed before the day began; start again")
    if cmd.args.short:
        short_day(cmd)
        return
    cmd.execute(cmd.s["MATCHDAY_CONDUCTOR_JOB"], *conductor_day_args(cmd.s, cmd.cfg))


# A short measurement ends this long after its real pace (backend `matchday.plan.SHORT_AFTER`).
SHORT_AFTER = timedelta(minutes=3)


def wall_at(plan_text, rehearsal):
    """The wall time at which the plan's rehearsal clock reads `rehearsal` (as `src.clock.wall_time`;
    the rig runs on the standard library alone)."""
    plan = json.loads(plan_text)
    wall = datetime.fromisoformat(plan["start_wall"].replace("Z", "+00:00"))
    for seg in plan["segments"]:
        lo, hi = (datetime.fromisoformat(seg[k].replace("Z", "+00:00")) for k in ("from", "to"))
        if lo <= rehearsal <= hi:
            return wall + (rehearsal - lo) / seg["rate"]
        wall += (hi - lo) / seg["rate"]
    raise Stop(f"{z(rehearsal)} is outside the plan")


def short_end(cmd):
    """The short measurement's end on the wall clock: `SHORT_AFTER` past the real pace."""
    real_end = datetime.fromisoformat(cmd.cfg["real_pace_hours"][1].replace("Z", "+00:00"))
    return wall_at(cmd.cfg["plan_text"], real_end) + SHORT_AFTER


def short_day(cmd):
    """A short measurement's day: the conductor run as for a day, then its execution cancelled at
    the measurement's end (`short_end`), so neither the conductor nor the plan's fast tail runs
    longer than the measurement needs. The command's end cancels it too when the run stops
    before (`run_steps`)."""
    job = cmd.s["MATCHDAY_CONDUCTOR_JOB"]
    cmd.gcloud("run", "jobs", "execute", job, f"--region={cmd.args.region}", "--async",
               f"--args={','.join(conductor_day_args(cmd.s, cmd.cfg))}", what=f"the job {job}")
    name = cmd.gcloud("run", "jobs", "executions", "list", f"--job={job}", f"--region={cmd.args.region}",
                      "--sort-by=~metadata.creationTimestamp", "--limit=1", "--format=value(metadata.name)",
                      what=f"the job {job}'s newest execution").strip()
    if not name.startswith(job + "-"):
        raise Stop(f"no execution of {job} read: {name!r}")
    cmd.cfg["conductor_execution"] = name
    end = short_end(cmd)
    cmd.say(f"day: the conductor's execution {name} runs until the short measurement's end, {z(end)}")
    while cmd.now() < end:
        cmd.sleep(min(60.0, (end - cmd.now()).total_seconds()))
    cancel_conductor(cmd)


def cancel_conductor(cmd):
    """The short measurement's conductor execution cancelled, once."""
    if "conductor_execution" not in cmd.cfg:
        return
    name = cmd.cfg.pop("conductor_execution")
    cmd.gcloud("run", "jobs", "executions", "cancel", name, f"--region={cmd.args.region}", "--quiet",
               what=f"the cancel of the execution {name}")
    cmd.say(f"day: the conductor's execution {name} cancelled at the short measurement's end")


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
    """Emptied, past seasons copied, the morning built by the tick, the row store filled to it;
    for a watcher run also the watcher's copy of past seasons. The rehearsal Worker takes no
    holder through the fill (which sends none), then the run's pipeline's holder setting.
    First, whatever the pipeline, any watcher an earlier run left is stopped (review H3), so
    nothing writes into the buckets and row store while they are emptied and filled."""
    cmd.deploy_sh("matchday-watcher-stop")
    cmd.deploy_sh("watcher-remove")
    cmd.deploy_sh("matchday-holder", HOLDER="none")
    cmd.execute(cmd.s["MATCHDAY_SETUP_JOB"], *setup_args(cmd.s, cmd.cfg))
    # The setup emptied the row store's records but not the row store: its seasons without
    # tables and its teams are emptied too before the morning's first call, so the morning's
    # checks meet a row store that agrees with its records (the fill could not: before the
    # morning the current season has no tables for it to reconcile).
    cmd.execute(cmd.s["MATCHDAY_FILL_JOB"], *EMPTY_ARGS)
    cmd.execute(cmd.s["MATCHDAY_CONDUCTOR_JOB"], *conductor_morning_args(cmd.cfg))
    cmd.execute(cmd.s["MATCHDAY_FILL_JOB"], *FILL_ARGS)
    if cmd.args.pipeline in WATCHER_PIPELINES:
        cmd.execute(cmd.s["MATCHDAY_FILL_JOB"], *SEED_COPY_ARGS)
    set_holder(cmd)
    cmd.say("starting data: emptied, past seasons copied, the morning built, the row store equal"
            + (", the watcher's past seasons copied" if cmd.args.pipeline in WATCHER_PIPELINES else ""))


def stop_watcher(cmd):
    """What a watcher run started, stopped: the plain process's running executions cancelled
    (`deploy.sh matchday-watcher-stop`), or the starter and its container application removed
    (`deploy.sh watcher-remove`); each leaves nothing running or billing and does nothing when
    there is nothing to stop."""
    if cmd.args.pipeline == "watcher":
        cmd.deploy_sh("matchday-watcher-stop")
    elif cmd.args.pipeline == "watcher-cloudflare":
        cmd.deploy_sh("watcher-remove")


def step_watcher_stop(cmd):
    """After the day, the watcher stopped before the reference is made: what it published is
    then what the comparison and the report judge. The jobs then take WATCHER_RUNS=none again
    (`watcher_writes`), so the reference publish, the tick's, is not refused; a short
    measurement makes no reference and deploys nothing."""
    if cmd.args.pipeline in WATCHER_PIPELINES:
        stop_watcher(cmd)
        cmd.cfg["watcher_writes"] = False
        if not cmd.args.short:
            cmd.deploy_sh("matchday-jobs", jobs_spec(cmd.revision, cmd.s, cmd.cfg))
        cmd.say("watcher stop: the watcher stopped")


def reference_args(s, cfg):
    return ["-m", "matchday.reference", "--run", cfg["run"], "--inputs", s["MATCHDAY_INPUTS_BUCKET"],
            "--season", str(cfg["season"])]


def step_reference(cmd):
    """A watcher run's reference (`matchday.reference`): the rehearsal's Google bucket put back
    to the morning's start (the setup job, `--google-only`, which leaves the R2 buckets as the
    watcher wrote them), then the tick's whole-season publish of the stand-in's final answers
    into it, its files kept in memory and compared with the watcher's
    (`runs/{run}/prepared_files.txt`); the comparison then holds the row store to its tables.
    Files that differ do not stop the command: the report fails rule 4 naming them."""
    if cmd.args.pipeline not in WATCHER_PIPELINES:
        return
    if cmd.args.short:
        cmd.say("reference: not made; a short measurement ends before its plan's end, where the reference publish"
                " is computed (rule 4 has no verdict)")
        return
    cmd.execute(cmd.s["MATCHDAY_SETUP_JOB"], *setup_args(cmd.s, cmd.cfg), "--google-only")
    job = cmd.s["MATCHDAY_FILL_JOB"]
    args = reference_args(cmd.s, cmd.cfg)
    code, _, err = cmd.call(["gcloud", f"--project={cmd.args.project}", "run", "jobs", "execute", job,
                             f"--region={cmd.args.region}", "--wait", f"--args={','.join(args)}"], None)
    if code != 0:
        cmd.say(f"reference: the job {job} ended with exit {code} ({err.strip()[-200:]});"
                " the report judges rule 4 from what it wrote")
    else:
        cmd.say("reference: the watcher's prepared files equal the reference publish's")


def step_comparison(cmd):
    """The comparison writes its lines to `runs/{run}/comparison.txt`, which the report judges
    (rule 4). A table not equal ends the job with exit 1; the command goes on to the report,
    which fails rule 4 naming the table, and a comparison that wrote nothing is too little
    evidence there."""
    if cmd.args.short:
        cmd.say("comparison: not made; it holds the row store to the reference publish, which a short measurement"
                " does not make")
        return
    job = cmd.s["MATCHDAY_FILL_JOB"]
    args = comparison_args(cmd.s, cmd.cfg)
    code, _, err = cmd.call(["gcloud", f"--project={cmd.args.project}", "run", "jobs", "execute", job,
                             f"--region={cmd.args.region}", "--wait", f"--args={','.join(args)}"], None)
    if code != 0:
        cmd.say(f"comparison: the job {job} ended with exit {code} ({err.strip()[-200:]});"
                " the report judges rule 4 from what it wrote")
    else:
        cmd.say("comparison: the row store equals the pipeline's tables")


def step_watcher_lines(cmd):
    """A watcher run's `seen.jsonl` and `written.jsonl`, copied from the private bucket into the
    run's observations (`python -m matchday.watcher_lines`, as the fill job), which the report's
    rule 1 reads; nothing for the tick's run."""
    if cmd.args.pipeline not in WATCHER_PIPELINES:
        return
    cmd.execute(cmd.s["MATCHDAY_FILL_JOB"], *watcher_lines_args(cmd.s, cmd.cfg))
    cmd.say("watcher lines: seen.jsonl and written.jsonl copied into the run")


def step_report(cmd):
    out = cmd.backend("-m", "matchday.report", "--run", cmd.cfg["run"],
                      "--inputs", f"gs://{cmd.s['MATCHDAY_INPUTS_BUCKET']}",
                      "--sentry-project", cmd.s["MATCHDAY_SENTRY_PROJECT"], what="the report (its verdict)")
    cmd.say(out.rstrip())


STEPS = (("checks", step_checks), ("isolation", step_isolation), ("plan", step_plan), ("deploy", step_deploy),
         ("read-back", step_read_back), ("starting data", step_starting_data), ("start", step_start),
         ("day", step_day), ("watcher stop", step_watcher_stop), ("reference", step_reference),
         ("comparison", step_comparison), ("watcher lines", step_watcher_lines), ("report", step_report))


# `make matchday-watcher DAY=… COMMIT=…`: the rehearsal's watcher in its containers deployed
# alone, to prove the deploy and `/ready` through the starter, with no run: the plan held at the
# window's start (a watch day), the stand-in already deployed by an earlier run.
def step_watcher_checks(cmd):
    if cmd.args.pipeline != "watcher-cloudflare":
        raise Stop("--watcher-only deploys PIPELINE=watcher-cloudflare only")
    s, inputs = cmd.s, f"gs://{cmd.s['MATCHDAY_INPUTS_BUCKET']}"
    cmd.cfg["recording"] = f"{inputs}/{s['MATCHDAY_RECORDINGS_PREFIX']}/{cmd.cfg['season']}/"
    listed = cmd.gcloud("secrets", "list", "--filter=name:matchday-", "--format=value(name)").split()
    held = {n.rsplit("/", 1)[-1] for n in listed}
    wanted = [s[n] for n in ("MATCHDAY_TBA_KEY_SECRET", "MATCHDAY_ROW_STORE_TOKEN_SECRET", "MATCHDAY_R2_KEY_ID_SECRET",
                             "MATCHDAY_R2_SECRET_SECRET", "MATCHDAY_STARTER_TOKEN_SECRET")]
    absent = [n for n in wanted if n not in held]
    if absent:
        raise Stop(f"secret(s) {', '.join(absent)} absent (deploy.sh matchday-secrets; make matchday-token)")
    cmd.cfg["stand_in_url"] = cmd.service_url(s["MATCHDAY_STAND_IN_SERVICE"])
    cmd.say(f"checks: ok (watcher at {cmd.args.watcher_commit[:12]}, stand-in {cmd.cfg['stand_in_url']})")


def step_watcher_deploy(cmd):
    """The image, the data address and the starter; the command's end removes the starter
    and its container application again, once `/ready` is proven or not."""
    cmd.watcher_started = True
    prepare_cloudflare(cmd, cmd.args.watcher_commit)
    deploy_starter(cmd, cmd.args.watcher_commit)


def step_watcher_ready(cmd):
    cmd.deploy_sh("watcher-ready", READY_BOUND_S=str(READY_BOUND_S))


WATCHER_ONLY_STEPS = (("checks", step_watcher_checks), ("plan", step_plan), ("deploy", step_watcher_deploy),
                      ("ready", step_watcher_ready))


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
        # Whatever the outcome, an interruption (SIGINT, SIGTERM: `main`) included: the
        # stand-in scaled to zero, and what a watcher run started stopped, each tried even when
        # the other fails.
        try:
            try:
                # A short measurement stopped before its end: its conductor's execution too.
                cancel_conductor(cmd)
            finally:
                if cmd.deployed:
                    scale_down(cmd)
        finally:
            if cmd.watcher_started:
                stop_watcher(cmd)
                cmd.say("matchday: what the run started of the watcher is stopped")
    cmd.say("matchday: done")
    return 0


def unbuffered_output():
    """Each line written as it is printed. Make's output is a pipe (into the operator's log), and
    Python holds a pipe's output in blocks until the process ends: the first run's log stayed
    empty for the whole ten-hour day."""
    sys.stdout.reconfigure(line_buffering=True)
    sys.stderr.reconfigure(line_buffering=True)


def stop_on_sigterm():
    """SIGTERM (a terminal closed, a job killed) ends the command through `run_steps`' cleanup,
    as SIGINT does, instead of killing it where it stands."""
    def terminated(signum, frame):
        sys.exit("matchday: interrupted (SIGTERM)")
    signal.signal(signal.SIGTERM, terminated)


def main(argv=None):
    unbuffered_output()
    stop_on_sigterm()
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--day", required=True)
    ap.add_argument("--pipeline", required=True)
    ap.add_argument("--project", required=True)
    ap.add_argument("--region", required=True)
    ap.add_argument("--production-service", required=True)
    ap.add_argument("--production-bucket", default="statbotics-staging-site")
    ap.add_argument("--watcher-only", action="store_true",
                    help="deploy the rehearsal's watcher in its containers alone and wait for it to be ready; no run")
    ap.add_argument("--watcher-commit", help="the full commit the containers' watcher image is built from (with"
                                             " --watcher-only, or a watcher-cloudflare run; else the release)")
    ap.add_argument("--short", help="a short plan (matchday.plan.short_segments: busy, or a UTC time) for the short"
                                    " measurement in a container")
    args = ap.parse_args(argv)
    cmd = Command(args, iso.settings(), iso.subprocess_call, lambda: datetime.now(timezone.utc))
    if args.watcher_only:
        if not args.watcher_commit:
            sys.exit("matchday: --watcher-only needs --watcher-commit")
        return run_steps(cmd, WATCHER_ONLY_STEPS)
    return run_steps(cmd)


if __name__ == "__main__":
    sys.exit(main())

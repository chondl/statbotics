"""The match-day rehearsal's resources and command, against fakes (unit I of
docs/superpowers/plans/2026-12-21-match-day-rehearsal-plan.md): matchday.env, the deploy.sh
steps `matchday-*` against a fake `gcloud`, the isolation check against fake Google, R2,
Cloudflare and row store answers, the services' specification from a live revision, and the
command's order. Nothing here reaches Google, Cloudflare, Sentry or the network.

The fakes, and what they rest on:

SEEN: the live revision's shape (`spec.containers[0].env` with `value` or
`valueFrom.secretKeyRef`, `resources.limits`, `timeoutSeconds`, `containerConcurrency`, the
autoscaling annotations): settings_check.py and the ship have read the service's description.
SEEN Tue 2026-12-22: the R2 key derived from the rig's Cloudflare token is the key production's
pipeline holds, and it writes the rehearsal's R2 buckets (matchday_isolation.py's docstring).
BELIEVED (documentation, first checked by the first run of `make matchday-isolation`):
`status.imageDigest` on a revision; a job's description nesting its container under
`spec.template.spec.template.spec`; Google's `testIamPermissions` leaving `permissions` out
when none is granted; Cloudflare's custom domain list and script settings shapes
(matchday_isolation.py's docstring). The R2 guards' own lines are backend
`python -m matchday.isolation`'s, which backend/tests/test_matchday_isolation.py runs for real.
"""
import copy
import hashlib
import inspect
import io
import json
import os
import re
import select
import signal
import subprocess
import sys
import tarfile
import tempfile
import unittest
import urllib.error
import urllib.parse
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import matchday_command as mc
import matchday_isolation as iso

HERE = Path(__file__).resolve().parent
DEPLOY_SH = HERE / "deploy.sh"
MATCHDAY_ENV = Path(iso.MATCHDAY_ENV)
PROJECT = "statbotics-staging"
DIGEST = "us-central1-docker.pkg.dev/statbotics-staging/statbotics/statbotics-api@sha256:" + "a" * 64
MATCHDAY_DSN = "https://k@o1.ingest.us.sentry.io/4500000000000009"
NOW = datetime(2027, 1, 5, 15, 40, tzinfo=timezone.utc)

# What production names (ship.env, deploy.sh's defaults, the Makefile): no rehearsal name may
# equal one.
PRODUCTION_NAMES = {
    "statbotics-staging-site", "statbotics-site", "statbotics-private", "statbotics-api", "statbotics-seed",
    "statbotics-proxy", "statbotics-api-worker", "statbotics-blob-proxy", "statbotics-server", "statbotics-pages",
    "api-statbotics.popcornpenguins.com", "api-test-statbotics.popcornpenguins.com",
    "api-route-test-statbotics.popcornpenguins.com", "statbotics.popcornpenguins.com",
    "api-statbotics.iterativerefinement.com", "statbotics.iterativerefinement.com",
    "data-statbotics.popcornpenguins.com", "tba-auth-key", "r2-access-key-id", "r2-secret-access-key",
    "row-store-token", "copy-token", "location-tables",
}


def settings():
    s = iso.read_env(MATCHDAY_ENV)
    s.update({"MATCHDAY_ADDRESS": "api-matchday-statbotics.popcornpenguins.com",
              "MATCHDAY_WORKER": "statbotics-api-worker-matchday", "SENTRY_DSN_MATCHDAY": MATCHDAY_DSN,
              "LIMITS_ACT": "0", "TEST_ADDRESS": "api-test-statbotics.popcornpenguins.com",
              "ROW_STORE_SEND_BUDGET_S_API_WORKER": "30",
              "ROW_STORE_URL": "https://api-test-statbotics.popcornpenguins.com",
              "SENTRY_DSN_SERVER": "https://k@o1.ingest.us.sentry.io/4500000000000001"})
    return s


def guard_lines(ctx_like=None, spoil=None):
    """What a release's `python -m matchday.isolation` prints when every guard holds: one line
    per check of iso.guard_checks, the rehearsal's own buckets opened, the verdict."""
    ctx = ctx_like or SimpleNamespace(production_r2_bucket=iso.PRODUCTION_R2_BUCKET,
                                      production_r2_private_bucket=iso.PRODUCTION_R2_PRIVATE_BUCKET)
    lines = [f"{c}: refused before any network call" for c in iso.guard_checks(ctx)]
    lines += [f"R2 opener {o} with statbotics-matchday-site: opened, no network call" for o in iso.R2_OPENERS]
    if spoil:
        lines[spoil] = lines[spoil].split(":")[0] + ": NOT REFUSED (opened)"
        return "\n".join(lines + [f"matchday-r2-guards: failed ({lines[spoil].split(':')[0]})"]) + "\n", 1
    return "\n".join(lines + ["matchday-r2-guards: ok"]) + "\n", 0


def revision(extra_env=(), annotations=None):
    env = [{"name": "PROD", "value": "True"}, {"name": "GCS_BUCKET", "value": "statbotics-staging-site"},
           {"name": "R2_ACCOUNT_ID", "value": "acct"}, {"name": "R2_BUCKET", "value": "statbotics-site"},
           {"name": "R2_PRIVATE_BUCKET", "value": "statbotics-private"},
           {"name": "ROW_STORE_URL", "value": "https://api-test-statbotics.popcornpenguins.com"},
           {"name": "BACKEND_URL", "value": "https://statbotics-api-x-uc.a.run.app"},
           {"name": "SENTRY_DSN", "value": "https://k@o1.ingest.us.sentry.io/1"},
           {"name": "RELEASE_COMMIT", "value": "c" * 40}, {"name": "ROW_STORE_BATCH_ROWS", "value": "500"},
           {"name": "TBA_AUTH_KEY", "valueFrom": {"secretKeyRef": {"name": "tba-auth-key", "key": "latest"}}},
           {"name": "R2_ACCESS_KEY_ID", "valueFrom": {"secretKeyRef": {"name": "r2-access-key-id", "key": "latest"}}},
           {"name": "R2_SECRET_ACCESS_KEY",
            "valueFrom": {"secretKeyRef": {"name": "r2-secret-access-key", "key": "latest"}}},
           {"name": "ROW_STORE_TOKEN", "valueFrom": {"secretKeyRef": {"name": "row-store-token", "key": "latest"}}},
           *extra_env]
    return {"metadata": {"name": "statbotics-api-00412-abc",
                         "annotations": annotations if annotations is not None else {
                             "autoscaling.knative.dev/maxScale": "2",
                             "run.googleapis.com/cpu-throttling": "false"}},
            "spec": {"containerConcurrency": 80, "timeoutSeconds": 3600, "serviceAccountName": "x-compute@d",
                     "containers": [{"image": "…:latest", "env": env,
                                     "resources": {"limits": {"cpu": "2", "memory": "8Gi"}}}]},
            "status": {"imageDigest": DIGEST}}


def config(**extra):
    plan = '{"start_wall":"2027-01-05T16:00:00Z","segments":[]}'
    cfg = {"project": PROJECT, "region": "us-central1", "day": "2026-03-21", "season": 2026, "run": "r",
           "plan_text": plan, "disturbances_text": '{"seed":1}', "image": DIGEST, "release": "c" * 40,
           "recording": "gs://statbotics-matchday-inputs/recordings/2026/",
           "production_bucket": "statbotics-staging-site",
           "stand_in_url": "https://statbotics-matchday-tba-x-uc.a.run.app",
           "pipeline_url": "https://statbotics-matchday-x-uc.a.run.app", "watcher_writes": False}
    cfg.update(extra)
    return cfg


class MatchdayEnvTest(unittest.TestCase):
    def test_matchday_env_names_nothing_of_production(self):
        s = iso.read_env(MATCHDAY_ENV)
        names = {k: v for k, v in s.items() if not k.startswith(("MATCHDAY_SLOW", "MATCHDAY_CLUMP",
                                                                  "MATCHDAY_CORRECTIONS"))}
        for key, value in names.items():
            self.assertNotIn(value, PRODUCTION_NAMES, key)
            for name in PRODUCTION_NAMES:  # nor a production name as a path inside a value
                self.assertFalse(value.startswith(name + "/"), key)
        # Every resource the rehearsal creates is named as its own, which deploy.sh's steps
        # also require (matchday_name).
        for key in ("MATCHDAY_GCS_BUCKET", "MATCHDAY_R2_BUCKET", "MATCHDAY_R2_PRIVATE_BUCKET",
                    "MATCHDAY_INPUTS_BUCKET", "MATCHDAY_STAND_IN_SERVICE", "MATCHDAY_PIPELINE_SERVICE",
                    "MATCHDAY_CONDUCTOR_JOB", "MATCHDAY_SETUP_JOB", "MATCHDAY_FILL_JOB", "MATCHDAY_ACCOUNT",
                    "MATCHDAY_SETUP_ACCOUNT", "MATCHDAY_SENTRY_PROJECT", "MATCHDAY_TBA_KEY_SECRET",
                    "MATCHDAY_ROW_STORE_TOKEN_SECRET", "MATCHDAY_R2_KEY_ID_SECRET", "MATCHDAY_R2_SECRET_SECRET"):
            self.assertRegex(s[key], r"^(statbotics-matchday(-.*)?|matchday-.*)$", key)
        ship = iso.read_env(HERE / "ship.env")
        for key in ("MATCHDAY_ADDRESS", "MATCHDAY_WORKER"):
            if key in ship:  # written by the rehearsal Worker's unit
                self.assertNotIn(ship[key], PRODUCTION_NAMES, key)

    def test_the_guard_s_row_store_and_sentry_project_are_ship_env_s(self):
        # The pipeline's isolation guard reads matchday.env (the image holds it, not ship.env):
        # its row store address and Sentry project must be the ones the rehearsal is deployed with.
        s, ship = iso.read_env(MATCHDAY_ENV), iso.read_env(HERE / "ship.env")
        self.assertEqual(s["MATCHDAY_ROW_STORE_URL"], "https://" + ship["MATCHDAY_ADDRESS"])
        self.assertEqual(s["MATCHDAY_SENTRY_PROJECT_ID"], iso.dsn_project(ship["SENTRY_DSN_MATCHDAY"]))
        self.assertNotEqual(s["MATCHDAY_ROW_STORE_URL"], ship["ROW_STORE_URL"])
        for production in ("SENTRY_DSN_SERVER", "SENTRY_DSN_PAGES"):
            self.assertNotEqual(s["MATCHDAY_SENTRY_PROJECT_ID"], iso.dsn_project(ship[production]))


class ServicesTest(unittest.TestCase):
    def test_every_part_holding_the_r2_key_is_a_rehearsal_process(self):
        # The R2 key is the account's: a part holding it is kept from production's buckets by the
        # pipeline's guards, which act in a process given a rehearsal setting. So each part given
        # the R2 key is given one, and none is given a production secret.
        s, cfg = settings(), config()
        parts = mc.services_spec(revision(), s, cfg)["services"] + mc.jobs_spec(revision(), s, cfg)["jobs"]
        holders = [p for p in parts if "R2_ACCESS_KEY_ID" in p["secrets"]]
        self.assertEqual([p["name"] for p in holders],
                         ["statbotics-matchday", "statbotics-matchday-setup", "statbotics-matchday-fill"])
        for part in holders:
            self.assertTrue({"CLOCK_PLAN", "CURRENT_SEASON", "TBA_URL"} & set(part["env"]), part["name"])
            self.assertEqual(part["secrets"]["R2_ACCESS_KEY_ID"], "matchday-r2-access-key-id:latest")
            self.assertEqual(part["secrets"]["R2_SECRET_ACCESS_KEY"], "matchday-r2-secret-access-key:latest")
            for setting, own in (("GCS_BUCKET", "MATCHDAY_GCS_BUCKET"), ("R2_BUCKET", "MATCHDAY_R2_BUCKET"),
                                 ("R2_PRIVATE_BUCKET", "MATCHDAY_R2_PRIVATE_BUCKET"),
                                 ("ROW_STORE_URL", "MATCHDAY_ROW_STORE_URL")):
                if setting in part["env"]:
                    self.assertEqual(part["env"][setting], s[own], (part["name"], setting))

    def test_the_release_must_hold_the_guards(self):
        held = {(path, text) for path, text in mc.RELEASE_HOLDS}
        for need in (("backend/src/settings.py", "def rehearsal_problems("),
                     ("backend/src/constants.py", "settings.refuse_outside_the_rehearsal()"),
                     ("backend/src/google/site_store.py", "settings.rehearsal_r2_bucket(bucket)"),
                     ("backend/matchday/isolation.py", None)):
            self.assertIn(need, held)
        # Each text is in this checkout's file, so a release of this code holds it.
        for path, text in mc.RELEASE_HOLDS:
            if text is not None:
                self.assertIn(text, (Path(mc.MAIN_DIR) / path).read_text(), path)

    def test_services_use_live_digest_flags_and_settings(self):
        s = settings()
        spec = mc.services_spec(revision(), s, config())
        self.assertEqual(spec["image"], DIGEST)
        stand_in, pipeline = spec["services"]
        self.assertEqual((stand_in["name"], pipeline["name"]), ("statbotics-matchday-tba", "statbotics-matchday"))
        account = f"--service-account=statbotics-matchday@{PROJECT}.iam.gserviceaccount.com"
        self.assertEqual(pipeline["flags"], [
            "--cpu=2", "--memory=8Gi", "--timeout=3600", "--concurrency=80", "--min-instances=0",
            "--max-instances=2", "--no-cpu-throttling", "--no-cpu-boost", "--allow-unauthenticated", account])
        # Every setting of the live revision but the design's table, and the table's values.
        env, secrets = mc.pipeline_settings(revision(), s, config())
        self.assertEqual(env, {
            "PROD": "True", "R2_ACCOUNT_ID": "acct", "RELEASE_COMMIT": "c" * 40, "ROW_STORE_BATCH_ROWS": "500",
            "GCS_BUCKET": "statbotics-matchday", "R2_BUCKET": "statbotics-matchday-site",
            "R2_PRIVATE_BUCKET": "statbotics-matchday-private",
            "TBA_URL": "https://statbotics-matchday-tba-x-uc.a.run.app/api/v3/",
            "ROW_STORE_URL": "https://api-matchday-statbotics.popcornpenguins.com",
            "BACKEND_URL": "https://statbotics-matchday-x-uc.a.run.app", "SENTRY_DSN": MATCHDAY_DSN,
            "CURRENT_SEASON": "2026", "CLOCK_PLAN": config()["plan_text"], "ROW_STORE_SEND_BUDGET_S": "30",
            "ROW_STORE_RECORDS": "google", "WATCHER_RUNS": "none", "SEASON_WIDE_FIELDS": "left_out"})
        # A watcher pipeline's server judges the watcher's sources where that watcher runs, from
        # the start to the watcher's stop; before (the starting data) and after (the reference)
        # the tick writes the rehearsal's data, and under `starter` every writing route and job
        # entry refuses (409 watcher-writes: the morning's ticks, Fri 2026-12-25).
        for pipeline_name, runs in (("watcher", "plain"), ("watcher-cloudflare", "starter")):
            writing = {**config(), "pipeline": pipeline_name, "watcher_writes": True}
            self.assertEqual(mc.pipeline_settings(revision(), s, writing)[0]["WATCHER_RUNS"], runs)
            tick = {**config(), "pipeline": pipeline_name}
            self.assertEqual(mc.pipeline_settings(revision(), s, tick)[0]["WATCHER_RUNS"], "none")
            fill = [j for j in mc.jobs_spec(revision(), s, tick)["jobs"] if j["name"] == "statbotics-matchday-fill"][0]
            self.assertEqual(fill["env"]["WATCHER_RUNS"], "none")
        self.assertEqual(secrets, {
            "TBA_AUTH_KEY": "matchday-tba-key:latest", "R2_ACCESS_KEY_ID": "matchday-r2-access-key-id:latest",
            "R2_SECRET_ACCESS_KEY": "matchday-r2-secret-access-key:latest",
            "ROW_STORE_TOKEN": "matchday-row-store-token:latest"})
        # The deployed service starts with both its addresses (its settings check needs BACKEND_URL).
        self.assertEqual(pipeline["env"], env)
        # The flags follow production's: another revision, other flags.
        other = mc.revision_flags(revision(annotations={"autoscaling.knative.dev/maxScale": "4",
                                                        "autoscaling.knative.dev/minScale": "1",
                                                        "run.googleapis.com/startup-cpu-boost": "true"}))
        self.assertIn("--max-instances=4", other)
        self.assertIn("--min-instances=1", other)
        self.assertIn("--cpu-throttling", other)
        self.assertIn("--cpu-boost", other)

    def test_the_stand_in_is_given_the_past_recordings_matchday_env_names(self):
        # matchday.env's MATCHDAY_PAST_SEASONS, each season's recording in the rehearsal bucket's
        # recordings/ (backend matchday.record_past writes them there), or `none`.
        s, cfg = settings(), config()
        self.assertEqual(s["MATCHDAY_PAST_SEASONS"], "2025")
        stand_in = mc.stand_in_spec(revision(), s, cfg)
        self.assertEqual(stand_in["env"]["STAND_IN_PAST_RECORDINGS"], "gs://statbotics-matchday/recordings/2025/")
        self.assertEqual(stand_in["env"]["STAND_IN_RECORDING"], cfg["recording"])
        self.assertEqual(mc.past_recordings({**s, "MATCHDAY_PAST_SEASONS": "none"}, 2026), "none")
        self.assertEqual(mc.past_recordings({**s, "MATCHDAY_PAST_SEASONS": "2024,2025"}, 2026),
                         "gs://statbotics-matchday/recordings/2024/,gs://statbotics-matchday/recordings/2025/")
        for bad in ("", "2026", "2027", "25", "2025,", "none,2025"):
            with self.assertRaisesRegex(mc.Stop, "MATCHDAY_PAST_SEASONS"):
                mc.past_recordings({**s, "MATCHDAY_PAST_SEASONS": bad}, 2026)
        # The stand-in's past recordings are read by the running parts' account, never from the
        # inputs bucket (read-only for the past-season recorder) nor production's bucket.
        self.assertFalse(stand_in["env"]["STAND_IN_PAST_RECORDINGS"].startswith(
            ("gs://" + s["MATCHDAY_INPUTS_BUCKET"] + "/", "gs://statbotics-staging-site/")))

    def test_the_release_must_hold_the_two_season_stand_in(self):
        self.assertIn(("backend/matchday/stand_in/__main__.py", "STAND_IN_PAST_RECORDINGS"), mc.RELEASE_HOLDS)

    def test_the_read_back_names_a_stand_in_given_other_past_recordings(self):
        s, cfg = settings(), config()
        part = mc.stand_in_spec(revision(), s, cfg)
        account = [f for f in part["flags"] if f.startswith("--service-account=")][0].split("=", 1)[1]
        same = iso.part_differences(dict(part["env"]), dict(part["secrets"]), account, part, s, cfg)
        self.assertEqual(same, [])
        for plain in ({**part["env"], "STAND_IN_PAST_RECORDINGS": "none"},
                      {k: v for k, v in part["env"].items() if k != "STAND_IN_PAST_RECORDINGS"}):
            differs = iso.part_differences(plain, dict(part["secrets"]), account, part, s, cfg)
            self.assertEqual(differs, ["STAND_IN_PAST_RECORDINGS"])

    def test_a_production_secret_the_table_does_not_name_stops_it(self):
        extra = [{"name": "COPY_TOKEN", "valueFrom": {"secretKeyRef": {"name": "copy-token", "key": "1"}}}]
        with self.assertRaisesRegex(mc.Stop, "COPY_TOKEN"):
            mc.services_spec(revision(extra), settings(), config())

    def test_a_revision_without_a_digest_stops_it(self):
        rev = revision()
        rev["status"] = {}
        with self.assertRaisesRegex(mc.Stop, "no image digest"):
            mc.image_digest(rev)

    def test_jobs_run_the_same_image_under_the_rehearsal_s_accounts(self):
        s = settings()
        spec = mc.jobs_spec(revision(), s, config())
        names = [j["name"] for j in spec["jobs"]]
        self.assertEqual(names, ["statbotics-matchday-run", "statbotics-matchday-setup", "statbotics-matchday-fill"])
        conductor, setup, fill = spec["jobs"]
        self.assertIn(f"--service-account=statbotics-matchday-setup@{PROJECT}.iam.gserviceaccount.com", setup["flags"])
        self.assertEqual(setup["env"], {"PROD": "True", "GCS_BUCKET": "statbotics-matchday", "R2_ACCOUNT_ID": "acct",
                                        "CURRENT_SEASON": "2026"})
        self.assertEqual(fill["env"], mc.pipeline_settings(revision(), s, config())[0])
        for job in spec["jobs"]:
            self.assertTrue(all(v.startswith("matchday-") for v in job["secrets"].values()), job["name"])
        self.assertIn("--command=python,-m,matchday.conductor", conductor["flags"])
        self.assertEqual(set(conductor["env"]), {"CLOCK_PLAN", "STAND_IN_DISTURBANCES"})
        self.assertEqual(set(conductor["secrets"]), {"ROW_STORE_TOKEN"})

    def test_each_job_s_arguments_are_its_module_s(self):
        # The arguments each execution gives, the flags of the backend modules' own parsers
        # (matchday.setup, matchday.conductor's `morning` and `run`, matchday.compare).
        s, cfg = settings(), config(pipeline="google")
        self.assertEqual(mc.setup_args(s, cfg), ["--production", "statbotics-staging-site",
                                                 "--rehearsal", "statbotics-matchday",
                                                 "--site", "statbotics-matchday-site",
                                                 "--private", "statbotics-matchday-private",
                                                 "--pipeline", "google"])
        self.assertEqual(mc.conductor_morning_args(cfg)[:2], ["morning", "--pipeline-url"])
        day = mc.conductor_day_args(s, cfg)
        self.assertEqual(day[0], "run")
        flags = dict(zip(day[1::2], day[2::2]))
        self.assertEqual(set(flags), {"--run", "--day", "--address", "--pipeline", "--pipeline-url", "--stand-in",
                                      "--recording", "--inputs", "--traffic", "--multiplier", "--release"})
        self.assertEqual(mc.comparison_args(s, cfg)[:2], ["-m", "matchday.compare"])
        self.assertEqual(mc.FILL_ARGS, ["-m", "src.row_store.fill"])


# --------------------------------------------------------------------------- the isolation check
class World:
    """Google, Cloudflare, the two row store addresses, git and the release's guard module,
    answering as the state says. The healthy world: every forbidden write refused."""

    def __init__(self):
        s = settings()
        self.google_granted = []
        self.google_status = 200
        self.may_impersonate = True
        self.guards = guard_lines()  # (stdout, exit status) of the release's matchday.isolation
        self.guards_err = ""
        self.archive_status = 0
        self.live_env = [{"name": "RELEASE_COMMIT", "value": "d" * 40}]
        self.runs = []  # every git and uv command
        self.test_meta = 401
        self.matchday_meta = 200
        self.domains = [{"hostname": s["MATCHDAY_ADDRESS"], "service": s["MATCHDAY_WORKER"]}]
        self.bindings = [{"type": "plain_text", "name": k, "text": v} for k, v in (
            ("TEST_ADDRESS", s["MATCHDAY_ADDRESS"]), ("WORKER_NAME", s["MATCHDAY_WORKER"]), ("LIMITS_ACT", "0"),
            ("SENTRY_DSN", MATCHDAY_DSN), ("RELEASE_COMMIT", "c" * 40),
            ("SERVER_ORIGIN", config()["pipeline_url"]))] + [
            {"type": "secret_text", "name": "ROW_STORE_TOKEN"}]
        self.secrets = {"matchday-r2-access-key-id": "KEYID", "matchday-r2-secret-access-key": "SECRET",
                        "matchday-row-store-token": "ROWTOKEN"}
        self.described = {}
        self.requests = []

    def call(self, argv, env=None):
        if argv[0] == "git":
            self.runs.append(argv)
            if self.archive_status:
                return self.archive_status, "", "fatal: not a valid object name"
            out = argv[argv.index("-o") + 1]
            with tarfile.open(out, "w") as tar:
                data = b"boto3==1\n"
                info = tarfile.TarInfo("backend/requirements.txt")
                info.size = len(data)
                tar.addfile(info, io.BytesIO(data))
            return 0, "", ""
        if argv[0] == "uv":
            self.runs.append(argv)
            directory = argv[argv.index("--directory") + 1]
            assert os.path.isfile(os.path.join(directory, "requirements.txt")), "the release's backend/ was extracted"
            out, code = self.guards
            return code, out, self.guards_err
        args = argv[2:]
        if args[:3] == ["run", "services", "describe"] and "--format=value(status.latestReadyRevisionName)" in args:
            return 0, "statbotics-api-00412-abc\n", ""
        if args[:3] == ["run", "revisions", "describe"]:
            return 0, json.dumps({"spec": {"containers": [{"env": self.live_env}]}}), ""
        if args[:2] == ["auth", "print-access-token"]:
            if not self.may_impersonate:
                return 1, "", "PERMISSION_DENIED: iam.serviceAccounts.getAccessToken"
            return 0, "IMPERSONATED\n", ""
        if args[:3] == ["secrets", "versions", "access"]:
            name = args[4].split("=", 1)[1]
            if name not in self.secrets:
                return 1, "", f"NOT_FOUND: Secret [{name}] not found"
            return 0, self.secrets[name], ""
        if args[0] == "run" and args[2] == "describe":
            if args[3] not in self.described:
                return 1, "", "not found"
            return 0, json.dumps(self.described[args[3]]), ""
        return 2, "", "fake: unsupported " + " ".join(args)

    def opener(self, req, timeout=None):
        url = urllib.parse.urlsplit(req.full_url)
        headers = {k.lower(): v for k, v in req.header_items()}
        self.requests.append((req.get_method(), req.full_url, headers))
        if url.netloc == "storage.googleapis.com":
            assert headers["authorization"] == "Bearer IMPERSONATED"
            body = {"kind": "storage#testIamPermissionsResponse"}
            if self.google_granted:
                body["permissions"] = self.google_granted
            return self.answer(req, self.google_status, body)
        if url.path == "/_row-store/main/meta":
            assert headers["authorization"] == "Bearer ROWTOKEN"
            status = self.test_meta if url.netloc == settings()["TEST_ADDRESS"] else self.matchday_meta
            return self.answer(req, status, {})
        if url.path.endswith("/workers/domains"):
            return self.answer(req, 200, {"success": True, "result": self.domains})
        if url.path.endswith("/settings"):
            return self.answer(req, 200, {"success": True, "result": {"bindings": self.bindings}})
        raise AssertionError("unexpected request " + req.full_url)

    @staticmethod
    def answer(req, status, body):
        raw = json.dumps(body).encode()
        if status >= 400:
            raise urllib.error.HTTPError(req.full_url, status, "fake", {}, io.BytesIO(raw))
        return SimpleNamespace(status=status, read=lambda: raw, __enter__=None)

    def context(self, s=None, release="c" * 40):
        return iso.Context(PROJECT, "us-central1", s or settings(), self.call, _Opener(self), {
            iso.CF_TOKEN_VAR: "CFTOKEN", iso.CF_ACCOUNT_VAR: "acct"}, lambda: NOW,
            cf_api="https://cf.invalid/client/v4", production_service="statbotics-api", release=release,
            main_dir="/checkout")


class _Opener:
    """`opener(req, timeout=…)` answering a context manager, like urlopen."""

    def __init__(self, world):
        self.world = world

    def __call__(self, req, timeout=None):
        resp = self.world.opener(req, timeout)
        return _Resp(resp.status, resp.read())


class _Resp:
    def __init__(self, status, raw):
        self.status, self.raw = status, raw

    def read(self):
        return self.raw

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def described(part, kind, env=None, secrets=None, account=None):
    entries = [{"name": k, "value": v} for k, v in (env if env is not None else part["env"]).items()]
    entries += [{"name": k, "valueFrom": {"secretKeyRef": {"name": v.split(":")[0], "key": v.split(":")[1]}}}
                for k, v in (secrets if secrets is not None else part["secrets"]).items()]
    wanted = [f for f in part["flags"] if f.startswith("--service-account=")][0].split("=", 1)[1]
    spec = {"serviceAccountName": account or wanted, "containers": [{"env": entries}]}
    if kind == "job":
        return {"spec": {"template": {"spec": {"template": {"spec": spec}}}}}
    return {"spec": {"template": {"spec": spec}}}


class IsolationTest(unittest.TestCase):
    def check(self, world):
        return iso.isolation(world.context())

    def test_every_ask_refused_and_every_check_equal_passes(self):
        world = World()
        lines, ok = self.check(world)
        self.assertTrue(ok, lines)
        self.assertEqual(lines[-1], "matchday-isolation: ok")
        self.assertIn("google create on statbotics-staging-site: refused", lines)
        self.assertIn("row store at api-test-statbotics.popcornpenguins.com: refused", lines)
        # Every guard check of the release ran and refused, each line naming the release.
        for check in iso.guard_checks(world.context()):
            self.assertIn(f"{check}: refused before any network call (release cccccccccccc)", lines)
        self.assertIn("R2 opener site_store's site bucket with statbotics-site: refused before any network call"
                      " (release cccccccccccc)", lines)
        # It says plainly what R2 isolation rests on, just before the verdict.
        self.assertEqual(lines[-2], iso.R2_RESTS_ON)
        self.assertIn("not on the credential", lines[-2])
        # The guards are the release's: its backend/ from git, run with production's names.
        git, uv = world.runs
        self.assertEqual(git[:5] + git[7:], ["git", "-C", "/checkout", "archive", "--format=tar", "c" * 40,
                                             "backend"])
        self.assertEqual(uv[-11:], ["matchday.isolation", "--gcs-bucket", "statbotics-staging-site",
                                    "--r2-bucket", "statbotics-site", "--r2-private-bucket", "statbotics-private",
                                    "--row-store-url", "https://api-test-statbotics.popcornpenguins.com",
                                    "--sentry-project", "4500000000000001"])
        # No secret value is printed.
        for value in ("ROWTOKEN", "IMPERSONATED", "CFTOKEN"):
            self.assertNotIn(value, "\n".join(lines))
        # Nothing is written anywhere: no request writes, none reaches R2, no R2 key is read.
        self.assertEqual([r for r in world.requests if r[0] != "GET"], [])
        self.assertEqual([r for r in world.requests if "r2" in urllib.parse.urlsplit(r[1]).netloc], [])

    def test_the_r2_part_reads_no_stored_key(self):
        world = World()
        world.secrets = {"matchday-row-store-token": "ROWTOKEN"}
        lines, ok = self.check(world)
        self.assertTrue(ok, lines)

    def test_without_the_command_s_release_the_live_revision_names_it(self):
        world = World()
        lines, ok = iso.isolation(world.context(release=None))
        self.assertTrue(ok, lines)
        self.assertIn("d" * 40, world.runs[0])
        world = World()
        world.live_env = []
        lines, ok = iso.isolation(world.context(release=None))
        self.assertFalse(ok)
        self.assertIn("R2 guards: NOT RUN (the live revision of statbotics-api names no RELEASE_COMMIT)", lines)
        self.assertEqual(world.runs, [])

    def test_the_r2_part_is_never_ok_unless_every_guard_ran_and_refused(self):
        def verdict(world):
            lines, ok = self.check(world)
            self.assertFalse(ok)
            return lines[-1]
        # A guard that does not refuse fails the check, naming it.
        world = World()
        world.guards = guard_lines(spoil=7)
        self.assertEqual(verdict(world), "matchday-isolation: failed (R2 opener site_store's private bucket with"
                                         " statbotics-site)")
        # The module ended without a verdict (it could not start, say): not run.
        world = World()
        world.guards, world.guards_err = ("", 1), "No module named matchday.isolation"
        self.assertEqual(verdict(world), "matchday-isolation: incomplete (not run: R2 guards)")
        # A release whose module drove fewer checks: not run, naming what it left out.
        world = World()
        out, _ = guard_lines()
        world.guards = ("\n".join(line for line in out.splitlines() if "ROW_STORE_URL" not in line) + "\n", 0)
        lines, ok = self.check(world)
        self.assertFalse(ok)
        self.assertIn("did not drive: settings guard with ROW_STORE_URL production's", "\n".join(lines))
        # An exit status that disagrees with the verdict: failed.
        world = World()
        world.guards = (guard_lines()[0], 1)
        self.assertEqual(verdict(world), "matchday-isolation: failed (R2 guards)")
        # The release cannot be taken from git: not run, and nothing runs.
        world = World()
        world.archive_status = 128
        self.assertEqual(verdict(world), "matchday-isolation: incomplete (not run: R2 guards)")
        self.assertEqual([r[0] for r in world.runs], ["git"])

    def test_every_production_place_is_production_s(self):
        # The R2 buckets the check asks are production's: the private one as ship.env names it.
        ship = iso.read_env(HERE / "ship.env")
        self.assertEqual(iso.PRODUCTION_R2_PRIVATE_BUCKET, ship["R2_PRIVATE_BUCKET"])
        self.assertIn(iso.PRODUCTION_R2_BUCKET, PRODUCTION_NAMES)
        self.assertIn(iso.PRODUCTION_R2_PRIVATE_BUCKET, PRODUCTION_NAMES)

    def test_isolation_check_stops(self):
        cases = {
            "google create on statbotics-staging-site": lambda w: setattr(w, "google_granted",
                                                                          ["storage.objects.create"]),
            "settings guard with R2_BUCKET production's": lambda w: setattr(w, "guards", guard_lines(spoil=1)),
            "row store at api-test-statbotics.popcornpenguins.com": lambda w: setattr(w, "test_meta", 200),
            "custom domain api-matchday-statbotics.popcornpenguins.com": lambda w: setattr(
                w, "domains", [{"hostname": "api-matchday-statbotics.popcornpenguins.com",
                                "service": "statbotics-api-worker"}]),
            "row store at api-matchday-statbotics.popcornpenguins.com": lambda w: setattr(w, "matchday_meta", 401),
            "the Worker statbotics-api-worker-matchday's variables": lambda w: w.bindings.__setitem__(
                0, {"type": "plain_text", "name": "TEST_ADDRESS", "text": "api-test-statbotics.popcornpenguins.com"}),
        }
        for check, spoil in cases.items():
            with self.subTest(check):
                world = World()
                spoil(world)
                lines, ok = self.check(world)
                self.assertFalse(ok)
                self.assertEqual(lines[-1], f"matchday-isolation: failed ({check})")
        world = World()
        world.domains[0]["service"] = "statbotics-api-worker"
        lines, _ = self.check(world)
        self.assertIn("names statbotics-api-worker, not statbotics-api-worker-matchday", "\n".join(lines))
        world = World()
        world.bindings.append({"type": "secret_text", "name": "COPY_TOKEN"})
        lines, ok = self.check(world)
        self.assertFalse(ok)
        self.assertIn("COPY_TOKEN held", "\n".join(lines))

    def test_a_check_that_cannot_run_is_never_ok(self):
        cases = {
            "google create on statbotics-staging-site": lambda w: setattr(w, "may_impersonate", False),
            "google create on statbotics-staging-site ": lambda w: setattr(w, "google_status", 403),
            "row store at api-test-statbotics.popcornpenguins.com": lambda w: w.secrets.pop("matchday-row-store-token"),
        }
        for check, spoil in cases.items():
            with self.subTest(check):
                world = World()
                spoil(world)
                lines, ok = self.check(world)
                self.assertFalse(ok)
                self.assertIn(f"{check.strip()}: NOT RUN", "\n".join(lines))
                self.assertTrue(lines[-1].startswith("matchday-isolation: incomplete (not run: "), lines[-1])
                self.assertIn(check.strip(), lines[-1])
        # A failure and a check not run: failed, naming both.
        world = World()
        world.test_meta = 200
        world.archive_status = 128
        lines, ok = self.check(world)
        self.assertFalse(ok)
        self.assertEqual(lines[-1], "matchday-isolation: failed (row store at api-test-statbotics.popcornpenguins.com);"
                                    " not run: R2 guards")

    def test_a_setting_read_back_that_differs_stops_it(self):
        s, cfg = settings(), config()
        expected = {"services": mc.services_spec(revision(), s, cfg)["services"],
                    "jobs": mc.jobs_spec(revision(), s, cfg)["jobs"]}
        env, secrets = mc.pipeline_settings(revision(), s, cfg)
        expected["services"][1] = dict(expected["services"][1], env=env, secrets=secrets)

        def world_with(change=None):
            world = World()
            for kind, parts in (("service", expected["services"]), ("job", expected["jobs"])):
                for part in parts:
                    world.described[part["name"]] = described(part, kind)
            if change:
                change(world)
            return world

        lines, ok = iso.read_back(world_with().context(), expected, cfg)
        self.assertTrue(ok, lines)
        self.assertEqual(len(lines), 7)  # two services, three jobs, the Worker, the verdict
        spoils = {
            "a bucket": ("GCS_BUCKET", "statbotics-staging-site", "GCS_BUCKET not the rehearsal's"),
            "the plan": ("CLOCK_PLAN", "{}", "CLOCK_PLAN"),
            "the season": ("CURRENT_SEASON", "2027", "CURRENT_SEASON"),
            "TBA's address": ("TBA_URL", "https://www.thebluealliance.com/api/v3/", "TBA_URL not the stand-in"),
            "the row store": ("ROW_STORE_URL", "https://api-test-statbotics.popcornpenguins.com", "ROW_STORE_URL"),
            "the Sentry project": ("SENTRY_DSN", "https://k@o1.ingest.us.sentry.io/1", "SENTRY_DSN not the rehearsal"),
        }
        for what, (name, value, says) in spoils.items():
            with self.subTest(what):
                pipeline = expected["services"][1]

                def spoil(world):
                    world.described[pipeline["name"]] = described(pipeline, "service", env=dict(pipeline["env"],
                                                                                                **{name: value}))
                lines, ok = iso.read_back(world_with(spoil).context(), expected, cfg)
                self.assertFalse(ok)
                self.assertIn(says, "\n".join(lines))
        fill = expected["jobs"][2]
        lines, ok = iso.read_back(world_with(lambda w: w.described.__setitem__(fill["name"], described(
            fill, "job", secrets=dict(fill["secrets"], TBA_AUTH_KEY="tba-auth-key:latest")))).context(), expected, cfg)
        self.assertFalse(ok)
        self.assertIn("secret TBA_AUTH_KEY is not the rehearsal's", "\n".join(lines))
        lines, ok = iso.read_back(world_with(lambda w: w.bindings.__setitem__(
            5, {"type": "plain_text", "name": "SERVER_ORIGIN", "text": "https://other"})).context(), expected, cfg)
        self.assertFalse(ok)
        self.assertIn("SERVER_ORIGIN", "\n".join(lines))


# --------------------------------------------------------------------------- the command
class CommandTest(unittest.TestCase):
    def command(self, said, call=None):
        args = SimpleNamespace(day="2026-03-21", pipeline="google", project=PROJECT, region="us-central1",
                               production_service="statbotics-api", production_bucket="statbotics-staging-site",
                               short=None, watcher_commit=None)
        return mc.Command(args, settings(), call or (lambda argv, env: (0, "", "")), lambda: NOW, say=said.append)

    def test_command_steps_in_order_and_stops(self):
        self.assertEqual([name for name, _ in mc.STEPS], [
            "checks", "isolation", "plan", "deploy", "read-back", "starting data", "start", "day", "watcher stop",
            "reference", "comparison", "watcher lines", "report"])
        ran, said = [], []

        def step(name, fails=False, deploys=False):
            def run(cmd):
                ran.append(name)
                if deploys:
                    cmd.deployed = True
                if fails:
                    raise mc.Stop("the job statbotics-matchday-setup failed (exit 1)")
            return name, run

        calls = []
        cmd = self.command(said, call=lambda argv, env: calls.append(argv) or (0, "", ""))
        with self.assertRaises(SystemExit) as stop:
            mc.run_steps(cmd, [step("checks"), step("deploy", deploys=True), step("starting data", fails=True),
                               step("day"), step("report")])
        self.assertEqual(ran, ["checks", "deploy", "starting data"])
        self.assertEqual(str(stop.exception.code),
                         "matchday: stopped at starting data: the job statbotics-matchday-setup failed (exit 1)")
        # Once deployed, the stand-in is scaled to zero whatever the outcome.
        self.assertEqual(calls, [["bash", str(DEPLOY_SH), "matchday-scale-down"]])
        ran.clear(), said.clear()
        self.assertEqual(mc.run_steps(self.command(said), [step("checks"), step("report")]), 0)
        self.assertEqual(said, ["matchday: checks", "matchday: report", "matchday: done"])

    def test_a_pipeline_not_built_is_refused(self):
        self.assertEqual(mc.PIPELINES, ("google", "watcher", "watcher-cloudflare"))
        cmd = self.command([])
        cmd.args.pipeline = "cloudflare"
        with self.assertRaisesRegex(mc.Stop, "not one of google, watcher, watcher-cloudflare"):
            mc.step_checks(cmd)

    def test_without_the_r2_key_stored_the_checks_stop_naming_the_rig_s_step(self):
        def call(argv, env):
            if "secrets" in argv:
                return 0, "matchday-tba-key\nmatchday-row-store-token\n", ""
            return 0, "", ""
        with self.assertRaises(mc.Stop) as stop:
            mc.step_checks(self.command([], call))
        text = str(stop.exception)
        for name in ("matchday-r2-access-key-id", "matchday-r2-secret-access-key", "deploy.sh matchday-secrets",
                     "POPCORNPENGUINS_CLOUDFLARE_API_TOKEN"):
            self.assertIn(name, text)
        self.assertNotIn("owner", text)

    def test_the_checks_stop_without_a_past_season_s_recording_naming_its_target(self):
        asked = []

        def call(argv, env):
            asked.append(argv)
            if argv[-1] == "gs://statbotics-matchday/recordings/2025/manifest.json":
                return 1, "", "One or more URLs matched no objects."
            return 0, "", ""
        with self.assertRaises(mc.Stop) as stop:
            mc.step_checks(self.command([], call))
        self.assertIn("make matchday-record-past SEASON=2025", str(stop.exception))
        self.assertIn(["gcloud", f"--project={PROJECT}", "storage", "ls",
                       "gs://statbotics-matchday-inputs/recordings/2026/manifest.json"], asked)

    def test_the_clock_is_held_through_the_starting_data_and_a_late_start_refused(self):
        # The plan step holds the clock (its start a day ahead): the starting data is made with
        # the rehearsal clock at the window's start. The run is named at the step `start`.
        out = json.dumps({"plan": {"start_wall": "2027-01-06T15:40:00Z", "segments": []},
                          "disturbances": {"seed": 1}, "window": ["a", "b"], "real_pace_hours": ["c", "d"]})
        seen = []
        cmd = self.command([], call=lambda argv, env: seen.append(argv) or (0, out, ""))
        cmd.cfg["recording"] = "gs://statbotics-matchday-inputs/recordings/2026/"
        mc.step_plan(cmd)
        self.assertNotIn("run", cmd.cfg)
        self.assertEqual(seen[0][-10:], ["-m", "matchday.plan", "--recording",
                                         "gs://statbotics-matchday-inputs/recordings/2026/", "--day", "2026-03-21",
                                         "--start", "2027-01-06T15:40:00Z", "--project", PROJECT])
        # The start replaces only start_wall.
        self.assertEqual(json.loads(mc.with_start('{"start_wall":"x","segments":[{"rate":1}]}',
                                                  datetime(2027, 1, 5, 16, 0, tzinfo=timezone.utc))),
                         {"start_wall": "2027-01-05T16:00:00Z", "segments": [{"rate": 1}]})
        # The day is refused once its start has passed.
        cmd.cfg.update(start_wall="2027-01-05T15:40:00Z", run="r")
        with self.assertRaisesRegex(mc.Stop, "has passed before the day began"):
            mc.step_day(cmd)

    def test_each_line_appears_as_it_is_printed(self):
        # Into a pipe, as make's output is: the line arrives while the process still runs (it
        # then waits on its input, which the test closes).
        child = subprocess.Popen(
            [sys.executable, "-c", "import sys; sys.path.insert(0, sys.argv[1]); import matchday_command as mc; "
             "mc.unbuffered_output(); print('matchday: checks'); sys.stdin.read()", str(HERE)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        try:
            ready, _, _ = select.select([child.stdout], [], [], 10)
            self.assertTrue(ready, "no line arrived while the command ran")
            self.assertEqual(child.stdout.readline(), "matchday: checks\n")
        finally:
            child.stdin.close()
            child.wait(timeout=10)
            child.stdout.close()
        # The command sets it before anything else.
        source = inspect.getsource(mc.main)
        self.assertLess(source.index("unbuffered_output()"), source.index("argparse"))

    def test_targets_exist(self):
        out = subprocess.run(["make", "-s", "-C", str(HERE), "help"], capture_output=True, text=True, timeout=60)
        self.assertEqual(out.returncode, 0, out.stderr)
        listed = {line.split()[0] for line in re.sub(r"\x1b\[[0-9;]*m", "", out.stdout).splitlines() if line.strip()}
        for target in ("matchday", "matchday-isolation", "matchday-calibrate", "test-matchday"):
            self.assertIn(target, listed)


# --------------------------------------------------------------------------- Google's project
# The targets that run the rehearsal's code but reach nothing of Google, and why.
LOCAL_ONLY = {"matchday-local": "reads matchday-fetch's local folder",
              "season-file-volume": "reads matchday-fetch's local folder",
              "freeze-measure": "reads matchday-fetch's local folder",
              "matchday-past-request": "writes the rehearsal's request list at R2 alone"}
# Each target's required variables, set so that its first check passes.
TARGET_VARS = ["DAY=2026-03-21", "RUN=r", "SEASON=2026", "FIRST=2026-03-21", "LAST=2026-03-21", "COMMIT=" + "c" * 40]


def matchday_targets():
    """matchday.mk's targets and their recipes."""
    targets, name = {}, None
    for text in (HERE / "matchday.mk").read_text().splitlines():
        m = re.match(r"^([a-z][a-z0-9-]*):", text)
        if m:
            name = m.group(1)
            targets[name] = []
        elif text.startswith("\t") and name:
            targets[name].append(text.strip())
        elif not text.strip():
            name = None
    return targets


def runs_rehearsal_code(recipe):
    return any("$(MATCHDAY_PY)" in x or "$(RIG_DIR)/matchday_" in x for x in recipe)


class GoogleProjectTest(unittest.TestCase):
    """Every rehearsal step that reaches Google is given the project the rig names (PROJECT_ID)
    and stops naming it when it is empty; none leaves Google's client to guess it. The steps
    are enumerated, so a new one cannot leave it out."""

    def test_every_target_that_reaches_google_names_the_project_first(self):
        targets = {n: r for n, r in matchday_targets().items() if runs_rehearsal_code(r)}
        # The enumeration found the targets known today (a broken parse would check nothing).
        self.assertLessEqual({"matchday-traffic", "matchday-record", "matchday-fetch", "matchday-report", "matchday",
                              "matchday-isolation", "matchday-calibrate", "matchday-local", "matchday-record-past"},
                             set(targets))
        for name, recipe in targets.items():
            text = "\n".join(recipe)
            if name in LOCAL_ONLY:
                self.assertNotIn("gs://", text, name)
                self.assertNotIn("$(MATCHDAY_INPUTS)", text, name)
                continue
            self.assertIn("--project $(PROJECT_ID)", text, name)
            guard = recipe.index("@$(NEED_PROJECT)") if "@$(NEED_PROJECT)" in recipe else None
            self.assertIsNotNone(guard, f"{name} does not check PROJECT_ID first")
            first_run = next(i for i, x in enumerate(recipe) if "$(MATCHDAY_PY)" in x or "python3 " in x)
            self.assertLess(guard, first_run, name)

    def test_the_past_season_recorder_reads_production_and_writes_the_rehearsal_bucket(self):
        # The target's command line, as make expands it: production's bucket read, the rehearsal
        # bucket's recordings/<season>/ written (the one destination the module accepts).
        out = subprocess.run(["make", "-s", "-n", "-C", str(HERE), "matchday-record-past", "SEASON=2025",
                              "PROJECT_ID=p"], capture_output=True, text=True, timeout=60)
        self.assertEqual(out.returncode, 0, out.stderr)
        line = out.stdout.replace("\\\n", " ")
        self.assertIn("matchday.record_past", line)
        self.assertIn("--season 2025 --production statbotics-staging-site", line)
        self.assertIn("--into gs://statbotics-matchday/recordings/2025/", line)
        self.assertNotIn("statbotics-matchday-inputs", line)

    def test_without_the_project_each_target_stops_naming_it(self):
        # Anything past the check would fail, never reach Google: the backend's modules are
        # replaced by `false`, and the rig's scripts refuse an empty --project in their arguments.
        nowhere = ["MATCHDAY_PY=false", "PROJECT_ID="]
        for name, recipe in matchday_targets().items():
            if not runs_rehearsal_code(recipe) or name in LOCAL_ONLY:
                continue
            out = subprocess.run(["make", "-s", "-C", str(HERE), name, *TARGET_VARS, *nowhere],
                                 capture_output=True, text=True, timeout=60)
            self.assertNotEqual(out.returncode, 0, name)
            self.assertIn("PROJECT_ID is not set", out.stderr, name)

    def test_every_backend_module_the_command_runs_is_given_the_project(self):
        source = (HERE / "matchday_command.py").read_text()
        # The command runs backend modules on this machine only through Command.backend; any
        # other module it names runs in a Cloud Run job, inside the project.
        self.assertEqual(source.count('"uv"'), 1)
        local = set(re.findall(r'cmd\.backend\("-m", "(matchday\.\w+)"', source))
        self.assertEqual(set(re.findall(r'"-m", "(matchday\.\w+)"', source)),
                         local | {"matchday.compare", "matchday.watcher_lines", "matchday.reference",
                                  "matchday.row_store_empty"})
        self.assertEqual(local, {"matchday.plan", "matchday.report"})
        seen = []
        args = SimpleNamespace(day="2026-03-21", pipeline="google", project=PROJECT, region="us-central1",
                               production_service="statbotics-api", production_bucket="statbotics-staging-site",
                               short=None, watcher_commit=None)
        out = json.dumps({"plan": {"start_wall": "x", "segments": []}, "disturbances": {}, "window": ["a", "b"],
                          "real_pace_hours": ["c", "d"]})
        cmd = mc.Command(args, settings(), lambda argv, env: seen.append(argv) or (0, out, ""), lambda: NOW,
                         say=lambda _: None)
        cmd.cfg.update(recording="gs://statbotics-matchday-inputs/recordings/2026/", run="r")
        mc.step_plan(cmd)
        mc.step_report(cmd)
        self.assertEqual([a[a.index("-m") + 1] for a in seen], ["matchday.plan", "matchday.report"])
        for argv in seen:
            self.assertEqual(argv[-2:], ["--project", PROJECT])
        cmd.args.project = ""
        with self.assertRaisesRegex(mc.Stop, "PROJECT_ID is not set"):
            mc.step_report(cmd)


# --------------------------------------------------------------------------- deploy.sh's steps
FAKE_GCLOUD = r'''#!/usr/bin/env python3
import hashlib, json, os, sys
args = sys.argv[1:]
stdin = sys.stdin.read() if not sys.stdin.isatty() else ""
with open(os.environ["FAKE_LOG"], "a") as f:
    f.write(json.dumps({"cmd": os.path.basename(sys.argv[0]), "args": args,
                        "stdin_sha": hashlib.sha256(stdin.encode()).hexdigest() if stdin else None}) + "\n")
for name in ("--env-vars-file",):
    for a in args:
        if a.startswith(name + "="):
            with open(os.environ["FAKE_LOG"] + ".env", "a") as f:
                f.write(open(a.split("=", 1)[1]).read() + "\n")
answers = json.load(open(os.environ["FAKE_ANSWERS"]))
def has(seq, sub):
    return any(seq[i:i + len(sub)] == sub for i in range(len(seq) - len(sub) + 1))
for pattern, out, code in answers:
    if has(args, pattern):
        sys.stdout.write(out)
        sys.exit(code)
'''


class DeployStepsTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.root = Path(self.dir.name)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        for name in ("gcloud", "r2_api.py"):
            path = self.bin / name
            path.write_text(FAKE_GCLOUD.replace("/usr/bin/env python3", sys.executable, 1))
            path.chmod(0o755)
        self.log = self.root / "calls.jsonl"
        self.answers = self.root / "answers.json"

    def tearDown(self):
        self.dir.cleanup()

    def deploy(self, step, answers=(), env=None):
        self.answers.write_text(json.dumps(list(answers)))
        full = {"PATH": f"{self.bin}{os.pathsep}{os.environ['PATH']}", "HOME": self.dir.name,
                "FAKE_LOG": str(self.log), "FAKE_ANSWERS": str(self.answers), "R2_API": str(self.bin / "r2_api.py")}
        full.update(env or {})
        return subprocess.run(["bash", str(DEPLOY_SH), step], env=full, capture_output=True, text=True,
                              stdin=subprocess.DEVNULL, timeout=60)

    def calls(self, cmd="gcloud"):
        if not self.log.exists():
            return []
        return [c for c in map(json.loads, self.log.read_text().splitlines()) if c["cmd"] == cmd]

    def assert_no_production_write(self):
        for c in self.calls() + self.calls("r2_api.py"):
            text = " ".join(c["args"])
            for name in ("gs://statbotics-site", "tba-auth-key ", "statbotics-api "):
                self.assertNotIn(name, text + " ")

    def test_buckets_are_made_private_and_only_the_rehearsal_s(self):
        res = self.deploy("matchday-buckets", [[["storage", "buckets", "describe"], "", 1]])
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        [create] = [c for c in self.calls() if c["args"][1:4] == ["storage", "buckets", "create"]]
        self.assertEqual(create["args"][4], "gs://statbotics-matchday")
        self.assertIn("--public-access-prevention", create["args"])
        self.assertIn("--uniform-bucket-level-access", create["args"])
        self.assertEqual([c["args"] for c in self.calls("r2_api.py")],
                         [["--ensure-bucket", "statbotics-matchday-site"],
                          ["--ensure-bucket", "statbotics-matchday-private"]])
        self.assertIn("the rehearsal's R2 buckets are statbotics-matchday-site and statbotics-matchday-private",
                      res.stdout)
        # A name that is not the rehearsal's is refused before anything is made.
        env_file = self.root / "matchday.env"
        env_file.write_text((MATCHDAY_ENV).read_text().replace(
            "MATCHDAY_R2_BUCKET=statbotics-matchday-site", "MATCHDAY_R2_BUCKET=statbotics-site"))
        self.log.write_text("")
        res = self.deploy("matchday-buckets", env={"MATCHDAY_ENV_FILE": str(env_file)})
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("'statbotics-site' is not a name of the match-day rehearsal", res.stderr)
        self.assertEqual(self.calls("r2_api.py"), [])

    def test_accounts_reach_only_what_the_design_gives_them(self):
        res = self.deploy("matchday-accounts", [[["iam", "service-accounts", "describe"], "", 1],
                                                [["config", "get-value", "account"], "operator@example.com\n", 0]])
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        made = [c["args"][4] for c in self.calls() if c["args"][1:4] == ["iam", "service-accounts", "create"]]
        self.assertEqual(made, ["statbotics-matchday", "statbotics-matchday-setup"])
        grants = []
        for c in self.calls():
            if c["args"][1:4] == ["storage", "buckets", "add-iam-policy-binding"]:
                flags = dict(a.split("=", 1) for a in c["args"][5:])
                grants.append((c["args"][4], flags["--member"].split(":", 1)[1].split("@")[0], flags["--role"],
                               flags["--condition"] != "None"))
        self.assertEqual(sorted(grants), sorted([
            ("gs://statbotics-matchday", "statbotics-matchday", "roles/storage.objectAdmin", False),
            ("gs://statbotics-matchday-inputs", "statbotics-matchday", "roles/storage.objectViewer", False),
            ("gs://statbotics-matchday-inputs", "statbotics-matchday", "roles/storage.objectUser", True),
            ("gs://statbotics-staging-site", "statbotics-matchday-setup", "roles/storage.objectViewer", False),
            ("gs://statbotics-matchday", "statbotics-matchday-setup", "roles/storage.objectAdmin", False)]))
        [conditional] = [c for c in self.calls() if any("objectUser" in a for a in c["args"])]
        self.assertIn("objects/runs/", " ".join(conditional["args"]))
        [token] = [c for c in self.calls() if c["args"][1:4] == ["iam", "service-accounts", "add-iam-policy-binding"]]
        self.assertIn("--member=user:operator@example.com", token["args"])

    def test_secrets_derive_the_r2_key_from_the_rig_s_token_and_never_pass_a_value_as_an_argument(self):
        derived = [[["--derived-key", "id"], "planted-key-id-1", 0], [["--derived-key", "secret"], "planted-secret-2", 0]]
        res = self.deploy("matchday-secrets", [[["secrets", "list"], "", 0], *derived])
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("$POPCORNPENGUINS_CLOUDFLARE_API_TOKEN is not set", res.stderr)
        self.assertIn("matchday-secrets: matchday-tba-key created, granted to statbotics-matchday", res.stdout)
        self.assertFalse([c for c in self.calls() if "matchday-r2-access-key-id" in " ".join(c["args"])])
        self.assertEqual(self.calls("r2_api.py"), [])
        # With the token: both halves derived (r2_api.py, which reads the token from the
        # environment), stored from standard input, granted to both accounts.
        self.log.write_text("")
        token = {"POPCORNPENGUINS_CLOUDFLARE_API_TOKEN": "planted-token-3"}
        res = self.deploy("matchday-secrets", [[["secrets", "list"], "matchday-tba-key\nmatchday-starter-token\n", 0],
                                               *derived], env=token)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("matchday-tba-key exists", res.stdout)
        # The starter's rehearsal token, made once, read by the conductor's account only.
        self.assertIn("matchday-starter-token exists, granted to statbotics-matchday\n", res.stdout)
        self.assertIn("derived from POPCORNPENGUINS_CLOUDFLARE_API_TOKEN", res.stdout)
        self.assertEqual([c["args"] for c in self.calls("r2_api.py")], [["--derived-key", "id"],
                                                                         ["--derived-key", "secret"]])
        stored = [c for c in self.calls() if c["args"][1:3] == ["secrets", "create"]]
        self.assertEqual([c["args"][3] for c in stored], ["matchday-r2-access-key-id", "matchday-r2-secret-access-key"])
        self.assertEqual([c["stdin_sha"] for c in stored],
                         [hashlib.sha256(b"planted-key-id-1").hexdigest(), hashlib.sha256(b"planted-secret-2").hexdigest()])
        everything = self.log.read_text() + res.stdout + res.stderr
        for value in ("planted-key-id-1", "planted-secret-2", "planted-token-3"):
            self.assertNotIn(value, everything)
        granted = [(c["args"][3], c["args"][4]) for c in self.calls() if c["args"][1:3] == ["secrets",
                                                                                         "add-iam-policy-binding"]]
        for secret in ("matchday-r2-access-key-id", "matchday-r2-secret-access-key"):
            members = sorted(m.split(":")[1].split("@")[0] for s, m in granted if s == secret)
            self.assertEqual(members, ["statbotics-matchday", "statbotics-matchday-setup"])
        # A half that comes back empty stores nothing.
        self.log.write_text("")
        res = self.deploy("matchday-secrets", [[["secrets", "list"], "matchday-tba-key\n", 0],
                                               [["--derived-key", "id"], "", 0], derived[1]], env=token)
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("empty half of the R2 key; nothing stored", res.stderr)
        self.assertFalse([c for c in self.calls() if "matchday-r2-access-key-id" in " ".join(c["args"])])

    def spec_file(self, spec):
        path = self.root / "spec.json"
        path.write_text(json.dumps(spec))
        return {"MATCHDAY_SPEC": str(path)}

    def test_services_deploy_the_stand_in_then_the_pipeline_from_the_digest(self):
        spec = mc.services_spec(revision(), settings(), config())
        answers = [[["services", "describe", "statbotics-matchday-tba"], "https://tba.run.app", 0],
                   [["services", "describe", "statbotics-matchday"], "https://pipe.run.app", 0]]
        res = self.deploy("matchday-services", answers, env=self.spec_file(spec))
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        deploys = [c["args"] for c in self.calls() if c["args"][1:3] == ["run", "deploy"]]
        self.assertEqual([d[3] for d in deploys], ["statbotics-matchday-tba", "statbotics-matchday"])
        for d in deploys:
            self.assertIn(f"--image={DIGEST}", d)
        pipeline = deploys[1]
        self.assertIn("--set-secrets=R2_ACCESS_KEY_ID=matchday-r2-access-key-id:latest,"
                      "R2_SECRET_ACCESS_KEY=matchday-r2-secret-access-key:latest,"
                      "ROW_STORE_TOKEN=matchday-row-store-token:latest,TBA_AUTH_KEY=matchday-tba-key:latest", pipeline)
        for flag in spec["services"][1]["flags"]:
            self.assertIn(flag, pipeline)
        envs = [json.loads(line) for line in Path(str(self.log) + ".env").read_text().splitlines() if line]
        self.assertEqual(envs[1], spec["services"][1]["env"])
        # The pipeline's first revision starts with both addresses (its settings check refuses a
        # revision without BACKEND_URL); nothing is updated after.
        self.assertEqual((envs[1]["TBA_URL"], envs[1]["BACKEND_URL"]),
                         (config()["stand_in_url"] + "/api/v3/", config()["pipeline_url"]))
        self.assertEqual([c for c in self.calls() if c["args"][1:4] == ["run", "services", "update"]], [])

    def test_services_refuse_a_spec_naming_another_service(self):
        spec = mc.services_spec(revision(), settings(), config())
        spec["services"][1]["name"] = "statbotics-api"
        res = self.deploy("matchday-services", env=self.spec_file(spec))
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("names the service 'statbotics-api'", res.stderr)
        self.assertEqual([c for c in self.calls() if c["args"][1:3] == ["run", "deploy"]], [])

    def test_jobs_deploy_the_three_jobs_from_the_digest(self):
        spec = mc.jobs_spec(revision(), settings(), config())
        res = self.deploy("matchday-jobs", env=self.spec_file(spec))
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        jobs = [c["args"] for c in self.calls() if c["args"][1:4] == ["run", "jobs", "deploy"]]
        self.assertEqual(sorted(j[4] for j in jobs),
                         ["statbotics-matchday-fill", "statbotics-matchday-run", "statbotics-matchday-setup"])
        self.assertTrue(all(f"--image={DIGEST}" in j for j in jobs))
        bad = copy.deepcopy(spec)
        bad["image"] = "statbotics-api:latest"
        self.log.write_text("")
        res = self.deploy("matchday-jobs", env=self.spec_file(bad))
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("no image digest", res.stderr)

    def test_scale_down_sets_the_stand_in_s_minimum_to_zero(self):
        res = self.deploy("matchday-scale-down")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        [update] = [c["args"] for c in self.calls()]
        self.assertEqual(update[1:5], ["run", "services", "update", "statbotics-matchday-tba"])
        self.assertIn("--min-instances=0", update)

    def test_jobs_take_the_watcher_s_job_in_a_plain_process_run(self):
        spec = mc.jobs_spec(revision(), settings(), config(pipeline="watcher"))
        res = self.deploy("matchday-jobs", env=self.spec_file(spec))
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        jobs = [c["args"] for c in self.calls() if c["args"][1:4] == ["run", "jobs", "deploy"]]
        self.assertIn("statbotics-matchday-watcher", [j[4] for j in jobs])
        bad = copy.deepcopy(spec)
        bad["jobs"][3]["name"] = "statbotics-watcher"
        self.log.write_text("")
        res = self.deploy("matchday-jobs", env=self.spec_file(bad))
        self.assertNotEqual(res.returncode, 0)
        self.assertEqual([c for c in self.calls() if c["args"][1:4] == ["run", "jobs", "deploy"]], [])

    def test_watcher_stop_cancels_only_the_running_executions_of_the_job(self):
        listed = json.dumps([{"metadata": {"name": "statbotics-matchday-watcher-abc"}, "status": {}},
                             {"metadata": {"name": "statbotics-matchday-watcher-old"},
                              "status": {"completionTime": "2027-01-05T10:00:00Z"}}])
        res = self.deploy("matchday-watcher-stop", [[["jobs", "describe"], "statbotics-matchday-watcher\n", 0],
                                                    [["executions", "list"], listed, 0]])
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        cancels = [c["args"] for c in self.calls() if c["args"][1:5] == ["run", "jobs", "executions", "cancel"]]
        self.assertEqual([c[5] for c in cancels], ["statbotics-matchday-watcher-abc"])
        self.assertTrue(all("--job=statbotics-matchday-watcher" in c["args"] for c in self.calls()
                            if "list" in c["args"]))
        # No such job (a run that never deployed it): nothing to cancel, and no failure.
        self.log.write_text("")
        res = self.deploy("matchday-watcher-stop", [[["jobs", "describe"], "", 1]])
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("does not exist; nothing runs", res.stdout)
        self.assertEqual([c for c in self.calls() if "cancel" in c["args"]], [])

    def test_watcher_steps_refuse_before_any_call(self):
        # The image needs its commit; the holder only its two values; a name that is not the
        # rehearsal's stops every watcher step before Python or Cloudflare is reached.
        res = self.deploy("watcher-image", env={"WATCHER_IMAGE_PY": str(self.bin / "r2_api.py")})
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("COMMIT", res.stderr)
        res = self.deploy("matchday-holder", env={"HOLDER": "maybe", "WATCHER_PY": str(self.bin / "r2_api.py")})
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("HOLDER must be required or none", res.stderr)
        env_file = self.root / "matchday.env"
        env_file.write_text(MATCHDAY_ENV.read_text().replace(
            "MATCHDAY_DATA_ADDRESS=data-matchday-statbotics.popcornpenguins.com",
            "MATCHDAY_DATA_ADDRESS=data-statbotics.popcornpenguins.com"))
        for step in ("matchday-data-address", "watcher-deploy", "watcher-image", "matchday-holder"):
            res = self.deploy(step, env={"MATCHDAY_ENV_FILE": str(env_file), "COMMIT": "c" * 40, "HOLDER": "none",
                                         "POPCORNPENGUINS_CLOUDFLARE_API_TOKEN": "t",
                                         "POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID": "a",
                                         "WATCHER_PY": str(self.bin / "r2_api.py"),
                                         "WATCHER_IMAGE_PY": str(self.bin / "r2_api.py")})
            self.assertNotEqual(res.returncode, 0, step)
            self.assertIn("'data-statbotics.popcornpenguins.com' is not a name of the match-day rehearsal",
                          res.stderr, step)
        self.assertEqual(self.calls("r2_api.py"), [])
        # With the rehearsal's names each step hands its work to the Python that acts.
        res = self.deploy("matchday-holder", env={"HOLDER": "required", "POPCORNPENGUINS_CLOUDFLARE_API_TOKEN": "t",
                                                  "POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID": "a",
                                                  "WATCHER_PY": str(self.bin / "r2_api.py")})
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertEqual([c["args"] for c in self.calls("r2_api.py")], [["holder", "--value", "required"]])


# --------------------------------------------------------------------------- the rehearsal's watcher
import matchday_watcher as mw  # noqa: E402
import watcher_image as wi  # noqa: E402

IMAGE = "registry.cloudflare.com/acct/statbotics-watcher-matchday@sha256:" + "b" * 64


def watcher_config(pipeline, **extra):
    cfg = config(pipeline=pipeline, stopped=["2026-03-21T17:00:00Z", "2026-03-21T18:00:00Z"],
                 restart="2026-03-21T20:30:00Z", zone_id="zone1",
                 starter_url="https://statbotics-watcher-matchday.sub.workers.dev")
    cfg.update(extra)
    return cfg


def watcher_cfg(pipeline):
    return mc.watcher_cfg(watcher_config(pipeline), "acct", "c" * 40)


class FakeCloudflare:
    """Cloudflare's interface as the watcher's steps use it: a Worker's settings, an R2 bucket's
    custom domains, the zone, the workers.dev subdomain. SEEN Wed 2026-12-23 with the deploy
    token: the custom domain list's shape `{"domains": [{"domain", "status", "zoneId",
    "enabled", …}]}`, the attach (POST) of the rehearsal's data address, the zone's id, and the
    settings PATCH as a multipart `settings` part whose `inherit` bindings kept every other
    binding of the rehearsal Worker (two Durable Object namespaces, a secret, six variables)."""

    def __init__(self, bindings=None, domains=None, lose_on_patch=False):
        self.bindings = bindings if bindings is not None else [
            {"type": "plain_text", "name": "ROW_STORE_HOLDER", "text": "none"},
            {"type": "plain_text", "name": "WORKER_NAME", "text": "statbotics-api-worker-matchday"},
            {"type": "secret_text", "name": "ROW_STORE_TOKEN"},
            {"type": "durable_object_namespace", "name": "ROW_STORE", "class_name": "RowStore"}]
        self.domains = domains if domains is not None else []
        self.lose_on_patch = lose_on_patch
        self.requests = []

    def __call__(self, req, timeout=None):
        url = urllib.parse.urlsplit(req.full_url)
        method, body = req.get_method(), req.data
        self.requests.append((method, url.path, body, dict(req.header_items())))
        if url.path.endswith("/settings") and method == "GET":
            return self.ok({"bindings": self.bindings})
        if url.path.endswith("/settings") and method == "PATCH":
            boundary = req.get_header("Content-type").split("boundary=")[1]
            part = body.split(f"--{boundary}".encode())[1].split(b"\r\n\r\n", 1)[1].rsplit(b"\r\n", 1)[0]
            sent = json.loads(part)["bindings"]
            kept = {b["name"]: b for b in self.bindings}
            self.bindings = [kept[b["name"]] if b["type"] == "inherit" else b for b in sent]
            if self.lose_on_patch:
                self.bindings = [b for b in self.bindings if b["type"] != "durable_object_namespace"]
            return self.ok({})
        if url.path.endswith("/domains/custom") and method == "GET":
            return self.ok({"domains": self.domains})
        if url.path.endswith("/domains/custom") and method == "POST":
            got = json.loads(body)
            self.domains.append({"domain": got["domain"], "enabled": True, "zoneId": got["zoneId"],
                                 "status": {"ownership": "pending", "ssl": "initializing"}})
            return self.ok(self.domains[-1])
        if url.path.endswith("/zones"):
            return self.ok([{"id": "zone1", "name": "popcornpenguins.com"}])
        if url.path.endswith("/workers/subdomain"):
            return self.ok({"subdomain": "sub"})
        if "/workers/scripts/" in url.path and method == "DELETE":
            return self.ok(None)
        if url.path.endswith("/containers/applications") and method == "GET":
            return self.ok([{"id": "app1", "name": "statbotics-watcher-matchday"}, {"id": "app2", "name": "other"}])
        if "/containers/applications/" in url.path and method == "DELETE":
            return self.ok(None)
        raise AssertionError("unexpected request " + method + " " + req.full_url)

    @staticmethod
    def ok(result):
        return _Resp(200, json.dumps({"success": True, "result": result}).encode())


class WatcherSettingsTest(unittest.TestCase):
    def test_new_names_are_the_rehearsal_s_and_nothing_else_passes(self):
        s = settings()
        for key in ("MATCHDAY_WATCHER_JOB", "MATCHDAY_STARTER", "MATCHDAY_DATA_ADDRESS", "MATCHDAY_STARTER_TOKEN_SECRET"):
            self.assertEqual(mw.watcher_name(s[key]), s[key])
            self.assertNotIn(s[key], PRODUCTION_NAMES)
        for name in ("statbotics-watcher", "data-statbotics.popcornpenguins.com", "statbotics-api-worker"):
            with self.assertRaises(mw.Refused):
                mw.watcher_name(name)
        # The starter's name is the one its own configuration holds.
        self.assertIn(f'name = "{s["MATCHDAY_STARTER"]}"', (Path(mc.MAIN_DIR) / "watcher-starter/wrangler.toml").read_text())

    def test_a_watcher_gets_every_setting_check_watcher_names_and_its_records_in_r2(self):
        s = settings()
        # `--list watcher` prints the same tuple (backend/tests/test_settings.py).
        listed = mw.backend_settings().WATCHER_PASSED
        for pipeline in ("watcher", "watcher-cloudflare"):
            env, secrets = mw.watcher_settings(s, watcher_cfg(pipeline), pipeline)
            self.assertLessEqual(set(listed), set(env) | set(secrets), pipeline)
            self.assertEqual((env["ROW_STORE_RECORDS"], env["PROD"]), ("r2", "True"))
            # A rehearsal process, with the rehearsal's own buckets, row store and Sentry project.
            self.assertEqual(env["TBA_URL"], config()["stand_in_url"] + "/api/v3/")
            self.assertEqual((env["CLOCK_PLAN"], env["CURRENT_SEASON"]), (config()["plan_text"], "2026"))
            self.assertEqual((env["R2_BUCKET"], env["R2_PRIVATE_BUCKET"]),
                             ("statbotics-matchday-site", "statbotics-matchday-private"))
            self.assertEqual(env["ROW_STORE_URL"], s["MATCHDAY_ROW_STORE_URL"])
            self.assertEqual(env["SENTRY_DSN"], MATCHDAY_DSN)
            self.assertNotIn("GCS_BUCKET", env)
            self.assertTrue(all(v.startswith("matchday-") for v in secrets.values()))
        # The plain process takes WATCHER_GRANT none and neither of the other two; in a container
        # the grant sets all three itself.
        env, _ = mw.watcher_settings(s, watcher_cfg("watcher"), "watcher")
        self.assertEqual(env["WATCHER_GRANT"], "none")
        self.assertFalse({"WATCHER_INSTANCE", "WATCHER_DATA_URL"} & set(env))
        env, _ = mw.watcher_settings(s, watcher_cfg("watcher-cloudflare"), "watcher-cloudflare")
        self.assertFalse(set(mw.GRANT_SET) & set(env))
        ts = (Path(mc.MAIN_DIR) / "watcher-starter/src/settings.ts").read_text()
        self.assertIn('GRANT_SET = ["WATCHER_GRANT", "WATCHER_INSTANCE", "WATCHER_DATA_URL"]', ts)

    def test_the_watcher_and_the_reference_leave_the_season_wide_fields_out_alike(self):
        # The rehearsal's value, given to the watcher (the plain process's job, the starter and
        # through it the container) and to the rehearsal pipeline, whose fill job runs the
        # reference publish: the watcher's files are compared with a publish written as they are.
        s = settings()
        self.assertEqual(s["MATCHDAY_SEASON_WIDE_FIELDS"], "left_out")
        for pipeline in ("watcher", "watcher-cloudflare"):
            env, _ = mw.watcher_settings(s, watcher_cfg(pipeline), pipeline)
            reference = mc.pipeline_settings(revision(), s, {**config(), "pipeline": pipeline})[0]
            self.assertEqual(env["SEASON_WIDE_FIELDS"], reference["SEASON_WIDE_FIELDS"], pipeline)
            self.assertEqual(env["SEASON_WIDE_FIELDS"], "left_out", pipeline)
        fill = mc.jobs_spec(revision(), s, watcher_config("watcher"))["jobs"][2]
        self.assertEqual((fill["name"], fill["env"]["SEASON_WIDE_FIELDS"]), ("statbotics-matchday-fill", "left_out"))
        v = mw.starter_vars(s, watcher_cfg("watcher-cloudflare"))
        self.assertEqual(v["SEASON_WIDE_FIELDS"], "left_out")
        self.assertIn("SEASON_WIDE_FIELDS", v["WATCHER_SETTING_NAMES"].split(","))
        # Every part given it is a rehearsal process, which alone may leave the fields out.
        parts = mc.services_spec(revision(), s, config())["services"] + mc.jobs_spec(revision(), s, watcher_config("watcher"))["jobs"]
        for part in parts:
            if "SEASON_WIDE_FIELDS" in part["env"]:
                self.assertTrue({"CLOCK_PLAN", "CURRENT_SEASON", "TBA_URL"} & set(part["env"]), part["name"])

    def test_production_s_parts_never_get_the_season_wide_setting(self):
        # The rig names it only where it builds the rehearsal's settings; the lists production's
        # roll and jobs are given from name nothing of it; ship.env, deploy.sh and the Makefile
        # do not set it. matchday.mk hands it only to the contained run on this machine
        # (`make matchday-local ... PIPELINE=watcher SEASON_WIDE_FIELDS=`); test files and
        # DEPLOY.md, which describes the ships and sets nothing, aside. The writer switch
        # (writer_switch.py) and the production deploy (watcher_deploy.py) name it only to refuse:
        # no switch and no production starter while a release lists it.
        named = sorted(p.name for p in HERE.iterdir() if p.is_file() and not p.name.startswith("test_")
                       and p.name != "DEPLOY.md" and "SEASON_WIDE_FIELDS" in p.read_text(errors="replace"))
        # The switch rehearsal (switch_rehearsal.py) gives the rehearsal's value to its starter.
        self.assertEqual(named, ["matchday.mk", "matchday_command.py", "matchday_watcher.py", "switch_rehearsal.py",
                                 "watcher_deploy.py", "writer_switch.py"])
        import watcher_deploy as wd
        cfg = SimpleNamespace(mode="production", site_bucket="statbotics-site", private_bucket="statbotics-private", sentry_dsn="d",
                              release="c" * 40, row_store_url=wd.ship_env()["ROW_STORE_URL"], send_budget="30", tba_secret="t", row_store_secret="r")
        listed = mw.backend_settings().WATCHER_PASSED
        plain, secrets = wd.container_settings(cfg, "acct", listed)
        self.assertNotIn("SEASON_WIDE_FIELDS", set(plain) | set(secrets))
        # It gives the variable no value of its own (no make assignment, no export).
        mk = (HERE / "matchday.mk").read_text()
        self.assertIsNone(re.search(r"(?m)^\s*(export\s+)?SEASON_WIDE_FIELDS\s*[:?+]?=", mk))
        for listed in ("service", "job", "roll", "roll-secrets"):
            names = subprocess.run([sys.executable, "-m", "src.settings", "--list", listed], capture_output=True,
                                   text=True, cwd=Path(mc.MAIN_DIR) / "backend", env={"PATH": os.environ["PATH"]},
                                   check=True).stdout.split()
            self.assertNotIn("SEASON_WIDE_FIELDS", names, listed)
        # The rehearsal pipeline's settings replace a value production's revision would hold.
        rev = revision([{"name": "SEASON_WIDE_FIELDS", "value": "embedded"}])
        self.assertEqual(mc.pipeline_settings(rev, settings(), config())[0]["SEASON_WIDE_FIELDS"], "left_out")

    def test_the_plain_process_is_a_job_of_the_rehearsal_sized_by_the_one_setting(self):
        s = settings()
        spec = mc.jobs_spec(revision(), s, watcher_config("watcher"))
        names = [j["name"] for j in spec["jobs"]]
        self.assertEqual(names[-1], "statbotics-matchday-watcher")
        job = spec["jobs"][-1]
        self.assertEqual(mw.parse_size(s["MATCHDAY_WATCHER_SIZE"]), (2, 6144, 8000))
        self.assertIn("--cpu=2", job["flags"])
        self.assertIn("--memory=6144Mi", job["flags"])
        self.assertIn("--command=python,-m,src.watcher", job["flags"])
        self.assertIn("--max-retries=0", job["flags"])
        self.assertIn(f"--service-account=statbotics-matchday@{PROJECT}.iam.gserviceaccount.com", job["flags"])
        self.assertIn("--args=--instance,statbotics-matchday-watcher", job["flags"])
        self.assertEqual(job["env"]["RELEASE_COMMIT"], "c" * 40)
        # Every part holding the R2 key is a rehearsal process (the guards act in it).
        for part in spec["jobs"]:
            if "R2_ACCESS_KEY_ID" in part["secrets"]:
                self.assertTrue({"CLOCK_PLAN", "CURRENT_SEASON", "TBA_URL"} & set(part["env"]), part["name"])
        # The tick's run has no watcher job; the containers' run neither, and its conductor holds
        # the starter's token.
        self.assertEqual(len(mc.jobs_spec(revision(), s, config())["jobs"]), 3)
        cloud = mc.jobs_spec(revision(), s, watcher_config("watcher-cloudflare"))["jobs"]
        self.assertEqual(len(cloud), 3)
        self.assertEqual(cloud[0]["secrets"]["STARTER_REHEARSAL_TOKEN"], "matchday-starter-token:latest")
        self.assertNotIn("STARTER_REHEARSAL_TOKEN", mc.jobs_spec(revision(), s, config())["jobs"][0]["secrets"])
        with self.assertRaises(mw.Refused):
            mw.parse_size("1x4096")

    def test_the_starter_holds_every_container_setting_and_keeps_its_own(self):
        s = settings()
        v = mw.starter_vars(s, watcher_cfg("watcher-cloudflare"))
        named = v["WATCHER_SETTING_NAMES"].split(",")
        # settings.ts: each named setting is a variable or a secret of the Worker, and neither
        # the purge token nor the rehearsal token is passed to a container.
        self.assertLessEqual(set(named), set(v) | set(mw.STARTER_SECRETS))
        for own in mw.STARTER_ONLY + mw.GRANT_SET:
            self.assertNotIn(own, named)
        # WATCHER_RENEW_S, a tunable passed to the container, is a Worker setting too.
        self.assertIn("WATCHER_RENEW_S", named)
        self.assertEqual(v["WATCHER_RENEW_S"], "10")
        self.assertEqual(json.loads(v["WATCHER_INSTANCE_TYPE"]), {"vcpu": 2, "memoryMib": 6144, "diskMb": 8000})
        self.assertEqual(json.loads(v["NIGHTLY_INSTANCE_TYPE"]), {"vcpu": 1, "memoryMib": 6144, "diskMb": 8000})
        # The upload process's parallelism is passed to the container with the tunables.
        self.assertEqual(v["WATCHER_UPLOAD_WORKERS"], "128")
        self.assertIn("WATCHER_UPLOAD_WORKERS", named)
        self.assertNotIn("WATCHER_INSTANCE", v)
        self.assertEqual(json.loads(v["WITHOUT_PLAY"]), [["2026-03-21T17:00:00Z", "2026-03-21T18:00:00Z"]])
        self.assertEqual((v["DATA_ADDRESS"], v["ZONE_ID"]), ("data-matchday-statbotics.popcornpenguins.com", "zone1"))
        # The settings settings.ts requires of a rehearsal starter, each set.
        for name in ("RELEASE_COMMIT", "CURRENT_SEASON", "TBA_URL", "WATCHER_CYCLE_S", "WATCHER_NEAR_DAYS",
                     "WATCHER_MID_DAYS", "WATCHER_MID_S", "WATCHER_FAR_S", "WATCHER_ENDED_S", "WATCHER_LEASE_S",
                     "NIGHTLY_INSTANCE_TYPE", "CLOCK_PLAN"):
            self.assertTrue(v[name], name)
        ts = (Path(mc.MAIN_DIR) / "watcher-starter/src/settings.ts").read_text()
        for name in re.findall(r"^  ([A-Z][A-Z0-9_]+)\??: string;", ts, re.M):
            self.assertTrue(name in v or name in mw.STARTER_SECRETS, name)

    def test_the_starter_s_configuration_pins_the_image_and_refuses_another(self):
        s = settings()
        toml = Path(mc.MAIN_DIR) / "watcher-starter/wrangler.toml"
        out = mw.starter_config(toml, IMAGE, "acct", {"A": "1"}, s)
        self.assertEqual(out["containers"], [{"name": "statbotics-watcher-matchday", "class_name": "WatcherInstance",
                                              "scheduling_policy": "durable_object",
                                              "images": {"watcher": {"image": IMAGE}}}])
        self.assertEqual((out["name"], out["workers_dev"], out["vars"]), ("statbotics-watcher-matchday", True, {"A": "1"}))
        self.assertEqual(out["r2_buckets"], [{"binding": "PRIVATE", "bucket_name": "statbotics-matchday-private"}])
        self.assertTrue(Path(out["main"]).is_file())
        for bad in (IMAGE.replace("@sha256:" + "b" * 64, ":latest"), IMAGE.replace("statbotics-watcher-matchday", "x")):
            with self.assertRaises(mw.Refused):
                mw.starter_config(toml, bad, "acct", {}, s)
        spoiled = Path(tempfile.mkdtemp()) / "wrangler.toml"
        spoiled.write_text(toml.read_text().replace('"statbotics-matchday-private"', '"statbotics-private"'))
        with self.assertRaisesRegex(mw.Refused, "statbotics-private"):
            mw.starter_config(spoiled, IMAGE, "acct", {}, s)
        spoiled.unlink()
        spoiled.parent.rmdir()

    def test_the_starter_s_secrets_are_read_never_printed(self):
        s = settings()
        read = []
        values = mw.secret_values(s, PROJECT, environ={"POPCORNPENGUINS_CLOUDFLARE_API_TOKEN": "deploy-token"},
                                  read=lambda name: read.append(name) or f"value-of-{name}")
        self.assertEqual(set(values), set(mw.STARTER_SECRETS))
        self.assertEqual(values["PURGE_TOKEN"], "deploy-token")
        self.assertEqual(values["STARTER_REHEARSAL_TOKEN"], "value-of-matchday-starter-token")
        self.assertTrue(all(n.startswith("matchday-") for n in read))


class HolderTest(unittest.TestCase):
    def cf(self, fake):
        return mw.Cloudflare("CFTOKEN", "acct", fake, api="https://cf.invalid/client/v4")

    def test_each_pipeline_s_holder_and_the_change_keeps_every_other_binding(self):
        self.assertEqual(mw.HOLDER, {"google": "none", "watcher": "none", "watcher-cloudflare": "required"})
        fake, said = FakeCloudflare(), []
        mw.set_holder(self.cf(fake), "statbotics-api-worker-matchday", "required", say=said.append)
        [patch] = [r for r in fake.requests if r[0] == "PATCH"]
        self.assertTrue(patch[1].endswith("/workers/scripts/statbotics-api-worker-matchday/settings"))
        boundary = patch[3]["Content-type"].split("boundary=")[1]
        sent = json.loads(patch[2].split(f"--{boundary}".encode())[1].split(b"\r\n\r\n", 1)[1].rsplit(b"\r\n", 1)[0])
        self.assertEqual(sent["bindings"], [
            {"type": "plain_text", "name": "ROW_STORE_HOLDER", "text": "required"},
            {"type": "inherit", "name": "WORKER_NAME"}, {"type": "inherit", "name": "ROW_STORE_TOKEN"},
            {"type": "inherit", "name": "ROW_STORE"}])
        self.assertEqual(said, ["holder: statbotics-api-worker-matchday ROW_STORE_HOLDER=required (was none;"
                                " 4 bindings kept)"])
        # Already the value: read only.
        fake.requests.clear()
        mw.set_holder(self.cf(fake), "statbotics-api-worker-matchday", "required", say=said.append)
        self.assertEqual([r[0] for r in fake.requests], ["GET", "GET"])

    def test_a_binding_lost_another_worker_or_value_is_refused(self):
        with self.assertRaisesRegex(mw.Refused, "lost"):
            mw.set_holder(self.cf(FakeCloudflare(lose_on_patch=True)), "statbotics-api-worker-matchday", "required",
                          say=lambda _: None)
        fake = FakeCloudflare()
        for worker, value in (("statbotics-api-worker", "required"), ("statbotics-api-worker-matchday", "maybe")):
            with self.assertRaises(mw.Refused):
                mw.set_holder(self.cf(fake), worker, value)
        self.assertEqual(fake.requests, [])
        with self.assertRaisesRegex(mw.Refused, "no variable ROW_STORE_HOLDER"):
            mw.set_holder(self.cf(FakeCloudflare(bindings=[])), "statbotics-api-worker-matchday", "none")

    def test_the_run_takes_no_holder_through_the_fill_then_its_pipeline_s(self):
        for pipeline, holder in (("google", "none"), ("watcher", "none"), ("watcher-cloudflare", "required")):
            calls = []
            cmd = CommandTest.command(None, [], call=lambda argv, env: calls.append((argv, env)) or (0, "", ""))
            cmd.args.pipeline = pipeline
            cmd.cfg.update(pipeline=pipeline, pipeline_url=config()["pipeline_url"],
                           stand_in_url=config()["stand_in_url"])
            mc.step_starting_data(cmd)
            seen = [(a[2], e["HOLDER"] if "HOLDER" in e else None) if a[0] == "bash"
                    else ("job", a[a.index("execute") + 1], a[-1]) for a, e in calls]
            fill = next(i for i, x in enumerate(seen) if x[:2] == ("job", "statbotics-matchday-fill"))
            # Review H3: before anything is emptied or filled, any watcher an earlier run left
            # is stopped, whatever this run's pipeline.
            self.assertEqual(seen[:2], [("matchday-watcher-stop", None), ("watcher-remove", None)], pipeline)
            self.assertEqual(seen[2], ("matchday-holder", "none"), pipeline)
            self.assertEqual(seen[-1], ("matchday-holder", holder), pipeline)
            self.assertLess(0, fill)
            seeded = [x for x in seen if x[0] == "job" and "src.watcher.seed_copy" in x[2]]
            self.assertEqual(len(seeded), 0 if pipeline == "google" else 1, pipeline)
            self.assertIn("--pipeline," + pipeline, [x[2] for x in seen if x[0] == "job"][0])

    def test_the_watcher_s_writing_phase_runs_from_the_start_to_the_watcher_s_stop(self):
        """The parts are deployed with WATCHER_RUNS=none until `start` (the starting data is the
        tick's: under `starter` the morning's ticks answered 409 watcher-writes, Fri 2026-12-25),
        with the pipeline's value from `start`, and the jobs again with `none` once the watcher
        has stopped, so the reference publish (the fill job) is not refused."""
        cmd = CommandTest.command(None, [])
        self.assertIs(cmd.cfg["watcher_writes"], False)
        seen, real = [], (mc.deploy_parts, mc.step_read_back, mc.deploy_starter)
        mc.deploy_parts = lambda c: seen.append(("parts", c.cfg["watcher_writes"]))
        mc.step_read_back = lambda c: seen.append(("read-back", c.cfg["watcher_writes"]))
        mc.deploy_starter = lambda c, release: seen.append(("starter", c.cfg["watcher_writes"]))
        try:
            cmd.args.pipeline = "watcher-cloudflare"
            cmd.cfg.update(watcher_config("watcher-cloudflare"))
            mc.step_start(cmd)
        finally:
            mc.deploy_parts, mc.step_read_back, mc.deploy_starter = real
        self.assertEqual(seen, [("parts", True), ("read-back", True), ("starter", True)])
        cmd.revision = revision()
        for short, redeployed in ((None, True), ("busy", False)):
            calls = []
            cmd.call = lambda argv, env: calls.append((argv, env)) or (0, "", "")
            cmd.args.short = short
            cmd.cfg["watcher_writes"] = True
            mc.step_watcher_stop(cmd)
            steps = [a[2] for a, _ in calls if a[0] == "bash"]
            self.assertIs(cmd.cfg["watcher_writes"], False)
            self.assertEqual(steps, ["watcher-remove", "matchday-jobs"] if redeployed else ["watcher-remove"], short)

    def test_the_row_store_is_emptied_after_the_setup_and_before_the_morning(self):
        """The setup empties the row store's records, not the row store: the previous run's rows
        made the morning's checks answer row-store-differs (four 500s, Fri 2026-12-25). So the
        fill job runs `matchday.row_store_empty` right after the setup, before the conductor's
        morning makes its first call, and the fill reconciles the past seasons after it."""
        calls = []
        cmd = CommandTest.command(None, [], call=lambda argv, env: calls.append((argv, env)) or (0, "", ""))
        cmd.cfg.update(pipeline_url=config()["pipeline_url"], stand_in_url=config()["stand_in_url"])
        mc.step_starting_data(cmd)
        jobs = [(a[a.index("execute") + 1], a[-1]) for a, _ in calls if a[0] != "bash"]
        names = [j[0] for j in jobs]
        setup = names.index("statbotics-matchday-setup")
        empty = next(i for i, j in enumerate(jobs) if "matchday.row_store_empty" in j[1])
        morning = next(i for i, j in enumerate(jobs) if j[0] == "statbotics-matchday-run" and "morning" in j[1])
        fill = next(i for i, j in enumerate(jobs) if "src.row_store.fill" in j[1])
        self.assertEqual(jobs[empty][0], "statbotics-matchday-fill")
        self.assertEqual((setup + 1, empty + 1, morning + 1), (empty, morning, fill))
        self.assertEqual(mc.EMPTY_ARGS, ["-m", "matchday.row_store_empty"])


class DataAddressAndReadyTest(unittest.TestCase):
    def test_the_data_address_is_attached_once_to_the_rehearsal_s_site_bucket(self):
        fake, said = FakeCloudflare(), []
        cf = mw.Cloudflare("CFTOKEN", "acct", fake, api="https://cf.invalid/client/v4")
        mw.data_address(cf, settings(), say=said.append)
        posts = [r for r in fake.requests if r[0] == "POST"]
        self.assertEqual([p[1] for p in posts], ["/client/v4/accounts/acct/r2/buckets/statbotics-matchday-site/domains/custom"])
        self.assertEqual(json.loads(posts[0][2]), {"domain": "data-matchday-statbotics.popcornpenguins.com",
                                                   "zoneId": "zone1", "enabled": True, "minTLS": "1.2"})
        fake.requests.clear()
        mw.data_address(cf, settings(), say=said.append)
        self.assertEqual([r[0] for r in fake.requests], ["GET"])
        self.assertNotIn("CFTOKEN", "\n".join(said))

    def test_remove_deletes_the_starter_and_its_application_only(self):
        fake, said = FakeCloudflare(), []
        mw.remove(mw.Cloudflare("CFTOKEN", "acct", fake, api="https://cf.invalid/client/v4"), settings(), said.append)
        deletes = [r[1] for r in fake.requests if r[0] == "DELETE"]
        self.assertEqual(deletes, ["/client/v4/accounts/acct/workers/scripts/statbotics-watcher-matchday",
                                   "/client/v4/accounts/acct/containers/applications/app1"])
        self.assertEqual(said[0], "watcher-remove: Worker statbotics-watcher-matchday deleted")

    def test_the_starter_stands_down_before_it_is_removed(self):
        """A deleted starter's watcher went on cycling and billing 10.5 and 15 minutes (the short
        measurement): `watcher-remove` first puts a `stand-down` request on the rehearsal's
        request list and waits for a calendar written after it that says `stood_down`, then
        deletes."""
        class Bucket:
            def __init__(self):
                self.objects, self.written, self.now_ms = {}, [], 0

            def get(self, key):
                if key != "watcher/calendar.json":
                    return None
                if self.written:
                    # The grant took the request at its next alarm and its watcher exited.
                    return json.dumps({"written_ms": self.now_ms, "stood_down": True, "watcher": None}).encode()
                return json.dumps({"written_ms": self.now_ms, "stood_down": False}).encode()

            def get_tagged(self, key):
                return None if key not in self.objects else (self.objects[key], "e1")

            def put_conditional(self, key, data, etag, content_type="application/json"):
                self.objects[key] = data
                self.written.append(json.loads(data))

        fake, said, bucket = FakeCloudflare(), [], Bucket()
        cf = mw.Cloudflare("CFTOKEN", "acct", fake, api="https://cf.invalid/client/v4")
        now = [0.0]
        mw.stand_down(cf, bucket, settings(), 300, clock=lambda: now[0],
                      sleep=lambda s: now.__setitem__(0, now[0] + s), wall_ms=lambda: 0, say=said.append)
        [listed] = bucket.written
        self.assertEqual([(r["kind"], r["by"]) for r in listed["requests"]], [("stand-down", "watcher-remove")])
        self.assertEqual([r for r in fake.requests if r[0] == "DELETE"], [])
        self.assertIn("stood down", said[-1])

    def test_no_grant_that_can_answer_is_not_waited_for(self):
        """A calendar older than CALENDAR_FRESH_S (a starter deployed without its secrets, whose
        grant cannot cycle) or none: nothing is asked and nothing waits."""
        class Stale:
            def __init__(self, body):
                self.body, self.put = body, []

            def get(self, key):
                return self.body

            def get_tagged(self, key):
                return None

            def put_conditional(self, key, data, etag, content_type="application/json"):
                self.put.append(data)

        for body in (None, json.dumps({"written_ms": 0, "stood_down": False}).encode()):
            bucket, said = Stale(body), []
            cf = mw.Cloudflare("CFTOKEN", "acct", FakeCloudflare(), api="https://cf.invalid/client/v4")
            mw.stand_down(cf, bucket, settings(), 300, clock=lambda: 0.0, sleep=lambda s: self.fail("waited"),
                          wall_ms=lambda: (mw.CALENDAR_FRESH_S + 1) * 1000, say=said.append)
            self.assertEqual(bucket.put, [])
            self.assertIn("no grant can answer", said[-1])

    def test_a_starter_that_does_not_stand_down_is_not_removed(self):
        class Silent:
            def get(self, key):
                return json.dumps({"written_ms": 5, "stood_down": False}).encode() if key.endswith("calendar.json") else None

            def get_tagged(self, key):
                return None

            def put_conditional(self, key, data, etag, content_type="application/json"):
                pass

        fake = FakeCloudflare()
        cf = mw.Cloudflare("CFTOKEN", "acct", fake, api="https://cf.invalid/client/v4")
        now = [0.0]
        with self.assertRaisesRegex(mw.Refused, "did not stand down"):
            mw.stand_down(cf, Silent(), settings(), 60, clock=lambda: now[0],
                          sleep=lambda s: now.__setitem__(0, now[0] + s), wall_ms=lambda: 0, say=lambda _: None)
        self.assertEqual([r for r in fake.requests if r[0] == "DELETE"], [])

    def test_ready_is_the_grant_s_calendar_naming_a_ready_watcher(self):
        class Bucket:
            def __init__(self, answers):
                self.answers = answers

            def get(self, key):
                assert key == "watcher/calendar.json"
                return self.answers.pop(0)
        now = [0.0]
        clock, sleep = (lambda: now[0]), (lambda s: now.__setitem__(0, now[0] + s))
        ready = json.dumps({"written_ms": 1, "watcher": {"instance": "w1", "release": "c", "ready": True}}).encode()
        starting = json.dumps({"written_ms": 0, "watcher": {"instance": "w1", "release": "c", "ready": False}}).encode()
        said = []
        got = mw.wait_ready(Bucket([None, starting, ready]), 900, clock, sleep, said.append)
        self.assertEqual(got["instance"], "w1")
        self.assertEqual(now[0], 2 * mw.POLL_S)
        now[0] = 0.0
        with self.assertRaisesRegex(mw.Refused, "no ready watcher"):
            mw.wait_ready(Bucket([starting] * 100), 30, clock, sleep, said.append)


class WatcherCommandTest(unittest.TestCase):
    def test_the_conductor_s_arguments_are_its_parser_s(self):
        s = settings()
        source = (Path(mc.MAIN_DIR) / "backend/matchday/conductor.py").read_text()
        for pipeline, flags in (("watcher", ["--watcher-job", "--project", "--region"]),
                                ("watcher-cloudflare", ["--starter", "--data-address"]), ("google", [])):
            args = mc.conductor_watcher_args(s, watcher_config(pipeline))
            self.assertEqual(args[0::2], flags)
            for flag in flags:
                self.assertIn(f'ru.add_argument("{flag}"', source)
        self.assertEqual(mc.conductor_watcher_args(s, watcher_config("watcher"))[1], "statbotics-matchday-watcher")
        self.assertEqual(mc.watcher_lines_args(s, watcher_config("watcher", run="r")),
                         ["-m", "matchday.watcher_lines", "--run", "r", "--inputs", "statbotics-matchday-inputs",
                          "--season", "2026"])
        self.assertEqual(mc.SEED_COPY_ARGS, ["-m", "src.watcher.seed_copy"])
        self.assertTrue((Path(mc.MAIN_DIR) / "backend/src/watcher/seed_copy.py").is_file())

    def test_a_watcher_run_asks_the_release_for_the_watcher_and_the_plan_for_its_stretch(self):
        for path, text in mc.WATCHER_HOLDS:
            body = (Path(mc.MAIN_DIR) / path).read_text()
            if text is not None:
                self.assertIn(text, body, path)
        out = json.dumps({"plan": {"start_wall": "x", "segments": []}, "disturbances": {}, "window": ["a", "b"],
                          "real_pace_hours": ["c", "d"], "stopped": ["e", "f"], "restart": "g"})
        seen = []
        cmd = CommandTest.command(None, [], call=lambda argv, env: seen.append(argv) or (0, out, ""))
        cmd.args.pipeline = "watcher-cloudflare"
        cmd.cfg["recording"] = "gs://statbotics-matchday-inputs/recordings/2026/"
        mc.step_plan(cmd)
        self.assertIn("--watcher", seen[0])
        self.assertEqual((cmd.cfg["stopped"], cmd.cfg["restart"]), (["e", "f"], "g"))

    def test_a_short_plan_reaches_the_plan_and_needs_its_held_volume_and_a_commit(self):
        out = json.dumps({"plan": {"start_wall": "x", "segments": []}, "disturbances": {}, "window": ["a", "b"],
                          "real_pace_hours": ["c", "d"], "stopped": ["e", "f"], "restart": "g"})
        seen = []
        cmd = CommandTest.command(None, [], call=lambda argv, env: seen.append(argv) or (0, out, ""))
        cmd.args.pipeline, cmd.args.short = "watcher-cloudflare", "busy"
        cmd.cfg["recording"] = "gs://statbotics-matchday-inputs/recordings/2026/"
        mc.step_plan(cmd)
        self.assertEqual(seen[0][seen[0].index("--short") + 1], "busy")

        said = []
        with tempfile.TemporaryDirectory() as root:
            def call(argv, env):
                if argv[:2] == ["git", "-C"] and argv[3] == "rev-parse":
                    return 0, "t" * 40 + "\n", ""
                return 0, "", ""
            cmd = CommandTest.command(None, said, call=call)
            cmd.args.short = "2026-03-07T14:03:00Z"
            with self.assertRaisesRegex(mc.Stop, "PIPELINE=watcher-cloudflare"):
                mc.short_checks(cmd)
            cmd.args.pipeline = "watcher-cloudflare"
            with self.assertRaisesRegex(mc.Stop, "WATCHER_COMMIT"):
                mc.short_checks(cmd)
            cmd.args.watcher_commit = "c" * 40
            with mock.patch.object(mc, "LOCAL_ROOT", root):
                path = mc.short_held_path(cmd)
                self.assertEqual(path, os.path.join(root, "2026-03-21", f"held-short-2026-03-07T140300Z-{'t' * 40}.json"))
                with self.assertRaisesRegex(mc.Stop, "has not held its volume figures"):
                    mc.short_checks(cmd)
                os.makedirs(os.path.dirname(path))
                Path(path).write_text(json.dumps({"expected": {"rows_sent": {"max": 9}}}))
                mc.short_checks(cmd)
        self.assertEqual(cmd.cfg["expected_volume"], {"rows_sent": {"max": 9}})
        self.assertEqual(mc.image_commit(cmd), "c" * 40)
        cmd.args.watcher_commit, cmd.cfg["release"] = None, "r" * 40
        self.assertEqual(mc.image_commit(cmd), "r" * 40)

    def test_a_short_day_cancels_the_conductor_at_the_measurement_s_end(self):
        plan = json.dumps({"start_wall": "2027-01-05T16:00:00Z", "segments": [
            {"from": "2026-03-21T12:00:00Z", "to": "2026-03-21T18:00:00Z", "rate": 6},
            {"from": "2026-03-21T18:00:00Z", "to": "2026-03-21T18:48:00Z", "rate": 1},
            {"from": "2026-03-21T18:48:00Z", "to": "2026-03-22T03:00:00Z", "rate": 6}]})
        self.assertEqual(mc.z(mc.wall_at(plan, datetime(2026, 3, 21, 18, 48, tzinfo=timezone.utc))),
                         "2027-01-05T17:48:00Z")
        with self.assertRaisesRegex(mc.Stop, "outside the plan"):
            mc.wall_at(plan, datetime(2026, 3, 23, tzinfo=timezone.utc))
        calls, now = [], [datetime(2027, 1, 5, 15, 40, tzinfo=timezone.utc)]

        def call(argv, env):
            calls.append(argv)
            if "list" in argv:
                return 0, "statbotics-matchday-run-ab12c\n", ""
            return 0, "", ""
        cmd = CommandTest.command(None, [], call=call)
        cmd.now, cmd.sleep = (lambda: now[0]), (lambda s: now.__setitem__(0, now[0] + timedelta(seconds=s)))
        cmd.args.pipeline, cmd.args.short = "watcher-cloudflare", "busy"
        cmd.cfg.update(watcher_config("watcher-cloudflare", run="r"), plan_text=plan, start_wall="2027-01-05T16:00:00Z",
                       real_pace_hours=["2026-03-21T18:00:00Z", "2026-03-21T18:48:00Z"])
        mc.step_day(cmd)
        self.assertIn("--async", calls[0])
        self.assertEqual(calls[-1][3:7], ["jobs", "executions", "cancel", "statbotics-matchday-run-ab12c"])
        self.assertEqual(now[0], datetime(2027, 1, 5, 17, 51, tzinfo=timezone.utc))  # 3 minutes past the real pace
        self.assertNotIn("conductor_execution", cmd.cfg)
        mc.cancel_conductor(cmd)  # once only
        self.assertEqual(sum(1 for c in calls if "cancel" in c), 1)
        said = []
        cmd.say = said.append
        mc.step_reference(cmd)
        mc.step_comparison(cmd)
        self.assertTrue(said[0].startswith("reference: not made") and said[1].startswith("comparison: not made"))

    def test_the_start_deploys_the_starter_with_the_run_s_plan_and_stops_any_old_instance(self):
        for status, stops in ((200, False), (409, False), (500, True)):
            calls, specs = [], []

            def call(argv, env):
                calls.append(argv)
                if argv[0] == "bash" and argv[2] == "watcher-deploy":
                    specs.append(json.loads(Path(env["MATCHDAY_SPEC"]).read_text()))
                if "secrets" in argv:
                    return 0, "rehearsal-token\n", ""
                return 0, "", ""

            asked = []

            def opener(req, timeout=None):
                asked.append((req.get_method(), req.full_url, req.get_header("Authorization")))
                if status >= 400:
                    raise urllib.error.HTTPError(req.full_url, status, "x", {}, io.BytesIO(b"{}"))
                return _Resp(status, b'{"stopped":"w1"}')

            cmd = mc.Command(SimpleNamespace(day="2026-03-21", pipeline="watcher-cloudflare", project=PROJECT,
                                             region="us-central1", production_service="statbotics-api",
                                             production_bucket="statbotics-staging-site"), settings(), call, lambda: NOW, say=lambda _: None,
                             opener=opener, environ={iso.CF_ACCOUNT_VAR: "acct"})
            cmd.cfg.update(watcher_config("watcher-cloudflare", watcher_image=IMAGE))
            if stops:
                with self.assertRaisesRegex(mc.Stop, "restart answered 500"):
                    mc.deploy_starter(cmd, "c" * 40)
            else:
                mc.deploy_starter(cmd, "c" * 40)
            self.assertEqual(specs[0]["image"], IMAGE)
            self.assertEqual(specs[0]["vars"]["CLOCK_PLAN"], config()["plan_text"])
            self.assertEqual(asked, [("POST", "https://statbotics-watcher-matchday.sub.workers.dev/rehearsal/restart",
                                      "Bearer rehearsal-token")])
            self.assertNotIn("rehearsal-token", json.dumps(calls))

    def test_the_deploy_takes_the_image_s_digest_from_the_build_s_output(self):
        def call(argv, env):
            if argv[0] == "bash" and argv[2] == "watcher-image":
                return 0, f"building…\n{IMAGE}\nOK: watcher-image\n", ""
            return 0, "OK\n", ""
        cmd = mc.Command(SimpleNamespace(day="2026-03-21", pipeline="watcher-cloudflare", project=PROJECT,
                                         region="us-central1", production_service="statbotics-api",
                                         production_bucket="statbotics-staging-site"), settings(), call, lambda: NOW,
                         say=lambda _: None, opener=FakeCloudflare(),
                         environ={iso.CF_TOKEN_VAR: "CFTOKEN", iso.CF_ACCOUNT_VAR: "acct"})
        mc.prepare_cloudflare(cmd, "c" * 40)
        self.assertEqual(cmd.cfg["watcher_image"], IMAGE)
        self.assertEqual((cmd.cfg["zone_id"], cmd.cfg["starter_url"]),
                         ("zone1", "https://statbotics-watcher-matchday.sub.workers.dev"))
        with self.assertRaisesRegex(mc.Stop, "no single image digest"):
            mc.prepare_cloudflare(mc.Command(cmd.args, settings(), lambda a, e: (0, "OK: watcher-image\n", ""),
                                             lambda: NOW, say=lambda _: None), "c" * 40)

    def test_the_watcher_lines_are_copied_after_the_comparison_for_a_watcher_run_only(self):
        names = [n for n, _ in mc.STEPS]
        self.assertEqual(names.index("watcher lines"), names.index("comparison") + 1)
        for pipeline, runs in (("google", 0), ("watcher", 1)):
            calls = []
            cmd = CommandTest.command(None, [], call=lambda argv, env: calls.append(argv) or (0, "", ""))
            cmd.args.pipeline = pipeline
            cmd.cfg.update(run="r")
            mc.step_watcher_lines(cmd)
            self.assertEqual(len(calls), runs, pipeline)
            if runs:
                self.assertIn("statbotics-matchday-fill", calls[0])
                self.assertIn("--args=-m,matchday.watcher_lines,--run,r,--inputs,statbotics-matchday-inputs,"
                              "--season,2026", calls[0])

    def test_the_run_s_end_stops_what_it_started_whatever_the_outcome(self):
        """Ended, failed, interrupted (SIGINT's KeyboardInterrupt, SIGTERM's SystemExit) or with
        the stand-in's scale-down failing: the watcher's job or starter is stopped."""
        def ending(how):
            def step(cmd):
                cmd.deployed = cmd.watcher_started = True
                if how == "fails":
                    raise mc.Stop("the job statbotics-matchday-run failed (exit 1)")
                if how == "sigint":
                    raise KeyboardInterrupt
                if how == "sigterm":
                    sys.exit("matchday: interrupted (SIGTERM)")
            return [("start", step)]

        for pipeline, stop in (("watcher", "matchday-watcher-stop"), ("watcher-cloudflare", "watcher-remove")):
            for how in ("ends", "fails", "sigint", "sigterm", "scale-down fails"):
                with self.subTest(pipeline=pipeline, how=how):
                    steps = []

                    def call(argv, env):
                        if argv[0] == "bash":
                            steps.append(argv[2])
                            if how == "scale-down fails" and argv[2] == "matchday-scale-down":
                                return 1, "", "denied"
                        return 0, "", ""
                    cmd = CommandTest.command(None, [], call)
                    cmd.args.pipeline = pipeline
                    if how == "ends":
                        self.assertEqual(mc.run_steps(cmd, ending(how)), 0)
                    else:
                        with self.assertRaises((SystemExit, KeyboardInterrupt, mc.Stop)):
                            mc.run_steps(cmd, ending(how))
                    self.assertEqual(steps, ["matchday-scale-down", stop])
        # Nothing of the watcher started (the tick's run, or a watcher run stopped before its
        # start): nothing to stop.
        steps = []
        cmd = CommandTest.command(None, [], lambda argv, env: steps.append(argv[2]) or (0, "", ""))
        cmd.args.pipeline = "watcher"
        mc.run_steps(cmd, [("deploy", lambda c: setattr(c, "deployed", True))])
        self.assertEqual(steps, ["matchday-scale-down"])

    def test_sigterm_ends_the_command_through_its_cleanup(self):
        before = signal.getsignal(signal.SIGTERM)
        try:
            mc.stop_on_sigterm()
            with self.assertRaises(SystemExit) as stopped:
                os.kill(os.getpid(), signal.SIGTERM)
            self.assertIn("SIGTERM", str(stopped.exception.code))
        finally:
            signal.signal(signal.SIGTERM, before)

    def test_a_watcher_run_s_reference_puts_back_google_then_publishes_and_goes_on(self):
        for pipeline, code in (("watcher-cloudflare", 0), ("watcher", 1), ("google", 0)):
            calls, said = [], []

            def call(argv, env):
                calls.append(argv)
                return (code if "matchday.reference" in " ".join(argv) else 0), "", "files differ"
            cmd = CommandTest.command(None, said, call)
            cmd.args.pipeline = pipeline
            cmd.cfg.update(run="r", pipeline=pipeline)
            mc.step_reference(cmd)
            if pipeline == "google":
                self.assertEqual(calls, [])
                continue
            setup, ref = calls
            self.assertIn("statbotics-matchday-setup", setup)
            self.assertTrue(setup[-1].startswith("--args=--production,") and setup[-1].endswith(",--google-only"))
            self.assertIn("statbotics-matchday-fill", ref)
            self.assertIn("--args=-m,matchday.reference,--run,r,--inputs,statbotics-matchday-inputs,--season,2026", ref)
            self.assertEqual(any("exit 1" in line for line in said), code == 1)

    def test_a_watcher_run_needs_the_starter_s_token_stored(self):
        def call(argv, env):
            if "secrets" in argv:
                return 0, "matchday-tba-key\nmatchday-row-store-token\nmatchday-r2-access-key-id\n" \
                          "matchday-r2-secret-access-key\n", ""
            return 0, "", ""
        cmd = CommandTest.command(None, [], call)
        cmd.args.pipeline = "watcher-cloudflare"
        with self.assertRaisesRegex(mc.Stop, "matchday-starter-token absent"):
            mc.step_checks(cmd)


FAKE_TOOL = r'''#!/usr/bin/env python3
import json, os, sys, tarfile
args = sys.argv[1:]
name = os.path.basename(sys.argv[0])
with open(os.environ["FAKE_LOG"], "a") as f:
    f.write(json.dumps({"cmd": name, "args": args}) + "\n")
if name == "git":
    out = args[args.index("-o") + 1]
    root = os.environ["FAKE_BACKEND"]
    with tarfile.open(out, "w") as tar:
        tar.add(root, arcname="backend")
elif name == "uv":
    target = args[args.index("--target") + 1]
    os.makedirs(os.path.join(target, "fastapi"), exist_ok=True)
    open(os.path.join(target, "fastapi", "__init__.py"), "w").close()
elif name == "crane" and args[0] == "digest":
    print("sha256:" + "d" * 64)
'''


class ProductionNamesTest(unittest.TestCase):
    """The rehearsal's deploy and the production deploy (watcher_deploy.py, the watcher-in-production
    plan's unit 2) each refuse the other's names, so neither can deploy the other."""

    def test_rehearsal_deploy_refuses_production_names(self):
        s = settings()
        env = dict(line.split("=", 1) for line in (HERE / "ship.env").read_text().splitlines()
                   if "=" in line and not line.startswith("#"))
        production = (env["WATCHER_STARTER"], env["R2_PRIVATE_BUCKET"], "data-statbotics.popcornpenguins.com")
        for name in production:
            with self.assertRaises(mw.Refused):
                mw.watcher_name(name)
        # The rehearsal's starter configuration refuses production's image repository.
        image = f"registry.cloudflare.com/acct/{env['WATCHER_STARTER']}@sha256:" + "b" * 64
        with self.assertRaises(mw.Refused):
            mw.starter_config(Path(mc.MAIN_DIR) / "watcher-starter/wrangler.toml", image, "acct", {}, s)
        # deploy.sh's own check refuses them too.
        text = (HERE / "deploy.sh").read_text()
        functions = "\n".join(re.search(rf"^{f}\(\) {{\n.*?^}}$", text, re.M | re.S).group(0)
                              for f in ("matchday_name", "watcher_name"))
        for name in production + (s["MATCHDAY_STARTER"],):
            done = subprocess.run(["bash", "-c", functions + '\nwatcher_name "$1"', "check", name],
                                  capture_output=True, text=True, timeout=30)
            self.assertEqual(done.returncode == 0, name == s["MATCHDAY_STARTER"], name)
        # And the production deploy refuses every rehearsal name.
        import watcher_deploy as wd
        for kind, name in (("starter", s["MATCHDAY_STARTER"]), ("private_bucket", s["MATCHDAY_R2_PRIVATE_BUCKET"]),
                           ("data_address", s["MATCHDAY_DATA_ADDRESS"])):
            with self.assertRaises(wd.Refused):
                wd.production_name(kind, name)

    def test_the_image_build_pushes_to_the_rehearsal_s_repository_or_production_s_only(self):
        env = dict(line.split("=", 1) for line in (HERE / "ship.env").read_text().splitlines()
                   if "=" in line and not line.startswith("#"))
        self.assertEqual(wi.repository("statbotics-watcher-matchday"), "statbotics-watcher-matchday")
        self.assertEqual(wi.repository(env["WATCHER_STARTER"]), "statbotics-watcher")
        for name in ("statbotics-api", "statbotics-watcher-other", ""):
            with self.assertRaises(wi.Refused):
                wi.repository(name)


BASE = "python:3.11-slim@sha256:d53230baf257e695b3d3096b8bfe47bb24ebde171eb74b9d3c5164cf017849cf"


class WatcherImageTest(unittest.TestCase):
    def test_the_dockerfile_s_instructions_are_the_build_s(self):
        steps = wi.plan((Path(mc.MAIN_DIR) / "backend/Dockerfile.watcher").read_text())
        self.assertEqual((steps["base"], steps["platform"], steps["python"]), (BASE, "linux/amd64", "3.11"))
        self.assertEqual(steps["entrypoint"], ["python", "-m", "src.watcher"])
        self.assertEqual(steps["layers"], [("copy", "requirements.txt", "/app/requirements.txt"),
                                           ("pip", "/app/site", "requirements.txt"),
                                           ("copy", "src", "/app/backend/src"),
                                           ("copy", "matchday/matchday.env", "/app/backend/matchday/matchday.env")])
        self.assertEqual(steps["env"], {"PYTHONPATH": "/app/site:/app/backend", "PYTHONUNBUFFERED": "1"})
        self.assertEqual(steps["expose"], ["8080"])
        # The entry the starter starts is the watcher's (watcher-starter/src/grant.ts).
        grant = (Path(mc.MAIN_DIR) / "watcher-starter/src/grant.ts").read_text()
        self.assertIn('WATCHER_ENTRYPOINT = ["python", "-m", "src.watcher"]', grant)
        # Review L5: the base is named by its digest, never a tag alone.
        for bad in (f"FROM {BASE}\n", "FROM --platform=linux/amd64 python:3.11-slim\n",
                    f"FROM --platform=linux/amd64 {BASE}\nRUN apt-get update\n",
                    f"FROM --platform=linux/amd64 {BASE}\nCOPY ../x /x\n",
                    f"FROM --platform=linux/amd64 {BASE}\nUSER app\n"):
            with self.assertRaises(wi.Refused):
                wi.plan(bad)

    def test_the_build_pushes_the_commit_s_backend_to_the_starter_s_repository_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bin_dir = root / "bin"
            bin_dir.mkdir()
            for tool in ("git", "uv", "crane", "npx"):
                p = bin_dir / tool
                p.write_text(FAKE_TOOL.replace("/usr/bin/env python3", sys.executable, 1))
                p.chmod(0o755)
            backend = root / "backend"
            (backend / "src").mkdir(parents=True)
            (backend / "src" / "a.py").write_text("x = 1\n")
            (backend / "matchday").mkdir()
            (backend / "matchday" / "matchday.env").write_text("A=1\n")
            (backend / "requirements.txt").write_text("fastapi\n")
            (backend / "Dockerfile.watcher").write_text((Path(mc.MAIN_DIR) / "backend/Dockerfile.watcher").read_text())
            log = root / "log.jsonl"
            env = {"PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}", "FAKE_LOG": str(log),
                   "FAKE_BACKEND": str(backend), "POPCORNPENGUINS_CLOUDFLARE_API_TOKEN": "planted-token",
                   "POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID": "acct", "HOME": tmp}
            done = subprocess.run([sys.executable, str(HERE / "watcher_image.py"), "--commit", "c" * 40,
                                   "--repository", "statbotics-watcher-matchday"], env=env, capture_output=True,
                                  text=True, timeout=60)
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertEqual(done.stdout.strip().splitlines()[-1],
                             "registry.cloudflare.com/acct/statbotics-watcher-matchday@sha256:" + "d" * 64)
            calls = [json.loads(line) for line in log.read_text().splitlines()]
            git = [c["args"] for c in calls if c["cmd"] == "git"][0]
            self.assertEqual(git[-2:], ["c" * 40, "backend"])
            [append] = [c["args"] for c in calls if c["cmd"] == "crane" and c["args"][0] == "append"]
            self.assertEqual(append[1:7], ["--platform", "linux/amd64", "--base", BASE, "--new_tag",
                                           "registry.cloudflare.com/acct/statbotics-watcher-matchday:cccccccccccc"])
            self.assertEqual(append.count("--new_layer"), 4)
            [uv] = [c["args"] for c in calls if c["cmd"] == "uv"]
            self.assertIn("x86_64-manylinux_2_28", uv)
            self.assertEqual(uv[uv.index("--only-binary") + 1], ":all:")
            [mutate] = [c["args"] for c in calls if c["cmd"] == "crane" and c["args"][0] == "mutate"]
            self.assertIn("python,-m,src.watcher", mutate)
            self.assertNotIn("planted-token", log.read_text() + done.stdout + done.stderr)
            # Another repository, or a short commit, is refused before anything runs.
            log.write_text("")
            for args in (["--commit", "c" * 40, "--repository", "statbotics-api"],
                         ["--commit", "cccc", "--repository", "statbotics-watcher-matchday"]):
                done = subprocess.run([sys.executable, str(HERE / "watcher_image.py"), *args], env=env,
                                      capture_output=True, text=True, timeout=60)
                self.assertNotEqual(done.returncode, 0)
                self.assertIn("refused", done.stderr)
            self.assertEqual(log.read_text(), "")


if __name__ == "__main__":
    unittest.main()

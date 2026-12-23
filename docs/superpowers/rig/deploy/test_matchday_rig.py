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
import subprocess
import sys
import tarfile
import tempfile
import unittest
import urllib.error
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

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
           "pipeline_url": "https://statbotics-matchday-x-uc.a.run.app"}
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
            "CURRENT_SEASON": "2026", "CLOCK_PLAN": config()["plan_text"], "ROW_STORE_SEND_BUDGET_S": "30"})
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
                                                 "--private", "statbotics-matchday-private"])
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
                               production_service="statbotics-api", production_bucket="statbotics-staging-site")
        return mc.Command(args, settings(), call or (lambda argv, env: (0, "", "")), lambda: NOW, say=said.append)

    def test_command_steps_in_order_and_stops(self):
        self.assertEqual([name for name, _ in mc.STEPS], [
            "checks", "isolation", "plan", "deploy", "read-back", "starting data", "start", "day", "comparison",
            "report"])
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

    def test_only_the_google_pipeline_is_built(self):
        cmd = self.command([])
        cmd.args.pipeline = "cloudflare"
        with self.assertRaisesRegex(mc.Stop, "phase 4"):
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
LOCAL_ONLY = {"matchday-local": "reads matchday-fetch's local folder"}
# Each target's required variables, set so that its first check passes.
TARGET_VARS = ["DAY=2026-03-21", "RUN=r", "SEASON=2026", "FIRST=2026-03-21", "LAST=2026-03-21"]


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
                              "matchday-isolation", "matchday-calibrate", "matchday-local"}, set(targets))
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
        self.assertEqual(set(re.findall(r'"-m", "(matchday\.\w+)"', source)), local | {"matchday.compare"})
        self.assertEqual(local, {"matchday.plan", "matchday.report"})
        seen = []
        args = SimpleNamespace(day="2026-03-21", pipeline="google", project=PROJECT, region="us-central1",
                               production_service="statbotics-api", production_bucket="statbotics-staging-site")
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
        res = self.deploy("matchday-secrets", [[["secrets", "list"], "matchday-tba-key\n", 0], *derived], env=token)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("matchday-tba-key exists", res.stdout)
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


if __name__ == "__main__":
    unittest.main()

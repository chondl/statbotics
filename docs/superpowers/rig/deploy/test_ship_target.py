"""Tests of the Makefile's targets and deploy.sh's scheduler (interfaces 7.1, 7.2).

Each target runs for real under `make`, with fake `gcloud`, `wrangler`, `git` and `yarn` on
PATH that log their arguments and answer from a table, and a local server (test_fakes.FakeServices)
standing in for Cloudflare's R2 interface, Sentry and the mirror's failure check. The checks of
the ship's second part that other units own (ship check, check-prepared) and the build archive's
script are replaced by fake commands; failure_check.py, settings_check.py and sentry_report.py
run for real. What this file shows that no faster test can: the recipes' order, their arguments
and their exit codes as make runs them.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from datetime import datetime, timedelta
from unittest import mock

import test_fakes as fakes
from test_retirement import (API_HOST, CF_ENV, DEPLOY_SH, LEGACY_ACCOUNT, LEGACY_TOKEN, PP_ACCOUNT, PP_TOKEN,
                             FakeCommands, cloudflare)

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", "..", ".."))
BACKEND = os.path.join(REPO, "backend")
COMMIT = "0123456789abcdef0123456789abcdef01234567"
TBA_KEY = "planted-tba-key-" + "7" * 48
CF_TOKEN = "planted-cloudflare-token-xyz"
# The legacy account's pair, the unprefixed names in this repository: the ship uploads the
# legacy account's proxy with them (phase 2). Planted, so no test ever holds a real one.
LEGACY_CF = {"CLOUDFLARE_API_TOKEN": "planted-legacy-token-abc", "CLOUDFLARE_ACCOUNT_ID": "LEGACY_ACCOUNT"}
R2_SECRET = "planted-r2-secret-key-abc"
RUN_APP = "https://statbotics-api-abc123-uc.a.run.app"
WATCHER_IMAGE = "registry.cloudflare.com/ACCOUNT_ID/statbotics-watcher@sha256:" + "d" * 64
# The server's request logs, which quiet-hours reads for the synthetic test's and the rig's own requests.
QUIET_LOGS = ["--project", "statbotics-staging", "--service", "statbotics-api", "--region", "us-central1"]
SERVICE_SETTINGS = ["PROD", "GCS_BUCKET", "TBA_AUTH_KEY", "R2_ACCOUNT_ID", "R2_ACCESS_KEY_ID",
                    "R2_SECRET_ACCESS_KEY", "R2_BUCKET", "BACKEND_URL", "API_BACKEND"]

with open(os.path.join(BACKEND, "src", "failures", "sources.json")) as f:
    SOURCES = json.load(f)["sources"]
JOBS = [s["job"] for s in SOURCES if s["job"]]


def settings_list(kind):
    out = subprocess.run(["python3", "-m", "src.settings", "--list", kind], cwd=BACKEND,
                         capture_output=True, text=True, check=True).stdout
    return out.split()


def service_json(names):
    env = [{"name": n, "value": "x"} if not n.startswith(("TBA", "R2_ACCESS", "R2_SECRET"))
           else {"name": n, "valueFrom": {"secretKeyRef": {"name": n.lower(), "key": "latest"}}} for n in names]
    return json.dumps({"spec": {"template": {"spec": {"containers": [{"env": env}]}}}})


def env_names(value):
    """The names in a gcloud `--set-env-vars`/`--set-secrets` value, `^|^`-delimited or not."""
    sep = ","
    if value.startswith("^"):
        sep, value = value[1], value[3:]
    return [kv.split("=", 1)[0] for kv in value.split(sep) if kv]


def real_site_static(services):
    """The make override that runs the real site_static.py against the faked Cloudflare."""
    return f"SITE_STATIC=python3 {os.path.join(HERE, 'site_static.py')} --api {services.cf_api}"


class MakeCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.services = fakes.FakeServices()

    @classmethod
    def tearDownClass(cls):
        cls.services.close()

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.bin = os.path.join(self.tmp, "bin")
        os.makedirs(self.bin)
        for name in ("gcloud", "wrangler", "git", "yarn", "site_static", "ship_check", "files_check", "check_prepared",
                     "pages_precondition",
                     "probe", "sentry_setup", "api_worker_check", "upload_proxies", "proxy_permissions",
                     "api_routes", "proxy_secrets", "legacy_forward_check", "watcher_image",
                     # watcher_image is replaced; the ship's start checks its tools are on the path.
                     "crane"):
            fakes.fake_bin(self.bin, name)
        self.checkout = os.path.join(self.tmp, "checkout")
        os.makedirs(os.path.join(self.checkout, "frontend", "out"))
        # The release's API Worker settings: the compatibility date every upload names.
        os.makedirs(os.path.join(self.checkout, "api-worker"))
        shutil.copy(os.path.join(HERE, "..", "..", "..", "..", "api-worker", "wrangler.toml"),
                    os.path.join(self.checkout, "api-worker", "wrangler.toml"))
        self.logs = os.path.join(self.tmp, "ship-logs")
        self.log = os.path.join(self.tmp, "calls.jsonl")
        self.answers = [
            ["git", ["branch", "--show-current"], "cph-staging\n", 0],
            ["git", ["status", "--porcelain"], "", 0],
            ["git", ["rev-parse", "HEAD"], COMMIT + "\n", 0],
            ["gcloud", ["--format=json"], service_json(SERVICE_SETTINGS), 0],
            ["gcloud", ["--format=value(status.url)"], RUN_APP + "\n", 0],
            # The project's number, in the rehearsal Worker's SERVER_ORIGIN (test_matchday_worker.py).
            ["gcloud", ["projects", "describe"], "123456789\n", 0],
            ["gcloud", ["secrets", "versions", "access", "latest", "--secret", "r2-secret-access-key"], R2_SECRET, 0],
            ["gcloud", ["secrets", "versions", "access", "latest", "--secret", "r2-access-key-id"], "planted-key-id", 0],
            # The production starter's secrets (watcher_deploy.py), read only when it deploys.
            ["gcloud", ["--secret=tba-auth-key"], TBA_KEY, 0],
            ["gcloud", ["--secret=row-store-token"], "planted-row-store-token", 0],
            # The watcher's image (watcher_image.py, replaced): its pushed reference.
            ["watcher_image", [], WATCHER_IMAGE + "\n", 0],
        ]
        cf = self.services.cloudflare
        cf.buckets.clear()
        cf.buckets["statbotics-private"] = {}
        cf.requests.clear()
        cf.fail.clear()
        cf.scripts.clear()
        cf.applications.clear()
        self.services.sentry.envelopes.clear()
        self.services.sentry.checkins.clear()
        self.services.sentry.refuse = None
        self.services.mirror.failures = (200, {"ok": True, "failing": [], "standing": []})
        self.services.mirror.requests.clear()

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def answer(self, cmd, pattern, out="", code=0):
        self.answers.insert(0, [cmd, pattern, out, code])

    def make(self, target, *overrides, fake_env="R2_SECRET_ACCESS_KEY", env_extra=None, drop=()):
        with open(os.path.join(self.tmp, "answers.json"), "w") as f:
            json.dump(self.answers, f)
        # A suite run by `make test-deploy` must not hand its make's flags (such as -w,
        # which prints "Entering directory") to the make under test.
        # Nor Sentry's real token: the ship checks a token's presence at its start, so it
        # gets a placeholder, and sentry_report.py runs without it (with one, a passed step
        # would ask the real Sentry for its issue).
        inherited = {k: v for k, v in os.environ.items()
                     if k not in ("MAKEFLAGS", "MFLAGS", "MAKELEVEL", "MAKEOVERRIDES", "SENTRY_AUTH_TOKEN")}
        env = dict(inherited, PATH=self.bin + os.pathsep + os.environ["PATH"], FAKE_LOG=self.log,
                   FAKE_ANSWERS=os.path.join(self.tmp, "answers.json"), FAKE_ENV=fake_env,
                   TBA_AUTH_KEY=TBA_KEY, POPCORNPENGUINS_CLOUDFLARE_API_TOKEN=CF_TOKEN,
                   SENTRY_AUTH_TOKEN="placeholder-no-step-uses",
                   POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID="ACCOUNT_ID", **dict(LEGACY_CF, **(env_extra or {})))
        for name in drop:
            env.pop(name, None)
        args = ["make", "-s", "-C", HERE, target, f"DEPLOY_DIR={self.checkout}", f"BACKEND_DIR={BACKEND}",
                f"SHIP_LOG_DIR={self.logs}", f"SENTRY_DSN_SERVER={self.services.dsn('1')}",
                f"SENTRY_DSN_PAGES={self.services.dsn('2')}", f"SENTRY_DSN_MATCHDAY={self.services.dsn('3')}",
                f"CF_API={self.services.cf_api}", f"R2_S3={self.services.s3}",
                f"WORKERS_DEV={self.services.workers_dev}",
                f"API_URL={self.services.url}", "WRANGLER=wrangler", "SITE_STATIC=site_static",
                "SHIP_CHECK_CMD=ship_check", "FILES_CHECK_CMD=files_check", "CHECK_PREPARED_CMD=check_prepared",
                "PAGES_PRECONDITION_CMD=pages_precondition", "API_WORKER_CHECK_CMD=api_worker_check", "PRIVATE_PROBE=probe",
                "UPLOAD_PROXIES_CMD=upload_proxies", "PROXY_PERMISSIONS_CMD=proxy_permissions",
                "API_ROUTES_CMD=api_routes", "PROXY_SECRETS_CMD=proxy_secrets",
                "LEGACY_FORWARD_CHECK_CMD=legacy_forward_check", "WATCHER_IMAGE_BUILD=watcher_image",
                f"SENTRY_REPORT=env -u SENTRY_AUTH_TOKEN python3 {HERE}/sentry_report.py",
                # The fakes start from no switch record (a settled tick), so a ship here declares
                # the tick unless a test names the writer (a later assignment on make's command
                # line wins): ship.env's own value is held by its own test.
                "DATA_WRITER=tick", *overrides]
        p = subprocess.run(args, env=env, capture_output=True, text=True, timeout=120)
        return p.returncode, p.stdout, p.stderr

    def printed(self, var, *overrides):
        """A make variable's value, printed by make itself ($(info)), never through a shell, with
        no Cloudflare credential in the environment, so nothing here can run it."""
        p = subprocess.run(["make", "-s", "-C", HERE, "--eval", f"print-it: ; $(info $({var}))", "print-it",
                            f"DEPLOY_DIR={self.checkout}", f"RELEASE={COMMIT}", *overrides],
                           capture_output=True, text=True,
                           env={k: v for k, v in os.environ.items()
                                if k not in ("MAKEFLAGS", "MFLAGS", "MAKELEVEL") and "CLOUDFLARE" not in k})
        self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout.strip()

    def calls(self, cmd=None):
        """The logged calls, gcloud's leading `--project X` (or `--project=X`) dropped."""
        out = []
        for c in fakes.read_log(self.log):
            if cmd is not None and c["cmd"] != cmd:
                continue
            args = c["args"]
            if args[:1] == ["--project"]:
                args = args[2:]
            elif args[:1] and args[0].startswith("--project="):
                args = args[1:]
            out.append(dict(c, args=args))
        return out

    def index(self, cmd, *words):
        for i, c in enumerate(self.calls()):
            if c["cmd"] == cmd and all(w in c["args"] for w in words):
                return i
        self.fail(f"no call {cmd} {words}")


class Ship(MakeCase):
    _passing = None  # one passing ship, shared by the tests that read it

    def passing_ship(self):
        """Run one passing ship for the class and give each test its calls and ship log."""
        cls = type(self)
        if cls._passing is None:
            rc, out, err = self.make("ship")
            logs = {}
            for n in os.listdir(self.logs):
                if not os.path.isfile(os.path.join(self.logs, n)):
                    continue
                with open(os.path.join(self.logs, n)) as f:
                    logs[n] = f.read()
            cls._passing = (rc, out, err, fakes.read_log(self.log), logs,
                            dict(self.services.cloudflare.buckets["statbotics-private"]),
                            list(self.services.mirror.requests))
        rc, out, err, calls, logs, private, mirror_requests = cls._passing
        with open(self.log, "w") as f:
            f.writelines(json.dumps(c) + "\n" for c in calls)
        os.makedirs(self.logs, exist_ok=True)
        for n, text in logs.items():
            with open(os.path.join(self.logs, n), "w") as f:
                f.write(text)
        self.services.cloudflare.buckets["statbotics-private"] = dict(private)
        self.services.mirror.requests[:] = mirror_requests
        return rc, out, err

    def test_ship_builds_the_image_and_the_export_and_fetches_the_upload_tool_before_the_roll(self):
        rc, out, err = self.passing_ship()
        self.assertEqual(rc, 0, out + err)
        build = self.index("gcloud", "builds", "submit")
        export = self.index("yarn", "export")
        tool = self.index("wrangler", "--version")
        roll = self.index("gcloud", "services", "update")
        stage = self.index("site_static", "stage")
        step_one = self.index("site_static", "step-one")
        shipped = self.index("site_static", "shipped")
        check = self.index("site_static", "check", "--write-also")
        self.assertLess(check, min(build, export, tool))
        self.assertLess(max(build, export, tool), roll)
        self.assertLess(roll, stage)
        # The two-step upload: step one's version, the new build's files asked until served,
        # then the new pages, and only then is the build marked shipped.
        deploys = [i for i, c in enumerate(self.calls()) if c["cmd"] == "wrangler" and "deploy" in c["args"]]
        self.assertEqual(len(deploys), 2)
        first, second = (self.calls()[i]["args"] for i in deploys)
        self.assertTrue(first[first.index("--assets") + 1].endswith("/frontend/out-step-one"), first)
        self.assertTrue(second[second.index("--assets") + 1].endswith("/frontend/out"), second)
        files = self.index("files_check")
        self.assertLess(stage, step_one)
        self.assertLess(step_one, deploys[0])
        self.assertLess(deploys[0], files)
        self.assertLess(files, deploys[1])
        self.assertLess(deploys[1], shipped)
        step_args = self.calls("site_static")[[c["args"][0] for c in self.calls("site_static")].index("step-one")]["args"]
        self.assertIn("--site", step_args)
        self.assertRegex(out, r"ship: live in \d+ s")
        self.assertEqual(out.splitlines()[-1], "ship: ok")
        # The commit reaches the export, and the archive's shipped step, once read.
        self.assertIn(COMMIT, self.calls("site_static")[-1]["args"])
        self.assertEqual(len([c for c in self.calls("git") if "rev-parse" in c["args"]]), 1)
        # The second part ran all three checks, and _started.json was written.
        self.assertTrue(self.calls("ship_check") and self.calls("check_prepared"))
        self.assertIn("--commit", self.calls("ship_check")[0]["args"])
        self.assertTrue([r for r in self.services.mirror.requests if r[0] == "/v3/data/failures" and "since" in r[1]])
        self.assertIn("failures/_started.json", self.services.cloudflare.buckets["statbotics-private"])

    def test_the_ship_s_steps_are_the_contract_s_order_and_check_only_under_tick(self):
        """The writer switch's steps (the watcher-in-production plan, unit 2) in the contract's
        order; under tick with no record, each only checks (the contract's `under_tick`)."""
        with open(os.path.join(BACKEND, "tests", "data", "watcher_production_contract.json")) as f:
            order = json.load(f)["ship_steps"]["order"]
        rc, out, err = self.passing_ship()
        self.assertEqual(rc, 0, out + err)
        self.assertEqual([line[3:] for line in out.splitlines() if line.startswith("== ")][:len(order)], order)
        self.assertIn(f"watcher-image: {WATCHER_IMAGE}", out)
        self.assertRegex(out, r"watcher-settings: the production container's \d+ settings pass src.settings --check watcher")
        self.assertIn("deploy-api-worker: ROW_STORE_HOLDER=none (the switch record)", out)
        self.assertIn(f"writer-switch: record tick settled bound_at=none release={COMMIT[:12]}", out)
        self.assertIn("starter-deploy: no production starter (the switch record is a settled tick)", out)
        self.assertIn("handover-check: no watcher", out)
        rec = self.services.cloudflare.stored("statbotics-private", "watcher/writer_state.json")
        self.assertEqual((rec["writer"], rec["step"], rec["release"]), ("tick", "settled", COMMIT))
        deploy = [c["args"] for c in self.calls("yarn") if "deploy" in c["args"] and "--var" in c["args"]][0]
        self.assertIn("ROW_STORE_HOLDER:none", deploy)
        self.assertFalse([c for c in self.calls("gcloud") if c["args"][:1] == ["scheduler"]])
        # The image is built from the release, for the production starter's repository.
        self.assertTrue(self.printed("WATCHER_IMAGE_BUILD").endswith(
            f"/watcher_image.py --commit {COMMIT} --repository statbotics-watcher"))

    def test_the_export_step_installs_the_site_s_packages_from_the_lockfile_first(self):
        """Seeing-ship review, finding 1: the ship ran `yarn export` only, so a
        checkout whose node_modules predated a new package stopped at the
        export. The install is yarn's own check against the lockfile, a no-op
        when node_modules matches it, with a cache folder of its own."""
        rc, out, err = self.passing_ship()
        self.assertEqual(rc, 0, out + err)
        install = self.index("yarn", "install")
        export = self.index("yarn", "export")
        self.assertLess(install, export)
        args = self.calls("yarn")[0]["args"]
        self.assertEqual(args[0], "install")
        for flag in ("--frozen-lockfile", "--non-interactive"):
            self.assertIn(flag, args)
        cache = args[args.index("--cache-folder") + 1]
        self.assertTrue(os.path.isabs(cache), cache)
        self.assertNotIn(cache.rstrip("/"), (os.path.expanduser("~/.cache/yarn"), "/usr/local/share/.cache/yarn"))

    def test_the_install_s_cache_folder_is_a_setting(self):
        rc, out, err = self.make("ship", f"SHIP_YARN_CACHE={self.tmp}/yarn-cache")
        self.assertEqual(rc, 0, out + err)
        args = self.calls("yarn")[0]["args"]
        self.assertEqual(args[args.index("--cache-folder") + 1], f"{self.tmp}/yarn-cache")

    def test_an_install_that_fails_stops_the_ship_at_the_export_before_the_roll(self):
        self.answer("yarn", ["install"], "error Your lockfile needs to be updated\n", 1)
        rc, out, _ = self.make("ship")
        self.assertNotEqual(rc, 0)
        self.assertEqual(out.splitlines()[-1], "ship: failed (export-site)")
        self.assertFalse([c for c in self.calls("yarn") if "export" in c["args"]])
        self.assertFalse([c for c in self.calls("gcloud") if "update" in c["args"]])

    def test_the_roll_s_update_env_vars_names_equal_list_roll_and_keep_every_other_setting(self):
        rc, out, err = self.passing_ship()
        self.assertEqual(rc, 0, out + err)
        roll = [c["args"] for c in self.calls("gcloud") if c["args"][:3] == ["run", "services", "update"]]
        self.assertEqual(len(roll), 1)
        args = roll[0]
        value = args[args.index("--update-env-vars") + 1]
        self.assertEqual(env_names(value), settings_list("roll"))
        self.assertIn(f"RELEASE_COMMIT={COMMIT}", value)
        self.assertIn(f"SENTRY_DSN={self.services.dsn('1')}", value)
        # The API latency lines' settings come from ship.env, so changing one is a
        # one-line change there and a ship.
        with open(os.path.join(HERE, "ship.env")) as f:
            env = dict(line.strip().split("=", 1) for line in f if "=" in line and not line.startswith("#"))
        for name in settings_list("roll")[3:]:
            if name not in ("BACKEND_URL", "ROW_STORE_SEND_BUDGET_S", "ROW_STORE_RECORDS", "WATCHER_RUNS"):
                self.assertIn(f"{name}={env[name]}", value.split(","))
        # The tick keeps the row store's records in Google's storage, as it always has.
        self.assertIn("ROW_STORE_RECORDS=google", value.split(","))
        self.assertIn("ROW_STORE_RECORDS=google", self.printed("JOB_ENV").split("|"))
        # The send budget is the routing switch's: ship.env's switch names the API Worker
        # since the cutover ship of Fri 2026-12-25.
        self.assertEqual(env["API_ADDRESSES_SERVED_BY"], "statbotics-api-worker")
        self.assertIn(f"ROW_STORE_SEND_BUDGET_S={env['ROW_STORE_SEND_BUDGET_S_API_WORKER']}", value.split(","))
        # BACKEND_URL is the server's own address, read from the service at the roll (phase
        # 3's step 0, interfaces 16.9), never an API address.
        self.assertIn(f"BACKEND_URL={RUN_APP}", value.split(","))
        for flag in ("--set-env-vars", "--clear-env-vars", "--remove-env-vars", "--set-secrets", "--env-vars-file"):
            self.assertNotIn(flag, args)
        self.assertNotIn("deploy", args)

    def test_the_send_budget_follows_the_routing_switch_and_the_documents_state_the_true_lock_bound(self):
        """The budget the roll and the jobs get is the switch's: today's 15 s while the server
        answers API clients, the API Worker's figure once it does. A tick holds the pipeline for
        at most its two sends' budgets (the cycle's publish, the payment) and the one read of the
        tables and its digests a payment cannot cut short (READ_AND_DIGESTS_S, measured): the
        documents state that bound for each value of the switch. Any other value of the switch
        gives no budget, and the ship refuses it before anything changes."""
        read_and_digests_s = 12  # the details file's slowest read (9 s) and digests (3 s)
        with open(os.path.join(HERE, "ship.env")) as f:
            env = dict(line.strip().split("=", 1) for line in f if "=" in line and not line.startswith("#"))
        with open(os.path.join(HERE, "DEPLOY.md")) as f:
            deploy = f.read()
        self.assertEqual(env["ROW_STORE_SEND_BUDGET_S_PROXY"], "15")
        for name in ("ROW_STORE_SEND_BUDGET_S_PROXY", "ROW_STORE_SEND_BUDGET_S_API_WORKER"):
            budget = float(env[name])
            bound = f"{2 * budget + read_and_digests_s:g} s"
            self.assertIn(f"about {bound} ({budget:g} + {budget:g} + {read_and_digests_s})", deploy)
            self.assertIn(f"`{name}`, {budget:g} s a send; a tick holds the lock about {bound} at most", deploy)
        # ship.env's switch names the API Worker since the cutover ship of Fri 2026-12-25.
        self.assertEqual(self.printed("ROW_STORE_SEND_BUDGET_S"), env["ROW_STORE_SEND_BUDGET_S_API_WORKER"])
        self.assertEqual(self.printed("ROW_STORE_SEND_BUDGET_S", "API_ADDRESSES_SERVED_BY=statbotics-proxy"), "15")
        worker = "API_ADDRESSES_SERVED_BY=statbotics-api-worker"
        self.assertEqual(self.printed("ROW_STORE_SEND_BUDGET_S", worker), env["ROW_STORE_SEND_BUDGET_S_API_WORKER"])
        self.assertIn("ROW_STORE_SEND_BUDGET_S=30", self.printed("JOB_ENV", worker).split("|"))
        self.assertEqual(self.printed("ROW_STORE_SEND_BUDGET_S", "API_ADDRESSES_SERVED_BY=elsewhere"), "")
        for bad in (("API_ADDRESSES_SERVED_BY=statbotics-proxy", "ROW_STORE_SEND_BUDGET_S_PROXY=fifteen"),
                    ("ROW_STORE_SEND_BUDGET_S_API_WORKER=thirty",)):
            rc, out, _ = self.make("ship", *bad)
            self.assertNotEqual(rc, 0, bad)
            self.assertIn("must be a number of seconds above 0", out)
            self.assertFalse([c for c in self.calls("gcloud") if "update" in c["args"]])

    def test_the_roll_s_update_secrets_names_equal_list_roll_secrets(self):
        # The row store's token is attached by the roll, so the first ship that needs
        # it is not stopped by settings-check (which leaves these names out).
        rc, out, err = self.passing_ship()
        self.assertEqual(rc, 0, out + err)
        roll = [c["args"] for c in self.calls("gcloud") if c["args"][:3] == ["run", "services", "update"]]
        args = roll[0]
        value = args[args.index("--update-secrets") + 1]
        self.assertEqual(env_names(value), settings_list("roll-secrets"))
        self.assertIn("ROW_STORE_TOKEN=row-store-token:latest", value.split(","))

    def test_the_whole_output_is_in_a_new_ship_log(self):
        rc, out, _ = self.passing_ship()
        # Beside the logs, the folder watcher-images/ keeps each release's watcher image reference.
        logs = [n for n in os.listdir(self.logs) if os.path.isfile(os.path.join(self.logs, n))]
        self.assertEqual(len(logs), 1)
        self.assertRegex(logs[0], r"^\d{8}T\d{6}Z-" + COMMIT[:12] + r"\.log$")
        with open(os.path.join(self.logs, logs[0])) as f:
            self.assertEqual(f.read(), out)
        self.assertEqual(rc, 0)

    def test_the_roll_is_refused_when_the_live_service_lacks_a_setting_it_must_hold(self):
        self.answer("gcloud", ["--format=json"], service_json([n for n in SERVICE_SETTINGS if n != "GCS_BUCKET"]))
        rc, out, _ = self.make("ship")
        self.assertNotEqual(rc, 0)
        self.assertIn("missing setting on the service: GCS_BUCKET", out)
        self.assertEqual(out.splitlines()[-1], "ship: failed (settings-check)")
        self.assertEqual([c for c in self.calls("gcloud") if c["args"][:2] in (["builds", "submit"], ["run", "services"])
                          and "update" in c["args"]], [])
        self.assertFalse(self.calls("wrangler"))

    def test_the_roll_is_refused_when_the_production_service_holds_a_rehearsal_setting(self):
        for name in ("CLOCK_PLAN", "TBA_URL", "CURRENT_SEASON"):
            with self.subTest(name):
                open(self.log, "w").close()
                self.answer("gcloud", ["--format=json"], service_json(SERVICE_SETTINGS + [name]))
                rc, out, _ = self.make("ship")
                self.assertNotEqual(rc, 0)
                self.assertIn(f"rehearsal setting on the production service: {name}", out)
                self.assertEqual(out.splitlines()[-1], "ship: failed (settings-check)")
                self.assertFalse(self.calls("wrangler"))

    def test_files_check_asks_the_new_build_s_files_at_the_site(self):
        p = subprocess.run(["make", "-s", "-C", HERE, "--eval", "print-files-check: ; @echo $(FILES_CHECK_CMD)",
                            "print-files-check", f"DEPLOY_DIR={self.checkout}"], capture_output=True, text=True,
                           env={k: v for k, v in os.environ.items() if k not in ("MAKEFLAGS", "MFLAGS", "MAKELEVEL")})
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("ship_check.py --site https://statbotics.popcornpenguins.com", p.stdout)
        self.assertIn(f"--new-files {self.checkout}/frontend/out", p.stdout)

    def test_new_files_not_served_stop_the_ship_before_the_new_pages_are_uploaded(self):
        # The site then keeps the live build's pages (step one's version), all of whose
        # scripts every version has; the build is not marked shipped.
        self.answer("files_check", [], "FILES CHECK FAILED: 1 problem(s)\n", 1)
        rc, out, _ = self.make("ship")
        self.assertNotEqual(rc, 0)
        self.assertEqual(out.splitlines()[-1], "ship: failed (files-check)")
        self.assertEqual(len([c for c in self.calls("wrangler") if "deploy" in c["args"]]), 1)
        self.assertFalse([c for c in self.calls("site_static") if c["args"][0] == "shipped"])
        self.assertNotIn("ship: live in", out)
        self.assertFalse(self.calls("ship_check"))

    def test_the_second_part_runs_all_three_checks_and_fails_naming_the_failed_one(self):
        self.answer("ship_check", [], "miss: /team/254 answered 404\n", 1)
        self.services.mirror.failures = (503, {"ok": False, "failing": [
            {"source": "tick", "reason": "late", "kind": None, "subject": None, "at": "2026-12-16T03:00:00Z"}],
            "standing": []})
        rc, out, _ = self.make("ship")
        self.assertNotEqual(rc, 0)
        self.assertTrue(self.calls("check_prepared"))
        self.assertEqual(out.splitlines()[-1], "ship: failed (ship-check failure-check)")

    def test_a_failed_step_or_check_is_reported_with_the_commit_and_the_failing_lines(self):
        self.answer("check_prepared", [], "check-prepared: 3 misses\n", 1)
        rc, out, _ = self.make("ship")
        self.assertNotEqual(rc, 0)
        events = self.services.sentry.events()
        self.assertEqual(len(events), 1)
        ev = events[0]
        title, first_step = ev["logentry"]["formatted"].split("\n")
        self.assertEqual(title, f"Deploy failed at check-prepared (release {COMMIT[:12]})")
        log = ev["tags"]["ship_log"]
        self.assertRegex(log, rf"^\d{{8}}T\d{{6}}Z-{COMMIT[:12]}\.log$")
        [named] = [line for line in out.splitlines() if line.startswith("ship: release ")]
        self.assertTrue(named.endswith(f"/ship-logs/{log}"), named)  # the log the ship names
        self.assertEqual(first_step, f"First step: read the ship log {log}; run `make check-prepared`.")
        self.assertEqual(ev["release"], COMMIT)
        self.assertIn("check-prepared: 3 misses", ev["extra"]["lines"])
        self.assertEqual(self.services.sentry.envelopes[0][0], "1")  # the server project

    def test_a_failing_step_s_lines_are_sent_with_the_tba_key_and_the_cloudflare_token_removed(self):
        self.answer("gcloud", ["builds", "submit"], f"step 3 failed: key={TBA_KEY} token={CF_TOKEN}\n", 1)
        rc, out, _ = self.make("ship")
        self.assertNotEqual(rc, 0)
        self.assertEqual(out.splitlines()[-1], "ship: failed (build-api)")
        lines = self.services.sentry.events()[0]["extra"]["lines"]
        self.assertIn("key=[removed] token=[removed]", lines)
        sent = json.dumps(self.services.sentry.envelopes)
        self.assertNotIn(TBA_KEY, sent)
        self.assertNotIn(CF_TOKEN, sent)
        self.assertFalse([c for c in self.calls("gcloud") if "update" in c["args"]])

    def test_a_report_sentry_refuses_is_printed_and_the_ship_s_exit_code_is_unchanged(self):
        self.answer("check_prepared", [], "check-prepared: 3 misses\n", 1)
        rc_accepted, out_accepted, _ = self.make("ship")
        self.services.sentry.refuse = 429
        rc_refused, out_refused, _ = self.make("ship")
        self.assertIn("sentry: not sent: HTTP 429", out_refused)
        self.assertEqual(rc_refused, rc_accepted)
        self.assertEqual(out_refused.splitlines()[-1], out_accepted.splitlines()[-1])

    def test_an_archive_without_its_list_stops_the_ship_before_it_builds_rolls_uploads_or_records(self):
        # The real site_static.py against the faked Cloudflare: the fake command cannot show that
        # the recipe stops on the script's own exit before the first write anywhere.
        private = self.services.cloudflare.buckets["statbotics-private"]
        private["site-builds/files/B1/_buildManifest.js"] = (b"m", "application/octet-stream")
        before = dict(private)
        rc, out, _ = self.make("ship", real_site_static(self.services))
        self.assertNotEqual(rc, 0)
        self.assertEqual(out.splitlines()[-1], "ship: failed (archive-check)")
        self.assertIn("r2://statbotics-private/site-builds has no builds.json", out)
        self.assertFalse(self.calls("yarn") or self.calls("wrangler"))
        self.assertEqual([c["args"] for c in self.calls("gcloud")
                          if {"submit", "update", "storage", "deploy"} & set(c["args"])], [])
        self.assertEqual([r[:2] for r in self.services.cloudflare.requests if r[0] != "GET"], [])
        self.assertEqual(private, before)

    def api_worker_calls(self):
        worker = f"{self.checkout}/api-worker"
        return [c for c in self.calls("yarn") if c["args"][:2] == ["--cwd", worker]]

    def test_the_first_part_runs_api_worker_deps_and_deploy_api_worker_after_upload_tool_and_before_roll(self):
        rc, out, err = self.passing_ship()
        self.assertEqual(rc, 0, out + err)
        # The shared ship ran in another test's checkout: match the folder by its name.
        worker = [c["args"][1] for c in self.calls("yarn") if c["args"][:1] == ["--cwd"]][0]
        self.assertTrue(worker.endswith("/checkout/api-worker"), worker)
        deps = self.index("yarn", "--cwd", worker, "install", "--frozen-lockfile")
        deploy = self.index("yarn", "--cwd", worker, "wrangler", "deploy")
        self.assertLess(self.index("wrangler", "--version"), deps)
        self.assertLess(deps, deploy)
        self.assertLess(deploy, self.index("gcloud", "services", "update"))
        self.assertIn("== api-worker-deps", out)
        self.assertIn("== deploy-api-worker", out)

    def test_deploy_api_worker_sets_the_primary_account_s_credentials_and_passes_the_release_dsn_and_test_address(self):
        # The unprefixed names are the legacy account's in this repository: the deploy
        # must replace them with the primary account's on its own command.
        rc, out, err = self.make("ship", fake_env="CLOUDFLARE_API_TOKEN,CLOUDFLARE_ACCOUNT_ID",
                                 env_extra={"CLOUDFLARE_API_TOKEN": "legacy-token",
                                            "CLOUDFLARE_ACCOUNT_ID": "LEGACY_ACCOUNT"})
        self.assertEqual(rc, 0, out + err)
        # The rehearsal Worker's deploy, the one with --config, is test_matchday_worker.py's.
        [deploy] = [c for c in self.api_worker_calls() if "deploy" in c["args"] and "--config" not in c["args"]]
        sha = lambda v: hashlib.sha256(v.encode()).hexdigest()
        self.assertEqual(deploy["env"], {"CLOUDFLARE_API_TOKEN": sha(CF_TOKEN),
                                         "CLOUDFLARE_ACCOUNT_ID": sha("ACCOUNT_ID")})
        args = deploy["args"]
        given = [args[i + 1] for i, a in enumerate(args) if a == "--var"]
        # Phase 2: the limits' switch from ship.env, and the server's own address, read from
        # the service at the ship, which the copy comparison asks again on a difference.
        # Phase 3's step 0: the probes' switches gone, the test address passed.
        self.assertEqual(given, [f"RELEASE_COMMIT:{COMMIT}", f"SENTRY_DSN:{self.services.dsn('1')}",
                                 "LIMITS_ACT:1", f"SERVER_ORIGIN:{RUN_APP}",
                                 "TEST_ADDRESS:api-test-statbotics.popcornpenguins.com",
                                 "WORKER_NAME:statbotics-api-worker", "ROW_STORE_HOLDER:none"])
        self.assertNotIn(CF_TOKEN, json.dumps(args))

    def test_deploy_api_worker_fails_when_the_server_s_own_address_cannot_be_read(self):
        self.answer("gcloud", ["--format=value(status.url)"], "", 0)
        rc, out, _ = self.make("ship")
        self.assertNotEqual(rc, 0)
        self.assertIn("no run.app address read for statbotics-api", out)
        self.assertEqual(out.splitlines()[-1], "ship: failed (deploy-api-worker)")
        self.assertFalse([c for c in self.api_worker_calls() if "deploy" in c["args"]])
        self.assertFalse(self.calls("upload_proxies"))

    def test_the_first_part_runs_upload_proxies_after_deploy_api_worker_and_before_the_roll(self):
        rc, out, err = self.passing_ship()
        self.assertEqual(rc, 0, out + err)
        worker = [c["args"][1] for c in self.calls("yarn") if c["args"][:1] == ["--cwd"]][0]
        deploy = self.index("yarn", "--cwd", worker, "wrangler", "deploy")
        upload = self.index("upload_proxies")
        self.assertLess(deploy, upload)
        self.assertLess(upload, self.index("gcloud", "services", "update"))
        self.assertEqual(len(self.calls("upload_proxies")), 1)
        self.assertLess(out.index("== deploy-api-worker"), out.index("== upload-proxies"))
        self.assertLess(out.index("== upload-proxies"), out.index("== roll"))

    def test_the_first_part_runs_api_routes_after_roll_and_before_upload_files(self):
        rc, out, err = self.passing_ship()
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(len(self.calls("api_routes")), 1)
        self.assertLess(self.index("gcloud", "services", "update"), self.index("api_routes"))
        self.assertLess(self.index("api_routes"), self.index("site_static", "stage"))
        self.assertLess(out.index("== roll"), out.index("== api-routes"))
        self.assertLess(out.index("== api-routes"), out.index("== upload-files"))

    def test_the_first_part_runs_legacy_forward_check_directly_after_the_proxies_upload_before_the_roll(self):
        # The phase 3 review's finding 3: its subject (both proxies and the API Worker) is
        # live from upload-proxies on, so a failure stops the ship before the server is
        # rolled or the pages change.
        rc, out, err = self.passing_ship()
        self.assertEqual(rc, 0, out + err)
        steps = re.findall(r"(?m)^== (\S+)$", out)
        self.assertEqual(steps[steps.index("upload-proxies") + 1], "legacy-forward-check")
        self.assertEqual(len(self.calls("legacy_forward_check")), 1)
        self.assertLess(self.index("upload_proxies"), self.index("legacy_forward_check"))
        self.assertLess(self.index("legacy_forward_check"), self.index("gcloud", "services", "update"))
        self.assertLess(self.index("legacy_forward_check"), self.index("api_routes"))

    def test_a_missing_sentry_auth_token_fails_the_ship_before_anything_is_built_naming_it(self):
        # legacy-forward-check reads Sentry; its token's presence is checked by name at the
        # ship's start (presence only).
        rc, out, err = self.make("ship", drop=("SENTRY_AUTH_TOKEN",))
        self.assertNotEqual(rc, 0)
        self.assertIn("SENTRY_AUTH_TOKEN is not set", out + err)
        self.assertFalse(self.calls("gcloud") or self.calls("yarn") or self.calls("upload_proxies"))

    def test_the_first_part_runs_proxy_secrets_after_proxy_permissions_before_anything_is_built_or_uploaded(self):
        rc, out, err = self.passing_ship()
        self.assertEqual(rc, 0, out + err)
        steps = re.findall(r"(?m)^== (\S+)$", out)
        self.assertEqual(steps[steps.index("proxy-permissions") + 1], "proxy-secrets")
        self.assertLess(self.index("proxy_secrets"), self.index("gcloud", "builds"))
        self.assertLess(self.index("proxy_secrets"), self.index("upload_proxies"))

    def test_a_proxy_without_its_copy_token_stops_the_ship_before_anything_is_built_or_uploaded(self):
        self.answer("proxy_secrets", [], "proxy-secrets: failed: legacy statbotics-proxy holds no COPY_TOKEN\n", 1)
        rc, out, _ = self.make("ship")
        self.assertNotEqual(rc, 0)
        self.assertEqual(out.splitlines()[-1], "ship: failed (proxy-secrets)")
        self.assertFalse([c for c in self.calls("gcloud") if "builds" in c["args"] or "update" in c["args"]])
        self.assertFalse(self.calls("upload_proxies") or self.api_worker_calls() or self.calls("api_routes"))

    def test_a_failed_api_routes_or_forward_check_stops_the_ship_before_the_pages_are_uploaded(self):
        for step, cmd in (("api-routes", "api_routes"), ("legacy-forward-check", "legacy_forward_check")):
            open(self.log, "w").close()
            self.answers = [a for a in self.answers if a[0] not in ("api_routes", "legacy_forward_check")]
            self.answer(cmd, [], f"{step}: failed\n", 1)
            rc, out, _ = self.make("ship")
            self.assertNotEqual(rc, 0, step)
            self.assertEqual(out.splitlines()[-1], f"ship: failed ({step})")
            self.assertFalse([c for c in self.calls("site_static") if c["args"][0] == "stage"], step)
            self.assertFalse([c for c in self.calls("wrangler") if "deploy" in c["args"]], step)

    def test_a_routing_switch_other_than_the_two_workers_stops_the_ship_before_anything_is_built_naming_it(self):
        for value in ("statbotics-site", "", "proxy"):
            open(self.log, "w").close()
            rc, out, err = self.make("ship", f"API_ADDRESSES_SERVED_BY={value}")
            self.assertNotEqual(rc, 0, value)
            self.assertIn("API_ADDRESSES_SERVED_BY", out + err)
            self.assertIn(f"'{value}'", out + err)
            self.assertFalse(self.calls("gcloud") or self.calls("yarn") or self.calls("proxy_secrets"), value)

    def test_a_data_writer_other_than_tick_or_watcher_stops_the_ship_before_anything_is_built_naming_it(self):
        """The writer switch's declared state (the watcher-in-production plan, interface 1):
        any value but the two is refused before a build, a roll or an upload."""
        for value in ("Tick", "", "starter", "none"):
            open(self.log, "w").close()
            rc, out, err = self.make("ship", f"DATA_WRITER={value}")
            self.assertNotEqual(rc, 0, value)
            self.assertIn(f"DATA_WRITER must be tick or watcher in ship.env, not '{value}'", out + err)
            self.assertFalse(self.calls("gcloud") or self.calls("yarn") or self.calls("proxy_secrets"), value)

    def test_a_tool_the_ship_needs_missing_stops_it_before_anything_is_built_naming_each(self):
        """watcher-image builds and pushes the watcher's image with crane, uv and npx (wrangler):
        each one missing from the path is named at the ship's start, before a build."""
        self.assertEqual(self.printed("SHIP_TOOLS"), "crane uv npx")
        open(self.log, "w").close()
        rc, out, err = self.make("ship", "SHIP_TOOLS=crane no-such-tool-a no-such-tool-b")
        self.assertNotEqual(rc, 0)
        self.assertIn("ERROR: make ship needs no-such-tool-a no-such-tool-b on the path", out + err)
        self.assertFalse(self.calls("gcloud") or self.calls("yarn") or self.calls("watcher_image"))

    def test_watcher_runs_is_derived_from_data_writer_alone_and_given_to_the_roll_and_every_job(self):
        """WATCHER_RUNS is the Makefile's derivation of DATA_WRITER (the contract's
        `data_writer`), in the roll's settings and every Cloud Run job's: `none` under `tick`,
        `starter` under ship.env's `watcher`, its value since the writer switch (W2, Sat
        2026-12-26)."""
        with open(os.path.join(BACKEND, "tests", "data", "writer_state_contract.json")) as f:
            derived = json.load(f)["data_writer"]
        with open(os.path.join(HERE, "ship.env")) as f:
            env = dict(line.strip().split("=", 1) for line in f if "=" in line and not line.startswith("#"))
        self.assertEqual(env["DATA_WRITER"], "watcher")
        for writer in ("tick", "watcher"):
            runs = derived[writer]["WATCHER_RUNS"]
            self.assertEqual(self.printed("WATCHER_RUNS", f"DATA_WRITER={writer}"), runs)
            self.assertIn(f"WATCHER_RUNS={runs}", self.printed("JOB_ENV", f"DATA_WRITER={writer}").split("|"))
            self.assertIn(f"WATCHER_RUNS={runs}", self.printed("ROLL_ENV", f"DATA_WRITER={writer}").split(","))
        self.assertEqual(self.printed("WATCHER_RUNS", "DATA_WRITER=elsewhere"), "")

    def test_ship_env_names_production_s_watcher_resources_as_the_contract_does(self):
        """The production starter's name and its containers' sizes (interface 12): one home,
        ship.env, never a rehearsal name."""
        with open(os.path.join(BACKEND, "tests", "data", "watcher_production_contract.json")) as f:
            names = json.load(f)["ship_env"]
        with open(os.path.join(HERE, "ship.env")) as f:
            env = dict(line.strip().split("=", 1) for line in f if "=" in line and not line.startswith("#"))
        for name, value in names.items():
            self.assertEqual(env[name], value, name)
            self.assertNotIn("matchday", value, name)
        for name in ("WATCHER_SIZE", "NIGHTLY_SIZE"):
            self.assertRegex(env[name], r"^[1-9][0-9]*x[1-9][0-9]*x[1-9][0-9]*$", name)

    def test_api_routes_and_upload_proxies_are_given_the_routing_switch_and_the_release_s_deploy_sh(self):
        for served in ("statbotics-proxy", "statbotics-api-worker"):
            for var, step in (("API_ROUTES_CMD", "api-routes"), ("UPLOAD_PROXIES_CMD", "upload-proxies")):
                words = self.printed(var, f"API_ADDRESSES_SERVED_BY={served}").split()
                self.assertIn(f"API_ADDRESSES_SERVED_BY={served}", words, var)
                self.assertEqual(words[-2:], [f"{self.checkout}/docs/superpowers/rig/deploy/deploy.sh", step])
        # ship.env holds the switch at the API Worker since the cutover ship of Fri 2026-12-25.
        with open(os.path.join(HERE, "ship.env")) as f:
            env = dict(line.strip().split("=", 1) for line in f if "=" in line and not line.startswith("#"))
        self.assertEqual(env["API_ADDRESSES_SERVED_BY"], "statbotics-api-worker")

    def test_proxy_secrets_and_legacy_forward_check_are_given_their_names_and_addresses(self):
        words = self.printed("PROXY_SECRETS_CMD").split()
        self.assertTrue(words[2].endswith("/proxy_secrets.py"), words)
        pairs = dict(zip(words[3::2], words[4::2]))
        self.assertEqual(pairs, {"--api-worker": "statbotics-api-worker", "--proxy": "statbotics-proxy",
                                 "--api": "https://api.cloudflare.com/client/v4"})
        words = self.printed("LEGACY_FORWARD_CHECK_CMD", "API_ADDRESSES_SERVED_BY=statbotics-api-worker").split()
        self.assertTrue(words[2].endswith("/legacy_forward_check.py"), words)
        pairs = dict(zip(words[3::2], words[4::2]))
        self.assertEqual(pairs, {"--served-by": "statbotics-api-worker",
                                 "--legacy": "https://api-statbotics.iterativerefinement.com",
                                 "--primary": "https://api-statbotics.popcornpenguins.com",
                                 "--test": "https://api-test-statbotics.popcornpenguins.com",
                                 "--project": "statbotics-staging", "--secret": "copy-token",
                                 "--release": pairs["--release"]})
        # The release the ship deploys: the check judges only this release's answers.
        self.assertRegex(pairs["--release"], r"^[0-9a-f]{40}$")

    def test_the_files_the_pages_read_first_are_checked_before_anything_changes(self):
        """`pages-precondition`: check_prepared.py over the declared paths a release's pages
        read first (the season-file families), after archive-check and before the build."""
        rc, out, err = self.passing_ship()
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(len(self.calls("pages_precondition")), 1)
        self.assertLess(out.index("== archive-check"), out.index("== pages-precondition"))
        self.assertLess(out.index("== pages-precondition"), out.index("== build-api"))
        words = self.printed("PAGES_PRECONDITION_CMD").split()
        self.assertTrue(words[2].endswith("/check_prepared.py"), words)
        self.assertEqual([words[i + 1] for i, w in enumerate(words) if w == "--only"],
                         ["season_figures/{year}", "team_figures/{year}.part={start}"])

    def test_a_missing_file_the_pages_read_first_stops_the_ship_before_it_builds_or_uploads(self):
        self.answer("pages_precondition", [], "MISS https://data/hist/1/season_figures/2019.bin: answers 404\n", 1)
        rc, out, _ = self.make("ship")
        self.assertNotEqual(rc, 0)
        self.assertEqual(out.splitlines()[-1], "ship: failed (pages-precondition)")
        self.assertFalse(self.calls("yarn") or self.calls("wrangler"))
        self.assertEqual([c["args"] for c in self.calls("gcloud") if {"submit", "update"} & set(c["args"])], [])

    def test_both_accounts_log_export_permissions_are_proven_before_anything_is_built_or_uploaded(self):
        rc, out, err = self.passing_ship()
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(len(self.calls("proxy_permissions")), 1)
        self.assertLess(out.index("== settings-check"), out.index("== proxy-permissions"))
        self.assertLess(out.index("== proxy-permissions"), out.index("== archive-check"))
        self.assertLess(self.index("proxy_permissions"), self.index("gcloud", "builds"))
        # The command proves each account's permission with proxy_logs.py --prove. Printed by
        # make itself ($(info)), never through a shell, and with no Cloudflare credential in
        # the environment, so nothing here can run it.
        p = subprocess.run(["make", "-s", "-C", HERE, "--eval", "print-it: ; $(info $(PROXY_PERMISSIONS_CMD))",
                            "print-it"], capture_output=True, text=True,
                           env={k: v for k, v in os.environ.items()
                                if k not in ("MAKEFLAGS", "MFLAGS", "MAKELEVEL") and "CLOUDFLARE" not in k})
        self.assertIn("proxy_logs.py --prove &&", p.stdout)
        self.assertIn("proxy_logs.py --prove --account legacy", p.stdout)

    def test_a_refused_permission_stops_the_ship_before_production_changes(self):
        self.answer("proxy_permissions", [], "statbotics-sentry-logs: refused (403: Authentication error)\n", 1)
        rc, out, _ = self.make("ship")
        self.assertNotEqual(rc, 0)
        self.assertEqual(out.splitlines()[-1], "ship: failed (proxy-permissions)")
        self.assertFalse([c for c in self.calls("gcloud") if "builds" in c["args"] or "update" in c["args"]])
        self.assertFalse(self.calls("upload_proxies") or self.calls("wrangler") or self.api_worker_calls())

    def test_a_failed_proxy_upload_stops_the_ship_before_the_roll(self):
        self.answer("upload_proxies", [], "ERROR: Cloudflare refused PUT /accounts/LEGACY_ACCOUNT/…\n", 1)
        rc, out, _ = self.make("ship")
        self.assertNotEqual(rc, 0)
        self.assertEqual(out.splitlines()[-1], "ship: failed (upload-proxies)")
        self.assertFalse([c for c in self.calls("gcloud") if "update" in c["args"]])

    def test_upload_proxies_uploads_both_accounts_proxies_with_copy_requests_from_ship_env(self):
        p = subprocess.run(["make", "-s", "-C", HERE, "--eval", "print-it: ; @echo $(UPLOAD_PROXIES_CMD)",
                            "print-it", f"DEPLOY_DIR={self.checkout}"], capture_output=True, text=True,
                           env={k: v for k, v in os.environ.items() if k not in ("MAKEFLAGS", "MFLAGS", "MAKELEVEL")})
        self.assertEqual(p.returncode, 0, p.stderr)
        words = p.stdout.split()
        with open(os.path.join(HERE, "ship.env")) as f:
            env = dict(line.strip().split("=", 1) for line in f if "=" in line and not line.startswith("#"))
        self.assertIn(env["COPY_REQUESTS"], ("0", "1"))
        self.assertIn(f"COPY_REQUESTS={env['COPY_REQUESTS']}", words)
        for setting in ("PROJECT_ID=statbotics-staging", "REGION=us-central1", "API_SERVICE=statbotics-api"):
            self.assertIn(setting, words)
        # The release's own deploy.sh, so the proxies' scripts are the deploy checkout's.
        self.assertEqual(words[-2:], [f"{self.checkout}/docs/superpowers/rig/deploy/deploy.sh", "upload-proxies"])
        p = subprocess.run(["make", "-s", "-C", HERE, "--eval", "print-it: ; @echo $(UPLOAD_PROXIES_CMD)",
                            "print-it", f"DEPLOY_DIR={self.checkout}", "COPY_REQUESTS=1"],
                           capture_output=True, text=True,
                           env={k: v for k, v in os.environ.items() if k not in ("MAKEFLAGS", "MFLAGS", "MAKELEVEL")})
        self.assertIn("COPY_REQUESTS=1", p.stdout.split())

    def test_every_wrangler_upload_names_the_one_compatibility_date(self):
        # The API Worker, both steps of the site: each `wrangler deploy` names the date of
        # api-worker/wrangler.toml, the one the tests run at (proxies: test_proxy_scripts.py).
        import compatibility_date
        date = compatibility_date.compatibility_date(os.path.join(self.checkout, "api-worker", "wrangler.toml"))
        for var in ("DEPLOY_API_WORKER_CMD", "SITE_DEPLOY"):
            # Printed by make itself, never through a shell, with no Cloudflare credential.
            p = subprocess.run(["make", "-s", "-C", HERE, "--eval", f"print-it: ; $(info $({var}))",
                                "print-it", f"DEPLOY_DIR={self.checkout}"], capture_output=True, text=True,
                               env={k: v for k, v in os.environ.items()
                                    if k not in ("MAKEFLAGS", "MFLAGS", "MAKELEVEL") and "CLOUDFLARE" not in k})
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertIn(f"--compatibility-date {date}", p.stdout, var)

    def test_a_missing_legacy_token_fails_the_ship_before_anything_is_built_naming_it(self):
        for name in ("CLOUDFLARE_API_TOKEN", "CLOUDFLARE_ACCOUNT_ID"):
            open(self.log, "w").close()
            rc, out, err = self.make("ship", drop=(name,))
            self.assertNotEqual(rc, 0, name)
            self.assertIn(f"{name} is not set", out + err)
            self.assertFalse(self.calls("gcloud") or self.calls("yarn") or self.calls("upload_proxies"), name)

    def test_a_copy_or_limits_switch_other_than_0_or_1_fails_the_ship_before_anything_is_built(self):
        for setting in ("COPY_REQUESTS=yes", "LIMITS_ACT=", "COPY_REQUESTS="):
            open(self.log, "w").close()
            rc, out, err = self.make("ship", setting)
            self.assertNotEqual(rc, 0, setting)
            self.assertIn(setting.split("=")[0], out + err)
            self.assertFalse(self.calls("gcloud") or self.calls("yarn"), setting)

    def test_check_deploy_src_refuses_uncommitted_changes_under_the_proxy_folder(self):
        self.answer("git", ["status", "--porcelain", "--", "backend", "frontend", "api-worker",
                            "docs/superpowers/rig/deploy/proxy"],
                    " M docs/superpowers/rig/deploy/proxy/primary.js\n")
        rc, out, err = self.make("ship")
        self.assertNotEqual(rc, 0)
        self.assertIn("docs/superpowers/rig/deploy/proxy/primary.js", out + err)
        self.assertFalse(self.calls("gcloud") or self.calls("yarn"))

    def test_a_failed_api_worker_deploy_stops_the_ship_before_the_roll(self):
        self.answer("yarn", ["wrangler", "deploy"], "error: custom domain refused\n", 1)
        rc, out, _ = self.make("ship")
        self.assertNotEqual(rc, 0)
        self.assertEqual(out.splitlines()[-1], "ship: failed (deploy-api-worker)")
        self.assertFalse([c for c in self.calls("gcloud") if "update" in c["args"]])

    def test_the_second_part_runs_api_worker_check(self):
        rc, out, err = self.passing_ship()
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(len(self.calls("api_worker_check")), 1)
        self.assertLess(out.index("ship: live in"), out.index("== api-worker-check"))
        self.answer("api_worker_check", [], "api-worker-check: api-statbotics.popcornpenguins.com/* names "
                    "statbotics-api-worker, not statbotics-proxy\n", 1)
        rc, out, _ = self.make("ship")
        self.assertNotEqual(rc, 0)
        self.assertTrue(self.calls("check_prepared"))
        self.assertEqual(out.splitlines()[-1], "ship: failed (api-worker-check)")

    def test_api_worker_check_is_given_the_test_address_the_commit_and_the_worker_the_api_must_name(self):
        p = subprocess.run(["make", "-s", "-C", HERE, "--eval", "print-it: ; @echo $(API_WORKER_CHECK_CMD)",
                            "print-it", f"DEPLOY_DIR={self.checkout}", f"RELEASE={COMMIT}"],
                           capture_output=True, text=True,
                           env={k: v for k, v in os.environ.items() if k not in ("MAKEFLAGS", "MFLAGS", "MAKELEVEL")})
        self.assertEqual(p.returncode, 0, p.stderr)
        words = p.stdout.split()
        self.assertIn("api_worker_check.py", words[2])
        pairs = dict(zip(words[3::2], words[4::2]))
        self.assertEqual(pairs["--address"], "https://api-test-statbotics.popcornpenguins.com")
        self.assertEqual(pairs["--served-by"], "statbotics-api-worker")
        self.assertEqual(pairs["--api-host"], "api-statbotics.popcornpenguins.com")
        self.assertEqual(pairs["--legacy-host"], "api-statbotics.iterativerefinement.com")
        self.assertEqual(pairs["--commit"], COMMIT)

    def test_check_deploy_src_refuses_uncommitted_changes_under_api_worker(self):
        self.answer("git", ["status", "--porcelain", "--", "backend", "frontend", "api-worker"],
                    " M api-worker/src/index.ts\n")
        rc, out, err = self.make("ship")
        self.assertNotEqual(rc, 0)
        self.assertIn("api-worker/src/index.ts", out + err)
        self.assertFalse(self.calls("gcloud") or self.calls("yarn"))

    def test_an_empty_dsn_stops_the_ship_naming_it(self):
        rc, out, err = self.make("ship", "SENTRY_DSN_PAGES=")
        self.assertNotEqual(rc, 0)
        self.assertIn("SENTRY_DSN_PAGES", out + err)
        self.assertFalse(self.calls("gcloud"))

    def test_an_empty_server_dsn_stops_the_ship_before_the_api_worker_is_deployed(self):
        # The API Worker sends nothing to Sentry when its SENTRY_DSN is empty (the silent
        # off its tests rely on); production must never run it so, so the ship refuses first.
        rc, out, err = self.make("ship", "SENTRY_DSN_SERVER=")
        self.assertNotEqual(rc, 0)
        self.assertIn("SENTRY_DSN_SERVER", out + err)
        self.assertFalse(self.calls("gcloud") or self.calls("yarn"))


class Scheduler(MakeCase):
    def test_schedule_creates_or_updates_all_five_jobs_from_the_sources_table(self):
        self.answer("gcloud", ["scheduler", "jobs", "describe"], "", 1)
        self.answer("gcloud", ["scheduler", "jobs", "describe", "statbotics-update"], "", 0)
        rc, out, err = self.make("schedule")
        self.assertEqual(rc, 0, out + err)
        writes = [c["args"] for c in self.calls("gcloud") if c["args"][:2] == ["scheduler", "jobs"]
                  and c["args"][2] in ("create", "update")]
        by_job = {a[4]: a for a in writes}
        self.assertEqual(sorted(by_job), sorted(JOBS))
        self.assertEqual(by_job["statbotics-update"][2], "update")
        self.assertEqual([a[2] for j, a in by_job.items() if j != "statbotics-update"], ["create"] * 4)
        for s in SOURCES:
            if not s["job"]:
                continue
            a = by_job[s["job"]]
            self.assertIn(f"--schedule={s['schedule']}", a)
            self.assertIn(f"--uri={RUN_APP}{s['route']}", a)
            self.assertIn(f"--attempt-deadline={s['deadline_s']}s", a)
            self.assertIn("--max-retry-attempts=0", a)
            self.assertIn("--http-method=GET", a)

    def test_run_job_runs_the_named_source_s_job_and_refuses_a_source_without_one(self):
        rc, out, err = self.make("run-job", "SOURCE=job-tba-sweep")
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(self.calls("gcloud")[-1]["args"][:4], ["scheduler", "jobs", "run", "statbotics-tba-sweep"])
        self.assertIn("us-central1", self.calls("gcloud")[-1]["args"])
        before = len(self.calls("gcloud"))
        rc, out, err = self.make("run-job", "SOURCE=cycle-current")
        self.assertNotEqual(rc, 0)
        self.assertIn("cycle-current", out + err)
        self.assertEqual(len(self.calls("gcloud")), before)

    def test_pause_cron_and_resume_cron_pause_and_resume_the_jobs_and_write_and_delete_the_window(self):
        rc, out, err = self.make("pause-cron", "HOURS=2")
        self.assertEqual(rc, 0, out + err)
        paused = [c["args"][3] for c in self.calls("gcloud") if c["args"][:3] == ["scheduler", "jobs", "pause"]]
        self.assertEqual(sorted(paused), sorted(JOBS))
        data, _ = self.services.cloudflare.buckets["statbotics-private"]["failures/pause.json"]
        window = json.loads(data)
        self.assertEqual(window["by"], "pause-cron")
        rc, out, err = self.make("resume-cron")
        self.assertEqual(rc, 0, out + err)
        resumed = [c["args"][3] for c in self.calls("gcloud") if c["args"][:3] == ["scheduler", "jobs", "resume"]]
        self.assertEqual(sorted(resumed), sorted(JOBS))
        self.assertNotIn("failures/pause.json", self.services.cloudflare.buckets["statbotics-private"])

    def test_a_job_that_will_not_pause_fails_pause_cron(self):
        self.answer("gcloud", ["pause", "statbotics-gc"], "", 1)
        rc, _, _ = self.make("pause-cron")
        self.assertNotEqual(rc, 0)

    def test_reprocess_year_resumes_them_on_failure(self):
        self.answer("gcloud", ["run", "jobs", "execute"], "task failed\n", 1)
        rc, out, err = self.make("reprocess-year", "YEAR=2025")
        self.assertNotEqual(rc, 0)
        calls = self.calls("gcloud")
        execute = self.index("gcloud", "execute")
        resumed = [c["args"][3] for c in calls[execute:] if c["args"][:3] == ["scheduler", "jobs", "resume"]]
        self.assertEqual(sorted(resumed), sorted(JOBS))
        puts = [r for r in self.services.cloudflare.requests if r[0] == "PUT" and r[1].endswith("failures%2Fpause.json")]
        self.assertEqual(len(puts), 1)
        self.assertEqual(json.loads(puts[0][3])["by"], "reprocess-year")
        self.assertNotIn("failures/pause.json", self.services.cloudflare.buckets["statbotics-private"])

    def test_the_reprocess_job_is_given_every_required_setting(self):
        rc, out, err = self.make("reprocess-year", "YEAR=2025")
        self.assertEqual(rc, 0, out + err)
        create = [c["args"] for c in self.calls("gcloud") if c["args"][:3] == ["run", "jobs", "create"]][0]
        names = env_names(create[create.index("--set-env-vars") + 1]) + env_names(create[create.index("--set-secrets") + 1])
        # RELEASE_COMMIT is not a job setting, but sentry.init stamps it on the job's events.
        self.assertEqual(sorted(names), sorted(set(settings_list("job")) | {"RELEASE_COMMIT"}))
        self.assertIn(f"RELEASE_COMMIT={COMMIT}", create[create.index("--set-env-vars") + 1])
        self.assertIn("statbotics-reprocess-2025", create)

    def fill_records_create(self, year):
        rc, out, err = self.make("fill-records", f"YEAR={year}")
        self.assertEqual(rc, 0, out + err)
        return [c["args"] for c in self.calls("gcloud") if c["args"][:3] == ["run", "jobs", "create"]][0]

    def test_fill_records_runs_one_season_s_fill_as_a_job_with_every_required_setting_and_pauses_nothing(self):
        create = self.fill_records_create(2019)
        names = env_names(create[create.index("--set-env-vars") + 1]) + env_names(create[create.index("--set-secrets") + 1])
        self.assertEqual(sorted(names), sorted(set(settings_list("job")) | {"RELEASE_COMMIT"}))
        self.assertIn(f"RELEASE_COMMIT={COMMIT}", create[create.index("--set-env-vars") + 1])
        self.assertIn("statbotics-fill-records-2019", create)
        self.assertIn("rp.fill_season(2019)", create[create.index("--args") + 1])
        self.assertLess(self.index("gcloud", "create"), self.index("gcloud", "execute", "--wait"))
        # The fill takes no pipeline lock and writes no index: the scheduled jobs keep running.
        gcloud = self.calls("gcloud")
        self.assertFalse([c for c in gcloud if c["args"][:2] == ["scheduler", "jobs"]])
        self.assertNotIn("failures/pause.json", self.services.cloudflare.buckets["statbotics-private"])

    def test_fill_records_all_runs_every_season_s_fill(self):
        create = self.fill_records_create("all")
        self.assertIn("statbotics-fill-records-all", create)
        self.assertIn("rp.fill_seasons()", create[create.index("--args") + 1])

    def test_fill_records_refuses_a_year_that_is_neither_a_season_nor_all(self):
        rc, out, err = self.make("fill-records", "YEAR=last")
        self.assertNotEqual(rc, 0)
        self.assertIn("YEAR", out + err)
        self.assertFalse([c for c in self.calls("gcloud") if c["args"][:2] == ["run", "jobs"]])

    def fill_events_order_create(self, year):
        rc, out, err = self.make("fill-events-order", f"YEAR={year}")
        self.assertEqual(rc, 0, out + err)
        return [c["args"] for c in self.calls("gcloud") if c["args"][:3] == ["run", "jobs", "create"]][0]

    def test_fill_events_order_runs_one_season_s_fill_as_a_job_with_every_required_setting_and_pauses_nothing(self):
        create = self.fill_events_order_create(2019)
        names = env_names(create[create.index("--set-env-vars") + 1]) + env_names(create[create.index("--set-secrets") + 1])
        self.assertEqual(sorted(names), sorted(set(settings_list("job")) | {"RELEASE_COMMIT"}))
        self.assertIn(f"RELEASE_COMMIT={COMMIT}", create[create.index("--set-env-vars") + 1])
        self.assertIn("statbotics-fill-events-order-2019", create)
        self.assertIn("eo.fill_season(2019)", create[create.index("--args") + 1])
        self.assertLess(self.index("gcloud", "create"), self.index("gcloud", "execute", "--wait"))
        # The fill takes no pipeline lock and writes no index: the scheduled jobs keep running.
        self.assertFalse([c for c in self.calls("gcloud") if c["args"][:2] == ["scheduler", "jobs"]])
        self.assertNotIn("failures/pause.json", self.services.cloudflare.buckets["statbotics-private"])

    def test_fill_events_order_all_runs_every_season_s_fill(self):
        create = self.fill_events_order_create("all")
        self.assertIn("statbotics-fill-events-order-all", create)
        self.assertIn("eo.fill_seasons()", create[create.index("--args") + 1])

    def test_fill_events_order_refuses_a_year_that_is_neither_a_season_nor_all(self):
        rc, out, err = self.make("fill-events-order", "YEAR=last")
        self.assertNotEqual(rc, 0)
        self.assertIn("YEAR", out + err)
        self.assertFalse([c for c in self.calls("gcloud") if c["args"][:2] == ["run", "jobs"]])

    def fill_season_figures_create(self, *args):
        rc, out, err = self.make("fill-season-figures", *args)
        self.assertEqual(rc, 0, out + err)
        return [c["args"] for c in self.calls("gcloud") if c["args"][:3] == ["run", "jobs", "create"]][0]

    def test_fill_season_figures_runs_every_past_season_as_a_job_and_pauses_nothing(self):
        create = self.fill_season_figures_create()
        names = env_names(create[create.index("--set-env-vars") + 1]) + env_names(create[create.index("--set-secrets") + 1])
        self.assertEqual(sorted(names), sorted(set(settings_list("job")) | {"RELEASE_COMMIT"}))
        self.assertIn("statbotics-season-figures-fill", create)
        self.assertEqual(create[create.index("--args") + 1], "^@@@^-m@@@src.site.season_figures_fill")
        self.assertLess(self.index("gcloud", "create"), self.index("gcloud", "execute", "--wait"))
        # The fill takes no pipeline lock and writes no index: the scheduled jobs keep running.
        self.assertFalse([c for c in self.calls("gcloud") if c["args"][:2] == ["scheduler", "jobs"]])
        self.assertNotIn("failures/pause.json", self.services.cloudflare.buckets["statbotics-private"])

    def test_fill_season_figures_takes_one_season_and_check_only(self):
        create = self.fill_season_figures_create("YEAR=2019", "CHECK_ONLY=1")
        self.assertEqual(create[create.index("--args") + 1],
                         "^@@@^-m@@@src.site.season_figures_fill@@@--year@@@2019@@@--check-only")

    def test_fill_season_figures_refuses_a_year_that_is_not_a_season(self):
        rc, out, err = self.make("fill-season-figures", "YEAR=all")
        self.assertNotEqual(rc, 0)
        self.assertIn("YEAR", out + err)
        self.assertFalse([c for c in self.calls("gcloud") if c["args"][:2] == ["run", "jobs"]])


class RowStoreTargets(MakeCase):
    """The row store's and the API Worker's rig targets (interfaces 11)."""

    def job_create(self, name):
        creates = [c["args"] for c in self.calls("gcloud") if c["args"][:3] == ["run", "jobs", "create"]]
        [create] = [a for a in creates if name in a]
        return create

    def job_args(self, create):
        value = create[create.index("--args") + 1]
        self.assertTrue(value.startswith("^@@@^"), value)
        return value[len("^@@@^"):].split("@@@")

    def test_row_store_fill_pauses_the_scheduled_jobs_and_resumes_them_also_on_failure(self):
        for failing in (False, True):
            self.services.cloudflare.requests.clear()
            if failing:
                self.answer("gcloud", ["run", "jobs", "execute"], "task failed\n", 1)
            start = len(self.calls("gcloud"))
            rc, out, err = self.make("row-store-fill")
            self.assertEqual(rc != 0, failing, out + err)
            calls = self.calls("gcloud")[start:]
            execute = [i for i, c in enumerate(calls) if c["args"][:3] == ["run", "jobs", "execute"]][0]
            paused = [c["args"][3] for c in calls[:execute] if c["args"][:3] == ["scheduler", "jobs", "pause"]]
            resumed = [c["args"][3] for c in calls[execute:] if c["args"][:3] == ["scheduler", "jobs", "resume"]]
            self.assertEqual(sorted(paused), sorted(JOBS))
            self.assertEqual(sorted(resumed), sorted(JOBS))
            puts = [r for r in self.services.cloudflare.requests if r[0] == "PUT" and r[1].endswith("failures%2Fpause.json")]
            # The pause window names the target that opened it.
            self.assertEqual(json.loads(puts[0][3])["by"], "row-store-fill")
            self.assertNotIn("failures/pause.json", self.services.cloudflare.buckets["statbotics-private"])

    def test_the_fill_and_replay_jobs_are_given_every_required_setting(self):
        for target, extra, job in (("row-store-fill", (), "statbotics-row-store-fill"),
                                   ("replay-match-day", ("DAY=2026-03-07", "PUBLISHES=30"), "statbotics-replay")):
            rc, out, err = self.make(target, *extra)
            self.assertEqual(rc, 0, out + err)
            create = self.job_create(job)
            env = create[create.index("--set-env-vars") + 1]
            names = env_names(env) + env_names(create[create.index("--set-secrets") + 1])
            self.assertTrue(set(settings_list("job")) <= set(names), names)
            self.assertIn(f"RELEASE_COMMIT={COMMIT}", env)
            self.assertIn("ROW_STORE_TOKEN=row-store-token:latest", create[create.index("--set-secrets") + 1])
            for flag, value in (("--cpu", "2"), ("--memory", "8Gi"), ("--max-retries", "0")):
                self.assertEqual(create[create.index(flag) + 1], value, (target, flag))
            self.assertLess(self.index("gcloud", "create", job), self.index("gcloud", "execute", job, "--wait"))

    def test_row_store_fill_runs_the_fill_s_command_with_its_options(self):
        rc, out, err = self.make("row-store-fill")
        self.assertEqual(rc, 0, out + err)
        create = self.job_create("statbotics-row-store-fill")
        self.assertEqual(self.job_args(create), ["-m", "src.row_store.fill", "--store", "main"])
        self.assertEqual(create[create.index("--command") + 1], "python")
        env = create[create.index("--set-env-vars") + 1]
        self.assertIn("ROW_STORE_BATCH_ROWS=500", env)
        self.assertIn("ROW_STORE_PAUSE_S=0.05", env)
        rc, out, err = self.make("row-store-fill", "YEAR=2019", "STORE=replay", "CHECK_ONLY=1")
        self.assertEqual(rc, 0, out + err)
        creates = [c["args"] for c in self.calls("gcloud") if c["args"][:3] == ["run", "jobs", "create"]]
        self.assertEqual(self.job_args(creates[-1]),
                         ["-m", "src.row_store.fill", "--store", "replay", "--year", "2019", "--check-only"])

    def test_replay_match_day_runs_the_replay_s_command_and_pauses_nothing(self):
        rc, out, err = self.make("replay-match-day", "DAY=2026-03-07", "PUBLISHES=30")
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(self.job_args(self.job_create("statbotics-replay")),
                         ["-m", "src.row_store.replay", "--season", "2026", "--day", "2026-03-07",
                          "--max-publishes", "30", "--batch-rows", "500", "--pause-s", "0.05"])
        self.assertFalse([c for c in self.calls("gcloud") if c["args"][:2] == ["scheduler", "jobs"]])
        rc, out, err = self.make("replay-match-day", "DAY=2026-03-07", "PUBLISHES=30", "BATCH_ROWS=100", "PAUSE_S=0.2")
        self.assertEqual(rc, 0, out + err)
        creates = [c["args"] for c in self.calls("gcloud") if c["args"][:3] == ["run", "jobs", "create"]]
        self.assertEqual(self.job_args(creates[-1])[-4:], ["--batch-rows", "100", "--pause-s", "0.2"])
        rc, out, err = self.make("replay-match-day", "DAY=list", "SEASON=2026")
        self.assertEqual(rc, 0, out + err)
        creates = [c["args"] for c in self.calls("gcloud") if c["args"][:3] == ["run", "jobs", "create"]]
        self.assertEqual(self.job_args(creates[-1]), ["-m", "src.row_store.replay", "--season", "2026", "--list-days"])

    def test_replay_match_day_refuses_a_list_without_a_season_a_missing_day_and_a_day_without_its_bound(self):
        for extra in (("DAY=list",), (), ("DAY=2026-03-07",), ("DAY=2026-03-07", "PUBLISHES=0"),
                      ("DAY=2026-03-07", "PUBLISHES=all")):
            rc, out, err = self.make("replay-match-day", *extra)
            self.assertNotEqual(rc, 0, extra)
            self.assertRegex(out + err, "SEASON|DAY|PUBLISHES")
        self.assertFalse([c for c in self.calls("gcloud") if c["args"][:2] == ["run", "jobs"]])

    def test_the_probes_targets_and_settings_are_gone(self):
        """Phase 3's step 0 removes the publish probe and the idle probe (the plan's decision 33)."""
        for target in ("row-store-timing", "idle-probes"):
            rc, out, err = self.make(target, "SENTRY_SETUP=sentry_setup")
            self.assertNotEqual(rc, 0, target)
        with open(os.path.join(HERE, "ship.env")) as f:
            names = {line.split("=", 1)[0] for line in f if "=" in line and not line.startswith("#")}
        self.assertFalse(names & {"PUBLISH_PROBE", "IDLE_PROBE", "ROW_STORE_SEND"})

    def test_limits_table_and_copy_differences_call_sentry_setup(self):
        for target, extra in (("limits-table", ()), ("limits-table", ("HOURS=72",)),
                              ("copy-differences", ()), ("copy-differences", ("HOURS=3",))):
            rc, out, err = self.make(target, "SENTRY_SETUP=sentry_setup", *extra)
            self.assertEqual(rc, 0, out + err)
        self.assertEqual([c["args"] for c in self.calls("sentry_setup")], [
            ["limits-table", "--hours", "24"], ["limits-table", "--hours", "72"],
            ["copy-differences", "--hours", "24"], ["copy-differences", "--hours", "3"]])

    def test_copy_token_gives_the_script_the_copy_secret_the_api_worker_the_proxy_and_rotate(self):
        for extra in ((), ("ROTATE=1",)):
            rc, out, err = self.make("copy-token", "ROW_STORE_TOKEN_PY=probe", *extra)
            self.assertEqual(rc, 0, out + err)
        first, second = (c["args"] for c in fakes.read_log(self.log) if c["cmd"] == "probe")
        pairs = dict(zip(first[0::2], first[1::2]))
        self.assertEqual(pairs["--secret"], "copy-token")
        self.assertEqual(pairs["--worker"], "statbotics-api-worker")
        self.assertEqual(pairs["--proxy"], "statbotics-proxy")
        self.assertEqual(pairs["--project"], "statbotics-staging")
        self.assertEqual(pairs["--wrangler"], f"yarn --cwd {self.checkout}/api-worker -s wrangler")
        self.assertNotIn("--rotate", first)
        self.assertEqual(second[-1], "--rotate")
        self.assertLess(self.index("yarn", "install"), self.index("probe"))

    def test_row_store_token_gives_the_script_its_names_and_rotate(self):
        for extra in ((), ("ROTATE=1",)):
            rc, out, err = self.make("row-store-token", "ROW_STORE_TOKEN_PY=probe", *extra)
            self.assertEqual(rc, 0, out + err)
        # The raw log: calls() drops a leading `--project X`, as gcloud's.
        first, second = (c["args"] for c in fakes.read_log(self.log) if c["cmd"] == "probe")
        pairs = dict(zip(first[0::2], first[1::2]))
        self.assertEqual(pairs["--secret"], "row-store-token")
        self.assertEqual(pairs["--worker"], "statbotics-api-worker")
        self.assertEqual(pairs["--project"], "statbotics-staging")
        self.assertEqual(pairs["--wrangler"], f"yarn --cwd {self.checkout}/api-worker -s wrangler")
        self.assertNotIn("--rotate", first)
        self.assertNotIn("--proxy", first)
        self.assertEqual(second[-1], "--rotate")
        # The Worker's packages are installed first, so its pinned wrangler is there.
        self.assertLess(self.index("yarn", "install"), self.index("probe"))

    def test_api_worker_sentry_test_posts_through_the_script_then_reads_the_line_back(self):
        rc, out, err = self.make("api-worker-sentry-test", "API_WORKER_SENTRY_TEST_PY=probe",
                                 "SENTRY_SETUP=sentry_setup")
        self.assertEqual(rc, 0, out + err)
        [call] = [c for c in fakes.read_log(self.log) if c["cmd"] == "probe"]
        pairs = dict(zip(call["args"][0::2], call["args"][1::2]))
        self.assertEqual(pairs, {"--address": "https://api-test-statbotics.popcornpenguins.com",
                                 "--project": "statbotics-staging", "--secret": "row-store-token"})
        self.assertEqual([c["args"] for c in self.calls("sentry_setup")],
                         [["logs-arrived", "--mark", "sentry-test", "--expect", "1"]])
        self.assertLess(self.index("probe"), self.index("sentry_setup"))

    def test_edge_copy_check_runs_the_script_at_the_data_address(self):
        rc, out, err = self.make("edge-copy-check", "EDGE_COPY_CHECK_PY=probe")
        self.assertEqual(rc, 0, out + err)
        [call] = self.calls("probe")
        pairs = dict(zip(call["args"][0::2], call["args"][1::2]))
        self.assertEqual(pairs["--data-url"], "https://data-statbotics.popcornpenguins.com")
        self.assertEqual(pairs["--bucket"], "statbotics-site")
        self.assertEqual(pairs["--zone"], "popcornpenguins.com")

    def test_compare_live_compares_the_server_s_own_address_with_the_test_address(self):
        fakes.fake_bin(self.bin, "node")
        os.makedirs(os.path.join(self.checkout, "api-worker"), exist_ok=True)
        fixture = os.path.join(REPO, "backend", "tests", "data", "api_fixture")
        for extra, headers in (((), False), (("HEADERS=1", "REQUESTS=/tmp/one.txt"), True)):
            rc, out, err = self.make("compare-live", *extra)
            self.assertEqual(rc, 0, out + err)
            args = self.calls("node")[-1]["args"]
            self.assertEqual(args[:3], ["--import", "tsx", "scripts/compare-live.ts"])
            self.assertEqual(args[args.index("--a") + 1], RUN_APP)
            self.assertEqual(args[args.index("--b") + 1], "https://api-test-statbotics.popcornpenguins.com")
            files = args[args.index("--requests") + 1:]
            if headers:
                self.assertEqual(files, ["/tmp/one.txt", "--headers"])
            else:
                self.assertEqual(files, [os.path.join(fixture, "requests_real.txt"),
                                         os.path.join(fixture, "requests_edge.txt")])

    def test_test_runs_test_api_worker_and_prints_its_time(self):
        # The suite's second half runs the proxies' HTTP tests with node; faked like yarn, so the
        # target is tested without the API Worker's packages installed in this checkout.
        fakes.fake_bin(self.bin, "node")
        rc, out, err = self.make("test", "TEST_BACKEND=true", "TEST_FRONTEND=true", "TEST_DEPLOY=true",
                                 "TEST_PAGES=true", "TEST_WATCHER_STARTER=true")
        self.assertEqual(rc, 0, out + err)
        self.assertRegex(out, r"(?m)^test-api-worker: \d+ s$")
        self.assertEqual([c["args"][:2] for c in self.calls("yarn")], [["-s", "install"], ["-s", "vitest"]])
        self.assertIn("--frozen-lockfile", self.calls("yarn")[0]["args"])
        self.assertEqual(self.calls("node")[0]["args"][:2], ["--test", "--test-reporter=dot"])
        self.answer("yarn", ["vitest"], "1 failed\n", 1)
        rc, out, _ = self.make("test-api-worker")
        self.assertNotEqual(rc, 0)
        self.assertRegex(out, r"test-api-worker: \d+ s \(FAILED\)")

    def test_test_runs_the_watcher_starter_s_suite_and_fails_when_it_fails(self):
        quiet = ("TEST_BACKEND=true", "TEST_FRONTEND=true", "TEST_DEPLOY=true", "TEST_PAGES=true",
                 "TEST_API_WORKER=true")
        rc, out, err = self.make("test", *quiet, "TEST_WATCHER_STARTER=true")
        self.assertEqual(rc, 0, out + err)
        self.assertRegex(out, r"(?m)^test-watcher-starter: \d+ s$")
        rc, out, _ = self.make("test", *quiet, "TEST_WATCHER_STARTER=false")
        self.assertNotEqual(rc, 0)
        self.assertRegex(out, r"(?m)^test-watcher-starter: \d+ s \(FAILED\)$")
        self.assertRegex(out, r"(?m)^test: \d+ s in all, FAILED$")

    def test_test_season_file_runs_the_build_s_three_parts_each_timed(self):
        fakes.fake_bin(self.bin, "uv")
        fakes.fake_bin(self.bin, "node")
        rc, out, err = self.make("test-season-file")
        self.assertEqual(rc, 0, out + err)
        self.assertRegex(out, r"(?m)^test-season-file-backend: \d+ s\ntest-season-file-frontend: \d+ s\n"
                              r"test-season-file-pages: \d+ s$")
        [call] = self.calls("uv")
        files = [a for a in call["args"] if a.startswith("tests/")]
        self.assertIn("tests/test_season_figures.py", files)
        self.assertIn("tests/test_season_file_writers.py", files)
        for f in files:  # every file named exists in this checkout's backend
            self.assertTrue(os.path.exists(os.path.join(REPO, "backend", f)), f)
        unit, pages = [c["args"] for c in self.calls("node")]
        self.assertEqual(unit[:2], ["--test", "--test-reporter=dot"])
        self.assertIn("tests/seasonFigures.test.mjs", unit)
        # The page suite's two files alone, over the runner's own test export.
        self.assertEqual(pages, ["tests/pages/run.mjs", "tests/pages/seasonFigures.test.mjs",
                                 "tests/pages/teamFigures.test.mjs"])
        for f in unit[2:] + pages:
            self.assertTrue(os.path.exists(os.path.join(REPO, "frontend", f)), f)
        rc, out, _ = self.make("test-season-file", "TEST_SEASON_FILE_FRONTEND=false")
        self.assertNotEqual(rc, 0)
        self.assertRegex(out, r"test-season-file-frontend: \d+ s \(FAILED\)")
        self.assertRegex(out, r"(?m)^test-season-file-pages: \d+ s$")

    def test_page_load_contained_hands_the_harness_its_commits_and_folder(self):
        fakes.fake_bin(self.bin, "node")
        rc, out, err = self.make("page-load-contained", "EARLIER=" + "a" * 40, "NEW=" + "b" * 40)
        self.assertEqual(rc, 0, out + err)
        args = self.calls("node")[-1]["args"]
        self.assertEqual(args[0], os.path.join(REPO, "docs/superpowers/research/2026-12-11-page-load-performance"
                                                     "/harness/contained.mjs"))
        self.assertTrue(os.path.exists(args[0]), args[0])
        self.assertEqual(args[1:], ["--earlier", "a" * 40, "--new", "b" * 40])
        rc, out, err = self.make("page-load-contained", "NEW_OUT=/tmp/out")
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(self.calls("node")[-1]["args"][1:], ["--new-out", "/tmp/out"])

    def test_test_watcher_runs_the_watcher_s_backend_tests_then_the_starter_s_suite(self):
        fakes.fake_bin(self.bin, "uv")
        rc, out, err = self.make("test-watcher", "TEST_WATCHER_STARTER=true")
        self.assertEqual(rc, 0, out + err)
        self.assertRegex(out, r"(?m)^test-watcher-backend: \d+ s\ntest-watcher-starter: \d+ s$")
        [call] = self.calls("uv")
        self.assertIn("pytest", call["args"])
        # Every watcher test file of this checkout's backend, and no other.
        want = sorted("tests/" + n for n in os.listdir(os.path.join(REPO, "backend", "tests"))
                      if n.startswith("test_watcher_") and n.endswith(".py"))
        self.assertTrue(want)
        self.assertEqual([a for a in call["args"] if a.startswith("tests/")], want)
        rc, out, _ = self.make("test-watcher", "TEST_WATCHER_BACKEND=false", "TEST_WATCHER_STARTER=true")
        self.assertNotEqual(rc, 0)
        self.assertRegex(out, r"test-watcher-backend: \d+ s \(FAILED\)")
        self.assertRegex(out, r"(?m)^test-watcher-starter: \d+ s$")


class Phase3Targets(MakeCase):
    """The rig's targets of phase 3 (interfaces 16.9): the pipeline's paths at the server's own
    address, and the targets that call the phase's scripts with the addresses they name."""

    def pairs(self, args):
        return {a: args[i + 1] for i, a in enumerate(args) if a.startswith("--") and i + 1 < len(args)
                and not args[i + 1].startswith("--")}

    def test_the_rig_s_pipeline_targets_call_the_server_s_own_address(self):
        fakes.fake_bin(self.bin, "curl")
        want = {"reprocess-curr-year": "/v3/data/reset_curr_year", "update-curr-year": "/v3/site/update_curr_year?force=1",
                "tba-sweep": "/v3/data/revalidate_tba", "refresh-teams": "/v3/data/refresh_teams",
                "update-icons": "/v3/data/update_icons?full=true"}
        for target, path in want.items():
            open(self.log, "w").close()
            rc, out, err = self.make(target)
            self.assertEqual(rc, 0, out + err)
            [call] = self.calls("curl")
            self.assertIn(f"{RUN_APP}{path}", call["args"], target)
            self.assertFalse([a for a in call["args"] if "popcornpenguins.com" in a or a.startswith(self.services.url)])
            # The rig's own user agent, so `make outside-callers` can mark its calls.
            self.assertEqual(call["args"][call["args"].index("-A") + 1], f"statbotics-rig (make {target})")
            self.assertLess(self.index("gcloud", "--format=value(status.url)"), self.index("curl"))

    def test_a_pipeline_target_fails_naming_the_service_when_its_own_address_cannot_be_read(self):
        fakes.fake_bin(self.bin, "curl")
        self.answer("gcloud", ["--format=value(status.url)"], "", 0)
        for target in ("reprocess-curr-year", "update-curr-year", "tba-sweep", "refresh-teams", "update-icons"):
            rc, out, err = self.make(target)
            self.assertNotEqual(rc, 0, target)
            self.assertIn("no run.app address read for statbotics-api", out + err)
        self.assertFalse(self.calls("curl"))

    def test_sentry_setup_gives_the_uptime_monitor_the_primary_api_address_s_failure_check(self):
        rc, out, err = self.make("sentry-setup", "SENTRY_SETUP=sentry_setup")
        self.assertEqual(rc, 0, out + err)
        self.assertEqual([c["args"] for c in self.calls("sentry_setup")],
                         [["setup", "--failure-check-url", "https://api-statbotics.popcornpenguins.com/v3/data/failures"]])
        self.assertFalse(self.calls("gcloud"))

    def test_smoke_gives_the_update_call_the_server_s_own_address(self):
        rc, out, err = self.make("smoke", "SMOKE_PY=probe")
        self.assertEqual(rc, 0, out + err)
        pairs = self.pairs(self.calls("probe")[0]["args"])
        self.assertEqual(pairs["--server-url"], RUN_APP)
        self.assertEqual(pairs["--base-url"], self.services.url)

    def test_synthetic_test_checks_the_stated_window_then_runs_the_runner_in_it_with_the_four_addresses(self):
        fakes.fake_bin(self.bin, "node")
        # Whatever window quiet-hours names as the quietest, the run's window is the setting.
        self.answer("sentry_setup", ["quiet-hours"], "hour lines\nquiet-hours: the quietest 6 hours: 19:00 to 01:00 PT\n"
                    "quiet-hours: the window 11:00 to 17:00 PT holds: 19:00 to 01:00 PT has 90 requests a day"
                    " fewer, within the day-to-day noise of 2,288\n")
        run_file = os.path.join(self.tmp, "run.jsonl")
        with open(run_file, "w") as f:
            f.write('{"window": "11-17", "time": "2026-12-22T19:00:00.000Z"}\n')
        for extra in ((), ("PART=http-legacy", f"RESUME={run_file}")):
            rc, out, err = self.make("synthetic-test", "SENTRY_SETUP=sentry_setup", *extra)
            self.assertEqual(rc, 0, out + err)
            args = self.calls("node")[-1]["args"]
            self.assertEqual(args[:3], ["--import", "tsx", "scripts/synthetic-test.ts"])
            pairs = self.pairs(args)
            self.assertEqual(pairs["--server"], RUN_APP)
            self.assertEqual(pairs["--public"], "https://api-statbotics.popcornpenguins.com")
            self.assertEqual(pairs["--legacy"], "https://api-statbotics.iterativerefinement.com")
            self.assertEqual(pairs["--worker"], "https://api-test-statbotics.popcornpenguins.com")
            self.assertEqual(pairs["--catalogue"], f"{self.checkout}/api-worker/scripts/synthetic/catalogue.json")
            self.assertEqual(pairs["--window"], "11-17")
            # The runner reads the tokens it sends from Google's secret store of this project
            # (settled at the phase 3 join).
            self.assertEqual(pairs["--project"], "statbotics-staging")
            if extra:
                self.assertEqual((pairs["--part"], pairs["--resume"]), ("http-legacy", run_file))
            else:
                self.assertNotIn("--part", args)
                self.assertNotIn("--resume", args)
        # The legacy slice asks no server: no window was checked for it.
        self.assertEqual([c["args"] for c in self.calls("sentry_setup")],
                         [["quiet-hours", "--days", "7", "--window", "11-17"] + QUIET_LOGS])
        # The Worker's packages are installed first, so its pinned tsx is there.
        self.assertLess(self.index("yarn", "install"), self.index("node"))

    def test_a_resume_checks_and_runs_in_the_window_its_run_recorded(self):
        # The setting moved to 21-03 after the run started in 11-17: the resume checks 11-17,
        # the window its runner keeps to, and gives the runner the same.
        fakes.fake_bin(self.bin, "node")
        self.answer("sentry_setup", ["quiet-hours"], "quiet-hours: the window 11:00 to 17:00 PT holds\n")
        run_file = os.path.join(self.tmp, "run.jsonl")
        with open(run_file, "w") as f:
            f.write('{"window": "11-17", "time": "2026-12-22T19:00:00.000Z"}\n{"stop": "synthetic-test"}\n')
        rc, out, err = self.make("synthetic-test", "SENTRY_SETUP=sentry_setup", "SYNTHETIC_WINDOW=21-03", f"RESUME={run_file}")
        self.assertEqual(rc, 0, out + err)
        self.assertEqual([c["args"] for c in self.calls("sentry_setup")], [["quiet-hours", "--days", "7", "--window", "11-17"] + QUIET_LOGS])
        self.assertEqual(self.pairs(self.calls("node")[-1]["args"])["--window"], "11-17")
        # A recorded window that does not hold stops the resume before the runner.
        self.answer("sentry_setup", ["quiet-hours"], "quiet-hours: the window 11:00 to 17:00 PT does not hold\n", 1)
        rc, out, err = self.make("synthetic-test", "SENTRY_SETUP=sentry_setup", "SYNTHETIC_WINDOW=21-03", f"RESUME={run_file}")
        self.assertNotEqual(rc, 0)
        self.assertEqual(len(self.calls("node")), 1)
        # A run file that records no window stops it too.
        with open(run_file, "w") as f:
            f.write('{"stop": "synthetic-test"}\n')
        rc, out, err = self.make("synthetic-test", "SENTRY_SETUP=sentry_setup", f"RESUME={run_file}")
        self.assertNotEqual(rc, 0)
        self.assertEqual(len(self.calls("node")), 1)

    def test_synthetic_test_runs_nothing_when_the_stated_window_does_not_hold(self):
        # quiet-hours exits 1 when another window is quieter by more than the day-to-day noise,
        # or when it cannot read or judge the hours.
        fakes.fake_bin(self.bin, "node")
        self.answer("sentry_setup", ["quiet-hours"], "quiet-hours: the window 11:00 to 17:00 PT does not hold\n", 1)
        rc, out, err = self.make("synthetic-test", "SENTRY_SETUP=sentry_setup")
        self.assertNotEqual(rc, 0)
        self.assertIn("does not hold", out + err)
        self.assertFalse(self.calls("node"))

    def test_window_override_reads_quiet_hours_and_runs_the_runner_with_the_owner_s_note(self):
        # The owner's word overrides a refused window: quiet-hours is still read and printed,
        # and the runner is given the note, which it writes to the run file.
        fakes.fake_bin(self.bin, "node")
        self.answer("sentry_setup", ["quiet-hours"], "quiet-hours: the window 11:00 to 17:00 PT does not hold\n", 1)
        run_file = os.path.join(self.tmp, "run.jsonl")
        with open(run_file, "w") as f:
            f.write('{"window": "11-17", "time": "2026-12-22T19:00:00.000Z"}\n')
        note = "the owner, Fri 2026-12-25 09:50 PT: run now"
        rc, out, err = self.make("synthetic-test", "SENTRY_SETUP=sentry_setup", f"RESUME={run_file}", f"WINDOW_OVERRIDE={note}")
        self.assertEqual(rc, 0, out + err)
        self.assertEqual([c["args"] for c in self.calls("sentry_setup")], [["quiet-hours", "--days", "7", "--window", "11-17"] + QUIET_LOGS])
        self.assertIn(f"quiet-hours refused the window 11-17; the owner overrode it: {note}", out)
        pairs = self.pairs(self.calls("node")[-1]["args"])
        self.assertEqual((pairs["--window"], pairs["--window-override"]), ("11-17", note))
        # Without it the same refusal stops the run before the runner.
        rc, out, err = self.make("synthetic-test", "SENTRY_SETUP=sentry_setup", f"RESUME={run_file}")
        self.assertNotEqual(rc, 0)
        self.assertEqual(len(self.calls("node")), 1)

    def test_synthetic_catalogue_runs_the_script_against_the_server_s_own_address(self):
        fakes.fake_bin(self.bin, "node")
        rc, out, err = self.make("synthetic-catalogue")
        self.assertEqual(rc, 0, out + err)
        args = self.calls("node")[-1]["args"]
        self.assertEqual(args[:3], ["--import", "tsx", "scripts/synthetic-test.ts"])
        self.assertIn("--make-catalogue", args)
        pairs = self.pairs(args)
        self.assertEqual(pairs["--server"], RUN_APP)
        self.assertEqual(pairs["--catalogue"], f"{self.checkout}/api-worker/scripts/synthetic/catalogue.json")

    def test_cutover_report_and_quiet_hours_call_sentry_setup_with_their_own_defaults(self):
        for target, extra in (("cutover-report", ("AT=2026-12-20T18:00:00Z",)),
                              ("cutover-report", ("AT=2026-12-20T18:00:00Z", "BEFORE_HOURS=48", "AFTER_HOURS=1",
                                                  "MIN_REQUESTS=10", "MIN_SAMPLE=20")),
                              ("quiet-hours", ()), ("quiet-hours", ("DAYS=3",))):
            rc, out, err = self.make(target, "SENTRY_SETUP=sentry_setup", *extra)
            self.assertEqual(rc, 0, out + err)
        self.assertEqual([c["args"] for c in self.calls("sentry_setup")], [
            ["cutover-report", "--at", "2026-12-20T18:00:00Z", "--before-hours", "72", "--after-hours", "24",
             "--min-requests", "100", "--min-sample", "100"],
            ["cutover-report", "--at", "2026-12-20T18:00:00Z", "--before-hours", "48", "--after-hours", "1",
             "--min-requests", "10", "--min-sample", "20"],
            ["quiet-hours", "--days", "7", "--window", "11-17"] + QUIET_LOGS,
            ["quiet-hours", "--days", "3", "--window", "11-17"] + QUIET_LOGS])
        rc, out, err = self.make("cutover-report", "SENTRY_SETUP=sentry_setup")
        self.assertNotEqual(rc, 0)
        self.assertIn("AT=", out + err)

    def test_outside_callers_legacy_forward_check_and_route_flip_check_call_their_scripts(self):
        rc, out, err = self.make("outside-callers", "OUTSIDE_CALLERS_PY=probe", "SINCE=2026-12-18T17:00:00Z")
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(self.pairs(self.calls("probe")[-1]["args"]),
                         {"--since": "2026-12-18T17:00:00Z", "--project": "statbotics-staging",
                          "--service": "statbotics-api", "--region": "us-central1"})
        rc, out, err = self.make("outside-callers", "OUTSIDE_CALLERS_PY=probe")
        self.assertNotEqual(rc, 0)
        self.assertIn("SINCE=", out + err)
        rc, out, err = self.make("legacy-forward-check")
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(len(self.calls("legacy_forward_check")), 1)
        rc, out, err = self.make("route-flip-check", "ROUTE_FLIP_CHECK_PY=probe")
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(self.pairs(self.calls("probe")[-1]["args"]),
                         {"--zone": "popcornpenguins.com", "--host": "api-route-test-statbotics.popcornpenguins.com",
                          "--api": self.services.cf_api})


class PrivateBucket(MakeCase):
    def test_private_bucket_creates_the_bucket_once_with_no_public_address(self):
        self.services.cloudflare.buckets.clear()
        rc, out, err = self.make("private-bucket")
        self.assertEqual(rc, 0, out + err)
        self.assertIn("statbotics-private created", out)
        rc, out, _ = self.make("private-bucket")
        self.assertIn("statbotics-private exists", out)
        posts = [r for r in self.services.cloudflare.requests if r[0] == "POST"]
        self.assertEqual(len(posts), 1)
        self.assertEqual(json.loads(posts[0][3]), {"name": "statbotics-private"})
        # Nothing touched a custom domain or the public r2.dev address.
        self.assertFalse([r for r in self.services.cloudflare.requests if "domains" in r[1]])

    def test_private_bucket_check_never_prints_the_key(self):
        rc, out, err = self.make("private-bucket-check")
        self.assertEqual(rc, 0, out + err)
        self.assertNotIn(R2_SECRET, out + err)
        probe = self.calls("probe")
        self.assertEqual(len(probe), 1)
        self.assertEqual(probe[0]["env"]["R2_SECRET_ACCESS_KEY"], hashlib.sha256(R2_SECRET.encode()).hexdigest())
        with open(self.log) as f:
            self.assertNotIn(R2_SECRET, f.read())

    def test_a_secret_that_cannot_be_read_stops_the_check(self):
        self.answer("gcloud", ["--secret", "r2-secret-access-key"], "", 1)
        rc, _, _ = self.make("private-bucket-check")
        self.assertNotEqual(rc, 0)
        self.assertFalse(self.calls("probe"))


class SentryTest(MakeCase):
    def test_sentry_test_creates_the_job_with_list_job_s_settings_plus_release_commit_and_sentry_dsn_and_deletes_it(self):
        rc, out, err = self.make("sentry-test", "SENTRY_SETUP=sentry_setup", "SENTRY_TEST_MARK=st-1")
        self.assertEqual(rc, 0, out + err)
        gcloud = self.calls("gcloud")
        create = [c["args"] for c in gcloud if c["args"][:3] == ["run", "jobs", "create"]][0]
        names = env_names(create[create.index("--set-env-vars") + 1]) + env_names(create[create.index("--set-secrets") + 1])
        self.assertEqual(sorted(names), sorted(set(settings_list("job")) | {"RELEASE_COMMIT", "SENTRY_DSN"}))
        self.assertEqual(create[create.index("--args") + 1], "^@@@^-m@@@src.failures.sentry@@@--test@@@--mark@@@st-1")
        self.assertLess(self.index("gcloud", "create"), self.index("gcloud", "execute"))
        self.assertLess(self.index("gcloud", "execute"), self.index("gcloud", "delete"))
        titles = [e["logentry"]["formatted"] for e in self.services.sentry.events()]
        self.assertEqual(titles, [f"Test report from the deploy rig (release {COMMIT[:12]}) st-1"])
        self.assertEqual([l["body"] for l in self.services.sentry.logs()],
                         [f"Test log line from the deploy rig (release {COMMIT[:12]}) st-1"])
        # Both log lines, the server's and the rig's, are read back from Sentry; then the test
        # reports are archived for good, so the issue list stays empty of them.
        self.assertEqual([c["args"] for c in self.calls("sentry_setup")],
                         [["logs-arrived", "--mark", "st-1", "--expect", "2"], ["archive-tests"]])

    def test_sentry_test_fails_when_its_log_lines_are_not_read_back(self):
        self.answer("sentry_setup", ["logs-arrived"], "only 1 of 2\n", 1)
        rc, _, _ = self.make("sentry-test", "SENTRY_SETUP=sentry_setup", "SENTRY_TEST_MARK=st-1")
        self.assertNotEqual(rc, 0)
        self.assertTrue([c for c in self.calls("gcloud") if c["args"][:3] == ["run", "jobs", "delete"]])

    def test_the_sentry_targets_give_the_setup_script_its_arguments(self):
        for target, extra in (("sentry-setup", ()), ("sentry-usage", ()), ("sentry-recent", ("MIN=30",)),
                              ("sentry-recent", ()), ("sentry-recent-logs", ("MIN=30",)), ("sentry-open", ())):
            rc, out, err = self.make(target, "SENTRY_SETUP=sentry_setup", *extra)
            self.assertEqual(rc, 0, out + err)
        self.assertEqual([c["args"] for c in self.calls("sentry_setup")], [
            # Phase 3: the uptime monitor calls the primary API address's failure check, which
            # the API Worker passes through to the server after the cutover.
            ["setup", "--failure-check-url", "https://api-statbotics.popcornpenguins.com/v3/data/failures"],
            ["usage"], ["recent", "--minutes", "30"], ["recent", "--minutes", "60"],
            ["recent-logs", "--minutes", "30"],
            # The failure check at the public address (a read only; no token goes to it).
            ["open", "--failure-check-url", f"{self.services.url}/v3/data/failures"]])

    def test_the_spans_of_the_sentry_reading_targets_are_their_own(self):
        # Another target's span (pause-cron's HOURS, bill's DAYS) never leaks in: each target
        # takes its own default, and a HOURS given wins over a DAYS given.
        for target, extra in (("runs", ()), ("runs", ("HOURS=3",)), ("api-latency", ()),
                              ("api-latency", ("HOURS=1",)), ("api-latency", ("DAYS=7",)),
                              ("api-latency", ("HOURS=1", "DAYS=7")), ("sentry-recent-logs", ())):
            rc, out, err = self.make(target, "SENTRY_SETUP=sentry_setup", *extra)
            self.assertEqual(rc, 0, out + err)
        self.assertEqual([c["args"] for c in self.calls("sentry_setup")], [
            ["runs", "--hours", "24"], ["runs", "--hours", "3"], ["api-latency", "--hours", "24"],
            ["api-latency", "--hours", "1"], ["api-latency", "--days", "7"],
            ["api-latency", "--hours", "1"], ["recent-logs", "--minutes", "60"]])

    def test_pause_cron_and_bill_keep_their_own_defaults(self):
        rc, out, err = self.make("pause-cron")
        self.assertEqual(rc, 0, out + err)
        window = json.loads(self.services.cloudflare.buckets["statbotics-private"]["failures/pause.json"][0])
        span = datetime.fromisoformat(window["until"]) - datetime.fromisoformat(window["written"])
        self.assertEqual(round(span.total_seconds()), 6 * 3600)
        # bill's query by a logging fake in bq's place.
        rc, out, err = self.make("bill", "BQ=probe")
        self.assertEqual(rc, 0, out + err)
        self.assertIn("INTERVAL 30 DAY", " ".join(self.calls("probe")[-1]["args"]))


class Archives(MakeCase):
    def test_archive_compare_exits_1_on_a_difference(self):
        self.answer("site_static", ["list", "--archive", "gs://statbotics-staging-site/site-builds"], "B1 - -\n")
        self.answer("site_static", ["list", "--archive", "r2://statbotics-private/site-builds"], "B1 - -\n")
        rc, out, err = self.make("archive-compare")
        self.assertEqual(rc, 0, out + err)
        self.answer("site_static", ["list", "--archive", "gs://statbotics-staging-site/site-builds"], "")
        rc, out, _ = self.make("archive-compare")
        self.assertNotEqual(rc, 0)

    def test_archive_copy_copies_from_the_read_archive_to_the_other(self):
        # The failing ship reads and writes the private bucket's archive (interfaces 6.2).
        rc, out, err = self.make("archive-copy")
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(self.calls("site_static")[-1]["args"],
                         ["copy", "--from", "r2://statbotics-private/site-builds",
                          "--to", "gs://statbotics-staging-site/site-builds"])

    def test_archive_init_starts_a_new_archive_once_and_no_target_reads_a_source_without_a_list(self):
        # The real site_static.py against the faked Cloudflare, both archives in the private
        # bucket: the targets' arguments and exit codes as make runs the script.
        real, other = real_site_static(self.services), "SITE_ARCHIVE_ALSO=r2://statbotics-private/copy"
        private = self.services.cloudflare.buckets["statbotics-private"]
        for target in ("archive-compare", "archive-copy"):
            rc, out, err = self.make(target, real, other)
            self.assertNotEqual(rc, 0, target)
            self.assertIn("r2://statbotics-private/site-builds has no builds.json", out + err)
        self.assertEqual(private, {})
        rc, out, err = self.make("archive-init", real)
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(json.loads(private["site-builds/builds.json"][0]), [])
        rc, out, err = self.make("archive-init", real)
        self.assertNotEqual(rc, 0)
        self.assertIn("already holds builds.json", out + err)
        # The destination of the first copy has no list yet; that is expected.
        for target in ("archive-copy", "archive-compare"):
            rc, out, err = self.make(target, real, other)
            self.assertEqual(rc, 0, out + err)
        self.assertEqual(json.loads(private["copy/builds.json"][0]), [])


class ReadOnlyChecks(MakeCase):
    def test_health_check_live_runs_the_script_in_local_mode_on_the_pipeline_s_bucket(self):
        # Local mode (PROD=False) needs no R2 key or Sentry address and writes nothing;
        # GCS_BUCKET names production's pipeline bucket, read with the caller's credentials.
        fakes.fake_bin(self.bin, "uv")
        rc, out, err = self.make("health-check-live", fake_env="PROD,GCS_BUCKET")
        self.assertEqual(rc, 0, out + err)
        (call,) = self.calls("uv")
        self.assertEqual(call["args"][-2:], ["python", "scripts/check_health.py"])
        want = {"PROD": "False", "GCS_BUCKET": "statbotics-staging-site"}
        self.assertEqual(call["env"], {k: hashlib.sha256(v.encode()).hexdigest() for k, v in want.items()})


class CreateService(FakeCommands):
    """deploy.sh backend, the service's first-time creation (the phase 3 review's finding
    8): the pipeline's own calls must reach the server's own address from the first
    revision, since the API addresses answer the pipeline's paths 404 after the cutover."""

    def test_the_service_is_created_with_backend_url_its_own_run_app_address(self):
        self.write_state({"services": {"statbotics-api": API_HOST}})
        res = self.run_cmd(["bash", str(DEPLOY_SH), "backend"], extra_env={"R2_ACCOUNT_ID": "acct"})
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        calls = [c["args"] for c in self.calls("gcloud")]
        deploy = next(a for a in calls if a[:2] == ["run", "deploy"])
        env = next(a for a in deploy if a.startswith("--set-env-vars="))
        self.assertNotIn("BACKEND_URL", env)
        self.assertNotIn("api-statbotics", " ".join(deploy))
        update = calls[calls.index(deploy) + 2]
        self.assertEqual(calls[calls.index(deploy) + 1][:3], ["run", "services", "describe"])
        self.assertEqual(update[:4], ["run", "services", "update", "statbotics-api"])
        self.assertIn(f"--update-env-vars=BACKEND_URL=https://{API_HOST}", update)


class UploadProxies(FakeCommands):
    """`deploy.sh upload-proxies`, the ship's `upload-proxies` step (interfaces 10, 11), run for real
    against test_retirement's fake `curl` holding both accounts (what that fake rests on is written
    there). What the proxies' scripts do with `COPY_REQUESTS` is proxy/'s and its own tests'."""

    def upload(self, copy_requests="1", refuse=None):
        state = {"cloudflare": cloudflare(), "services": {"statbotics-api": API_HOST}}
        if refuse:
            state["cloudflare"]["refuse"] = refuse
        self.write_state(state)
        env = CF_ENV | {"PROXY_LOGS": str(self.bin / "proxy_logs.py"), "API_ADDRESSES_SERVED_BY": "statbotics-proxy"}
        if copy_requests is not None:
            env["COPY_REQUESTS"] = copy_requests
        return self.run_cmd(["bash", str(DEPLOY_SH), "upload-proxies"], extra_env=env)

    def events(self):
        return [c for c in map(json.loads, self.log.read_text().splitlines())
                if c["cmd"] == "proxy_logs" or (c["cmd"] == "curl" and c["method"] != "GET")]

    def test_it_uploads_both_accounts_proxies_each_with_its_own_token_then_sets_the_log_export(self):
        for copy in ("0", "1"):
            self.log.write_text("")
            res = self.upload(copy)
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            self.assertIn("OK: upload-proxies", res.stdout)
            events = self.events()
            self.assertEqual([(e["cmd"], e.get("method"), e.get("path"), e.get("token"), e.get("args")) for e in events], [
                ("curl", "PUT", f"/accounts/{LEGACY_ACCOUNT}/workers/scripts/statbotics-proxy", LEGACY_TOKEN, None),
                ("proxy_logs", None, None, None, ["--account", "legacy"]),
                ("curl", "PUT", f"/accounts/{PP_ACCOUNT}/workers/scripts/statbotics-proxy", PP_TOKEN, None),
                ("proxy_logs", None, None, None, [])])
            legacy, primary = events[0]["data"], events[2]["data"]
            self.assertIn("api-statbotics.iterativerefinement.com", legacy)
            self.assertIn(API_HOST, legacy)
            self.assertIn("statbotics.iterativerefinement.com", legacy)
            self.assertIn("api-statbotics.popcornpenguins.com", primary)
            self.assertIn(API_HOST, primary)
            # Neither proxy names the other account's address.
            self.assertNotIn("iterativerefinement.com", primary)
            self.assertNotIn("popcornpenguins.com\":", legacy)

    def test_a_copy_switch_other_than_0_or_1_uploads_nothing_and_names_it(self):
        for copy in (None, "", "yes", "2"):
            self.log.write_text("")
            res = self.upload(copy)
            self.assertNotEqual(res.returncode, 0, copy)
            self.assertIn("COPY_REQUESTS", res.stderr)
            self.assertEqual(self.events(), [], copy)

    def test_a_refused_legacy_upload_stops_before_the_primary_s(self):
        res = self.upload(refuse={"method": "PUT", "path": rf"/accounts/{LEGACY_ACCOUNT}/workers/scripts/"})
        self.assertNotEqual(res.returncode, 0)
        self.assertNotIn("OK: upload-proxies", res.stdout)
        self.assertEqual([e["path"] for e in self.events()],
                         [f"/accounts/{LEGACY_ACCOUNT}/workers/scripts/statbotics-proxy"])
        # The ship log says what state production is in.
        self.assertIn("upload-proxies: stopped in the legacy account; the primary account's proxy is unchanged",
                      res.stdout)

    def test_the_ship_log_says_each_account_s_proxy_as_it_is_uploaded(self):
        res = self.upload("0")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        lines = [l for l in res.stdout.splitlines() if l.startswith("upload-proxies: ")]
        self.assertEqual(lines, ["upload-proxies: the legacy account's proxy uploaded and its log export set",
                                 "upload-proxies: the primary account's proxy uploaded and its log export set"])

    def test_a_refused_primary_upload_says_the_legacy_account_s_proxy_is_this_release_s(self):
        res = self.upload("0", refuse={"method": "PUT", "path": rf"/accounts/{PP_ACCOUNT}/workers/scripts/"})
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("upload-proxies: stopped in the primary account; the legacy account's proxy is this release's",
                      res.stdout)

    def test_a_missing_legacy_token_uploads_nothing_and_names_it(self):
        self.write_state({"cloudflare": cloudflare(), "services": {"statbotics-api": API_HOST}})
        env = {k: v for k, v in CF_ENV.items() if k != "CLOUDFLARE_API_TOKEN"}
        res = self.run_cmd(["bash", str(DEPLOY_SH), "upload-proxies"],
                           extra_env=env | {"COPY_REQUESTS": "1", "PROXY_LOGS": str(self.bin / "proxy_logs.py"),
                                            "API_ADDRESSES_SERVED_BY": "statbotics-proxy"})
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("CLOUDFLARE_API_TOKEN", res.stderr)
        self.assertEqual(self.events(), [])


PRIMARY_ROUTE = "api-statbotics.popcornpenguins.com/*"
ROUTE_TEST_HOST = "api-route-test-statbotics.popcornpenguins.com"


class ApiRoutes(FakeCommands):
    """`deploy.sh api-routes`, the ship's step that points the primary API address's route at the
    routing switch (interfaces 16.2), against test_retirement's fake `curl`. BELIEVED (from
    Cloudflare's documentation, calibrated by the preparatory ship's `api-routes` line):
    `PUT /zones/{zone}/workers/routes/{id}` with `{"pattern", "script"}` changes the route's
    Worker in one write."""

    def run_step(self, served="statbotics-api-worker", routes=None, refuse=None, step="api-routes"):
        cf = cloudflare()
        if routes is not None:
            cf["zones"]["popcornpenguins.com"]["routes"] = routes
        if refuse:
            cf["refuse"] = refuse
        self.write_state({"cloudflare": cf, "services": {"statbotics-api": API_HOST}})
        env = dict(CF_ENV)
        if served is not None:
            env["API_ADDRESSES_SERVED_BY"] = served
        return self.run_cmd(["bash", str(DEPLOY_SH), step], extra_env=env)

    def mutations(self):
        return [c for c in self.calls("curl") if c["method"] != "GET"]

    def test_api_routes_points_the_primary_api_address_s_route_at_the_routing_switch(self):
        res = self.run_step("statbotics-api-worker")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertEqual([(c["method"], c["path"], c["token"], json.loads(c["data"])) for c in self.mutations()],
                         [("PUT", "/zones/zone-pp/workers/routes/zone-pp-r-api", PP_TOKEN,
                           {"pattern": PRIMARY_ROUTE, "script": "statbotics-api-worker"})])
        self.assertIn(f"api-routes: {PRIMARY_ROUTE} names statbotics-api-worker (changed)", res.stdout)
        # Only the primary account's token is used; the legacy zone is not read.
        self.assertEqual({c["token"] for c in self.calls("curl")}, {PP_TOKEN})
        # The way back: the same step with the switch at the proxy writes the proxy back.
        routes = [{"id": "zone-pp-r-api", "pattern": PRIMARY_ROUTE, "script": "statbotics-api-worker"}]
        self.log.write_text("")
        res = self.run_step("statbotics-proxy", routes=routes)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertEqual([json.loads(c["data"]) for c in self.mutations()],
                         [{"pattern": PRIMARY_ROUTE, "script": "statbotics-proxy"}])

    def test_api_routes_writes_nothing_when_the_route_already_names_the_switch(self):
        res = self.run_step("statbotics-proxy")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertEqual(self.mutations(), [])
        self.assertIn(f"api-routes: {PRIMARY_ROUTE} names statbotics-proxy (unchanged)", res.stdout)

    def test_no_route_of_the_primary_api_address_fails_naming_it(self):
        res = self.run_step(routes=[{"id": "r-site", "pattern": "statbotics.popcornpenguins.com/*",
                                     "script": "statbotics-site"}])
        self.assertNotEqual(res.returncode, 0)
        self.assertIn(f"no Worker route {PRIMARY_ROUTE}", res.stderr)
        self.assertEqual(self.mutations(), [])

    def test_a_refused_write_fails_the_step(self):
        res = self.run_step(refuse={"method": "PUT", "path": r"/workers/routes/"})
        self.assertNotEqual(res.returncode, 0)
        self.assertNotIn("OK: api-routes", res.stdout)
        self.assertIn("Cloudflare refused PUT", res.stderr)

    def test_a_routing_switch_other_than_the_two_workers_reads_and_writes_nothing(self):
        for served in (None, "", "statbotics-site"):
            self.log.write_text("")
            res = self.run_step(served)
            self.assertNotEqual(res.returncode, 0, served)
            self.assertIn("API_ADDRESSES_SERVED_BY", res.stderr)
            self.assertEqual(self.calls("curl"), [], served)

    def test_route_test_address_makes_its_placeholder_record_and_its_route_naming_the_proxy_once(self):
        res = self.run_step(step="route-test-address")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        made = [(c["method"], c["path"], json.loads(c["data"])) for c in self.mutations()]
        self.assertEqual(made, [
            ("POST", "/zones/zone-pp/dns_records",
             {"type": "AAAA", "name": ROUTE_TEST_HOST, "content": "100::", "proxied": True}),
            ("POST", "/zones/zone-pp/workers/routes", {"pattern": f"{ROUTE_TEST_HOST}/*", "script": "statbotics-proxy"})])
        # Made already: nothing is written.
        cf = cloudflare()
        zone = cf["zones"]["popcornpenguins.com"]
        zone["dns"].append({"id": "d-rt", "name": ROUTE_TEST_HOST, "type": "AAAA"})
        zone["routes"].append({"id": "r-rt", "pattern": f"{ROUTE_TEST_HOST}/*", "script": "statbotics-proxy"})
        self.write_state({"cloudflare": cf, "services": {"statbotics-api": API_HOST}})
        self.log.write_text("")
        res = self.run_cmd(["bash", str(DEPLOY_SH), "route-test-address"], extra_env=CF_ENV)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertEqual(self.mutations(), [])


class WranglerToml(unittest.TestCase):
    """The API Worker's configuration for phase 2 (interfaces 7.4)."""

    def test_the_client_queue_is_bound_and_migrated_and_no_setting_is_defaulted(self):
        # Read as text: the rig's suite runs on the operator's python3, which may predate tomllib.
        with open(os.path.join(REPO, "api-worker", "wrangler.toml")) as f:
            text = re.sub(r"(?m)#.*$", "", f.read())
        tables = [(m.group(1), dict(re.findall(r'(?m)^(\w+) = (.+)$', m.group(2))))
                  for m in re.finditer(r"(?ms)^\[\[?([\w.]+)\]\]?\n(.*?)(?=^\[|\Z)", text)]
        self.assertEqual([(t["name"], t["class_name"]) for n, t in tables if n == "durable_objects.bindings"],
                         [('"ROW_STORE"', '"RowStore"'), ('"CLIENT_QUEUE"', '"ClientQueue"')])
        self.assertEqual([(t["tag"], t["new_sqlite_classes"]) for n, t in tables if n == "migrations"],
                         [('"v1"', '["RowStore"]'), ('"v2"', '["ClientQueue"]')])
        # LIMITS_ACT and SERVER_ORIGIN, like every plain setting, come from `make ship` as --var.
        self.assertNotIn("vars", [n for n, _ in tables])
        self.assertNotRegex(text, r"LIMITS_ACT|SERVER_ORIGIN")


import handover_check  # noqa: E402
import matchday_watcher as mw  # noqa: E402
import r2_api  # noqa: E402
import watcher_deploy  # noqa: E402
import writer_state  # noqa: E402

PRIVATE = "statbotics-private"


class WriterSwitchShip(MakeCase):
    """The writer switch's steps inside `make ship` (the watcher-in-production plan, unit 2):
    their order and what each does as make runs it. The switch's own logic is held by
    test_writer_switch.py against a faked world; what only a real `make ship` shows is the order
    of the steps, the arguments the Makefile gives them, and that a ship at the declared state
    changes nothing."""

    def steps(self, out):
        return [line[3:] for line in out.splitlines() if line.startswith("== ")]

    def record(self):
        return self.services.cloudflare.stored(PRIVATE, writer_state.KEY)

    def test_converged_ship_does_nothing(self):
        # Under tick, a ship that finds the record it wants writes nothing.
        cf = self.services.cloudflare
        cf.seed(PRIVATE, writer_state.KEY, fakes.writer_record("tick", "settled"))
        cf.requests.clear()
        rc, out, err = self.make("ship")
        self.assertEqual(rc, 0, out + err)
        self.assertFalse([r for r in cf.requests if r[0] == "PUT" and r[1].endswith("writer_state.json")])
        self.assertNotIn("writer-switch: record", out)
        # Under watcher from a settled watcher: the holder required, no scheduler, job or holder
        # change, the record unwritten; the starter deployed at this release (the hand-over),
        # and the hand-over waited for. This backend is a release before season-file ship 3 (it
        # lists SEASON_WIDE_FIELDS), which a production starter is deployed with: its container
        # is given no value, so the watcher writes the old fields embedded, as the tick does.
        cf.seed(PRIVATE, writer_state.KEY, fakes.writer_record("watcher", "settled"))
        cf.seed(PRIVATE, "watcher/calendar.json", {"written_ms": 1, "handing_over_from": None, "watcher": {
            "instance": "watcher-0123456789ab-1", "release": COMMIT, "ready": True}})
        cf.requests.clear()
        open(self.log, "w").close()
        rc, out, err = self.make("ship", "DATA_WRITER=watcher")
        self.assertEqual(rc, 0, out + err)
        self.assertIn("deploy-api-worker: ROW_STORE_HOLDER=required (the switch record)", out)
        deploy = [c["args"] for c in self.calls("yarn") if "deploy" in c["args"] and "--var" in c["args"]][0]
        self.assertIn("ROW_STORE_HOLDER:required", deploy)
        self.assertFalse([c for c in self.calls("gcloud") if c["args"][:1] in (["scheduler"],) or
                          c["args"][:2] == ["run", "jobs"]])
        self.assertFalse([r for r in cf.requests if r[0] in ("PUT", "PATCH", "DELETE") and
                          (r[1].endswith("writer_state.json") or "/workers/scripts/" in r[1])])
        self.assertNotIn("writer-switch: record", out)
        starter = [c["args"] for c in self.calls("yarn") if "--config" in c["args"]]
        self.assertTrue(starter and starter[0][starter[0].index("wrangler") + 1] == "deploy", starter)
        self.assertIn(f"starter-deploy: statbotics-watcher deployed with release {COMMIT[:12]}", out)
        # Armed once its secrets are set, at its workers.dev address, with the derived bearer
        # token (never the deploy token itself).
        self.assertLess(out.index("starter-deploy: secrets set"), out.index("starter-arm: the grant's alarm set at once"))
        self.assertEqual(cf.armed, [("POST", "statbotics-watcher.planted-sub/arm",
                                     f"Bearer {mw.arm_token(CF_TOKEN, 'statbotics-watcher')}")])
        self.assertIn(f"handover-check: {COMMIT[:12]} ready", out)
        roll = [c["args"] for c in self.calls("gcloud") if c["args"][:3] == ["run", "services", "update"]][0]
        self.assertIn("WATCHER_RUNS=starter", roll[roll.index("--update-env-vars") + 1].split(","))

    def test_a_record_saying_a_watcher_wrote_the_index_last_under_a_settled_tick_stops_the_ship_before_the_roll(self):
        # The refusal that remains (the switch record must say the tick wrote the index last).
        # The record's contract already refuses a settled tick whose index a watcher wrote
        # last, so the ship meets it at its first read of the record, deploy-api-worker,
        # before writer-switch-prepare and the roll: the reason printed, nothing changed.
        cf = self.services.cloudflare
        planted = fakes.writer_record("tick", "settled", index_last_written_by="watcher")
        cf.seed(PRIVATE, writer_state.KEY, planted)
        cf.requests.clear()
        rc, out, err = self.make("ship", "DATA_WRITER=watcher")
        self.assertNotEqual(rc, 0)
        self.assertIn("a settled tick holds", out + err)
        self.assertEqual(out.splitlines()[-1], "ship: failed (deploy-api-worker)")
        self.assertNotIn("writer-switch-prepare", self.steps(out))
        self.assertFalse([c for c in self.calls("gcloud") if c["args"][:3] == ["run", "services", "update"]])
        self.assertEqual(cf.stored(PRIVATE, writer_state.KEY), planted)
        self.assertFalse([r for r in cf.requests if r[0] in ("PUT", "PATCH", "DELETE")])

    def test_a_switch_is_refused_while_google_s_ledger_owes_rows(self):
        # The review of pull request 207 (M2): writer-switch-prepare reads Google's row store
        # ledger beside its manifest and refuses while it owes anything; the ship ends at
        # writer-switch-prepare with the record a settled tick, nothing rolled.
        ledger = "gs://statbotics-staging-site/state/row_store/main/owed.json"
        self.answer("gcloud", ["storage", "ls", "gs://statbotics-staging-site/state/row_store/main/"],
                    f"gs://statbotics-staging-site/state/row_store/main/teams.json\n{ledger}\n")
        self.answer("gcloud", ["storage", "cat", ledger], json.dumps(
            {"schema": 1, "owed": {"2019": {"since": 1, "rows": 7, "changed": 0, "changed_since": None}}}))
        rc, out, err = self.make("ship", "DATA_WRITER=watcher")
        self.assertNotEqual(rc, 0)
        self.assertIn("writer-switch: refused: Google's row store ledger owes 7 rows (2019: 7)", out)
        self.assertEqual(out.splitlines()[-1], "ship: failed (writer-switch-prepare)")
        self.assertEqual((self.record()["writer"], self.record()["step"]), ("tick", "settled"))
        self.assertFalse([c for c in self.calls("gcloud") if c["args"][:3] == ["run", "services", "update"]])

    def test_a_failed_roll_after_the_switch_began_puts_the_tick_back_in_the_same_ship(self):
        # DATA_WRITER=watcher before the trailing season's window close and before season-file
        # ship 3 (this backend lists SEASON_WIDE_FIELDS): writer-switch-prepare begins the switch
        # (the record `switching prepared`), saying what it starts from, then the ship's roll
        # fails. The same ship puts the tick back (step put-back: the put-back's own roll with
        # WATCHER_RUNS=none) and still fails; the record ends a settled tick, so the server is
        # never left refusing with no writer.
        self.answer("gcloud", ["storage", "cat"], fakes.google_manifest_cat({"trailing_year": 2026, "blobs": {}}))
        self.answer("gcloud", ["--update-env-vars"], "", 1)
        rc, out, err = self.make("ship", "DATA_WRITER=watcher")
        self.assertNotEqual(rc, 0)
        self.assertIn("writer-switch: starting trailing_year=2026 season_wide_fields=embedded", out)
        steps = self.steps(out)
        self.assertEqual(steps[steps.index("writer-switch-prepare"):],
                         ["writer-switch-prepare", "failure-init", "roll", "put-back"], out + err)
        self.assertIn("writer-switch: put back from switching prepared", out)
        self.assertEqual(out.splitlines()[-1], "ship: failed (roll)")
        self.assertEqual((self.record()["writer"], self.record()["step"]), ("tick", "settled"))
        rolls = [c["args"] for c in self.calls("gcloud") if "services" in c["args"] and "update" in c["args"]]
        self.assertTrue(any("WATCHER_RUNS=none" in a for r in rolls for a in r if a.startswith("--update-env-vars=")),
                        rolls)

    def test_the_make_targets_ask_through_the_request_list_under_a_watcher(self):
        cf = self.services.cloudflare
        cf.seed(PRIVATE, writer_state.KEY, fakes.writer_record("watcher", "settled"))
        for target, extra, want in (("reprocess-curr-year", [], ("resync", None, False)),
                                    ("update-curr-year", [], ("resync", None, False)),
                                    ("reprocess-year", ["YEAR=2019"], ("past-season", 2019, False)),
                                    ("row-store-fill", ["YEAR=2019"], ("past-season", 2019, True)),
                                    ("row-store-fill", ["YEAR=2027"], ("resync", None, False))):
            with self.subTest(f"{target} {extra}"):
                open(self.log, "w").close()
                cf.buckets[PRIVATE].pop("watcher/requests.json", None)
                rc, out, err = self.make(target, *extra)
                self.assertEqual(rc, 0, out + err)
                self.assertIn(f"{target}: the watcher writes production's data; asked through the request list", out)
                [r] = cf.stored(PRIVATE, "watcher/requests.json")["requests"]
                self.assertEqual((r["kind"], r["year"], r["rows_only"], r["by"]), (*want, f"make {target}"))
                # Nothing at Google: no job, no pause, no call to the server.
                self.assertFalse([c for c in self.calls("gcloud") if c["args"][:1] != ["run"] or
                                  c["args"][:2] == ["run", "jobs"]])
                self.assertNotIn("pause.json", "".join(cf.buckets[PRIVATE]))
        # While a switch is in progress the target is refused and nothing is asked.
        cf.seed(PRIVATE, writer_state.KEY, fakes.writer_record("switching", "paused"))
        cf.buckets[PRIVATE].pop("watcher/requests.json", None)
        rc, out, err = self.make("reprocess-curr-year")
        self.assertNotEqual(rc, 0)
        self.assertIn("a writer switch is in progress", out + err)
        self.assertIsNone(cf.stored(PRIVATE, "watcher/requests.json"))

    def test_smoke_is_told_the_writer_and_gets_no_server_address_under_a_watcher(self):
        self.services.cloudflare.seed(PRIVATE, writer_state.KEY, fakes.writer_record("watcher", "settled"))
        rc, out, err = self.make("smoke", "SMOKE_PY=smoke_fake")
        smoke = [c["args"] for c in self.calls("smoke_fake")]
        self.assertEqual(len(smoke), 1, out + err)
        self.assertEqual(smoke[0][smoke[0].index("--writer") + 1], "watcher")
        self.assertNotIn("--server-url", smoke[0])
        self.services.cloudflare.buckets[PRIVATE].clear()
        open(self.log, "w").close()
        self.make("smoke", "SMOKE_PY=smoke_fake")
        smoke = [c["args"] for c in self.calls("smoke_fake")][0]
        self.assertEqual(smoke[smoke.index("--writer") + 1], "tick")
        self.assertEqual(smoke[smoke.index("--server-url") + 1], RUN_APP)

    def setUp(self):
        super().setUp()
        fakes.fake_bin(self.bin, "smoke_fake")


class HandoverCheck(unittest.TestCase):
    """handover_check.py's waits, by a clock the test moves (each bound 600 s, each read 15 s)."""

    def setUp(self):
        self.model = fakes.CloudflareModel(buckets=[PRIVATE])
        self.api = r2_api.R2Api(PRIVATE, "planted", "ACCOUNT", opener=fakes.opener(self.model))
        self.model.seed(PRIVATE, writer_state.KEY, fakes.writer_record("watcher", "settled"))
        self.t = 0.0
        self.script = []  # (at seconds, calendar)
        base = datetime(2027, 1, 2, 18, 0, 0).astimezone()
        patches = [mock.patch.object(handover_check, "_now", lambda: base + timedelta(seconds=self.t)),
                   mock.patch.object(handover_check, "_sleep", self.sleep)]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.lines = []

    def sleep(self, s):
        self.t += s
        for at, cal in [x for x in self.script if x[0] <= self.t]:
            self.script.remove((at, cal))
            self.model.seed(PRIVATE, "watcher/calendar.json", cal)

    @staticmethod
    def cal(release, ready, handing_over_from=None):
        return {"written_ms": 1, "handing_over_from": handing_over_from,
                "watcher": {"instance": f"watcher-{release[:12]}-1", "release": release, "ready": ready}}

    def check(self):
        return handover_check.check(self.api, COMMIT, 600, 15, present=lambda: True, say=self.lines.append)

    def test_handover_check_waits_for_release(self):
        old = "a" * 40
        self.model.seed(PRIVATE, "watcher/calendar.json", self.cal(old, True))
        self.script = [(120, self.cal(COMMIT, False, f"watcher-{old[:12]}-1")), (300, self.cal(COMMIT, True))]
        self.assertEqual(self.check(), f"handover-check: {COMMIT[:12]} ready")
        self.assertGreaterEqual(self.t, 300)
        # Never ready: the bound counts from when the calendar first names this release.
        self.t = 0.0
        self.model.seed(PRIVATE, "watcher/calendar.json", self.cal(old, True))
        self.script = [(500, self.cal(COMMIT, False, f"watcher-{old[:12]}-1"))]
        with self.assertRaises(handover_check.Failed) as e:
            self.check()
        self.assertGreaterEqual(self.t, 1100)
        self.assertIn("ready with no handover open within 600 s", str(e.exception))
        # A day without play: no watcher runs, nothing to hand over.
        self.model.seed(PRIVATE, "watcher/calendar.json", {"written_ms": 1, "watcher": None, "handing_over_from": None})
        self.assertEqual(self.check(), "handover-check: no watcher")

    def test_handover_check_waits_behind_open_handover(self):
        # A ship minutes before left a handover open (to release `other`): this release's begins
        # only after it closes, so the wait passes 600 s in all within its two bounds.
        old, other = "a" * 40, "b" * 40
        self.model.seed(PRIVATE, "watcher/calendar.json", self.cal(other, False, f"watcher-{old[:12]}-1"))
        self.script = [(400, self.cal(other, True)), (430, self.cal(COMMIT, False, f"watcher-{other[:12]}-1")),
                       (900, self.cal(COMMIT, True))]
        self.assertEqual(self.check(), f"handover-check: {COMMIT[:12]} ready")
        self.assertEqual(self.lines, [f"handover-check: waiting behind {other[:12]}", f"handover-check: {COMMIT[:12]} ready"])
        self.assertGreater(self.t, 600)
        # An open handover that never closes fails at the first bound, naming the calendar.
        self.t, self.lines[:] = 0.0, []
        self.model.seed(PRIVATE, "watcher/calendar.json", self.cal(other, False, f"watcher-{old[:12]}-1"))
        self.script = []
        with self.assertRaises(handover_check.Failed) as e:
            self.check()
        self.assertIn("to name this release's watcher within 600 s", str(e.exception))

    def test_under_a_settled_tick_no_starter_may_exist(self):
        self.model.seed(PRIVATE, writer_state.KEY, fakes.writer_record("tick", "settled"))
        with self.assertRaises(handover_check.Failed):
            self.check()
        self.assertEqual(handover_check.check(self.api, COMMIT, 600, 15, present=lambda: False, say=self.lines.append),
                         "handover-check: no watcher")
        self.model.seed(PRIVATE, writer_state.KEY, fakes.writer_record("switching", "paused"))
        with self.assertRaises(handover_check.Failed):
            self.check()

    def test_starter_deploy_under_a_settled_tick_refuses_a_production_starter(self):
        # The starter-deploy step's tick branch: a starter (its script or its container
        # application) while the record is a settled tick fails the step; none passes, writing
        # nothing.
        services = fakes.FakeServices()
        self.addCleanup(services.close)
        cfg = watcher_deploy.Config.from_args(ProductionWatcherDeploy.args(None, api=services.cf_api))
        api = r2_api.R2Api(PRIVATE, CF_TOKEN, "ACCOUNT_ID", opener=fakes.opener(services.cloudflare), api=services.cf_api)
        services.cloudflare.buckets[PRIVATE] = {}
        env = {"POPCORNPENGUINS_CLOUDFLARE_API_TOKEN": CF_TOKEN, "POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID": "ACCOUNT_ID"}
        with mock.patch.dict(os.environ, env):
            said = []
            watcher_deploy.deploy(cfg, api, say=said.append)
            self.assertEqual(said, ["starter-deploy: no production starter (the switch record is a settled tick)"])
            for planted in ("application", "script"):
                services.cloudflare.applications[:] = []
                services.cloudflare.scripts.clear()
                if planted == "application":
                    services.cloudflare.applications.append({"id": "app9", "name": "statbotics-watcher"})
                else:
                    services.cloudflare.scripts["statbotics-watcher"] = []
                with self.assertRaises(watcher_deploy.Refused) as e:
                    watcher_deploy.deploy(cfg, api, say=said.append)
                self.assertIn("a production starter statbotics-watcher exists while the record is a settled tick",
                              str(e.exception))
        self.assertFalse([r for r in services.cloudflare.requests if r[0] in ("PUT", "PATCH", "DELETE")])


def after_season_file_ship_3():
    """`--list watcher` of a release after season-file ship 3, which removes SEASON_WIDE_FIELDS.
    A production starter is deployed with a release before it too (this backend's own list),
    whose container is given no value: the old fields embedded, as the tick writes them."""
    return [n for n in settings_list("watcher") if n != "SEASON_WIDE_FIELDS"]


class ProductionWatcherDeploy(unittest.TestCase):
    """watcher_deploy.py: production's names only, and the container's settings checked first."""

    def args(self, **over):
        a = dict(starter="statbotics-watcher", private_bucket="statbotics-private", site_bucket="statbotics-site",
                 data_address="data-statbotics.popcornpenguins.com", watcher_size="2x6144x8000",
                 nightly_size="2x6144x8000", sentry_dsn="https://k@o1.ingest.sentry.io/2",
                 row_store_url="https://api-test-statbotics.popcornpenguins.com", send_budget="30", release=COMMIT,
                 image_file="/nonexistent", project="statbotics-staging", backend_dir=BACKEND, wrangler="wrangler",
                 api="http://127.0.0.1:9/client/v4", tba_secret="tba-auth-key", row_store_secret="row-store-token",
                 workers_dev="http://127.0.0.1:9/workers.dev/{starter}.{subdomain}")
        a.update(over)
        return argparse.Namespace(**a)

    def test_production_watcher_deploy_names(self):
        cfg = watcher_deploy.Config.from_args(self.args())
        self.assertEqual((cfg.starter, cfg.private_bucket), ("statbotics-watcher", "statbotics-private"))
        for over in ({"starter": "statbotics-watcher-matchday"}, {"private_bucket": "statbotics-matchday-private"},
                     {"data_address": "data-matchday-statbotics.popcornpenguins.com"}, {"starter": "statbotics-api"},
                     {"private_bucket": "statbotics-site"}):
            with self.subTest(over):
                with self.assertRaises(watcher_deploy.Refused):
                    watcher_deploy.Config.from_args(self.args(**over))
        # The configuration wrangler deploys: production's names, the image by digest, the bucket
        # bound as PRIVATE, its workers.dev address on (the deploy's arm reaches it there);
        # the starter's own settings never passed on.
        # A release before season-file ship 3 lists SEASON_WIDE_FIELDS: the container is given
        # neither it nor its name, so the watcher writes as the tick does (its default,
        # `embedded`); after ship 3 the release no longer lists it. Both pass the same names on.
        names = after_season_file_ship_3()
        before = settings_list("watcher")
        self.assertIn("SEASON_WIDE_FIELDS", before)
        for listed in (before, names):
            plain, secrets = watcher_deploy.container_settings(cfg, "ACCOUNT_ID", listed)
            variables = watcher_deploy.starter_vars(cfg, "ACCOUNT_ID", "zone1", plain, secrets)
            self.assertNotIn("SEASON_WIDE_FIELDS", variables)
            self.assertEqual(sorted(variables["WATCHER_SETTING_NAMES"].split(",")), sorted(names))
        config = watcher_deploy.starter_config(cfg, WATCHER_IMAGE, "ACCOUNT_ID", variables)
        self.assertEqual((config["name"], config["workers_dev"]), ("statbotics-watcher", True))
        self.assertEqual(config["r2_buckets"], [{"binding": "PRIVATE", "bucket_name": "statbotics-private"}])
        self.assertEqual(config["containers"][0]["images"]["watcher"]["image"], WATCHER_IMAGE)
        passed = variables["WATCHER_SETTING_NAMES"].split(",")
        self.assertEqual(sorted(passed), sorted(names))
        with open(os.path.join(BACKEND, "tests", "data", "watcher_production_contract.json")) as f:
            never = json.load(f)["starter_settings"]["never_passed"]
        self.assertFalse(set(never) & set(passed))
        with open(os.path.join(BACKEND, "src", "constants.py")) as f:
            season = re.search(r"^CURR_YEAR = (\d{4})$", f.read(), re.M).group(1)
        self.assertEqual((variables["CURRENT_SEASON"], variables["TBA_URL"]),
                         (season, "https://www.thebluealliance.com/api/v3/"))
        self.assertEqual(json.loads(variables["WATCHER_INSTANCE_TYPE"]), {"vcpu": 2, "memoryMib": 6144, "diskMb": 8000})
        self.assertEqual((plain["R2_BUCKET"], plain["ROW_STORE_RECORDS"], plain["ROW_STORE_SEND_BUDGET_S"]),
                         ("statbotics-site", "r2", "30"))
        self.assertNotIn("STARTER_REHEARSAL_TOKEN", variables)
        self.assertNotIn("WITHOUT_PLAY", variables)
        # A rehearsal image is refused.
        with self.assertRaises(watcher_deploy.Refused):
            watcher_deploy.starter_config(cfg, WATCHER_IMAGE.replace("statbotics-watcher", "statbotics-watcher-matchday"),
                                          "ACCOUNT_ID", variables)
        # The holder is set on production's API Worker only.
        with self.assertRaises(watcher_deploy.Refused):
            watcher_deploy.set_holder(None, "statbotics-api-worker-matchday", "required")

    def services_and_env(self):
        services = fakes.FakeServices()
        self.addCleanup(services.close)
        services.cloudflare.buckets[PRIVATE] = {}
        env = {"POPCORNPENGUINS_CLOUDFLARE_API_TOKEN": CF_TOKEN, "POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID": "ACCOUNT_ID"}
        return services, env

    def test_an_absent_starter_is_read_from_cloudflare_s_seen_answer(self):
        """The settings GET of a script that does not exist, as Cloudflare answered it
        (testdata/cloudflare/workers-settings-absent-*.json, seen Fri 2026-12-25), is "absent";
        a 404 with another code is not, and fails the step."""
        services, env = self.services_and_env()
        for name in ("workers-settings-absent-starter.json", "workers-settings-absent-random.json"):
            seen = fakes.seen_answer(fakes.TESTDATA_CLOUDFLARE, name)
            self.assertEqual((seen["status"], [e["code"] for e in seen["body"]["errors"]]), (404, [10007]))
        with mock.patch.dict(os.environ, env):
            cf = watcher_deploy.cloudflare(services.cf_api)
            self.assertFalse(watcher_deploy.present(cf, "statbotics-watcher"))
            services.cloudflare.fail[("GET", "/client/v4/accounts/ACCOUNT_ID/workers/scripts")] = 404
            with self.assertRaises(watcher_deploy.Refused):
                watcher_deploy.present(cf, "statbotics-watcher")

    def test_a_cloudflare_refusal_fails_the_step_with_its_message(self):
        """A refusal of Cloudflare's interface in starter-deploy or handover-check ends the step
        with its one line naming the answer, not a traceback."""
        services, env = self.services_and_env()
        services.cloudflare.fail[("GET", "/client/v4/accounts/ACCOUNT_ID/workers/scripts")] = 403
        a = vars(self.args(api=services.cf_api))
        argv = ["deploy", "--bucket", PRIVATE, "--s3", services.s3]
        for k, v in a.items():
            argv += [f"--{k.replace('_', '-')}", str(v)]
        with mock.patch.dict(os.environ, env):
            with self.assertRaises(SystemExit) as e:
                watcher_deploy.main(argv)
            self.assertRegex(str(e.exception.code),
                             r"^watcher-deploy: deploy: refused: Cloudflare answered 403 to GET "
                             r"/workers/scripts/statbotics-watcher/settings")
            with self.assertRaises(SystemExit) as e:
                handover_check.main(["--bucket", PRIVATE, "--release", COMMIT, "--starter", "statbotics-watcher",
                                     "--api", services.cf_api, "--s3", services.s3])
            self.assertRegex(str(e.exception.code),
                             r"^handover-check: failed: Cloudflare answered 403 to GET /workers/scripts/statbotics-watcher")

    def test_production_container_settings_checked_first(self):
        cfg = watcher_deploy.Config.from_args(self.args())
        done = []
        env = {"POPCORNPENGUINS_CLOUDFLARE_API_TOKEN": CF_TOKEN, "POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID": "ACCOUNT_ID"}
        with tempfile.NamedTemporaryFile("w", suffix=".ref") as ref:
            ref.write(WATCHER_IMAGE + "\n")
            ref.flush()
            cfg.image_file = ref.name
            for bad in (["CLOCK_PLAN"], ["CURRENT_SEASON"], ["TBA_URL"], ["PURGE_TOKEN"]):
                with self.subTest(bad), mock.patch.dict(os.environ, env), \
                        mock.patch.object(watcher_deploy, "listed", lambda cfg, b=bad: after_season_file_ship_3() + b), \
                        mock.patch.object(watcher_deploy, "cloudflare", lambda api: mock.Mock(zone_id=lambda: "zone1")), \
                        mock.patch.object(watcher_deploy, "wrangler", lambda *a, **k: done.append(a)):
                    with self.assertRaises(watcher_deploy.Refused) as e:
                        watcher_deploy.deploy_starter(cfg, say=lambda line: None)
                    self.assertIn(bad[0], str(e.exception))
            self.assertEqual(done, [])
            # A release that still lists the season-wide setting (before season-file ship 3) is
            # deployed: its container's settings pass the release's own --check watcher, the
            # setting given no value (production's, `embedded`), named nowhere in the config.
            configs = []
            with mock.patch.dict(os.environ, env), \
                    mock.patch.object(watcher_deploy, "listed", lambda cfg: settings_list("watcher")), \
                    mock.patch.object(watcher_deploy, "cloudflare", lambda api: mock.Mock(zone_id=lambda: "zone1")), \
                    mock.patch.object(watcher_deploy, "secret_values", lambda cfg, secrets: {n: "v" for n in secrets}), \
                    mock.patch.object(watcher_deploy, "arm_starter", lambda cf, cfg, say, grant_age: configs.append("armed")), \
                    mock.patch.object(watcher_deploy, "wrangler",
                                      lambda cfg, args, input_text=None: configs.append(open(args[-1]).read())
                                      if args[0] == "deploy" else None):
                watcher_deploy.deploy_starter(cfg, say=lambda line: None)
            # Deployed, then (after its secrets) armed.
            self.assertEqual(len(configs), 2)
            self.assertEqual(configs[1], "armed")
            self.assertNotIn("SEASON_WIDE_FIELDS", configs[0])
            # A malformed production value is refused by the release's own --check watcher.
            with mock.patch.dict(os.environ, env), \
                    mock.patch.object(watcher_deploy, "listed", lambda cfg: after_season_file_ship_3()), \
                    mock.patch.object(watcher_deploy, "cloudflare", lambda api: mock.Mock(zone_id=lambda: "zone1")), \
                    mock.patch.object(watcher_deploy, "wrangler", lambda *a, **k: done.append(a)):
                cfg.send_budget = "thirty"
                with self.assertRaises(watcher_deploy.Refused) as e:
                    watcher_deploy.deploy_starter(cfg, say=lambda line: None)
                self.assertIn("--check watcher refused", str(e.exception))
            self.assertEqual(done, [])


class Removed(unittest.TestCase):
    def read(self, name):
        with open(os.path.join(HERE, name)) as f:
            return f.read()

    def test_no_mirror_target_or_step_remains(self):
        makefile, deploy = self.read("Makefile"), self.read("deploy.sh")
        for name in ("mirror-env", "mirror-copy", "job-mirror-check"):
            self.assertIsNone(re.search(rf"^{name}:", makefile, re.M), name)
            self.assertNotIn(name, makefile)
        for name in ("backend-r2", "r2_ready", "step_backend_r2"):
            self.assertNotIn(name, deploy)
        self.assertFalse(os.path.exists(os.path.join(REPO, "backend", "scripts", "copy_gcs_to_r2.py")))
        self.assertFalse(os.path.exists(os.path.join(REPO, "backend", "tests", "test_copy_gcs_to_r2.py")))

    def test_no_target_reads_r2_mirror(self):
        self.assertNotIn("R2_MIRROR", self.read("Makefile"))
        self.assertNotIn("R2_MIRROR", self.read("deploy.sh"))


if __name__ == "__main__":
    unittest.main()

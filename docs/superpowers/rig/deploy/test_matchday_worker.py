"""Tests of the match-day rehearsal's Worker in the rig
(docs/superpowers/specs/2026-12-21-match-day-rehearsal-design.md, "The rehearsal Worker and its
address"): matchday_worker.py's configuration and check, `make ship`'s deploy of both scripts,
and `make matchday-token` (row_store_token.py with `--account`).

The configuration is built from the real api-worker/wrangler.toml and ship.env. The make tests run
the targets for real with test_ship_target's fake commands; what they show that no faster test
can: that `make ship` refuses a bad rehearsal address before anything runs, and deploys the
rehearsal Worker with the configuration it writes, as make runs the recipe.
"""
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest
from contextlib import redirect_stdout

import matchday_worker as mw
import row_store_token as rst
import test_fakes as fakes
import test_ship_target

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", "..", ".."))
WRANGLER_TOML = os.path.join(REPO, "api-worker", "wrangler.toml")
API_WORKER_SRC = os.path.join(REPO, "api-worker", "src")


def settings_file(path):
    with open(path) as f:
        return dict(line.split("=", 1) for line in f.read().splitlines() if line and not line.startswith("#"))


SHIP = settings_file(os.path.join(HERE, "ship.env"))
MATCHDAY = settings_file(os.path.join(REPO, "backend", "matchday", "matchday.env"))
DSN = "https://rehearsal-key@o1.ingest.us.sentry.io/3"
ORIGIN = "https://statbotics-matchday-123456789.us-central1.run.app"
PRODUCTION_ADDRESSES = ["api-statbotics.popcornpenguins.com", "api-statbotics.iterativerefinement.com",
                        "api-test-statbotics.popcornpenguins.com", "api-route-test-statbotics.popcornpenguins.com"]


def printed(var):
    """A make variable's value, printed by make itself, nothing run."""
    p = subprocess.run(["make", "-s", "-C", HERE, "--eval", f"print-it: ; $(info $({var}))", "print-it"],
                       capture_output=True, text=True,
                       env={k: v for k, v in os.environ.items()
                            if k not in ("MAKEFLAGS", "MFLAGS", "MAKELEVEL") and "CLOUDFLARE" not in k})
    assert p.returncode == 0, p.stderr
    return p.stdout.strip()


def generated(**changes):
    args = dict(name=SHIP["MATCHDAY_WORKER"], address=SHIP["MATCHDAY_ADDRESS"], release="0" * 40,
                limits_act=SHIP["LIMITS_ACT"], server_origin=ORIGIN, sentry_dsn=DSN)
    args.update(changes)
    return mw.config(WRANGLER_TOML, **args)


with open(WRANGLER_TOML, "rb") as f:
    PRODUCTION = tomllib.load(f)


class Configuration(unittest.TestCase):
    def test_the_names_are_written_once_in_ship_env(self):
        self.assertEqual(SHIP["MATCHDAY_WORKER"], "statbotics-api-worker-matchday")
        self.assertEqual(SHIP["MATCHDAY_ADDRESS"], "api-matchday-statbotics.popcornpenguins.com")
        self.assertFalse({"MATCHDAY_WORKER", "MATCHDAY_ADDRESS"} & set(MATCHDAY))
        # The production names the check and the token script compare with are the rig's.
        self.assertEqual(sorted(printed(v) for v in ("API_DOMAIN", "LEGACY_API_DOMAIN", "TEST_ADDRESS", "ROUTE_TEST_DOMAIN")),
                         sorted(PRODUCTION_ADDRESSES))
        # The token script's one rehearsal Worker is the ship's, and production's names are not its.
        self.assertEqual(rst.REHEARSAL_WORKER, mw.REHEARSAL_WORKER)
        self.assertNotEqual(rst.REHEARSAL_WORKER, SHIP["API_WORKER"])
        self.assertNotEqual(rst.REHEARSAL_WORKER, PRODUCTION["name"])
        self.assertFalse(printed("ROW_STORE_TOKEN_SECRET").startswith("matchday-"))
        self.assertEqual(MATCHDAY["MATCHDAY_ROW_STORE_TOKEN_SECRET"], "matchday-row-store-token")

    def test_generated_configuration(self):
        c = generated()
        self.assertEqual(c["name"], "statbotics-api-worker-matchday")
        # One custom domain, the rehearsal address, and no other route.
        self.assertEqual(c["routes"], [{"pattern": SHIP["MATCHDAY_ADDRESS"], "custom_domain": True}])
        # Its variables, all of them: the test address is its own address, its own Sentry project.
        self.assertEqual(c["vars"], {"TEST_ADDRESS": SHIP["MATCHDAY_ADDRESS"], "WORKER_NAME": SHIP["MATCHDAY_WORKER"],
                                     "RELEASE_COMMIT": "0" * 40, "LIMITS_ACT": SHIP["LIMITS_ACT"],
                                     "SERVER_ORIGIN": ORIGIN, "SENTRY_DSN": DSN, "ROW_STORE_HOLDER": "none"})
        # No copy token: not a variable, and secrets are never in a configuration.
        self.assertNotIn("COPY_TOKEN", json.dumps(c))
        # The API Worker's classes and migrations, and the rest of its settings, as they are.
        for key in ("durable_objects", "migrations", "compatibility_date", "workers_dev", "triggers", "observability"):
            self.assertEqual(c[key], PRODUCTION[key], key)
        # The same source: wrangler.toml's main, as a path that does not depend on where the
        # configuration is written.
        self.assertEqual(c["main"], os.path.join(REPO, "api-worker", "src", "index.ts"))
        # Nothing of production's names in it.
        values = json.dumps(c)
        for name in PRODUCTION_ADDRESSES:
            self.assertNotIn(name, values)
        self.assertNotIn(f'"{PRODUCTION["name"]}"', values)
        self.assertNotIn(SHIP["SENTRY_DSN_SERVER"], values)

    def test_neither_script_can_name_the_other_s_row_store(self):
        # A Durable Object binding reaches another script's namespace only by naming it
        # (`script_name`). Neither script's binding names one, so each script's ROW_STORE is its
        # own namespace: production's object `main` is not the rehearsal's, and the reverse.
        for config in (PRODUCTION, generated()):
            for binding in config["durable_objects"]["bindings"]:
                self.assertNotIn("script_name", binding, (config["name"], binding))
        # And the Worker's code names no script: it reaches a row store only through its binding.
        for folder, _, files in os.walk(API_WORKER_SRC):
            for name in files:
                with open(os.path.join(folder, name)) as f:
                    text = f.read()
                for word in ("script_name", SHIP["MATCHDAY_WORKER"], SHIP["MATCHDAY_ADDRESS"]):
                    self.assertNotIn(word, text, os.path.join(folder, name))
        with open(WRANGLER_TOML) as f:
            self.assertNotIn("matchday", f.read())

    def test_a_binding_naming_another_script_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "wrangler.toml")
            with open(WRANGLER_TOML) as f:
                text = f.read()
            with open(path, "w") as f:
                f.write(text.replace('class_name = "RowStore"', 'class_name = "RowStore"\nscript_name = "statbotics-api-worker"', 1))
            with self.assertRaisesRegex(mw.Refused, "names the script statbotics-api-worker"):
                mw.config(path, SHIP["MATCHDAY_WORKER"], SHIP["MATCHDAY_ADDRESS"], "0" * 40, "0", ORIGIN, DSN)

    def test_a_setting_wrangler_toml_gains_is_refused_until_decided(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "wrangler.toml")
            with open(WRANGLER_TOML) as f:
                text = f.read()
            with open(path, "w") as f:
                f.write('kv_namespaces = [{ binding = "K", id = "x" }]\n' + text)
            with self.assertRaisesRegex(mw.Refused, "kv_namespaces"):
                mw.config(path, SHIP["MATCHDAY_WORKER"], SHIP["MATCHDAY_ADDRESS"], "0" * 40, "0", ORIGIN, DSN)

    def test_an_empty_value_is_refused(self):
        for change in ({"sentry_dsn": ""}, {"server_origin": ""}, {"address": ""}, {"limits_act": ""}):
            with self.assertRaises(mw.Refused, msg=change):
                generated(**change)


# Hosts and scripts of the zone a deploy would take over without asking: production's, and
# another project's. Each is refused by the allow rule, as is any near miss.
OTHER_HOSTS = PRODUCTION_ADDRESSES + ["statbotics.popcornpenguins.com", "data-statbotics.popcornpenguins.com",
                                      "penguinslicer.popcornpenguins.com", "", " api-matchday-statbotics.popcornpenguins.com",
                                      "API-Matchday-Statbotics.popcornpenguins.com"]
OTHER_SCRIPTS = ["statbotics-api-worker", "statbotics-site", "statbotics-proxy", "statbotics-blob-proxy",
                 "penguinslicer-front", "", "statbotics-api-worker-matchday2"]


class Check(unittest.TestCase):
    def reasons(self, address=SHIP["MATCHDAY_ADDRESS"], worker=SHIP["MATCHDAY_WORKER"], dsn=DSN):
        return mw.check(address, worker, dsn, ["dsn-server", "dsn-pages"], "statbotics-api-worker",
                        "statbotics-api-worker")

    def test_the_rehearsal_s_names_pass(self):
        self.assertEqual(self.reasons(), [])

    def test_only_the_rehearsal_s_own_address_and_script_are_accepted(self):
        for a in OTHER_HOSTS:
            self.assertEqual(self.reasons(address=a), [
                f"MATCHDAY_ADDRESS {a!r} in ship.env is not the rehearsal's own address {mw.REHEARSAL_ADDRESS}"], a)
        for w in OTHER_SCRIPTS:
            self.assertEqual(self.reasons(worker=w), [
                f"MATCHDAY_WORKER {w!r} in ship.env is not the rehearsal's own script {mw.REHEARSAL_WORKER}"], w)
        self.assertIn("SENTRY_DSN_MATCHDAY is empty", self.reasons(dsn="")[0])
        self.assertEqual(self.reasons(dsn="dsn-server"), ["SENTRY_DSN_MATCHDAY is a production project's address"])
        # The configuration refuses them too, whoever calls it.
        with self.assertRaises(mw.Refused):
            generated(name="statbotics-site")
        with self.assertRaises(mw.Refused):
            generated(address="data-statbotics.popcornpenguins.com")

    def test_wrangler_toml_is_read_without_tomllib_as_tomllib_reads_it(self):
        read = mw.read_wrangler_toml(WRANGLER_TOML)
        for key in ("name", "main", "compatibility_date", "workers_dev", "durable_objects", "migrations", "triggers",
                    "observability"):
            self.assertEqual(read[key], PRODUCTION[key], key)

    def test_the_api_worker_s_worker_name_is_its_script_name(self):
        # The API Worker reads WORKER_NAME with no default and answers 500 without it: ship.env's
        # API_WORKER, which the ship passes as WORKER_NAME, must be wrangler.toml's script name.
        def reasons(production_worker, script):
            return mw.check(SHIP["MATCHDAY_ADDRESS"], SHIP["MATCHDAY_WORKER"], DSN, ["dsn-server", "dsn-pages"],
                            production_worker, script)
        self.assertEqual(reasons("statbotics-api-worker", "statbotics-api-worker"), [])
        self.assertEqual(reasons("", "statbotics-api-worker"),
                         ["API_WORKER is empty in ship.env (the API Worker's WORKER_NAME)"])
        self.assertIn("is not the script name statbotics-api-worker", reasons("other", "statbotics-api-worker")[0])


class ShipTarget(test_ship_target.MakeCase):
    def rehearsal_deploys(self):
        return [c for c in self.calls("yarn") if "deploy" in c["args"] and "--config" in c["args"]]

    def test_ship_refuses_bad_matchday_address(self):
        for setting in ([f"MATCHDAY_ADDRESS={a}" for a in OTHER_HOSTS if a and a == a.strip()]
                        + [f"MATCHDAY_WORKER={w}" for w in ("statbotics-site", "statbotics-proxy")] + ["MATCHDAY_ADDRESS="]):
            open(self.log, "w").close()
            rc, out, err = self.make("ship", setting)
            self.assertNotEqual(rc, 0, setting)
            self.assertIn(setting.split("=")[0], out + err, setting)
            # Refused before anything is read, built or uploaded.
            self.assertFalse(self.calls("gcloud") or self.calls("yarn") or self.calls("wrangler"), setting)
        open(self.log, "w").close()
        rc, out, err = self.make("ship", "SENTRY_DSN_MATCHDAY=")
        self.assertNotEqual(rc, 0)
        self.assertIn("SENTRY_DSN_MATCHDAY", out + err)
        self.assertFalse(self.calls("gcloud") or self.calls("yarn"))
        # The API Worker's WORKER_NAME empty or not its script's name: refused before anything
        # is built, so no Worker without it ever answers a client.
        for setting in ("API_WORKER=", "API_WORKER=statbotics-api-worker-old"):
            open(self.log, "w").close()
            rc, out, err = self.make("ship", setting)
            self.assertNotEqual(rc, 0, setting)
            self.assertIn("API_WORKER", out + err, setting)
            self.assertFalse(self.calls("gcloud") or self.calls("yarn") or self.calls("wrangler"), setting)

    def test_ship_deploys_the_rehearsal_worker_after_the_api_worker_with_its_generated_configuration(self):
        rc, out, err = self.make("ship", fake_env="CLOUDFLARE_API_TOKEN,CLOUDFLARE_ACCOUNT_ID")
        self.assertEqual(rc, 0, out + err)
        self.assertIn("== deploy-matchday-worker", out)
        worker = f"{self.checkout}/api-worker"
        production = self.index("yarn", "--cwd", worker, "wrangler", "deploy")
        [deploy] = self.rehearsal_deploys()
        rehearsal = self.calls().index(deploy)
        self.assertLess(production, rehearsal)
        # Last of the ship's changes, after the build is marked shipped: a fault of the
        # rehearsal Worker's own leaves production whole.
        self.assertLess(self.index("upload_proxies"), rehearsal)
        self.assertLess(self.index("site_static", "shipped"), rehearsal)
        args = deploy["args"]
        self.assertEqual(args[:6], ["--cwd", worker, "-s", "wrangler", "deploy", "--config"])
        self.assertNotIn("--var", args)
        # On the primary account, as the API Worker's deploy.
        self.assertEqual(deploy["env"], self.calls()[production]["env"])
        with open(args[args.index("--config") + 1]) as f:
            config = json.load(f)
        self.assertEqual(config["name"], "statbotics-api-worker-matchday")
        self.assertEqual(config["routes"], [{"pattern": SHIP["MATCHDAY_ADDRESS"], "custom_domain": True}])
        self.assertEqual(config["vars"], {"TEST_ADDRESS": SHIP["MATCHDAY_ADDRESS"],
                                          "WORKER_NAME": "statbotics-api-worker-matchday",
                                          "RELEASE_COMMIT": test_ship_target.COMMIT, "LIMITS_ACT": SHIP["LIMITS_ACT"],
                                          "SERVER_ORIGIN": ORIGIN, "SENTRY_DSN": self.services.dsn("3"),
                                          "ROW_STORE_HOLDER": "none"})
        self.assertEqual(config["main"], f"{worker}/src/index.ts")
        # The generated file is in the local runtime's folder, which git ignores, so the next
        # ship's check of uncommitted changes does not see it.
        self.assertTrue(args[args.index("--config") + 1].startswith(f"{worker}/.wrangler/"))

    def test_a_failed_rehearsal_deploy_or_project_number_fails_the_ship_after_production_is_whole(self):
        for cmd, pattern, out_text, named in (
                ("yarn", ["deploy", "--config"], "error: custom domain refused\n", None),
                ("gcloud", ["projects", "describe"], "", "no project number read for statbotics-staging")):
            open(self.log, "w").close()
            self.answer(cmd, pattern, out_text, 1 if cmd == "yarn" else 0)
            rc, out, _ = self.make("ship")
            self.assertNotEqual(rc, 0)
            self.assertEqual(out.splitlines()[-1], "ship: failed (deploy-matchday-worker)")
            if named:
                self.assertIn(named, out)
                self.assertFalse(self.rehearsal_deploys())
            # Production was whole first: the server rolled and the pages marked shipped
            # before the rehearsal Worker was tried.
            self.assertTrue([c for c in self.calls("gcloud") if "update" in c["args"]])
            self.index("site_static", "shipped")
            # Production's verification ran in full before the rehearsal Worker was tried.
            for verified in ("api-worker-check", "ship-check", "check-prepared", "failure-check"):
                self.assertLess(out.index(f"== {verified}"), out.index("== deploy-matchday-worker"), verified)
            self.answers.pop(0)

    def test_matchday_fetch_gives_google_the_project(self):
        rc, out, err = self.make("matchday-fetch", "DAY=2026-03-21", "MATCHDAY_PY=probe")
        self.assertEqual(rc, 0, out + err)
        [args] = [c["args"] for c in fakes.read_log(self.log) if c["cmd"] == "probe"]
        self.assertEqual(args[0], "matchday.fetch")
        pairs = dict(zip(args[1::2], args[2::2]))
        self.assertEqual(pairs["--project"], "statbotics-staging")
        open(self.log, "w").close()
        rc, out, err = self.make("matchday-fetch", "DAY=2026-03-21", "MATCHDAY_PY=probe", "PROJECT_ID=")
        self.assertNotEqual(rc, 0)
        self.assertIn("PROJECT_ID", out + err)
        self.assertFalse([c for c in fakes.read_log(self.log) if c["cmd"] == "probe"])

    def test_matchday_local_runs_the_whole_day_once_for_the_release(self):
        # The empty state is the suite test's second run (the design, "The contained
        # rehearsal"); the whole day runs once.
        rc, out, err = self.make("matchday-local", "DAY=2026-03-21", "MATCHDAY_PY=probe")
        self.assertEqual(rc, 0, out + err)
        [args] = [c["args"] for c in fakes.read_log(self.log) if c["cmd"] == "probe"]
        self.assertEqual(args[0], "matchday.contained")
        self.assertIn("--no-second-run", args)
        self.assertRegex(args[args.index("--release") + 1], "^[0-9a-f]{40}$")

    def test_matchday_local_gives_the_real_watcher_season_wide_fields(self):
        rc, out, err = self.make("matchday-local", "DAY=2026-03-21", "MATCHDAY_PY=probe", "PIPELINE=watcher",
                                 "SEASON_WIDE_FIELDS=left_out")
        self.assertEqual(rc, 0, out + err)
        run, compare = [c["args"] for c in fakes.read_log(self.log) if c["cmd"] == "probe"]
        self.assertEqual(run[run.index("--season-wide-fields") + 1], "left_out")
        # The comparisons take the run's own value from its record.
        self.assertNotIn("--season-wide-fields", compare)
        open(self.log, "w").close()
        rc, out, err = self.make("matchday-local", "DAY=2026-03-21", "MATCHDAY_PY=probe", "PIPELINE=watcher")
        self.assertEqual(rc, 0, out + err)
        for args in [c["args"] for c in fakes.read_log(self.log) if c["cmd"] == "probe"]:
            self.assertNotIn("--season-wide-fields", args)

    def test_matchday_local_refuses_season_wide_fields_without_the_real_watcher(self):
        rc, out, err = self.make("matchday-local", "DAY=2026-03-21", "MATCHDAY_PY=probe", "SEASON_WIDE_FIELDS=left_out")
        self.assertNotEqual(rc, 0)
        self.assertIn("PIPELINE=watcher", err)
        self.assertFalse([c for c in fakes.read_log(self.log) if c["cmd"] == "probe"])

    def test_season_file_volume_runs_every_case_on_the_day_s_folder(self):
        rc, out, err = self.make("season-file-volume", "DAY=2026-03-21", "MATCHDAY_PY=probe")
        self.assertEqual(rc, 0, out + err)
        [args] = [c["args"] for c in fakes.read_log(self.log) if c["cmd"] == "probe"]
        self.assertEqual(args[0], "matchday.season_file_volume")
        pairs = dict(zip(args[1::2], args[2::2]))
        self.assertTrue(pairs["--recording"].endswith("/2026-03-21/recording/"))
        self.assertTrue(pairs["--production"].endswith("/2026-03-21/production/"))
        self.assertNotIn("--case", pairs)
        self.assertNotIn("--value", pairs)
        # Under the writers before season-file ship 3 (production's until then): measured, with
        # purges and rows.
        open(self.log, "w").close()
        rc, out, err = self.make("season-file-volume", "DAY=2026-03-21", "MATCHDAY_PY=probe", "SEASON_WIDE_FIELDS=embedded")
        self.assertEqual(rc, 0, out + err)
        [args] = [c["args"] for c in fakes.read_log(self.log) if c["cmd"] == "probe"]
        self.assertEqual(dict(zip(args[1::2], args[2::2]))["--value"], "embedded")
        rc, out, err = self.make("season-file-volume", "MATCHDAY_PY=probe")
        self.assertNotEqual(rc, 0)
        self.assertIn("DAY", err)

    def test_matchday_token_gives_the_script_the_rehearsal_s_names_and_account(self):
        rc, out, err = self.make("matchday-token", "ROW_STORE_TOKEN_PY=probe")
        self.assertEqual(rc, 0, out + err)
        [args] = [c["args"] for c in fakes.read_log(self.log) if c["cmd"] == "probe"]
        pairs = dict(zip(args[0::2], args[1::2]))
        self.assertEqual(pairs["--secret"], "matchday-row-store-token")
        self.assertEqual(pairs["--worker"], "statbotics-api-worker-matchday")
        self.assertEqual(pairs["--account"], "statbotics-matchday")


PLANTED = "planted-matchday-token-Rk20pQ7x"
PRIMARY = {"POPCORNPENGUINS_CLOUDFLARE_API_TOKEN": "primary-cf-token",
           "POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID": "PRIMARY_ACCOUNT", "PATH": "/usr/bin"}
MEMBER = "serviceAccount:statbotics-matchday@statbotics-staging.iam.gserviceaccount.com"


class Runner:
    """subprocess.run's stand-in for deploy.sh, gcloud and wrangler: records (args, input, env)."""

    def __init__(self, state="created"):
        self.calls, self.state = [], state

    def __call__(self, args, input=None, capture_output=False, text=False, env=None):
        self.calls.append({"args": list(args), "input": input, "env": env})
        out = ""
        if args[-1] == "matchday-token-secret":
            out = (f"matchday-token-secret: {self.state}, granted to {env['MATCHDAY_TOKEN_ACCOUNT']} only\n"
                   "OK: matchday-token-secret\n")
        elif "versions access latest" in " ".join(args):
            out = PLANTED
        return subprocess.CompletedProcess(args, 0, out, "")

    def by(self, *words):
        return [c for c in self.calls if all(w in c["args"] for w in words)]


FAKE_GCLOUD = r'''#!PYTHON
import hashlib, json, os, sys
args = sys.argv[1:]
data = sys.stdin.read() if "--data-file=-" in args else ""
with open(os.environ["FAKE_LOG"], "a") as f:
    f.write(json.dumps({"args": args, "stdin_len": len(data)}) + "\n")
joined = " ".join(args)
if "secrets list" in joined:
    sys.stdout.write(os.environ["FAKE_LISTED"])
elif "get-iam-policy" in joined:
    members = os.environ["FAKE_MEMBERS"].split(",")
    sys.stdout.write(json.dumps({"bindings": [{"role": "roles/secretmanager.secretAccessor", "members": members}]}))
'''


class DeployStep(unittest.TestCase):
    """`deploy.sh matchday-token-secret`, run for real under bash against a fake gcloud."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.tmp, "bin"))
        path = os.path.join(self.tmp, "bin", "gcloud")
        with open(path, "w") as f:
            f.write(FAKE_GCLOUD.replace("PYTHON", sys.executable, 1))
        os.chmod(path, 0o755)
        self.log = os.path.join(self.tmp, "gcloud.jsonl")

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def step(self, listed, members, rotate=""):
        env = {k: v for k, v in os.environ.items() if not k.startswith(("MATCHDAY_", "ROTATE"))}
        env.update(PATH=os.path.join(self.tmp, "bin") + os.pathsep + os.environ["PATH"], FAKE_LOG=self.log,
                   FAKE_LISTED=listed, FAKE_MEMBERS=",".join(members), PROJECT_ID="statbotics-staging", ROTATE=rotate,
                   MATCHDAY_TOKEN_SECRET="matchday-row-store-token", MATCHDAY_TOKEN_ACCOUNT="statbotics-matchday")
        p = subprocess.run([os.path.join(HERE, "deploy.sh"), "matchday-token-secret"], env=env, cwd=self.tmp,
                           capture_output=True, text=True, timeout=60)
        return p.returncode, p.stdout, p.stderr, fakes.read_log(self.log)

    def test_token_granted_to_the_rehearsal_only(self):
        rc, out, err, calls = self.step("projects/1/secrets/row-store-token\n", [MEMBER])
        self.assertEqual(rc, 0, out + err)
        # Made at Google, its value only on gcloud's standard input.
        [create] = [c for c in calls if "secrets" in c["args"] and "create" in c["args"]]
        self.assertIn("matchday-row-store-token", create["args"])
        self.assertEqual(create["stdin_len"], 43)
        # Granted to the rehearsal's account, never to the compute account production runs as.
        [grant] = [c for c in calls if "add-iam-policy-binding" in c["args"]]
        self.assertIn(f"--member={MEMBER}", grant["args"])
        self.assertIn("--role=roles/secretmanager.secretAccessor", grant["args"])
        self.assertNotIn("compute", json.dumps(calls))
        self.assertEqual(out, "matchday-token-secret: created, granted to statbotics-matchday only\n"
                              "OK: matchday-token-secret\n")
        # Run again: no new value; with ROTATE=1 a new version.
        open(self.log, "w").close()
        rc, out, err, calls = self.step("matchday-row-store-token\n", [MEMBER])
        self.assertEqual(rc, 0, out + err)
        self.assertFalse([c for c in calls if "create" in c["args"] or "add" in c["args"]])
        rc, out, err, calls = self.step("matchday-row-store-token\n", [MEMBER], rotate="1")
        self.assertEqual(out.splitlines()[0], "matchday-token-secret: rotated, granted to statbotics-matchday only")

    def test_a_secret_granted_to_another_member_fails_the_step_naming_it(self):
        rc, out, err, _ = self.step("matchday-row-store-token\n",
                                    [MEMBER, "serviceAccount:1-compute@developer.gserviceaccount.com"])
        self.assertNotEqual(rc, 0)
        self.assertIn("also granted to serviceAccount:1-compute@developer.gserviceaccount.com", err)
        self.assertNotIn("matchday-token-secret:", out)

    def test_a_missing_setting_fails_the_step_naming_it(self):
        env = {k: v for k, v in os.environ.items() if not k.startswith("MATCHDAY_")}
        env.update(PATH=os.path.join(self.tmp, "bin") + os.pathsep + os.environ["PATH"], FAKE_LOG=self.log,
                   FAKE_LISTED="", FAKE_MEMBERS=MEMBER, PROJECT_ID="statbotics-staging")
        p = subprocess.run([os.path.join(HERE, "deploy.sh"), "matchday-token-secret"], env=env, cwd=self.tmp,
                           capture_output=True, text=True, timeout=60)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("MATCHDAY_TOKEN_SECRET is not set", p.stderr)
        self.assertEqual(fakes.read_log(self.log), [])


def token(runner, *extra, secret="matchday-row-store-token", worker="statbotics-api-worker-matchday",
          account="statbotics-matchday", exists=True):
    def transport(url, method, timeout_s, headers):
        result = [{"id": "statbotics-api-worker"}] + ([{"id": "statbotics-api-worker-matchday"}] if exists else [])
        return 200, {"content-type": "application/json"}, json.dumps({"success": True, "result": result}).encode()
    argv = ["--project", "statbotics-staging", "--secret", secret, "--worker", worker, "--account", account,
            "--wrangler", "yarn --cwd /checkout/api-worker -s wrangler", "--api", "https://cf.test/client/v4", *extra]
    out = io.StringIO()
    with redirect_stdout(out):
        try:
            rc = rst.main(argv, run=runner, transport=transport, environ=PRIMARY)
        except SystemExit as e:
            out.write(f"{e.code}\n" if isinstance(e.code, str) else "")
            rc = 1 if e.code else 0
    return rc, out.getvalue()


class Token(unittest.TestCase):
    """row_store_token.py --account: Google's half is deploy.sh's matchday-token-secret, never
    row-store-secret (which grants the compute account); the value goes into the rehearsal
    Worker alone."""

    def test_the_google_half_is_the_rehearsal_s_step_and_the_worker_is_the_rehearsal_s(self):
        r = Runner()
        rc, out = token(r)
        self.assertEqual(rc, 0, out)
        steps = [c for c in r.calls if c["args"][0].endswith("deploy.sh")]
        self.assertEqual([s["args"][-1] for s in steps], ["matchday-token-secret"])
        env = steps[0]["env"]
        self.assertEqual((env["MATCHDAY_TOKEN_SECRET"], env["MATCHDAY_TOKEN_ACCOUNT"], env["ROTATE"]),
                         ("matchday-row-store-token", "statbotics-matchday", ""))
        [access] = r.by("versions", "access")
        self.assertEqual(access["args"][-1], "--secret=matchday-row-store-token")
        puts = r.by("secret", "put")
        self.assertEqual([p["args"][-3:] for p in puts], [["ROW_STORE_TOKEN", "--name", "statbotics-api-worker-matchday"]])
        self.assertEqual(puts[0]["input"], PLANTED)
        self.assertNotIn(PLANTED, out + json.dumps([c["args"] for c in r.calls]))
        self.assertEqual(out, "row-store-token: created, granted to statbotics-matchday only, worker set\n")

    def test_rotate_says_when_the_rehearsal_reads_it(self):
        r = Runner(state="rotated")
        rc, out = token(r, "--rotate")
        self.assertEqual(rc, 0, out)
        self.assertEqual(r.calls[0]["env"]["ROTATE"], "1")
        self.assertRegex(out.splitlines()[1], "rehearsal pipeline reads it")

    def test_only_the_rehearsal_s_own_names_are_allowed_before_anything_runs(self):
        # Only the rehearsal token's own names (matchday.env's secret and account, the rehearsal
        # Worker): production's, the rehearsal's other secrets and accounts, any other, refused.
        for kwargs in ({"secret": "row-store-token"}, {"secret": "copy-token"}, {"secret": "tba-auth-key"},
                       {"secret": "other-matchday-token"}, {"secret": "matchday-r2-access-key-id"},
                       {"secret": "matchday-tba-key"}, {"worker": "statbotics-api-worker"},
                       {"worker": "statbotics-proxy"}, {"worker": "statbotics-api-worker-matchday2"},
                       {"account": "statbotics-api"}, {"account": "matchday"},
                       {"account": "statbotics-matchday-setup"}):
            with self.subTest(**kwargs):
                r = Runner()
                rc, out = token(r, **kwargs)
                self.assertEqual(rc, 1, kwargs)
                self.assertIn("is not a name of the match-day rehearsal; refused", out)
                self.assertEqual(r.calls, [])

    def test_without_account_the_rehearsal_s_secret_and_worker_are_refused(self):
        for secret, worker in (("matchday-row-store-token", "statbotics-api-worker"),
                               ("row-store-token", "statbotics-api-worker-matchday")):
            with self.subTest(secret=secret, worker=worker):
                r = Runner()
                argv = ["--project", "statbotics-staging", "--secret", secret, "--worker", worker,
                        "--wrangler", "yarn -s wrangler", "--api", "https://cf.test/client/v4"]
                with self.assertRaises(SystemExit) as stopped:
                    rst.main(argv, run=r, transport=None, environ=PRIMARY)
                self.assertIn("reached only with --account", str(stopped.exception.code))
                self.assertEqual(r.calls, [])

    def test_with_no_rehearsal_worker_it_leaves_the_worker_alone(self):
        r = Runner(state="exists")
        rc, out = token(r, exists=False)
        self.assertEqual(rc, 0, out)
        self.assertFalse(r.by("secret", "put") or r.by("versions", "access"))
        self.assertEqual(out, "row-store-token: exists, granted to statbotics-matchday only, worker absent\n")


if __name__ == "__main__":
    unittest.main()

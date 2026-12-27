"""Tests of the switch rehearsal (`make matchday-switch-rehearsal`, switch_rehearsal.py) and of the
rehearsal mode it runs the writer switch's own code in (writer_switch.py, watcher_deploy.py,
handover_check.py `--mode rehearsal`), against the suite's fakes: the R2 fake
(test_fakes.CloudflareModel), a fake gcloud (test_fakes.fake_bin) and the switch's world of
test_writer_switch.py, its clock moved by the test.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import matchday_isolation as iso
import r2_api
import switch_rehearsal as sr
import test_fakes as fakes
import test_writer_switch as tws
import watcher_deploy as wd
import writer_state
import writer_switch as ws

HERE = Path(__file__).resolve().parent
S = iso.settings()
A = "a" * 40
B = "b" * 40
JOB_ENV = {"PROD": "True", "GCS_BUCKET": S["MATCHDAY_GCS_BUCKET"], "R2_BUCKET": S["MATCHDAY_R2_BUCKET"],
           "R2_PRIVATE_BUCKET": S["MATCHDAY_R2_PRIVATE_BUCKET"], "ROW_STORE_URL": S["MATCHDAY_ROW_STORE_URL"],
           "SENTRY_DSN": S["SENTRY_DSN_MATCHDAY"], "CURRENT_SEASON": "2026", "WATCHER_RUNS": "starter"}
JOB_SECRETS = {"TBA_AUTH_KEY": "matchday-tba-key:latest", "ROW_STORE_TOKEN": "matchday-row-store-token:latest"}
PRODUCTION = {"--bucket": "statbotics-private", "--google-bucket": "statbotics-staging-site", "--service": "statbotics-api",
              "--api-worker": "statbotics-api-worker", "--adopt-job": "statbotics-adopt", "--return-job": "statbotics-return",
              "--starter": "statbotics-watcher", "--private-bucket": "statbotics-private", "--site-bucket": "statbotics-site",
              "--data-address": "data-statbotics.popcornpenguins.com", "--row-store-url": wd.ship_env()["ROW_STORE_URL"],
              "--sentry-dsn": S["SENTRY_DSN_SERVER"], "--tba-secret": "tba-auth-key", "--row-store-secret": "row-store-token"}


def rehearsal_argv(**over):
    argv = sr.switch_argv(S, cf_api="http://127.0.0.1:9/client/v4", s3="http://127.0.0.1:9/s3", release=A, season=2026,
                          project="statbotics-staging", region="us-central1", image="r/statbotics-api@sha256:" + "c" * 64,
                          job_env=JOB_ENV, job_secrets=JOB_SECRETS, job_memory="8Gi", image_file="/nonexistent",
                          rehearsal_file="/nonexistent")
    for flag, value in over.items():
        argv[argv.index(flag) + 1] = value
    return argv


def parse(argv):
    return ws.parser(required=False).parse_args(argv)


class Modes(unittest.TestCase):
    """Each mode allows its own names and refuses the other's before anything is called."""

    def test_each_mode_refuses_the_other_s_names(self):
        rehearsal = wd.rehearsal_names()
        self.assertEqual((rehearsal["adopt_job"], rehearsal["return_job"], rehearsal["api_worker"]),
                         ("statbotics-matchday-adopt", "statbotics-matchday-return", "statbotics-api-worker-matchday"))
        production = {"starter": "statbotics-watcher", "private_bucket": "statbotics-private", "site_bucket": "statbotics-site",
                      "data_address": "data-statbotics.popcornpenguins.com", "api_worker": "statbotics-api-worker",
                      "google_bucket": "statbotics-staging-site", "service": "statbotics-api",
                      "row_store_url": wd.ship_env()["ROW_STORE_URL"], "sentry_dsn": S["SENTRY_DSN_SERVER"],
                      "adopt_job": "statbotics-adopt", "return_job": "statbotics-return", "tba_secret": "tba-auth-key",
                      "row_store_secret": "row-store-token", "account": "statbotics-api"}
        for kind, value in rehearsal.items():
            with self.subTest(kind):
                self.assertEqual(wd.name("rehearsal", kind, value), value)
                with self.assertRaises(wd.Refused):
                    wd.name("production", kind, value)
                if kind in production:
                    self.assertEqual(wd.name("production", kind, production[kind]), production[kind])
                    with self.assertRaises(wd.Refused):
                        wd.name("rehearsal", kind, production[kind])
        with self.assertRaises(wd.Refused):
            wd.name("staging", "starter", "statbotics-watcher")

    def test_a_part_s_settings_and_secrets_are_held_to_the_mode(self):
        wd.env_names("rehearsal", JOB_ENV, "jobs")
        for change in ({"GCS_BUCKET": "statbotics-staging-site"}, {"R2_BUCKET": "statbotics-site"},
                       {"R2_PRIVATE_BUCKET": "statbotics-private"}, {"SENTRY_DSN": S["SENTRY_DSN_SERVER"]}):
            with self.subTest(change), self.assertRaises(wd.Refused):
                wd.env_names("rehearsal", dict(JOB_ENV, **change), "jobs")
        # A rehearsal part without a rehearsal setting would not be a rehearsal process.
        with self.assertRaisesRegex(wd.Refused, "would not be a rehearsal process"):
            wd.env_names("rehearsal", {k: v for k, v in JOB_ENV.items() if k != "CURRENT_SEASON"}, "jobs")
        # A production part with one would be.
        with self.assertRaisesRegex(wd.Refused, "rehearsal process"):
            wd.env_names("production", {"R2_BUCKET": "statbotics-site", "TBA_URL": "http://x/api/v3/"}, "jobs")
        wd.secret_names("rehearsal", ["matchday-tba-key"], "jobs")
        wd.secret_names("production", ["tba-auth-key"], "jobs")
        with self.assertRaises(wd.Refused):
            wd.secret_names("rehearsal", ["tba-auth-key"], "jobs")
        with self.assertRaises(wd.Refused):
            wd.secret_names("production", ["matchday-tba-key"], "jobs")


class SwitchNames(unittest.TestCase):
    """writer_switch.py refuses a mixed set of names before any command runs."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        fakes.fake_bin(self.tmp, "gcloud")
        self.log = os.path.join(self.tmp, "calls.jsonl")
        self.answers = os.path.join(self.tmp, "answers.json")
        with open(self.answers, "w") as f:
            json.dump([["gcloud", ["--format=value(status.url)"], "https://statbotics-matchday-x.a.run.app\n", 0],
                       ["gcloud", ["executions", "list"], json.dumps([
                           tws.execution("statbotics-reprocess-2025", "abcde", running=True),
                           tws.execution("statbotics-matchday-adopt", "fghij", running=True),
                           tws.execution("statbotics-matchday-run", "pqrst", running=True),
                           tws.execution("statbotics-matchday-fill", "uvwxy", running=False)]), 0],
                       ["gcloud", ["jobs", "describe"], "", 1]], f)
        patch = mock.patch.dict(os.environ, {"PATH": self.tmp + os.pathsep + os.environ["PATH"], "FAKE_LOG": self.log,
                                             "FAKE_ANSWERS": self.answers, "FAKE_ENV": ""})
        patch.start()
        self.addCleanup(patch.stop)

    def calls(self):
        return [c["args"] for c in fakes.read_log(self.log)]

    def test_the_rehearsal_s_names_pass_and_any_production_name_is_refused(self):
        ws.CloudOps(parse(rehearsal_argv()), api=None)
        for flag, value in PRODUCTION.items():
            with self.subTest(flag):
                with self.assertRaises(ws.Refused):
                    ws.CloudOps(parse(rehearsal_argv(**{flag: value})), api=None)
        for flag, value in (("--jobs", "statbotics-update"),
                            ("--roll-env", "BACKEND_URL=$server_url,WATCHER_RUNS=none"),
                            ("--roll-secrets", "ROW_STORE_TOKEN=row-store-token:latest"),
                            ("--job-env", "|".join(f"{k}={v}" for k, v in dict(JOB_ENV, R2_BUCKET="statbotics-site").items())),
                            ("--job-secrets", "TBA_AUTH_KEY=tba-auth-key:latest"),
                            ("--job-account", "statbotics-api")):
            with self.subTest(flag):
                with self.assertRaises(ws.Refused):
                    ws.CloudOps(parse(rehearsal_argv(**{flag: value})), api=None)
        self.assertEqual(self.calls(), [])

    def test_the_production_mode_refuses_every_rehearsal_name(self):
        argv = ["--bucket", "statbotics-private", "--release", A, "--data-writer", "watcher", "--curr-year", "2027",
                "--service", "statbotics-api", "--jobs", "statbotics-update statbotics-gc",
                "--roll-env", "RELEASE_COMMIT=x,BACKEND_URL=$server_url,WATCHER_RUNS=none",
                "--job-env", "PROD=True|WATCHER_RUNS=starter", "--job-secrets", "TBA_AUTH_KEY=tba-auth-key:latest"]
        ws.CloudOps(parse(argv), api=None)
        rehearsal = {"--bucket": S["MATCHDAY_R2_PRIVATE_BUCKET"], "--service": S["MATCHDAY_PIPELINE_SERVICE"],
                     "--jobs": "statbotics-matchday-run", "--job-secrets": "TBA_AUTH_KEY=matchday-tba-key:latest",
                     "--roll-env": "BACKEND_URL=$server_url,WATCHER_RUNS=none,CURRENT_SEASON=2026"}
        for flag, value in rehearsal.items():
            with self.subTest(flag):
                changed = list(argv)
                changed[changed.index(flag) + 1] = value
                with self.assertRaises(ws.Refused):
                    ws.CloudOps(parse(changed), api=None)
        for flag, value in (("--adopt-job", "statbotics-matchday-adopt"), ("--starter", "statbotics-watcher-matchday"),
                            ("--api-worker", "statbotics-api-worker-matchday"), ("--mode", "rehearsal")):
            with self.subTest(flag), self.assertRaises(ws.Refused):
                ws.CloudOps(parse(argv + [flag, value]), api=None)
        # The command line refuses before it opens anything.
        with mock.patch.object(r2_api, "from_environment", side_effect=AssertionError("opened")):
            with self.assertRaises(SystemExit) as e:
                ws.main(argv + ["--holder", "--starter", "statbotics-watcher-matchday"])
        self.assertIn("rehearsal", str(e.exception))
        self.assertEqual(self.calls(), [])

    def test_the_rehearsal_drains_its_own_executions_and_runs_its_jobs_as_its_account(self):
        ops = ws.CloudOps(parse(rehearsal_argv()), api=None)
        # The rehearsal's own running executions count; production's and the adoption's do not.
        self.assertEqual(ops.running_executions(), ["statbotics-matchday-run"])
        open(self.log, "w").close()
        ops.run_adoption(1800.0)
        create = [c for c in self.calls() if c[1:4] == ["run", "jobs", "create"]][0]
        self.assertEqual(create[4], "statbotics-matchday-adopt")
        self.assertIn("--service-account=statbotics-matchday@statbotics-staging.iam.gserviceaccount.com", create)
        self.assertIn("--set-secrets=TBA_AUTH_KEY=matchday-tba-key:latest,ROW_STORE_TOKEN=matchday-row-store-token:latest",
                      create)
        open(self.log, "w").close()
        ops.roll("starter")
        roll = [c for c in self.calls() if c[1:4] == ["run", "services", "update"]][0]
        self.assertEqual(roll[4], "statbotics-matchday")
        self.assertIn("--update-env-vars=BACKEND_URL=https://statbotics-matchday-x.a.run.app,WATCHER_RUNS=starter,"
                      "CURRENT_SEASON=2026", roll)
        with self.assertRaises(ws.StepFailed):
            ops.roll("plain")

    def test_the_first_cycle_s_figures_are_read_in_the_rehearsal_s_sentry_project(self):
        import sentry_setup as ss

        ops = ws.CloudOps(parse(rehearsal_argv()), api=None)
        settings = {"SENTRY_ORG": "org"}
        projects = [{"slug": "statbotics-server", "id": "1"}, {"slug": "statbotics-matchday", "id": S["MATCHDAY_SENTRY_PROJECT_ID"]}]
        sentry = mock.Mock()
        sentry.call.return_value = (200, projects)
        mirror, why = ops.sentry_mirror(ss, sentry, settings)
        self.assertEqual((mirror.org, mirror.projects, why), ("org", [S["MATCHDAY_SENTRY_PROJECT_ID"]], ""))
        sentry.call.return_value = (200, [{"slug": "statbotics-matchday", "id": "999"}])
        mirror, why = ops.sentry_mirror(ss, sentry, settings)
        self.assertIsNone(mirror)
        self.assertIn("not " + S["MATCHDAY_SENTRY_PROJECT_ID"], why)


class RehearsalStarter(unittest.TestCase):
    """The production deploy in the rehearsal mode: the rehearsal's names and settings, so its
    starter and containers are rehearsal processes."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        plan = {"start_wall": "2027-01-01T00:00:00Z",
                "segments": [{"from": "2026-03-21T14:00:00Z", "to": "2026-03-21T23:00:00Z", "rate": 6}]}
        self.settings = {"CURRENT_SEASON": "2026", "CLOCK_PLAN": json.dumps(plan, separators=(",", ":")),
                         "TBA_URL": "https://statbotics-matchday-tba-x.a.run.app/api/v3/",
                         "WITHOUT_PLAY": '[["2026-03-21T15:00:00Z","2026-03-21T16:00:00Z"]]',
                         "SEASON_WIDE_FIELDS": "left_out"}
        (self.tmp / "rehearsal.json").write_text(json.dumps(self.settings))

    def config(self, **over):
        a = parse(rehearsal_argv(**{"--rehearsal-settings": str(self.tmp / "rehearsal.json"), **over}))
        return wd.Config.from_args(a)

    def test_its_container_and_starter_carry_the_rehearsal_s_settings(self):
        cfg = self.config()
        names = list(wd.mw.backend_settings().WATCHER_PASSED)
        plain, secrets = wd.container_settings(cfg, "acct", names)
        for n in ("CURRENT_SEASON", "CLOCK_PLAN", "TBA_URL"):
            self.assertEqual(plain[n], self.settings[n])
        self.assertEqual((plain["R2_BUCKET"], plain["R2_PRIVATE_BUCKET"], plain["SENTRY_DSN"]),
                         (S["MATCHDAY_R2_BUCKET"], S["MATCHDAY_R2_PRIVATE_BUCKET"], S["SENTRY_DSN_MATCHDAY"]))
        if "SEASON_WIDE_FIELDS" in names:
            self.assertEqual(plain["SEASON_WIDE_FIELDS"], "left_out")
        self.assertEqual(secrets["TBA_AUTH_KEY"], ("google", "matchday-tba-key"))
        variables = wd.starter_vars(cfg, "acct", "zone1", plain, secrets)
        self.assertEqual((variables["CURRENT_SEASON"], variables["TBA_URL"], variables["WITHOUT_PLAY"]),
                         ("2026", self.settings["TBA_URL"], self.settings["WITHOUT_PLAY"]))
        self.assertIn("CLOCK_PLAN", variables["WATCHER_SETTING_NAMES"].split(","))
        # The backend's own check of a watcher's settings takes them: its rehearsal guards hold
        # each name to the rehearsal's (settings.rehearsal_problems).
        env = {"PATH": os.environ["PATH"], **plain, **{n: wd.CHECKED_SECRET for n in secrets}}
        done = subprocess.run([sys.executable, "-m", "src.settings", "--check", "watcher"], cwd=cfg.backend_dir,
                              env=env, capture_output=True, text=True, timeout=120)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        # The rehearsal's starter token joins the secrets the starter is given.
        with mock.patch.dict(os.environ, {"POPCORNPENGUINS_CLOUDFLARE_API_TOKEN": "t",
                                          "POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID": "acct"}), \
                mock.patch.object(wd.r2_api.R2Api, "derived_key", lambda self, half: f"derived-{half}"):
            values = wd.secret_values(cfg, secrets, read_google=lambda n: f"from-{n}")
        self.assertEqual(values["STARTER_REHEARSAL_TOKEN"], "from-matchday-starter-token")

    def test_the_rehearsal_mode_needs_its_settings_and_refuses_them_in_production(self):
        with self.assertRaisesRegex(wd.Refused, "needs --rehearsal-settings"):
            self.config(**{"--starter-token-secret": ""})
        (self.tmp / "short.json").write_text(json.dumps({"CURRENT_SEASON": "2026"}))
        with self.assertRaises(wd.Refused):
            self.config(**{"--rehearsal-settings": str(self.tmp / "short.json")})
        production = argparse.Namespace(**dict(vars(parse(rehearsal_argv())), mode="production",
                                               **{k[2:].replace("-", "_"): v for k, v in PRODUCTION.items()}))
        with self.assertRaisesRegex(wd.Refused, "rehearsal mode's"):
            wd.Config.from_args(production)

    def test_the_rehearsal_worker_s_holder_and_starter_in_the_rehearsal_mode_only(self):
        model = fakes.CloudflareModel()
        model.scripts[S["MATCHDAY_WORKER"]] = [{"type": "plain_text", "name": "ROW_STORE_HOLDER", "text": "none"},
                                               {"type": "plain_text", "name": "RELEASE_COMMIT", "text": "x"}]
        model.scripts["statbotics-api-worker"] = list(model.scripts[S["MATCHDAY_WORKER"]])
        cf = wd.mw.Cloudflare("t", "acct", opener=fakes.opener(model), api="http://cf/client/v4")
        wd.set_holder(cf, S["MATCHDAY_WORKER"], "required", say=lambda line: None, mode="rehearsal")
        self.assertEqual([b["text"] for b in model.scripts[S["MATCHDAY_WORKER"]] if b["name"] == "ROW_STORE_HOLDER"],
                         ["required"])
        for worker, mode in ((S["MATCHDAY_WORKER"], "production"), ("statbotics-api-worker", "rehearsal")):
            with self.subTest(mode), self.assertRaises(wd.Refused):
                wd.set_holder(cf, worker, "required", say=lambda line: None, mode=mode)
        self.assertEqual([b["text"] for b in model.scripts["statbotics-api-worker"] if b["name"] == "ROW_STORE_HOLDER"],
                         ["none"])
        self.assertFalse(wd.present(cf, S["MATCHDAY_STARTER"], "rehearsal"))
        with self.assertRaises(wd.Refused):
            wd.present(cf, "statbotics-watcher", "rehearsal")
        with self.assertRaises(wd.Refused):
            wd.remove(cf, S["MATCHDAY_STARTER"], say=lambda line: None, mode="production")

    def test_handover_check_refuses_a_mixed_pair(self):
        for argv in (["--mode", "rehearsal", "--bucket", "statbotics-private", "--starter", S["MATCHDAY_STARTER"]],
                     ["--bucket", S["MATCHDAY_R2_PRIVATE_BUCKET"], "--starter", "statbotics-watcher"]):
            import handover_check

            with self.subTest(argv), mock.patch.object(r2_api, "from_environment", side_effect=AssertionError("opened")):
                with self.assertRaises(SystemExit) as e:
                    handover_check.main(argv + ["--release", A])
                self.assertIn("refused", str(e.exception))


# ---------------------------------------------------------------------------- the run's core
class World(tws.World):
    """The switch's world with what the rehearsal adds: the pipeline's roll, the grant's holder in
    its calendar, the site bucket's index written by the watcher and cycle lines at Sentry."""

    def __init__(self, model, site_model):
        super().__init__(model)
        self.site_model = site_model
        self.lines = {}
        self.cycle_every_s = 30
        self.first_queue = 1
        self.first_score_cycle = 5
        self.busy_queue = 40
        self.read_again_s = 4.5
        self.first_rows = 0
        self.lease_lost_at = None
        self.index_same_bytes = False
        site_model.clock = self.clock.now

    def roll(self, runs):
        self._op(f"roll:{runs}")
        self.server_runs = runs

    def write_index(self, by):
        # A held clock over equal data (a day without play in the rehearsal) puts the same bytes
        # at every write: only the write time moves.
        data = b"the same index" if self.index_same_bytes else f"index by {by} at {self.clock.t}".encode()
        self.site_model.buckets.setdefault("site", {})[sr.INDEX_KEY] = (data, "application/octet-stream")
        self.site_model._wrote("site", sr.INDEX_KEY)

    def _first_cycle(self):
        super()._first_cycle()
        self.calendar["holder"] = {"holder": 1, "instance": self.calendar["watcher"]["instance"], "until_ms": 0}
        self._calendar_at = None
        self._grant_cycles()
        self.write_index("watcher")
        self.cycling(RELEASE_A, 1)

    def cycling(self, release, n):
        """A cycle line now, then the next every `cycle_every_s`, while the starter runs."""
        w = self.calendar.get("watcher")
        if self.starter != "deployed" or self._removed_at is not None or w is None or w["release"] != release:
            return
        # A resync on the request list is the watcher's at this cycle's start: it reads its records
        # again, waiting `read_again_s` when the cycle before left files waiting.
        raw = self.model.stored(tws.BUCKET, "watcher/requests.json")
        resync = bool(raw) and any(r["kind"] == "resync" for r in raw["requests"])
        if resync:
            self.model.seed(tws.BUCKET, "watcher/requests.json",
                            {"schema": 1, "requests": [r for r in raw["requests"] if r["kind"] != "resync"]})
        before = self.lines.get(release, [])
        busy = bool(before) and before[-1]["upload_queue"] > 0
        wait = None if self.read_again_s is None else (self.read_again_s if resync and busy else 0.0)
        queue = self.first_queue if n == 1 else (self.busy_queue if n % 4 == 0 else 0)
        line = {"cycle": n, "timestamp": tws.iso(self.clock.t), "row_code": "c/g",
                "changes": 1 if n >= self.first_score_cycle else 0,
                "rows_written": 0, "rows_upserted": self.first_rows if n == 1 else 0, "files_written": 0,
                "upload_queue": queue, "read_again_s": wait, "behind_s": 0, "cycle_s": 20, "rebuild_s": 131}
        self.lines.setdefault(release, []).append(line)
        if n >= 2:
            self.write_index(f"{release[:4]}-{n}")
        if self.lease_lost_at == n:
            self.model.seed(tws.BUCKET, sr.WATCHER_RECORD_KEY, {"source": "watcher", "last_started": None,
                                                               "last_finished": None, "notes": [],
                                                               "failures": [{"kind": sr.LEASE_LOST, "subject": "index"}]})
        self.later(self.cycle_every_s, lambda: self.cycling(release, n + 1))

    def deploy_b(self, release):
        self.calls.append(f"starter-deploy:{release[:4]}")
        if self.watcher_exits_after_s is not None:
            return  # a day without play: a release alone starts no watcher
        self.calendar["watcher"] = {"instance": "watcher-b-1", "release": release, "ready": True}
        self.calendar["holder"] = {"holder": 2, "instance": "watcher-b-1", "until_ms": 0}
        self._calendar_at = None
        self._grant_cycles()
        self.later(20, lambda: self.cycling(release, 1))


RELEASE_A = tws.RELEASE
RELEASE_B = tws.NEXT_RELEASE


class RehearsalCase(unittest.TestCase):
    def setUp(self):
        self.model = fakes.CloudflareModel(buckets=[tws.BUCKET])
        self.site_model = fakes.CloudflareModel(buckets=["site"])
        self.api = r2_api.R2Api(tws.BUCKET, "planted-token", "ACCOUNT", opener=fakes.opener(self.model))
        self.site = r2_api.R2Api("site", "planted-token", "ACCOUNT", opener=fakes.opener(self.site_model))
        self.world = World(self.model, self.site_model)
        self.world.write_index("tick")
        self.out = []
        for p in (mock.patch.object(ws, "_now", self.world.clock.now), mock.patch.object(ws, "_sleep", self.world.clock.sleep)):
            p.start()
            self.addCleanup(p.stop)

    def rehearsal(self):
        w = self.world
        return sr.Rehearsal(self.api, self.site, w, RELEASE_A, RELEASE_B,
                            lines=lambda release: list(w.lines.get(release, [])), deploy=w.deploy_b,
                            handover=lambda release: f"handover-check: {release[:12]} ready",
                            next_tick=lambda: {"gate": 200, "failure_check": 200, "tick_failures": [], "finished": None},
                            say=self.out.append, curr_year=2026)

    def run_and_report(self):
        core = self.rehearsal()
        core.run()
        return core, core.report()

    def checks(self):
        return {line.split(": ")[1]: line.split(": ")[2] for line in self.out if line.startswith("check: ")}


class TheRun(RehearsalCase):
    def test_the_switch_the_hand_over_and_the_way_back_pass_every_check(self):
        core, ok = self.run_and_report()
        self.assertTrue(ok, "\n".join(self.out))
        w = self.world
        # The production switch's operations in order, with the ship's rolls between.
        self.assertEqual([c for c in w.calls if c in ("roll:starter", "roll:none", "adopt", "holder:required",
                                                    "starter-deploy", "starter-deploy:fedc", "return", "holder:none",
                                                    "roll-tick", "full-cycle")],
                         ["roll:starter", "adopt", "holder:required", "starter-deploy", "starter-deploy:fedc",
                          "roll:starter", "return", "holder:none", "roll-tick", "full-cycle"])
        records = core.ev["records"]
        self.assertEqual([(r["writer"], r["step"]) for r in records[:2]], [("tick", "settled"), ("switching", "prepared")])
        self.assertEqual((records[-1]["writer"], records[-1]["step"]), ("tick", "settled"))
        # The gap runs from the drain's record to the first cycle line.
        g = sr.gap(records, core.ev["lines"][RELEASE_A][0])
        self.assertEqual(g["from"], sr.find_record(records, "switching", "drained")["at"])
        self.assertEqual([p[0] for p in g["parts"]], ["adopted", "holder", "starter"])
        self.assertGreater(g["seconds"], 0)
        checks = self.checks()
        self.assertEqual(checks["the first cycle's rows"], "ok")
        for name in sr.NOT_EXERCISED:
            self.assertEqual(checks[f"review {name}"], "not exercised")
        # The end changes nothing once the record is a settled tick.
        self.assertFalse(core.put_back())

    def test_a_lease_lost_in_cycle_two_fails_the_run(self):
        self.world.lease_lost_at = 2
        core, ok = self.run_and_report()
        self.assertFalse(ok)
        self.assertEqual(self.checks()["no watcher-lease-lost"], "FAILED")

    def test_rows_sent_by_the_first_cycle_fail_the_run(self):
        self.world.first_rows = 352
        core, ok = self.run_and_report()
        self.assertFalse(ok)
        self.assertEqual(self.checks()["the first cycle's rows"], "FAILED")
        self.assertIn("352 rows", [l for l in self.out if "the first cycle's rows" in l][0])

    def test_a_resync_is_asked_with_writes_in_flight_and_its_wait_read(self):
        core, ok = self.run_and_report()
        self.assertTrue(ok, "\n".join(self.out))
        tries = core.ev["resyncs"]
        self.assertEqual(len(tries), 1)
        self.assertEqual(tries[0]["queue"], 40)
        self.assertEqual([s for _, s in tries[0]["waited"]], [4.5])
        # The switch's own resync, asked before the first cycle, met no write in flight.
        self.assertEqual(core.ev["lines"][RELEASE_A][0]["read_again_s"], 0.0)

    def test_read_agains_that_never_wait_fail_after_their_tries(self):
        self.world.read_again_s = 0.0
        core, ok = self.run_and_report()
        self.assertFalse(ok)
        self.assertEqual(len(core.ev["resyncs"]), sr.RESYNC_TRIES)
        checks = self.checks()
        self.assertEqual(checks["writes in flight across a read again"], "FAILED")
        self.assertEqual(checks["review 8 the resync's wait in the drain"], "ok")

    def test_a_switch_that_settles_only_after_a_score_fails_its_check(self):
        self.world.first_score_cycle = 1
        core, ok = self.run_and_report()
        self.assertFalse(ok)
        self.assertEqual(self.checks()["settled before the day's first score"], "FAILED")

    def test_no_drain_figure_fails_its_checks(self):
        self.world.read_again_s = None
        core, ok = self.run_and_report()
        self.assertFalse(ok)
        checks = self.checks()
        self.assertEqual(checks["writes in flight across a read again"], "FAILED")
        self.assertEqual(checks["review 8 the resync's wait in the drain"], "FAILED")

    def test_a_failure_part_way_is_put_back_at_the_end(self):
        """A step after the switch settled (the hand-over's check) fails: the end takes the way
        back, so the rehearsal never leaves a watcher writing."""
        core = self.rehearsal()

        def failing(release):
            raise ws.StepFailed("handover-check: failed (made to fail by the test)")
        core.handover = failing
        with self.assertRaises(ws.StepFailed):
            core.run()
        self.assertEqual(writer_state.read(self.api)[0]["writer"], "watcher")
        self.assertTrue(core.put_back())
        rec = writer_state.read(self.api)[0]
        self.assertEqual((rec["writer"], rec["step"], rec["holder"], rec["starter"]), ("tick", "settled", "none", "absent"))
        self.assertEqual(self.world.server_runs, "none")

    def test_a_day_without_play_the_watcher_stops_by_itself_and_the_run_passes(self):
        """Production's case for the switch (the second review of pull request 214, H-B): the
        watcher started for the resync stops by itself 45 s after its first cycle, the line is
        readable 75 s after it; the switch settles, the watcher's stop is waited for, the
        hand-over finds no watcher, the way back and the next tick pass."""
        w = self.world
        w.watcher_exits_after_s = 45
        w.figures_after_s = 75
        w.first_score_cycle = 10 ** 6
        w.index_same_bytes = True  # the clock held: every index write the same bytes (run 11)
        w.write_index("tick")  # the tick's publish, before the switch, the same bytes
        core = sr.Rehearsal(self.api, self.site, w, RELEASE_A, RELEASE_B,
                            lines=lambda release: list(w.lines.get(release, [])), deploy=w.deploy_b,
                            handover=lambda release: "handover-check: no watcher",
                            next_tick=lambda: {"gate": 200, "failure_check": 200, "tick_failures": [], "finished": None},
                            say=self.out.append, curr_year=2026, without_play=True)
        core.run()
        ok = core.report()
        self.assertTrue(ok, "\n".join(self.out))
        checks = self.checks()
        self.assertEqual(checks["the watcher stopped by itself and the switch stayed settled"], "ok")
        self.assertEqual(checks["writes in flight across a read again"], "not exercised")

    def test_a_run_reported_before_its_put_back_still_counts_the_watcher_s_index_writes(self):
        """Run 7 (Sun 12-27) stopped after the switch settled and reported before its end put the
        tick back: with no `returning begun` record the index checks counted no write at all."""
        core = self.rehearsal()

        def failing(release):
            raise ws.StepFailed("handover-check: failed (made to fail by the test)")
        core.handover = failing
        with self.assertRaises(ws.StepFailed):
            core.run()
        self.assertIsNone(sr.find_record(core.ev["records"], "returning", "begun"))
        core.report()
        checks = self.checks()
        self.assertEqual(checks["the index written by the watcher"], "ok", "\n".join(self.out))

    def test_cycle_lines_that_never_come_fail_inside_their_bound(self):
        self.world.cycle_every_s = 10 ** 6
        core = self.rehearsal()
        with self.assertRaisesRegex(ws.StepFailed, "cycle lines at Sentry"):
            core.run()


class Evidence(unittest.TestCase):
    def test_a_step_past_its_bound_fails_its_check(self):
        base = fakes.writer_record("switching", "prepared", at="2026-12-27T10:00:00Z", bound_at="2026-12-27T10:10:00Z")
        later = dict(base, step="refusing", at="2026-12-27T10:12:00Z", bound_at="2026-12-27T10:30:00Z")
        steps = sr.step_times([base, later])
        self.assertEqual(steps, [("switching", "refusing", 720.0, "2026-12-27T10:10:00Z", False)])

    def test_index_writes_are_counted_inside_their_window(self):
        from datetime import datetime, timezone

        t = [datetime(2026, 12, 27, 10, m, tzinfo=timezone.utc) for m in range(6)]
        samples = [(t[0], "tick"), (t[2], "w1"), (t[3], "w2"), (t[5], "tick2")]
        self.assertEqual(sr.index_writes(samples, t[1], t[4]), [(t[2], "w1"), (t[3], "w2")])
        self.assertEqual(sr.index_writes(samples, t[4], t[5]), [(t[5], "tick2")])


class NextTick(unittest.TestCase):
    """The tick after the way back is waited for as the conductor waits for one: its source's
    deadline (sources.json), not a short read time-out (run of Sat 2026-12-26 21:17 PT: the gate
    held its answer past 30 s while it probed the moving day)."""

    def test_the_tick_is_asked_with_its_source_s_deadline_then_its_record_and_failure_check_read(self):
        model = fakes.CloudflareModel(buckets=["private"])
        api = r2_api.R2Api("private", "planted-token", "ACCOUNT", opener=fakes.opener(model))
        asked = []

        def opener(req, timeout=None):
            asked.append((req.full_url, timeout))
            if req.full_url.endswith("/v3/site/update_curr_year"):
                model.seed("private", "failures/tick.json", {"last_finished": "2026-12-27T05:20:00Z", "failures": []})
                return fakes._Resp(200, {}, b'{"status": "ok"}')
            return fakes._Resp(200, {}, b'{"ok": true}')
        clock = iter([tws.T0.replace(year=2026, month=12, day=27, hour=5, minute=19)] * 10)
        got = sr.next_tick(api, "https://pipeline", opener=opener, now=lambda: next(clock), sleep=lambda s: None,
                           say=lambda line: None)
        self.assertEqual(asked[0], ("https://pipeline/v3/site/update_curr_year", sr.tick_deadline_s()))
        self.assertEqual(sr.tick_deadline_s(), 1800.0)
        self.assertEqual((got["gate"], got["failure_check"], got["tick_failures"]), (200, 200, []))


class Cleanup(unittest.TestCase):
    """A run stopped part way (SIGTERM at the conductor's morning, Sat 2026-12-26 21:30 PT) left the
    morning's execution running: the end cancels every running execution of the jobs it ran."""

    def test_running_executions_of_the_run_s_jobs_are_cancelled(self):
        calls = []
        listed = {"statbotics-matchday-run": [tws.execution("statbotics-matchday-run", "q67wm", running=True),
                                              tws.execution("statbotics-matchday-run", "abcde", running=False)],
                  "statbotics-matchday-fill": []}

        def call(argv, env):
            calls.append(argv)
            if "list" in argv:
                job = [a for a in argv if a.startswith("--job=")][0][len("--job="):]
                return 0, json.dumps(listed[job]), ""
            return 0, "", ""
        cmd = SimpleNamespace(args=SimpleNamespace(project="p", region="r"), call=call,
                              gcloud=lambda *a, what=None: call(["gcloud", "--project=p", *a], None)[1])
        said = []
        sr.cancel_running(cmd, ["statbotics-matchday-run", "statbotics-matchday-fill"], said.append)
        cancels = [c for c in calls if "cancel" in c]
        self.assertEqual(len(cancels), 1)
        self.assertIn("statbotics-matchday-run-q67wm", cancels[0])
        self.assertEqual(said, ["cleanup: execution statbotics-matchday-run-q67wm cancelled"])


class EndOnly(unittest.TestCase):
    """A run cut off by the network (Sat 2026-12-26 22:30 PT, its end's every call refused) left a
    settled watcher, its starter, the jobs and its two image tags: `--end` runs the end alone with
    the rehearsal pipeline's own clock, deploying nothing, and deletes only the tags named."""

    def test_the_end_alone_puts_back_with_the_pipeline_s_clock_and_deletes_only_the_named_tags(self):
        import matchday_command as mc

        plan = json.dumps({"start_wall": "2026-12-27T06:06:00Z", "segments": []})
        gcloud_calls, deployed = [], []

        class Cmd:
            def __init__(self, args, s, call, now):
                self.args, self.s = args, s
                self.cfg = {"season": 2026, "region": args.region, "stopped": ["a", "b"]}
                self.revision = {"spec": {"containers": [{"env": [], "resources": {"limits": {"memory": "4Gi"}}}]}}

            def gcloud(self, *argv, what=None):
                gcloud_calls.append(argv)
                if argv[:2] == ("projects", "describe"):
                    return "123\n"
                if argv[:2] == ("run", "services"):
                    return json.dumps({"status": {"latestReadyRevisionName": "rev-1"}})
                return json.dumps({"spec": {"containers": [{"env": [{"name": "CLOCK_PLAN", "value": plan}]}]}})

            def service_url(self, name):
                return f"https://{name}.example"

            def deploy_sh(self, *a, **k):
                deployed.append(a)

        got = {}
        with mock.patch.object(mc, "Command", Cmd), mock.patch.object(mc, "step_checks", lambda cmd: None), \
                mock.patch.object(mc, "step_plan", lambda cmd: None), \
                mock.patch.object(sr, "releases", lambda c, h: ("A" * 40, "B" * 40)), \
                mock.patch.object(sr, "rehearsal_core", lambda *args: got.update(cfg=args[1].cfg) or "core"), \
                mock.patch.object(sr, "registry_tags", lambda starter: {"old1", "f9693d217984", "90918e1f94e2"}), \
                mock.patch.object(sr, "cleanup", lambda cmd, core, jobs, before, s, say: got.update(
                    core=core, jobs=jobs, before=before)):
            s = {"MATCHDAY_PIPELINE_SERVICE": "statbotics-matchday", "MATCHDAY_STAND_IN_SERVICE": "stand-in",
                 "MATCHDAY_ADOPT_JOB": "statbotics-matchday-adopt", "MATCHDAY_RETURN_JOB": "statbotics-matchday-return",
                 "MATCHDAY_STARTER": "statbotics-watcher-matchday"}
            args = SimpleNamespace(day="2026-03-21", project="p", region="r", production_service="statbotics-api",
                                   commit=None, handover_commit=None, tags="f9693d217984,90918e1f94e2")
            self.assertEqual(sr.end_only(args, s, lambda line: None), 0)
        self.assertEqual(got["core"], "core")
        self.assertEqual(got["cfg"]["plan_text"], plan)
        self.assertEqual(got["cfg"]["stand_in_url"], "https://stand-in.example")
        self.assertEqual(got["jobs"], ["statbotics-matchday-adopt", "statbotics-matchday-return"])
        self.assertEqual(got["before"], {"old1"})  # only the named tags deleted
        self.assertEqual(deployed, [])


class HeldAt(unittest.TestCase):
    def test_the_plan_is_held_at_the_moment_given_with_its_wall_start_kept(self):
        plan = json.dumps({"start_wall": "2026-12-28T10:00:00Z",
                           "segments": [{"from": "2026-03-21T12:10:21Z", "to": "2026-03-21T18:00:00Z", "rate": 6}]})
        held = json.loads(sr.held_at(plan, datetime(2026, 2, 20, 12, 0, tzinfo=timezone.utc)))
        self.assertEqual(held, {"start_wall": "2026-12-28T10:00:00Z",
                                "segments": [{"from": "2026-02-20T12:00:00Z", "to": "2026-02-20T13:00:00Z", "rate": 1}]})


class CycleLines(unittest.TestCase):
    def test_lines_are_read_from_the_run_s_start_page_by_page(self):
        """Run 7 (Sun 12-27) ran at run 6's release and read run 6's first 100 lines of the last 12
        hours, never its own: lines are read from the run's start, every page."""
        import sentry_setup as ss

        asked = []
        rows = [{"timestamp": f"2026-12-27T09:{i // 60:02d}:{i % 60:02d}Z", "row_code": "r",
                 **{ss._num(n): float(i + 1 if n == "cycle" else 0) for n in sr.LINE_NUMBERS}} for i in range(150)]

        def log_rows(sentry, mirror, minutes, query=None, fields=None, sort=None, per_page=100, cursor=None, period=None):
            offset = int(cursor.split(":")[1])
            asked.append((period, offset))
            return 200, {"data": rows[offset:offset + per_page]}

        ops = SimpleNamespace(environ={"SENTRY_AUTH_TOKEN": "t"}, sentry_mirror=lambda ss_, s, st: ("mirror", None))
        since = datetime(2026, 12, 27, 9, 0, tzinfo=timezone.utc)
        with mock.patch.object(ss, "_log_rows", log_rows), mock.patch.object(ss, "read_settings",
                                                                             lambda p: {"SENTRY_HOST": "h"}):
            got = sr.cycle_lines(ops, "a" * 40, since)
        self.assertEqual(len(got), 150)
        self.assertEqual([o for _, o in asked], [0, 100])
        self.assertTrue(all(p[0] == since for p, _ in asked))


class Releases(unittest.TestCase):
    def test_commits_given_short_are_made_full(self):
        # The end of Sun 12-27 was given HANDOVER_COMMIT=90918e1f94e2 and the record refused it
        # ("release '90918e1f94e2' is not a commit") after the roll had run.
        head = subprocess.run(["git", "-C", str(sr.REPO), "log", "-1", "--format=%H", "HEAD", "--", "backend"],
                              capture_output=True, text=True).stdout.strip()
        later = subprocess.run(["git", "-C", str(sr.REPO), "log", "-1", "--format=%H", "HEAD"],
                               capture_output=True, text=True).stdout.strip()
        if head == later:
            self.skipTest("HEAD changed backend/: no second release of the same backend/ to name")
        a, b = sr.releases(head[:12], later[:12])
        self.assertEqual((a, b), (head, later))


class Target(unittest.TestCase):
    def test_the_target_runs_the_script_with_the_rig_s_project(self):
        mk = (HERE / "matchday.mk").read_text()
        block = mk[mk.index("matchday-switch-rehearsal:"):]
        block = block[:block.index("\n\n")]
        self.assertIn("$(NEED_PROJECT)", block)
        self.assertIn("switch_rehearsal.py --day $(DAY) --project $(PROJECT_ID)", block)
        self.assertIn("--s3 $(R2_S3)", block)


if __name__ == "__main__":
    unittest.main()

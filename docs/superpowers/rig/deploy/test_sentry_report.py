"""Tests of sentry_report.py, the rig's and the workflows' sender (interfaces 5.2). Sentry is
stood in for by an opener over SentryModel, with refusal and timeout switches."""
import contextlib
import io
import json
import os
import socket
import subprocess
import sys
import unittest
import urllib.error
from unittest import mock

import sentry_report as sr
import test_fakes as fakes
import test_sentry_setup as tss

DSN = "https://abc123@o42.ingest.us.sentry.io/7"
COMMIT = "a" * 40
WORKFLOW = ["workflow", "--dsn", DSN, "--release", COMMIT, "--name", "n", "--run", "https://x/runs/1", "--job", "j"]
HERE = os.path.dirname(os.path.abspath(__file__))


def quiet(fn, *a, **kw):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        rc = fn(*a, **kw)
    return rc, out.getvalue()


class Dsn(unittest.TestCase):
    def test_parse_dsn(self):
        d = sr.parse_dsn(DSN)
        self.assertEqual((d.scheme, d.public_key, d.host, d.project), ("https", "abc123", "o42.ingest.us.sentry.io", "7"))
        self.assertEqual(sr.parse_dsn("http://k@127.0.0.1:9000/3").host, "127.0.0.1:9000")

    def test_an_empty_dsn_fails_naming_the_setting(self):
        with self.assertRaises(SystemExit) as cm:
            sr.parse_dsn("")
        self.assertIn("SENTRY_DSN_SERVER", str(cm.exception))


class Envelope(unittest.TestCase):
    def test_an_envelope_carries_the_release_tags_and_fingerprint(self):
        event = sr.event("Deploy failed at build-api (release aaaaaaaaaaaa)", COMMIT, {"part": "deploy"},
                         ["ship step failed: build-api"], lines="line 1\nline 2", first_step="First step: x.")
        header, item, body = [json.loads(x) for x in sr.envelope(event, sr.parse_dsn(DSN)).decode().splitlines()]
        self.assertEqual(header["dsn"], DSN)
        self.assertEqual(header["event_id"], body["event_id"])
        self.assertEqual(item["type"], "event")
        self.assertEqual(body["release"], COMMIT)
        self.assertEqual(body["tags"], {"part": "deploy"})
        self.assertEqual(body["level"], "error")
        # Sentry titles an event with no exception by its message's first line.
        self.assertNotIn("exception", body)
        self.assertEqual(body["logentry"]["formatted"],
                         "Deploy failed at build-api (release aaaaaaaaaaaa)\nFirst step: x.")
        self.assertEqual(body["fingerprint"], ["ship step failed: build-api"])
        self.assertEqual(body["extra"]["lines"], "line 1\nline 2")


class Workflow(unittest.TestCase):
    def test_a_failed_workflow_is_titled_by_its_name_and_names_its_run(self):
        model, log = fakes.SentryModel(), []
        run = "https://github.com/o/r/actions/runs/1"
        rc, _ = quiet(sr.main, ["workflow", "--dsn", DSN, "--release", COMMIT, "--name", "Location tables",
                                "--run", run, "--job", "tables"],
                      opener=fakes.opener(model, log))
        self.assertEqual(rc, 0)
        self.assertEqual(log[0][1], "https://o42.ingest.us.sentry.io/api/7/envelope/")
        self.assertIn("sentry_key=abc123", log[0][2]["x-sentry-auth"])
        [ev] = model.events()
        self.assertEqual(ev["logentry"]["formatted"], f"Workflow failed: Location tables\nFirst step: open the run {run}.")
        self.assertEqual(ev["tags"], {"part": "workflow", "kind": "workflow-failed", "subject": "Location tables",
                                      "run": run, "job": "tables"})
        # The issue the first reports opened: a reworded title regroups nothing.
        self.assertEqual(ev["fingerprint"], ["workflow failed: Location tables"])


class LogLine(unittest.TestCase):
    def test_a_log_line_envelope_has_the_shape_sentry_accepted(self):
        """As the server's SDK 2.78.0 sent it and Sentry accepted it (Tue 12-15 07:30 PT)."""
        body = sr.log_envelope(sr.log_line("Test log line from the deploy rig m1", COMMIT, {"kind": "test"}))
        header, item, payload = [json.loads(x) for x in body.decode().splitlines()]
        self.assertEqual(set(header), {"sent_at"})
        self.assertEqual(item, {"type": "log", "item_count": 1,
                                "content_type": "application/vnd.sentry.items.log+json"})
        self.assertEqual(payload["version"], 2)
        [line] = payload["items"]
        self.assertEqual((line["level"], line["body"]), ("warn", "Test log line from the deploy rig m1"))
        self.assertIsInstance(line["timestamp"], float)
        self.assertEqual(line["attributes"]["kind"], {"value": "test", "type": "string"})
        self.assertEqual(line["attributes"]["sentry.release"], {"value": COMMIT, "type": "string"})
        self.assertEqual(line["attributes"]["sentry.severity_number"], {"value": 13, "type": "integer"})
        # Sentry answers 200 to a line without one and then discards it (seen Tue 12-15).
        self.assertRegex(line["trace_id"], r"^[0-9a-f]{32}$")

    def test_the_test_mode_sends_one_error_and_one_log_line_with_its_mark(self):
        model, log = fakes.SentryModel(), []
        rc, _ = quiet(sr.main, ["test", "--dsn", DSN, "--release", COMMIT, "--mark", "st-1"],
                      opener=fakes.opener(model, log))
        self.assertEqual(rc, 0)
        self.assertEqual([e["logentry"]["formatted"] for e in model.events()],
                         [f"Test report from the deploy rig (release {COMMIT[:12]}) st-1"])
        self.assertEqual([l["body"] for l in model.logs()],
                         [f"Test log line from the deploy rig (release {COMMIT[:12]}) st-1"])
        self.assertEqual(model.discarded, [])
        self.assertEqual({u for _, u, *_ in log}, {"https://o42.ingest.us.sentry.io/api/7/envelope/"})

    def test_the_test_mode_fails_when_its_log_line_is_not_accepted(self):
        model = fakes.SentryModel()
        model.refuse_logs = 429
        rc, out = quiet(sr.main, ["test", "--dsn", DSN, "--release", COMMIT], opener=fakes.opener(model))
        self.assertEqual(rc, 1)
        self.assertIn("sentry: not sent: HTTP 429", out)


class Checkin(unittest.TestCase):
    def test_checkin_calls_the_cron_address(self):
        model, log = fakes.SentryModel(), []
        rc, _ = quiet(sr.main, ["checkin", "--dsn", DSN, "--monitor", "location-tables", "--status", "in_progress"],
                      opener=fakes.opener(model, log))
        self.assertEqual(rc, 0)
        self.assertEqual(log[0][1], "https://o42.ingest.us.sentry.io/api/7/cron/location-tables/abc123/?status=in_progress")
        self.assertEqual(model.checkins, [("7", "location-tables", "abc123", "in_progress")])


class Refusals(unittest.TestCase):
    def test_a_send_that_times_out_is_printed(self):
        def hangs(req, timeout=None):
            raise socket.timeout("timed out")
        rc, out = quiet(sr.main, WORKFLOW, opener=hangs)
        self.assertEqual(rc, 0)
        self.assertIn("sentry: not sent: timeout", out)

    def test_the_test_mode_fails_when_its_error_is_not_accepted(self):
        """Seeing-ship review, finding 16: `make sentry-test` proves delivery, so its send
        not being accepted fails it (a ship step's report never changes an exit code)."""
        model = fakes.SentryModel()
        rc, _ = quiet(sr.main, ["test", "--dsn", DSN, "--release", COMMIT], opener=fakes.opener(model))
        self.assertEqual(rc, 0)
        [ev] = model.events()
        self.assertEqual(ev["logentry"]["formatted"], "Test report from the deploy rig (release aaaaaaaaaaaa)")
        self.assertEqual(ev["tags"], {"part": "deploy", "kind": "test"})
        self.assertEqual(ev["fingerprint"], ["rig test error"])
        # A test report is no fault of production: its own environment.
        self.assertEqual(ev["environment"], "test")
        model.refuse = 429
        rc, out = quiet(sr.main, ["test", "--dsn", DSN, "--release", COMMIT], opener=fakes.opener(model))
        self.assertEqual(rc, 1)
        self.assertIn("sentry: not sent: HTTP 429", out)

    def test_a_refused_send_is_printed_and_changes_no_exit_code(self):
        model = fakes.SentryModel()
        model.refuse = 429
        rc, out = quiet(sr.main, WORKFLOW, opener=fakes.opener(model))
        self.assertEqual(rc, 0)
        self.assertIn("sentry: not sent: HTTP 429", out)

    def test_an_unreachable_sentry_is_printed(self):
        def refused(req, timeout=None):
            raise urllib.error.URLError(ConnectionRefusedError(111, "Connection refused"))
        rc, out = quiet(sr.main, ["checkin", "--dsn", DSN, "--monitor", "m", "--status", "ok"], opener=refused)
        self.assertEqual(rc, 0)
        self.assertIn("sentry: not sent:", out)

    def test_send_is_given_its_timeout(self):
        seen = []
        sr.send("https://x/api/1/envelope/", b"", opener=lambda req, timeout=None: seen.append(timeout) or fakes._Resp(200, {}, b"{}"),
                timeout_s=0.5)
        self.assertEqual(seen, [0.5])


class Run(unittest.TestCase):
    def test_a_failing_command_sends_its_last_lines_with_secrets_removed_and_keeps_its_code(self):
        model = fakes.SentryModel()
        script = "import sys\nfor i in range(80): print('line', i)\nprint('key tba-secret-xyz and token cf-secret-abc')\nsys.exit(3)\n"
        env = {"TBA_AUTH_KEY": "tba-secret-xyz", "POPCORNPENGUINS_CLOUDFLARE_API_TOKEN": "cf-secret-abc"}
        log = "/x/ship-logs/20261216T030000Z-aaaaaaaaaaaa.log"
        with mock.patch.dict(os.environ, env):
            rc, out = quiet(sr.main, ["run", "--dsn", DSN, "--release", COMMIT, "--step", "upload", "--log", log,
                                      "--", sys.executable, "-c", script], opener=fakes.opener(model))
        self.assertEqual(rc, 3)
        self.assertIn("line 79", out)  # the output passes through
        ev = model.events()[0]
        self.assertEqual(ev["logentry"]["formatted"],
                         "Deploy failed at upload (release aaaaaaaaaaaa)\n"
                         "First step: read the ship log 20261216T030000Z-aaaaaaaaaaaa.log.")
        self.assertEqual(ev["tags"], {"part": "deploy", "kind": "step-failed", "subject": "upload",
                                      "ship_log": "20261216T030000Z-aaaaaaaaaaaa.log"})
        # The issue the first reports opened for this step: a reworded title regroups nothing.
        self.assertEqual(ev["fingerprint"], ["ship step failed: upload"])
        lines = ev["extra"]["lines"].splitlines()
        self.assertEqual(len(lines), 50)
        self.assertEqual(lines[-1], "key [removed] and token [removed]")
        self.assertNotIn("tba-secret-xyz", json.dumps(model.envelopes))

    def test_the_legacy_account_s_token_is_removed_too(self):
        # Every ship holds the legacy account's token since phase 2 (its proxy's upload).
        model = fakes.SentryModel()
        script = "import sys\nprint('legacy legacy-secret-123 at [removed]')\nsys.exit(2)\n"
        env = {"CLOUDFLARE_API_TOKEN": "legacy-secret-123"}
        log = "/x/ship-logs/20261216T030000Z-aaaaaaaaaaaa.log"
        with mock.patch.dict(os.environ, env):
            rc, _ = quiet(sr.main, ["run", "--dsn", DSN, "--release", COMMIT, "--step", "upload-proxies", "--log", log,
                                    "--", sys.executable, "-c", script], opener=fakes.opener(model))
        self.assertEqual(rc, 2)
        self.assertEqual(model.events()[0]["extra"]["lines"].splitlines()[-1], "legacy [removed] at [removed]")

    def test_a_passing_command_sends_nothing(self):
        model = fakes.SentryModel()
        rc, out = quiet(sr.main, ["run", "--dsn", DSN, "--release", COMMIT, "--step", "s", "--log", "l.log", "--",
                                  sys.executable, "-c", "print(1)"],
                        opener=fakes.opener(model), environ={})
        self.assertEqual((rc, model.envelopes), (0, []))
        # Without the token the step's issue is not looked at, and the line says so.
        self.assertIn("sentry: a passed step's issue not looked at: SENTRY_AUTH_TOKEN is not set", out)

    def passing(self, step, fake, environ=None):
        return quiet(sr.main, ["run", "--dsn", DSN, "--release", COMMIT, "--step", step, "--log", "l.log", "--",
                               sys.executable, "-c", "print(1)"],
                     opener=fake, environ={"SENTRY_AUTH_TOKEN": tss.TOKEN} if environ is None else environ)

    @staticmethod
    def organisation():
        """A FakeSentry holding the mirror's two projects and another session's."""
        fake = tss.FakeSentry()
        for slug, platform in (("statbotics-server", "python"), ("statbotics-pages", "javascript"),
                               ("penguinslicer", "javascript")):
            fake.add_project(slug, platform)
        return fake

    def test_a_passing_step_resolves_its_own_open_issue_and_no_other(self):
        """The issue hygiene design: a deploy failure is resolved when the same step next
        passes; a later failure of the step reopens it as a regression. Another project's
        issue with the same tags is not the mirror's and stays."""
        fake = self.organisation()
        mine = fake.add_issue("STATBOTICS-SERVER-C", "Deploy failed at ship-check (release 52c59dec961e)",
                              part="deploy", kind="step-failed", subject="ship-check")
        other = fake.add_issue("STATBOTICS-SERVER-B", "Deploy failed at check-prepared (release 6a003686b990)",
                               part="deploy", kind="step-failed", subject="check-prepared")
        elsewhere = fake.add_issue("PENGUINSLICER-2", "Deploy failed at ship-check", project="penguinslicer",
                                   part="deploy", kind="step-failed", subject="ship-check")
        rc, out = self.passing("ship-check", fake)
        self.assertEqual(rc, 0, out)
        self.assertEqual((mine["status"], other["status"], elsewhere["status"]),
                         ("resolved", "unresolved", "unresolved"))
        self.assertIn("sentry: resolved STATBOTICS-SERVER-C: ship-check passed", out)
        self.assertNotIn(tss.TOKEN, out)
        mirror = sorted(fake.projects[s]["id"] for s in ("statbotics-server", "statbotics-pages"))
        self.assertEqual([sorted(q["project"]) for q in fake.issue_queries], [mirror])

    def test_a_passing_step_with_no_open_issue_changes_nothing_and_prints_nothing(self):
        fake = self.organisation()
        rc, out = self.passing("upload", fake)
        self.assertEqual((rc, out.strip(), fake.writes()), (0, "1", []))

    def test_a_passing_step_without_the_mirror_s_projects_says_so_and_keeps_its_code(self):
        fake = tss.FakeSentry()
        rc, out = self.passing("upload", fake)
        self.assertEqual(rc, 0)
        self.assertIn("sentry: a passed step's issue not looked at: no project statbotics-server,"
                      " statbotics-pages in Sentry", out)
        self.assertEqual(fake.issue_queries, [])

    def test_a_passing_step_keeps_its_code_when_sentry_cannot_be_asked(self):
        def hangs(req, timeout=None):
            raise socket.timeout("timed out")
        rc, out = self.passing("upload", hangs)
        self.assertEqual(rc, 0)
        self.assertIn("sentry: a passed step's issue not looked at: timeout", out)
        fake = self.organisation()
        fake.refuse[("GET", f"organizations/{tss.ORG}/issues/")] = (500, {"detail": "down"})
        rc, out = self.passing("upload", fake)
        self.assertEqual(rc, 0)
        self.assertIn("sentry: a passed step's issue not looked at: 500: down", out)

    def test_a_passing_step_keeps_its_code_when_sentry_s_answer_is_cut_short(self):
        import http.client

        def cut(req, timeout=None):
            raise http.client.IncompleteRead(b"{", 10)
        rc, out = self.passing("upload", cut)
        self.assertEqual(rc, 0)
        self.assertIn("sentry: a passed step's issue not looked at: IncompleteRead", out)

    def test_run_from_the_command_line_against_a_refusing_sentry_keeps_the_command_s_code(self):
        services = fakes.FakeServices()
        services.sentry.refuse = 503
        try:
            p = subprocess.run([sys.executable, os.path.join(HERE, "sentry_report.py"), "run", "--dsn", services.dsn(),
                                "--release", COMMIT, "--step", "s", "--log", "l.log", "--",
                                sys.executable, "-c", "import sys; sys.exit(4)"],
                               capture_output=True, text=True, timeout=30)
        finally:
            services.close()
        self.assertEqual(p.returncode, 4)
        self.assertIn("sentry: not sent: HTTP 503", p.stdout)


if __name__ == "__main__":
    unittest.main()

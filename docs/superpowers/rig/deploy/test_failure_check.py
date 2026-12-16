"""Tests of failure_check.py (interfaces 7.3; F4.1's rig part, F4.4). The mirror is stood in
for by MirrorModel and the private bucket by CloudflareModel, through openers."""
import contextlib
import io
import json
import unittest
from datetime import datetime, timezone

import failure_check as fc
import r2_api
import test_fakes as fakes

URL = "https://api.example"
NOW = datetime(2026, 12, 16, 3, 10, tzinfo=timezone.utc)


def item(source, reason="failed", kind="write-failed", subject="event/2027casf", at="2026-12-16T03:05:00Z"):
    return {"source": source, "reason": reason, "kind": kind, "subject": subject, "at": at}


class Base(unittest.TestCase):
    def setUp(self):
        self.mirror = fakes.MirrorModel()
        self.cloudflare = fakes.CloudflareModel(buckets=["statbotics-private"])
        self.log = []

    def r2(self):
        return r2_api.R2Api("statbotics-private", "t", "a", opener=fakes.opener(self.cloudflare),
                            api="https://api.cloudflare.com/client/v4")

    def run_check(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            try:
                rc = fc.main(list(argv), opener=fakes.opener(self.mirror, self.log), r2=self.r2(), now=lambda: NOW,
                             wait=lambda s: None)
            except SystemExit as e:
                if not isinstance(e.code, int):
                    raise
                rc = e.code
        return rc, out.getvalue().splitlines()


class TheCheck(Base):
    def test_a_failure_for_this_release_exits_non_zero_a_standing_one_is_printed_and_does_not(self):
        self.mirror.failures = (503, {"ok": False, "failing": [item("tick", "late", None, None)],
                                      "standing": [item("job-icon-update")]})
        rc, lines = self.run_check("--url", URL, "--since", "2026-12-16T02:58:00Z")
        self.assertEqual(rc, 1)
        self.assertIn("failing: tick late", lines[0])
        self.assertTrue(any(l.startswith("standing: job-icon-update failed write-failed event/2027casf") for l in lines))
        self.assertEqual(lines[-1], "failure-check: 1 failing")
        self.assertEqual(self.mirror.requests[0][1], {"since": "2026-12-16T02:58:00Z"})

        self.mirror.failures = (200, {"ok": True, "failing": [], "standing": [item("job-icon-update")]})
        rc, lines = self.run_check("--url", URL, "--since", "2026-12-16T02:58:00Z")
        self.assertEqual(rc, 0)
        self.assertTrue(lines[0].startswith("standing: job-icon-update"))
        self.assertEqual(lines[-1], "failure-check: ok")

    def test_no_answer_after_three_tries_is_failing(self):
        self.mirror.down_for = 3
        rc, lines = self.run_check("--url", URL)
        self.assertEqual(rc, 1)
        self.assertEqual(len(self.mirror.requests), 3)
        self.assertIn("failing: no answer from the failure check after 3 tries", lines)
        self.assertEqual(lines[-1], "failure-check: 1 failing")

    def test_an_answer_on_the_third_try_counts(self):
        self.mirror.down_for = 2
        rc, lines = self.run_check("--url", URL)
        self.assertEqual((rc, lines[-1]), (0, "failure-check: ok"))

    def test_each_try_is_given_its_timeout(self):
        self.run_check("--url", URL, "--try-timeout", "0.25")
        self.assertEqual(self.log[0][4], 0.25)

    def test_it_sends_its_own_user_agent(self):
        self.run_check("--url", URL)
        self.assertEqual(self.log[0][2]["user-agent"], fc.USER_AGENT)
        self.assertTrue(fc.USER_AGENT.startswith("statbotics-rig/"))

    def test_an_answer_that_is_not_the_report_is_failing_and_named_not_a_traceback(self):
        self.mirror.failures = (200, {"detail": "Not Found"})
        rc, lines = self.run_check("--url", URL)
        self.assertEqual(rc, 1)
        self.assertIn("answered something other than its report", lines[0])
        self.assertEqual(lines[-1], "failure-check: 1 failing")

    def test_a_pause_window_is_printed(self):
        self.mirror.failures = (200, {"ok": True, "failing": [], "standing": [], "paused_until": "2026-12-16T09:00:00Z"})
        rc, lines = self.run_check("--url", URL)
        self.assertIn("paused until 2026-12-16T09:00:00Z", lines)


class Init(Base):
    def test_init_writes_started_json_only_if_absent(self):
        rc, lines = self.run_check("--init", "--bucket", "statbotics-private")
        self.assertEqual(rc, 0)
        body = json.loads(self.r2().get("failures/_started.json"))
        self.assertEqual(body, {"schema": 1, "started": "2026-12-16T03:10:00Z"})
        self.r2().put("failures/_started.json", b'{"schema": 1, "started": "2026-12-01T00:00:00Z"}')
        rc, lines = self.run_check("--init", "--bucket", "statbotics-private")
        self.assertEqual(rc, 0)
        self.assertEqual(json.loads(self.r2().get("failures/_started.json"))["started"], "2026-12-01T00:00:00Z")
        self.assertIn("already", lines[-1])


class Pause(Base):
    def test_pause_writes_the_window_and_unpause_deletes_it(self):
        self.run_check("--pause", "6", "--by", "pause-cron", "--bucket", "statbotics-private")
        body = json.loads(self.r2().get("failures/pause.json"))
        self.assertEqual(body, {"schema": 1, "until": "2026-12-16T09:10:00Z", "by": "pause-cron",
                                "written": "2026-12-16T03:10:00Z"})
        self.run_check("--unpause", "--bucket", "statbotics-private")
        self.assertIsNone(self.r2().get("failures/pause.json"))


class RanSince(Base):
    def info(self, finished):
        self.mirror.info = {"FAILURES": {s: {"last_started": t, "last_finished": t, "failures": [], "notes": []}
                                         for s, t in finished.items()}}

    def test_ran_since_passes_only_when_every_named_source_finished_after_it(self):
        self.info({"tick": "2026-12-16T03:05:00Z", "job-tba-sweep": "2026-12-15T05:31:00Z"})
        rc, lines = self.run_check("--url", URL, "--ran-since", "2026-12-16T03:00:00Z", "--sources", "tick")
        self.assertEqual((rc, lines[-1]), (0, "ran-since: ok"))
        self.assertIn("tick: last finished 2026-12-16T03:05:00Z", lines)
        rc, lines = self.run_check("--url", URL, "--ran-since", "2026-12-16T03:00:00Z", "--sources", "tick,job-tba-sweep")
        self.assertEqual(rc, 1)
        self.assertEqual(lines[-1], "ran-since: 1 not finished since 2026-12-16T03:00:00Z")
        self.assertEqual(self.mirror.requests[-1][0], "/info")

    def test_by_default_every_source_with_a_job_is_named(self):
        self.info({"tick": "2026-12-16T03:05:00Z"})
        rc, lines = self.run_check("--url", URL, "--ran-since", "2026-12-16T03:00:00Z")
        self.assertEqual(rc, 1)
        named = [l.split(":")[0] for l in lines[:-1]]
        self.assertEqual(named, ["tick", "job-blob-collection", "job-tba-sweep", "job-team-refresh", "job-icon-update"])
        self.assertIn("job-icon-update: never finished", lines)

    def test_an_unknown_source_is_refused(self):
        with self.assertRaises(SystemExit):
            self.run_check("--url", URL, "--ran-since", "2026-12-16T03:00:00Z", "--sources", "nonsense")


if __name__ == "__main__":
    unittest.main()

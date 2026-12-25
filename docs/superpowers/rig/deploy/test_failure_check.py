"""Tests of failure_check.py (interfaces 7.3; F4.1's rig part, F4.4). The mirror is stood in
for by MirrorModel and the private bucket by CloudflareModel, through openers."""
import contextlib
import io
import json
import os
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


CONTRACT_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "..", "backend", "tests",
                             "data", "writer_state_contract.json")
with open(CONTRACT_PATH) as f:
    JUDGED = json.load(f)["judged"]
NOW_ISO = "2026-12-16T03:10:00Z"
OLD_ISO = "2026-12-01T00:00:00Z"


def starts(group, at=NOW_ISO):
    return {name: at for name in JUDGED["groups"][group]}


class Init(Base):
    """`--init` (the ship's step failure-init): `_started.json` when absent, and the judging start
    of every source of the group the switch record judges that has none, as now; nothing else
    changes (the watcher-in-production plan, interface 3)."""

    def started(self):
        return json.loads(self.r2().get("failures/_started.json"))

    def test_init_writes_started_json_with_the_judged_group_s_starts_when_absent(self):
        rc, lines = self.run_check("--init", "--bucket", "statbotics-private")
        self.assertEqual(rc, 0)
        self.assertEqual(self.started(), {"schema": 1, "started": NOW_ISO, "sources": starts("tick")})

    def test_init_adds_only_the_missing_starts_and_keeps_the_rest(self):
        self.r2().put("failures/_started.json", json.dumps(
            {"schema": 1, "started": OLD_ISO, "sources": {"tick": "2026-12-10T00:00:00Z"}}).encode())
        rc, lines = self.run_check("--init", "--bucket", "statbotics-private")
        self.assertEqual(rc, 0)
        self.assertEqual(self.started(), {"schema": 1, "started": OLD_ISO,
                                          "sources": dict(starts("tick", OLD_ISO), tick="2026-12-10T00:00:00Z")})
        self.assertIn("added", lines[-1])
        rc, lines = self.run_check("--init", "--bucket", "statbotics-private")
        self.assertIn("already", lines[-1])

    def test_a_missing_start_is_the_file_s_own_start_so_a_source_already_late_stays_late(self):
        """A source already going late before the ship (its last finish older than its window)
        must not have its clock restarted by the ship: its missing start is written as the
        file's own `started`, the moment the failure check began judging it, never as now."""
        self.r2().put("failures/_started.json", json.dumps({"schema": 1, "started": OLD_ISO}).encode())
        self.run_check("--init", "--bucket", "statbotics-private")
        self.assertEqual(self.started(), {"schema": 1, "started": OLD_ISO, "sources": starts("tick", OLD_ISO)})
        self.assertNotIn(NOW_ISO, self.started()["sources"].values())

    def test_init_follows_the_switch_record(self):
        self.r2().put("watcher/writer_state.json", json.dumps(fakes.writer_record("watcher", "settled")).encode())
        self.run_check("--init", "--bucket", "statbotics-private")
        self.assertEqual(self.started()["sources"], starts("watcher"))
        # Under a switch in progress the judged source is writer-switch, which needs no start.
        self.r2().put("failures/_started.json", json.dumps({"schema": 1, "started": OLD_ISO}).encode())
        self.r2().put("watcher/writer_state.json", json.dumps(fakes.writer_record("switching", "drained")).encode())
        self.run_check("--init", "--bucket", "statbotics-private")
        self.assertEqual(self.started(), {"schema": 1, "started": OLD_ISO})

    def test_an_unreadable_switch_record_fails_init_and_writes_nothing(self):
        self.r2().put("watcher/writer_state.json", b'{"schema": 1,')
        with self.assertRaises(Exception):
            self.run_check("--init", "--bucket", "statbotics-private")
        self.assertIsNone(self.r2().get("failures/_started.json"))


class JudgedSince(Base):
    """`--judged-since GROUP` (writer_switch.py, just before the record moves to `tick` or
    `watcher`): every source of the group judged from now, the other entries kept."""

    def started(self):
        return json.loads(self.r2().get("failures/_started.json"))

    def test_the_groups_are_the_contract_s(self):
        self.assertEqual({g: list(s) for g, s in fc.GROUPS.items()}, JUDGED["groups"])
        self.assertEqual(fc.BY_WRITER, JUDGED["by_writer"])

    def test_it_writes_every_source_of_the_group_as_now_over_older_starts(self):
        self.r2().put("failures/_started.json", json.dumps(
            {"schema": 1, "started": OLD_ISO, "sources": dict(starts("tick", OLD_ISO), watcher=OLD_ISO)}).encode())
        rc, lines = self.run_check("--judged-since", "watcher", "--bucket", "statbotics-private")
        self.assertEqual(rc, 0)
        self.assertEqual(self.started(), {"schema": 1, "started": OLD_ISO,
                                          "sources": dict(starts("tick", OLD_ISO), **starts("watcher"))})
        self.assertEqual(lines[-1], f"failure-check: judging starts of watcher written ({len(starts('watcher'))} sources, "
                                    f"{NOW_ISO})")

    def test_with_no_started_file_it_writes_one(self):
        self.run_check("--judged-since", "tick", "--bucket", "statbotics-private")
        self.assertEqual(self.started(), {"schema": 1, "started": NOW_ISO, "sources": starts("tick")})

    def test_only_tick_or_watcher(self):
        rc, _ = self.run_check("--judged-since", "writer-switch", "--bucket", "statbotics-private")
        self.assertEqual(rc, 2)
        self.assertIsNone(self.r2().get("failures/_started.json"))

    def test_the_write_is_conditional_on_what_was_read(self):
        """Another writer between the read and the write: read again, and its change is kept."""
        self.r2().put("failures/_started.json", json.dumps({"schema": 1, "started": OLD_ISO}).encode())
        real = r2_api.R2Api.put_conditional
        raced = []

        def put_conditional(api, key, data, etag, content_type="application/json"):
            if not raced:
                raced.append(1)
                api.put(key, json.dumps({"schema": 1, "started": OLD_ISO, "sources": {"watcher": OLD_ISO}}).encode())
            return real(api, key, data, etag, content_type)

        r2_api.R2Api.put_conditional = put_conditional
        try:
            self.run_check("--judged-since", "tick", "--bucket", "statbotics-private")
        finally:
            r2_api.R2Api.put_conditional = real
        self.assertEqual(self.started()["sources"], dict(starts("tick"), watcher=OLD_ISO))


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

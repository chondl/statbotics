"""Tests of writer_switch.py: the writer switch's steps inside `make ship`, the put-back and the
way back (the watcher-in-production plan, unit 2; interfaces 1, 4, 5, 7, 8, 13 and 14).

The switch record lives in the deploy suite's R2 fake (test_fakes.CloudflareModel, which honours
If-Match and If-None-Match: * with a 412), read and written through the real r2_api and
writer_state. Everything the switch does outside the private bucket (the roll, the scheduler,
the Cloud Run jobs, the API Worker's holder, the production starter, the full cycle, the judging
starts) goes through an `ops` object; here `World` stands for all of it and records each call in
order. Time is the test's: writer_switch._now and _sleep are a clock the test moves, so the
drain's, the first cycle's and every step's bound pass by moving it, never by waiting.
"""
import gzip
import json
import os
import re
import shutil
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

import r2_api
import requests_list
import test_fakes as fakes
import writer_state
import writer_switch as ws

RELEASE = "0123456789abcdef0123456789abcdef01234567"
NEXT_RELEASE = "fedcba9876543210fedcba9876543210fedcba98"
BUCKET = "statbotics-private"
T0 = datetime(2026, 12, 31, 20, 0, 0, tzinfo=timezone.utc)
CLOSED_INDEX = {"trailing_year": None, "blobs": {"parquet/2026/matches.parquet": "v2/1", "team/254": "v2/2"}}
LISTED = ["PROD", "TBA_AUTH_KEY", "R2_BUCKET", "WATCHER_CYCLE_S"]
SWITCH_STEPS = ("refusing", "paused", "drained", "adopted", "holder", "starter", "first-cycle")


def iso(t):
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


class Clock:
    """The switch's clock: `now` moves only by `sleep` or by an operation that takes time;
    each move runs the world's scheduled changes that have come due."""

    def __init__(self, world):
        self.t = T0
        self.world = world

    def now(self):
        return self.t

    def sleep(self, s):
        self.advance(s)

    def advance(self, s):
        self.t += timedelta(seconds=s)
        self.world.due(self.t)


READS = ("starter-present", "starter-script-present")


class World:
    """What the switch acts on outside the private bucket: the server (its WATCHER_RUNS), the
    five scheduler jobs, the Cloud Run executions, the production API Worker's holder, the
    production starter and its watcher, Google's index. Each operation is recorded by name; an
    operation named in `fail` raises, one named in `slow` takes that many seconds."""

    def __init__(self, model):
        self.model = model
        self.curr_year = 2027
        self.clock = Clock(self)
        model.clock = self.clock.now  # objects' write times (Last-Modified) on the world's clock
        self.calls = []
        self.fail = set()
        self.slow = {}
        self.server_runs = "none"
        self.paused = False
        self.executions = []
        self.holder = "none"
        self.starter = "absent"
        self.instances_gone_after_s = 0
        self.watcher_ready_after_s = 40
        self.watcher_never_ready = False
        self.google_index = dict(CLOSED_INDEX)
        # Google's row store ledger (`state/row_store/main/owed.json`'s `owed`): owing nothing.
        self.google_owed = {}
        self.listed = list(LISTED)
        # The first cycle's line: the watcher's own row code, here another image's than the
        # adopted records'.
        self.figures = {"files_written": 7, "rows_written": 0, "row_code": "cccc44445555/bbbb3333"}
        self.refused_sends = []
        self.roll_takes_s = 0
        self._scheduled = []
        self._removed_at = None
        # The starter's watcher process. Deleting the starter does not stop it: it went on
        # cycling 10.5 and 15 minutes after its container application was deleted (SEEN in
        # the short measurement, Fri 2026-12-25), but its renewals went unanswered and it wrote
        # nothing: it starts no write with under half the lease (30 s) left after its last
        # answered renewal. A stand-down request makes a grant that cycles ask it to stop and
        # confirm in the calendar, which takes `stand_down_takes_s`.
        self.watcher_running = False
        self.linger_s = 15 * 60
        self.stand_down_takes_s = 40
        self.stand_down_confirms = True
        # The grant cycles (its alarm runs, its calendar is written every 30 s). A starter
        # deployed part way (its script without its secrets) has a grant that cannot run: no
        # alarm cycle, no calendar, no renewal (settingsOf throws for each).
        self.grant_runs = True
        self.deploy_cut = False
        self.app_only = False
        self.calendar = None
        self._calendar_at = None
        self._renewals_stopped = None
        self.while_watcher_runs = []
        self.while_watcher_can_write = []
        # The settle evidence (the review of pull request 214, H2): the grant names the watcher
        # as the holder, the watcher writes the index `index_written_after_s` after its first
        # cycle's line, and its record holds `watcher_failures`.
        self.holder_given = True
        self.index_written_after_s = 5
        self.watcher_failures = []
        # A day without play (the second review of pull request 214, H-B): the watcher started
        # for the resync stops by itself `watcher_exits_after_s` after its first cycle (None:
        # it stays), and the calendar then names no watcher and no holder; the first cycle's
        # line is readable at Sentry `figures_after_s` after it; the starter notes an unclean
        # end when `ends_unclean`.
        self.watcher_exits_after_s = None
        self.figures_after_s = 0
        self.ends_unclean = False
        self._first_cycle_at = None

    # -------------------------------------------------------------- plumbing
    def due(self, t):
        self._grant_cycles()
        for at, fn in [s for s in self._scheduled if s[0] <= t]:
            self._scheduled.remove((at, fn))
            fn()

    def _grant_live(self):
        return self.starter == "deployed" and self._removed_at is None and not self.app_only

    def _grant_cycles(self):
        """A grant that runs cycles every 30 s: it takes the request list (a stand-down stops its
        instances, the watcher finishing its writes and exiting, after `stand_down_takes_s`)
        and writes its calendar."""
        if not (self._grant_live() and self.grant_runs):
            return
        if self._calendar_at is not None and self.clock.t < self._calendar_at + timedelta(seconds=30):
            return
        self._calendar_at = self.clock.t
        raw = self.model.stored(BUCKET, requests_list.KEY)
        if raw and raw["requests"]:
            left = [r for r in raw["requests"] if r["kind"] != "stand-down"]
            if len(left) != len(raw["requests"]):
                self.model.seed(BUCKET, requests_list.KEY, {"schema": 1, "requests": left})
                if self.stand_down_confirms and not self.calendar.get("standing_down"):
                    self.later(self.stand_down_takes_s, self._stood_down)
                self.calendar["standing_down"] = True
        self.model.seed(BUCKET, ws.CALENDAR_KEY, dict(self.calendar, written_ms=int(self.clock.t.timestamp() * 1000)))

    def _stood_down(self):
        self.watcher_running = False
        self.calendar.update(watcher=None, holder=None, stood_down=True)

    def _linger_ends(self):
        self.watcher_running = False

    def watcher_can_write(self):
        """A watcher may start a write while it runs and its renewals are answered: while its
        grant is live and runs, or within half the lease after that stopped."""
        if not self.watcher_running:
            return False
        if self._grant_live() and self.grant_runs:
            return True
        stopped = self._removed_at if self._removed_at is not None else self._renewals_stopped
        return stopped is not None and self.clock.t < stopped + timedelta(seconds=30)

    def later(self, s, fn):
        self._scheduled.append((self.clock.t + timedelta(seconds=s), fn))

    def _op(self, name):
        self.calls.append(name)
        if name in ("return", "holder:none", "roll-tick", "full-cycle", "resume"):
            if self.watcher_running:
                self.while_watcher_runs.append(name)
            if self.watcher_can_write():
                self.while_watcher_can_write.append(name)
        if name in self.fail:
            raise ws.StepFailed(f"{name} failed (made to fail by the test)")
        if name in self.slow:
            self.clock.advance(self.slow[name])
        self._check_sends()

    def _check_sends(self):
        # A watcher that runs sends rows with its holder number: refused when the API Worker's
        # holder is `none` (checkHolder answers 400 to a body carrying a holder).
        if self.starter == "deployed" and self.holder == "none":
            self.refused_sends.append(list(self.calls))

    def names(self):
        return [c for c in self.calls]

    # -------------------------------------------------------------- the ship's own steps
    def deploy_api_worker(self, api):
        """make ship's deploy-api-worker: the holder the record names (`writer_switch.py --holder`)."""
        self.holder = ws.holder(api)
        self.calls.append(f"deploy-api-worker:{self.holder}")
        self._check_sends()

    def ship_roll(self, data_writer, api=None):
        """make ship's roll: WATCHER_RUNS as `writer_switch.py --roll-runs` prints it."""
        self.server_runs = ws.roll_runs(api, data_writer) if api is not None else writer_state.WATCHER_RUNS[data_writer]
        self.calls.append(f"roll:{self.server_runs}")
        self.clock.advance(self.roll_takes_s)

    # -------------------------------------------------------------- ops
    def google_manifest(self):
        self._op("google-manifest")
        return self.google_index

    def google_ledger(self):
        self._op("google-ledger")
        return dict(self.google_owed)

    def list_watcher(self):
        self._op("list-watcher")
        return list(self.listed)

    def roll_tick(self):
        self._op("roll-tick")
        self.server_runs = "none"

    def pause_jobs(self):
        self._op("pause")
        self.paused = True

    def resume_jobs(self):
        self._op("resume")
        self.paused = False

    def running_executions(self):
        self.calls.append("executions")
        return list(self.executions)

    def run_adoption(self, timeout_s):
        self._op("adopt")
        rec = self.model.stored(BUCKET, writer_state.KEY)
        assert (rec["writer"], rec["step"], rec["index_last_written_by"]) == ("switching", "drained", "tick"), rec
        self.model.seed(BUCKET, "state/row_store/main/teams.json",
                        {"schema": 1, "publish": 3, "rows": {}, "inputs": {"1": "d1:aaaa11112222:bbbb3333"}, "tables": 1})
        # The adoption copies production's index to the watcher's manifest object, the tick's
        # cycle time in it (backend seed_copy.adopt).
        self.model.seed(BUCKET, ws.WATCHER_MANIFEST_KEY, {"cycle": "2026-03-21T12:00:00+00:00", "blobs": {}})

    def run_return(self, timeout_s):
        self._op("return")
        rec = self.model.stored(BUCKET, writer_state.KEY)
        assert (rec["writer"], rec["step"]) == ("returning", "starter-removed"), rec

    def set_holder(self, value):
        self._op(f"holder:{value}")
        self.holder = value
        self._check_sends()

    def deploy_starter(self):
        if self.deploy_cut:
            # `wrangler deploy` uploaded the script; a `secret put` failed: the script exists,
            # its grant cannot read its settings, so it never cycles and starts nothing.
            self.calls.append("starter-deploy")
            self.starter = "deployed"
            self.grant_runs = False
            raise ws.StepFailed("starter-deploy failed part way (made to fail by the test)")
        self._op("starter-deploy")
        self.starter = "deployed"
        self.watcher_running = True
        self._renewals_stopped = None
        self.calendar = {"watcher": None, "handing_over_from": None, "holder": None, "stood_down": False}
        self._calendar_at = None
        self._grant_cycles()
        if not self.watcher_never_ready:
            self.later(self.watcher_ready_after_s, self._first_cycle)

    def _first_cycle(self):
        at = iso(self.clock.t)
        self.calendar["watcher"] = {"instance": "watcher-0123456789ab-1", "release": RELEASE, "ready": True}
        # The grant's calendar names the holder of the right (grant.ts `calendar`, `holder`).
        if self.holder_given:
            self.calendar["holder"] = {"holder": 7, "instance": "watcher-0123456789ab-1", "until_ms": 0}
        self._calendar_at = None
        self._grant_cycles()
        self.model.seed(BUCKET, "failures/watcher.json", {"source": "watcher", "last_started": at, "last_finished": at,
                                                         "failures": [dict(f, first=at, last=at) for f in self.watcher_failures],
                                                         "notes": []})
        # The cycle's line comes before its writes; the index write lands after
        # `index_written_after_s` (None: never, the right lost first).
        if self.index_written_after_s is not None:
            self.later(self.index_written_after_s, self._index_written)
        self._first_cycle_at = self.clock.t
        if self.watcher_exits_after_s is not None:
            self.later(self.watcher_exits_after_s, self._watcher_exits)

    def _watcher_exits(self):
        self.watcher_running = False
        self.calendar.update(watcher=None, holder=None)
        self._calendar_at = None
        self._grant_cycles()
        if self.ends_unclean:
            at = iso(self.clock.t)
            self.model.seed(BUCKET, "failures/starter.json", {"schema": 1, "source": "starter", "failures": [], "notes": [
                {"kind": "instance-ended", "subject": "watcher", "first": at, "last": at, "count": 1, "detail": "x"}]})

    def _index_written(self):
        # `cycle` is a calendar reading (files.py, `clock.now()`): in the rehearsal the plan's
        # clock, months from the wall clock the switch's bounds read (seen in the switch
        # rehearsal's run 2, Sat 2026-12-26: "2026-03-21T12:10:21+00:00" against a switch
        # begun at 2026-12-27T03:51Z). Over equal data at an equal `cycle` the bytes are the
        # adoption's (run 10, Sun 2026-12-27, its clock held): the evidence of a write is the
        # object's write time.
        self.model.seed(BUCKET, ws.WATCHER_MANIFEST_KEY, {"cycle": "2026-03-21T12:00:00+00:00", "blobs": {}})

    def grant_stops_answering(self):
        """The grant's settings become unreadable: no cycle, no calendar, no renewal from now."""
        self.grant_runs = False
        self._renewals_stopped = self.clock.t

    def remove_starter(self):
        self._op("starter-remove")
        if self._removed_at is None:  # deleting what is already deleted changes nothing
            self._removed_at = self.clock.t
        self.app_only = False
        if self.watcher_running:
            self.later(self.linger_s, self._linger_ends)

    def starter_present(self):
        self.calls.append("starter-present")
        if self._removed_at is None:
            return self.starter == "deployed"
        gone = self.clock.t >= self._removed_at + timedelta(seconds=self.instances_gone_after_s)
        if gone:
            self.starter = "absent"
        return not gone

    def starter_script_present(self):
        """Whether the starter's script, and so a grant, exists (a container application left
        alone has none)."""
        self.calls.append("starter-script-present")
        return self.starter == "deployed" and self._removed_at is None and not self.app_only

    def full_cycle(self, timeout_s):
        self._op("full-cycle")

    def judged_since(self, group):
        self._op(f"judged-since:{group}")

    def cycle_figures(self, release, since):
        self.calls.append("figures")
        if self._first_cycle_at is None or self.clock.t < self._first_cycle_at + timedelta(seconds=self.figures_after_s):
            return None
        return dict(self.figures)


class SwitchCase(unittest.TestCase):
    def setUp(self):
        self.model = fakes.CloudflareModel(buckets=[BUCKET])
        self.api = r2_api.R2Api(BUCKET, "planted-token", "ACCOUNT", opener=fakes.opener(self.model))
        self.world = World(self.model)
        self.lines = []
        patches = [mock.patch.object(ws, "_now", self.world.clock.now),
                   mock.patch.object(ws, "_sleep", self.world.clock.sleep)]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def switch(self, release=RELEASE):
        return ws.Switch(self.api, self.world, release, say=self.lines.append)

    def record(self):
        return self.model.stored(BUCKET, writer_state.KEY)

    def plant(self, writer="tick", step="settled", **fields):
        self.model.seed(BUCKET, writer_state.KEY, fakes.writer_record(writer, step, **fields))

    def ship(self, data_writer, release=RELEASE):
        """One `make ship`'s part of it: deploy-api-worker, writer-switch-prepare, roll,
        writer-switch. Answers the exception the first failing step raised, or None."""
        self.world.deploy_api_worker(self.api)
        try:
            self.switch(release).prepare(data_writer)
        except (ws.Refused, ws.StepFailed) as e:
            return e
        self.world.ship_roll(data_writer, self.api)
        try:
            self.switch(release).switch(data_writer)
        except (ws.PutBack, ws.StepFailed) as e:
            return e
        return None

    def assert_tick_writes(self):
        """The end state of a put-back or a way back: the refusal off, the holder none, no
        starter, the jobs resumed, the record a settled tick."""
        rec = self.record()
        self.assertEqual((rec["writer"], rec["step"], rec["holder"], rec["starter"], rec["index_last_written_by"]),
                         ("tick", "settled", "none", "absent", "tick"))
        self.assertEqual((self.world.server_runs, self.world.holder, self.world.starter, self.world.paused),
                         ("none", "none", "absent", False))
        self.assertEqual(self.world.refused_sends, [])

    def record_lines(self):
        return [line for line in self.lines if line.startswith("writer-switch: record ")]


class Preconditions(SwitchCase):
    def test_a_ship_under_tick_writes_the_record_tick_if_absent_and_nothing_else(self):
        self.assertIsNone(self.ship("tick"))
        rec = self.record()
        self.assertEqual((rec["writer"], rec["step"], rec["release"], rec["bound_at"]), ("tick", "settled", RELEASE, None))
        self.assertEqual(self.world.calls, ["deploy-api-worker:none", "roll:none"])
        # A second ship under tick finds it and writes nothing.
        before = len(self.model.requests)
        self.assertIsNone(self.ship("tick", release=NEXT_RELEASE))
        self.assertEqual(self.record()["release"], RELEASE)
        self.assertFalse([r for r in self.model.requests[before:] if r[0] == "PUT"])

    # The owner's decision of Fri 2026-12-25: the switch waits neither for 2026's window close
    # nor for season-file ship 3. Before the close the index names the trailing season and its
    # entries (the grant queues the close at Dec 28 00:00 PT); while the release lists
    # SEASON_WIDE_FIELDS production gives it no value, so the watcher writes the old fields
    # embedded, as the tick does. The switch completes either way, and the ship log says what
    # it starts from.
    def assert_switches_from(self, index, listed, line):
        self.world.google_index = index
        self.world.listed = listed
        self.assertIsNone(self.ship("watcher"))
        self.assertEqual((self.record()["writer"], self.record()["step"]), ("watcher", "settled"))
        self.assertIn(line, self.lines)
        self.assertFalse([x for x in self.lines if x.startswith("writer-switch: refused: ")])

    def test_switches_before_window_close_and_before_season_file_ship_3(self):
        self.assert_switches_from(
            {"trailing_year": 2026, "blobs": {"event/2026mnbt2": "v2/9", "parquet/2026/x.parquet": "v"}},
            LISTED + ["SEASON_WIDE_FIELDS"], "writer-switch: starting trailing_year=2026 season_wide_fields=embedded")

    def test_switches_after_window_close_before_season_file_ship_3(self):
        self.assert_switches_from(CLOSED_INDEX, LISTED + ["SEASON_WIDE_FIELDS"],
                                  "writer-switch: starting trailing_year=none season_wide_fields=embedded")

    def test_switches_after_season_file_ship_3(self):
        self.assert_switches_from(CLOSED_INDEX, LISTED,
                                  "writer-switch: starting trailing_year=none season_wide_fields=left_out")

    def test_refuses_unless_tick_wrote_last(self):
        # A settled tick whose index a watcher wrote last cannot be a contract record; a record
        # that does not parse, or one a writer of another shape left, is refused before anything.
        self.model.buckets[BUCKET][writer_state.KEY] = (b'{"schema": 1, "writer": "tick"}', "application/json")
        with self.assertRaises(writer_state.BadRecord):
            ws.holder(self.api)  # deploy-api-worker stops the ship first
        with self.assertRaises(writer_state.BadRecord):
            self.switch().prepare("watcher")
        self.assertEqual(self.world.calls, [])
        self.assertFalse([r for r in self.model.requests if r[0] == "PUT"])
        # The precondition itself, read from a record that parses.
        rec = fakes.writer_record("tick", "settled")
        rec["index_last_written_by"] = "watcher"
        with self.assertRaises(ws.Refused) as e:
            ws.preconditions(rec)
        self.assertIn("index last written by watcher", str(e.exception))
        self.assertIsNone(ws.preconditions(fakes.writer_record()))

    def test_a_refused_precondition_prints_its_line_and_changes_nothing(self):
        # A record the contract accepts never fails the precondition (writer_state refuses a
        # settled tick last written by a watcher first: test_ship_target's "a record saying a
        # watcher wrote the index last"); the step's own refusal still prints the contract's
        # line, writes no record version and rolls nothing.
        self.plant("tick", "settled")
        before = len(self.model.requests)
        with mock.patch.object(ws, "preconditions", side_effect=ws.Refused("the switch record has the index last"
                                                                            " written by watcher")):
            e = self.ship("watcher")
        self.assertIsInstance(e, ws.Refused)
        with open(ws.CONTRACT) as f:
            pattern = [x["pattern"] for x in json.load(f)["ship_log_lines"]["lines"]
                       if x["format"].startswith("writer-switch: refused")][0]
        refused = [line for line in self.lines if line.startswith("writer-switch: refused: ")]
        self.assertEqual(refused, ["writer-switch: refused: the switch record has the index last written by watcher"])
        self.assertRegex(refused[0], pattern)
        self.assertNotIn("roll:starter", self.world.calls)
        self.assertFalse([r for r in self.model.requests[before:] if r[0] == "PUT"])
        self.assertEqual((self.record()["writer"], self.record()["step"]), ("tick", "settled"))

    def test_refuses_while_google_s_ledger_owes_rows(self):
        """The review of pull request 207 (M2): the adoption copies Google's row store ledger,
        and no watcher pays a past season's debt, so the switch begins only from a ledger owing
        nothing: refused with its line, nothing changed; an empty ledger (or none) switches."""
        self.plant("tick", "settled")
        self.world.google_owed = {"2019": {"since": 1, "rows": 7, "changed": 0, "changed_since": None},
                                  "2027": {"since": 2, "rows": 3, "changed": 3, "changed_since": 2}}
        before = len(self.model.requests)
        e = self.ship("watcher")
        self.assertIsInstance(e, ws.Refused)
        self.assertIn("writer-switch: refused: Google's row store ledger owes 10 rows (2019: 7, 2027: 3); the"
                      " daily sweep and the seasons' publishes pay them, and the switch waits for a ledger owing"
                      " nothing", self.lines)
        self.assertNotIn("roll:starter", self.world.calls)
        self.assertFalse([r for r in self.model.requests[before:] if r[0] == "PUT"])
        self.assertEqual((self.record()["writer"], self.record()["step"]), ("tick", "settled"))
        self.world.google_owed = {}
        self.assertIsNone(self.ship("watcher"))
        self.assertEqual((self.record()["writer"], self.record()["step"]), ("watcher", "settled"))

    def test_starting_line_names_what_the_switch_starts_from(self):
        # The index's own trailing season (M1: never CURR_YEAR - 1) and the release's mode.
        self.assertEqual(ws.starting({"trailing_year": 2026, "blobs": {}}, LISTED + ["SEASON_WIDE_FIELDS"]),
                         "writer-switch: starting trailing_year=2026 season_wide_fields=embedded")
        self.assertEqual(ws.starting(CLOSED_INDEX, LISTED),
                         "writer-switch: starting trailing_year=none season_wide_fields=left_out")


class TickToWatcher(SwitchCase):
    def test_tick_to_watcher_order(self):
        self.assertIsNone(self.ship("watcher"))
        calls = [c for c in self.world.calls if c not in ("executions", "starter-present", "figures")]
        self.assertEqual(calls, [
            "deploy-api-worker:none", "google-ledger", "google-manifest", "list-watcher", "roll:starter", "pause", "adopt",
            "holder:required", "starter-deploy", "judged-since:watcher"])
        steps = [line.split()[3] for line in self.record_lines()]
        self.assertEqual(steps, ["settled", "prepared", *SWITCH_STEPS, "settled"])
        rec = self.record()
        self.assertEqual((rec["writer"], rec["holder"], rec["starter"], rec["index_last_written_by"]),
                         ("watcher", "required", "deployed", "watcher"))
        # The resync request on the list, made before the starter is deployed.
        listed = self.model.stored(BUCKET, requests_list.KEY)["requests"]
        self.assertEqual([(r["kind"], r["year"], r["by"]) for r in listed], [("resync", None, "writer-switch")])
        # Each line of the ship log as the contract gives it.
        with open(ws.CONTRACT) as f:
            patterns = [x["pattern"] for x in json.load(f)["ship_log_lines"]["lines"]]
        for line in self.lines:
            self.assertTrue(any(__import__("re").fullmatch(p, line) for p in patterns), line)
        first = [line for line in self.lines if line.startswith("writer-switch: first cycle ")]
        self.assertEqual(first, ["writer-switch: first cycle files_written=7 rows_written=0 "
                                 "row_code=cccc44445555/bbbb3333 adopted=aaaa11112222/bbbb3333"])
        # Settled only on the evidence of a write under the right (the review of pull request
        # 214, H2), which the log names.
        evidence = [line for line in self.lines if line.startswith("writer-switch: settle evidence: ")]
        self.assertEqual(len(evidence), 1, self.lines)
        self.assertIn("holder=watcher-0123456789ab-1 index_written=", evidence[0])

    def test_on_a_day_without_play_a_watcher_that_stops_by_itself_after_its_write_still_settles(self):
        """The second review of pull request 214, H-B: the watcher started for the resync exits
        clean 45 s after its first cycle (the calendar then names no watcher and no holder) and
        the first cycle's line is readable at Sentry only after 75 s: what the calendar showed
        once is remembered, and the switch settles."""
        self.world.watcher_exits_after_s = 45
        self.world.figures_after_s = 75
        self.assertIsNone(self.ship("watcher"))
        self.assertEqual((self.record()["writer"], self.record()["step"]), ("watcher", "settled"))
        self.assertIsNone(self.model.stored(BUCKET, ws.CALENDAR_KEY)["watcher"])

    def test_a_watcher_that_ends_uncleanly_before_its_index_write_puts_the_tick_back(self):
        self.world.watcher_exits_after_s = 45
        self.world.figures_after_s = 75
        self.world.index_written_after_s = None  # ended before any index write
        self.world.ends_unclean = True
        e = self.ship("watcher")
        self.assertIsInstance(e, ws.PutBack)
        self.assertIn("ended uncleanly", str(e) + " ".join(self.lines))

    def test_an_end_noted_after_the_holder_and_the_index_write_does_not_put_the_tick_back(self):
        """The third review of pull request 214, M-A: the starter can record a clean exit as
        unclean (`instance.ts` "found stopped"); a watcher already named holder that wrote the
        index has given the evidence, and the grant's queued resync covers its end."""
        self.world.watcher_exits_after_s = 45
        self.world.figures_after_s = 75
        self.world.ends_unclean = True
        self.assertIsNone(self.ship("watcher"))
        self.assertEqual((self.record()["writer"], self.record()["step"]), ("watcher", "settled"))
        noted = [l for l in self.lines if l.startswith("writer-switch: the starter noted the watcher ended at ")]
        self.assertEqual(len(noted), 1, self.lines)

    def test_a_calendar_older_than_the_switch_is_not_taken(self):
        """The third review, L-A: a calendar written before the switch began (an earlier attempt's
        grant, whose watcher bore the same name) sets no remembered evidence."""
        since = ws._now()
        s = ws.Switch(self.api, self.world, RELEASE, say=self.lines.append)
        self.model.seed(BUCKET, ws.CALENDAR_KEY, {
            "watcher": {"instance": "watcher-0123456789ab-1", "release": RELEASE, "ready": True},
            "holder": {"holder": 1, "instance": "watcher-0123456789ab-1", "until_ms": 0},
            "written_ms": int(since.timestamp() * 1000) - 60_000})
        self.model.seed(BUCKET, "failures/watcher.json", {"last_finished": iso(since + timedelta(seconds=5)),
                                                         "failures": [], "notes": []})
        self.assertFalse(s._first_cycle_seen(since))
        self.assertIsNone(s.seen_holder)

    def test_a_watcher_settled_ship_under_watcher_changes_nothing(self):
        self.assertIsNone(self.ship("watcher"))
        self.world.calls.clear()
        before = len(self.model.requests)
        self.assertIsNone(self.ship("watcher", release=NEXT_RELEASE))
        self.assertEqual(self.world.calls, ["deploy-api-worker:required", "roll:starter"])
        self.assertFalse([r for r in self.model.requests[before:] if r[0] == "PUT"])

    def test_drain_passes_after_failed_run(self):
        # A tick that failed 20 minutes ago left its record open for good (last_finished is set
        # only on a normal end): the drain waits until its start plus the source's open window
        # (3,600 s), then the switch completes.
        started = T0 - timedelta(minutes=20)
        self.model.seed(BUCKET, "failures/tick.json", {"source": "tick", "last_started": iso(started),
                                                      "last_finished": iso(started - timedelta(minutes=5)),
                                                      "failures": [], "notes": []})
        self.assertIsNone(self.ship("watcher"))
        drains = [line for line in self.lines if line.startswith("writer-switch: drain ")]
        self.assertEqual(drains[0], "writer-switch: drain open=tick executions=0")
        self.assertEqual(drains[-1], "writer-switch: drain open=none executions=0")
        self.assertGreaterEqual(self.world.clock.t, started + timedelta(seconds=3600))
        self.assertEqual(self.record()["writer"], "watcher")

    def test_the_drain_waits_for_running_executions_but_the_adoption_s(self):
        self.world.executions = ["statbotics-reprocess-2025"]
        self.world.later(100, lambda: self.world.executions.clear())
        self.assertIsNone(self.ship("watcher"))
        self.assertIn("writer-switch: drain open=none executions=1", self.lines)
        self.assertEqual(self.lines.count("writer-switch: drain open=none executions=0"), 1)


class PutBack(SwitchCase):
    """Any failed step, and every bound passing, puts the tick back in the same step."""

    def run_case(self, configure):
        configure(self.world)
        e = self.ship("watcher")
        self.assertIsInstance(e, ws.PutBack)
        self.assert_tick_writes()
        self.assertIn("judged-since:tick", self.world.calls)
        return e

    def test_every_failed_step_puts_the_tick_back(self):
        # (what goes wrong, the step the record names when it does, whether the starter is
        # removed, whether a watcher may have written: the return job and the full cycle)
        failures = [
            ("the roll past its bound",
             lambda w: setattr(w, "roll_takes_s", writer_state.BOUNDS["WRITER_SWITCH_ROLL_S"] + 1), "refusing", False, False),
            ("pause fails", lambda w: w.fail.add("pause"), "refusing", False, False),
            ("drain's bound passes", lambda w: w.executions.append("statbotics-row-store-fill"), "paused", False, False),
            ("adoption fails", lambda w: w.fail.add("adopt"), "drained", False, False),
            ("holder fails", lambda w: w.fail.add("holder:required"), "adopted", False, False),
            # A deploy that failed part way may have left a starter, whose watcher may have
            # written: it is removed, though the record (set only by a completed step) says none
            # was deployed, and the return job and the full cycle run (the step holder recorded
            # the index as the watcher's).
            ("starter deploy fails", lambda w: w.fail.add("starter-deploy"), "holder", True, True),
            ("first cycle's bound passes", lambda w: setattr(w, "watcher_never_ready", True), "starter", True, True),
            ("judging starts fail", lambda w: w.fail.add("judged-since:watcher"), "first-cycle", True, True),
            # The review of pull request 214, H2: the first cycle's line alone does not settle.
            # Saturday's watcher lost its right after its line, before its index write.
            ("the watcher lost its right after its first line",
             lambda w: w.watcher_failures.append(
                 {"kind": "watcher-lease-lost", "subject": "watcher/index", "first": None, "last": None, "count": 1}),
             "starter", True, True),
            ("the watcher never writes the index", lambda w: setattr(w, "index_written_after_s", None),
             "starter", True, True),
            ("the grant never names the watcher as holder", lambda w: setattr(w, "holder_given", False),
             "starter", True, True),
        ]
        # Each operation runs under the bound of the step it completes (the record's bound_at);
        # one that completes past it is recorded first, so the put-back undoes what it did (a
        # holder made required, a starter deployed).
        bounds = (("pause", "paused", "WRITER_SWITCH_STEP_S"), ("adopt", "adopted", "WRITER_SWITCH_ADOPT_S"),
                  ("holder:required", "holder", "WRITER_SWITCH_STEP_S"),
                  ("starter-deploy", "starter", "WRITER_SWITCH_STEP_S"))
        # From the step holder on, a starter is removed whatever the record names (the deploy,
        # the step after holder, may have begun in a process that died) and the watcher's writes
        # are returned.
        failures += [(f"{op} past its bound", (lambda op, s: lambda w: w.slow.__setitem__(op, s))(
            op, writer_state.BOUNDS[bound] + 1), step, step in ("holder", "starter"), step in ("holder", "starter"))
            for op, step, bound in bounds]
        for name, configure, step, removed, written in failures:
            with self.subTest(name):
                self.setUp()
                self.run_case(configure)
                put = [line for line in self.lines if line.startswith("writer-switch: put back from switching ")]
                self.assertEqual(len(put), 1, self.lines)
                self.assertTrue(put[0].startswith(f"writer-switch: put back from switching {step}: "), put[0])
                if name == "the watcher lost its right after its first line":
                    # Put back at once on the record's evidence, not at the bound.
                    self.assertIn("lost its write right (watcher/index", put[0])
                self.assertEqual("starter-remove" in self.world.calls, removed, self.world.calls)
                # The return job and the full cycle only when a watcher may have written.
                self.assertEqual("return" in self.world.calls, written, self.world.calls)
                self.assertEqual("full-cycle" in self.world.calls, written, self.world.calls)

    def test_a_failure_in_the_roll_leaves_prepared_and_the_next_ship_puts_back_first(self):
        # The ship's own roll fails: writer-switch never runs, the record stays at prepared, the
        # tick keeps writing (the old revision serves).
        self.world.deploy_api_worker(self.api)
        self.switch().prepare("watcher")
        self.assertEqual(self.record()["step"], "prepared")
        self.world.clock.advance(3600)
        self.assertTrue(writer_state.late(writer_state.parse(json.dumps(self.record())), self.world.clock.t))
        self.assertIsNone(self.ship("watcher"))
        self.assertEqual(self.record()["writer"], "watcher")
        steps = [line.split()[2:4] for line in self.record_lines()]
        self.assertIn(["returning", "begun"], steps)
        self.assertLess(steps.index(["tick", "settled"]), steps.index(["switching", "refusing"]))

    def test_next_ship_converges_after_put_back(self):
        self.world.fail.add("adopt")
        self.assertIsInstance(self.ship("watcher"), ws.PutBack)
        self.assert_tick_writes()
        self.world.fail.clear()
        self.world.calls.clear()
        self.assertIsNone(self.ship("watcher"))
        rec = self.record()
        self.assertEqual((rec["writer"], rec["step"]), ("watcher", "settled"))
        self.assertIn("adopt", self.world.calls)

    def test_record_left_switching_is_put_back_first(self):
        # A ship whose process died after the starter step: the record says a watcher may have
        # written and the starter is deployed. The next ship removes it, runs the return job,
        # sets the holder none, rolls the refusal off, runs the full cycle, resumes the jobs,
        # then starts the switch again from the beginning.
        self.plant("switching", "starter", holder="required", starter="deployed", index_last_written_by="watcher")
        self.world.starter, self.world.holder, self.world.paused, self.world.server_runs = \
            "deployed", "required", True, "starter"
        self.world.deploy_api_worker(self.api)
        self.assertEqual(self.world.holder, "required")
        self.switch().prepare("tick")
        self.assert_tick_writes()
        calls = [c for c in self.world.calls if c not in READS]
        self.assertEqual(calls, ["deploy-api-worker:required", "starter-remove", "return", "holder:none", "roll-tick",
                                 "full-cycle", "resume", "judged-since:tick"])

    def test_record_left_at_holder_removes_a_starter_it_does_not_name(self):
        # A ship whose process died during the starter's deploy (after `wrangler deploy` and its
        # secrets, before the step starter was recorded): the record is still at the step holder
        # and names no starter, yet a starter may have run a watcher that wrote production. The
        # step holder already records the index as the watcher's (a watcher may write from the
        # moment the deploy begins), so the next ship's put-back removes the starter before the
        # record moves, runs the return job (which copies nothing when nothing was written) and
        # the full cycle.
        record = writer_state.advance(dict(writer_state.ABSENT, writer="switching", step="adopted",
                                           bound_at="2026-12-26T18:10:00Z"), "holder", self.world.clock.now(),
                                      RELEASE, writer_state.BOUNDS)
        self.assertEqual((record["holder"], record["starter"], record["index_last_written_by"]),
                         ("required", "absent", "watcher"))
        self.plant("switching", "holder", holder="required", starter="absent", index_last_written_by="watcher")
        self.world.starter, self.world.holder, self.world.paused, self.world.server_runs = \
            "deployed", "required", True, "starter"
        self.world.deploy_api_worker(self.api)
        self.switch().prepare("tick")
        self.assert_tick_writes()
        calls = [c for c in self.world.calls if c not in READS]
        self.assertEqual(calls, ["deploy-api-worker:required", "starter-remove", "return", "holder:none", "roll-tick",
                                 "full-cycle", "resume", "judged-since:tick"])
        steps = [line.split()[2:4] for line in self.record_lines()]
        self.assertEqual(steps[0], ["returning", "begun"])

    def test_record_left_returning_is_finished_first(self):
        # A way back that died after the return job: the rest of it, then the declared state.
        self.plant("returning", "returned", holder="required", starter="absent", index_last_written_by="watcher")
        self.world.holder, self.world.paused, self.world.server_runs = "required", True, "starter"
        self.assertIsNone(self.ship("watcher"))
        steps = [line.split()[2:4] for line in self.record_lines()]
        self.assertEqual(steps[:5], [["returning", "holder-none"], ["returning", "rolled"], ["returning", "full-cycle"],
                                     ["returning", "resumed"], ["tick", "settled"]])
        self.assertEqual(self.record()["writer"], "watcher")
        self.assertEqual(self.world.calls.count("return"), 0)

    def test_a_put_back_step_that_fails_leaves_returning_and_the_next_ship_finishes_it(self):
        self.world.fail |= {"adopt", "resume"}
        e = self.ship("watcher")
        self.assertIsInstance(e, ws.StepFailed)
        rec = self.record()
        self.assertEqual((rec["writer"], rec["step"]), ("returning", "rolled"))
        self.assertTrue(any(line.startswith("writer-switch: put back from switching drained") for line in self.lines))
        self.world.fail.clear()
        self.assertIsNone(self.ship("tick"))
        self.assert_tick_writes()


class Holder(SwitchCase):
    def test_holder_follows_switch_record(self):
        cases = [(("tick", "settled", {}), "none"), (("watcher", "settled", {}), "required"),
                 (("switching", "drained", {}), "none"), (("switching", "adopted", {}), "none"),
                 (("switching", "holder", {"holder": "required"}), "required"),
                 (("switching", "first-cycle", {"holder": "required", "starter": "deployed",
                                                "index_last_written_by": "watcher"}), "required"),
                 (("returning", "begun", {"holder": "required", "starter": "deployed",
                                          "index_last_written_by": "watcher"}), "required"),
                 (("returning", "returned", {"holder": "required", "index_last_written_by": "watcher"}), "required"),
                 (("returning", "holder-none", {"index_last_written_by": "watcher"}), "none"),
                 (("returning", "begun", {}), "none")]
        for (writer, step, fields), want in cases:
            with self.subTest(f"{writer} {step}"):
                self.plant(writer, step, **fields)
                self.assertEqual(ws.holder(self.api), want)
        self.model.buckets[BUCKET].clear()
        self.assertEqual(ws.holder(self.api), "none")

    def test_way_back_never_refuses_the_watchers_sends(self):
        self.assertIsNone(self.ship("watcher"))
        self.world.instances_gone_after_s = 45
        self.world.calls.clear()
        self.assertIsNone(self.ship("tick"))
        self.assert_tick_writes()
        self.assertEqual(self.world.refused_sends, [])
        # The holder stayed required until the starter was gone.
        calls = self.world.calls
        self.assertLess(calls.index("starter-remove"), calls.index("holder:none"))
        gone = max(i for i, c in enumerate(calls) if c == "starter-present")
        self.assertLess(gone, calls.index("holder:none"))

    def test_put_back_before_holder_keeps_none(self):
        self.world.fail.add("adopt")
        self.assertIsInstance(self.ship("watcher"), ws.PutBack)
        self.assertNotIn("holder:required", self.world.calls)
        self.assertNotIn("holder:none", self.world.calls)
        steps = [line.split()[3] for line in self.record_lines()]
        self.assertNotIn("holder-none", steps)
        # A ship that died in such a put-back deploys none.
        self.plant("returning", "begun")
        self.assertEqual(ws.holder(self.api), "none")


class WayBack(SwitchCase):
    def test_way_back_order(self):
        self.assertIsNone(self.ship("watcher"))
        self.world.calls.clear()
        self.lines.clear()
        self.assertIsNone(self.ship("tick"))
        calls = [c for c in self.world.calls if c not in READS]
        # The ship's own roll keeps the refusal on while the record names a watcher
        # (`roll_runs`); the refusal goes off at the step `rolled`, its own roll, only after the
        # starter is removed and its writes returned, so no writing route of the server writes
        # while a watcher may.
        self.assertEqual(calls, ["deploy-api-worker:required", "roll:starter", "starter-remove", "return", "holder:none",
                                 "roll-tick", "full-cycle", "resume", "judged-since:tick"])
        steps = [line.split()[2:4] for line in self.record_lines()]
        self.assertEqual(steps, [["returning", "begun"], ["returning", "starter-removed"], ["returning", "returned"],
                                 ["returning", "holder-none"], ["returning", "rolled"], ["returning", "full-cycle"],
                                 ["returning", "resumed"], ["tick", "settled"]])
        self.assert_tick_writes()
        self.assertFalse([line for line in self.lines if "put back" in line])

    def test_no_tick_runs_before_the_full_cycle_has_published(self):
        """The scheduler jobs resume only after the full cycle: a tick before it would publish
        the index from Google's state at the switch, so pages would read every live season as
        then until the full cycle ended."""
        self.assertIsNone(self.ship("watcher"))
        self.world.calls.clear()
        self.assertIsNone(self.ship("tick"))
        self.assertLess(self.world.calls.index("full-cycle"), self.world.calls.index("resume"))

    def test_a_watcher_that_outlives_its_removal_never_writes_beside_the_tick(self):
        """Deleting the starter does not stop its watcher (it cycled 15 minutes after, SEEN): the
        way back asks the grant to stand down first, and removes the starter only once the
        calendar, written after the request, says no instance runs and no right is held. Nothing
        of the tick's return (the return job, the holder `none`, the roll, the full cycle, the
        jobs) runs while the watcher does, and the watcher had stopped before the removal."""
        self.assertIsNone(self.ship("watcher"))
        self.world.calls.clear()
        self.assertIsNone(self.ship("tick"))
        self.assertEqual(self.world.while_watcher_runs, [])
        self.assertFalse(self.world.watcher_running)
        self.assert_tick_writes()

    def test_a_put_back_waits_for_the_watcher_to_stop_too(self):
        """A switch whose first cycle never came (the watcher runs, its line never read) puts the
        tick back the same way: stood down, then removed, then the return."""
        self.world.figures = None
        self.world.cycle_figures = lambda release, since: None
        e = self.ship("watcher")
        self.assertIsInstance(e, ws.PutBack)
        self.assertEqual(self.world.while_watcher_runs, [])
        self.assert_tick_writes()
        # The confirmed stand-down says so: the put-back of Sat 2026-12-26 confirmed it
        # (the calendar's `stood_down` at 17:53:01 PT) and printed nothing, so its ship log
        # read as a starter deleted with no handshake.
        said = [line for line in self.lines if line.startswith("writer-switch: stood down")]
        self.assertEqual(len(said), 1, self.lines)
        self.assertRegex(said[0], r"^writer-switch: stood down: the grant's calendar said stood_down \d+ s after the request")

    def test_a_grant_that_cycles_and_never_confirms_is_removed_after_its_bound_and_the_tick_returns(self):
        """A grant that cycles but never says `stood_down` (a watcher that will not end): after
        the stand-down's own bound the starter is removed without the confirmation, and the
        return waits until the watcher's right has lapsed (its renewals cannot be answered once
        the grant is gone). The tick then writes; no part of the return runs while the watcher
        can write; and the ship fails, naming it, so the fault shows."""
        self.assertIsNone(self.ship("watcher"))
        self.world.stand_down_confirms = False
        started = self.world.clock.t
        e = self.ship("tick")
        self.assertIsInstance(e, ws.StepFailed)
        self.assertIn("did not stand down", str(e))
        self.assert_tick_writes()
        self.assertEqual(self.world.while_watcher_can_write, [])
        self.assertIn("starter-remove", self.world.calls)
        took = (self.world.clock.t - started).total_seconds()
        self.assertLess(took, writer_state.BOUNDS["WRITER_SWITCH_STARTER_GONE_S"] + 600)
        # The next ship is an ordinary settled tick.
        self.assertIsNone(self.ship("tick"))

    def test_a_put_back_from_a_starter_deployed_part_way_waits_on_no_grant(self):
        """`wrangler deploy` uploaded the script and a `secret put` failed: the grant cannot read
        its settings, so it never cycles, writes no calendar and answers no renewal. The put-back
        does not wait for a stand-down that cannot come: it removes the starter at once and the
        tick returns in the same ship."""
        self.world.deploy_cut = True
        started = self.world.clock.t
        e = self.ship("watcher")
        self.assertIsInstance(e, ws.PutBack)
        self.assert_tick_writes()
        self.assertEqual(self.world.while_watcher_can_write, [])
        self.assertLess((self.world.clock.t - started).total_seconds(), 300)
        self.assertNotIn("stand-down", [r["kind"] for r in (self.model.stored(BUCKET, requests_list.KEY) or
                                                          {"requests": []})["requests"]])

    def test_a_container_application_left_alone_is_removed_without_a_wait_for_a_grant(self):
        """Only the container application listed, no script: there is no grant to answer, so the
        removal does not wait for one; any watcher it ran can renew nothing, and the return waits
        until half its lease has passed since its renewals stopped."""
        self.assertIsNone(self.ship("watcher"))
        self.world.app_only = True
        self.world.grant_stops_answering()
        e = self.ship("tick")
        self.assertIsNone(e)
        self.assert_tick_writes()
        self.assertEqual(self.world.while_watcher_can_write, [])

    def test_a_way_back_left_past_its_bound_is_finished_by_the_next_ship(self):
        """The review's probe: a first way back fails at `returning begun` past its bound (the
        starter not gone in time); the next ship takes the step up again with a bound of its own,
        counted from now, and ends at a settled tick with no hand."""
        self.assertIsNone(self.ship("watcher"))
        self.world.instances_gone_after_s = writer_state.BOUNDS["WRITER_SWITCH_STARTER_GONE_S"] + 60
        e = self.ship("tick")
        self.assertIsInstance(e, ws.StepFailed)
        self.assertEqual(self.record()["step"], "begun")
        self.world.clock.advance(3600)  # the starter is gone by now; the old bound long past
        self.assertIsNone(self.ship("tick"))
        self.assert_tick_writes()
        self.assertTrue([line for line in self.lines if line.startswith("writer-switch: resumed returning begun")])

    def test_the_starter_s_instances_not_gone_in_their_bound_fail_the_way_back(self):
        self.assertIsNone(self.ship("watcher"))
        self.world.instances_gone_after_s = writer_state.BOUNDS["WRITER_SWITCH_STARTER_GONE_S"] + 60
        e = self.ship("tick")
        self.assertIsInstance(e, ws.StepFailed)
        rec = self.record()
        self.assertEqual((rec["writer"], rec["step"]), ("returning", "begun"))
        self.assertNotIn("holder:none", self.world.calls)


SEEN_EXECUTIONS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "testdata", "gcloud",
                               "cloud-run-executions.json")


def execution(job, suffix, running):
    """A Cloud Run execution as `gcloud run jobs executions list --format=json` answers it (SEEN Fri
    2026-12-25, testdata/gcloud/cloud-run-executions.json): its name the job's, a dash and five
    characters, its job in the label `run.googleapis.com/job`, `status.completionTime` once done."""
    return {"metadata": {"name": f"{job}-{suffix}", "labels": {"run.googleapis.com/job": job}},
            "status": {} if running else {"completionTime": "2026-12-25T00:00:00Z"}}


class RollRuns(unittest.TestCase):
    def test_the_ship_s_roll_refuses_while_the_record_names_a_watcher(self):
        model = fakes.CloudflareModel(buckets=[BUCKET])
        api = r2_api.R2Api(BUCKET, "planted-token", "ACCOUNT", opener=fakes.opener(model))
        self.assertEqual(ws.roll_runs(api, "tick"), "none")  # absent: a settled tick
        cases = [("tick", ("tick", "settled"), "none"), ("watcher", ("tick", "settled"), "starter"),
                 ("watcher", ("switching", "prepared"), "starter"), ("tick", ("watcher", "settled"), "starter"),
                 ("watcher", ("watcher", "settled"), "starter")]
        for data_writer, (writer, step), runs in cases:
            with self.subTest((data_writer, writer, step)):
                model.seed(BUCKET, writer_state.KEY, fakes.writer_record(writer, step))
                self.assertEqual(ws.roll_runs(api, data_writer), runs)


class Mirrors(unittest.TestCase):
    def test_the_lease_is_the_backend_s_default(self):
        """WATCHER_LEASE_S copies backend/src/settings.py's TUNABLE_DEFAULTS (read as text: the rig
        imports nothing of the backend's)."""
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "..", "backend", "src",
                            "settings.py")
        with open(path) as f:
            m = re.search(r'^\s*"WATCHER_LEASE_S": "(\d+)",', f.read(), re.M)
        self.assertEqual(ws.WATCHER_LEASE_S, int(m.group(1)))

    def test_a_make_target_cannot_ask_a_stand_down(self):
        """Only writer-switch's way back and the rehearsal's watcher-remove ask the grant to stand
        down; `--request` refuses it whatever the record, so one command cannot stop production's
        watcher with the record still `watcher`."""
        model = fakes.CloudflareModel(buckets=[BUCKET])
        api = r2_api.R2Api(BUCKET, "planted-token", "ACCOUNT", opener=fakes.opener(model))
        model.seed(BUCKET, writer_state.KEY, fakes.writer_record("watcher", "settled"))
        with self.assertRaisesRegex(ws.Refused, "stand-down is asked only by"):
            ws.request(api, "stand-down", None, False, "make reprocess-curr-year", curr_year=2027)
        self.assertIsNone(model.stored(BUCKET, requests_list.KEY))
        self.assertNotIn("stand-down", ws.MAKER_KINDS)

    def test_the_rehearsal_s_jobs_are_matchday_env_s(self):
        self.assertEqual(ws.rehearsal_jobs(), {"statbotics-matchday-run", "statbotics-matchday-setup",
                                               "statbotics-matchday-fill", "statbotics-matchday-watcher",
                                               "statbotics-matchday-adopt", "statbotics-matchday-return"})


class SeenExecutions(unittest.TestCase):
    def test_the_execution_shape_is_the_seen_one(self):
        with open(SEEN_EXECUTIONS) as f:
            seen = json.load(f)["answer"]
        for e in seen:
            job = e["metadata"]["labels"]["run.googleapis.com/job"]
            self.assertRegex(e["metadata"]["name"], rf"^{re.escape(job)}-[a-z0-9]{{5}}$")
            self.assertEqual(set(execution(job, "abcde", True)["metadata"]), set(e["metadata"]))


class CloudOpsCommands(unittest.TestCase):
    """Production's operations: the gcloud commands CloudOps builds, against a fake gcloud."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        fakes.fake_bin(self.tmp, "gcloud")
        self.log = os.path.join(self.tmp, "calls.jsonl")
        answers = os.path.join(self.tmp, "answers.json")
        with open(answers, "w") as f:
            json.dump([["gcloud", ["--format=value(status.url)"], "https://statbotics-api-x.a.run.app\n", 0],
                       ["gcloud", ["executions", "list"], json.dumps([
                           execution("statbotics-reprocess-2025", "abcde", running=True),
                           execution("statbotics-adopt", "fghij", running=True),
                           execution("statbotics-matchday-run", "pqrst", running=True),
                           execution("statbotics-matchday-fill", "uvwxy", running=True),
                           execution("statbotics-gc", "klmno", running=False)]), 0],
                       ["gcloud", ["jobs", "describe"], "", 1]], f)
        patch = mock.patch.dict(os.environ, {"PATH": self.tmp + os.pathsep + os.environ["PATH"], "FAKE_LOG": self.log,
                                             "FAKE_ANSWERS": answers, "FAKE_ENV": ""})
        patch.start()
        self.addCleanup(patch.stop)
        ap = __import__("argparse").ArgumentParser()
        ws.add_arguments(ap)
        self.a = ap.parse_args([
            "--bucket", BUCKET, "--release", RELEASE, "--data-writer", "watcher", "--curr-year", "2027",
            "--project", "statbotics-staging", "--region", "us-central1", "--service", "statbotics-api",
            "--image", "us-central1-docker.pkg.dev/p/r/statbotics-api:latest", "--jobs", "statbotics-update statbotics-gc",
            "--roll-env", "RELEASE_COMMIT=x,BACKEND_URL=$server_url,WATCHER_RUNS=none",
            "--roll-secrets", "ROW_STORE_TOKEN=row-store-token:latest", "--job-env", "PROD=True|WATCHER_RUNS=starter",
            "--job-secrets", "TBA_AUTH_KEY=tba-auth-key:latest"])
        self.ops = ws.CloudOps(self.a, api=None)

    def calls(self):
        return [c["args"] for c in fakes.read_log(self.log)]

    def test_the_put_back_s_roll_is_the_roll_with_the_tick_s_value(self):
        self.ops.roll_tick()
        roll = [c for c in self.calls() if c[1:4] == ["run", "services", "update"]][0]
        self.assertIn("--update-env-vars=RELEASE_COMMIT=x,BACKEND_URL=https://statbotics-api-x.a.run.app,WATCHER_RUNS=none",
                      roll)
        self.assertIn("--update-secrets=ROW_STORE_TOKEN=row-store-token:latest", roll)
        self.a.roll_env = "RELEASE_COMMIT=x,BACKEND_URL=$server_url,WATCHER_RUNS=starter"
        with self.assertRaises(ws.StepFailed):
            self.ops.roll_tick()

    def test_pause_resume_executions_and_the_one_off_jobs(self):
        self.ops.pause_jobs()
        self.ops.resume_jobs()
        verbs = [(c[2], c[3], c[4]) for c in self.calls() if c[1] == "scheduler"]
        self.assertEqual(verbs, [("jobs", "pause", "statbotics-update"), ("jobs", "pause", "statbotics-gc"),
                                 ("jobs", "resume", "statbotics-update"), ("jobs", "resume", "statbotics-gc")])
        # Running executions by job, the adoption's and the rehearsal's (statbotics-matchday-…)
        # left out, finished ones not counted.
        self.assertEqual(self.ops.running_executions(), ["statbotics-reprocess-2025"])
        open(self.log, "w").close()
        self.ops.run_adoption(1800.0)
        create = [c for c in self.calls() if c[1:4] == ["run", "jobs", "create"]][0]
        self.assertEqual(create[4], "statbotics-adopt")
        for flag in ("--set-env-vars=^|^PROD=True|WATCHER_RUNS=starter", "--set-secrets=TBA_AUTH_KEY=tba-auth-key:latest",
                     "--args=^@@@^-m@@@src.watcher.adopt", "--task-timeout=1800", "--max-retries=0",
                     "--image=us-central1-docker.pkg.dev/p/r/statbotics-api:latest"):
            self.assertIn(flag, create)
        self.assertEqual([c for c in self.calls() if c[1:4] == ["run", "jobs", "execute"]][0][-1], "--wait")
        open(self.log, "w").close()
        self.ops.run_return(1800.0)
        self.assertIn("--args=^@@@^-m@@@src.watcher.return_to_tick",
                      [c for c in self.calls() if c[1:4] == ["run", "jobs", "create"]][0])


    def answer_first(self, pattern, out, code=0):
        answers = os.environ["FAKE_ANSWERS"]
        with open(answers) as f:
            table = json.load(f)
        with open(answers, "w") as f:
            json.dump([["gcloud", pattern, out, code]] + table, f)

    def test_google_s_manifest_is_read_through_its_gzip_bytes(self):
        # `gcloud storage cat` writes manifest.json as stored, gzip (seen Sat 2026-12-26): the
        # index is read from it; plain bytes, a cut gzip or a failed command fail the step.
        self.a.google_bucket = "statbotics-staging-site"
        index = {"trailing_year": 2026, "blobs": {"v2/event/2026x": "d"}}
        self.answer_first(["storage", "cat"], fakes.google_manifest_cat(index))
        self.assertEqual(self.ops.google_manifest(), index)
        self.assertIn(["--project=statbotics-staging", "storage", "cat", "gs://statbotics-staging-site/manifest.json"],
                      [c[:4] for c in self.calls()])
        gz = gzip.compress(json.dumps(index).encode())
        for out, code, said in ((json.dumps(index), 0, "is not gzip as the pipeline writes it"),
                                (fakes.answer_bytes(gz[:20]), 0, "is not gzip as the pipeline writes it"),
                                ("", 1, "gcloud storage cat gs://statbotics-staging-site/manifest.json failed (exit 1)")):
            self.answer_first(["storage", "cat"], out, code)
            with self.assertRaises(ws.StepFailed) as e:
                self.ops.google_manifest()
            self.assertIn(said, str(e.exception))


    def test_the_first_cycle_s_figures_are_read_from_its_line_s_numeric_attributes(self):
        # Sentry answers a numeric attribute of a log line only as tags[<name>,number], a
        # float, and by its bare name as null (CYCLE_LINE_SEEN, Sat 2026-12-26); a line that
        # carries none of a figure fails the step, naming it.
        import sentry_setup as ss

        asked = []

        def log_rows(sentry, mirror, project, query, fields, **kw):
            asked.append((query, fields))
            return 200, {"data": [dict(CYCLE_LINE_SEEN)]}

        self.ops.environ = {"SENTRY_AUTH_TOKEN": "placeholder"}
        with mock.patch.object(ss, "mirror_projects", return_value=(object(), "")), \
                mock.patch.object(ss, "_log_rows", side_effect=log_rows):
            got = self.ops.cycle_figures(RELEASE, datetime(2026, 12, 27, 1, 40, tzinfo=timezone.utc))
            self.assertEqual(got, {"files_written": 0, "rows_written": 352, "row_code": "d6c9eea91cc0/9b9da2a5"})
            self.assertEqual(asked[0][0], f"source:watcher event:cycle release:{RELEASE}")
            self.assertIn("tags[rows_written,number]", asked[0][1])
            without = {k: v for k, v in CYCLE_LINE_SEEN.items() if k != "tags[rows_written,number]"}
            with mock.patch.object(ss, "_log_rows", return_value=(200, {"data": [without]})):
                with self.assertRaises(ws.StepFailed) as e:
                    self.ops.cycle_figures(RELEASE, datetime(2026, 12, 27, 1, 40, tzinfo=timezone.utc))
            self.assertIn("carries no tags[rows_written,number]", str(e.exception))


# The production watcher's first cycle line as Sentry's log search answered it, Sat 2026-12-26
# 17:50 PT (release 63dd22a8), asked with the bare names and the numeric fields.
CYCLE_LINE_SEEN = {
    "timestamp": "2026-12-27T01:50:36+00:00", "project": "statbotics-server", "severity": "info",
    "message": "watcher cycle 1: 84.75 s, 0 changes, 352 rows, 0 files, slowest put 0.467 s, 354 files waiting",
    "source": "watcher", "files_written": None, "tags[files_written,number]": 0.0,
    "tags[rows_written,number]": 352.0, "row_code": "d6c9eea91cc0/9b9da2a5",
    "release": "63dd22a86be2f879b3d7ee992201c9d7877fb335", "timestamp_precise": 1798336236378059000}


class Requests(SwitchCase):
    def test_a_make_target_asks_through_the_request_list_only_under_a_watcher(self):
        self.assertEqual(ws.request(self.api, "past-season", 2019, False, "make reprocess-year", 2027), "tick")
        self.assertIsNone(self.model.stored(BUCKET, requests_list.KEY))
        self.plant("watcher", "settled")
        self.assertEqual(ws.request(self.api, "fill", 2019, False, "make row-store-fill", 2027), "requested")
        self.assertEqual(ws.request(self.api, "fill", 2027, False, "make row-store-fill", 2027), "requested")
        self.assertEqual(ws.request(self.api, "past-season", 2018, False, "make reprocess-year", 2027), "requested")
        got = [(r["kind"], r["year"], r["rows_only"], r["by"]) for r in self.model.stored(BUCKET, requests_list.KEY)["requests"]]
        self.assertEqual(got, [("past-season", 2019, True, "make row-store-fill"), ("resync", None, False, "make row-store-fill"),
                               ("past-season", 2018, False, "make reprocess-year")])
        # Asks the watcher has no request for are refused, naming why.
        for args in (("past-season", 2027, False, "make reprocess-year", 2027),
                     ("fill", None, False, "make row-store-fill", 2027)):
            with self.assertRaises(ws.Refused):
                ws.request(self.api, *args)
        with self.assertRaises(ws.Refused):
            ws.request(self.api, "fill", 2019, False, "make row-store-fill", 2027, check_only=True)
        self.plant("switching", "paused")
        with self.assertRaises(ws.Refused):
            ws.request(self.api, "resync", None, False, "make update-curr-year", 2027)

    def test_a_live_season_is_resynchronised_and_a_past_one_run(self):
        pacific = timezone(timedelta(hours=-8))
        self.assertTrue(ws.live_season(2027, 2027, datetime(2027, 3, 1, tzinfo=pacific)))
        self.assertTrue(ws.live_season(2026, 2027, datetime(2026, 12, 27, 23, 59, tzinfo=pacific)))
        self.assertFalse(ws.live_season(2026, 2027, datetime(2026, 12, 28, 0, 0, tzinfo=pacific)))
        self.assertFalse(ws.live_season(2019, 2027, datetime(2026, 12, 1, tzinfo=pacific)))


if __name__ == "__main__":
    unittest.main()

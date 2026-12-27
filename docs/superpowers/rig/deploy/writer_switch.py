#!/usr/bin/env python3
"""The writer switch inside `make ship` (the watcher-in-production design, "How the writer switch
runs"; its details, "The writer switch, step by step", "The way back, as steps"; the plan's unit
2). Standard library only.

    writer_switch.py --prepare  …   # the ship's step writer-switch-prepare, directly before the roll
    writer_switch.py --switch   …   # the ship's step writer-switch, directly after the roll
    writer_switch.py --holder   …   # the production API Worker's ROW_STORE_HOLDER: the record's holder
    writer_switch.py --writer   …   # the record's writer (the make targets and the smoke suite branch on it)
    writer_switch.py --request KIND [--year Y] [--rows-only] --by TARGET …
                                    # under a settled watcher, a request on the request list; under a
                                    # settled tick prints `tick` and writes nothing

`DATA_WRITER` (ship.env, `--data-writer`) is the declared state; the switch record
`watcher/writer_state.json` in the private bucket is the actual one (writer_state.py), and
production is brought from the second to the first:

- `--prepare` first finishes a record a ship left in progress (a `switching` record is put back,
  a `returning` one taken to the end of the way back), writes the record `tick` if there is none,
  and, under `watcher` from a settled tick, checks the precondition from the record
  (`preconditions`: the tick wrote the index last), prints what the switch starts from
  (`starting`: the trailing season Google's index still names, whose window close the grant then
  queues, and whether this release writes the old fields embedded or left out) and moves the
  record to `switching` at `prepared`. A precondition that is false changes nothing and fails the
  step.
- `--switch`, from `prepared`: `refusing` (the roll turned the server's refusal on), `paused` (the
  five scheduler jobs), `drained` (no run open by its record, `run_window.run_open`, and no Cloud
  Run execution running but the adoption's), `adopted` (the adoption job), `holder` (the API
  Worker's holder `required`), `starter` (a resync request on the request list, then the
  production starter), `first-cycle` (the calendar names a ready watcher of this release and the
  source `watcher` has finished a cycle; the cycle's figures printed), the judging starts of the
  watcher's group, then the record `watcher`. Under `tick` from a settled watcher it runs the way
  back. A step that fails, or a bound that passes (the record's `bound_at`), puts the tick back in
  the same step: the way back's steps that apply, from the step the record names, then the step
  fails (`ship: failed (writer-switch)`), the tick writing production.

Every step is recorded before the next starts, one version of the record each, written over the
ETag read; each version is one ship-log line (`writer-switch: record …`), as are a refusal, a
put-back, each read of the drain and the first cycle's figures (the contract's `ship_log_lines`).

What the switch does outside the private bucket goes through `ops` (`CloudOps` in production;
the tests' world in test_writer_switch.py). The clock is `_now` and `_sleep`, which the tests move.
"""
import argparse
import collections
import gzip
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import r2_api  # noqa: E402
import requests_list  # noqa: E402
import run_window  # noqa: E402
import writer_state  # noqa: E402

REPO = HERE.parents[3]
CONTRACT = REPO / "backend" / "tests" / "data" / "watcher_production_contract.json"
CALENDAR_KEY = "watcher/calendar.json"
# The watcher's manifest object (backend files.manifest_key): written only after an index
# write of its own (and by the adoption), so a version after the adoption's proves one.
WATCHER_MANIFEST_KEY = "watcher/manifest.json"
TEAMS_RECORD_KEY = "state/row_store/main/teams.json"
# Google's row store records, its ledger `owed.json` among them (backend record.owed_key).
LEDGER_PREFIX = "state/row_store/main/"
SEASON_WIDE = "SEASON_WIDE_FIELDS"
USER_AGENT = "statbotics-rig/1 (writer-switch)"
# The write right's lease (WATCHER_LEASE_S, backend/src/settings.py's TUNABLE_DEFAULTS): a watcher
# whose renewals can no longer be answered has no right this long after (and starts no write in
# its second half); the return waits it out when no stand-down was confirmed.
WATCHER_LEASE_S = 60
# How long the stand-down may take before the starter is removed without its confirmation: the
# grant's next alarm (30 s), the watcher's cycle, writes, freeze and exit, or the grant's destroy
# of a watcher not ended 180 s after its stop (watcher-starter/src/grant.ts STAND_DOWN_STOP_MS),
# then the next alarm's calendar and the ship's read.
STAND_DOWN_S = 300
# A calendar older than this names a grant that does not cycle (writer_state.py).
CALENDAR_FRESH_S = writer_state.CALENDAR_FRESH_S
# The requests a make target may ask through `--request` (the contract's `makers`); a stand-down
# is not among them.
MAKER_KINDS = ("past-season", "resync", "fill")
MATCHDAY_ENV = REPO / "backend" / "matchday" / "matchday.env"


def rehearsal_jobs(path=MATCHDAY_ENV):
    """The match-day rehearsal's Cloud Run jobs (matchday.env's MATCHDAY_*_JOB), which write only
    the rehearsal's buckets: the drain does not wait for them."""
    jobs = set()
    for line in Path(path).read_text().splitlines():
        m = re.fullmatch(r"MATCHDAY_\w+_JOB=(\S+)", line.strip())
        if m:
            jobs.add(m.group(1))
    if not jobs:
        raise Refused(f"no MATCHDAY_*_JOB in {path}")
    return jobs


def _now():
    return datetime.now(timezone.utc)


def _sleep(seconds):
    time.sleep(seconds)


class Refused(Exception):
    """A precondition of the switch is false: nothing was changed."""


class StepFailed(Exception):
    """A step of the switch or of the way back did not complete: an operation failed, or the
    step's bound passed."""


class PutBack(Exception):
    """The switch could not complete and the tick was put back: the step fails all the same."""


def _iso(t):
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def _at(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def preconditions(record):
    """Step 0, read from the switch record: None, or Refused naming what is false: the record
    is a settled tick whose index the tick wrote last.

    The switch waits neither for the trailing season's window close nor for season-file ship 3
    (the owner's decision of Fri 2026-12-25): a watcher started before the close keeps the
    trailing season live until its close's result is installed, and the grant queues the close
    (`past.ts` `closeDue`, from what the first ready watcher holds); a release that still lists
    SEASON_WIDE_FIELDS writes the old fields embedded, as the tick does, production giving the
    setting no value (`watcher_deploy.container_settings`). `starting` says which, in the log."""
    if (record["writer"], record["step"]) != ("tick", "settled"):
        raise Refused(f"the switch record is {record['writer']} {record['step']}, not a settled tick")
    if record["index_last_written_by"] != "tick":
        raise Refused(f"the switch record has the index last written by {record['index_last_written_by']}")
    return None


def ledger_owes_nothing(owed):
    """Google's row store ledger (`state/row_store/main/owed.json`'s entries) owes nothing, or
    Refused naming each entry's rows (the review of pull request 207, M2). The adoption copies it
    and no watcher pays a past season's debt, so a switch begins only from a ledger the tick has
    paid: the daily sweep pays every entry, a season's publishes its own."""
    if owed:
        rows = sum(int(e["rows"]) for e in owed.values())
        each = ", ".join(f"{k}: {int(e['rows'])}" for k, e in sorted(owed.items()))
        raise Refused(f"Google's row store ledger owes {rows} rows ({each}); the daily sweep and the seasons'"
                      " publishes pay them, and the switch waits for a ledger owing nothing")


def starting(google_index, listed):
    """The ship-log line of what a switch starts from: the trailing season Google's
    `manifest.json` (the index the adoption copies) still names (`none` once its window close
    has run; else the grant queues the close), and the mode this release's watcher writes live
    seasons' files in: `embedded` while its `--list watcher` names SEASON_WIDE_FIELDS (the
    release's default, which production never overrides), `left_out` once season-file ship 3
    has removed the setting."""
    trailing = google_index.get("trailing_year")
    mode = "embedded" if SEASON_WIDE in listed else "left_out"
    return (f"writer-switch: starting trailing_year={'none' if trailing is None else int(trailing)}"
            f" season_wide_fields={mode}")


def holder(api):
    """The production API Worker's ROW_STORE_HOLDER: the record's (absent: none)."""
    return writer_state.holder(writer_state.read(api)[0])


def writer(api):
    return writer_state.read(api)[0]["writer"]


def roll_runs(api, data_writer):
    """WATCHER_RUNS for the ship's own roll, read after writer-switch-prepare: `none` only when
    the tick is declared and the record is a settled tick; `starter` otherwise. So on the way
    back the server keeps refusing until writer-switch's step `rolled` (its own roll, after the
    starter is removed and the watcher's writes returned), and no writing route writes while a
    watcher may."""
    record = writer_state.read(api)[0]
    if data_writer == "tick" and record["writer"] == "tick":
        return writer_state.WATCHER_RUNS["tick"]
    return writer_state.WATCHER_RUNS["watcher"]


def live_season(year, curr_year, now):
    """Whether the watcher computes `year`: the current season, or the trailing one before its
    window closes at Dec 28 00:00 Pacific (backend/src/data/trailing.py, `is_live_year`)."""
    if year == curr_year:
        return True
    if year != curr_year - 1:
        return False
    pacific = now.astimezone(_pacific())
    return (pacific.month, pacific.day) < (12, 28) and pacific.year == year


def _pacific():
    from zoneinfo import ZoneInfo

    return ZoneInfo("America/Los_Angeles")


def request(api, kind, year, rows_only, by, curr_year=None, store="main", check_only=False):
    """A make target's ask under a watcher (the contract's `makers`): `requested` once the
    request is on the list; `tick` under a settled tick, writing nothing (the target then runs
    as before); Refused while a switch or a way back is in progress, or for an ask the watcher
    has no request for. `fill` is make row-store-fill's: a resync for a live season, a rows-only
    past-season run for a past one. A past-season run of a live season is refused (a resync is
    what recomputes it)."""
    if kind not in MAKER_KINDS:
        raise Refused(f"{kind!r} is not a request a make target asks: a stand-down is asked only by"
                      " writer-switch's way back and the rehearsal's watcher-remove, just before the starter's removal")
    record = writer_state.read(api)[0]
    if (record["writer"], record["step"]) == ("tick", "settled"):
        return "tick"
    if record["writer"] != "watcher":
        raise Refused(f"the switch record is {record['writer']} {record['step']}: a writer switch is in progress;"
                      " ship again (the next make ship finishes it), then ask again")
    if kind == "fill":
        if store != "main" or check_only or year is None:
            raise Refused("under the watcher the row store's fill is a request for one season of the store main:"
                          " give YEAR, and neither STORE nor CHECK_ONLY")
        kind, rows_only = ("resync", False) if live_season(year, curr_year, _now()) else ("past-season", True)
        year = None if kind == "resync" else year
    elif kind == "past-season" and live_season(year, curr_year, _now()):
        raise Refused(f"{year} is a live season, which the watcher computes every cycle: ask"
                      " `make reprocess-curr-year` (a resync) instead")
    made = requests_list.request(kind, year, by, _now(), rows_only=rows_only)
    requests_list.add(api, made)
    return "requested"


class Switch:
    def __init__(self, api, ops, release, bounds=None, say=print):
        self.api = api
        self.ops = ops
        self.release = release
        self.bounds = dict(writer_state.BOUNDS, **(bounds or {}))
        self.say = say
        self.record = None
        self.etag = None
        self.adopted_code = None
        # Why the starter was removed without its stand-down confirmed, or None (`_remove_starter`).
        self.unconfirmed = None
        self.settle_evidence = None
        # When the adoption last wrote the watcher's manifest object (`_tick_to_watcher`).
        self.adopted_manifest = None
        # What the calendar showed once (`_observe`): the ready watcher of this release, and it
        # named as the holder.
        self.seen_ready = None
        self.seen_holder = None
        self.end_noted = False

    # ------------------------------------------------------------------ the record
    def _load(self):
        self.record, self.etag = writer_state.read(self.api)
        return self.record

    def _say_record(self):
        r = self.record
        self.say(f"writer-switch: record {r['writer']} {r['step']} bound_at={r['bound_at'] or 'none'} "
                 f"release={r['release'][:12]}")

    def _move(self, step):
        moved = writer_state.advance(self.record, step, _now(), self.release, self.bounds)
        self.etag = writer_state.write(self.api, moved, self.etag)
        self.record = moved
        self._say_record()

    def _late(self):
        return writer_state.late(self.record, _now())

    def _wait(self, what, done):
        """Read every WRITER_SWITCH_READ_S until `done()` answers true, bounded by the record's
        bound_at; StepFailed past it."""
        while True:
            if done():
                return
            if self._late():
                raise StepFailed(f"{what}: its bound passed ({self.record['bound_at']})")
            _sleep(self.bounds["WRITER_SWITCH_READ_S"])

    # ------------------------------------------------------------------ the two ship steps
    def prepare(self, data_writer):
        """The ship's step writer-switch-prepare (the module's text)."""
        self._load()
        if self.etag is None:
            settled = dict(writer_state.ABSENT, release=self.release, at=_iso(_now()))
            self.etag = writer_state.write(self.api, settled, None)
            self.record = settled
            self._say_record()
        if self.record["writer"] == "switching":
            self._put_back(f"a ship left the switch at {self.record['step']}", rolled_by_ship=False)
        elif self.record["writer"] == "returning":
            self._return(rolled_by_ship=False)
        if data_writer == "watcher" and self.record["writer"] == "tick":
            try:
                preconditions(self.record)
                ledger_owes_nothing(self.ops.google_ledger())
            except Refused as e:
                self.say(f"writer-switch: refused: {e}")
                raise
            self.say(starting(self.ops.google_manifest(), self.ops.list_watcher()))
            self._move("prepared")

    def switch(self, data_writer):
        """The ship's step writer-switch (the module's text)."""
        self._load()
        w = self.record["writer"]
        if w == "switching":
            if data_writer != "watcher" or self.record["step"] != "prepared" or self.record["release"] != self.release:
                self._put_back(f"the record is switching {self.record['step']} at writer-switch", rolled_by_ship=False)
                raise PutBack(f"the record was switching {self.record['step']}")
            try:
                self._tick_to_watcher()
            except Exception as e:  # any failure of a step puts the tick back, then fails the step
                reason = f"{type(e).__name__}: {e}" if not isinstance(e, StepFailed) else str(e)
                self._put_back(reason, rolled_by_ship=False)
                raise PutBack(reason) from None
            return
        # The ship's roll kept the refusal on (`roll_runs`: the record named a watcher), so the
        # way back's step `rolled` is its own roll, after the starter is gone.
        if w == "returning":
            self._return(rolled_by_ship=False)
            return
        if data_writer == "tick" and w == "watcher":
            self._move("begun")
            self._return(rolled_by_ship=False)
            return
        if data_writer == "watcher" and w == "tick":
            raise StepFailed("the record is a settled tick at writer-switch under watcher: writer-switch-prepare"
                             " did not begin the switch")
        # The record names the declared state: nothing to do.

    # ------------------------------------------------------------------ tick to watcher
    def _done(self, step, what):
        """`step`'s operation completed: it is recorded first, so the record holds what was
        done (the holder made required, the starter deployed) even when it came late; then a
        bound that passed fails the step, and the put-back undoes what the record names."""
        late = self._late()
        bound = self.record["bound_at"]
        self._move(step)
        if late:
            raise StepFailed(f"{what} completed past its bound ({bound})")

    def _tick_to_watcher(self):
        self._done("refusing", "the roll")
        self.ops.pause_jobs()
        self._done("paused", "the pause of the scheduler jobs")
        self._wait("the drain", self._drained)
        self._move("drained")
        self.ops.run_adoption(self._left_s())
        self.adopted_code = self._row_code()
        # The watcher's manifest object as the adoption wrote it: a later version is the
        # watcher's own index write (`_settle_evidence`).
        written = self.api.get_written(WATCHER_MANIFEST_KEY)
        if written is None:
            raise StepFailed(f"the adoption left no {WATCHER_MANIFEST_KEY}")
        self.adopted_manifest = written[2]
        self._done("adopted", "the adoption")
        self.ops.set_holder("required")
        self._done("holder", "the holder")
        requests_list.add(self.api, requests_list.request("resync", None, "writer-switch", _now()))
        self.ops.deploy_starter()
        self._done("starter", "the starter's deploy")
        since = _at(self.record["at"])
        figures = {}

        def cycled():
            if not self._first_cycle_seen(since):
                return False
            got = self.ops.cycle_figures(self.release, since)
            if got is None:
                return False
            figures.update(got)
            return True

        self._wait("the first cycle", cycled)
        self.say(f"writer-switch: first cycle files_written={figures['files_written']} "
                 f"rows_written={figures['rows_written']} row_code={figures['row_code']} adopted={self.adopted_code}")
        # A cycle's line comes before its writes (backend/src/watcher/watcher.py): the line is
        # no evidence of a write. The switch settles only once the watcher holds the right and
        # has written the index (the review of pull request 214, H2), inside the same bound.
        self._wait("the watcher's first index write under its right", lambda: self._settle_evidence(since) is None)
        self.say(f"writer-switch: settle evidence: {self.settle_evidence}")
        self._move("first-cycle")
        self.ops.judged_since("watcher")
        self._move("settled")

    def _left_s(self):
        return max(1.0, (_at(self.record["bound_at"]) - _now()).total_seconds())

    def _drained(self):
        now = _now()
        windows = run_window.open_windows()
        opened = []
        for source in sorted(windows):
            raw = self.api.get(f"failures/{source}.json")
            rec = None if raw is None else json.loads(raw)
            if run_window.run_open(source, rec, now, windows):
                opened.append(source)
        running = self.ops.running_executions()
        self.say(f"writer-switch: drain open={','.join(opened) or 'none'} executions={len(running)}")
        return not opened and not running

    def _observe(self, since):
        """What the grant's calendar shows at this poll, remembered once seen (the second review
        of pull request 214, H-B): a ready watcher of this release that has finished a cycle
        since the switch began, and that watcher named as the holder of the right. On a day
        without play the watcher started for the resync stops by itself a cycle after its
        index write, and the calendar then names none; what was seen stays seen. Only a calendar
        the grant wrote since the switch began is taken (the third review, L-A: a new grant
        numbers its watchers from 1 again). An unclean end of a watcher since the switch began
        (the starter's note `instance-ended`) fails the step, unless that watcher had already
        been named the holder and written the index: the grant's queued resync covers its end,
        and the starter can record a clean exit as unclean (the third review, M-A)."""
        raw = self.api.get(CALENDAR_KEY)
        cal = json.loads(raw) if raw is not None else {}
        written_ms = cal.get("written_ms")
        if written_ms is None or written_ms < since.timestamp() * 1000:
            cal = {}
        w = cal.get("watcher") or {}
        if w.get("ready") and w.get("release") == self.release and self.seen_ready is None:
            raw = self.api.get("failures/watcher.json")
            finished = None if raw is None else json.loads(raw).get("last_finished")
            if finished is not None and _at(finished) >= since:
                self.seen_ready = w.get("instance")
        holder = (cal.get("holder") or {}).get("instance")
        if self.seen_ready is not None and holder == self.seen_ready:
            self.seen_holder = holder
        raw = self.api.get("failures/starter.json")
        notes = (json.loads(raw) if raw is not None else {}).get("notes") or []
        ended = [n for n in notes if n.get("kind") == "instance-ended" and n.get("subject") == "watcher"
                 and n.get("last") and _at(n["last"]) >= since]
        if ended:
            if self.seen_holder is not None and self._index_written_since_adoption() is not None:
                if not self.end_noted:
                    self.say(f"writer-switch: the starter noted the watcher ended at {ended[0]['last']}, after it"
                             " held the right and wrote the index; the grant's resync starts the next")
                    self.end_noted = True
                return
            raise StepFailed(f"a watcher ended uncleanly at {ended[0]['last']} (the starter's note instance-ended)")

    def _index_written_since_adoption(self):
        """The watcher's manifest object's write time (R2's Last-Modified) when it is after the
        adoption's, else None. Judged by the write time, never by its `cycle`, a calendar reading
        (the rehearsal's plan clock), nor by its ETag: over equal data at an equal `cycle` the
        watcher writes the adoption's bytes again (the switch rehearsal's run 10, Sun 2026-12-27,
        its clock held)."""
        got = self.api.get_written(WATCHER_MANIFEST_KEY)
        if got is None or got[2] <= self.adopted_manifest:
            return None
        return got[2]

    def _first_cycle_seen(self, since):
        self._observe(since)
        return self.seen_ready is not None

    def _settle_evidence(self, since):
        """None once the switch may settle on the watcher, else what it still waits for:
        the watcher's record shows no `watcher-lease-lost` seen since the switch began (one
        fails the step: the tick is put back); the grant's calendar has named that watcher as
        the holder of the right (seen once, remembered: `_observe`); and the watcher's manifest
        object (written only after an index write of its own, `Files._keep_manifest`) has a
        version other than the adoption's. The first and the last are read fresh."""
        self._observe(since)
        raw = self.api.get("failures/watcher.json")
        rec = json.loads(raw) if raw is not None else {}
        lost = [f for f in rec.get("failures") or [] if f.get("kind") == "watcher-lease-lost"
                and f.get("last") and _at(f["last"]) >= since]
        if lost:
            raise StepFailed(f"the watcher lost its write right ({lost[0].get('subject')} at {lost[0]['last']})")
        if self.seen_holder is None:
            return f"the grant has not named the watcher ({self.seen_ready}) as the holder"
        holder = self.seen_holder
        at = self._index_written_since_adoption()
        if at is None:
            return "no index write by the watcher since the adoption"
        written = at.strftime("%Y-%m-%dT%H:%M:%SZ")
        self.settle_evidence = f"holder={holder} index_written={written} no watcher-lease-lost"
        return None

    def _row_code(self):
        """The row code version the private bucket's last-sent record of the teams table holds
        after the adoption, `<inputs_version>/<digest_version>` (the most common among its
        rows): the tick's, whose records the adoption copied. The watcher's own is its cycle
        line's `row_code` (backend/src/watcher/lines.py)."""
        raw = self.api.get(TEAMS_RECORD_KEY)
        if raw is None:
            raise StepFailed(f"{TEAMS_RECORD_KEY} is absent from the private bucket")
        held = json.loads(raw).get("inputs") or {}
        codes = collections.Counter(f"{v.split(':')[1]}/{v.split(':')[2]}" for v in held.values())
        if not codes:
            raise StepFailed(f"{TEAMS_RECORD_KEY} holds no input digests, so no row code version")
        return codes.most_common(1)[0][0]

    # ------------------------------------------------------------------ the put-back and the way back
    def _put_back(self, reason, rolled_by_ship):
        r = self.record
        self.say(f"writer-switch: put back from {r['writer']} {r['step']}: {reason}")
        if r["writer"] != "returning":
            self._move("begun")
        self._return(rolled_by_ship)

    def _remove_starter(self):
        """The starter stood down, then removed (the details, "The way back, as steps", step 1).

        Deleting a starter does not stop its containers (a watcher cycled 10.5 and 15 minutes
        after its container application was deleted, SEEN in the short measurement), so the
        deletion is never the evidence. Three cases, by what can answer:

        - a grant that cycles (its script exists and its calendar was written within
          CALENDAR_FRESH_S): a `stand-down` request makes it stop every instance (the watcher
          finishes its writes and exits; one not ended 180 s after its stop is destroyed), give
          no right and start nothing; the starter is removed once a calendar written after the
          request says `stood_down`. If none says so within STAND_DOWN_S, the starter is removed
          all the same, the way back goes on as below, and the step fails at its end
          (`self.unconfirmed`), so the ship ends `failed (writer-switch)` with the tick writing;
        - no grant that can answer (no script: a container application alone, or nothing; or a
          script whose grant writes no calendar, as one deployed without its secrets, whose
          settings cannot be read for a cycle or a renewal): nothing waits for a stand-down that
          cannot come;
        - in both of the last, once the starter is gone the return waits WATCHER_LEASE_S: a
          watcher it left can renew nothing (SEEN: the lingering watcher wrote no row and no
          file), so its right has ended by then, and it started no write in the second half."""
        confirmed = False
        if self.ops.starter_script_present() and self._grant_cycles():
            asked = _now()
            requests_list.add(self.api, requests_list.request("stand-down", None, "writer-switch", asked))
            confirmed = self._until(asked + timedelta(seconds=STAND_DOWN_S), lambda: self._stood_down(asked))
            if confirmed:
                self.say(f"writer-switch: stood down: the grant's calendar said stood_down"
                         f" {int((_now() - asked).total_seconds())} s after the request; the starter is removed")
            else:
                self.unconfirmed = (f"the starter did not stand down within {STAND_DOWN_S} s of the request"
                                    " (no calendar written after it said stood_down): removed without its"
                                    " confirmation; the tick was put back after the watcher's lease")
                self.say(f"writer-switch: {self.unconfirmed}")
        else:
            self.say("writer-switch: no grant can answer a stand-down (no script, or no calendar written within"
                     f" {CALENDAR_FRESH_S} s): the starter is removed without one")
        # Whatever is left, a deploy cut part way among it (removal says what is absent).
        self.ops.remove_starter()
        self._wait("the starter gone", lambda: not self.ops.starter_present())
        if not confirmed:
            gone_at = _now()
            self._wait(f"the lease of any watcher it left ({WATCHER_LEASE_S} s since the starter was gone)",
                       lambda: _now() >= gone_at + timedelta(seconds=WATCHER_LEASE_S))

    def _grant_cycles(self):
        """Whether the grant's calendar was written within CALENDAR_FRESH_S (the failure check
        judges the source `starter` late past the same age)."""
        raw = self.api.get(CALENDAR_KEY)
        cal = json.loads(raw) if raw is not None else {}
        return _now().timestamp() * 1000 - cal.get("written_ms", 0) <= CALENDAR_FRESH_S * 1000

    def _until(self, deadline, done):
        """Read every WRITER_SWITCH_READ_S until `done()` answers true (True), or until
        `deadline` or the record's bound passes (False)."""
        while True:
            if done():
                return True
            if _now() >= deadline or self._late():
                return False
            _sleep(self.bounds["WRITER_SWITCH_READ_S"])

    def _stood_down(self, asked):
        """Whether the grant's calendar, written at or after `asked`, says it has stood down."""
        raw = self.api.get(CALENDAR_KEY)
        cal = json.loads(raw) if raw is not None else {}
        return cal.get("stood_down") is True and cal.get("written_ms", 0) >= int(asked.timestamp() * 1000)

    def _return(self, rolled_by_ship):
        """The way back's steps that apply, from the step the record names, then the judging
        starts of the tick's group and the record `tick`. A step that fails leaves the record at
        the last step completed and raises. A way back an earlier ship left past its bound is
        taken up again with a bound of its own (`writer_state.resume`). A stand-down that was
        not confirmed fails the step once the tick writes again."""
        if self.record["writer"] == "returning" and self._late():
            self.record = writer_state.resume(self.record, _now(), self.release, self.bounds)
            self.etag = writer_state.write(self.api, self.record, self.etag)
            self.say(f"writer-switch: resumed returning {self.record['step']}: its bound passed in an earlier"
                     f" ship; this one's is {self.record['bound_at']}")
        while True:
            left = writer_state.remaining(self.record)
            if not left:
                break
            step = left[0]
            if step == "starter-removed":
                self._remove_starter()
            elif step == "returned":
                self.ops.run_return(self._left_s())
            elif step == "holder-none":
                # Any starter, named by the record or left by a deploy that began after the step
                # holder (in this process or one that died), was removed at `starter-removed`,
                # which applies from the step holder on.
                self.ops.set_holder("none")
            elif step == "rolled":
                if not rolled_by_ship:
                    self.ops.roll_tick()
            elif step == "resumed":
                self.ops.resume_jobs()
            elif step == "full-cycle":
                self.ops.full_cycle(self._left_s())
            self._move(step)
        self.ops.judged_since("tick")
        self._move("settled")
        if self.unconfirmed is not None:
            unconfirmed, self.unconfirmed = self.unconfirmed, None
            raise StepFailed(unconfirmed)


# ---------------------------------------------------------------------- the names of a mode
# The switch's arguments that are names, by the kind watcher_deploy.name holds them to.
NAME_ARGS = (("bucket", "private_bucket"), ("google_bucket", "google_bucket"), ("service", "service"),
             ("api_worker", "api_worker"), ("adopt_job", "adopt_job"), ("return_job", "return_job"),
             ("starter", "starter"), ("private_bucket", "private_bucket"), ("site_bucket", "site_bucket"),
             ("data_address", "data_address"), ("row_store_url", "row_store_url"), ("sentry_dsn", "sentry_dsn"),
             ("tba_secret", "tba_secret"), ("row_store_secret", "row_store_secret"), ("job_account", "account"))


def _pairs(text, sep):
    """{name: value} of a settings list as gcloud takes it: `sep`-separated NAME=VALUE pairs,
    or, after a leading `^X^`, separated by X."""
    if text.startswith("^") and text.count("^") >= 2:
        sep, text = text[1], text[3:]
    out = {}
    for pair in filter(None, text.split(sep)):
        if "=" not in pair:
            raise Refused(f"{pair!r} is not NAME=VALUE")
        k, v = pair.split("=", 1)
        out[k] = v
    return out


def check_names(a, mode):
    """Every name the switch is given held to `mode` (watcher_deploy.name), before anything is
    called: in the production mode no rehearsal name, in the rehearsal mode exactly the
    rehearsal's names (backend/matchday/matchday.env) and no scheduler job; the roll's and the
    jobs' settings and secrets the same way (watcher_deploy.env_names, secret_names). Refused
    names the first that does not hold."""
    import watcher_deploy as wd

    try:
        for arg, kind in NAME_ARGS:
            value = getattr(a, arg, None)
            if value not in (None, ""):
                wd.name(mode, kind, value)
        jobs = a.jobs.split()
        if mode == "rehearsal" and jobs:
            raise wd.Refused(f"the rehearsal has no scheduler job, not {' '.join(jobs)}")
        for job in jobs:  # production's: none of them the rehearsal's
            wd.production_name("scheduler_job", job)
        if a.roll_env:
            wd.env_names(mode, _pairs(a.roll_env, ","), "--roll-env")
        if a.job_env:
            wd.env_names(mode, _pairs(a.job_env, "|"), "--job-env")
        for what, text in (("--roll-secrets", a.roll_secrets), ("--job-secrets", a.job_secrets)):
            wd.secret_names(mode, [v.split(":")[0] for v in _pairs(text, ",").values()], what)
        if mode == "rehearsal" and not getattr(a, "job_account", None):
            raise wd.Refused("the rehearsal's jobs run as its account: give --job-account")
    except wd.Refused as e:
        raise Refused(str(e)) from None


# ---------------------------------------------------------------------- production's operations
class CloudOps:
    """The switch's operations against production: Google's Cloud Run, Cloud Scheduler and
    storage through gcloud, Cloudflare through watcher_deploy.py, the failure check's judging
    starts through failure_check.py, the first cycle's figures from Sentry."""

    def __init__(self, a, api, environ=os.environ):
        self.a = a
        self.api = api
        self.environ = environ
        self.curr_year = a.curr_year
        self.mode = getattr(a, "mode", None) or "production"
        check_names(a, self.mode)

    def _gcloud(self, *args, timeout=900):
        argv = ["gcloud", f"--project={self.a.project}", *args]
        done = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
        if done.returncode != 0:
            raise StepFailed(f"gcloud {' '.join(args[:3])} failed (exit {done.returncode}): {done.stderr.strip()[-600:]}")
        return done.stdout

    def google_manifest(self):
        """Google's index. The pipeline writes `manifest.json` gzip-compressed with
        Content-Encoding: gzip (backend `storage.py`), and `gcloud storage cat` writes those
        stored bytes, so they are decompressed here; an object that is not gzip fails the step,
        naming it (seen Sat 2026-12-26, test_fakes.google_manifest_cat)."""
        url = f"gs://{self.a.google_bucket}/manifest.json"
        argv = ["gcloud", f"--project={self.a.project}", "storage", "cat", url]
        done = subprocess.run(argv, capture_output=True, timeout=300)
        if done.returncode != 0:
            raise StepFailed(f"gcloud storage cat {url} failed (exit {done.returncode}): "
                             f"{done.stderr.decode(errors='replace').strip()[-600:]}")
        try:
            text = gzip.decompress(done.stdout)
        except (gzip.BadGzipFile, EOFError) as e:
            raise StepFailed(f"{url} is not gzip as the pipeline writes it: {e}") from None
        return json.loads(text)

    def google_ledger(self):
        """The entries of Google's row store ledger (`record.read_owed`'s object): none when the
        prefix lists no ledger (an absent ledger owes nothing, as the pipeline reads it); a
        ledger not of the record's shape fails the step."""
        prefix = f"gs://{self.a.google_bucket}/{LEDGER_PREFIX}"
        url = prefix + "owed.json"
        if url not in self._gcloud("storage", "ls", prefix, timeout=300).split():
            return {}
        obj = json.loads(self._gcloud("storage", "cat", url, timeout=300))
        if not isinstance(obj, dict) or not isinstance(obj.get("owed"), dict) or not all(
                isinstance(e, dict) and "rows" in e for e in obj["owed"].values()):
            raise StepFailed(f"{url} is not a row store ledger")
        return obj["owed"]

    def list_watcher(self):
        done = subprocess.run([sys.executable, "-m", "src.settings", "--list", "watcher"], cwd=self.a.backend_dir,
                              capture_output=True, text=True, timeout=120)
        if done.returncode != 0:
            raise StepFailed(f"src.settings --list watcher failed: {done.stderr.strip()[-400:]}")
        return done.stdout.split()

    def _server_url(self):
        url = self._gcloud("run", "services", "describe", self.a.service, f"--region={self.a.region}",
                           "--format=value(status.url)", timeout=120).strip()
        if not url:
            raise StepFailed(f"no run.app address read for {self.a.service}")
        return url

    def roll_tick(self):
        """The roll's own command with the tick's settings (WATCHER_RUNS=none)."""
        self.roll(writer_state.WATCHER_RUNS["tick"])

    def roll(self, runs):
        """The roll's own command (`--roll-env`, which sets WATCHER_RUNS=none) with WATCHER_RUNS
        `runs`: the way back's roll takes `none`; the switch rehearsal, which has no `make ship`,
        rolls its pipeline with what the ship's roll would take (`roll_runs`) the same way."""
        if runs not in writer_state.WATCHER_RUNS.values():
            raise StepFailed(f"WATCHER_RUNS {runs!r} is not one of {', '.join(writer_state.WATCHER_RUNS.values())}")
        url = self._server_url()
        if self.a.roll_env.count("BACKEND_URL=$server_url") != 1:
            raise StepFailed("--roll-env must hold BACKEND_URL=$server_url once (the Makefile's ROLL_ENV)")
        env = self.a.roll_env.replace("BACKEND_URL=$server_url", f"BACKEND_URL={url}")
        if "WATCHER_RUNS=none" not in env.split(","):
            raise StepFailed("--roll-env does not set WATCHER_RUNS=none")
        env = ",".join(f"WATCHER_RUNS={runs}" if p == "WATCHER_RUNS=none" else p for p in env.split(","))
        self._gcloud("run", "services", "update", self.a.service, f"--region={self.a.region}", f"--image={self.a.image}",
                     f"--update-env-vars={env}", f"--update-secrets={self.a.roll_secrets}", timeout=900)

    def _scheduler(self, verb):
        for job in self.a.jobs.split():
            self._gcloud("scheduler", "jobs", verb, job, f"--location={self.a.region}", timeout=120)

    def pause_jobs(self):
        self._scheduler("pause")

    def resume_jobs(self):
        self._scheduler("resume")

    def running_executions(self):
        """Job names of production's Cloud Run executions still running (no completionTime): the
        adoption's and the match-day rehearsal's (`rehearsal_jobs`) left out. SEEN Fri 2026-12-25 (testdata/gcloud/cloud-run-executions.json):
        an execution's job is its label `run.googleapis.com/job`, its name the job's, a dash and
        five characters."""
        listed = json.loads(self._gcloud("run", "jobs", "executions", "list", f"--region={self.a.region}",
                                         "--format=json", timeout=120) or "[]")
        names = [e["metadata"]["labels"]["run.googleapis.com/job"] for e in listed
                 if not (e.get("status") or {}).get("completionTime")]
        rehearsal = rehearsal_jobs()
        if self.mode == "rehearsal":
            # The rehearsal's own pipeline is drained: its jobs (the conductor, the setup, the
            # fill, the plain watcher) are the ones that write its buckets; production's write
            # none of them. Its adoption's and return's are the switch's own.
            return [n for n in names if n in rehearsal and n not in (self.a.adopt_job, self.a.return_job)]
        return [n for n in names if n != self.a.adopt_job and n not in rehearsal]

    def _job(self, name, module, timeout_s):
        exists = subprocess.run(["gcloud", f"--project={self.a.project}", "run", "jobs", "describe", name,
                                 f"--region={self.a.region}"], capture_output=True, text=True, timeout=120)
        if exists.returncode == 0:
            self._gcloud("run", "jobs", "delete", name, f"--region={self.a.region}", "--quiet", timeout=300)
        # The rehearsal's jobs run as its account, which reads only its secrets and writes only its
        # buckets; production's as the project's default compute account.
        account = ([f"--service-account={self.a.job_account}@{self.a.project}.iam.gserviceaccount.com"]
                   if self.a.job_account else [])
        self._gcloud("run", "jobs", "create", name, f"--image={self.a.image}", f"--region={self.a.region}",
                     f"--set-env-vars=^|^{self.a.job_env}", f"--set-secrets={self.a.job_secrets}",
                     "--command=python", f"--args=^@@@^-m@@@{module}", "--cpu=2", f"--memory={self.a.job_memory}",
                     f"--task-timeout={int(timeout_s)}", "--max-retries=0", *account, timeout=300)
        self._gcloud("run", "jobs", "execute", name, f"--region={self.a.region}", "--wait", timeout=int(timeout_s) + 300)

    def run_adoption(self, timeout_s):
        self._job(self.a.adopt_job, "src.watcher.adopt", timeout_s)

    def run_return(self, timeout_s):
        self._job(self.a.return_job, "src.watcher.return_to_tick", timeout_s)

    def _watcher_deploy(self):
        import watcher_deploy

        return watcher_deploy

    def _cloudflare(self):
        return self._watcher_deploy().cloudflare(self.a.api)

    def _refused_is_failed(self, fn, *args):
        wd = self._watcher_deploy()
        try:
            return fn(*args)
        except wd.Refused as e:
            raise StepFailed(str(e)) from None

    def set_holder(self, value):
        wd = self._watcher_deploy()
        self._refused_is_failed(lambda: wd.set_holder(self._cloudflare(), self.a.api_worker, value, mode=self.mode))

    def deploy_starter(self):
        wd = self._watcher_deploy()
        self._refused_is_failed(lambda: wd.deploy_starter(wd.Config.from_args(self.a)))

    def remove_starter(self):
        wd = self._watcher_deploy()
        self._refused_is_failed(lambda: wd.remove(self._cloudflare(), self.a.starter, mode=self.mode))

    def starter_present(self):
        wd = self._watcher_deploy()
        return self._refused_is_failed(wd.present, self._cloudflare(), self.a.starter, self.mode)

    def starter_script_present(self):
        wd = self._watcher_deploy()
        return self._refused_is_failed(wd.script_present, self._cloudflare(), self.a.starter, self.mode)

    def sentry_mirror(self, ss, sentry, settings):
        """The Sentry projects the first cycle's line is read in: the mirror's two (ship.env) in the
        production mode; in the rehearsal mode the rehearsal's own project (matchday.env's
        MATCHDAY_SENTRY_PROJECT, whose id must be MATCHDAY_SENTRY_PROJECT_ID), which its watcher
        sends to."""
        if self.mode == "production":
            return ss.mirror_projects(sentry, settings)
        m = self._watcher_deploy().ship_env(MATCHDAY_ENV)
        org = settings["SENTRY_ORG"]
        status, projects = sentry.call("GET", f"organizations/{org}/projects/")
        if status != 200:
            return None, f"projects answered {ss.detail(status, projects)}"
        ids = {p["slug"]: str(p["id"]) for p in projects}
        slug, want = m["MATCHDAY_SENTRY_PROJECT"], m["MATCHDAY_SENTRY_PROJECT_ID"]
        if ids.get(slug) != want:
            return None, f"the project {slug} is {ids.get(slug, 'absent')} in Sentry, not {want}"
        return ss.Mirror(org, [want]), ""

    def full_cycle(self, timeout_s):
        """reprocess-curr-year's full cycle at the server's own address, waited for."""
        req = urllib.request.Request(self._server_url() + "/v3/data/reset_curr_year",
                                     headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(req, timeout=timeout_s) as resp:
                status = resp.status
        except urllib.error.HTTPError as e:
            status = e.code
        if status != 200:
            raise StepFailed(f"the full cycle answered {status}")

    def judged_since(self, group):
        done = subprocess.run([sys.executable, str(HERE / "failure_check.py"), "--judged-since", group,
                               "--bucket", self.api.bucket, "--api", self.api.api, "--s3", self.api.s3],
                              capture_output=True, text=True,
                              timeout=120)
        if done.returncode != 0:
            raise StepFailed(f"failure_check.py --judged-since {group} failed: {(done.stdout + done.stderr).strip()[-400:]}")
        for line in done.stdout.splitlines():
            print(line)

    def cycle_figures(self, release, since):
        """files_written, rows_written and row_code of this release's first cycle line at
        Sentry (the watcher's cycle lines, backend/src/watcher/lines.py), or None while none is
        readable. Seen Sat 2026-12-26 (the writer switch's ship of release 63dd22a8): the
        search takes the line's attributes `source`, `event` and `release` as query terms; a
        string attribute (`row_code`) is answered by its bare name, a numeric one only as
        `tags[<name>,number]` (`sentry_setup._num`), as a float, and by its bare name as null
        (CYCLE_LINE_SEEN in test_writer_switch.py)."""
        import sentry_setup as ss

        if "SENTRY_AUTH_TOKEN" not in self.environ or not self.environ["SENTRY_AUTH_TOKEN"]:
            raise StepFailed("SENTRY_AUTH_TOKEN is not set (the first cycle's figures are read from Sentry)")
        settings = ss.read_settings(str(HERE / "ship.env"))
        sentry = ss.Sentry(settings["SENTRY_HOST"], self.environ["SENTRY_AUTH_TOKEN"], urllib.request.urlopen)
        mirror, why = self.sentry_mirror(ss, sentry, settings)
        if mirror is None:
            raise StepFailed(f"Sentry: {why}")
        status, body = ss._log_rows(sentry, mirror, None, query=f"source:watcher event:cycle release:{release}",
                                    fields=ss.LOG_FIELDS + [ss._num("files_written"), ss._num("rows_written"), "row_code"],
                                    sort="timestamp", per_page=1, period=(since, _now()))
        if status != 200:
            raise StepFailed(f"Sentry's log lines answered {status}")
        rows = body.get("data") or []
        if not rows:
            return None
        row = rows[0]
        missing = [f for f in (ss._num("files_written"), ss._num("rows_written"), "row_code") if row.get(f) is None]
        if missing:
            raise StepFailed(f"the first cycle line at Sentry carries no {', '.join(missing)}")
        return {"files_written": int(row[ss._num("files_written")]), "rows_written": int(row[ss._num("rows_written")]),
                "row_code": str(row["row_code"])}


def add_arguments(ap):
    ap.add_argument("--bucket", required=True, help="the private bucket")
    ap.add_argument("--api", default=r2_api.API, help=argparse.SUPPRESS)  # tests point it at a local fake
    ap.add_argument("--s3", help=argparse.SUPPRESS)  # R2's S3 interface; tests point it at a local fake
    ap.add_argument("--release", help="the commit of this ship")
    ap.add_argument("--data-writer", choices=("tick", "watcher"))
    ap.add_argument("--curr-year", type=int)
    ap.add_argument("--project")
    ap.add_argument("--region")
    ap.add_argument("--service")
    ap.add_argument("--image")
    ap.add_argument("--jobs", default="", help="the five scheduler jobs, space-separated")
    ap.add_argument("--google-bucket")
    ap.add_argument("--backend-dir")
    ap.add_argument("--roll-env", default="", help="the roll's settings with WATCHER_RUNS=none")
    ap.add_argument("--roll-secrets", default="")
    ap.add_argument("--job-env", default="", help="a job's settings, |-separated, RELEASE_COMMIT among them")
    ap.add_argument("--job-secrets", default="")
    ap.add_argument("--job-memory", default="8Gi")
    ap.add_argument("--adopt-job", default="statbotics-adopt")
    ap.add_argument("--return-job", default="statbotics-return")
    ap.add_argument("--api-worker")
    # The account the adoption's and the return's jobs run as: none in production (the project's
    # default), the rehearsal's account in the rehearsal mode (`--mode`, watcher_deploy's).
    ap.add_argument("--job-account")


def parser(required=True):
    """The switch's arguments, the watcher deploy's among them (the switch rehearsal parses the
    same, `required=False`, for its CloudOps)."""
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    group = ap.add_mutually_exclusive_group(required=required)
    for flag in ("--prepare", "--switch", "--holder", "--writer", "--roll-runs"):
        group.add_argument(flag, action="store_true")
    group.add_argument("--request", choices=MAKER_KINDS)
    ap.add_argument("--year", type=int)
    ap.add_argument("--rows-only", action="store_true")
    ap.add_argument("--by")
    ap.add_argument("--store", default="main", help="with --request fill: make row-store-fill's STORE")
    ap.add_argument("--check-only", action="store_true", help="with --request fill: make row-store-fill's CHECK_ONLY")
    add_arguments(ap)
    import watcher_deploy

    watcher_deploy.add_arguments(ap, common=False)
    return ap


def main(argv=None):
    ap = parser()
    a = ap.parse_args(argv)
    try:
        check_names(a, a.mode)
        api = r2_api.from_environment(a.bucket, a.api, a.s3)
        if a.holder:
            print(holder(api))
        elif a.writer:
            print(writer(api))
        elif a.roll_runs:
            if a.data_writer is None:
                ap.error("--roll-runs needs --data-writer")
            print(roll_runs(api, a.data_writer))
        elif a.request:
            if not a.by or a.curr_year is None:
                ap.error("--request needs --by and --curr-year")
            print(request(api, a.request, a.year, a.rows_only, a.by, a.curr_year, a.store, a.check_only))
        else:
            for name in ("release", "data_writer", "curr_year"):
                if getattr(a, name) is None:
                    ap.error(f"--{name.replace('_', '-')} is required with --prepare and --switch")
            switch = Switch(api, CloudOps(a, api), a.release, say=lambda line: print(line, flush=True))
            if a.prepare:
                switch.prepare(a.data_writer)
            else:
                switch.switch(a.data_writer)
    except (Refused, PutBack) as e:
        sys.exit(f"writer-switch: failed: {e}")
    except (StepFailed, writer_state.BadRecord, writer_state.BadMove, writer_state.Lost,
            requests_list.BadList, requests_list.Unwritable) as e:
        sys.exit(f"writer-switch: failed: {e}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

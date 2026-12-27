#!/usr/bin/env python3
"""The writer switch rehearsed on the match-day rehearsal's resources: `make
matchday-switch-rehearsal DAY=2026-03-21` (DEPLOY.md §12, "The switch rehearsal").

    switch_rehearsal.py --day DAY --project P --region R --production-service S \
        [--commit SHA] [--handover-commit SHA]

The writer switch's own code, under the rehearsal's names (`--mode rehearsal` of
writer_switch.py, watcher_deploy.py and handover_check.py, which then allow exactly the names
of backend/matchday/matchday.env and refuse every production name): `writer_switch.Switch` and
`CloudOps`, the adoption and return jobs, `watcher_deploy.deploy`, `handover_check.check` and
`failure_check.py --judged-since`. Nothing of production is called. In order:

1. `prepare`: matchday_command's checks, isolation check, plan (held at the window's start for
   the whole run, so the tick and the watcher compute the same moment of the day), the
   stand-in, the rehearsal pipeline and its jobs, the watcher's images at `--commit` (A) and
   `--handover-commit` (B; the same `backend/` tree, so B is A's code under another release),
   and the read-back.
2. `tick`: any watcher an earlier run left stopped, the holder `none`, the setup as for the tick
   (nothing of a watcher kept: the adoption makes the watcher's state, as in production), the
   row store emptied, the conductor's morning (the tick's full cycle, its records in Google's
   storage) and the fill, which leaves the ledger owing nothing. Nothing after it deletes a
   record.
3. `switch`: writer-switch-prepare under `watcher`, the pipeline rolled as the ship's roll would
   (`roll_runs`: WATCHER_RUNS=starter), writer-switch: the drain, the adoption job, the holder,
   the resync request, the starter at A deployed and armed, the first cycle's figures from Sentry
   (the rehearsal's project), the watcher's judging starts, `settled`.
4. `cycles`: A's watcher through at least three cycles (cycle 1's writes in flight when the
   resync's cycle 2 reads its records again).
5. `handover`: starter-deploy at B under the settled watcher (a ship's hand-over) and
   handover-check, then B's watcher through two cycles.
6. `way back`: writer-switch-prepare and the roll under `tick`, writer-switch: the stand-down,
   the starter removed, the return job, the holder `none`, the roll with WATCHER_RUNS=none, the
   full cycle, the tick's judging starts, `settled`.
7. `next tick`: one tick at the pipeline, then its failure check answers 200.

Then the checks (`evaluate`), each one line `check: <name>: ok|FAILED|not exercised`, and the
command fails unless every check that ran is ok. Whatever the outcome, the end (`cleanup`) puts
the tick back if the record is not a settled tick (the way back, as a ship under `tick` would),
scales the stand-in to zero, reads the Cloud Run jobs' times, deletes the adoption and return
jobs and the watcher images this run pushed. Standard library only.
"""
import argparse
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import r2_api  # noqa: E402
import writer_state  # noqa: E402
import writer_switch as ws  # noqa: E402

REPO = HERE.parents[3]
INDEX_KEY = "manifest.bin"
WATCHER_RECORD_KEY = "failures/watcher.json"
LEASE_LOST = "watcher-lease-lost"
# The cycle lines read from Sentry: strings by their bare names, numbers as tags[<name>,number]
# (seen Sat 2026-12-26, writer_switch.cycle_figures).
LINE_NUMBERS = ("cycle", "changes", "rows_written", "rows_upserted", "files_written", "upload_queue", "read_again_s",
                "behind_s", "cycle_s", "rebuild_s")
# How long the rehearsal waits for a watcher's cycle lines at Sentry: a cycle a 30 s, a line
# readable about a minute after it was sent, a container's start and rebuild (131 s seen).
CYCLES_BOUND_S = 900
# Sentry's page of log lines (its most), and the pages read: a run's watcher sends about 150
# cycle lines (30 s cycles for about 75 minutes).
LINES_PER_READ = 100
LINE_PAGES = 10
READ_S = 15
# How far ahead of the parts' second deploy the rehearsal clock starts to move: the deploy itself
# (the stand-in, the pipeline and three jobs, about 3 minutes seen), so the clock moves as the
# switch begins.
CLOCK_START_S = 240
# The resync asked with writes in flight (`Rehearsal.resync_in_flight`): once a cycle's line names
# this many files waiting (a score's own batch is about 50 at the day's start, seen Sat 2026-12-26),
# read over the next RESYNC_LINES cycle lines, at most RESYNC_TRIES times.
RESYNC_QUEUE = 20
RESYNC_LINES = 3
RESYNC_TRIES = 3
# The design's gap without a writer, about 545 to 570 s (derived): printed beside the measured.
DESIGN_GAP_S = (545, 570)
# The review of pull request 214's assertions a run on real R2 does not reach, each with what it
# needs; contained tests cover them.
NOT_EXERCISED = {
    "3 window close with rows in flight": "a window-close result handed over while the trailing season's rows are in flight",
    "5 freeze after a right regained": "a right run out and given again before a freeze",
    "6 index put applied, answer lost": "an R2 that applies a put and fails its answer",
    "7 successor after a lease lost": "a watcher made lease lost on a day without play",
}
FIRST_CYCLE = re.compile(r"writer-switch: first cycle files_written=(\d+) rows_written=(\d+) row_code=(\S+) adopted=(\S+)")


def _at(text):
    """A time written ISO 8601 (or already a time) as an aware time."""
    if isinstance(text, datetime):
        return text
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def pacific(t):
    from zoneinfo import ZoneInfo

    return t.astimezone(ZoneInfo("America/Los_Angeles")).strftime("%a %m-%d %H:%M:%S PT")


# ---------------------------------------------------------------------------- the evidence
def step_times(records):
    """Each record version after the first: (writer, step, seconds since the version before,
    the bound it had to keep, inside it). A step's bound is the `bound_at` the version before
    it set; a version with none (settled) bounds nothing."""
    out = []
    for before, after in zip(records, records[1:]):
        seconds = (_at(after["at"]) - _at(before["at"])).total_seconds()
        bound = before["bound_at"]
        inside = bound is None or _at(after["at"]) <= _at(bound)
        out.append((after["writer"], after["step"], seconds, bound, inside))
    return out


def find_record(records, writer, step):
    for r in records:
        if (r["writer"], r["step"]) == (writer, step):
            return r
    return None


def lease_lost(record):
    """Whether a source's failure record holds `watcher-lease-lost`."""
    return record is not None and any(f["kind"] == LEASE_LOST for f in record.get("failures", []))


def index_writes(samples, start, end):
    """The index versions first seen in (start, end]: [(time, etag)]; `samples` are (time, etag)
    in order, the first taken before `start`."""
    out, last = [], None
    for t, etag in samples:
        if t <= start:
            last = etag
            continue
        if t > end:
            break
        if etag != last:
            out.append((t, etag))
        last = etag
    return out


def gap(records, first_line):
    """The seconds without a writer: from the drain's end (the record at `drained`) to the first
    cycle's writes (its line, which the cycle sends as it hands its rows and files to the
    writers); and the parts between, from the record."""
    drained = find_record(records, "switching", "drained")
    if drained is None or first_line is None:
        return None
    parts = []
    for step in ("adopted", "holder", "starter"):
        r = find_record(records, "switching", step)
        if r is not None:
            parts.append((step, r["at"]))
    return {"from": drained["at"], "to": first_line["timestamp"], "parts": parts,
            "seconds": (_at(first_line["timestamp"]) - _at(drained["at"])).total_seconds()}


def evaluate(ev):
    """The checks over the run's evidence `ev` (`Rehearsal.evidence`): [(name, outcome, text)],
    outcome `ok`, `FAILED` or `not exercised`."""
    out = []

    def check(name, ok, text):
        out.append((name, "ok" if ok else "FAILED", text))

    a, b = ev["release_a"], ev["release_b"]
    lines_a, lines_b = ev["lines"].get(a, []), ev["lines"].get(b, [])
    records = ev["records"]
    steps = step_times(records)
    late = [f"{w} {s} {sec:.0f} s past {bound}" for w, s, sec, bound, inside in steps if not inside]
    check("steps inside their bounds", bool(steps) and not late,
          "; ".join(late) or ", ".join(f"{s} {sec:.0f} s" for w, s, sec, _, _ in steps))
    g = gap(records, lines_a[0] if lines_a else None)
    check("gap without a writer measured", g is not None,
          "no drained record or no first cycle line" if g is None else
          f"{g['seconds']:.0f} s from {g['from']} to {g['to']} (the design's {DESIGN_GAP_S[0]} to {DESIGN_GAP_S[1]} s)")
    watcher_records = ev["watcher_records"]
    lost = [when for when, rec in watcher_records.items() if lease_lost(rec)]
    check("no watcher-lease-lost", bool(watcher_records) and not lost,
          f"{LEASE_LOST} in failures/watcher.json at {', '.join(lost)}" if lost else
          f"failures/watcher.json read at {', '.join(watcher_records)}")
    settled, begun = find_record(records, "watcher", "settled"), find_record(records, "returning", "begun")
    drained = find_record(records, "switching", "drained")
    # The watcher's span ends where the way back began, or, judged before it (a run stopped
    # part way reports before its end puts the tick back), at the last sample.
    span_end = _at(begun["at"]) if begun is not None else (ev["index"][-1][0] if ev["index"] else None)
    watcher_writes = ([] if drained is None or span_end is None else
                      index_writes(ev["index"], _at(drained["at"]), span_end))
    check("the index written by the watcher", bool(watcher_writes),
          f"{INDEX_KEY} written {len(watcher_writes)} times between the drain and the way back")
    first = ev["first_cycle"]
    upserted = lines_a[0]["rows_upserted"] if lines_a else None
    rows = None if first is None or upserted is None else max(first["rows_written"], upserted)
    check("the first cycle's rows", rows == 0,
          "no first cycle line" if rows is None else
          f"{rows} rows (cycle 1's line: rows_upserted {upserted}, rows_written {first['rows_written']}); its row code"
          f" {first['row_code']}, the adopted records' {first['adopted']}")
    # Writes in flight across a read again: a cycle that began with the writers still busy and
    # waited for them before reading its records again (`read_again_s` > 0), with no lease lost.
    waited = [l for l in lines_a if (l["read_again_s"] or 0) > 0]
    in_flight = bool(waited)
    without_play = ev.get("without_play")
    unplayed = "not exercised", "a day without play: no score, so no write is in flight at a read again"
    if without_play:
        out.append(("writes in flight across a read again", *unplayed))
        out.append(("review 1 cycles 1 to 3 and a third cycle's index write", "not exercised",
                    "a day without play: the watcher stops by itself after its first cycles"))
        stopped = ev["stopped"]
        check("the watcher stopped by itself and the switch stayed settled",
              stopped is not None and (stopped["record"]["writer"], stopped["record"]["step"]) == ("watcher", "settled")
              and not lost,
              "it did not stop" if stopped is None else
              f"stopped by {stopped['at']} after {stopped['lines']} cycle lines; record"
              f" {stopped['record']['writer']} {stopped['record']['step']}")
    else:
        tries = "; ".join(f"after cycle {t['after_cycle']} ({t['queue']} waiting): "
                          + (", ".join(f"cycle {c} waited {s} s" for c, s in t["waited"]) or "no wait")
                          for t in ev["resyncs"]) or "none asked"
        check("writes in flight across a read again", in_flight,
              "fewer than two cycle lines" if len(lines_a) < 2 else
              f"the switch's resync: cycle 1 upload_queue {lines_a[0]['upload_queue']}, cycle 2 read_again_s"
              f" {lines_a[1]['read_again_s']}; resyncs asked with writes in flight: {tries}")
        # The review of pull request 214, "What a rehearsal of adoption then first cycles must assert".
        third = lines_a[2] if len(lines_a) > 2 else None
        after_third = [] if third is None or span_end is None else index_writes(
            ev["index"], _at(third["timestamp"]) - timedelta(seconds=1), span_end)
        check("review 1 cycles 1 to 3 and a third cycle's index write",
              in_flight and not lost and third is not None and bool(after_third),
              f"{len(lines_a)} cycle lines of {a[:12]}; index writes at or after cycle 3's line: {len(after_third)}")
    s = ev["at_settled"]
    # The holder as the calendar named it: read just after the switch settled, or, on a day
    # without play (the watcher may already have stopped), as the switch's settle evidence saw it.
    evidence_holder = re.search(r"holder=(\S+)", ev["settle_evidence"] or "")
    holder_ok = s is not None and ((s["calendar_holder"] is not None and s["calendar_holder"] == s["calendar_watcher"])
                                   or (without_play and evidence_holder is not None))
    collected = s is not None and s["index_writes"] > 0
    check("review 2 at settled: holder, record, an index write",
          holder_ok and s is not None and not lease_lost(s["watcher_record"]) and collected
          and ev["settle_evidence"] is not None,
          "not read" if s is None else
          f"the switch's settle evidence: {ev['settle_evidence'] or 'none printed'}; read after it: holder"
          f" {s['calendar_holder']}, watcher {s['calendar_watcher']}, lease lost {lease_lost(s['watcher_record'])},"
          f" {INDEX_KEY} writes since the drain {s['index_writes']}")
    # Over equal data (an offseason switch, the owner's plan) the switch must settle with no score:
    # the record settles before the first cycle that saw a change at TBA.
    scored = [l for l in lines_a if (l["changes"] or 0) > 0]
    check("settled before the day's first score",
          settled is not None and (not scored or _at(settled["at"]) < _at(scored[0]["timestamp"])),
          "never settled" if settled is None else
          f"settled {settled['at']}; the first cycle with a change: "
          + (f"cycle {scored[0]['cycle']} at {scored[0]['timestamp']}" if scored else "none"))
    h = ev["handover"]
    b_writes = [] if h is None or span_end is None else index_writes(ev["index"], _at(h["ready_at"]), span_end)
    if without_play:
        check("review 4 the hand-over with no watcher running", h is not None and not lost,
              "no hand-over" if h is None else h["line"])
    else:
        check("review 4 the hand-over's first index write", h is not None and bool(b_writes) and not lost,
          "no hand-over" if h is None else
          f"{h['line']}; {a[:12]}'s last line before it had {h['a_queue']} files waiting; index writes by"
          f" {b[:12]}: {len(b_writes)}; cycle lines of {b[:12]}: {len(lines_b)}")
    for name, needs in NOT_EXERCISED.items():
        out.append((f"review {name}", "not exercised", f"needs {needs}; a contained test covers it"))
    waits = [l["read_again_s"] for l in lines_a if l["read_again_s"] is not None]
    check("review 8 the resync's wait in the drain", bool(waits),
          "no cycle line carries read_again_s" if not waits else
          f"{len(waits)} cycle lines carry it; the waits: "
          + (", ".join(f"cycle {l['cycle']} {l['read_again_s']} s" for l in waited) or "none above 0 s"))
    settled_tick = records[-1] if records else None
    t = ev["next_tick"]
    check("a settled tick whose next cycle is clean",
          settled_tick is not None and (settled_tick["writer"], settled_tick["step"]) == ("tick", "settled")
          and t is not None and t["failure_check"] == 200 and not t["tick_failures"],
          "not run" if t is None else
          f"record {settled_tick['writer']} {settled_tick['step']}; failure check {t['failure_check']};"
          f" tick failures {t['tick_failures'] or 'none'}")
    return out


# ---------------------------------------------------------------------------- the run's core
class Rehearsal:
    """The switch, the cycles, the hand-over and the way back, with every outside call injected:
    `api` the private bucket, `site` the site bucket (R2Api), `ops` the switch's operations,
    `lines(release)` the release's cycle lines at Sentry in cycle order, `deploy(release)` the
    starter-deploy step at `release`, `handover(release)` the handover-check step, `next_tick()`
    the next tick and its failure check. `now` and `sleep` are the clock (writer_switch's own,
    which the tests move)."""

    def __init__(self, api, site, ops, release_a, release_b, lines, deploy, handover, next_tick, say=print,
                 now=None, sleep=None, bounds=None, cycles_bound_s=CYCLES_BOUND_S, curr_year=None,
                 without_play=False):
        self.api, self.site, self.ops = api, site, ops
        self.curr_year = curr_year
        self.release_a, self.release_b = release_a, release_b
        self.lines, self.deploy, self.handover, self.next_tick = lines, deploy, handover, next_tick
        self.out = say
        self.now = now or (lambda: ws._now())
        self.sleep = sleep or (lambda s: ws._sleep(s))
        self.bounds = bounds
        self.cycles_bound_s = cycles_bound_s
        self.lock = threading.Lock()
        self.ev = {"release_a": release_a, "release_b": release_b, "records": [], "index": [], "lines": {},
                   "first_cycle": None, "settle_evidence": None, "watcher_records": {}, "at_settled": None,
                   "handover": None, "resyncs": [], "next_tick": None, "without_play": without_play,
                   "stopped": None}

    # -------------------------------------------------------------- evidence as it happens
    def say(self, line):
        """writer_switch's lines, printed; each record version read and kept."""
        self.out(line)
        if line.startswith("writer-switch: record "):
            record = writer_state.read(self.api)[0]
            with self.lock:
                self.ev["records"].append(record)
        if line.startswith("writer-switch: settle evidence: "):
            self.ev["settle_evidence"] = line[len("writer-switch: settle evidence: "):]
        m = FIRST_CYCLE.match(line)
        if m:
            self.ev["first_cycle"] = {"files_written": int(m.group(1)), "rows_written": int(m.group(2)),
                                      "row_code": m.group(3), "adopted": m.group(4)}

    def sample(self):
        """manifest.bin's version now (its ETag and its write time), kept when it changed: over
        equal data at a held clock a write puts the same bytes, so only its Last-Modified moves
        (run 11, Sun 2026-12-27)."""
        got = self.site.get_written(INDEX_KEY)
        etag = None if got is None else (got[1], got[2])
        with self.lock:
            if not self.ev["index"] or self.ev["index"][-1][1] != etag:
                self.ev["index"].append((self.now(), etag))

    def _json(self, key):
        raw = self.api.get(key)
        return None if raw is None else json.loads(raw)

    def _switch(self, release):
        return ws.Switch(self.api, self.ops, release, bounds=self.bounds, say=self.say)

    def _ship(self, data_writer, release):
        """A ship's part of it: writer-switch-prepare, the roll with what `roll_runs` reads,
        writer-switch."""
        self._switch(release).prepare(data_writer)
        runs = ws.roll_runs(self.api, data_writer)
        self.out(f"roll: WATCHER_RUNS={runs} (the switch record)")
        self.ops.roll(runs)
        self._switch(release).switch(data_writer)

    def wait_lines(self, release, n):
        """Until `release` has `n` cycle lines at Sentry; StepFailed past the bound."""
        t0 = self.now()
        while True:
            self.sample()
            got = self.lines(release)
            self.ev["lines"][release] = got
            if len(got) >= n:
                return got
            if (self.now() - t0).total_seconds() >= self.cycles_bound_s:
                raise ws.StepFailed(f"{release[:12]} has {len(got)} cycle lines at Sentry, not {n}, after"
                                    f" {self.cycles_bound_s} s")
            self.sleep(READ_S)

    # -------------------------------------------------------------- the steps
    def switch(self):
        self.sample()
        self._ship("watcher", self.release_a)
        self.sample()
        calendar = self._json(writer_state.CALENDAR_KEY) or {}
        record = self._json(WATCHER_RECORD_KEY)
        drained = find_record(self.ev["records"], "switching", "drained")
        writes = index_writes(self.ev["index"], _at(drained["at"]), self.now()) if drained else []
        self.ev["watcher_records"]["settled"] = record
        self.ev["at_settled"] = {"calendar_holder": (calendar.get("holder") or {}).get("instance"),
                                 "calendar_watcher": (calendar.get("watcher") or {}).get("instance"),
                                 "watcher_record": record, "index_writes": len(writes)}

    def cycles(self):
        self.wait_lines(self.release_a, 3)
        self.ev["watcher_records"]["cycle 3"] = self._json(WATCHER_RECORD_KEY)

    def stops_by_itself(self):
        """A day without play (production's case for the switch): the watcher started for the
        switch's resync stops by itself once a cycle after the grant saw it ready found nothing
        to do; the grant's calendar then names no watcher. Waited for, bounded."""
        t0 = self.now()
        while True:
            self.sample()
            calendar = self._json(writer_state.CALENDAR_KEY) or {}
            if calendar.get("watcher") is None and self.lines(self.release_a):
                break
            if (self.now() - t0).total_seconds() >= self.cycles_bound_s:
                raise ws.StepFailed(f"the watcher {self.release_a[:12]} did not stop by itself within"
                                    f" {self.cycles_bound_s} s on a day without play")
            self.sleep(READ_S)
        self.ev["stopped"] = {"at": self.now().strftime("%Y-%m-%dT%H:%M:%SZ"), "lines": len(self.lines(self.release_a)),
                              "record": writer_state.read(self.api)[0]}
        self.ev["watcher_records"]["stopped"] = self._json(WATCHER_RECORD_KEY)

    def hand_over_none(self):
        """A ship under the settled watcher on a day without play: starter-deploy at B and
        handover-check with no watcher running (none is started for a release alone)."""
        self.deploy(self.release_b)
        line = self.handover(self.release_b)
        self.ev["handover"] = {"line": line, "ready_at": self.now(), "a_queue": None}

    def resync_in_flight(self):
        """A read again with writes in flight, the path of the index conflict of Sat 2026-12-26:
        over equal data the switch's own resync meets no write in flight, so once a cycle's line
        names RESYNC_QUEUE files waiting, a resync is asked as `make reprocess-curr-year` asks it
        under a settled watcher (`writer_switch.request`), and the lines after it are read for
        the wait the read again made (`read_again_s`). Up to RESYNC_TRIES times; the check judges
        what came (`evaluate`)."""
        a = self.release_a
        tries = []
        for _ in range(RESYNC_TRIES):
            seen = len(self.lines(a))
            t0 = self.now()
            while True:
                self.sample()
                got = self.lines(a)
                busy = [l for l in got[seen:] if (l["upload_queue"] or 0) >= RESYNC_QUEUE]
                if busy:
                    break
                if (self.now() - t0).total_seconds() >= self.cycles_bound_s:
                    raise ws.StepFailed(f"no cycle of {a[:12]} named {RESYNC_QUEUE} files waiting within"
                                        f" {self.cycles_bound_s} s")
                self.sleep(READ_S)
            asked = self.now()
            said = ws.request(self.api, "resync", None, False, "switch-rehearsal", self.curr_year)
            self.out(f"switch-rehearsal: a resync asked after cycle {busy[0]['cycle']} ({busy[0]['upload_queue']}"
                     f" files waiting): {said}")
            got = self.wait_lines(a, len(self.lines(a)) + RESYNC_LINES)
            waits = [l for l in got if _at(l["timestamp"]) > asked and (l["read_again_s"] or 0) > 0]
            tries.append({"after_cycle": busy[0]["cycle"], "queue": busy[0]["upload_queue"],
                          "waited": [(l["cycle"], l["read_again_s"]) for l in waits]})
            if waits:
                break
        self.ev["resyncs"] = tries
        self.ev["watcher_records"]["after the resync"] = self._json(WATCHER_RECORD_KEY)

    def hand_over(self):
        a_lines = self.lines(self.release_a)
        self.deploy(self.release_b)
        line = self.handover(self.release_b)
        self.ev["handover"] = {"line": line, "ready_at": self.now(),
                               "a_queue": a_lines[-1]["upload_queue"] if a_lines else None}
        self.wait_lines(self.release_b, 2)
        self.ev["lines"][self.release_a] = self.lines(self.release_a)
        self.ev["watcher_records"]["before the way back"] = self._json(WATCHER_RECORD_KEY)

    def way_back(self):
        self.sample()
        self._ship("tick", self.release_b)
        self.sample()

    def tick(self):
        self.ev["next_tick"] = self.next_tick()

    STEPS = (("switch", switch), ("cycles", cycles), ("resync with writes in flight", resync_in_flight),
             ("handover", hand_over), ("way back", way_back), ("next tick", tick))
    # A day without play: the watcher stops by itself after the switch; no score comes, so no
    # resync meets writes in flight and the hand-over has no watcher to hand over from.
    STEPS_WITHOUT_PLAY = (("switch", switch), ("the watcher stops by itself", stops_by_itself),
                          ("handover", hand_over_none), ("way back", way_back), ("next tick", tick))

    def run(self):
        """Each step in order; the first that raises ends the run (the caller puts the tick back)."""
        for name, step in (self.STEPS_WITHOUT_PLAY if self.ev["without_play"] else self.STEPS):
            self.out(f"switch-rehearsal: {name} {pacific(datetime.now(timezone.utc))}")
            step(self)

    def put_back(self):
        """The end: when the record is not a settled tick, the way back as a ship under `tick`
        takes it (a put-back of a switch in progress, a way back from a settled watcher)."""
        record = writer_state.read(self.api)[0]
        if (record["writer"], record["step"]) == ("tick", "settled"):
            return False
        self.out(f"switch-rehearsal: the record is {record['writer']} {record['step']}: the tick put back")
        self._ship("tick", self.release_b)
        return True

    def report(self):
        """The checks' lines; True when every check that ran passed. The cycle lines are read once
        more first, so a run stopped before its waits still judges what its watchers sent."""
        for release in (self.release_a, self.release_b):
            self.ev["lines"][release] = self.lines(release)
        results = evaluate(self.ev)
        for name, outcome, text in results:
            self.out(f"check: {name}: {outcome}: {text}")
        return all(outcome != "FAILED" for _, outcome, _ in results)


# ---------------------------------------------------------------------------- the real run
def held_at(plan_text, at):
    """The plan held at the rehearsal time `at` for the whole run: one segment starting there,
    its wall start kept (a day ahead, `matchday_command.step_plan`), so the clock reads `at`
    until then (`clock.rehearsal_time`)."""
    plan = json.loads(plan_text)
    z = "%Y-%m-%dT%H:%M:%SZ"
    return json.dumps({"start_wall": plan["start_wall"],
                       "segments": [{"from": at.strftime(z), "to": (at + timedelta(hours=1)).strftime(z), "rate": 1}]},
                      separators=(",", ":"))


def cycle_lines(ops, release, since):
    """`release`'s watcher cycle lines in the rehearsal's Sentry project sent from `since` (the
    run's start: a run at the same release as an earlier one must not read that run's lines; Sun
    12-27 run 7 read run 6's 100 lines and never its own), in cycle order: {cycle, timestamp,
    row_code, and each of LINE_NUMBERS (None where the line carries none)}."""
    import sentry_setup as ss

    settings = ss.read_settings(str(HERE / "ship.env"))
    sentry = ss.Sentry(settings["SENTRY_HOST"], ops.environ["SENTRY_AUTH_TOKEN"], urllib.request.urlopen)
    mirror, why = ops.sentry_mirror(ss, sentry, settings)
    if mirror is None:
        raise ws.StepFailed(f"Sentry: {why}")
    end = datetime.now(timezone.utc)
    rows = []
    for page in range(LINE_PAGES):
        status, body = ss._log_rows(sentry, mirror, None, query=f"source:watcher event:cycle release:{release}",
                                    fields=ss.LOG_FIELDS + ["row_code"] + [ss._num(n) for n in LINE_NUMBERS],
                                    sort="timestamp", per_page=LINES_PER_READ, period=(since, end),
                                    cursor=f"0:{page * LINES_PER_READ}:0")
        if status != 200:
            raise ws.StepFailed(f"Sentry's log lines answered {status}")
        got = body.get("data") or []
        rows += got
        if len(got) < LINES_PER_READ:
            break
    else:
        raise ws.StepFailed(f"more than {LINE_PAGES * LINES_PER_READ} cycle lines of {release[:12]} since {since}")
    out = []
    for row in rows:
        line = {"timestamp": row["timestamp"], "row_code": row.get("row_code")}
        for n in LINE_NUMBERS:
            v = row.get(ss._num(n))
            line[n] = None if v is None else (int(v) if float(v).is_integer() and n != "read_again_s" else float(v))
        out.append(line)
    return sorted(out, key=lambda l: (l["cycle"] or 0, l["timestamp"]))


SOURCES_JSON = REPO / "backend" / "src" / "failures" / "sources.json"


def tick_deadline_s():
    """The tick's deadline (the source `tick` of backend/src/failures/sources.json): how long a
    tick's request may be held, as the rehearsal's conductor waits for one."""
    sources = json.loads(SOURCES_JSON.read_text())["sources"]
    return float(next(s["deadline_s"] for s in sources if s["name"] == "tick"))


def _get(opener, url, timeout):
    """(status, body) of a GET; an HTTP error is its status."""
    req = urllib.request.Request(url, headers={"User-Agent": ws.USER_AGENT})
    try:
        with opener(req, timeout=timeout) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def next_tick(api, pipeline_url, opener=urllib.request.urlopen, now=lambda: datetime.now(timezone.utc),
              sleep=time.sleep, say=print):
    """One tick at the pipeline (its gate, waited for up to the tick's deadline), its run record
    read once it has finished, then the pipeline's failure check: the evidence of a settled tick
    whose next cycle is clean."""
    called = now()
    gate, _ = _get(opener, pipeline_url + "/v3/site/update_curr_year", tick_deadline_s())
    say(f"next tick: the gate answered {gate}")
    deadline = called + timedelta(seconds=300)
    tick = None
    while now() < deadline:
        raw = api.get("failures/tick.json")
        tick = None if raw is None else json.loads(raw)
        if tick and tick.get("last_finished") and _at(tick["last_finished"]) >= called:
            break
        sleep(READ_S)
    check, body = _get(opener, pipeline_url + "/v3/data/failures", 60)
    say(f"next tick: failure check {check}: {body[:300].decode(errors='replace')}")
    return {"gate": gate, "failure_check": check,
            "tick_failures": None if tick is None else [f["kind"] for f in tick.get("failures", [])],
            "finished": None if tick is None else tick.get("last_finished")}


def switch_argv(s, *, cf_api, s3, release, season, project, region, image, job_env, job_secrets, job_memory,
                image_file, rehearsal_file):
    """writer_switch.py's arguments (its parser, the watcher deploy's among them) for the
    rehearsal: `--mode rehearsal` and every name from `s` (matchday.env and ship.env, as
    matchday_isolation.settings reads them). The pipeline's roll sets WATCHER_RUNS and one
    rehearsal setting (CURRENT_SEASON) and keeps the rest; the jobs take the rehearsal pipeline's
    settings (`job_env`, `job_secrets`: matchday_command.pipeline_settings) and its account; there
    is no scheduler job."""
    return [
        "--mode", "rehearsal", "--bucket", s["MATCHDAY_R2_PRIVATE_BUCKET"], "--api", cf_api, "--s3", s3,
        "--release", release, "--data-writer", "watcher", "--curr-year", str(season),
        "--project", project, "--region", region, "--service", s["MATCHDAY_PIPELINE_SERVICE"],
        "--image", image, "--jobs", "", "--google-bucket", s["MATCHDAY_GCS_BUCKET"],
        "--backend-dir", str(REPO / "backend"),
        "--roll-env", f"BACKEND_URL=$server_url,WATCHER_RUNS=none,CURRENT_SEASON={season}",
        "--roll-secrets", f"ROW_STORE_TOKEN={s['MATCHDAY_ROW_STORE_TOKEN_SECRET']}:latest",
        "--job-env", "|".join(f"{k}={v}" for k, v in job_env.items()),
        "--job-secrets", ",".join(f"{k}={v}" for k, v in job_secrets.items()),
        "--job-memory", job_memory, "--adopt-job", s["MATCHDAY_ADOPT_JOB"],
        "--return-job", s["MATCHDAY_RETURN_JOB"], "--api-worker", s["MATCHDAY_WORKER"],
        "--job-account", s["MATCHDAY_ACCOUNT"], "--starter", s["MATCHDAY_STARTER"],
        "--private-bucket", s["MATCHDAY_R2_PRIVATE_BUCKET"], "--site-bucket", s["MATCHDAY_R2_BUCKET"],
        "--data-address", s["MATCHDAY_DATA_ADDRESS"], "--watcher-size", s["MATCHDAY_WATCHER_SIZE"],
        "--nightly-size", s["MATCHDAY_NIGHTLY_SIZE"], "--sentry-dsn", s["SENTRY_DSN_MATCHDAY"],
        "--row-store-url", s["MATCHDAY_ROW_STORE_URL"], "--send-budget", s["ROW_STORE_SEND_BUDGET_S_API_WORKER"],
        "--image-file", image_file, "--tba-secret", s["MATCHDAY_TBA_KEY_SECRET"],
        "--row-store-secret", s["MATCHDAY_ROW_STORE_TOKEN_SECRET"],
        "--starter-token-secret", s["MATCHDAY_STARTER_TOKEN_SECRET"], "--rehearsal-settings", rehearsal_file]


def backend_tree(commit):
    done = subprocess.run(["git", "-C", str(REPO), "rev-parse", f"{commit}:backend"], capture_output=True, text=True)
    if done.returncode != 0:
        raise SystemExit(f"switch-rehearsal: no backend/ at {commit}: {done.stderr.strip()}")
    return done.stdout.strip()


def releases(commit, handover_commit):
    """(A, B): two commits whose `backend/` trees are the same, so B's watcher is A's under
    another release (a ship's hand-over). By default B is HEAD and A the last commit that
    changed `backend/`."""
    def full(rev, *path):
        done = subprocess.run(["git", "-C", str(REPO), "log", "-1", "--format=%H", rev, "--", *path],
                              capture_output=True, text=True)
        if done.returncode != 0 or not done.stdout.strip():
            raise SystemExit(f"switch-rehearsal: no commit for {rev}")
        return done.stdout.strip()
    # A commit given short is made full: the switch record names a release by its full commit.
    b = full(handover_commit) if handover_commit else full("HEAD")
    a = full(commit) if commit else full(b, "backend")
    if a == b:
        raise SystemExit(f"switch-rehearsal: --commit and --handover-commit are both {a[:12]}: the hand-over needs"
                         " two releases (commit a change outside backend/ first, or name them)")
    if backend_tree(a) != backend_tree(b):
        raise SystemExit(f"switch-rehearsal: {a[:12]} and {b[:12]} hold different backend/ trees")
    return a, b


def registry_tags(starter):
    """The tags of the starter's repository in Cloudflare's registry (`wrangler containers
    images list`)."""
    env = dict(os.environ, CLOUDFLARE_API_TOKEN=os.environ["POPCORNPENGUINS_CLOUDFLARE_API_TOKEN"],
               CLOUDFLARE_ACCOUNT_ID=os.environ["POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID"])
    done = subprocess.run(["npx", "--yes", "wrangler@4", "containers", "images", "list", "--json"], env=env,
                          capture_output=True, text=True, timeout=300)
    if done.returncode != 0:
        raise SystemExit(f"switch-rehearsal: wrangler containers images list failed: {done.stderr.strip()[-400:]}")
    return {t for image in json.loads(done.stdout or "[]") if image.get("name") == starter for t in image.get("tags", [])}


def delete_tag(starter, tag, say):
    env = dict(os.environ, CLOUDFLARE_API_TOKEN=os.environ["POPCORNPENGUINS_CLOUDFLARE_API_TOKEN"],
               CLOUDFLARE_ACCOUNT_ID=os.environ["POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID"])
    done = subprocess.run(["npx", "--yes", "wrangler@4", "containers", "images", "delete", f"{starter}:{tag}"],
                          env=env, input="y\n", capture_output=True, text=True, timeout=300)
    if done.returncode != 0:
        raise ws.StepFailed(f"the image {starter}:{tag} was not deleted: {done.stderr.strip()[-300:]}")
    say(f"cleanup: image {starter}:{tag} deleted")


def job_seconds(cmd, job):
    """[(execution, seconds)] of a Cloud Run job's executions that finished."""
    listed = json.loads(cmd.gcloud("run", "jobs", "executions", "list", f"--job={job}", f"--region={cmd.args.region}",
                                   "--format=json", what=f"the executions of {job}") or "[]")
    out = []
    for e in listed:
        st = e.get("status") or {}
        if st.get("startTime") and st.get("completionTime"):
            out.append((e["metadata"]["name"], (_at(st["completionTime"]) - _at(st["startTime"])).total_seconds()))
    return out


def main(argv=None):
    import matchday_command as mc
    import matchday_isolation as iso
    import watcher_deploy as wd

    mc.unbuffered_output()
    signal.signal(signal.SIGTERM, lambda signum, frame: sys.exit("switch-rehearsal: interrupted (SIGTERM)"))
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--day", required=True)
    ap.add_argument("--project", required=True)
    ap.add_argument("--region", required=True)
    ap.add_argument("--production-service", required=True)
    ap.add_argument("--cf-api", default=iso.CF_API)
    ap.add_argument("--s3", required=True)
    ap.add_argument("--commit")
    ap.add_argument("--handover-commit")
    ap.add_argument("--without-play-at", default="",
                    help="a day without play: the rehearsal clock held at this UTC time, outside every watch window")
    ap.add_argument("--end", action="store_true",
                    help="only the end of a run that stopped before its own: the tick put back, the parts removed")
    ap.add_argument("--tags", default="", help="with --end: the watcher image tags the stopped run pushed, comma-separated")
    a = ap.parse_args(argv)
    say = print
    if a.end:
        return end_only(a, iso.settings(), say)
    release_a, release_b = releases(a.commit, a.handover_commit)
    s = iso.settings()
    started = datetime.now(timezone.utc)
    say(f"switch-rehearsal: start {pacific(started)}; watcher {release_a[:12]}, hand-over to {release_b[:12]}")
    args = argparse.Namespace(day=a.day, pipeline="watcher-cloudflare", project=a.project, region=a.region,
                              production_service=a.production_service, production_bucket="statbotics-staging-site",
                              watcher_commit=release_a, short=None)
    cmd = mc.Command(args, s, iso.subprocess_call, lambda: datetime.now(timezone.utc))
    work = Path(tempfile.mkdtemp(prefix="switch-rehearsal-"))
    tags_before = registry_tags(s["MATCHDAY_STARTER"])
    core, jobs_made, ok = None, [], False
    try:
        # ---- 1. prepare
        say(f"switch-rehearsal: prepare {pacific(datetime.now(timezone.utc))}")
        for step in (mc.step_checks, mc.step_isolation, mc.step_plan):
            step(cmd)
        if a.without_play_at:
            # A day without play, production's case for the switch: the rehearsal clock held for
            # the whole run at a moment outside every watch window, so the tick publishes and the
            # watcher computes that same moment.
            cmd.cfg.update(plan_text=held_at(cmd.cfg["plan_text"], _at(a.without_play_at)))
            say(f"switch-rehearsal: a day without play, the rehearsal clock held at {a.without_play_at}")
        mc.step_deploy(cmd)
        ref_b = mc.build_watcher_image(cmd, release_b)
        mc.step_read_back(cmd)
        cfg = cmd.cfg
        # ---- 2. tick
        say(f"switch-rehearsal: tick {pacific(datetime.now(timezone.utc))}")
        cmd.deploy_sh("matchday-watcher-stop")
        cmd.deploy_sh("watcher-remove")
        cmd.deploy_sh("matchday-holder", HOLDER="none")
        cmd.execute(s["MATCHDAY_SETUP_JOB"], *mc.setup_args(s, dict(cfg, pipeline="google")))
        cmd.execute(s["MATCHDAY_FILL_JOB"], *mc.EMPTY_ARGS)
        cmd.execute(s["MATCHDAY_CONDUCTOR_JOB"], *mc.conductor_morning_args(cfg))
        cmd.execute(s["MATCHDAY_FILL_JOB"], *mc.FILL_ARGS)
        # ---- the clock: production's never stands still, and a watcher writes the files that
        # follow it every cycle; held, a watcher over equal data writes nothing and no index.
        # The parts are deployed again with the plan's clock moving from CLOCK_START_S ahead:
        # the first cycle then comes before the day's first score (30 minutes of the
        # rehearsal's clock, 10 at its fast rate), over the tick's data.
        if not a.without_play_at:
            start = (datetime.now(timezone.utc) + timedelta(seconds=CLOCK_START_S)).replace(second=0, microsecond=0)
            cfg.update(plan_text=mc.with_start(cfg["plan_text"], start))
            mc.deploy_parts(cmd)
            mc.step_read_back(cmd)
            say(f"switch-rehearsal: the rehearsal clock moves from {pacific(start)}")
        # ---- the switch's operations under the rehearsal's names
        jobs_made = [s["MATCHDAY_ADOPT_JOB"], s["MATCHDAY_RETURN_JOB"]]
        core = rehearsal_core(a, cmd, s, work, release_a, release_b, cfg["watcher_image"], ref_b, say, started)
        sampling = threading.Event()

        def sampler():
            while not sampling.wait(10):
                core.sample()
        threading.Thread(target=sampler, daemon=True).start()
        try:
            core.run()
        finally:
            sampling.set()
        ok = core.report()
    except (mc.Stop, ws.Refused, ws.PutBack, ws.StepFailed, wd.Refused, writer_state.BadRecord, writer_state.BadMove,
            writer_state.Lost) as e:
        if core is not None:
            core.report()
        sys.exit(f"switch-rehearsal: stopped: {type(e).__name__}: {e}")
    finally:
        try:
            cleanup(cmd, core, jobs_made, tags_before, s, say)
        finally:
            say(f"switch-rehearsal: end {pacific(datetime.now(timezone.utc))}, {'passed' if ok else 'FAILED'}")
    return 0 if ok else 1


def rehearsal_core(a, cmd, s, work, release_a, release_b, ref_a, ref_b, say, started):
    """The switch's operations under the rehearsal's names (`CloudOps` over the rehearsal's
    private bucket) and the `Rehearsal` that drives them, from the command's settings; the
    watchers' cycle lines are read from `started`, the run's start."""
    import matchday_command as mc
    import watcher_deploy as wd

    cfg = cmd.cfg
    (work / "a.ref").write_text(ref_a + "\n")
    (work / "b.ref").write_text(ref_b + "\n")
    rehearsal = {"CURRENT_SEASON": str(cfg["season"]), "CLOCK_PLAN": cfg["plan_text"],
                 "TBA_URL": cfg["stand_in_url"] + "/api/v3/", "WITHOUT_PLAY": mc.without_play(cfg),
                 "SEASON_WIDE_FIELDS": s["MATCHDAY_SEASON_WIDE_FIELDS"]}
    (work / "rehearsal.json").write_text(json.dumps(rehearsal))
    job_env, job_secrets = mc.pipeline_settings(cmd.revision, s, dict(cfg, watcher_writes=True))
    limits = mc.revision_container(cmd.revision)["resources"]["limits"]
    sa = ws.parser(required=False).parse_args(switch_argv(
        s, cf_api=a.cf_api, s3=a.s3, release=release_a, season=cfg["season"], project=a.project,
        region=a.region, image=cfg["image"], job_env=job_env, job_secrets=job_secrets,
        job_memory=limits["memory"], image_file=str(work / "a.ref"), rehearsal_file=str(work / "rehearsal.json")))
    api = r2_api.from_environment(sa.bucket, sa.api, sa.s3)
    site = r2_api.from_environment(s["MATCHDAY_R2_BUCKET"], sa.api, sa.s3)
    ops = ws.CloudOps(sa, api)

    def deploy(release):
        b = argparse.Namespace(**dict(vars(sa), release=release, image_file=str(work / "b.ref")))
        wd.deploy(wd.Config.from_args(b), api)

    def handover(release):
        import handover_check

        return handover_check.check(api, release, writer_state.BOUNDS["HANDOVER_CHECK_S"], READ_S,
                                    lambda: wd.present(wd.cloudflare(sa.api), sa.starter, "rehearsal"))

    return Rehearsal(api, site, ops, release_a, release_b, lambda r: cycle_lines(ops, r, started), deploy, handover,
                     lambda: next_tick(api, cfg["pipeline_url"], say=say), say=say, curr_year=cfg["season"],
                     without_play=bool(getattr(a, "without_play_at", None)))


def end_only(a, s, say):
    """`--end`: the end of a run that stopped before its own (the network lost, the process
    killed): the plan computed as a run computes it, the clock the rehearsal pipeline runs now,
    then `cleanup` with the run's own image tags named (`--tags`), deploying nothing."""
    import matchday_command as mc
    import matchday_isolation as iso

    release_a, release_b = releases(a.commit, a.handover_commit)
    args = argparse.Namespace(day=a.day, pipeline="watcher-cloudflare", project=a.project, region=a.region,
                              production_service=a.production_service, production_bucket="statbotics-staging-site",
                              watcher_commit=release_a, short=None)
    cmd = mc.Command(args, s, iso.subprocess_call, lambda: datetime.now(timezone.utc))
    mc.step_checks(cmd)
    mc.step_plan(cmd)
    cfg = cmd.cfg
    number = cmd.gcloud("projects", "describe", a.project, "--format=value(projectNumber)").strip()
    cfg["project_number"] = number
    cfg["pipeline_url"] = mc.pipeline_url(s, cfg)
    cfg["stand_in_url"] = cmd.service_url(s["MATCHDAY_STAND_IN_SERVICE"])
    service = json.loads(cmd.gcloud("run", "services", "describe", s["MATCHDAY_PIPELINE_SERVICE"],
                                    f"--region={a.region}", "--format=json"))
    revision = json.loads(cmd.gcloud("run", "revisions", "describe", service["status"]["latestReadyRevisionName"],
                                     f"--region={a.region}", "--format=json"))
    plain, _ = mc.revision_settings(revision)
    cfg["plan_text"] = plain["CLOCK_PLAN"]
    say(f"switch-rehearsal: end only; the rehearsal pipeline's clock plan starts {json.loads(cfg['plan_text'])['start_wall']}")
    work = Path(tempfile.mkdtemp(prefix="switch-rehearsal-end-"))
    core = rehearsal_core(a, cmd, s, work, release_a, release_b, "none", "none", say,
                          datetime.now(timezone.utc))
    tags = set(a.tags.split(",")) if a.tags else set()
    cleanup(cmd, core, [s["MATCHDAY_ADOPT_JOB"], s["MATCHDAY_RETURN_JOB"]], registry_tags(s["MATCHDAY_STARTER"]) - tags,
            s, say)
    say(f"switch-rehearsal: end only done {pacific(datetime.now(timezone.utc))}")
    return 0


def cleanup(cmd, core, jobs_made, tags_before, s, say):
    """What the run made, removed: the tick put back if needed, the stand-in scaled to zero, the
    jobs' times read and the two jobs deleted, the images this run pushed deleted. Each is tried
    even when one before it raised; what raised then ends the command."""
    steps = [lambda: cancel_running(cmd, [s["MATCHDAY_SETUP_JOB"], s["MATCHDAY_FILL_JOB"], s["MATCHDAY_CONDUCTOR_JOB"]]
                                    + jobs_made, say)]
    if core is not None:
        steps.append(core.put_back)
    steps.append(lambda: mc_scale_down(cmd))
    for job in jobs_made:
        steps.append(lambda job=job: delete_job(cmd, job, say))
    for job in (s["MATCHDAY_SETUP_JOB"], s["MATCHDAY_FILL_JOB"], s["MATCHDAY_CONDUCTOR_JOB"]):
        steps.append(lambda job=job: say_times(cmd, job, say))
    steps.append(lambda: [delete_tag(s["MATCHDAY_STARTER"], t, say)
                          for t in sorted(registry_tags(s["MATCHDAY_STARTER"]) - tags_before)])
    each(steps)


def each(steps):
    """Every step called, in order, the later ones also when an earlier one raised."""
    if not steps:
        return
    try:
        steps[0]()
    finally:
        each(steps[1:])


def cancel_running(cmd, jobs, say):
    """Every running execution of `jobs` cancelled: a run stopped part way leaves none running. A
    job that does not exist (the adoption's before the switch made it) has none."""
    for job in jobs:
        code, _, _ = cmd.call(["gcloud", f"--project={cmd.args.project}", "run", "jobs", "describe", job,
                               f"--region={cmd.args.region}"], None)
        if code != 0:
            continue
        listed = json.loads(cmd.gcloud("run", "jobs", "executions", "list", f"--job={job}", f"--region={cmd.args.region}",
                                       "--format=json", what=f"the executions of {job}") or "[]")
        for e in listed:
            if not (e.get("status") or {}).get("completionTime"):
                name = e["metadata"]["name"]
                cmd.gcloud("run", "jobs", "executions", "cancel", name, f"--region={cmd.args.region}", "--quiet",
                           what=f"the cancel of {name}")
                say(f"cleanup: execution {name} cancelled")


def mc_scale_down(cmd):
    import matchday_command as mc

    mc.scale_down(cmd)


def say_times(cmd, job, say):
    for name, seconds in job_seconds(cmd, job):
        say(f"cost: {name} ran {seconds:.0f} s")


def delete_job(cmd, job, say):
    say_times(cmd, job, say)
    code, _, err = cmd.call(["gcloud", f"--project={cmd.args.project}", "run", "jobs", "describe", job,
                             f"--region={cmd.args.region}"], None)
    if code != 0:
        say(f"cleanup: job {job} absent")
        return
    cmd.gcloud("run", "jobs", "delete", job, f"--region={cmd.args.region}", "--quiet", what=f"the deletion of {job}")
    say(f"cleanup: job {job} deleted")


if __name__ == "__main__":
    sys.exit(main())

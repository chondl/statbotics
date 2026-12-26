"""The contained rehearsal of a watcher run (the watcher plan's unit 5, "Done when"): the
conductor, the stand-in with its posting scenario, the setup's empty start and the report,
in one process on a clock the harness moves, judged by the watcher's rules: with
`--production` (production's past seasons) the real watcher, compared with the tick's publish
(`matchday.contained_real`); without, a stub watcher that follows the interface between the
watcher and the rehearsal.

  python -m matchday.contained_watcher --day DAY [--recording DIR] [--pipeline watcher] [--out DIR]
      [--fast] [--production DIR]

`tests/test_matchday_contained_watcher.py` runs the stub on the slice; `make matchday-local
DAY=2026-03-21 PIPELINE=watcher` runs the real watcher over the whole day on the shortened
plan (`--fast`), every line of the run in `run.log` beside `run.json`.

The parts:

- **The stand-in**: `timeline.answer` at the rehearsal clock's time, with the disturbances
  and the posting scenario of `matchday.plan.make_plan(..., watcher=True)` on the day's plan,
  or with `--fast` the suite's (`contained.fast_plan`: one real-pace hour, rate 6 elsewhere).
- **The stub watcher** (`StubWatcher`): every `WATCHER_CYCLE_S` it asks the stand-in for each
  event's matches and team list (team lists without an ETag); for each answer whose body
  changed it writes a line to `watcher/{year}/seen.jsonl`; for each event that changed it
  commits the rows that differ (its match rows, its event row with `num_teams`, a row per team
  event) to the stub row store, and writes the event's file (`event/{key}`, zlib JSON, the
  shape of the pipeline's: `event`, `matches` with `result`, `team_events`), the index
  `manifest.bin` naming it, and its live copy while the event is in the live set; each row and
  file goes to `watcher/{year}/written.jsonl` with its time. On a start it rebuilds for
  `REBUILD_S` before it may write, then asks every path afresh. It computes no rating: it
  stands for the interface, not the watcher's results.
- **The stopped stretch and the restart**: the conductor's controls (`StubControl`). With
  `watcher` the stub is stopped through the stretch, as a Cloud Run job with no starter is.
  With `watcher-cloudflare` a stand-in starter asks the same paths every cycle while it is
  stopped and starts it on a change; it stops again once a cycle writes nothing.
- **The API, the row store's meta and the edge**: `ContainedHttp`, answering the conductor's
  requests from the stub row store (`/v3/match/{key}`, `/v3/team_events?event=`,
  `/v3/matches?event=`, `/_row-store/main/meta`) and the stub's site bucket (the data
  address); the stand-in's list of unrecorded paths is empty.
- **The observations**: a `tests/fake_gcs.py` bucket as the inputs bucket; after the day,
  `matchday.watcher_lines.copy` copies the watcher's two files there, and
  `matchday.report.read_inputs` and `judge` give the report. There is no row store
  comparison (no tables: the stub keeps none), so rule 4 has no verdict, and the client load
  is the change watches alone, too few answers for rule 2.
- **The comparison with the tick** (the plan's Verification, `equivalence: 16 points equal`):
  the moments are `comparison_points`, every whole hour of the day and its end; the stub
  computes no rating, so it is compared at none of them; the real watcher is compared at
  each (`contained_real.Comparison`), and the record carries each comparison, the line
  `equivalence: …`, each cycle's figures and the memory.

The record (`run.json` in `--out`, or the returned dict): the report's lines and each rule's
state, the private bucket's keys after the setup's empty start, the controls, the counts of
changes, seen and written lines, and the run's seconds.
"""
import argparse
import hashlib
import json
import os
import resource
import sys
import tempfile
import threading
import time
import zlib
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Tuple
from urllib.parse import parse_qs, urlsplit

from matchday import observations as obs
from matchday.conductor import Answer, Conductor, Config, WatcherRun
from matchday.load.changes import FileReader, edge_get
from matchday.recording import Recording
from matchday.stand_in import timeline
from src.watcher import journal

START_WALL = datetime(2027, 1, 5, 16, 0, tzinfo=timezone.utc)
ADDRESS = "api-matchday.contained.invalid"
DATA_ADDRESS = "data-matchday.contained.invalid"
STAND_IN = "http://stand-in.contained.invalid"
TOKEN = "contained-row-store-token"
RUN = "2026-03-21-contained-watcher"
# The stub's settings, as the watcher's (`WATCHER_CYCLE_S`), and what it takes to rebuild
# on a start and to send and upload a cycle's writes.
WATCHER_CYCLE_S = 30.0
REBUILD_S = 60.0
SEND_S = 2.0
UPLOAD_S = 5.0
# The live set's window around an event's dates (`src/site/freshness.py`).
LIVE_BEFORE = timedelta(hours=14)
LIVE_AFTER = timedelta(hours=84)
NEAR_DAYS = 7  # `WATCHER_NEAR_DAYS`
LOCAL_ROOT = Path.home() / ".cache" / "statbotics-matchday"
BACKEND_DIR = Path(__file__).resolve().parent.parent
# The conductor's stop reason at a short plan's planned end (`run`, `short_held`).
SHORT_END = "the short measurement's end"


def zjson(data: Any) -> bytes:
    return zlib.compress(json.dumps(data, separators=(",", ":"), sort_keys=True).encode("utf-8"))


def iso(s: float) -> str:
    t = datetime.fromtimestamp(s, timezone.utc)
    return t.strftime("%Y-%m-%dT%H:%M:%S.") + f"{t.microsecond // 1000:03d}Z"


def comparison_points(plan: Any) -> List[datetime]:
    """The moments (rehearsal times) at which the whole-day run compares the watcher's rows
    and prepared files with the tick's whole-season publish of the same answers (the plan's
    Verification, `equivalence: 16 points equal`): every whole hour inside the day's window,
    and its end. On 2026-03-21 (05:10 to 20:49 PT): 15 hours and the end, 16."""
    first = plan.start.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
    points = []
    while first < plan.end:
        points.append(first)
        first += timedelta(hours=1)
    return points + [plan.end]


# --- the clock -----------------------------------------------------------------------------


class SteppedClock:
    """The conductor's clock, moved by its waits; each wait first runs every periodic task
    due before the wait ends (the stub watcher's cycles), in time order."""

    def __init__(self, start_s: float) -> None:
        self.now = start_s
        self.tasks: List[List[Any]] = []  # [next_s, every_s, fn]

    def every(self, start_s: float, every_s: float, fn: Any) -> None:
        self.tasks.append([start_s, every_s, fn])

    def now_s(self) -> float:
        return self.now

    def wait(self, seconds: float, wake: threading.Event) -> None:
        until = self.now + max(0.0, seconds)
        while True:
            due = min(self.tasks, key=lambda t: t[0], default=None)
            if due is None or due[0] > until:
                break
            self.now = max(self.now, due[0])
            due[0] += due[1]
            due[2](self.now)
        self.now = until
        wake.clear()


# --- the stub row store and watcher --------------------------------------------------------


@dataclass
class StubRowStore:
    """Rows by `{table}/{key}` (each its answer's bytes and the event it is of) and the meta
    the conductor reads: the publish in force, the one writing, and the last commit's time."""

    rows: Dict[str, Tuple[bytes, str]] = field(default_factory=dict)
    in_force: int = 0
    committed_at: Optional[str] = None

    def publish(self, rows: Dict[str, Tuple[bytes, str]], at_s: float) -> None:
        self.rows.update(rows)
        self.in_force += 1
        self.committed_at = iso(at_s)

    def meta(self) -> Dict[str, Any]:
        return {"in_force": self.in_force, "writing": None, "committed_at": self.committed_at}

    def listed(self, table: str, event: str) -> List[Any]:
        return [json.loads(body) for name, (body, of) in sorted(self.rows.items())
                if name.startswith(table + "/") and of == event]


class StubWatcher:
    """The interface's stand-in for the watcher (module docstring)."""

    def __init__(self, rec: Recording, dist: Any, plan: Any, site: Any, private: Any, store: StubRowStore,
                 starter: bool) -> None:
        from src.clock import rehearsal_time

        self.rec, self.dist, self.plan = rec, dist, plan
        self.site, self.private, self.store = site, private, store
        self.rehearsal_time = rehearsal_time
        self.season = rec.manifest.season
        self.events = {e["key"]: e for e in rec.json(f"events/{self.season}")}
        # The events of the watcher's 30 s tier on the day: playing, starting within
        # `WATCHER_NEAR_DAYS`, or ended and not yet settled.
        day = plan.start.date()
        near = sorted(k for k, e in self.events.items()
                      if date.fromisoformat(e["start_date"]) <= day + timedelta(days=NEAR_DAYS)
                      and datetime.fromisoformat(e["end_date"]).replace(tzinfo=timezone.utc) + LIVE_AFTER >= plan.start)
        self.paths = [f"event/{k}/{tail}" for k in near for tail in ("matches", "teams/simple")]
        self.held: Dict[str, bytes] = {}  # each path's last answer the watcher read
        self.digests: Dict[str, str] = {}
        self.index: Dict[str, str] = {}
        self.files: Dict[str, str] = {}  # each file's digest last written
        self.seen: List[str] = []
        self.written: List[str] = []
        # How many lines of each are in parts already.
        self.seen_parted = [0]
        self.written_parted = [0]
        self.running = True
        self.ready_at = 0.0
        self.starter = starter
        self.stretch = False  # inside the stopped stretch (the starter's calendar: no play)
        self.cycles = 0

    def _calendar_ms(self, wall_s: float) -> int:
        """A stamp of the watcher's lines: the calendar clock at the wall time `wall_s`, as the
        watcher stamps them (`src.clock.now_ms`)."""
        return int(self.rehearsal_time(self.plan, datetime.fromtimestamp(wall_s, timezone.utc)).timestamp() * 1000)

    # -- control

    def stop(self, now: float) -> None:
        self.running = False

    def start(self, now: float) -> None:
        if not self.running:
            self.running = True
            self.ready_at = now + REBUILD_S
            self.digests = {}  # the rebuild asks every path afresh

    # -- a cycle

    def _ask(self, now: float) -> Dict[str, bytes]:
        at = self.rehearsal_time(self.plan, datetime.fromtimestamp(now, timezone.utc))
        out = {}
        for path in self.paths:
            got = timeline.answer(self.rec, path, at, self.dist)
            if got is None:
                raise ValueError(f"stub watcher: the recording holds no {path}")
            if not got.no_answer:
                out[path] = got.body
        return out

    def cycle(self, now: float) -> None:
        self.cycles += 1
        if not self.running:
            if self.starter and self.stretch:
                # The starter asks while the watcher is stopped and starts it on a change.
                answers = self._ask(now)
                if any(hashlib.sha256(b).hexdigest() != self.digests.get(p) for p, b in answers.items()):
                    self.start(now)
            return
        if now < self.ready_at:
            return
        answers = self._ask(now)
        changed = set()
        for path, body in answers.items():
            digest = hashlib.sha256(body).hexdigest()
            if digest != self.digests.get(path):
                self.digests[path] = digest
                self.held[path] = body
                self.seen.append(json.dumps({"path": path, "seen_ms": self._calendar_ms(now)}))
                changed.add(path.split("/")[1])
        wrote = self._write(sorted(changed), now)
        if wrote:
            # This cycle's new lines, a part of their own (src/watcher/journal.py).
            at_ms = int(now * 1000)
            for name, lines, done in ((journal.SEEN, self.seen, self.seen_parted),
                                      (journal.WRITTEN, self.written, self.written_parted)):
                if len(lines) > done[0]:
                    part = ("\n".join(lines[done[0]:]) + "\n").encode()
                    self.private.put(journal.part_key(self.season, name, at_ms, self.cycles), part, "no-store")
                    done[0] = len(lines)
        elif self.starter and self.stretch:
            self.running = False  # its answers' changes are written: the starter stops it again

    def _event(self, event: str) -> Tuple[Dict[str, Tuple[bytes, str]], Dict[str, Any]]:
        matches = json.loads(self.held.get(f"event/{event}/matches", b"[]"))
        teams = json.loads(self.held.get(f"event/{event}/teams/simple", b"[]"))

        def score(m: Dict[str, Any], side: str) -> Optional[int]:
            s = m["alliances"][side]["score"]
            return None if s == -1 else s

        match_rows = [{"key": m["key"], "event": event,
                       "result": {"red_score": score(m, "red"), "blue_score": score(m, "blue")}} for m in matches]
        team_events = [{"team": t["team_number"], "event": event} for t in teams]
        head = {"key": event, "num_teams": len(teams)}
        rows = {f"matches/{r['key']}": (json.dumps(r, sort_keys=True).encode(), event) for r in match_rows}
        rows.update({f"team_events/{t['team']}-{event}": (json.dumps(t, sort_keys=True).encode(), event)
                     for t in team_events})
        rows[f"events/{event}"] = (json.dumps(head, sort_keys=True).encode(), event)
        return rows, {"event": head, "matches": match_rows, "team_events": team_events}

    def _live(self, event: str, now: float) -> bool:
        at = self.rehearsal_time(self.plan, datetime.fromtimestamp(now, timezone.utc))
        e = self.events[event]
        start = datetime.fromisoformat(e["start_date"]).replace(tzinfo=timezone.utc)
        end = datetime.fromisoformat(e["end_date"]).replace(tzinfo=timezone.utc)
        return start - LIVE_BEFORE <= at <= end + LIVE_AFTER

    def _write(self, events: List[str], now: float) -> bool:
        rows: Dict[str, Tuple[bytes, str]] = {}
        files: Dict[str, bytes] = {}
        for event in events:
            event_rows, data = self._event(event)
            rows.update({k: v for k, v in event_rows.items() if self.store.rows.get(k) != v})
            body = zjson(data)
            digest = hashlib.sha256(body).hexdigest()[:12]
            if self.files.get(f"event/{event}") != digest:
                files[event] = body
                self.files[f"event/{event}"] = digest
        if rows:
            self.store.publish(rows, now + SEND_S)
            self.written += [json.dumps({"row": name, "committed_ms": self._calendar_ms(now + SEND_S)})
                             for name in sorted(rows)]
        if files:
            for event, body in files.items():
                version = f"v2/event/{event}.{hashlib.sha256(body).hexdigest()[:12]}"
                self.site.put(f"{version}.bin", body, "public, max-age=31536000, immutable")
                self.index[f"event/{event}"] = version
                if self._live(event, now):
                    self.site.put(f"live/event/{event}.bin", body, "public, max-age=60")
            self.site.put("manifest.bin", zjson({"schema": 2, "blobs": self.index, "team_parts": {}}),
                          "public, max-age=60")
            self.written += [json.dumps({"path": f"event/{event}", "purged_ms": self._calendar_ms(now + UPLOAD_S)})
                             for event in sorted(files)]
        return bool(rows or files)


class StubControl:
    """The conductor's controls on the stub: `stop` and `start` around the stretch (with a
    starter, the stretch is its calendar's), `restart` a stop and a start."""

    def __init__(self, watcher: StubWatcher, clock: SteppedClock) -> None:
        self.watcher, self.clock = watcher, clock

    def __call__(self, action: str) -> Tuple[Optional[int], str]:
        now = self.clock.now_s()
        w = self.watcher
        if action == "stop":
            w.stretch = True
            w.stop(now)
        elif action == "start":
            w.stretch = False
            w.start(now)
        else:
            w.stop(now)
            w.start(now)
        return 200, f"stub watcher {action}"


# --- the HTTP the conductor sees -------------------------------------------------------------


class ContainedHttp:
    def __init__(self, store: StubRowStore, site: Any) -> None:
        self.store, self.site = store, site

    @staticmethod
    def _json(data: Any, status: int = 200) -> Answer:
        return Answer(status, {"content-type": "application/json"}, json.dumps(data).encode(), 0.0)

    def __call__(self, method: str, url: str, headers: Mapping[str, str], timeout: float) -> Answer:
        parts = urlsplit(url)
        query = {k: v[-1] for k, v in parse_qs(parts.query).items()}
        if url == f"{STAND_IN}/_stand-in/unrecorded":
            return self._json([])
        if parts.netloc == DATA_ADDRESS:
            body = self.site.get(parts.path.lstrip("/"))
            return Answer(200, {}, body, 0.0) if body is not None else Answer(404, {}, b"", 0.0)
        if parts.netloc != ADDRESS:
            raise ValueError(f"contained watcher: {url} is outside the rehearsal")
        if parts.path == "/_row-store/main/meta":
            return self._json(self.store.meta())
        if parts.path.startswith("/v3/match/"):
            row = self.store.rows.get(f"matches/{parts.path[len('/v3/match/'):]}")
            return self._json({"detail": "Not Found"}, 404) if row is None else Answer(
                200, {"content-type": "application/json", "x-row-store-rows-read": "1"}, row[0], 0.0)
        if parts.path in ("/v3/team_events", "/v3/matches"):
            return self._json(self.store.listed(parts.path[len("/v3/"):], query["event"]))
        raise ValueError(f"contained watcher: no route for {url}")


# --- the run -------------------------------------------------------------------------------


def plan_and_disturbances(rec: Recording, day: date, fast: bool, short: Optional[str] = None) -> Tuple[Any, Any]:
    """The run's plan (the day's own, with `fast` the suite's, with `short` a short plan,
    `matchday.plan.short_segments`) and its disturbances with the posting scenario; the same
    for the same day, so the comparison's processes make them again."""
    from matchday import contained, plan as mp

    if fast and short is not None:
        raise ValueError("--fast and --short are two different plans: give one")
    plan, dist = mp.make_plan(rec, day, START_WALL, watcher=True, short=short)
    if fast:
        plan = contained.fast_plan(plan)
    real_pace = mp.real_pace_hours(plan)
    return plan, timeline.Disturbances(dist.seed, dist.clump, dist.slow, dist.corrections,
                                       mp.draw_postings(rec, day, dist.seed, real_pace))


def quiet() -> Any:
    """No clump, no slow hour, no correction, no posting (the week-1 scenario)."""
    far = datetime(2000, 1, 1, tzinfo=timezone.utc)
    return timeline.Disturbances(seed=1, clump=timeline.Clump(far, far + timedelta(seconds=1), 60),
                                 slow=timeline.Slow(far, far + timedelta(seconds=1), 1, 1, 0.0),
                                 corrections=timeline.Corrections(0.0, 0))


def run(day: date, recording: str, pipeline: str, fast: bool, production: Optional[str] = None,
        log: Any = print, out: Optional[Path] = None, short: Optional[str] = None) -> Dict[str, Any]:
    """One contained watcher run; `fast` the suite's plan (`contained.fast_plan`), else the
    day's own. With `production` (production's past seasons, `make matchday-fetch`'s folder)
    the real watcher (`matchday.contained_real`), compared with the tick's publish at
    `comparison_points`; without, the stub."""
    from matchday import plan as mp, report as rp, watcher_lines
    from src.clock import wall_time
    from src.google.site_store import FakeMirror
    from tests.fake_gcs import FakeBucket

    started = time.monotonic()
    rec = Recording.open(recording)
    season = rec.manifest.season
    plan, dist = plan_and_disturbances(rec, day, fast, short)
    real_pace = mp.real_pace_hours(plan)
    stopped, restart = mp.watcher_stretches(real_pace)

    clock = SteppedClock(START_WALL.timestamp() - 60)
    real_parts: Optional[Dict[str, Any]] = None
    if production is None:
        site, private = FakeMirror(), FakeMirror()
        rehearsal = FakeBucket()
        empty_start(site, private, rehearsal, season, [])
    else:
        if pipeline != "watcher":
            raise ValueError("the real watcher runs as the plain process (--pipeline watcher): no starter runs here")
        if out is None:
            raise ValueError("the real watcher's run saves its moments for the comparison: give out")
        real_parts = real_setup(rec, plan, dist, Path(production), clock, out / "points", log)
        site, private = real_parts["site"], real_parts["private"]
    after_setup = [k for k, _ in private.list("")] + [k for k, _ in site.list("")]

    if real_parts is None:
        store: Any = StubRowStore()
        watcher: Any = StubWatcher(rec, dist, plan, site, private, store, starter=pipeline == "watcher-cloudflare")
    else:
        from matchday import contained_real as cr

        store = cr.RowView(real_parts["row_store"].stores["main"])
        watcher = real_parts["watcher"]
        watcher.start(clock.now_s())
    clock.every(START_WALL.timestamp() - 60, WATCHER_CYCLE_S, watcher.cycle)
    http = ContainedHttp(store, site)
    if pipeline == "watcher":
        # With no starter to purge, the files are read at the bucket (`site_store.mirror_get`'s rule).
        files = FileReader(lambda name: site.get(name + ".bin"), "bucket")
    else:
        files = FileReader(edge_get(http, DATA_ADDRESS, "contained", 10.0), "edge")
    window = timeline.day_window(rec, day)
    cfg = Config(run=RUN, day=day, address=ADDRESS, pipeline=pipeline, pipeline_url="", stand_in=STAND_IN,
                 plan=plan, plan_json=json.loads(mp.plan_json(plan)),
                 disturbances_json=json.loads(timeline.dump_disturbances(dist)), window=window,
                 real_pace=real_pace, release="contained", traffic_file="none", multiplier=0,
                 row_store_token=TOKEN,
                 watcher=WatcherRun(tuple(timeline.posting_appearances(dist)), stopped, restart, files,
                                    StubControl(watcher, clock)))
    inputs = FakeBucket()
    conductor = Conductor(cfg, http=http, clock=clock, bucket=inputs, sources=[], threads=False)
    if short is not None:
        # The short measurement ends a few minutes after its real pace, as the real run is
        # ended there (DEPLOY.md §12, "The short measurement"): the conductor stops with this
        # reason, and the hold reads it as the planned end.
        conductor.at(wall_time(plan, real_pace[1]).timestamp() + mp.SHORT_AFTER.total_seconds(),
                     lambda: conductor.stop(SHORT_END))
    # The watcher cycles a minute before the plan's start, so it is ready when the day begins.
    clock.wait(60, threading.Event())
    status = conductor.run([], timeline.appearances(rec, day, dist), left_out_later_season=0)
    real_record: Dict[str, Any] = {}
    if real_parts is not None:
        real_record = real_finish(real_parts, clock, plan, status, log)

    copied = watcher_lines.copy(private, inputs, RUN, season)
    got = rp.read_inputs(inputs, RUN, lambda period: [])
    report = rp.judge(got, budget=False, pipeline=pipeline)
    if real_parts is not None:
        real_record["seen"] = len(got.seen) if isinstance(got.seen, list) else None
        real_record["written"] = len(got.written) if isinstance(got.written, list) else None
    return {
        "day": day.isoformat(), "pipeline": pipeline, "conductor": status, "stopped_reason": conductor.stopped,
        "copied": copied,
        "after_setup": sorted(after_setup),
        "stopped": [iso(wall_time(plan, t).timestamp()) for t in stopped],
        "restart": iso(wall_time(plan, restart).timestamp()),
        "postings": [{"kind": p.kind, "event": p.event, "at": iso(p.at.timestamp()), "stopped": p.stopped}
                     for p in timeline.posting_appearances(dist)],
        "changes": [obs_dict(c) for c in got.changes] if isinstance(got.changes, list) else None,
        "controls": [obs_dict(c) for c in got.controls] if isinstance(got.controls, list) else None,
        "seen": len(watcher.seen) if real_parts is None else real_record["seen"],
        "written": len(watcher.written) if real_parts is None else real_record["written"],
        "cycles": watcher.cycles,
        "comparison_points": [iso(t.timestamp()) for t in comparison_points(plan)],
        "report": report.lines, "states": {str(r): v.state for r, v in report.verdicts.items()},
        "failed": {str(r): v.failed for r, v in report.verdicts.items()},
        "short": {str(r): v.short for r, v in report.verdicts.items()},
        "seconds": round(time.monotonic() - started, 1),
        "watcher": "stub" if real_parts is None else "real",
        **({} if real_parts is None else {"real": real_record}),
    }


def empty_start(site: Any, private: Any, rehearsal: Any, season: int, keep: List[str]) -> None:
    """The empty start: the rehearsal's buckets as an earlier watcher run leaves them, then the
    setup's step 1 for a watcher run (`keep`: the rehearsal bucket's copy list)."""
    from matchday import setup

    site.bucket, private.bucket = setup.NAMES["site"], setup.NAMES["private"]
    rehearsal.name = setup.NAMES["rehearsal"]
    for name in (journal.part_key(season, journal.WRITTEN, 1, 1),
                 journal.part_key(season, journal.SEEN, 1, 1), "watcher/manifest.json",
                 f"state/row_store/main/{season}/matches.json", "state/row_store/main/owed.json",
                 "watcher/parquet/past/team_years.parquet", f"watcher/parquet/{season - 1}/team_years.parquet",
                 f"watcher/parquet/{season}/matches.parquet", "failures/watcher.json"):
        private.put(name, b"earlier run", "no-store")
    site.put("manifest.bin", zjson({"schema": 2, "blobs": {}, "team_parts": {}}), "public, max-age=60")
    setup.empty(setup.Buckets(rehearsal, site, private), keep, setup.watcher_kept(season))


def fakes(rec: Recording, plan: Any, dist: Any, production: Path, wall_s: Any, log: Any) -> Dict[str, Any]:
    """The settings in force (`main` applied them before any `src` module was imported), the
    calendar clock on `wall_s` and `plan`, the fakes mounted, and the setup job's buckets:
    production's past seasons copied into the rehearsal bucket, which the watcher's copy of
    them and the tick's comparison cycles read (as the rehearsal's pipeline)."""
    from matchday import contained
    from matchday import contained_real as cr
    from matchday import plan as mp
    from matchday import setup
    from src import clock as src_clock
    from src import failures
    from src.failures import sentry
    from src.google import parquet, site_store, snapshot, storage
    from src.row_store import client as rc
    import src.tba.main as tba_main

    season = rec.manifest.season
    # With no plan (the week-1 scenario) the calendar clock is the harness's wall clock.
    os.environ["CLOCK_PLAN"] = "" if plan is None else mp.plan_json(plan)
    src_clock._wall_s = wall_s
    events: List[Dict[str, Any]] = []
    sentry.RUN_LINE_SENDER = lambda line: None
    sentry.SENDER = events.append
    sentry.API_LINE_SENDER = lambda line: None
    failures.RETRY_WAIT_S = 0
    failures.MIN_WRITE_GAP_S = 0
    rc._sleep = lambda s: None

    files = contained.ObjectFiles(contained.objects_folder())
    site, private = site_store.FAKE, site_store.PRIVATE_FAKE
    # Shared with the watcher's upload process, which keeps the bucket as files in this folder.
    cr.share_site(site, cr.FolderObjects(files.folder / "site"))
    private.objects = contained.OnDisk(files)  # type: ignore[assignment]
    # The setup job: the empty start, then production's past seasons into the rehearsal bucket,
    # which the copy below and the tick's comparison cycles read (as the rehearsal's pipeline).
    google = contained.load_production(production, files)
    rehearsal = contained._asked_bucket(setup.NAMES["rehearsal"], files)
    empty_start(site, private, rehearsal, season, setup.copy_list(google, setup.FIRST_SEASON, season))
    setup.copy(google, rehearsal)
    for module in (storage, parquet, snapshot):
        module._bucket = lambda: rehearsal
    tba = cr.StandInTBA(rec, dist)
    tba_main.session.mount(tba_main.read_prefix, tba)
    log(f"contained watcher: setup done, {len(rehearsal.objects)} objects in the rehearsal bucket,"
        f" rss {cr.rss_mb():.0f} MB")
    return {"site": site, "private": private, "rehearsal": rehearsal, "files": files,
            "events": events, "tba": tba}


def real_setup(rec: Recording, plan: Any, dist: Any, production: Path, clock: SteppedClock, folder: Path,
               log: Any) -> Dict[str, Any]:
    """The real watcher's parts (`matchday.contained_real`'s docstring): the fakes, the row
    store, the reprocess job's copy of the past seasons made, the watcher's builder, the
    comparison's saved moments in `folder`."""
    from matchday import contained
    from matchday import contained_real as cr
    from src import failures
    from src.row_store import client as rc
    from src.watcher import seed_copy
    from src.watcher import store as watcher_store
    from src.watcher.__main__ import build
    from src.watcher.config import GRANT_NONE, Settings
    from src.google import site_store
    from src.watcher.uploads import Uploads

    season = rec.manifest.season
    parts = fakes(rec, plan, dist, production, clock.now_s, log)
    rows = cr.row_store(season, lambda: iso(clock.now_s()), contained.ROW_STORE_TOKEN)

    def row_store_session() -> Any:
        import requests

        s = requests.Session()
        s.mount(contained.ROW_STORE_URL, rows.adapter())
        return s

    rc.new_session = row_store_session

    # The reprocess job's copy of the past seasons, as production makes it before the day.
    with failures.run("job-reprocess", long=True):
        index = seed_copy.pipeline_index()
        seed_copy.copy_past_seasons(index)
        seed_copy.copy_past_inputs(index)

    folder.mkdir(parents=True, exist_ok=True)
    comparison = cr.Comparison(rows, season, [] if plan is None else comparison_points(plan), plan, folder, log)
    figures = cr.Figures()
    site_folder = str(parts["files"].folder / "site")

    def make() -> Any:
        """The watcher as `python -m src.watcher` builds the plain process (`build`), its
        upload process keeping the site bucket in the folder this process reads it from."""
        w = build(Settings(grant=GRANT_NONE), watcher_store, "contained")
        uploads = Uploads(w.files.uploads.workers, separate=True, folder=site_folder)
        put = uploads.put

        def put_noted(jobs: Any) -> Any:
            answer = put(jobs)
            # A put of `key` writes the object `site_store.r2_key(key)` (`mirror_put`).
            parts["site"].objects.noted([site_store.r2_key(k) for k in answer["written"]])
            return answer

        uploads.put = put_noted  # type: ignore[assignment]
        w.files.uploads = uploads
        return w

    watcher = cr.RealWatcher(make, figures, parts["tba"], comparison.due, log)
    log(f"contained watcher: the copy made from {production}; rss {cr.rss_mb():.0f} MB")
    return {**parts, "row_store": rows, "comparison": comparison, "figures": figures, "watcher": watcher}


def real_finish(parts: Dict[str, Any], clock: SteppedClock, plan: Any, status: int, log: Any) -> Dict[str, Any]:
    """The day's end: one more cycle at the plan's end, its moment saved for the comparison,
    the watcher stopped; the record of the real watcher's figures."""
    from matchday import contained_real as cr
    from src.clock import rehearsal_time

    watcher, comparison, figures = parts["watcher"], parts["comparison"], parts["figures"]
    end = rehearsal_time(plan, datetime.fromtimestamp(clock.now_s(), timezone.utc))
    if watcher.running:
        watcher.cycle(clock.now_s())
        if end >= plan.end:
            comparison.save(watcher.w, comparison.points[comparison.done:], end, clock.now_s())
    watcher.finish()
    table = cr.cycle_table([figures.cycles[n] for n in sorted(figures.cycles)])
    for name, values in table.items():
        log(f"cycles {name}: {values}")
    season_file = cr.season_file_line([figures.cycles[n] for n in sorted(figures.cycles)])
    log(season_file)
    volume, over_bound = cr.volume_line([figures.cycles[n] for n in sorted(figures.cycles)])
    log(volume)
    for line in over_bound:
        log(f"volume: past the purge bound: {line}")
    titles: Dict[str, int] = {}
    for e in parts["events"]:
        title = str(e.get("message") or e.get("title") or e.get("exception") or e)[:160]
        titles[title] = titles.get(title, 0) + 1
    return {
        "equivalence": "not compared yet: run --compare", "season_figures": "not compared yet: run --compare",
        "season_file": season_file, "volume": volume, "over_purge_bound": over_bound, "saved": comparison.saved, "points": len(comparison.points), "table": table,
        "cycles": [figures.cycles[n] for n in sorted(figures.cycles)],
        "rebuild_s": figures.rebuilds, "rss_after_cycles_mb": round(max(figures.rss), 1) if figures.rss else None,
        "peak_mb": round(cr.peak_mb(), 1), "stand_in_asks": parts["tba"].asks,
        "uploads_peak_mb": round(resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss / 1024, 1),
        "uploads_cpu_s": round(resource.getrusage(resource.RUSAGE_CHILDREN).ru_utime
                               + resource.getrusage(resource.RUSAGE_CHILDREN).ru_stime, 1),
        "watcher_cpu_s": round(resource.getrusage(resource.RUSAGE_SELF).ru_utime
                               + resource.getrusage(resource.RUSAGE_SELF).ru_stime, 1),
        "unrecorded": sorted(set(parts["tba"].unrecorded)), "sentry": titles,
        "objects_peak_bytes": parts["files"].peak, "ran_cycles": watcher.ran,
    }


def obs_dict(line: Any) -> Dict[str, Any]:
    from dataclasses import asdict

    return asdict(line)


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m matchday.contained_watcher", description=__doc__.splitlines()[0])
    ap.add_argument("--day", required=True, type=date.fromisoformat)
    ap.add_argument("--recording", help="the recording's folder (default: make matchday-fetch's)")
    ap.add_argument("--pipeline", choices=("watcher", "watcher-cloudflare"), default="watcher")
    ap.add_argument("--out", help="where run.json is written (default: a new folder)")
    ap.add_argument("--fast", action="store_true", help="the suite's plan: one real-pace hour, rate 6 elsewhere")
    ap.add_argument("--short", help="a short plan (matchday.plan.short_segments: busy, or a UTC time), with"
                                    " --production: its volume figures held, a record written for `make matchday`")
    ap.add_argument("--production", help="production's past seasons (make matchday-fetch's folder): run the real"
                    " watcher, compared with the tick's publish; without it, the stub")
    ap.add_argument("--week1", help="the week-1 scenario at this UTC time (e.g. 2026-03-07T17:00:00Z), with --production")
    ap.add_argument("--cycles", type=int, default=3, help="the week-1 scenario's cycles")
    ap.add_argument("--step", type=float, default=1200.0, help="seconds between the week-1 scenario's cycles")
    ap.add_argument("--compare", help="a real watcher's run folder: compare its saved moments with the tick's publish")
    ap.add_argument("--point", type=int, help="with --compare, the one saved moment to compare (in this process)")
    ap.add_argument("--season-wide-fields", choices=SEASON_WIDE_VALUES, default="embedded",
                    help="SEASON_WIDE_FIELDS of the real watcher and of the tick's publishes it is compared with"
                    " (the rehearsal runs left_out: matchday.env's MATCHDAY_SEASON_WIDE_FIELDS); the comparisons"
                    " of --compare take the run's own")
    a = ap.parse_args(argv)
    # A local run with every outside system a fake, as `matchday.contained`'s.
    os.environ["PROD"] = "False"
    out = Path(a.out) if a.out else Path(tempfile.mkdtemp(prefix=f"matchday-watcher-{a.day.isoformat()}-"))
    out.mkdir(parents=True, exist_ok=True)
    recording = a.recording or f"{LOCAL_ROOT / a.day.isoformat()}/recording/"
    if a.compare is not None and a.point is None:
        return compare_all(Path(a.compare), a.day)
    if a.compare is not None:
        folder = Path(a.compare)
        record = json.loads((folder / "run.json").read_text(encoding="utf-8"))
        real = record.get("real", record)
        result = run_real(real["recording"], folder, lambda log: compare_point(real, a.point, folder, log),
                          real["season_wide_fields"], log_name=f"compare-{a.point:02d}.log")
        (folder / "points" / f"point-{a.point:02d}.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
        return 0
    if a.week1 is not None:
        if a.production is None:
            ap.error("--week1 runs the real watcher: give --production")
        at = datetime.fromisoformat(a.week1.replace("Z", "+00:00"))
        record = run_real(recording, out,
                          lambda log: run_week1(recording, a.production, at, a.cycles, a.step, out, log),
                          a.season_wide_fields)
        record["season_wide_fields"] = a.season_wide_fields
        (out / "run.json").write_text(json.dumps(record, indent=1, sort_keys=True), encoding="utf-8")
        print(f"matchday-contained-watcher: week 1, {len(record['saved'])} moments saved; record {out / 'run.json'};"
              f" {record['seconds']} s; compare with --compare {out}")
        return 0
    if a.production is None:
        if a.short is not None:
            ap.error("--short holds the real watcher's volume figures: give --production")
        # The stub writes files of its own shape: the setting changes nothing it writes.
        record = run(a.day, recording, a.pipeline, a.fast)
    else:
        record = run_real(recording, out, lambda log: run(a.day, recording, a.pipeline, a.fast,
                                                          production=a.production, log=log, out=out, short=a.short),
                          a.season_wide_fields)
        record["real"].update({"day": a.day.isoformat(), "fast": a.fast, "short": a.short, "recording": recording,
                               "production": a.production, "season_wide_fields": a.season_wide_fields})
    (out / "run.json").write_text(json.dumps(record, indent=1, sort_keys=True), encoding="utf-8")
    for line in record["report"]:
        print(line)
    if "real" in record:
        print(record["real"]["season_file"])
        print(record["real"]["volume"])
        for line in record["real"]["over_purge_bound"]:
            print(f"volume: past the purge bound: {line}")
        print(record["real"]["equivalence"])
        if a.short is not None:
            held = short_held(record, a.day, a.short)
            print(f"matchday-contained-watcher: short plan {a.short}: " + (f"held, {held}" if held else "not held"))
            if not held:
                return 1
    print(f"matchday-contained-watcher: record {out / 'run.json'}; {record['seconds']} s")
    return 0


def held_name(day: date, short: str, tree: str) -> Path:
    """Where a short plan's held volume figures are kept for `make matchday`, by the git tree of
    `backend/src` that ran (matchday_command's `short_held_path` names the same file from the
    commit its image is built at)."""
    return LOCAL_ROOT / day.isoformat() / f"held-short-{short.replace(':', '')}-{tree}.json"


def short_held(record: Dict[str, Any], day: date, short: str) -> Optional[Path]:
    """The short plan's volume hold: the conductor ran to its end, the watcher cycled, no
    cycle passed the purge bound and the watcher's code is a committed tree (nothing
    uncommitted under `backend/src`), the one a real run's image holds when built at a commit
    with that tree. Then the cycles' volume figures (each one's median, 90th percentile and
    largest, the expected figures the real run's stop rule reads) are written for `make
    matchday`; else None and nothing written."""
    import subprocess

    real = record["real"]
    if record["stopped_reason"] != SHORT_END or not real["ran_cycles"] or real["over_purge_bound"]:
        return None
    src = str(BACKEND_DIR / "src")
    dirty = subprocess.run(["git", "-C", src, "status", "--porcelain", "--", "."],
                           capture_output=True, text=True, check=True).stdout.strip()
    if dirty:
        print(f"matchday-contained-watcher: uncommitted changes under backend/src, so no tree names what ran:\n{dirty}")
        return None
    tree = subprocess.run(["git", "-C", src, "rev-parse", "HEAD:backend/src"], capture_output=True, text=True,
                          check=True).stdout.strip()
    path = held_name(day, short, tree)
    path.parent.mkdir(parents=True, exist_ok=True)
    table = real["table"]
    path.write_text(json.dumps({"day": day.isoformat(), "short": short, "tree": tree, "volume": real["volume"],
                                "expected": {k: table[k] for k in ("rows_sent", "files_written", "purge_addresses",
                                                                   "purge_requests", "asks") if k in table},
                                "cycles": table["cycles"]}, indent=1, sort_keys=True), encoding="utf-8")
    return path


def run_real(recording: str, out: Path, body: Any, season_wide_fields: str, log_name: str = "run.log") -> Dict[str, Any]:
    """A process of the real watcher's run: the process's settings applied before any `src`
    module that reads them is imported (`matchday.contained.apply_settings`: the season, the
    stand-in's and the row store's addresses, R2 as the in-memory fakes; and
    `season_wide_fields`, `apply_season_wide_fields`), then `body(log)`, every line in
    `log_name` in `out`, the console left quiet; the fake objects' folder and the TBA cache
    folder removed at the end."""
    import contextlib
    import shutil

    from matchday import contained

    log_file = open(out / log_name, "w", encoding="utf-8", buffering=1)
    cache = tempfile.mkdtemp(prefix="tba-cache-", dir=out)
    contained.apply_settings(Recording.open(recording).manifest.season, contained.PRODUCTION_BUCKET, cache)
    os.environ["ROW_STORE_RECORDS"] = "r2"
    apply_season_wide_fields(season_wide_fields)

    def log(line: str) -> None:
        log_file.write(line + "\n")

    try:
        with log_file, contextlib.redirect_stdout(log_file), contextlib.redirect_stderr(log_file):
            return body(log)
    finally:
        shutil.rmtree(cache)
        objects = contained.OBJECTS_ROOT / str(os.getpid())
        if objects.exists():
            shutil.rmtree(objects)


SEASON_WIDE_VALUES = ("embedded", "left_out")  # src.settings.SEASON_WIDE_VALUES (a test holds them equal)


def apply_season_wide_fields(value: str) -> None:
    """The run's SEASON_WIDE_FIELDS, for this process and the processes it starts (the
    watcher's uploads, the comparisons): in the environment, and on the module attribute every
    writer reads at call time. The process holds the rehearsal's settings (`apply_settings`),
    so `rehearsal_problems` lets it leave the fields out."""
    from src import settings

    if value not in settings.SEASON_WIDE_VALUES:
        raise ValueError(f"SEASON_WIDE_FIELDS has no value {value!r}")
    os.environ["SEASON_WIDE_FIELDS"] = value
    settings.SEASON_WIDE_FIELDS = value
    if settings.rehearsal_problems():
        raise ValueError(f"SEASON_WIDE_FIELDS={value}: {'; '.join(settings.rehearsal_problems())}")


def run_week1(recording: str, production: str, at: datetime, cycles: int, step_s: float, out: Path,
              log: Any) -> Dict[str, Any]:
    """The week-1 scenario on the whole recording (the plan's Verification, "Week 1 exact"):
    the watcher rebuilt at `at` (a day of week 1, the calendar clock at the harness's wall
    clock, no plan, no disturbance), then `cycles` cycles `step_s` apart, each saved for the
    comparison with the tick's whole-season publish of the same answers (`--compare`); each
    cycle's rows sent against the design's 17,624 (every row of the season as served) and
    39,916 (every later match held)."""
    from matchday import contained_real as cr

    started = time.monotonic()
    rec = Recording.open(recording)
    clock = SteppedClock(at.timestamp())
    parts = real_setup(rec, None, quiet(), Path(production), clock, out / "points", log)
    watcher, comparison, figures = parts["watcher"], parts["comparison"], parts["figures"]
    watcher.compare = lambda w, now: None
    watcher.start(clock.now_s())
    for _ in range(cycles):
        watcher.cycle(clock.now_s())
        now = datetime.fromtimestamp(clock.now_s(), timezone.utc)
        comparison.points.append(now)
        comparison.save(watcher.w, [now], now, clock.now_s())
        clock.now += step_s
    watcher.finish()
    cycles_out = [figures.cycles[n] for n in sorted(figures.cycles)]
    for c in cycles_out:
        log(f"week 1 cycle {c['cycle']}: changes={c.get('changes')} scores={c.get('scores_seen')}"
            f" rows_sent={c['rows_sent']} (17,624; 39,916) files_written={c['files_written']}")
    return {"mode": "week1", "at": at.isoformat(), "recording": recording, "production": production,
            "equivalence": "not compared yet: run --compare", "season_figures": "not compared yet: run --compare",
            "season_file": cr.season_file_line(cycles_out), "saved": comparison.saved,
            "points": len(comparison.points), "cycles": cycles_out,
            "table": cr.cycle_table(cycles_out), "rebuild_s": figures.rebuilds,
            "rss_after_cycles_mb": round(max(figures.rss), 1) if figures.rss else None,
            "peak_mb": round(cr.peak_mb(), 1), "unrecorded": sorted(set(parts["tba"].unrecorded)),
            "seconds": round(time.monotonic() - started, 1)}


def compare_point(real: Dict[str, Any], k: int, out: Path, log: Any) -> Dict[str, Any]:
    """One saved moment of a real watcher's run (`real`, its record) against the tick's
    publish, in this process alone: the clock and the stand-in as the run had them, the setup
    job's buckets made again from production's past seasons."""
    from matchday import contained_real as cr

    rec = Recording.open(real["recording"])
    if real.get("mode") == "week1":
        plan, dist = None, quiet()
    else:
        plan, dist = plan_and_disturbances(rec, date.fromisoformat(real["day"]), real["fast"], real["short"])
    wall = [0.0]
    parts = fakes(rec, plan, dist, Path(real["production"]), lambda: wall[0], log)

    def set_wall(s: float) -> None:
        wall[0] = s

    result = cr.compare_saved(Path(real["saved"][k]), set_wall, parts["tba"])
    log(f"comparison {k} at {result['at']}: cycle={result['cycle']} rows={result['rows']} files={result['files']}"
        f" equal={'yes' if result['equal'] else 'no'} differences={result['difference_count']} {result['seconds']} s")
    for d in result["differences"]:
        log(f"  {d}")
    return result


def compare_all(out: Path, day: date) -> int:
    """Every saved moment of the run in `out`, each in a process of its own (so no comparison
    adds its memory to another's), then the line `equivalence: …` and the record updated."""
    import subprocess

    record = json.loads((out / "run.json").read_text(encoding="utf-8"))
    real = record.get("real", record)
    results = []
    for k in range(len(real["saved"])):
        done = out / "points" / f"point-{k:02d}.json"
        if done.exists() and done.stat().st_mtime > Path(real["saved"][k]).stat().st_mtime:
            # Compared already, after the moment was saved (`--point k` while the run went on).
            results.append(json.loads(done.read_text(encoding="utf-8")))
            continue
        subprocess.run([sys.executable, "-m", "matchday.contained_watcher", "--day", day.isoformat(),
                        "--compare", str(out), "--point", str(k)], check=True)
        results.append(json.loads(done.read_text(encoding="utf-8")))
    from matchday import contained_real as cr

    if real.get("mode") == "week1":
        equal = sum(1 for r in results if r["equal"])
        line = f"equivalence: week 1, {equal} of {len(results)} cycles equal"
    else:
        line = cr.equivalence_line(results, real["points"])
    figures = cr.season_figures_line(results)
    real["equivalence"], real["season_figures"], real["comparisons"] = line, figures, results
    (out / "run.json").write_text(json.dumps(record, indent=1, sort_keys=True), encoding="utf-8")
    for r in results:
        print(f"{r['at']} cycle {r['cycle']}: rows={r['rows']} files={r['files']}"
              f" {'equal' if r['equal'] else str(r['difference_count']) + ' differences'}"
              + (f"; left the season: {', '.join(r['left_the_season'])}" if r["left_the_season"] else "")
              + ("" if r["season_figures_equal"] else
                 f"; season figures differ: {', '.join(r['season_figure_differences'][:5])}"))
    print(line)
    print(figures)
    passed = all(r["equal"] and r["season_figures_equal"] for r in results) and len(results) > 0
    if passed:
        # The saved moments (about 60 MB each) go once every one is equal; a difference keeps
        # them for its investigation.
        for saved in real["saved"]:
            Path(saved).unlink()
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())

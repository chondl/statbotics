"""The contained rehearsal of a watcher run (the watcher plan's unit 5, "Done when"): the
conductor, the stand-in with its posting scenario, the setup's empty start and the report,
in one process on a clock the harness moves, judged by the watcher's rules, against a stub
watcher that follows the interface between the watcher and the rehearsal.

  python -m matchday.contained_watcher --day DAY [--recording DIR] [--pipeline watcher] [--out DIR]

`tests/test_matchday_contained_watcher.py` runs it on the slice; the joining step puts the
real watcher (`python -m src.watcher`) where the stub stands.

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
  computes no rating, so nothing is compared at them until the joining step puts the real
  watcher in its place.

The record (`run.json` in `--out`, or the returned dict): the report's lines and each rule's
state, the private bucket's keys after the setup's empty start, the controls, the counts of
changes, seen and written lines, and the run's seconds.
"""
import argparse
import hashlib
import json
import os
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


def run(day: date, recording: str, pipeline: str, fast: bool) -> Dict[str, Any]:
    """One contained watcher run; `fast` the suite's plan (`contained.fast_plan`), else the
    day's own."""
    from matchday import contained, plan as mp, report as rp, setup, watcher_lines
    from src.clock import wall_time
    from src.google.site_store import FakeMirror
    from tests.fake_gcs import FakeBucket

    started = time.monotonic()
    rec = Recording.open(recording)
    season = rec.manifest.season
    plan, dist = mp.make_plan(rec, day, START_WALL, watcher=True)
    if fast:
        plan = contained.fast_plan(plan)
    real_pace = mp.real_pace_hours(plan)
    dist = timeline.Disturbances(dist.seed, dist.clump, dist.slow, dist.corrections,
                                 mp.draw_postings(rec, day, dist.seed, real_pace))
    stopped, restart = mp.watcher_stretches(real_pace)

    # The empty start: the rehearsal's buckets as an earlier watcher run leaves them, then the
    # setup's step 1 for a watcher run.
    site, private = FakeMirror(), FakeMirror()
    site.bucket, private.bucket = setup.NAMES["site"], setup.NAMES["private"]
    rehearsal = FakeBucket()
    rehearsal.name = setup.NAMES["rehearsal"]
    for name in (f"watcher/{season}/saved_point.pkl.zst", journal.part_key(season, journal.WRITTEN, 1, 1),
                 journal.part_key(season, journal.SEEN, 1, 1), f"watcher/{season}/manifest.json",
                 f"state/row_store/main/{season}/matches.json", "state/row_store/main/owed.json",
                 "watcher/parquet/past/team_years.parquet", f"watcher/parquet/{season - 1}/team_years.parquet",
                 f"watcher/parquet/{season}/matches.parquet", "failures/watcher.json"):
        private.put(name, b"earlier run", "no-store")
    site.put("manifest.bin", zjson({"schema": 2, "blobs": {}, "team_parts": {}}), "public, max-age=60")
    setup.empty(setup.Buckets(rehearsal, site, private), [], setup.watcher_kept(season))
    after_setup = [k for k, _ in private.list("")] + [k for k, _ in site.list("")]

    store = StubRowStore()
    clock = SteppedClock(START_WALL.timestamp() - 60)
    watcher = StubWatcher(rec, dist, plan, site, private, store, starter=pipeline == "watcher-cloudflare")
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
    # The watcher cycles a minute before the plan's start, so it is ready when the day begins.
    clock.wait(60, threading.Event())
    status = conductor.run([], timeline.appearances(rec, day, dist), left_out_later_season=0)

    copied = watcher_lines.copy(private, inputs, RUN, season)
    got = rp.read_inputs(inputs, RUN, lambda period: [])
    report = rp.judge(got, budget=False, pipeline=pipeline)
    return {
        "day": day.isoformat(), "pipeline": pipeline, "conductor": status, "copied": copied,
        "after_setup": sorted(after_setup),
        "stopped": [iso(wall_time(plan, t).timestamp()) for t in stopped],
        "restart": iso(wall_time(plan, restart).timestamp()),
        "postings": [{"kind": p.kind, "event": p.event, "at": iso(p.at.timestamp()), "stopped": p.stopped}
                     for p in timeline.posting_appearances(dist)],
        "changes": [obs_dict(c) for c in got.changes] if isinstance(got.changes, list) else None,
        "controls": [obs_dict(c) for c in got.controls] if isinstance(got.controls, list) else None,
        "seen": len(watcher.seen), "written": len(watcher.written), "cycles": watcher.cycles,
        "comparison_points": [iso(t.timestamp()) for t in comparison_points(plan)],
        "report": report.lines, "states": {str(r): v.state for r, v in report.verdicts.items()},
        "failed": {str(r): v.failed for r, v in report.verdicts.items()},
        "short": {str(r): v.short for r, v in report.verdicts.items()},
        "seconds": round(time.monotonic() - started, 1),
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
    a = ap.parse_args(argv)
    # A local run with every outside system a fake, as `matchday.contained`'s.
    os.environ["PROD"] = "False"
    out = Path(a.out) if a.out else Path(tempfile.mkdtemp(prefix=f"matchday-watcher-{a.day.isoformat()}-"))
    out.mkdir(parents=True, exist_ok=True)
    record = run(a.day, a.recording or f"{LOCAL_ROOT / a.day.isoformat()}/recording/", a.pipeline, a.fast)
    (out / "run.json").write_text(json.dumps(record, indent=1, sort_keys=True), encoding="utf-8")
    for line in record["report"]:
        print(line)
    print(f"matchday-contained-watcher: record {out / 'run.json'}; {record['seconds']} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())

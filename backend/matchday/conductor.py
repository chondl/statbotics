"""The conductor of the match-day rehearsal (the design, "How it is started", "The client
load", "The observations" and "How it fails").

  python -m matchday.conductor morning --pipeline-url URL --stand-in URL
  python -m matchday.conductor run --run RUN --day 2026-03-21 --address HOST --pipeline google \\
      --pipeline-url URL --stand-in URL --recording gs://…/recordings/2026/ --inputs BUCKET \\
      --traffic OBJECT --multiplier 5 --release COMMIT

`--pipeline` is where the rehearsal pipeline runs (the command's `PIPELINE`), `--pipeline-url`
its address.

`morning` sends a tick every 60 s while the starting data is made, until one answers
`skipped` with no cycle running (the design, "The starting data and the empty state",
step 3). It writes no observation: the run's files start with `run`.

`run` conducts the day from the plan's `start_wall`:

- **Ticks**: `GET {pipeline}/v3/site/update_curr_year` every five wall minutes, on the
  minute, with Cloud Scheduler's user agent; after each, the stand-in's list of unrecorded
  paths. Each daily job whose rehearsal-clock time falls in the day's window is sent at
  that time if its TBA reads are recorded (the blob collection, the team refresh); the
  others are named in `run.json` as not sent.
- **The client load** to `https://{address}`: the planned kinds (`matchday.load.recorded`,
  `written`, `bursts`) and a score watch from each appearance (`matchday.load.watch`), at
  most `IN_FLIGHT` requests in flight.
- **Publishes**: `GET https://{address}/_row-store/main/meta` every 5 s with the rehearsal
  Worker's token.
- **Stopping**: three ticks answered 5xx in a row, a path on the stand-in's unrecorded
  list, or a meta read answered other than 200 each end the run, with the reason in
  `run.json`. Nothing is retried into going on.

The run's load stops at the plan's end; ticks, meta reads and the watches go on until the
last watch has ended (at most 30 minutes after the last appearance), so that every score
gets its full watch.

**A watcher run** (`--pipeline watcher` or `watcher-cloudflare`; the watcher's design
details, "The rehearsal's rules for the watcher") sends no tick and no daily job: the watcher
cycles by itself. In their place:

- Each change (a score's or a correction's appearance, a team list or a schedule of the
  posting scenario) gets two watches from its appearance (`matchday.load.changes`): the API
  and the event's prepared file, read as a page reads it at the rehearsal's data address
  (`--data-address`, through Cloudflare's edge) or, with `watcher`, at the site bucket
  itself. Each change is one line of `changes`.
- The controls (`matchday.control`): the watcher stopped through the stretch of the posting
  scenario and restarted once mid-afternoon (`matchday.plan.watcher_stretches`), each one
  line of `controls`. With `watcher` the job's executions are cancelled and run through
  Cloud Run (`--watcher-job`, `--project`, `--region`); with `watcher-cloudflare` the stretch
  is the starter's calendar and the restart is asked of the starter (`--starter`, its token
  the setting `STARTER_REHEARSAL_TOKEN`).
- The stand-in's list of unrecorded paths read every five minutes.

Settings, from the environment: `CLOCK_PLAN` and `STAND_IN_DISTURBANCES` (the run's, as the
stand-in and the pipeline read them) and `ROW_STORE_TOKEN` (the rehearsal Worker's token,
for the meta reads; never printed).

The clock, the HTTP transport and the lanes requests run on are injected, so the tests run
a whole day on a clock they move.
"""
import argparse
import heapq
import json
import math
import os
import sys
import threading
import time
from collections import defaultdict
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from queue import Queue
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

from matchday import observations as obs
from matchday.load import Send, iso, size_of, user_agent
from matchday.load.bursts import PAGES as BURST_PAGES
from matchday.load.watch import LIMIT_S as WATCH_LIMIT_S
from matchday.load.watch import Watch
from matchday.load.watch import path as watch_path
from matchday.control import EDGE_MARGIN_S
from matchday.load.changes import ChangeWatch, FileReader
from matchday.stand_in.timeline import Appearance, PostingAppearance
from src.clock import Plan, rehearsal_time, wall_time

TICK_EVERY_S = 300
MORNING_TICK_S = 60
META_EVERY_S = 5
FLUSH_EVERY_S = 60
IN_FLIGHT = 64
# A watcher run's file reads run on threads of their own (a read through the index is two).
FILE_READERS = 8
# The rehearsal Worker's cap of requests in flight per client (`api-worker/src/limits`,
# `CAP_IN_FLIGHT`): a request sent while its client already has this many in flight waits in
# the Worker's queue. The Worker's answer does not carry the wait, so the conductor counts
# it from its own side.
CLIENT_CAP = 4
LOAD_TIMEOUT_S = 60.0
META_TIMEOUT_S = 10.0
STAND_IN_TIMEOUT_S = 30.0
BUSY_5XX_RUNNING = 3
# The conductor's job takes a little while to start after the command executes it, which is
# before the plan's start; past this it refuses the run.
LATE_START_S = 60.0
TICK_ROUTE = "/v3/site/update_curr_year"
META_PATH = "/_row-store/main/meta"
UNRECORDED_PATH = "/_stand-in/unrecorded"
ROW_STORE_HEADER = "x-row-store-rows-read"
SOURCES = Path(__file__).resolve().parents[1] / "src" / "failures" / "sources.json"
# The daily jobs whose TBA reads the recording holds; the TBA sweep and the icon update read
# past seasons and team media, outside it.
DAILY_SENT = ("job-blob-collection", "job-team-refresh")
CONDUCTOR = "conductor"
# Where the rehearsal pipeline runs (the command's PIPELINE): the tick at Google, or the
# watcher as a Cloud Run job of the rehearsal or in its containers through the starter.
WATCHER_PIPELINES = ("watcher", "watcher-cloudflare")
PIPELINES = ("google",) + WATCHER_PIPELINES


# --- the transport ----------------------------------------------------------------------


@dataclass(frozen=True)
class Answer:
    """An HTTP answer: `status` None when no whole answer came (a time-out, a failed connection,
    a body cut off), `error` then naming the transport error's class; `headers` with lower-case
    names; `seconds` how long it took."""

    status: Optional[int]
    headers: Mapping[str, str]
    body: bytes
    seconds: float
    error: Optional[str] = None


Http = Callable[[str, str, Mapping[str, str], float], Answer]


class RequestsHttp:
    """The real transport: one `requests` session per thread."""

    def __init__(self, now_s: Callable[[], float] = time.monotonic) -> None:
        self._local = threading.local()
        self._now_s = now_s

    def __call__(self, method: str, url: str, headers: Mapping[str, str], timeout: float) -> Answer:
        import requests

        if not hasattr(self._local, "session"):
            self._local.session = requests.Session()
        started = self._now_s()
        try:
            r = self._local.session.request(method, url, headers=dict(headers), timeout=timeout,
                                            allow_redirects=False)
        except requests.RequestException as e:
            # No whole answer (a time-out, a failed connection, a body cut off): the
            # observations' `status` None with the error's class (the design, "The
            # observations"), which the report counts against the rules; one such answer in a
            # run of hours must not end it.
            return Answer(None, {}, b"", self._now_s() - started, type(e).__name__)
        return Answer(r.status_code, {k.lower(): v for k, v in r.headers.items()}, r.content,
                      self._now_s() - started)


# --- the clock and the lanes ------------------------------------------------------------


class RealClock:
    def now_s(self) -> float:
        return time.time()

    def wait(self, seconds: float, wake: threading.Event) -> None:
        wake.wait(max(0.0, seconds))
        wake.clear()


class Lane:
    """Where calls run: `workers` threads, results put on the conductor's queue as
    `(tag, future)`. With `workers` 0 a call runs at once in the caller (the tests)."""

    def __init__(self, workers: int, results: "Queue[Tuple[Any, Future]]", wake: threading.Event) -> None:
        self.results, self.wake = results, wake
        self.pool = ThreadPoolExecutor(max_workers=workers) if workers else None

    def submit(self, tag: Any, fn: Callable[[], Any]) -> None:
        if self.pool is None:
            f: Future = Future()
            f.set_result(fn())
            self._done(tag, f)
            return
        self.pool.submit(fn).add_done_callback(lambda fut: self._done(tag, fut))

    def _done(self, tag: Any, f: Future) -> None:
        self.results.put((tag, f))
        self.wake.set()

    def shutdown(self) -> None:
        if self.pool is not None:
            self.pool.shutdown(wait=True, cancel_futures=True)


class ClientCounts:
    """Each client's requests in flight, from the conductor's side. `enter` answers whether
    the request waits in the rehearsal Worker's queue: its client already has `CLIENT_CAP` in
    flight."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.counts: Dict[Tuple[str, str], int] = defaultdict(int)

    def enter(self, key: Tuple[str, str]) -> bool:
        with self.lock:
            queued = self.counts[key] >= CLIENT_CAP
            self.counts[key] += 1
            return queued

    def leave(self, key: Tuple[str, str]) -> None:
        with self.lock:
            self.counts[key] -= 1


# --- the publishes ----------------------------------------------------------------------


class PublishWatcher:
    """The publishes seen in the meta reads (`Meta`: `in_force`, `writing`, `committed_at`).

    A publish is opened at the first read whose `writing` equals it and committed when
    `in_force` reaches it, at the row store's `committed_at`. A publish opened and committed
    between two reads is never seen writing: its line takes the read before as
    `opened_seen_wall`, the last moment it was known not open, so its send window holds the
    true one. A publish seen open and passed over by a later commit has `committed_at`
    None."""

    def __init__(self) -> None:
        self.in_force: Optional[int] = None
        self.open: Dict[int, str] = {}
        self.prev_wall: Optional[str] = None

    def see(self, wall: str, meta: Mapping[str, Any]) -> List[obs.Publish]:
        in_force, writing = meta["in_force"], meta["writing"]
        out: List[obs.Publish] = []
        if self.in_force is not None and in_force > self.in_force:
            opened = self.open.pop(in_force, self.prev_wall)
            for n in sorted(k for k in self.open if k < in_force):
                out.append(obs.Publish(n, self.open.pop(n), None))
            out.append(obs.Publish(in_force, opened, meta["committed_at"]))
        if self.in_force is None or in_force > self.in_force:
            self.in_force = in_force
        if writing is not None and writing > self.in_force and writing not in self.open:
            self.open[writing] = wall
        self.prev_wall = wall
        return out

    def end(self) -> List[obs.Publish]:
        out = [obs.Publish(n, w, None) for n, w in sorted(self.open.items())]
        self.open = {}
        return out


# --- ticks and daily jobs -------------------------------------------------------------


@dataclass(frozen=True)
class DailyJob:
    name: str
    route: str
    at: datetime  # rehearsal time
    timeout_s: float


def read_sources(path: Path = SOURCES) -> List[Mapping[str, Any]]:
    return json.loads(path.read_text())["sources"]


def daily_jobs(window: Tuple[datetime, datetime], sources: Sequence[Mapping[str, Any]]
               ) -> Tuple[List[DailyJob], List[str]]:
    """The daily jobs whose schedule (`M H * * *`, UTC) falls in the window: those to send,
    in order, and the names of those not sent."""
    send: List[DailyJob] = []
    not_sent: List[str] = []
    for s in sources:
        if "schedule" not in s or s["schedule"] is None:  # a source run by no schedule
            continue
        fields = s["schedule"].split()
        # A daily schedule, as `router.daily_job_minutes` reads one; the tick's is not.
        if len(fields) != 5 or fields[2:] != ["*", "*", "*"] or not (fields[0].isdigit() and fields[1].isdigit()):
            continue
        minute, hour = int(fields[0]), int(fields[1])
        day = window[0].date()
        while day <= window[1].date():
            at = datetime(day.year, day.month, day.day, hour, minute, tzinfo=timezone.utc)
            if window[0] <= at < window[1]:
                if s["name"] in DAILY_SENT:
                    send.append(DailyJob(s["name"], s["route"], at, float(s["deadline_s"])))
                else:
                    not_sent.append(s["name"])
            day += timedelta(days=1)
    send.sort(key=lambda j: j.at)
    return send, sorted(set(not_sent))


def tick_times(start_s: float, end_s: float) -> List[float]:
    """The wall times of the ticks: every five minutes on the minute (as `*/5 * * * *`),
    from `start_s` to `end_s` inclusive."""
    first = math.ceil(start_s / TICK_EVERY_S) * TICK_EVERY_S
    return [float(t) for t in range(int(first), int(end_s) + 1, TICK_EVERY_S)]


def gate_fields(answer: Answer) -> Tuple[Optional[str], Optional[str]]:
    """The gate's `status` and `reason`, from a JSON answer; None for an answer that is not
    JSON (a front end's error page) or holds none."""
    if answer.status is None or not answer.headers.get("content-type", "").startswith("application/json"):
        return None, None
    body = json.loads(answer.body)
    return body.get("status"), body.get("reason")


# --- the run ----------------------------------------------------------------------------


@dataclass
class Config:
    run: str
    day: date
    address: str
    pipeline: str
    pipeline_url: str
    stand_in: str
    plan: Plan
    plan_json: Dict[str, Any]
    disturbances_json: Dict[str, Any]
    window: Tuple[datetime, datetime]
    real_pace: Tuple[datetime, datetime]
    release: str
    traffic_file: str
    multiplier: int
    row_store_token: str = field(repr=False)
    # A run of the watcher (`--pipeline watcher` or `watcher-cloudflare`); None for the tick's.
    watcher: Optional["WatcherRun"] = None


@dataclass(frozen=True)
class WatcherRun:
    """What a watcher run adds (the watcher's design details, "The rehearsal's rules for the
    watcher"): the postings of the scenario, the stretch in which the watcher is stopped and
    the deliberate restart (rehearsal times), where the prepared files are read (`files`) and
    how the watcher is stopped and started (`control`, `matchday.control`)."""

    postings: Tuple[PostingAppearance, ...]
    stopped: Tuple[datetime, datetime]
    restart_at: datetime
    files: FileReader
    control: Callable[[str], Tuple[Optional[int], str]]


@dataclass(frozen=True)
class _Tag:
    what: str
    data: Any = None


class Conductor:
    """One run. `lanes` maps `load`, `tick`, `daily`, `meta` to their `Lane`s (made by
    `make_lanes`)."""

    def __init__(self, cfg: Config, *, http: Http, clock: Any, bucket: Any,
                 lanes: Optional[Dict[str, Lane]] = None, sources: Optional[Sequence[Mapping[str, Any]]] = None,
                 threads: bool = True) -> None:
        self.cfg, self.http, self.clock, self.bucket = cfg, http, clock, bucket
        self.results: "Queue[Tuple[Any, Future]]" = Queue()
        self.wake = threading.Event()
        self.lanes = lanes if lanes is not None else make_lanes(self.results, self.wake, threads)
        self.sources = sources if sources is not None else read_sources()
        self.writers = {name: obs.PartWriter(bucket, cfg.run, name, clock.now_s) for name in obs.FILES}
        # The observations are written from a thread of their own, so a slow upload never holds
        # the loop that sends the due requests; a write that fails is raised in the loop.
        self.recorder = ThreadPoolExecutor(max_workers=1) if threads else None
        self.writes: List[Future] = []
        self.heap: List[Tuple[float, int, Callable[[], None]]] = []
        self.seq = 0
        self.stopped: Optional[str] = None
        self.ticks_5xx = 0
        self.publishes = PublishWatcher()
        self.watches: List[Watch] = []
        self.clients = ClientCounts()
        self.not_sent: List[str] = []
        self.left_out_later_season = 0
        self.pending = 0

    # -- scheduling

    def at(self, t: float, action: Callable[[], None]) -> None:
        heapq.heappush(self.heap, (t, self.seq, action))
        self.seq += 1

    def rehearsal_iso(self, wall_s: float) -> str:
        return iso(rehearsal_time(self.cfg.plan, datetime.fromtimestamp(wall_s, timezone.utc)).timestamp())

    def wall_s(self, rehearsal: datetime) -> float:
        return wall_time(self.cfg.plan, rehearsal).timestamp()

    # -- the run

    def info(self) -> obs.RunInfo:
        c = self.cfg
        return obs.RunInfo(run=c.run, day=c.day.isoformat(), window=(iso(c.window[0].timestamp()),
                           iso(c.window[1].timestamp())), release=c.release, pipeline=c.pipeline,
                           pipeline_host=c.pipeline_url, plan=c.plan_json, disturbances=c.disturbances_json,
                           traffic_file=c.traffic_file, multiplier=c.multiplier,
                           left_out_later_season=self.left_out_later_season,
                           real_pace_hours=(iso(c.real_pace[0].timestamp()),
                           iso(c.real_pace[1].timestamp())), daily_jobs_not_sent=tuple(self.not_sent),
                           stopped=self.stopped)

    def run(self, sends: Sequence[Send], appearances: Sequence[Appearance], *, left_out_later_season: int) -> int:
        """Conducts the run; 0 when it ran to its end, 1 when it stopped, its reason in
        `run.json`. `left_out_later_season`: the recorded requests the load left out because
        they name a season after the rehearsal's, kept in `run.json`."""
        c = self.cfg
        self.left_out_later_season = left_out_later_season
        start_s = c.plan.start_wall.timestamp()
        end_s = c.plan.end_wall.timestamp()
        # The watcher cycles by itself and runs none of the tick's daily jobs.
        jobs, self.not_sent = daily_jobs(c.window, self.sources) if c.watcher is None else ([], [])
        if self.clock.now_s() > start_s + LATE_START_S:
            # Every overdue tick and request would go out at once, and the day judged would not
            # be the one planned: the run is refused, saying so.
            self.stopped = (f"the conductor started {self.clock.now_s() - start_s:.0f} s after the plan's start;"
                            f" a run must start before it")
            obs.write_run(self.bucket, self.info())
            print(f"conductor: stopped: {self.stopped}", flush=True)
            return 1
        postings = c.watcher.postings if c.watcher is not None else ()
        watch_end = max([self.wall_s(a.at) + WATCH_LIMIT_S for a in appearances]
                        + [self.wall_s(p.at) + WATCH_LIMIT_S for p in postings], default=end_s)
        run_end = max(end_s, watch_end)
        obs.write_run(self.bucket, self.info())
        for s in sends:
            if s.at_s < end_s:
                self.at(s.at_s, lambda s=s: self.send(s))
        if c.watcher is None:
            for a in appearances:
                w = Watch(a, self.wall_s(a.at))
                self.watches.append(w)
                self.at(w.first_poll_s(), lambda w=w: self.poll(w, w.first_poll_s()))
            for t in tick_times(start_s, run_end):
                self.at(t, lambda: self.tick())
        else:
            self.plan_watcher(c.watcher, appearances)
            # No tick: the watcher cycles by itself. The stand-in's list of unrecorded paths is
            # still read every five minutes.
            for t in tick_times(start_s, run_end):
                self.at(t, lambda: self.check_stand_in())
        for j in jobs:
            self.at(self.wall_s(j.at), lambda j=j: self.daily(j))
        t = start_s
        while t <= run_end:
            self.at(t, lambda: self.meta())
            t += META_EVERY_S
        t = start_s + FLUSH_EVERY_S
        while t <= run_end:
            self.at(t, self.flush)
            t += FLUSH_EVERY_S
        try:
            self.loop()
        except BaseException as e:
            self.stopped = f"the conductor failed: {type(e).__name__}: {e}"
            self.finish()
            raise
        self.finish()
        return 1 if self.stopped else 0

    def loop(self) -> None:
        while True:
            self.reap()
            self.drain()
            if self.stopped:
                return
            if not self.heap:
                if self.outstanding():
                    self.clock.wait(1.0, self.wake)
                    continue
                return
            t = self.heap[0][0]
            now = self.clock.now_s()
            if now < t:
                self.clock.wait(t - now, self.wake)
                continue
            heapq.heappop(self.heap)[2]()

    def submit(self, lane: str, tag: _Tag, fn: Callable[[], Any]) -> None:
        self.pending += 1
        self.lanes[lane].submit(tag, fn)

    def outstanding(self) -> bool:
        """Calls submitted whose results the loop has not taken yet."""
        return self.pending > 0

    def finish(self) -> None:
        for lane in self.lanes.values():
            lane.shutdown()
        self.drain(handle=not self.stopped)
        for p in self.publishes.end():
            self.record("publishes", p)
        self.flush()
        if self.recorder is not None:
            self.recorder.shutdown(wait=True)
        self.reap(wait=True)
        obs.write_run(self.bucket, self.info())

    def _write(self, fn: Callable[[], None]) -> None:
        if self.recorder is None:
            fn()
        else:
            self.writes.append(self.recorder.submit(fn))

    def record(self, file: str, line: Any) -> None:
        self._write(lambda: self.writers[file].add(line))

    def flush(self) -> None:
        for w in self.writers.values():
            self._write(w.flush)

    def reap(self, wait: bool = False) -> None:
        """The writes done so far, each one's error raised here, in the loop."""
        keep = []
        for f in self.writes:
            if wait or f.done():
                f.result()
            else:
                keep.append(f)
        self.writes = keep

    def stop(self, reason: str) -> None:
        if self.stopped is None:
            self.stopped = reason
            print(f"conductor: stopped: {reason}", flush=True)

    # -- results

    def drain(self, handle: bool = True) -> None:
        # The loop is the queue's one reader, so a queue not empty holds a result to take.
        while not self.results.empty():
            tag, fut = self.results.get_nowait()
            self.pending -= 1
            if fut.cancelled():
                continue
            result = fut.result()
            if handle or tag.what == "load":
                getattr(self, f"on_{tag.what}")(tag.data, result)

    # -- ticks

    def tick(self) -> None:
        url = f"{self.cfg.pipeline_url}{TICK_ROUTE}"
        headers = {"user-agent": user_agent("tick", CONDUCTOR)}
        timeout = float(next(s["deadline_s"] for s in self.sources if s["name"] == "tick"))

        def call() -> Tuple[float, Answer, Optional[Answer]]:
            sent = self.clock.now_s()
            ans = self.http("GET", url, headers, timeout)
            unrecorded = self.http("GET", f"{self.cfg.stand_in}{UNRECORDED_PATH}",
                                   {"user-agent": user_agent("tick", CONDUCTOR)}, STAND_IN_TIMEOUT_S)
            return sent, ans, unrecorded

        self.submit("tick", _Tag("tick"), call)

    def on_tick(self, _: Any, result: Tuple[float, Answer, Answer]) -> None:
        sent, ans, unrecorded = result
        status, reason = gate_fields(ans)
        self.record("ticks", obs.Tick(wall=iso(sent), rehearsal=self.rehearsal_iso(sent), route=TICK_ROUTE,
                                           http=ans.status, status=status, reason=reason, seconds=ans.seconds))
        # A tick no answer came to is the gate failing as much as a 5xx is.
        if ans.status is None or ans.status >= 500:
            self.ticks_5xx += 1
            if self.ticks_5xx >= BUSY_5XX_RUNNING:
                self.stop(f"the pipeline's gate answered 5xx or nothing {BUSY_5XX_RUNNING} ticks running"
                          f" (last {ans.status})")
        else:
            self.ticks_5xx = 0
        self.on_unrecorded(None, unrecorded)

    def on_unrecorded(self, _: Any, unrecorded: Answer) -> None:
        if unrecorded.status != 200:
            self.stop(f"the stand-in's list of unrecorded paths answered {unrecorded.status}")
            return
        paths = json.loads(unrecorded.body)
        if not isinstance(paths, list) or not all(isinstance(p, str) for p in paths):
            raise ValueError(f"conductor: the stand-in's list of unrecorded paths is not a list of paths: {paths!r}")
        if paths:
            self.stop(f"the stand-in was asked a path it has not recorded: {paths[0]} ({len(paths)} in all)")

    def check_stand_in(self) -> None:
        """A watcher run's five-minute read of the stand-in's list of unrecorded paths."""
        headers = {"user-agent": user_agent("tick", CONDUCTOR)}
        self.submit("tick", _Tag("unrecorded"),
                    lambda: self.http("GET", f"{self.cfg.stand_in}{UNRECORDED_PATH}", headers, STAND_IN_TIMEOUT_S))

    # -- a watcher run

    def plan_watcher(self, w: "WatcherRun", appearances: Sequence[Appearance]) -> None:
        """Each change's two watches from its appearance, and the controls: the watcher
        stopped through the stretch and restarted once."""
        for a in appearances:
            self.watch_change(ChangeWatch(
                "correction" if a.correction else "score", a.match, a.event, self.wall_s(a.at),
                iso(a.at.timestamp()), w.stopped[0] <= a.at < w.stopped[1], "live", w.files.at,
                a.red_score, a.blue_score))
        for p in w.postings:
            self.watch_change(ChangeWatch(p.kind, p.event, p.event, self.wall_s(p.at), iso(p.at.timestamp()),
                                          p.stopped, "index", w.files.at))
        # `stop` and `start` a margin after the stretch's edges, so a starter whose clock is a
        # little behind this one is already past them (`matchday.control.EDGE_MARGIN_S`).
        for action, at, after in (("stop", w.stopped[0], EDGE_MARGIN_S), ("start", w.stopped[1], EDGE_MARGIN_S),
                                  ("restart", w.restart_at, 0.0)):
            self.at(self.wall_s(at) + after, lambda action=action: self.control(action))

    def watch_change(self, w: ChangeWatch) -> None:
        self.watches.append(w)  # type: ignore[arg-type]
        self.at(w.appeared_s, lambda: self.send(Send(w.appeared_s, "watch", w.client, w.api_path()), w))
        self.at(w.appeared_s, lambda: self.read_file(w))

    def read_file(self, w: ChangeWatch) -> None:
        files = self.cfg.watcher.files  # type: ignore[union-attr]

        def call() -> Tuple[float, Any, float]:
            sent = self.clock.now_s()
            data = files.read(f"event/{w.event}", w.via)
            return sent, data, self.clock.now_s()

        self.submit("files", _Tag("file", w), call)

    def on_file(self, w: ChangeWatch, result: Tuple[float, Any, float]) -> None:
        sent, data, read = result
        if self.stopped:
            return
        nxt = w.read(sent, read, data)
        if nxt is not None:
            self.at(nxt, lambda: self.read_file(w))
        elif w.done:
            self.record("changes", w.change())

    def control(self, action: str) -> None:
        sent = self.clock.now_s()
        control = self.cfg.watcher.control  # type: ignore[union-attr]
        self.submit("control", _Tag("control", (action, sent)), lambda: control(action))

    def on_control(self, data: Tuple[str, float], result: Tuple[Optional[int], str]) -> None:
        action, sent = data
        status, detail = result
        self.record("controls", obs.Control(wall=iso(sent), rehearsal=self.rehearsal_iso(sent), action=action,
                                            status=status, detail=detail))
        print(f"conductor: {action} the watcher: {status} {detail}", flush=True)

    def daily(self, job: DailyJob) -> None:
        url = f"{self.cfg.pipeline_url}{job.route}"
        headers = {"user-agent": user_agent("tick", CONDUCTOR)}

        def call() -> Tuple[float, Answer]:
            sent = self.clock.now_s()
            return sent, self.http("GET", url, headers, job.timeout_s)

        self.submit("daily", _Tag("daily", job), call)

    def on_daily(self, job: DailyJob, result: Tuple[float, Answer]) -> None:
        sent, ans = result
        status, reason = gate_fields(ans)
        self.record("ticks", obs.Tick(wall=iso(sent), rehearsal=self.rehearsal_iso(sent), route=job.route,
                                           http=ans.status, status=status, reason=reason, seconds=ans.seconds))

    # -- the meta reads

    def meta(self) -> None:
        url = f"https://{self.cfg.address}{META_PATH}"
        headers = {"authorization": f"Bearer {self.cfg.row_store_token}",
                   "user-agent": user_agent("tick", CONDUCTOR)}

        def call() -> Tuple[float, Answer]:
            sent = self.clock.now_s()
            return sent, self.http("GET", url, headers, META_TIMEOUT_S)

        self.submit("meta", _Tag("meta"), call)

    def on_meta(self, _: Any, result: Tuple[float, Answer]) -> None:
        sent, ans = result
        if ans.status != 200:
            self.stop("the rehearsal address is not answered by the rehearsal Worker's test address"
                      f" (its meta read answered {ans.status})")
            return
        for p in self.publishes.see(iso(sent), json.loads(ans.body)):
            self.record("publishes", p)

    # -- the load

    def send(self, s: Send, watch: Optional[Watch] = None) -> None:
        url = f"https://{self.cfg.address}{s.path}"
        headers = {"user-agent": user_agent(s.kind, s.client)}
        key = (s.kind, s.client)

        # When the loop handed it to a thread: past its due time only if the loop was held.
        dispatched = self.clock.now_s()

        def call() -> Tuple[float, Answer, bool, float]:
            queued = self.clients.enter(key)
            sent = self.clock.now_s()
            try:
                ans = self.http(s.method, url, headers, LOAD_TIMEOUT_S)
            finally:
                self.clients.leave(key)
            return sent, ans, queued, dispatched

        # The bursts have a lane of their own, so their pages, which the limits hold, never
        # take the threads the other clients' requests need.
        self.submit("burst" if s.kind == "burst" else "load", _Tag("load", (s, watch)), call)

    def on_load(self, data: Tuple[Send, Optional[Watch]], result: Tuple[float, Answer, bool, float]) -> None:
        s, watch = data
        sent, ans, queued, dispatched = result
        # Timed from when the request was due, not from when a thread took it: a generator that
        # fell behind its schedule shows as slowness, never as a thinner sample (the report
        # also flags a run whose requests left late, `late_s`).
        due = s.at_s
        answered = sent + ans.seconds
        cached = ans.status is not None and ans.status < 400 and ROW_STORE_HEADER not in ans.headers
        self.record("requests", obs.Request(wall=iso(due), kind=s.kind, client=s.client, size=size_of(s.path),
                                            path=s.path, status=ans.status, seconds=answered - due, cached=cached,
                                            queued=queued, late_s=max(0.0, sent - due),
                                            loop_late_s=max(0.0, dispatched - due), error=ans.error))
        if watch is None or self.stopped:
            return
        nxt = watch.answered(sent, answered, ans.status, ans.body)
        if isinstance(watch, ChangeWatch):
            if nxt is not None:
                self.at(nxt, lambda: self.send(Send(nxt, "watch", watch.client, watch.api_path()), watch))
            elif watch.done:
                self.record("changes", watch.change())
        elif nxt is None:
            self.record("scores", watch.score(iso(watch.appearance.at.timestamp())))
        else:
            self.at(nxt, lambda: self.poll(watch, nxt))

    def poll(self, w: Watch, due: float) -> None:
        self.send(Send(due, "watch", w.client, watch_path(w.appearance.match)), w)


def make_lanes(results: "Queue[Tuple[Any, Future]]", wake: threading.Event, threads: bool) -> Dict[str, Lane]:
    """The lanes: the load's `IN_FLIGHT` threads, the bursts' own (one a page), and one thread
    each for the ticks, the daily jobs and the meta reads (which are read in order). Without
    threads every call runs at once in the caller."""
    sizes = {"load": IN_FLIGHT, "burst": BURST_PAGES, "tick": 1, "daily": 1, "meta": 1, "files": FILE_READERS,
             "control": 1}
    return {k: Lane(v if threads else 0, results, wake) for k, v in sizes.items()}


# --- the morning ------------------------------------------------------------------------


def morning(pipeline: str, stand_in: str, *, http: Http, clock: Any,
            sources: Optional[Sequence[Mapping[str, Any]]] = None) -> int:
    """Ticks every 60 s until one answers `skipped` with no cycle running; 1 when three ticks
    running answer 5xx, or when the stand-in was asked a path it has not recorded (read after
    every tick: the stand-in is deployed again at the run's start, which forgets its list)."""
    sources = sources if sources is not None else read_sources()
    timeout = float(next(s["deadline_s"] for s in sources if s["name"] == "tick"))
    headers = {"user-agent": user_agent("tick", CONDUCTOR)}
    wake = threading.Event()
    running_5xx = 0
    while True:
        sent = clock.now_s()
        ans = http("GET", f"{pipeline}{TICK_ROUTE}", headers, timeout)
        status, reason = gate_fields(ans)
        print(f"conductor: morning tick {iso(sent)} http={ans.status} status={status} reason={reason}"
              f" seconds={ans.seconds:.1f}", flush=True)
        unrecorded = http("GET", f"{stand_in}{UNRECORDED_PATH}", headers, STAND_IN_TIMEOUT_S)
        if unrecorded.status != 200:
            print(f"conductor: stopped: the stand-in's list of unrecorded paths answered {unrecorded.status}", flush=True)
            return 1
        paths = json.loads(unrecorded.body)
        if paths:
            print(f"conductor: stopped: the stand-in was asked a path it has not recorded: {paths[0]}"
                  f" ({len(paths)} in all)", flush=True)
            return 1
        if status == "skipped" and reason != "pipeline-busy":
            return 0
        running_5xx = running_5xx + 1 if ans.status is None or ans.status >= 500 else 0
        if running_5xx >= BUSY_5XX_RUNNING:
            print(f"conductor: stopped: the pipeline's gate answered 5xx or nothing {BUSY_5XX_RUNNING} ticks running"
                  f" (last {ans.status})", flush=True)
            return 1
        clock.wait(sent + MORNING_TICK_S - clock.now_s(), wake)


# --- the command ------------------------------------------------------------------------


def setting(name: str) -> str:
    if name not in os.environ or not os.environ[name]:
        sys.exit(f"conductor: the setting {name} is not set")
    return os.environ[name]


def plan_load(cfg: Config, *, traffic: bytes, appearances: Sequence[Appearance],
              teams: Mapping[str, Sequence[str]], seed: int) -> Tuple[List[Send], Dict[str, Any]]:
    """Every planned send of the run, sorted, and the figures printed at its start."""
    from matchday.load import bursts, recorded, written

    start_s, end_s = cfg.plan.start_wall.timestamp(), cfg.plan.end_wall.timestamp()
    replay = recorded.plan(recorded.read_export(traffic), cfg.day.year, cfg.multiplier, start_s, end_s)
    rp = (wall_time(cfg.plan, cfg.real_pace[0]).timestamp(), wall_time(cfg.plan, cfg.real_pace[1]).timestamp())
    sends = list(replay.sends) + written.plan(appearances, teams, cfg.plan, seed) + bursts.plan(*rp, cfg.day.year)
    sends.sort()
    figures = {"recorded_day": replay.day, "recorded_day_requests": replay.day_requests,
               "left_out_later_season": replay.left_out_later_season,
               **{k: sum(1 for s in sends if s.kind == k) for k in ("recorded", "written", "burst")},
               "appearances": len(appearances)}
    return sends, figures


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command", required=True)
    mo = sub.add_parser("morning", help="tick every 60 s until the morning's full cycle has ended")
    mo.add_argument("--pipeline-url", required=True)
    mo.add_argument("--stand-in", required=True)
    ru = sub.add_parser("run", help="conduct the day")
    for name in ("--run", "--day", "--address", "--pipeline-url", "--stand-in", "--recording", "--inputs",
                 "--traffic", "--release"):
        ru.add_argument(name, required=True)
    ru.add_argument("--pipeline", required=True, choices=PIPELINES)
    ru.add_argument("--multiplier", type=int, required=True)
    ru.add_argument("--watcher-job", help="watcher: the rehearsal's watcher job (matchday.env's MATCHDAY_WATCHER_JOB)")
    ru.add_argument("--project", help="watcher: the Google project the watcher job runs in")
    ru.add_argument("--region", help="watcher: the watcher job's region")
    ru.add_argument("--starter", help="watcher-cloudflare: the rehearsal starter's address")
    ru.add_argument("--data-address", help="watcher-cloudflare: the rehearsal's data address")
    a = ap.parse_args(argv)
    if a.command == "morning":
        return morning(a.pipeline_url.rstrip("/"), a.stand_in.rstrip("/"), http=RequestsHttp(), clock=RealClock())

    from google.cloud import storage

    from matchday.load import written
    from matchday.plan import real_pace_hours
    from matchday.recording import Recording
    from matchday.stand_in import timeline
    from src.clock import parse_plan

    plan_text, dist_text = setting("CLOCK_PLAN"), setting("STAND_IN_DISTURBANCES")
    plan, dist = parse_plan(plan_text), timeline.parse_disturbances(dist_text)
    day = date.fromisoformat(a.day)
    rec = Recording.open(a.recording)
    appearances = timeline.appearances(rec, day, dist)
    http = RequestsHttp()
    cfg = Config(run=a.run, day=day, address=a.address, pipeline=a.pipeline, pipeline_url=a.pipeline_url.rstrip("/"),
                 stand_in=a.stand_in.rstrip("/"), plan=plan, plan_json=json.loads(plan_text),
                 disturbances_json=json.loads(dist_text), window=timeline.day_window(rec, day),
                 real_pace=real_pace_hours(plan), release=a.release, traffic_file=a.traffic,
                 multiplier=a.multiplier, row_store_token=setting("ROW_STORE_TOKEN"),
                 watcher=watcher_run(a, dist, real_pace_hours(plan), http) if a.pipeline in WATCHER_PIPELINES else None)
    bucket = storage.Client().bucket(a.inputs)
    teams = written.teams_from_recording(rec.answer, sorted({x.event for x in appearances}))
    sends, figures = plan_load(cfg, traffic=bucket.blob(a.traffic).download_as_bytes(), appearances=appearances,
                               teams=teams, seed=dist.seed)
    print("conductor: load " + " ".join(f"{k}={v}" for k, v in figures.items()), flush=True)
    return Conductor(cfg, http=http, clock=RealClock(), bucket=bucket).run(
        sends, appearances, left_out_later_season=figures["left_out_later_season"])


def watcher_run(a: argparse.Namespace, dist: Any, real_pace: Tuple[datetime, datetime], http: Http) -> WatcherRun:
    """A watcher run's parts from the command's arguments: with `watcher`, the files read at
    the site bucket (the rehearsal's R2 key; `site_store` opens it through `R2Mirror`, whose
    guard refuses any bucket but the rehearsal's) and the job stopped and run through Cloud
    Run; with `watcher-cloudflare`, the files read at the data address and the restart asked
    of the starter (its token the setting `STARTER_REHEARSAL_TOKEN`)."""
    from matchday.control import JobControl, StarterControl
    from matchday.load.changes import edge_get
    from matchday.plan import watcher_stretches
    from matchday.stand_in import timeline

    if dist.postings is None:
        sys.exit("conductor: a watcher run's STAND_IN_DISTURBANCES holds no postings (make_plan(watcher=True))")
    stopped, restart = watcher_stretches(real_pace)
    agent = user_agent("tick", CONDUCTOR)
    if a.pipeline == "watcher":
        for name in ("watcher_job", "project", "region"):
            if not getattr(a, name):
                sys.exit(f"conductor: --pipeline watcher needs --{name.replace('_', '-')}")
        from src.google import site_store

        files = FileReader(site_store.mirror_get, "bucket")
        control: Callable[[str], Tuple[Optional[int], str]] = JobControl(a.project, a.region, a.watcher_job, http, agent)
    else:
        for name in ("starter", "data_address"):
            if not getattr(a, name):
                sys.exit(f"conductor: --pipeline watcher-cloudflare needs --{name.replace('_', '-')}")
        files = FileReader(edge_get(http, a.data_address, agent, LOAD_TIMEOUT_S), "edge")
        control = StarterControl(a.starter, setting("STARTER_REHEARSAL_TOKEN"), http, agent,
                                 edges={"stop": stopped[0], "start": stopped[1]})
    return WatcherRun(tuple(timeline.posting_appearances(dist)), stopped, restart, files, control)


if __name__ == "__main__":
    sys.exit(main())

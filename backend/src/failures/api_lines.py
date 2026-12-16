"""The API latency lines (the design,
docs/superpowers/specs/2026-12-15-api-latency-lines-design.md): what Sentry
needs to say how fast the server answers and what slows it.

- A **slow-request line** for every request whose duration is at least
  ``API_SLOW_S``. The duration runs from when the protocol first saw the
  request (``src/serving.py``) to its answer's last byte; a request first
  seen right after a loop stall adds that stall as ``waited_s``, the upper
  bound of its unseen wait (``timed_from`` ``stall``). Requests count in
  flight from when the protocol read them.
- A **latency summary line** per route family and state (a pipeline run open
  in this process when the request arrived, or none) for every interval of
  ``API_SUMMARY_S`` with a request, carrying a fixed histogram whose buckets
  sum across lines and instances, the interval's stalls (``stalled_s``,
  ``stalls``) and its requests read after a stall (``read_after_stall``).
- A **loop-stall line** pair when the event loop, the one thread that answers
  every request, has not run for ``API_STALL_S`` while requests are in
  flight, with that thread's stack.
- The leading indicator ``api-slow``: an interval whose public API requests
  had a 90th percentile over ``NOTE_P90_S`` (``failures.record_note``).

On the request path (``ApiLatency``, on the event loop) the cost is a clock
read at each end, a bucket increment under a lock held for microseconds, a
copy of the open-runs list, and, for a slow request or one that closes an
interval, a job handed to the sender thread. Nothing on the request path
reads a store, a file or the network. Lines are built and sent on the sender
thread (``Sender``) and the watchdog thread (``Watchdog``), through
``sentry.api_line`` (scrubbed, counted in ``sentry.DROPS`` when lost); a
line that cannot be built or sent is printed and counted and never changes
an answer (``_safely``).
"""

import asyncio
import bisect
import collections
import concurrent.futures
import queue
import re
import secrets
import sys
import threading
import time
import traceback
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable, Deque, Dict, List, Optional, Tuple

from src import serving, settings
from src.failures import open_runs, sentry
from src.serving import RECEIVED, Read

# The histogram's upper bounds in seconds; a duration above the last is in
# ``b_inf``. Bounds from the report's figures: they tell 0.15 s from 0.35 s
# and 2 s from 140 s.
BOUNDS = (0.05, 0.1, 0.25, 0.5, 1.0, 2.0, 5.0, 10.0, 30.0, 60.0, 300.0)
BUCKETS = (
    "b_0_05", "b_0_1", "b_0_25", "b_0_5", "b_1", "b_2", "b_5", "b_10", "b_30", "b_60", "b_300", "b_inf",
)
# The route families: the public API by entity, then the rest. The pipeline's
# own routes, the failure check and /info are families of their own, so the
# scheduler's and the uptime monitor's calls stay out of the API's figures.
PUBLIC = ("team", "teams", "team_year", "event", "team_event", "match", "team_match", "year")
FAMILIES = PUBLIC + ("noteworthy", "upcoming", "info", "failure_check", "pipeline", "docs", "other")
STATES = ("open", "none")
_ENTITIES = {
    "team": "team", "teams": "teams", "team_year": "team_year", "team_years": "team_year",
    "event": "event", "events": "event", "team_event": "team_event", "team_events": "team_event",
    "match": "match", "matches": "match", "team_match": "team_match", "team_matches": "team_match",
    "year": "year", "years": "year",
}
_DOCS = ("/", "/docs", "/docs/oauth2-redirect", "/openapi.json", "/redoc")
_ENTITY = re.compile(r"/v3/([a-z_]+)(/|$)")

# The leading indicator ``api-slow``: an interval whose public API requests,
# all families together, number at least NOTE_MIN_REQUESTS and have a 90th
# percentile over NOTE_P90_S, the durations counting a stall's wait for the
# requests read after it (5.7 intervals a day in 30 days of Cloud Run's
# figures; with no run open the interval's 90th percentile has a 99th
# percentile of 3.7 s; the reasoning for the server's figure is in the
# design's "The leading indicator api-slow").
NOTE_SOURCE = "api"
NOTE_KIND = "api-slow"
NOTE_P90_S = 5.0
NOTE_MIN_REQUESTS = 10

# What a caller controls on a slow line is cut to a fixed size in UTF-8 bytes
# (``_cut``), and a method not in METHODS is ``OTHER``, so no caller can
# inflate a line: a slow line is at most MAX_LINE_BYTES (a test builds the
# largest one).
PATH_BYTES = 200
CLIENT_BYTES = 80
CF_WORKER_BYTES = 40
METHODS = ("GET", "HEAD", "POST", "PUT", "DELETE", "OPTIONS", "PATCH", "TRACE", "CONNECT")
MAX_LINE_BYTES = 2048
INSTANCE_CHARS = 12
STACK_FRAMES = 40
# The loop refreshes its heartbeat every BEAT_S; the watchdog reads it every
# WATCH_S; at most one stall pair is sent in STALL_GAP_S. Tests set BEAT_S.
BEAT_S = 0.5
WATCH_S = 0.1
STALL_GAP_S = 60.0
# The watchdog keeps its own heartbeat: a step between two of its readings
# longer than WATCH_S + WATCH_SLACK_S means the watchdog itself did not run
# (the process frozen between requests, as Cloud Run freezes it, or starved),
# so nothing in that step is evidence of a stalled loop. The loop is stalled
# only for the time the watchdog ran on time and saw its heartbeat overdue
# (``Watchdog.observe``, ``Latency.observed``).
WATCH_SLACK_S = 0.1
# Stalls kept for a slow line's ``loop_stall_s``: those of at least
# STALL_KEEP_S, the latest STALLS_KEPT. A stall is the heartbeat overdue, while
# the watchdog ran, by STALL_KEEP_S or more. A request first seen during such a
# stall, or within AFTER_STALL_S after the stall's end (the few loop turns in
# which connections accepted during it are set up), is read after the stall.
STALL_KEEP_S = 0.1
STALLS_KEPT = 128
AFTER_STALL_S = 0.1
FRONT_DOORS = {"popcornpenguins.com": "primary", "iterativerefinement.com": "legacy"}
METADATA_URL = "http://metadata.google.internal/computeMetadata/v1/instance/id"
METADATA_TIMEOUT_S = 2.0

# The clocks: durations on ``_mono``, intervals and days on ``_wall``; tests
# set both.
_mono: Callable[[], float] = time.monotonic
_wall: Callable[[], float] = time.time
_urlopen: Callable[..., Any] = urllib.request.urlopen


def _safely(work: Callable[[], Any]) -> Any:
    """Run ``work``; a fault in it (a line that cannot be built or sent, a
    record that cannot be written) is printed with its traceback and counted
    in ``sentry.DROPS``, which every summary line carries as
    ``sentry_drops``, and changes no answer (the design, "What a line never
    does"). None after a fault."""
    try:
        return work()
    except Exception:
        traceback.print_exc()
        sentry._dropped()
        print("sentry: not sent: API latency line")
        return None


def _cut(text: str, limit: int) -> str:
    """``text`` cut to at most ``limit`` bytes of UTF-8, never inside a
    character."""
    return text.encode("utf-8")[:limit].decode("utf-8", "ignore")


# --- the figures -----------------------------------------------------------------


def family(template: Optional[str]) -> str:
    """A route template's family; ``other`` for no route."""
    if template is None:
        return "other"
    if template in _DOCS:
        return "docs"
    if template == "/info":
        return "info"
    if template == "/v3/data/failures":
        return "failure_check"
    if template.startswith("/v3/data/") or template == "/v3/site/update_curr_year":
        return "pipeline"
    if template.startswith("/v3/site/noteworthy_matches"):
        return "noteworthy"
    if template.startswith("/v3/site/upcoming_matches"):
        return "upcoming"
    m = _ENTITY.match(template)
    if m is None or m.group(1) not in _ENTITIES:
        return "other"
    return _ENTITIES[m.group(1)]


def template_of(scope: Dict[str, Any]) -> Optional[str]:
    """The route template FastAPI matched (``/v3/team_year/{team}/{year}``),
    the path of a matched route without parameters (the API reference), or
    None when no route matched."""
    route = scope.get("route")
    if route is not None:
        return str(route.path)
    if "endpoint" in scope:
        return str(scope["path"])
    return None


class Histogram:
    """One family's and state's requests in an interval."""

    __slots__ = ("counts", "n", "c5xx", "c4xx", "c429", "max_s", "after_stall", "waited_max_s")

    def __init__(self) -> None:
        self.counts = [0] * len(BUCKETS)
        self.n = 0
        self.c5xx = 0
        self.c4xx = 0
        self.c429 = 0
        self.max_s = 0.0
        self.after_stall = 0
        self.waited_max_s = 0.0

    def add(self, seconds: float, status: int, waited_s: float = 0.0) -> None:
        self.counts[bisect.bisect_left(BOUNDS, seconds)] += 1
        self.n += 1
        if waited_s > 0:
            self.after_stall += 1
            self.waited_max_s = max(self.waited_max_s, waited_s)
        if status >= 500:
            self.c5xx += 1
        elif status >= 400:
            self.c4xx += 1
            if status == 429:
                self.c429 += 1
        if seconds > self.max_s:
            self.max_s = seconds

    def merge(self, other: "Histogram") -> None:
        self.counts = [a + b for a, b in zip(self.counts, other.counts)]
        self.n += other.n
        self.c5xx += other.c5xx
        self.c4xx += other.c4xx
        self.c429 += other.c429
        self.max_s = max(self.max_s, other.max_s)
        self.after_stall += other.after_stall
        self.waited_max_s = max(self.waited_max_s, other.waited_max_s)


def percentile(counts: List[int], p: float, max_s: float) -> float:
    """The ``p`` quantile of a histogram: the bucket where the rank falls,
    interpolated linearly inside it (the last bucket ends at ``max_s``), never
    above ``max_s``. 0 for no request."""
    total = sum(counts)
    if total == 0:
        return 0.0
    rank = p * total
    seen = 0
    for i, c in enumerate(counts):
        if c and seen + c >= rank:
            lo = 0.0 if i == 0 else BOUNDS[i - 1]
            hi = BOUNDS[i] if i < len(BOUNDS) else max_s
            if lo <= max_s < hi:
                hi = max_s
            return round(min(lo + (hi - lo) * (rank - seen) / c, max_s), 3)
        seen += c
    return round(max_s, 3)


@dataclass(frozen=True)
class Conf:
    """The settings, read once at start (``src/settings.py``; a ship sets them
    from ship.env)."""

    slow_s: float
    summary_s: int
    stall_s: float
    lines_per_day: int
    stalls_per_day: int

    @staticmethod
    def read() -> "Conf":
        return Conf(
            slow_s=float(settings.tunable("API_SLOW_S")),
            summary_s=int(settings.tunable("API_SUMMARY_S")),
            stall_s=float(settings.tunable("API_STALL_S")),
            lines_per_day=int(settings.tunable("API_LINES_PER_DAY")),
            stalls_per_day=int(settings.tunable("API_STALLS_PER_DAY")),
        )


# --- words -------------------------------------------------------------------------


def _secs(s: float) -> str:
    if s < 1:
        return f"{s:.2f} s"
    if s < 100:
        return f"{s:.1f} s"
    return f"{int(round(s)):,} s"


def _span(s: float) -> str:
    return f"{int(round(s))} s" if s < 90 else f"{int(round(s / 60))} min"


def _running(sources: List[str]) -> str:
    if not sources:
        return ""
    if len(sources) == 1:
        return f" while {sources[0]} was running"
    return f" while {', '.join(sources[:-1])} and {sources[-1]} were running"


def slow_message(method: str, route: str, seconds: float, status: int, sources: List[str], in_flight: int,
                 waited_s: float = 0.0) -> str:
    """``Slow API answer: GET /v3/matches took 18.4 s while cycle-current was
    running (23 in flight)``; a status other than 2xx is named. A request read
    after a stall took ``up to`` its duration, the stall's part named:
    ``took up to 14.2 s, 14.0 s of it unread behind a stall``."""
    answered = "" if 200 <= status < 300 else f"answered {status}, "
    took = (f"took up to {_secs(seconds)}, {_secs(waited_s)} of it unread behind a stall" if waited_s > 0
            else f"took {_secs(seconds)}")
    return (
        f"Slow API answer: {method} {route} {took}{_running(sources)}"
        f" ({answered}{in_flight} in flight)"
    )


def summary_message(fam: str, state: str, h: Histogram, interval_s: int, stalled_s: float = 0.0) -> str:
    """``API latency: team_year, 412 requests in 5 min, median 0.15 s, 90% 0.42 s,
    max 1.9 s (no run open)``; with a stall in the interval, ``(no run open;
    the loop stalled 14 s, 9 requests read after a stall: their times are
    upper bounds)``."""
    p50 = percentile(h.counts, 0.5, h.max_s)
    p90 = percentile(h.counts, 0.9, h.max_s)
    run = "a run open" if state == "open" else "no run open"
    stalled = ""
    if stalled_s >= STALL_KEEP_S or h.after_stall:
        stalled = (f"; the loop stalled {_secs(stalled_s)}, {h.after_stall:,} request"
                   f"{'' if h.after_stall == 1 else 's'} read after a stall: their times are upper bounds")
    return (
        f"API latency: {fam}, {h.n:,} request{'' if h.n == 1 else 's'} in {_span(interval_s)},"
        f" median {_secs(p50)}, 90% {_secs(p90)}, max {_secs(h.max_s)} ({run}{stalled})"
    )


def stall_start_message(age: float, sources: List[str], in_flight: int) -> str:
    return (
        f"Server stalled: its request thread has not run for {_span(age)}{_running(sources)}"
        f" ({in_flight} in flight)"
    )


def stall_end_message(seconds: float, in_flight: int) -> str:
    return f"Server stall ended: its request thread did not run for {_span(seconds)} ({in_flight} in flight)"


# --- the instance ------------------------------------------------------------------

_instance_lock = threading.Lock()
_instance: List[str] = []


def _read_instance() -> str:
    """The Cloud Run instance, its first INSTANCE_CHARS characters, from the
    metadata server; ``local`` outside production. Read off the request path,
    once. One that cannot be read is ``unread`` on every line of the process
    and printed: a figure of the lines only."""
    if settings.mode() != "production":
        return "local"
    req = urllib.request.Request(METADATA_URL, headers={"Metadata-Flavor": "Google"})
    try:
        with _urlopen(req, timeout=METADATA_TIMEOUT_S) as resp:
            return resp.read().decode("ascii")[:INSTANCE_CHARS]
    except (OSError, ValueError) as e:
        print(f"API LINES instance not read from the metadata server: {type(e).__name__}")
        return "unread"


def instance() -> str:
    with _instance_lock:
        if not _instance:
            _instance.append(_read_instance())
        return _instance[0]


def _instance_attrs() -> Dict[str, Any]:
    return {"instance": instance(), "revision": settings.tunable("K_REVISION")}


def _pipeline_attrs(runs: List[Tuple[str, str, float]], at: float) -> Dict[str, Any]:
    """The runs open when a request arrived (``at`` on the open runs' clock)."""
    return {
        "pipeline_open": ",".join(r[0] for r in runs),
        "pipeline_run": ",".join(r[1] for r in runs),
        "pipeline_open_s": round(at - runs[0][2], 1) if runs else 0,
    }


def _iso(epoch_s: float) -> str:
    return datetime.fromtimestamp(epoch_s, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# --- the sender ----------------------------------------------------------------------


class Sender:
    """One thread that builds and sends the lines, in order, off the event
    loop. ``submit`` only puts a job on a queue."""

    def __init__(self) -> None:
        self._queue: "queue.SimpleQueue[Tuple[Callable[[], Any], concurrent.futures.Future]]" = queue.SimpleQueue()
        self._lock = threading.Lock()
        self._thread: Optional[threading.Thread] = None

    def submit(self, job: Callable[[], Any]) -> "concurrent.futures.Future[None]":
        done: "concurrent.futures.Future[None]" = concurrent.futures.Future()
        self._queue.put((job, done))
        if self._thread is None:
            with self._lock:
                if self._thread is None:
                    self._thread = threading.Thread(target=self._run, name="api-lines", daemon=True)
                    self._thread.start()
        return done

    def _run(self) -> None:
        while True:
            job, done = self._queue.get()
            _safely(job)
            done.set_result(None)


# --- the process's figures -------------------------------------------------------------


class _Arrival:
    __slots__ = ("t0", "timed_from", "waited_s", "in_flight", "runs", "runs_at", "first")

    def __init__(self, t0: float, timed_from: str, waited_s: float, in_flight: int,
                 runs: List[Tuple[str, str, float]], runs_at: float, first: bool) -> None:
        self.t0 = t0
        self.timed_from = timed_from
        self.waited_s = waited_s
        self.in_flight = in_flight
        self.runs = runs
        self.runs_at = runs_at
        self.first = first


# A closed interval: its index, its histograms, and the instance's stalls that
# ended in it (seconds the heartbeat was late, and how many).
Closed = Tuple[int, Dict[Tuple[str, str], "Histogram"], float, int]


class Latency:
    """This process's API latency: requests in flight (from when the protocol
    first saw them), the open interval's histograms, the heartbeat of the
    event loop and its stalls, and the sender and watchdog."""

    def __init__(self, conf: Conf) -> None:
        self.conf = conf
        self.started = _mono()
        self.in_flight = 0
        self.seen = 0
        self._lock = threading.Lock()
        self._interval: Optional[int] = None
        self._hists: Dict[Tuple[str, str], Histogram] = {}
        # The stalls not yet on a summary line, by the interval each ended in:
        # interval -> [seconds, count] (event loop writes, under _lock).
        self._stall_book: Dict[int, List[float]] = {}
        # When the loop was last seen running (a beat, or a request first seen
        # outside a stall), the start of a stall still under way, and the last
        # stall that ended: (last seen before it, its end, its observed
        # length). Event loop only.
        self._last_seen: Optional[float] = None
        self._stall_from: Optional[float] = None
        self._after: Optional[Tuple[float, float, float]] = None
        # The watchdog's view of the loop (written by the watchdog thread as
        # one tuple, read on the loop): the heartbeat it last saw, and the
        # seconds after that beat was due during which the watchdog ran on
        # time and the loop did not beat.
        self.observed: Tuple[Optional[float], float] = (None, 0.0)
        # The slow lines' ceiling (sender thread only): UTC day, lines sent, held.
        self._slow_day = -1
        self._slow_sent = 0
        self.slow_held = 0
        # The heartbeat (event loop only, read by the watchdog).
        self.last_beat: Optional[float] = None
        self.beaten = threading.Event()
        self.loop_thread: Optional[int] = None
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._beat_handle: Optional[asyncio.TimerHandle] = None
        self._stalls: Deque[Tuple[float, float]] = collections.deque(maxlen=STALLS_KEPT)
        self.sender = Sender()
        self.watchdog = Watchdog(self)

    # The request path (event loop).

    def held_s(self, beat: Optional[float]) -> float:
        """The seconds the watchdog saw the loop held since the heartbeat
        ``beat`` was due (0 when its view is of another beat)."""
        seen, held = self.observed
        return held if beat is not None and seen == beat else 0.0

    def seen_at(self, t: float) -> float:
        """The protocol first saw a request's bytes or connection at ``t`` (on
        the event loop): the upper bound of its unseen wait. While the
        heartbeat is overdue and the watchdog saw the loop held for
        STALL_KEEP_S or more, a stall is ending in this loop turn, and whatever
        is first seen now may have waited from when the loop was last seen
        running, but no longer than the watchdog saw it held; likewise within
        AFTER_STALL_S after a stall's end. A heartbeat overdue with no such
        observation is a process that was frozen or starved (between requests
        Cloud Run gives it no CPU): nothing can have waited on the loop then,
        and the request waited 0. Otherwise 0, and the loop is seen running at
        ``t``."""
        if self.last_beat is None:
            return 0.0
        if t - self.last_beat >= BEAT_S + STALL_KEEP_S:
            held = self.held_s(self.last_beat)
            if held >= STALL_KEEP_S:
                if self._stall_from is None:
                    self._stall_from = self.last_beat if self._last_seen is None else self._last_seen
                return round(min(t - self._stall_from, held), 3)
        elif self._after is not None and t - self._after[1] <= AFTER_STALL_S:
            before, end, held = self._after
            return round(min(t - before, held + (t - end)), 3)
        self._last_seen = t
        return 0.0

    def read_started(self, read: Read) -> None:
        """A request read and started by the protocol: counted in flight from
        now, with the requests in flight before it."""
        read.in_flight = self.in_flight
        read.counted = True
        self.in_flight += 1

    def arrive(self) -> _Arrival:
        started = _mono()
        read = RECEIVED.get()
        own = read is not None and not read.claimed and read.t <= started
        if read is not None and own:
            waited = read.waited_s
            t0, timed_from = read.t - waited, "stall" if waited > 0 else "read"
            in_flight = read.in_flight if read.counted else self.in_flight
            counted = read.counted
        else:
            t0, timed_from, waited, in_flight, counted = started, "app", 0.0, self.in_flight, False
        arrival = _Arrival(t0, timed_from, waited, in_flight, open_runs.snapshot(), open_runs._clock(),
                           self.seen == 0)
        if read is not None and own:
            read.claimed = True
        if not counted:
            self.in_flight += 1
        self.seen += 1
        return arrival

    def depart(self, a: _Arrival, scope: Dict[str, Any], status: int, size: int,
               end: Optional[float]) -> Optional["concurrent.futures.Future[None]"]:
        """Count the request; hand a slow line, and the lines of an interval it
        closed, to the sender. The future of the closed interval's lines, which
        the middleware waits for (bounded), else None."""
        self.in_flight -= 1
        finished = _mono() if end is None else end
        seconds = max(0.0, finished - a.t0)
        template = template_of(scope)
        fam = family(template)
        state = "open" if a.runs else "none"
        idx = int(_wall() // self.conf.summary_s)
        closed: Optional[Closed] = None
        with self._lock:
            if self._interval is not None and idx != self._interval and self._hists:
                closed = (self._interval, self._hists, *self._take_stalls(self._interval))
                self._hists = {}
            self._interval = idx
            h = self._hists.get((fam, state))
            if h is None:
                h = self._hists[(fam, state)] = Histogram()
            h.add(seconds, status, a.waited_s)
        if seconds >= self.conf.slow_s and fam != "pipeline":
            request = self._slow_request(a, scope, template, fam, status, size, seconds, finished)
            self.sender.submit(lambda: self._send_slow(request))
        if closed is None:
            return None
        to_send = closed
        return self.sender.submit(lambda: self.send_summary(to_send))

    def _slow_request(self, a: _Arrival, scope: Dict[str, Any], template: Optional[str], fam: str,
                      status: int, size: int, seconds: float, finished: float) -> Dict[str, Any]:
        """What a slow line needs, read from the request (a bounded scan of
        its headers and of the kept stalls)."""
        cf_worker = ""
        client = ""
        for k, v in scope.get("headers", ()):
            if k == b"cf-worker":
                cf_worker = _cut(v.decode("latin-1"), CF_WORKER_BYTES)
            elif k == b"user-agent":
                client = _cut(v.decode("latin-1"), CLIENT_BYTES)
        query = scope.get("query_string", b"")
        path = str(scope.get("path", "")) + ("?" + query.decode("latin-1") if query else "")
        method = str(scope.get("method", ""))
        return {
            "method": method if method in METHODS else "OTHER",
            "route": template if template is not None else "unmatched",
            "family": fam,
            "path": _cut(path, PATH_BYTES),
            "status": status,
            "duration_s": round(seconds, 3),
            "waited_s": round(a.waited_s, 3),
            "response_bytes": size,
            "front_door": FRONT_DOORS.get(cf_worker, "direct" if not cf_worker else "unknown"),
            "cf_worker": cf_worker,
            "client": client,
            "instance_age_s": int(max(0.0, a.t0 - self.started)),
            "first_request": a.first,
            "in_flight": a.in_flight,
            "timed_from": a.timed_from,
            "loop_stall_s": self._stall_during(a.t0, finished),
            "_runs": a.runs,
            "_runs_at": a.runs_at,
        }

    def _stall_during(self, t0: float, end: float) -> float:
        """The longest time the event loop did not run within [t0, end],
        counting a stall still unrecorded (the loop has not beaten since), no
        longer than the watchdog saw it held."""
        longest = 0.0
        for stopped, length in self._stalls:
            if stopped > t0 and stopped - length < end:
                longest = max(longest, min(stopped, end) - max(stopped - length, t0))
        if self.last_beat is not None:
            unrecorded = min(end - max(self.last_beat + BEAT_S, t0), self.held_s(self.last_beat))
            longest = max(longest, unrecorded)
        return round(max(0.0, longest), 3)

    def take_open(self) -> Optional[Closed]:
        """The open interval's histograms, for a clean shutdown."""
        with self._lock:
            if self._interval is None or not self._hists:
                return None
            closed = (self._interval, self._hists, *self._take_stalls(None))
            self._hists = {}
            return closed

    def _take_stalls(self, upto: Optional[int]) -> Tuple[float, int]:
        """The booked stalls that ended in interval ``upto`` or before (every
        one for None), removed from the book (under _lock): a stall that ended
        after the interval's boundary waits for its own interval's lines."""
        seconds, count = 0.0, 0
        for idx in [i for i in self._stall_book if upto is None or i <= upto]:
            s, n = self._stall_book.pop(idx)
            seconds += s
            count += int(n)
        return seconds, count

    # The heartbeat (event loop).

    def start_beat(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop
        self.loop_thread = threading.get_ident()
        self.last_beat = None
        self._beat()

    def stop_beat(self) -> None:
        if self._beat_handle is not None:
            self._beat_handle.cancel()
        self._loop = None
        self._beat_handle = None
        self.last_beat = None

    def _beat(self) -> None:
        """The heartbeat. A beat later than due is a stall only for the time
        the watchdog ran and saw it overdue (``observed``): a gap in which the
        watchdog did not run either is the process frozen or starved, not the
        loop held, and is not counted."""
        now = _mono()
        if self.last_beat is not None:
            held = min(now - self.last_beat - BEAT_S, self.held_s(self.last_beat))
            if held >= STALL_KEEP_S:
                self._stalls.append((now, held))
                before = self._stall_from
                if before is None:
                    before = self.last_beat if self._last_seen is None else self._last_seen
                self._after = (before, now, held)
                idx = int(_wall() // self.conf.summary_s)
                with self._lock:
                    book = self._stall_book.setdefault(idx, [0.0, 0])
                    book[0] += held
                    book[1] += 1
        self._stall_from = None
        self._last_seen = now
        self.last_beat = now
        self.beaten.set()
        if self._loop is not None:
            self._beat_handle = self._loop.call_later(BEAT_S, self._beat)

    # The lines (sender thread).

    def _slow_allowed(self) -> bool:
        day = int(_wall() // 86400)
        if day != self._slow_day:
            self._slow_day, self._slow_sent, self.slow_held = day, 0, 0
        if self._slow_sent >= self.conf.lines_per_day:
            self.slow_held += 1
            if self.slow_held == 1:
                print(f"sentry: slow API lines past API_LINES_PER_DAY ({self.conf.lines_per_day}) on "
                      f"{_iso(day * 86400)[:10]}; held back")
            return False
        self._slow_sent += 1
        return True

    def _send_slow(self, r: Dict[str, Any]) -> None:
        if not self._slow_allowed():
            return
        runs = r.pop("_runs")
        attrs = {"event": "slow", **r, **_pipeline_attrs(runs, r.pop("_runs_at")), **_instance_attrs()}
        message = slow_message(r["method"], r["route"], r["duration_s"], r["status"], [x[0] for x in runs],
                               r["in_flight"], r["waited_s"])
        sentry.api_line(message, attrs)

    def send_summary(self, closed: Closed) -> None:
        """A closed interval's lines, one per family and state, then the
        leading indicator, each sent through the SDK at once (bounded by
        RUN_FLUSH_S): Cloud Run gives the process CPU only while a request is
        in flight."""
        idx, hists, stalled_s, stalls_n = closed
        interval_s = self.conf.summary_s
        common = {
            "interval_start": _iso(idx * interval_s),
            "interval_s": interval_s,
            # The instance's, the same on each of the interval's lines.
            "stalled_s": round(stalled_s, 3),
            "stalls": stalls_n,
            **_instance_attrs(),
            "slow_lines_held": self.slow_held,
            "stall_pairs_held": self.watchdog.held,
            "sentry_drops": sentry.DROPS,
        }
        public = Histogram()
        for (fam, state), h in sorted(hists.items()):
            if fam in PUBLIC:
                public.merge(h)
            attrs: Dict[str, Any] = {
                "event": "summary",
                "family": fam,
                "state": state,
                "count": h.n,
                "count_5xx": h.c5xx,
                "count_4xx": h.c4xx,
                "count_429": h.c429,
                "p50_s": percentile(h.counts, 0.5, h.max_s),
                "p90_s": percentile(h.counts, 0.9, h.max_s),
                "p99_s": percentile(h.counts, 0.99, h.max_s),
                "max_s": round(h.max_s, 3),
                "read_after_stall": h.after_stall,
                "waited_max_s": round(h.waited_max_s, 3),
                **dict(zip(BUCKETS, h.counts)),
                **common,
            }
            sentry.api_line(summary_message(fam, state, h, interval_s, stalled_s), attrs)
        sentry.flush_run_lines()
        if public.n >= NOTE_MIN_REQUESTS and percentile(public.counts, 0.9, public.max_s) > NOTE_P90_S:
            from src import failures

            failures.record_note(NOTE_SOURCE, NOTE_KIND)
            sentry.flush_run_lines()


# --- the watchdog ----------------------------------------------------------------------


def stack_of(thread_id: Optional[int]) -> List[str]:
    """Where a thread is, innermost frame first: file, line and function of
    at most STACK_FRAMES frames, no variables; read only, nothing of the
    thread is changed or waited for."""
    frame = None if thread_id is None else sys._current_frames().get(thread_id)
    out: List[str] = []
    while frame is not None and len(out) < STACK_FRAMES:
        code = frame.f_code
        out.append(f"{_short(code.co_filename)}:{frame.f_lineno} {code.co_name}")
        frame = frame.f_back
    return out


def stack_attributes(frames: List[str]) -> Dict[str, Any]:
    """A stack as a line's attributes: each frame its own attribute, ``stack_00``
    innermost, and ``frames``, their count. Sentry's server-side data scrubber
    replaces a whole value that contains a word such as ``auth``, ``secret`` or
    ``credentials`` with ``[Filtered]`` (a frame in ``google/auth/…`` holds one), so
    one joined stack was lost whole to one such frame (the stall of Tue 12-15
    17:53 PT); apart, such a frame costs itself alone. Secrets are still removed
    from every frame by ``sentry.scrub``."""
    attrs: Dict[str, Any] = {f"stack_{i:02d}": frame for i, frame in enumerate(frames)}
    attrs["frames"] = len(frames)
    return attrs


_LIBRARY = re.compile(r"^.*/(?:site-packages|lib/python3\.\d+)/")


def _short(path: str) -> str:
    """A frame's file as the reader needs it: a library's from its package,
    the mirror's from the backend folder (``/app`` in the image)."""
    short = _LIBRARY.sub("", path)
    if short != path:
        return short
    for marker in ("/backend/", "/app/"):
        if marker in path:
            return path.split(marker, 1)[1]
    return path


@dataclass
class _Stall:
    since: float
    sent: bool
    id: str
    held: float


class Watchdog:
    """A thread that reads the event loop's heartbeat every WATCH_S, keeps
    its own heartbeat (the time of its previous reading), and reports a
    stall: ``stall-start`` once it has seen the loop held for ``API_STALL_S``
    while requests are in flight, with the loop thread's stack, sent and
    flushed at once (it survives a worker killed at the end); ``stall-end``
    when the loop runs again. The loop is held only for the time the watchdog
    itself ran on time and saw the heartbeat overdue (``observe``): a process
    frozen between requests, or starved, stops both threads, and that time is
    no stall. It only reads: the heartbeat, the in-flight count, the open
    runs and the thread's frames. At most one pair in STALL_GAP_S (later ones
    are counted in the next start line's ``stalls_folded``) and
    ``API_STALLS_PER_DAY`` pairs a UTC day (past it, counted in
    ``stall_pairs_held``)."""

    def __init__(self, latency: Latency) -> None:
        self.lat = latency
        self.stall: Optional[_Stall] = None
        self.folded = 0
        self.held = 0
        self._day = -1
        self._pairs = 0
        self._last_pair: Optional[float] = None
        self._previous: Optional[float] = None
        self._thread: Optional[threading.Thread] = None
        self._stop = threading.Event()

    def start(self) -> None:
        if self._thread is None:
            self._stop = threading.Event()
            self._thread = threading.Thread(target=self._run, args=(self._stop,), name="api-stall-watchdog",
                                            daemon=True)
            self._thread.start()

    def stop(self) -> None:
        """Stop the thread after its current reading (tests; a new process
        starts its own)."""
        if self._thread is not None:
            self._stop.set()
            self._thread = None

    def _run(self, stop: threading.Event) -> None:
        while not stop.wait(WATCH_S):
            _safely(self.check)

    def observe(self, now: float) -> None:
        """One reading at ``now``: if the watchdog's previous reading was on
        time (within WATCH_S + WATCH_SLACK_S), the process ran through the
        step, so the part of it after the heartbeat was due, with no beat, is
        time the loop was held; a late step is time the watchdog did not run
        either (frozen or starved) and adds nothing. Published as one tuple,
        ``Latency.observed``, for the loop to read."""
        lat = self.lat
        beat = lat.last_beat
        previous, self._previous = self._previous, now
        if beat is None:
            lat.observed = (None, 0.0)
            return
        seen, held = lat.observed
        if seen != beat:
            held = 0.0
        if previous is not None and now - previous <= WATCH_S + WATCH_SLACK_S:
            overdue_from = max(previous, beat + BEAT_S)
            if now > overdue_from:
                held += now - overdue_from
        lat.observed = (beat, held)

    def _allowed(self, now: float) -> bool:
        day = int(_wall() // 86400)
        if day != self._day:
            self._day, self._pairs, self.held = day, 0, 0
        if self._last_pair is not None and now - self._last_pair < STALL_GAP_S:
            self.folded += 1
            return False
        if self._pairs >= self.lat.conf.stalls_per_day:
            self.held += 1
            return False
        self._pairs += 1
        self._last_pair = now
        return True

    def check(self) -> None:
        lat = self.lat
        now = _mono()
        self.observe(now)
        beat = lat.last_beat
        if beat is None or lat.loop_thread is None:
            return
        if self.stall is None:
            age = lat.held_s(beat)
            if age > lat.conf.stall_s and lat.in_flight > 0:
                self._begin(beat, age, now)
        elif beat > self.stall.since:
            self._end(beat)
        else:
            self.stall.held = lat.held_s(beat)

    def _begin(self, beat: float, age: float, now: float) -> None:
        sent = self._allowed(now)
        self.stall = _Stall(since=beat, sent=sent, id=secrets.token_hex(4), held=age)
        if not sent:
            return
        lat = self.lat
        frames = stack_of(lat.loop_thread)
        runs = open_runs.snapshot()
        in_flight = lat.in_flight
        attrs = {
            "event": "stall-start",
            "stall": self.stall.id,
            "stall_s": round(age, 1),
            "in_flight": in_flight,
            **_pipeline_attrs(runs, open_runs._clock()),
            **_instance_attrs(),
            **stack_attributes(frames),
            "stalls_folded": self.folded,
            "stall_pairs_held": self.held,
        }
        self.folded = 0
        sentry.api_line(stall_start_message(age, [r[0] for r in runs], in_flight), attrs, level="warning")
        sentry.flush_run_lines()

    def _end(self, beat: float) -> None:
        stall, self.stall = self.stall, None
        if stall is None or not stall.sent:
            return
        # What the watchdog saw of it: the time it ran and the loop did not.
        seconds = stall.held
        in_flight = self.lat.in_flight
        attrs = {
            "event": "stall-end",
            "stall": stall.id,
            "stall_s": round(seconds, 1),
            "in_flight": in_flight,
            **_instance_attrs(),
        }
        sentry.api_line(stall_end_message(seconds, in_flight), attrs, level="warning")
        sentry.flush_run_lines()


# --- the process -------------------------------------------------------------------------

LATENCY = Latency(Conf.read())


class _Hook(serving.Hook):
    """The protocol's calls (``src/serving.py``), to this process's figures."""

    def seen(self, t: float) -> float:
        return LATENCY.seen_at(t)

    def started(self, read: Read) -> None:
        LATENCY.read_started(read)


serving.HOOK = _Hook()


def reset_for_tests(conf: Optional[Conf] = None) -> Latency:
    global LATENCY
    LATENCY.stop_beat()
    LATENCY.watchdog.stop()
    LATENCY = Latency(conf or Conf.read())
    return LATENCY


def start() -> None:
    """At the app's start, on the event loop: the heartbeat and the watchdog."""
    LATENCY.start_beat(asyncio.get_running_loop())
    LATENCY.watchdog.start()


async def _bounded(done: "concurrent.futures.Future[None]") -> None:
    """Wait for the sender, at most RUN_FLUSH_S, without holding the loop."""
    await asyncio.wait({asyncio.wrap_future(done)}, timeout=sentry.RUN_FLUSH_S)


async def shutdown() -> None:
    """At a clean shutdown (SIGTERM, which Cloud Run follows with 10 s of
    CPU): the open interval's lines, waited for at most RUN_FLUSH_S."""
    lat = LATENCY
    lat.stop_beat()
    closed = _safely(lat.take_open)
    if closed is not None:
        await _bounded(lat.sender.submit(lambda: lat.send_summary(closed)))


class ApiLatency:
    """The middleware: times every HTTP request from when the server read it
    (``serving.RECEIVED``) to when its answer's last byte was handed on, and
    counts it (``Latency``). Plain ASGI; the answer passes through unchanged."""

    def __init__(self, app: Any) -> None:
        self.inner = app

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            await self.inner(scope, receive, send)
            return
        lat = LATENCY
        arrival = _safely(lat.arrive)
        box: List[Any] = [0, 0, None]

        async def timed_send(message: Any) -> None:
            kind = message["type"]
            if kind == "http.response.start":
                box[0] = message["status"]
            elif kind == "http.response.body":
                box[1] += len(message.get("body", b""))
            await send(message)
            if kind == "http.response.body" and not message.get("more_body", False):
                box[2] = _mono()

        try:
            await self.inner(scope, receive, timed_send)
        finally:
            if arrival is not None:
                # No answer started: an error no route caught, which Starlette
                # answers 500 outside this middleware.
                status = box[0] or 500
                done = _safely(lambda: lat.depart(arrival, scope, status, box[1], box[2]))
                if done is not None:
                    await _bounded(done)
            else:
                # arrive failed (printed and counted): a request the protocol
                # counted at its read leaves the count all the same.
                read = RECEIVED.get()
                if read is not None and read.counted and not read.claimed:
                    lat.in_flight -= 1

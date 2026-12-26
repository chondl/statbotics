"""The real watcher in the contained watcher run (`matchday.contained_watcher`, the default
when it is given production's folder): `src.watcher`'s own `Watcher`, built as
`python -m src.watcher` builds the plain process (`WATCHER_GRANT=none`), cycling on the
clock the harness moves, every outside system a fake:

- **TBA**: the stand-in's `timeline.answer` at the calendar clock (`StandInTBA`, mounted on
  `src.tba.main.session`), with the run's disturbances and posting scenario; an answer drawn
  as never sent is the read time-out the watcher's client would meet. Its waits are not
  waited: a contained run judges no timing.
- **R2**: `site_store.FAKE` and `PRIVATE_FAKE`, their objects on disk (`contained.OnDisk`), so
  a whole day's versioned files are not all held in memory.
- **The row store**: `tests/fake_row_store.py`, the day's season and the teams held whole.
- **Google's storage**: production's past seasons (`contained.load_production`), from which
  the reprocess job's copy (`src.watcher.seed_copy`) is made before the day, and in which the
  tick's comparison cycles keep their tables, snapshot and index. The watcher itself reads
  none of it.

**The comparison** (`Comparison`): at each moment of `contained_watcher.comparison_points`
(every whole hour of the day's window and its end), at the first cycle of a running watcher
at or after it, the watcher's writes are waited for and its rows (the fake row store's, of
the season and the teams) and prepared files (every file its index names, every fixed-name
file, every live copy, read from the site bucket) are compared with the tick's own
whole-season publish of the same answers at the same clock (`src.data.main`'s full current
cycle, run twice so the tables it reads are its own, its rows as the tick builds them, into
its own site bucket). The home files are compared without their stamps (`changed_at`,
`checked_at`), the one exclusion. A difference is named with its row or file and the first
fields that differ.

**The figures** (`Figures`): per cycle, the rows and files written for the cycle's batches
(by the writers, which run beside the next cycles), the fixed-name files among them, the
addresses a starter would purge (the plain process purges nothing), the stand-in's asks,
and the seconds spent computing the season, rendering, building rows and writing; the
watcher process's resident memory after each cycle and its peak.
"""
import json
import pickle
import resource
import threading
import time
import zlib
from contextlib import ExitStack
from datetime import datetime, timezone
from collections.abc import MutableMapping
from pathlib import Path
from typing import Any, Callable, Dict, Iterator, List, Optional, Tuple
from urllib.parse import quote, unquote

import requests
import zstandard
from requests.adapters import BaseAdapter
from requests.structures import CaseInsensitiveDict

from matchday.recording import Recording
from matchday.stand_in import timeline

# Stamps of when a file was written or checked, not of what it holds: the home files'.
STAMPS = ("changed_at", "checked_at")
# The most addresses one purge request names (the design's details, "Writing").
PURGE_ADDRESSES = 100


def rss_mb() -> float:
    """This process's resident memory now, from Linux's `/proc`."""
    with open("/proc/self/status", encoding="utf-8") as f:
        for line in f:
            if line.startswith("VmRSS:"):
                return int(line.split()[1]) / 1024
    raise RuntimeError("/proc/self/status holds no VmRSS")


def peak_mb() -> float:
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024


# --- the site bucket shared with the upload process -----------------------------------------


class FolderObjects(MutableMapping):
    """The site bucket's objects as files in a folder, named as the upload process's
    `src.watcher.uploads.FolderMirror` names them, so the watcher's process (its index, live
    copies and reads) and its upload process (its puts) share one bucket.

    The keys are held in memory (`names`): those this process writes, and those the upload
    process reports written (`noted`, from each batch's answer). A whole day leaves about half
    a million files in the folder; listing it at each read of the bucket's keys took a cycle
    from tens of seconds to minutes."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        folder.mkdir(parents=True, exist_ok=True)
        self.names = {unquote(p.name) for p in folder.iterdir() if not p.name.startswith(".part-")}
        self.lock = threading.Lock()

    def noted(self, keys: List[str]) -> None:
        with self.lock:
            self.names.update(keys)

    def with_prefix(self, prefix: str) -> List[str]:
        with self.lock:
            return sorted(k for k in self.names if k.startswith(prefix))

    def _path(self, key: Any) -> Path:
        return self.folder / quote(key, safe="")

    def __setitem__(self, key: Any, data: bytes) -> None:
        part = self.folder / f".part-{threading.get_ident()}"
        part.write_bytes(bytes(data))
        part.replace(self._path(key))
        with self.lock:
            self.names.add(key)

    def __getitem__(self, key: Any) -> bytes:
        path = self._path(key)
        if not path.exists():
            raise KeyError(key)
        return path.read_bytes()

    def __delitem__(self, key: Any) -> None:
        path = self._path(key)
        if not path.exists():
            raise KeyError(key)
        path.unlink()
        with self.lock:
            self.names.discard(key)

    def __contains__(self, key: object) -> bool:
        with self.lock:
            return key in self.names

    def __iter__(self) -> Iterator[Any]:
        with self.lock:
            return iter(sorted(self.names))

    def __len__(self) -> int:
        with self.lock:
            return len(self.names)


def share_site(site: Any, objects: FolderObjects) -> None:
    """`site` (a `FakeMirror`) on `objects`, its listing by prefix from the held keys."""
    site.objects = objects
    site.list = lambda prefix: [(k, site.created.get(k)) for k in objects.with_prefix(prefix)]


# --- TBA -------------------------------------------------------------------------------------


class StandInTBA(BaseAdapter):
    """The stand-in's answers behind TBA's session, at the calendar clock."""

    def __init__(self, rec: Recording, dist: Any) -> None:
        super().__init__()
        self.rec = rec
        self.dist = dist
        self.asks = 0
        self.unrecorded: List[str] = []
        self.lock = threading.Lock()

    def send(self, request: Any, **kwargs: Any) -> requests.Response:
        import src.tba.main as tba_main
        from src import clock

        path = request.url[len(tba_main.read_prefix):].partition("?")[0]
        with self.lock:
            self.asks += 1
        got = timeline.answer(self.rec, path, clock.now(), self.dist)
        if got is None:
            with self.lock:
                self.unrecorded.append(path)
            return self._response(request, 404, b"", None)
        if got.no_answer:
            raise requests.exceptions.ReadTimeout(f"the stand-in sends no answer to {path}")
        if got.status == 200 and request.headers.get("If-None-Match") == got.etag:
            return self._response(request, 304, b"", got.etag)
        return self._response(request, got.status, got.body, got.etag)

    @staticmethod
    def _response(request: Any, status: int, body: bytes, etag: Optional[str]) -> requests.Response:
        r = requests.Response()
        r.status_code = status
        r.headers = CaseInsensitiveDict({} if etag is None else {"ETag": etag})
        r._content = body
        r.encoding = "utf-8"
        r.url = request.url
        r.request = request
        return r

    def close(self) -> None:
        return None


# --- the row store, as the conductor reads it -------------------------------------------------


class _Rows:
    def __init__(self, store: Any) -> None:
        self.store = store

    def get(self, name: str) -> Optional[Tuple[bytes, str]]:
        table, _, key = name.partition("/")
        row = self.store.rows.get(table, {}).get(key)
        return None if row is None else (row["body"].encode("utf-8"), row["cols"].get("event"))


class RowView:
    """The fake row store's main store as `contained_watcher.ContainedHttp` reads it: a row's
    answer and event by `{table}/{key}`, a table's answers of one event, and the meta."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self.rows = _Rows(store)

    def meta(self) -> Dict[str, Any]:
        return {"in_force": self.store.in_force, "writing": self.store.writing,
                "committed_at": self.store.committed_at}

    def listed(self, table: str, event: str) -> List[Any]:
        return [json.loads(r["body"]) for _, r in sorted(self.store.rows.get(table, {}).items())
                if r["cols"].get("event") == event]


def row_store(season: int, wall_iso: Callable[[], str], token: str) -> Any:
    """The fake row store, the day's season and the teams held whole, its commits stamped
    with the harness's wall clock (the conductor reads `committed_at`)."""
    from tests.fake_row_store import FakeRowStore

    class Stamped(FakeRowStore):
        def _commit(self, store: Any, n: int) -> Dict[str, Any]:
            out = super()._commit(store, n)
            if store.committed_at == "fake":
                store.committed_at = wall_iso()
            return out

    return Stamped(token, keep_whole=lambda table, cols: table == "teams" or cols.get("year") == season)


# --- the figures -------------------------------------------------------------------------------


PROCESS_STRIDE = 100_000  # keys of one watcher process's cycles: process * stride + cycle


class Figures:
    """Each cycle's figures (module docstring)."""

    def __init__(self) -> None:
        self.cycles: Dict[int, Dict[str, Any]] = {}
        self.lock = threading.Lock()
        self.current: Optional[int] = None
        self.rebuilds: List[float] = []
        self.rss: List[float] = []

    def key(self, n: int) -> int:
        """The figures' key of the cycle numbered `n` by the watcher process running now: each
        process (a start, the restart) numbers its cycles from 1, so the number alone would
        join different processes' cycles."""
        return len(self.rebuilds) * PROCESS_STRIDE + n

    def _at(self, key: int) -> Dict[str, Any]:
        return self.cycles.setdefault(key, {
            "cycle": key % PROCESS_STRIDE, "process": key // PROCESS_STRIDE, "compute_s": 0.0, "render_s": 0.0, "rows_plan_s": 0.0,
            "rows_build_s": 0.0, "rows_write_s": 0.0, "rows_plan_cpu_s": 0.0,
            "files_write_s": 0.0, "compute_cpu_s": 0.0, "render_cpu_s": 0.0, "rows_build_cpu_s": 0.0,
            "rows_write_cpu_s": 0.0, "files_write_cpu_s": 0.0, "rows_sent": 0, "files_written": 0, "fixed_files": 0, "purge_addresses": 0,
            "purge_requests": 0, "asks": 0})

    def add(self, n: int, name: str, value: float) -> None:
        with self.lock:
            self._at(n)[name] += value

    def timed(self, name: str, fn: Callable[..., Any]) -> Callable[..., Any]:
        """`fn`, its seconds added to the cycle under way: wall seconds under `name`, and the
        calling thread's processor seconds under `name` with `_cpu` (which a busy machine
        does not lengthen)."""
        def run(*args: Any, **kwargs: Any) -> Any:
            started, cpu = time.monotonic(), time.thread_time()
            try:
                return fn(*args, **kwargs)
            finally:
                if self.current is not None:
                    self.add(self.current, name, time.monotonic() - started)
                    self.add(self.current, name.replace("_s", "_cpu_s"), time.thread_time() - cpu)
        return run

    def writer(self, kind: str, fn: Callable[[Any], Any]) -> Callable[[Any], Any]:
        """A writer's write, its seconds and what it wrote booked to its batch's cycle."""
        from src.watcher.files import is_fixed

        def write(batch: Any) -> Any:
            started, cpu = time.monotonic(), time.thread_time()
            outcome = fn(batch)
            n = self.key(batch.cycle)  # the process's writes all finish before the next starts
            self.add(n, f"{kind}_write_s", time.monotonic() - started)
            self.add(n, f"{kind}_write_cpu_s", time.thread_time() - cpu)
            if kind == "rows":
                self.add(n, "rows_sent", len(outcome.written))
            else:
                fixed = [p for p in outcome.written if is_fixed(p)]
                self.add(n, "files_written", len(outcome.written))
                self.add(n, "fixed_files", len(fixed))
                indexed = any(not is_fixed(p) for p in outcome.written)
                addresses = (1 if indexed else 0) + len(outcome.extra.get("live", [])) + len(fixed)
                self.add(n, "purge_addresses", addresses)
                self.add(n, "purge_requests", -(-addresses // PURGE_ADDRESSES))
            return outcome
        return write


TABLE_FIGURES = ("rows_sent", "files_written", "fixed_files", "purge_addresses", "purge_requests", "asks",
                 "cycle_s", "compute_s", "render_s", "rows_plan_s", "rows_build_s", "rows_write_s", "files_write_s",
                 "compute_cpu_s", "render_cpu_s", "rows_plan_cpu_s", "rows_build_cpu_s", "rows_write_cpu_s",
                 "files_write_cpu_s")

# The purge bound: the addresses one cycle may ask purged. Cloudflare takes at most 100
# addresses in one purge-by-URL request on every plan below Enterprise, and 800 addresses a
# second on the free plan (1,500 on the paid ones; its purge page, read Fri 2026-12-25); the
# starter sends a longer list as requests of 100 in order (`watcher-starter/src/purge.ts`,
# `MOST_URLS`), each refused or taken whole. One request a cycle is the bound: a longer list
# is not refused, but makes a second purge call a cycle, which the cost and lateness figures
# do not assume. The whole-day local run's busiest cycle asked 60.
PURGE_BOUND = PURGE_ADDRESSES


def volume_line(cycles: List[Dict[str, Any]]) -> Tuple[str, List[str]]:
    """The volume figures a cycle that saw a change writes (rows, files, purge addresses and
    requests, the stand-in's asks), each as median, 90th percentile and largest, and the
    cycles past the purge bound (process and cycle), which fail the volume hold."""
    working = [c for c in cycles if c.get("changes")]
    parts = []
    for name in ("rows_sent", "files_written", "purge_addresses", "purge_requests", "asks"):
        values = [float(c[name]) for c in working]
        parts.append(f"{name} " + (f"p50={_percentile(values, 50):g} p90={_percentile(values, 90):g} max={max(values):g}"
                                   if values else "none"))
    over = [f"process {c['process']} cycle {c['cycle']}: {c['purge_addresses']} addresses"
            for c in working if c["purge_addresses"] > PURGE_BOUND]
    return f"volume: cycles={len(working)}; " + "; ".join(parts) + f"; purge bound {PURGE_BOUND}", over


def _percentile(values: List[float], p: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, max(0, int(round(p / 100 * len(ordered) + 0.5)) - 1))]


def cycle_table(cycles: List[Dict[str, Any]]) -> Dict[str, Dict[str, float]]:
    """Each figure's median, 90th percentile and largest over the cycles that saw a change
    (the cycles with work), and the count of cycles."""
    working = [c for c in cycles if c.get("changes")]
    out: Dict[str, Dict[str, float]] = {}
    for name in TABLE_FIGURES:
        values = [float(c[name]) for c in working]
        if values:
            out[name] = {"p50": round(_percentile(values, 50), 2), "p90": round(_percentile(values, 90), 2),
                         "max": round(max(values), 2)}
    out["cycles"] = {"all": len(cycles), "with_changes": len(working)}
    return out


def season_file_line(cycles: List[Dict[str, Any]]) -> str:
    """The season-file plan's figures of a run (its Unit 7): over the cycles that saw a change,
    the render's and the upload's seconds a cycle, and the files and rows written a cycle and
    a score (a cycle's writes over the scores it saw, in the cycles that saw one); each as the
    median and the largest."""
    working = [c for c in cycles if c.get("changes")]
    scored = [c for c in working if c.get("scores_seen")]

    def spread(values: List[float]) -> str:
        if not values:
            return "none"
        return f"p50={round(_percentile(values, 50), 2):g} max={round(max(values), 2):g}"

    # Every cycle that saw a change carries every figure (``Figures._at`` starts each at 0 and
    # the cycle sets its own), so one missing is a defect of the figures: a KeyError, never 0.
    def each(name: str) -> List[float]:
        return [float(c[name]) for c in working]

    def per_score(name: str) -> List[float]:
        return [float(c[name]) / c["scores_seen"] for c in scored]

    return (f"season-file: cycles={len(working)} scored={len(scored)}; render_s {spread(each('render_s'))};"
            f" upload_s {spread(each('files_write_s'))}; files a cycle {spread(each('files_written'))};"
            f" files a score {spread(per_score('files_written'))}; rows a cycle {spread(each('rows_sent'))};"
            f" rows a score {spread(per_score('rows_sent'))}")


# --- the watcher ---------------------------------------------------------------------------------


def time_steps(w: Any, f: Figures) -> None:
    """The watcher's steps timed into `f`, each the call its cycle makes (`Watcher.cycle`,
    `_hand_over`): computing the seasons, finding the changed rows (`Rows.plan`), building them
    (`Rows.build`), rendering, and each writer's writes."""
    w._compute_year = f.timed("compute_s", w._compute_year)
    w._publish_teams = f.timed("compute_s", w._publish_teams)
    w.files.render = f.timed("render_s", w.files.render)
    w.rows.plan = f.timed("rows_plan_s", w.rows.plan)
    w.rows.build = f.timed("rows_build_s", w.rows.build)
    w.rows_writer._write = f.writer("rows", w.rows_writer._write)
    w.files_writer._write = f.writer("files", w.files_writer._write)


class RealWatcher:
    """The watcher as the conductor's controls and the stepped clock drive it: `cycle(now)`
    every `WATCHER_CYCLE_S` of the harness's wall clock, `stop` and `start` (a new process,
    which rebuilds before it writes), `stretch` as `StubWatcher`'s."""

    def __init__(self, make: Callable[[], Any], figures: Figures, tba: StandInTBA,
                 compare: Callable[[Any, float], None], log: Optional[Callable[[str], None]] = None) -> None:
        self.log = log
        self.make = make
        self.figures = figures
        self.tba = tba
        self.compare = compare
        self.w: Any = None
        self.stack: Optional[ExitStack] = None
        self.running = False
        self.stretch = False
        self.cycles = 0
        self.ran = 0
        self.lines: List[Dict[str, Any]] = []

    def _start(self) -> None:
        from matchday import contained
        from src import failures

        contained._fresh_process()  # a new process: none of the last one's module state
        w = self.make()
        f = self.figures
        time_steps(w, f)
        w.start()  # the right's renewal and the upload process, as `src.watcher.__main__.loop`
        self.stack = ExitStack()
        w.run = self.stack.enter_context(failures.run("watcher", long=True))
        started, before = time.monotonic(), rss_mb()
        w.rebuild()
        f.rebuilds.append(round(time.monotonic() - started, 1))
        if self.log is not None:
            self.log(f"rebuild {len(f.rebuilds)}: {f.rebuilds[-1]} s, rss {before:.0f} MB before, {rss_mb():.0f} MB after")
        self.w = w
        self.running = True

    def _stop(self) -> None:
        w = self.w
        # As `src.watcher.__main__.loop` ends: the writes drained inside the run, the right
        # given up, the upload process stopped.
        w.stop()
        w.drain()
        w.keeper.stop()
        w.grant.release()
        assert self.stack is not None
        self.stack.close()
        w.close()
        self.w = None
        self.running = False

    def stop(self, now: float) -> None:
        if self.running:
            self._stop()

    def start(self, now: float) -> None:
        if not self.running:
            self._start()

    def cycle(self, now: float) -> None:
        self.cycles += 1
        if not self.running:
            return
        f = self.figures
        n = f.key(self.w.cycle_n + 1)
        f.current = n
        asks = self.tba.asks
        got = self.w.cycle()
        f.add(n, "asks", self.tba.asks - asks)
        f.current = None
        self.ran += 1
        with f.lock:
            f._at(n).update({k: got[k] for k in ("cycle_s", "changes", "scores_seen", "behind_s")})
            f._at(n)["at_ms"] = int(now * 1000)
        f.rss.append(rss_mb())
        if self.log is not None:
            c = f.cycles[n]
            self.log(f"cycle {c['cycle']} of process {c['process']} at {datetime.fromtimestamp(now, timezone.utc).isoformat()} cycle_s={c['cycle_s']}"
                     f" changes={c['changes']} scores={c['scores_seen']} compute_s={c['compute_s']:.1f}"
                     f" render_s={c['render_s']:.1f} rows_plan_s={c['rows_plan_s']:.1f}"
                     f" rows_build_s={c['rows_build_s']:.1f} asks={c['asks']}"
                     f" rss_mb={f.rss[-1]:.0f}")
        self.compare(self.w, now)

    def finish(self) -> None:
        if self.running:
            self._stop()


# --- the comparison -------------------------------------------------------------------------------


def prepared(mirror: Any, manifest: Any) -> Dict[str, bytes]:
    """Every prepared file a page reads from a site bucket, path -> bytes: each file its
    index names (the tables, which no page reads, left out), each fixed-name file (the home
    files without their stamps), each live copy."""
    from src.google import site_store
    from src.watcher import files as files_mod

    out: Dict[str, bytes] = {}
    for logical, key in manifest.blobs.items():
        if logical.startswith("parquet/"):
            continue
        data = mirror.get(site_store.r2_key(key))
        if data is None:
            raise AssertionError(f"the index names {key}, which the bucket does not hold")
        out[logical] = data
    for key in list(mirror.objects):
        name = key[: -len(site_store.SUFFIX)] if key.endswith(site_store.SUFFIX) else key
        if files_mod.is_fixed(name):
            data = mirror.objects[key]
            if name.startswith("home/"):
                body = {k: v for k, v in json.loads(zlib.decompress(data)).items() if k not in STAMPS}
                data = zlib.compress(json.dumps(body, sort_keys=True).encode())
            out[name] = data
        elif name.startswith(site_store.LIVE_PREFIX) and key != site_store.RECORD_KEY:
            out[name] = mirror.objects[key]
    # The index as `matchday.reference.prepared` compares it: without its stamp `cycle`, each
    # team part it names by content.
    raw = mirror.get(site_store.INDEX_KEY)
    if raw is not None:
        index = json.loads(zlib.decompress(raw))
        index.pop("cycle", None)
        index["team_parts"] = {start: json.loads(zlib.decompress(mirror.get(site_store.r2_key(key))))
                               for start, key in index.get("team_parts", {}).items()}
        out[site_store.INDEX_KEY] = zlib.compress(json.dumps(index, sort_keys=True).encode())
    return out


def first_differences(a: Any, b: Any, where: str = "", limit: int = 3) -> List[str]:
    """The first fields (JSON paths) at which `a` and `b` differ, with both values."""
    out: List[str] = []

    def walk(x: Any, y: Any, at: str) -> None:
        if len(out) >= limit or x == y:
            return
        if isinstance(x, dict) and isinstance(y, dict):
            for k in sorted(set(x) | set(y), key=str):
                if k not in x or k not in y:
                    out.append(f"{at}.{k}: {'absent' if k not in x else _short(x[k])} vs "
                               f"{'absent' if k not in y else _short(y[k])}")
                else:
                    walk(x[k], y[k], f"{at}.{k}")
                if len(out) >= limit:
                    return
        elif isinstance(x, list) and isinstance(y, list) and len(x) == len(y):
            for i, (p, q) in enumerate(zip(x, y)):
                walk(p, q, f"{at}[{i}]")
        else:
            out.append(f"{at or '.'}: {_short(x)} vs {_short(y)}")

    walk(a, b, where)
    return out


def _short(v: Any) -> str:
    text = json.dumps(v, sort_keys=True)
    return text if len(text) <= 80 else text[:77] + "..."


def _file_json(data: bytes) -> Any:
    return json.loads(zlib.decompress(data))


class Comparison:
    """The watcher's rows and files against the tick's whole-season publish of the same
    answers (module docstring)."""

    def __init__(self, row_store: Any, season: int, points: List[datetime], plan: Any, folder: Path,
                 log: Callable[[str], None]) -> None:
        self.row_store = row_store
        self.season = season
        self.points = list(points)
        self.plan = plan
        self.folder = folder
        self.log = log
        self.saved: List[str] = []
        self.done = 0

    def due(self, w: Any, now: float) -> None:
        """After a cycle: save the moment for the points the rehearsal clock has reached."""
        from src import clock

        at = clock.rehearsal_time(self.plan, datetime.fromtimestamp(now, timezone.utc))
        reached = [p for p in self.points[self.done:] if p <= at]
        # The day's end is saved once the conductor has finished (`contained_watcher.real_finish`).
        reached = [p for p in reached if p != self.points[-1]]
        if reached:
            self.save(w, reached, at, now)

    def save(self, w: Any, points: List[datetime], at: datetime, wall_s: float) -> Path:
        """The watcher's writes waited for, then what the comparison needs, in a file of its
        own (`compare_saved` reads it in a process of its own, so the tick's whole-season cycle
        never adds its memory to the watcher's): the clock, the answers held, the rows and the
        prepared files published."""
        w.drain()
        from matchday import reference

        rows, files = self.published()
        body = {
            "points": [p.isoformat() for p in points], "at": at.isoformat(), "wall_s": wall_s, "cycle": w.cycle_n,
            "answers": {p: (h.raw, h.etag) for p, h in w.answers.held.items()},
            "rows": rows, "files": files, "digests": reference.watcher_published(self.site(), self.season),
        }
        path = self.folder / f"point-{len(self.saved):02d}.pkl.zst"
        path.write_bytes(zstandard.ZstdCompressor(level=3).compress(pickle.dumps(body, protocol=5)))
        self.saved.append(str(path))
        self.done += len(points)
        self.log(f"comparison saved {path.name}: {at.isoformat()} cycle={w.cycle_n} rows={len(rows)} files={len(files)}")
        return path

    @staticmethod
    def site() -> Any:
        from src.google import site_store

        return site_store.FAKE

    def published(self) -> Tuple[Dict[str, Dict[str, Any]], Dict[str, bytes]]:
        from src.google import site_store
        from src.google.publish import Manifest
        from src.watcher import files as files_mod
        from src.watcher import store

        held = self.row_store.stores["main"].rows
        rows = {f"{t}/{k}": r for t, table in held.items() for k, r in table.items()
                if t == "teams" or r["cols"].get("year") == self.season}
        got = store.read(files_mod.manifest_key())
        manifest = Manifest() if got is None else Manifest.from_json(got.body)
        return rows, prepared(site_store.FAKE, manifest)

    @staticmethod
    def describe(mine_rows: Dict[str, Any], theirs_rows: Dict[str, Any], mine_files: Dict[str, bytes],
                 theirs_files: Dict[str, bytes], differing: Optional[List[str]] = None) -> List[str]:
        """Each row whose hash differs and each file of `differing` (the paths
        `matchday.reference` finds differ; every path whose bytes differ when not given),
        with the first fields that differ."""
        out: List[str] = []
        for k in sorted(set(mine_rows) | set(theirs_rows)):
            m, t = mine_rows.get(k), theirs_rows.get(k)
            if m is not None and t is not None and m["h"] == t.h:
                continue
            if m is None or t is None:
                out.append(f"row {k}: {'only in the tick' if m is None else 'only in the watcher'}")
                continue
            fields = first_differences(json.loads(m["body"]), json.loads(t.body))
            cols = first_differences(m["cols"], t.cols, "cols")
            out.append(f"row {k}: " + "; ".join(fields + cols or [f"ord {m['ord']} vs {t.ord}"]))
        paths = sorted(set(mine_files) | set(theirs_files)) if differing is None else sorted(differing)
        # A name the index gives (`matchday.reference.INDEX_NAMES`) is shown in the index's
        # bytes, which hold every name.
        from matchday import reference
        from src.google import site_store

        paths = sorted({site_store.INDEX_KEY if p.startswith(reference.INDEX_NAMES) else p for p in paths})
        for p in paths:
            m, t = mine_files.get(p), theirs_files.get(p)
            if differing is None and m == t:
                continue
            if m is None or t is None:
                out.append(f"file {p}: {'only in the tick' if m is None else 'only in the watcher'}")
                continue
            out.append(f"file {p}: " + "; ".join(first_differences(_file_json(m), _file_json(t))))
        return out



def equivalence_line(results: List[Dict[str, Any]], points: int) -> str:
    equal = sum(len(r["points"]) for r in results if r["equal"])
    compared = sum(len(r["points"]) for r in results)
    if compared == points and equal == compared:
        return f"equivalence: {compared} points equal"
    return f"equivalence: {equal} of {points} points equal ({compared} compared, {compared - equal} differ)"


def season_figures_line(results: List[Dict[str, Any]]) -> str:
    """The plan's line on the season figures: of every tick publish compared, how many give
    their old fields (`judge_point`'s `season_figures_equal`)."""
    equal = sum(1 for r in results if r["season_figures_equal"])
    if results and equal == len(results):
        return f"season-figures: {equal} publishes equal"
    return f"season-figures: {equal} of {len(results)} publishes equal"


def tick_publish(held: Dict[str, Tuple[bytes, Optional[str]]]
                 ) -> Tuple[Dict[str, Any], Dict[str, str], Dict[str, bytes], int, Any]:
    """The tick's own full cycle of these answers at the clock in force, twice, as the run's
    reference publish makes it (`matchday.reference.reference_publish`), into its own site
    bucket: its rows as it builds them, its prepared files by `matchday.reference.prepared`
    (the one definition of what is compared), their bytes (to name a difference's fields), and
    the season and season objects it published (for the season figures check)."""
    from matchday import reference
    from src.row_store import rows as rs
    from src.watcher import season
    from src.watcher.answers import Answers, Held, body_sha

    answers = Answers()
    answers.held = {p: Held(data=None, raw=raw, etag=etag, sha=body_sha(raw), seen_ms=0) for p, (raw, etag) in held.items()}
    with season.serving(answers):
        mirror, manifest, sent = reference.reference_publish()
    year, objs, teams = sent[-1]
    tables = rs.with_boards(year, objs, rs.build_rows(year, objs, teams))
    rows = {f"{t}/{k}": r for t, table in tables.items() for k, r in table.items()}
    return rows, reference.prepared(mirror, manifest), prepared(mirror, manifest), year, objs


def judge_point(saved: Dict[str, Any], theirs_rows: Dict[str, Any], theirs_files: Dict[str, str],
                theirs_bytes: Dict[str, bytes], year: int, objs: Any) -> Dict[str, Any]:
    """A saved moment against the tick's publish of its answers: the rows and files compared
    (`matchday.reference.differences`, a file whose event left the season named apart), and
    the season figures of the tick's publish checked against its old fields."""
    from matchday import reference

    held = reference.season_events(theirs_bytes[f"events/{year}"])
    d = reference.differences(saved["digests"], theirs_files, held)
    diffs = Comparison.describe(saved["rows"], theirs_rows, saved["files"], theirs_bytes, d.differ)
    files = reference.season_figure_files(theirs_bytes.get, theirs_bytes, year)
    figures = reference.season_figure_differences(files, objs, year)
    return {
        "points": saved["points"], "at": saved["at"], "cycle": saved["cycle"],
        "rows": len(theirs_rows), "files": sum(1 for p in theirs_files if not p.startswith(reference.INDEX_NAMES)),
        "watcher_rows": len(saved["rows"]),
        "watcher_files": sum(1 for p in saved["digests"] if not p.startswith(reference.INDEX_NAMES)),
        "families": sorted({p.split("/")[0] for p in theirs_files}),
        "equal": not diffs, "differences": diffs[:40], "difference_count": len(diffs),
        "left_the_season": [p for p in d.left_the_season if not p.startswith(reference.INDEX_NAMES)],
        "season_figures_equal": not figures, "season_figure_differences": figures[:40],
    }


def compare_saved(path: Path, set_wall: Callable[[float], None], tba: StandInTBA) -> Dict[str, Any]:
    """One saved moment (`Comparison.save`) against the tick's publish of its answers at its
    clock: every difference named (`judge_point`)."""
    started = time.monotonic()
    saved = pickle.loads(zstandard.ZstdDecompressor().decompress(path.read_bytes()))
    set_wall(saved["wall_s"])
    asks = tba.asks
    result = judge_point(saved, *tick_publish(saved["answers"]))
    result.update({"seconds": round(time.monotonic() - started, 1), "tick_asks": tba.asks - asks})
    return result

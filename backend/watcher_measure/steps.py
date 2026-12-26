"""Each step of the measurement, with the pipeline's own code: the season's steps of
`process_year` (TBA ingest through metrics), the full render of every current-season prepared
file as the watcher renders it (`src.watcher.files.render_whole`, the past seasons as the
watcher holds them, `src.watcher.past.Past`),
the row store's rows, the publish step `send.publish_rows`, and writes to and reads from R2
through `site_store.R2Mirror`.

`watcher_measure.settings.apply()` must have run before this module is imported."""
import copy
import gc
import hashlib
import json
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, redirect_stdout
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Tuple

import requests
from requests.adapters import BaseAdapter
from requests.structures import CaseInsensitiveDict

from watcher_measure import settings as ms
from watcher_measure.select import check_prefix, qualification_like, r2_keys

from src import clock  # noqa: E402
from matchday.recording import Recording  # noqa: E402
from matchday.stand_in import disturb, timeline  # noqa: E402
from matchday.stand_in.timeline import Clump, Corrections, Disturbances, Slow  # noqa: E402

FAR = datetime(2000, 1, 1, tzinfo=ms.TBA_A.tzinfo)
# Every disturbance off and TBA's edge cache age 0: a score shows at its appearance.
DIST = Disturbances(seed=1, clump=Clump(FAR, FAR, 900), slow=Slow(FAR, FAR, 0, 0, 0.0),
                    corrections=Corrections(0.0, 600))

STATE: Dict[str, Any] = {"tba_at": None, "reads": 0}
REC: Optional[Recording] = None


class StandIn(BaseAdapter):
    """TBA as the stand-in's timeline shows it at STATE['tba_at'], always a fresh 200."""

    def send(self, request, **kw):  # type: ignore[override]
        path = request.url[len(ms.STAND_IN):].partition("?")[0]
        got = timeline.answer(REC, path, STATE["tba_at"], DIST)
        resp = requests.Response()
        resp.request = request
        resp.url = request.url
        resp.encoding = "utf-8"
        if got is None:
            resp.status_code = 422
            resp._content = b'{"stand_in":"not recorded"}'
            resp.headers = CaseInsensitiveDict({})
        else:
            resp.status_code = got.status
            resp._content = got.body
            resp.headers = CaseInsensitiveDict({"ETag": got.etag})
        STATE["reads"] += 1
        return resp

    def close(self) -> None:
        return None


# --- memory, sampled ----------------------------------------------------------------------

def _status_kb(field: str) -> int:
    with open("/proc/self/status") as f:
        for line in f:
            if line.startswith(field):
                return int(line.split()[1])
    raise KeyError(f"{field} not in /proc/self/status")


def _cgroup(name: str) -> Optional[int]:
    """A cgroup v2 figure in bytes; None when the file is absent (no cgroup v2 here) or
    reads `max`."""
    path = Path("/sys/fs/cgroup") / name
    if not path.exists():
        return None
    text = path.read_text().split()[0]
    return None if text == "max" else int(text)


class Sampler:
    """The process's resident memory every 50 ms, and the cgroup's (page cache included),
    the highest of each since the phase began."""

    def __init__(self) -> None:
        self.rss_peak_mb = 0.0
        self.cg_peak_mb = 0.0
        self._stop = threading.Event()
        threading.Thread(target=self._loop, daemon=True, name="memory-sampler").start()

    def _loop(self) -> None:
        while not self._stop.wait(0.05):
            self.take()

    def take(self) -> None:
        self.rss_peak_mb = max(self.rss_peak_mb, _status_kb("VmRSS") / 1024)
        cg = _cgroup("memory.current")
        if cg is not None:
            self.cg_peak_mb = max(self.cg_peak_mb, cg / 2**20)

    def reset(self) -> None:
        self.rss_peak_mb = 0.0
        self.cg_peak_mb = 0.0
        self.take()


class Figures:
    """What one run measured: its phases in order, each with its time and the memory peaks
    within it, and named figures. Printed as one JSON line per phase."""

    def __init__(self, instance: str) -> None:
        self.started = time.time()
        self.data: Dict[str, Any] = {
            "instance": instance,
            "cpus_seen": os.cpu_count(),
            "cgroup_cpu_max": Path("/sys/fs/cgroup/cpu.max").read_text().strip()
            if Path("/sys/fs/cgroup/cpu.max").exists() else None,
            "cgroup_memory_max_mb": None if _cgroup("memory.max") is None else _cgroup("memory.max") / 2**20,
            "phases": [],
            "figures": {},
            "state": "rebuilding",
            "phase": None,
        }
        self.sampler = Sampler()
        self.lock = threading.Lock()

    @contextmanager
    def phase(self, name: str) -> Iterator[None]:
        with self.lock:
            self.data["phase"] = name
        self.sampler.reset()
        t0 = time.perf_counter()
        yield
        s = time.perf_counter() - t0
        self.sampler.take()
        entry = {
            "name": name,
            "s": round(s, 3),
            "rss_end_mb": round(_status_kb("VmRSS") / 1024, 1),
            "rss_peak_mb": round(self.sampler.rss_peak_mb, 1),
            "cgroup_peak_mb": round(self.sampler.cg_peak_mb, 1),
        }
        with self.lock:
            self.data["phases"].append(entry)
        print("MEASURE " + json.dumps(entry), flush=True)

    def put(self, name: str, value: Any) -> None:
        with self.lock:
            self.data["figures"][name] = value
        print("MEASURE " + json.dumps({"figure": name, "value": value}), flush=True)

    def snapshot(self) -> Dict[str, Any]:
        with self.lock:
            out = json.loads(json.dumps(self.data))
        out["since_start_s"] = round(time.time() - self.started, 3)
        out["rss_mb"] = round(_status_kb("VmRSS") / 1024, 1)
        out["rss_hwm_mb"] = round(_status_kb("VmHWM") / 1024, 1)
        peak = _cgroup("memory.peak")
        out["cgroup_memory_peak_mb"] = None if peak is None else round(peak / 2**20, 1)
        return out


# --- the pipeline, set up over the recording and the past seasons ---------------------------

class Pipeline:
    """The modules and stores of one measuring process."""

    def __init__(self, fig: Figures) -> None:
        self.fig = fig
        data = Path(os.environ["MEASURE_DATA"])
        self.recording = data / "recording"
        self.production = data / "production"

    def load(self) -> None:
        """Imports the pipeline, opens the recording, and seeds the in-memory Google bucket
        with production's past seasons (the store a watcher reads its past team years from)."""
        global REC
        disturb.edge_age_s = lambda seed, path, at: 0
        with self.fig.phase("import"):
            import src.tba.main as tba_main
            from src.data import main as data_main  # noqa: F401
            from src.google import parquet as g_parquet, snapshot as g_snapshot, site_store, storage
            from src.row_store import rows  # noqa: F401
            from tests.fake_gcs import FakeBucket

            tba_main.session.mount("http://stand-in.measure.invalid/", StandIn())
            from src.tba import cache as tba_cache

            tba_cache.hydrate = lambda *a, **k: None
            tba_cache.persist = lambda *a, **k: None
        with self.fig.phase("open_recording"):
            REC = Recording.open(str(self.recording))
        with self.fig.phase("load_past_seasons"):
            bucket = FakeBucket()
            n = 0
            for p in sorted(self.production.rglob("*")):
                if p.is_file():
                    bucket.objects[p.relative_to(self.production).as_posix()] = p.read_bytes()
                    n += 1
            manifest = json.loads(bucket.objects["manifest.json"])
            # The past seasons the fetch copied (2002 to 2025): the live season is computed here.
            manifest["blobs"] = {k: v for k, v in manifest["blobs"].items() if v in bucket.objects}
            bucket.objects["manifest.json"] = json.dumps(manifest).encode()
            for m in (storage, g_parquet, g_snapshot):
                m._bucket = lambda: bucket
            self.bucket = bucket
            self.fig.put("past_objects", n)
            self.fig.put("past_bytes", sum(len(v) for v in bucket.objects.values()))
        self.fixed: Dict[str, bytes] = {}

        def put_fixed(key, data, cache_control, content_type=None):
            self.fixed[key] = data
            return True

        site_store.put_fixed = put_fixed
        site_store.get_fixed = lambda key: self.fixed.get(key)

    def seed(self) -> None:
        """The past seasons as the watcher holds them (`src.watcher.past.Past`, read from the
        private bucket's copy, which the reprocess job's `seed_copy` makes here from
        production's tables), the EPA seed taken from them as the watcher takes it, and the
        teams; the copy's first read of the tables copies every table to local disk
        (DuckDB)."""
        from src import failures
        from src.data.tba import load_teams
        from src.watcher import seed_copy, store
        from src.watcher.past import Past

        with self.fig.phase("read_seed_and_teams"):
            self.set_clock(ms.TBA_A)
            STATE["tba_at"] = ms.TBA_A
            with redirect_stdout(sys.stderr), failures.run("job-reprocess", long=True):
                # Which seasons are past has one source, the index (`seed_copy.past_seasons`).
                index = seed_copy.pipeline_index()
                seed_copy.copy_past_seasons(index)
                seed_copy.copy_past_inputs(index)
            t = time.perf_counter()
            self.past = Past.read(store)
            self.past_by_team = self.past.by_team([ms.SEASON])
            self.fig.put("read_past_held", {
                "read_s": round(time.perf_counter() - t, 3),
                "team_years": sum(len(v) for v in self.past.by_year.values()),
                "seasons": len(self.past.by_year),
            })
            self.all_team_years = self.past.seed(ms.SEASON, {})
            self.teams0 = load_teams(cache=False)
        with self.fig.phase("drop_store_copy"):
            # The tables are on local disk now; the in-memory bucket's copies of the Parquet
            # objects are what Google's storage holds, which a watcher does not keep in memory.
            dropped = 0
            for key in list(self.bucket.objects):
                if key.endswith(".parquet") or ".parquet." in key:
                    self.bucket.objects[key] = b""
                    dropped += 1
            for hk in list(self.bucket.history):
                if hk[0].endswith(".parquet") or ".parquet." in hk[0]:
                    self.bucket.history[hk] = b""
            gc.collect()
            self.fig.put("store_objects_dropped", dropped)

    @staticmethod
    def set_clock(at: datetime) -> None:
        clock._wall_s = lambda: at.timestamp()

    # --- computing -----------------------------------------------------------------------

    def compute(self, tba_at: datetime, label: str, clock_at: datetime = ms.TBA_B,
                day_start: datetime = ms.DAY_START, fresh_tba: bool = False) -> Tuple[Any, Any]:
        """The season at `tba_at` as `process_year` computes it, step for step, the calendar
        clock at `clock_at`, the calc loop timed in two parts at `day_start`, and the model's
        state at that point copied in memory (the start-of-day state a watcher would keep).
        `fresh_tba` empties the TBA reader's pickle cache first: a case at an earlier moment
        than the one before must not be served the later moment's answers, which the reader's
        tiered probes keep (seen Wed 2026-12-23: a week-1 season computed after the Saturday's
        held the Saturday's rosters)."""
        if fresh_tba:
            self.empty_tba_cache()
        from src.data.avg import process_year as avg_step
        from src.data.epa.agg import process_year as agg_step
        from src.data.epa.metrics import process_year as metrics_step
        from src.data.locations import apply_locations
        from src.data.tba import process_year as tba_step
        from src.data.utils import create_objs

        self.set_clock(clock_at)
        STATE["tba_at"] = tba_at
        STATE["reads"] = 0
        parts: Dict[str, float] = {}
        with self.fig.phase(f"compute_{label}"):
            teams = copy.deepcopy(self.teams0)
            objs = create_objs(ms.SEASON)
            t = time.perf_counter()
            new_teams, objs = tba_step(ms.SEASON, teams, objs, False, False)
            teams += new_teams
            apply_locations(objs, ms.SEASON)
            parts["tba_ingest"] = time.perf_counter() - t
            t = time.perf_counter()
            year_obj = avg_step(objs[0], list(objs[4].values()))
            objs = (year_obj, *objs[1:])
            parts["avg"] = time.perf_counter() - t
            from src.data.wins import process_year as wins_step

            t = time.perf_counter()
            objs = wins_step(objs)
            parts["wins"] = time.perf_counter() - t
            objs = self._calc(objs, parts, day_start)
            t = time.perf_counter()
            objs = agg_step(objs)
            parts["agg"] = time.perf_counter() - t
            t = time.perf_counter()
            objs = metrics_step(objs)
            parts["metrics"] = time.perf_counter() - t
        parts["tba_reads"] = STATE["reads"]
        parts["matches"] = len(objs[4])
        parts["team_years"] = len(objs[1])
        parts["team_events"] = len(objs[3])
        resume = ("avg", "wins", "loop_tail", "fallback", "playoffs", "agg", "metrics")
        whole = ("avg", "wins", "start_season", "order", "loop_head", "loop_tail", "fallback", "playoffs", "agg",
                 "metrics")
        parts["whole_season_s"] = sum(parts[k] for k in whole)
        parts["from_start_of_day_s"] = sum(parts[k] for k in resume)
        self.fig.put(f"compute_{label}", {k: round(v, 4) if isinstance(v, float) else v for k, v in parts.items()})
        return teams, objs

    @staticmethod
    def empty_tba_cache() -> None:
        import shutil

        import src.tba.main as tba_main
        from src.tba import cache as tba_cache

        root = tba_main.TBA_CACHE_DIR
        if not root.endswith(os.path.join("watcher-measure", "tba-cache")):
            raise ValueError(f"refused: {root!r} is not the measurement's own TBA cache")
        shutil.rmtree(root)
        os.makedirs(root)
        tba_cache.reset_state()

    def _calc(self, objs: Any, parts: Dict[str, float], day_start: datetime) -> Any:
        """`epa.calc.process_year` call for call, timed in parts, with the model's state
        deep-copied at the day's start."""
        from src.data.epa import calc as epa_calc
        from src.data.match_order import season_order
        from src.models.epa.main import EPA
        from src.utils.utils import get_team_event_key, get_team_year_key

        year, team_years, events, team_events, matches = objs[0], objs[1], objs[2], objs[3], objs[4]
        match_events, match_tes, match_tys = {}, {}, {}
        for match in matches.values():
            match_events[match.key] = events[match.event]
            red, blue = match.get_teams()
            match_tes[match.key] = {tm: team_events[get_team_event_key(tm, match.event)] for tm in red + blue}
            match_tys[match.key] = {tm: team_years[get_team_year_key(tm, match.year)] for tm in red + blue}
        model = EPA()
        t = time.perf_counter()
        model.start_season(year, self.all_team_years, team_years)
        parts["start_season"] = time.perf_counter() - t
        t = time.perf_counter()
        order = season_order(objs)
        parts["order"] = time.perf_counter() - t
        split_s = day_start.timestamp()
        k = next((i for i, m in enumerate(order) if (m.time or 0) >= split_s), len(order))
        t = time.perf_counter()
        for m in order[:k]:
            model.process_match(m, match_events[m.key], match_tes[m.key], match_tys[m.key])
        parts["loop_head"] = time.perf_counter() - t
        t = time.perf_counter()
        state = copy.deepcopy((model.epas, model.counts, model._sandboxes,
                               [(m.key, m.pre_epas, m.epas) for m in order[:k]]))
        parts["state_copy"] = time.perf_counter() - t
        # Copied, not pickled: the model's default dictionaries hold lambdas, which do not pickle.
        del state
        t = time.perf_counter()
        for m in order[k:]:
            model.process_match(m, match_events[m.key], match_tes[m.key], match_tys[m.key])
        parts["loop_tail"] = time.perf_counter() - t
        parts["n_head"], parts["n_tail"] = k, len(order) - k
        t = time.perf_counter()
        for te in team_events.values():
            with model._sandbox(events[te.event]):
                if te.qual_count == 0:
                    model.post_record_team(te.team, te, None)
        parts["fallback"] = time.perf_counter() - t
        t = time.perf_counter()
        objs = epa_calc.process_year_playoffs(objs, epa_calc.make_predictor(model))
        parts["playoffs"] = time.perf_counter() - t
        return objs

    # --- rendering -----------------------------------------------------------------------

    def render(self, objs: Any, teams: Any, label: str) -> Tuple[Dict[str, bytes], Dict[str, float]]:
        """Every current-season prepared file of a full cycle as the watcher renders it
        (`files.render_whole`: the index's files with the team files' earlier years from the
        past seasons as held, `events/all`, the home, record and Events order files), from
        the teams as the watcher publishes them (`season.published_teams`), captured, never
        uploaded, with each file's share of its renderer's time (`Rendered.many` times a
        batch of paths). A file that failed to build is counted (`render_failed`)."""
        from src import failures
        from src.google import storage
        from src.watcher import files as files_mod, season

        per_path: Dict[str, float] = {}
        many = storage.Rendered.many

        def timed_many(rendered, paths, build):
            t = time.perf_counter()
            many(rendered, paths, build)
            dt = time.perf_counter() - t
            for p in paths:
                per_path[p] = dt / max(1, len(paths))

        storage.Rendered.many = timed_many
        parts: Dict[str, Any] = {}
        try:
            with self.fig.phase(f"render_all_{label}"), failures.run("cycle-current"):
                t = time.perf_counter()
                published = season.published_teams(teams, {ms.SEASON: objs}, self.past)
                parts["published_teams"] = time.perf_counter() - t
                t = time.perf_counter()
                inputs = files_mod.Inputs(
                    teams=published, prev_teams=None, past=self.past, past_by_team=self.past_by_team,
                    live={ms.SEASON: objs}, seeds={ms.SEASON: self.all_team_years},
                )
                out = files_mod.render_whole(ms.SEASON, inputs, {})
                parts["render_whole"] = time.perf_counter() - t
        finally:
            storage.Rendered.many = many
        captured: Dict[str, bytes] = dict(out.files)
        parts["render_failed"] = len(out.failed)
        parts["files"] = len(captured)
        parts["bytes"] = sum(len(v) for v in captured.values())
        self.fig.put(f"render_all_{label}", {k: round(v, 3) for k, v in parts.items()})
        return captured, per_path

    # --- rows ----------------------------------------------------------------------------

    def build_rows_whole(self, objs: Any, teams: Any, label: str) -> int:
        from src.row_store import rows as rs_rows

        with self.fig.phase(f"rows_build_whole_{label}"):
            tables = rs_rows.with_boards(ms.SEASON, objs, rs_rows.build_rows(ms.SEASON, objs, teams))
            n = sum(len(r) for r in tables.values())
        self.fig.put(f"rows_whole_{label}", n)
        return n

    def mount_row_store(self) -> None:
        """The suite's in-memory row store at the local address, when MEASURE_ROWS is fake."""
        if os.environ["MEASURE_ROWS"] != "fake":
            return
        from src.row_store import client as rc
        from tests.fake_row_store import FakeRowStore

        fake = FakeRowStore(os.environ["ROW_STORE_TOKEN"])
        url = os.environ["ROW_STORE_URL"]

        def session():
            s = requests.Session()
            s.mount(url, fake.adapter())
            return s

        rc.new_session = session

    def publish_rows(self, objs: Any, teams: Any, label: str, as_phase: bool = True) -> Dict[str, float]:
        """The pipeline's publish step: the rows that differ from the last-sent record (kept
        in the in-memory bucket) built and sent. A failed step raises here. In a background
        thread (`as_phase=False`) it is timed alone, its memory seen by the main thread's
        phases."""
        from src import failures
        from src.row_store import send

        t = time.perf_counter()
        said = _RowStoreLines(sys.stdout)
        with (self.fig.phase(f"rows_publish_{label}") if as_phase else _nothing()), \
                failures.run("cycle-current") as run, redirect_stdout(said):
            ok = send.publish_rows(ms.SEASON, objs, teams)
            got = {k: v for k, v in run.figures.items() if k.startswith("row_store_")}
        got["wall_s"] = time.perf_counter() - t
        if not ok:
            # The step's own line (`ROW STORE … not updated: <cause>`) names the refusal.
            raise RuntimeError(f"the row store publish {label} failed: {said.lines[-3:]} {got}")
        self.fig.put(f"rows_publish_{label}", {k: round(v, 3) for k, v in got.items()})
        return got

    # --- asking TBA's stand-in over the network ---------------------------------------------

    def ask(self, label: str, playing: List[str], changed: List[str]) -> Optional[Dict[str, Any]]:
        """A cycle's asking, over the network to the rehearsal's stand-in (`MEASURE_STAND_IN_URL`
        with `MEASURE_STAND_IN_KEY`): each playing event's matches, then the changed events'
        rankings and alliances, 10 at a time (the caller asks once before, to wake the
        stand-in, which scales to zero). The answers'
        content follows the stand-in's own clock; the computation uses the recorded answers at
        the measured moment, in process. None when no stand-in is given."""
        if os.environ["MEASURE_ASK"] != "stand-in":
            return None
        base = os.environ["MEASURE_STAND_IN_URL"].rstrip("/") + "/api/v3/"
        headers = {"X-TBA-Auth-Key": os.environ["MEASURE_STAND_IN_KEY"], "User-Agent": "statbotics-measure/1"}
        session = requests.Session()
        paths = [f"event/{e}/matches" for e in playing]
        out: Dict[str, Any] = {"requests": len(paths) + 2 * len(changed)}

        def get(path: str) -> Tuple[int, int, float]:
            t = time.perf_counter()
            r = session.get(base + path, headers=headers, timeout=30)
            return r.status_code, len(r.content), time.perf_counter() - t

        t0 = time.perf_counter()
        with ThreadPoolExecutor(max_workers=10) as pool:
            got = list(pool.map(get, paths))
            more = [f"event/{e}/{kind}" for e in changed for kind in ("rankings", "alliances")]
            got += list(pool.map(get, more))
        times = sorted(g[2] for g in got)
        out.update({
            "wall_s": round(time.perf_counter() - t0, 3),
            "statuses": {str(s): sum(1 for g in got if g[0] == s) for s in sorted({g[0] for g in got})},
            "bytes": sum(g[1] for g in got),
            "answer_p50_s": round(times[len(times) // 2], 3),
            "answer_max_s": round(times[-1], 3),
        })
        self.fig.put(f"ask_{label}", out)
        return out


@contextmanager
def _nothing() -> Iterator[None]:
    yield


class _RowStoreLines:
    """Standard output passed through, its lines naming the row store kept."""

    def __init__(self, through: Any) -> None:
        self.through = through
        self.lines: List[str] = []

    def write(self, text: str) -> int:
        if "ROW STORE" in text:
            self.lines.append(text.strip()[:500])
        return self.through.write(text)

    def flush(self) -> None:
        self.through.flush()


def day_moments(day: str, match_key: Optional[str] = None,
                window: Optional[Tuple[datetime, datetime]] = None) -> Dict[str, Any]:
    """From the recording: the day's playing events, its start (30 minutes before its first
    appearance), and either one score's moments (1 s before and after it appears) or a
    window's changed events."""
    from datetime import date, timedelta

    ap = timeline.appearances(REC, date.fromisoformat(day), DIST)
    out: Dict[str, Any] = {"playing": sorted({a.event for a in ap}),
                           "day_start": min(a.at for a in ap) - timedelta(minutes=30)}
    if match_key is not None:
        [a] = [a for a in ap if a.match == match_key]
        out.update(tba_a=a.at - timedelta(seconds=1), tba_b=a.at + timedelta(seconds=1),
                   changed=[a.event])
        others = [x for x in ap if out["tba_a"] < x.at <= out["tba_b"] and x is not a]
        if others:
            raise ValueError(f"{len(others)} other scores appear with {match_key}")
    if window is not None:
        out["changed"] = sorted({a.event for a in ap if window[0] < a.at <= window[1]})
        out["scores"] = sum(1 for a in ap if window[0] < a.at <= window[1])
    return out


# --- R2 ---------------------------------------------------------------------------------

def open_site_bucket() -> Any:
    """The rehearsal's site bucket through `site_store.R2Mirror` (which, in this rehearsal
    process, refuses every bucket but the rehearsal's two)."""
    from src.google import site_store

    return site_store.R2Mirror(
        os.environ["MEASURE_R2_ACCOUNT_ID"], os.environ["MEASURE_R2_KEY_ID"], os.environ["MEASURE_R2_SECRET"],
        ms.R2_BUCKET,
    )


def write_objects(mirror: Any, objects: Dict[str, bytes]) -> Dict[str, Any]:
    """Each object put once, `WRITE_WORKERS` at a time, as the pipeline's upload does."""
    from src.google.site_store import IMMUTABLE_CACHE

    times: List[float] = []

    def put(item: Tuple[str, bytes]) -> None:
        t = time.perf_counter()
        mirror.put(item[0], item[1], IMMUTABLE_CACHE)
        times.append(time.perf_counter() - t)

    t0 = time.perf_counter()
    with ThreadPoolExecutor(max_workers=ms.WRITE_WORKERS) as pool:
        list(pool.map(put, objects.items()))
    wall = time.perf_counter() - t0
    times.sort()
    return {
        "objects": len(objects),
        "bytes": sum(len(v) for v in objects.values()),
        "wall_s": round(wall, 3),
        "put_p50_s": round(times[len(times) // 2], 4),
        "put_p99_s": round(times[int(len(times) * 0.99)], 4),
        "put_max_s": round(times[-1], 4),
    }


def read_objects(mirror: Any, keys: List[str]) -> Dict[str, float]:
    t0 = time.perf_counter()
    with ThreadPoolExecutor(max_workers=ms.READ_WORKERS) as pool:
        got = list(pool.map(mirror.get, keys))
    missing = [k for k, v in zip(keys, got) if v is None]
    if missing:
        raise RuntimeError(f"{len(missing)} objects written were not read back, {missing[0]} first")
    return {"objects": len(keys), "bytes": sum(len(v) for v in got), "wall_s": round(time.perf_counter() - t0, 3)}


DELETE_CHUNK = 200


def remove_prefix(mirror: Any, prefix: str) -> int:
    keys = [k for k, _ in mirror.list(check_prefix(prefix, ms.R2_PREFIX))]
    # In calls of DELETE_CHUNK keys: a DeleteObjects of 1,000 keys outlasted R2Mirror's 20 s
    # read time-out twice in a row (Wed 2026-12-23 02:15 PT), in the container and here.
    for i in range(0, len(keys), DELETE_CHUNK):
        mirror.delete(keys[i:i + DELETE_CHUNK])
    left = mirror.list(prefix)
    if left:
        raise RuntimeError(f"{len(left)} objects left under {prefix} after the delete")
    return len(keys)


def changed_files(before: Dict[str, str], after: Dict[str, bytes]) -> Dict[str, bytes]:
    """The files of `after` whose bytes differ from `before`'s digests, or that are new."""
    return {p: b for p, b in after.items() if before.get(p) != hashlib.sha256(b).hexdigest()}


def digests(files: Dict[str, bytes]) -> Dict[str, str]:
    return {p: hashlib.sha256(b).hexdigest() for p, b in files.items()}


__all__ = ["Figures", "Pipeline", "open_site_bucket", "write_objects", "read_objects", "remove_prefix",
           "changed_files", "digests", "qualification_like", "r2_keys"]

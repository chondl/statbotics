"""The contained rehearsal (the match-day rehearsal's design, "The contained rehearsal"): the
whole rehearsal in one process, with every outside system a fake. It shows that the rehearsal
runs correctly and holds the volume figures; it judges no timing.

  python -m matchday.contained --day DAY [--recording DIR] [--production DIR] [--out DIR]

`make matchday-local` runs it on the whole day, from `make matchday-fetch`'s folder;
`tests/test_matchday_contained.py` runs it on the slice (`tests/data/matchday/2026-03-21/`)
and reads the run's record (`run.json` in `--out`).

The parts, as in production but each in this process:

- **The stand-in**: `matchday.stand_in.app`'s application, mounted on `src.tba.main.session`
  at `TBA_URL` through a `requests` transport (`StandInTransport`), so `_get_tba` and
  everything above it run as in production. A stand-in wait advances the wall clock instead
  of sleeping; an answer that would come after the read's time-out (an answer drawn
  unanswered among them) advances the wall clock by the time-out and is the `ReadTimeout`
  the pipeline's client would see.
- **The pipeline**: `main.app`, each request sent to it as a server sends one (`_asgi`). The
  conductor's tick is `GET /v3/site/update_curr_year` with Cloud Scheduler's user agent; the
  pipeline's own calls to `BACKEND_URL` (its module-level `requests.get`) reach the same
  application through the one transport every plain `requests` call uses
  (`_contained_send`), which refuses any other address. A call returns once the application
  has, its background tasks included, so a tick ends when the cycle it started (run as the
  self-call's own request, on the route's worker thread) has ended.
- **Google's storage**: `tests/fake_gcs.py` buckets, a fake production bucket and the
  rehearsal bucket (`setup.NAMES["rehearsal"]`); **R2**: `site_store.FAKE` and
  `PRIVATE_FAKE`, named as the rehearsal's R2 buckets; **the row store**:
  `tests/fake_row_store.py`, whose every publish is recorded (`ObservedRowStore`). Nothing
  here reaches outside the process. So that the whole day fits one machine's memory, both
  buckets keep no replaced generation (as the real buckets, without object versioning), and
  the row store keeps whole only the day's season and the teams, every other season's rows
  as digests (`FakeRowStore`'s `keep_whole`); 25 seasons' rows held whole took the process
  past 11 GB during the first fill. The buckets' objects are files under `OBJECTS_ROOT`
  (`ObjectFiles`). It reads its memory from Linux's `/proc`: it is run on Linux.
- **The clock**: the plan from `matchday.plan.make_plan`, set as `CLOCK_PLAN`, with
  `CURRENT_SEASON` the recording's season; the harness moves the wall clock through
  `clock._wall_s`, five minutes a tick (one minute a tick in the morning, as the conductor).
  Durations (budgets, time-outs, the failure record's clock) stay on the process's own clock.

The starting data, as in production: production's past seasons (from `--production`, a
folder `make matchday-fetch` wrote; without it, one past season synthesized for the
recording's teams, below), the rehearsal buckets left as an earlier run leaves them, then
`setup.empty` and `setup.copy` (the setup job), the morning (ticks a minute apart, the
clock held at the window's start, until one answers `skipped`) and the fill
(`src.row_store.fill`), which must print `equal=yes` for every table.

**The synthesized past season** (the slice's, when no `--production` is given): the season
before the recording's, written through the pipeline's own Parquet writer and manifest
(`parquet.write_parquet`), holding one team year for every team of the recording's team
pages, each with a made-up `norm_epa` (a fixed function of the team number), and those
teams; no event, team event or match. It stands in for what the morning cycle reads of past
seasons: the EPA seed (`_read_epa_seed`, which stops the cycle with no prior team years) and
the teams' earlier seasons. It holds no record summary and no `state/records_all_time_started`
marker: a summary is built from four seasons before it, and the marker makes every publish
rebuild the All time pair from every season since 2002.

Each separate process of production (the job that wrote production's bucket, the setup job,
a new revision of the pipeline) starts here from a process state made new (`new_process`):
the module state the pipeline keeps between requests is emptied, and the TBA cache folder.
The fill runs beside the pipeline in this process; it reads every object by generation, as
a job of its own would.

After the day: the comparison (the fill's check, `--check-only`), then the second run's
morning (setup, the morning, the fill again), whose buckets and row store are compared with
the first run's morning.

The record (`run.json`): the plan, the appearances, every tick (its stage, wall and rehearsal
times, the gate's answer, every stand-in read in it with the route it was read for, the row
store's publishes and calls), every publish (tables' upserts and deletes, calls, the
committed scores), the runs' finish lines' figures, the comparison's lines, the second run's
differences, the reads of the rehearsal bucket that found nothing, and the run's seconds.
"""
import argparse
import asyncio
import contextlib
import gzip
import hashlib
import io
import json
import math
import os
import re
import statistics
import shutil
import tarfile
import sys
import tempfile
import threading
import time
import traceback
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from collections.abc import MutableMapping
from typing import Any, Callable, Dict, Iterator, List, Optional, Tuple
from urllib.parse import urlsplit

import requests
from requests.adapters import BaseAdapter, HTTPAdapter
from requests.structures import CaseInsensitiveDict

from matchday.names import env_values
from matchday.recording import Recording

PIPELINE_URL = "http://pipeline.matchday.invalid"
STAND_IN_URL = "http://stand-in.matchday.invalid/api/v3/"
ROW_STORE_URL = "http://row-store.matchday.invalid"
STAND_IN_KEY = "contained-stand-in-key"
ROW_STORE_TOKEN = "contained-row-store-token"
PRODUCTION_BUCKET = "production"
# When the rehearsal clock starts moving, on the harness's wall clock.
START_WALL = datetime(2027, 1, 5, 16, 0, tzinfo=timezone.utc)
OUTSIDE = "outside a tick"  # what a read or publish is for outside the ticks (the fill)
TICK_S = 300  # the conductor's tick, every five wall minutes
MORNING_TICK_S = 60  # the conductor's morning tick
MORNING_TICKS = 10  # a morning that has not answered skipped by then stops the run
MORNING_WALL = START_WALL - timedelta(minutes=30)
LOCAL_ROOT = Path.home() / ".cache" / "statbotics-matchday"

# The settings of the rehearsal pipeline's process (design, "One image, settings only"),
# with the addresses of the parts in this process. `PUBLISH_READ_RETRY_S`,
# `ROW_STORE_PAUSE_S` and `ROW_STORE_SEND_BUDGET_S` are durations: a contained run judges
# no timing, so a table read is tried again at once, batches are not paced, and no publish
# is stopped by its budget on a slow machine (each would be a result of the machine, not
# of the rehearsal). `DUCKDB_SYNC_TTL` is how long the API's tables are read from the table
# directory last synced, in real seconds: production's 30 s is well inside a five-minute
# tick, but here ticks come a fraction of a real second apart, so a cycle would read the
# tables of a cycle before it by how fast the machine ran. At 0 every read checks the index.
SETTINGS = {
    "DUCKDB_SYNC_TTL": "0",
    "PROD": "False",
    "BACKEND_URL": PIPELINE_URL,
    "TBA_URL": STAND_IN_URL,
    "TBA_AUTH_KEY": STAND_IN_KEY,
    "ROW_STORE_URL": ROW_STORE_URL,
    "ROW_STORE_TOKEN": ROW_STORE_TOKEN,
    "SENTRY_DSN": "",
    "PUBLISH_READ_RETRY_S": "0,0,0",
    "ROW_STORE_PAUSE_S": "0",
    "ROW_STORE_SEND_BUDGET_S": "3600",
}
R2_VARS = ("R2_ACCOUNT_ID", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY", "R2_BUCKET")


class Stopped(Exception):
    """The run stopped, saying why (as the conductor stops a real run)."""


def apply_settings(season: int, bucket: str, cache_dir: str) -> None:
    """The process's settings, before any `src` module is imported: `CURRENT_SEASON` is read
    at the import of `src.constants`, `TBA_URL` and `TBA_CACHE_DIR` at that of
    `src.tba.main`. The R2 settings are cleared, so R2 is the in-memory fakes."""
    os.environ.update(SETTINGS)
    os.environ["CURRENT_SEASON"] = str(season)
    os.environ["GCS_BUCKET"] = bucket
    os.environ["TBA_CACHE_DIR"] = cache_dir
    for name in R2_VARS:
        os.environ.pop(name, None)


def _iso(at: datetime) -> str:
    return at.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# --------------------------------------------------------------------------- the stand-in


class _Unanswered(Exception):
    """No answer came within the read's time-out."""


async def _asgi(app: Any, url: str, method: str, headers: Dict[str, str]
                ) -> Tuple[int, List[Tuple[str, str]], bytes]:
    """One request to an ASGI application, as a server sends it: the answer once the
    application has returned (its background tasks run after the answer, inside the call).
    An error raised after the answer started (the application's 500, or a background task's,
    such as a self-call the rehearsal refused) stops the run naming it: a server would only log
    it, and a contained run that went on would fail later on a figure, saying nothing of why."""
    parts = urlsplit(url)
    scope = {
        "type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": method,
        "scheme": parts.scheme, "path": parts.path, "raw_path": parts.path.encode(), "root_path": "",
        "query_string": parts.query.encode(), "server": (parts.hostname, parts.port or 80),
        "client": ("contained.matchday.invalid", 0),
        "headers": [(k.lower().encode("latin-1"), v.encode("latin-1")) for k, v in headers.items()],
    }
    sent: List[Dict[str, Any]] = []
    asked: List[bool] = []
    answered = asyncio.Event()

    async def receive() -> Dict[str, Any]:
        """The request's empty body, then (as a server does) the client's disconnect once
        the answer has been sent."""
        if not asked:
            asked.append(True)
            return {"type": "http.request", "body": b"", "more_body": False}
        await answered.wait()
        return {"type": "http.disconnect"}

    async def send(message: Dict[str, Any]) -> None:
        sent.append(message)
        if message["type"] == "http.response.body" and not message.get("more_body", False):
            answered.set()

    try:
        await app(scope, receive, send)
    except _Unanswered:
        raise  # the stand-in's answer never comes: no answer at all, whatever was started
    except Exception as e:
        if not any(m["type"] == "http.response.start" for m in sent):
            raise
        traceback.print_exc()
        raise Stopped(f"{method} {url} raised after its answer started: {type(e).__name__}: {e}") from e
    start = next(m for m in sent if m["type"] == "http.response.start")
    body = b"".join(m.get("body", b"") for m in sent if m["type"] == "http.response.body")
    return start["status"], [(k.decode("latin-1"), v.decode("latin-1")) for k, v in start["headers"]], body


def _response(request: Any, status: int, headers: Any, body: bytes) -> requests.Response:
    response = requests.Response()
    response.status_code = status
    response.headers = CaseInsensitiveDict(headers)
    response._content = body
    response.encoding = "utf-8"
    response.url = request.url
    response.request = request
    return response


def _read_timeout(timeout: Any) -> float:
    if isinstance(timeout, tuple):
        timeout = timeout[1]
    if timeout is None:
        raise ValueError("contained: a read of the stand-in with no time-out; the pipeline's reads all carry one")
    return float(timeout)


class StandInTransport(BaseAdapter):
    """The stand-in's application behind a `requests` transport. Its waits advance the wall
    clock (`Rig.advance`); an answer not given within the read's time-out is the
    `ReadTimeout` the pipeline's client would see, after the time-out."""

    def __init__(self, rig: "Rig", app: Any) -> None:
        super().__init__()
        self.rig = rig
        self.app = app
        self.waited = 0.0
        self.limit = 0.0

    async def wait(self, seconds: float) -> None:
        left = self.limit - self.waited
        if seconds >= left:
            self.rig.advance(left)
            raise _Unanswered()
        self.rig.advance(seconds)
        self.waited += seconds

    def send(self, request: Any, stream: bool = False, timeout: Any = None, verify: Any = True,
             cert: Any = None, proxies: Any = None) -> requests.Response:
        self.limit = _read_timeout(timeout)
        self.waited = 0.0
        at = self.rig.rehearsal_now()
        path = request.url[len(STAND_IN_URL):].partition("?")[0]
        try:
            status, headers, body = asyncio.run(_asgi(self.app, request.url, request.method, dict(request.headers)))
        except _Unanswered:
            self.rig.read(path, at, None)
            raise requests.exceptions.ReadTimeout(f"contained: the stand-in gave no answer to {path} "
                                                  f"within {self.limit} s", request=request)
        self.rig.read(path, at, status)
        return _response(request, status, headers, body)

    def close(self) -> None:
        return None


# --------------------------------------------------------------------------- the buckets


# Where a run keeps its fake buckets' objects: one folder a run, named by its process id, so
# a run killed before its clean-up (by the memory limit, a signal) leaves a folder the next
# run finds and removes.
OBJECTS_ROOT = LOCAL_ROOT / "contained-objects"


def objects_folder() -> Path:
    """This run's folder under `OBJECTS_ROOT`, made new, after removing the folders of runs
    whose process is gone (each named by a process id; a name that is not one is left)."""
    OBJECTS_ROOT.mkdir(parents=True, exist_ok=True)
    for left in OBJECTS_ROOT.iterdir():
        if left.name.isdigit() and not Path("/proc", left.name).exists():
            shutil.rmtree(OBJECTS_ROOT / left.name)
    folder = OBJECTS_ROOT / str(os.getpid())
    folder.mkdir()
    return folder


class ObjectFiles:
    """The files of a run's fake objects, one a content, named by its digest, shared by every
    bucket of the run: a file goes when the last name holding its content does, so a replaced
    generation leaves nothing on disk. Keeps the bytes held and their peak."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.lock = threading.Lock()
        self.refs: Dict[str, int] = {}
        self.sizes: Dict[str, int] = {}
        self.bytes = 0
        self.peak = 0

    def add(self, data: bytes) -> str:
        digest = hashlib.sha256(data).hexdigest()
        with self.lock:
            if digest not in self.refs:
                part = self.folder / f"{digest}.part{threading.get_ident()}"
                part.write_bytes(data)
                os.replace(part, self.folder / digest)
                self.refs[digest], self.sizes[digest] = 0, len(data)
                self.bytes += len(data)
                self.peak = max(self.peak, self.bytes)
            self.refs[digest] += 1
        return digest

    def drop(self, digest: str) -> None:
        with self.lock:
            self.refs[digest] -= 1
            if self.refs[digest] == 0:
                del self.refs[digest]
                self.bytes -= self.sizes.pop(digest)
                (self.folder / digest).unlink()

    def read(self, digest: str) -> bytes:
        return (self.folder / digest).read_bytes()


class OnDisk(MutableMapping):
    """Bytes by key, as a dict holds them, each kept in the run's `ObjectFiles` (one file for
    equal contents): the fake buckets' objects, so a whole day's writes are not all held in
    memory."""

    def __init__(self, files: ObjectFiles) -> None:
        self.files = files
        self._digests: Dict[Any, str] = {}

    def __setitem__(self, key: Any, data: bytes) -> None:
        digest = self.files.add(bytes(data))
        if key in self._digests:
            self.files.drop(self._digests[key])
        self._digests[key] = digest

    def __getitem__(self, key: Any) -> bytes:
        return self.files.read(self._digests[key])

    def __delitem__(self, key: Any) -> None:
        self.files.drop(self._digests.pop(key))

    def __contains__(self, key: object) -> bool:
        return key in self._digests

    def __iter__(self) -> Iterator[Any]:
        return iter(self._digests)

    def __len__(self) -> int:
        return len(self._digests)


class _OnDiskObjects(OnDisk):
    """`tests/fake_gcs.py`'s live objects on disk: writing a name drops its generation, as
    there (`_Objects`)."""

    def __init__(self, files: ObjectFiles, generations: Dict[str, int]) -> None:
        super().__init__(files)
        self._generations = generations

    def __setitem__(self, key: Any, data: bytes) -> None:
        self._generations.pop(key, None)
        super().__setitem__(key, data)


def _asked_bucket(name: str, store: ObjectFiles) -> Any:
    """A fake bucket that keeps every name read and found absent (`misses`), its objects in
    the run's files (`OnDisk`)."""
    from tests.fake_gcs import FakeBlob, FakeBucket

    class AskedBlob(FakeBlob):
        def download_as_bytes(self) -> bytes:
            """As google-cloud-storage's `download_as_bytes()` with its default
            `raw_download=False`, an object stored with `Content-Encoding: gzip` (the
            pipeline's `manifest.json`) comes back expanded (the client's documentation:
            `raw_download` "if True, download the object without any expansion")."""
            if self.name not in self.bucket.objects:
                self.bucket.misses.append(self.name)
            raw = super().download_as_bytes()
            if self.bucket.metadata.get(self.name, {}).get("content_encoding") == "gzip":
                return gzip.decompress(raw)
            return raw

        def reload(self) -> None:
            if self.name not in self.bucket.objects:
                self.bucket.misses.append(self.name)
            super().reload()

        def delete(self) -> None:
            live = self.bucket.generation_of(self.name)
            super().delete()
            if (self.name, live) in self.bucket.history:
                del self.bucket.history[(self.name, live)]

        def exists(self) -> bool:
            found = super().exists()
            if not found:
                self.bucket.misses.append(self.name)
            return found

    class AskedBucket(FakeBucket):
        """Without object versioning, as production's bucket and the rehearsal's are: a
        generation replaced is no longer readable (`FakeBucket` keeps every generation, which
        over a whole day held every snapshot and table the pipeline wrote)."""

        def __init__(self) -> None:
            super().__init__()
            self.name = name
            self.misses: List[str] = []
            self.objects = _OnDiskObjects(store, self.generations)
            self.history = OnDisk(store)  # type: ignore[assignment]

        def put(self, blob_name: str, data: bytes, **metadata: Optional[str]) -> int:
            replaced = self.generations.get(blob_name)
            g = super().put(blob_name, data, **metadata)
            if replaced is not None and (blob_name, replaced) in self.history:
                del self.history[(blob_name, replaced)]
            return g

        def blob(self, blob_name: str, generation: Optional[int] = None) -> Any:
            return AskedBlob(self, blob_name, generation)

        def get_blob(self, blob_name: str) -> Any:
            found = super().get_blob(blob_name)
            if found is None:
                self.misses.append(blob_name)
                return None
            blob = AskedBlob(self, blob_name, found.generation)
            blob.cache_control, blob.content_encoding = found.cache_control, found.content_encoding
            blob.content_type = found.content_type
            return blob

    return AskedBucket()


def load_production(folder: Path, store: ObjectFiles) -> Any:
    """Production's bucket as `make matchday-fetch` copied it: every file of `folder`,
    named by its path under it (its objects kept under `store`)."""
    bucket = _asked_bucket(PRODUCTION_BUCKET, store)
    files = sorted(p for p in folder.rglob("*") if p.is_file())
    if not any(p.relative_to(folder).as_posix() == "manifest.json" for p in files):
        raise Stopped(f"{folder} holds no manifest.json: run make matchday-fetch first")
    for p in files:
        bucket.put(p.relative_to(folder).as_posix(), p.read_bytes(), cache_control="no-store")
    return bucket


def _norm_epa(team: int) -> float:
    """The synthesized past season's made-up normalised EPA of `team`: a fixed spread from
    1,300 to 1,800, so teams start apart."""
    return 1300.0 + (team * 7919) % 500


def synthesize_production(rec: Recording, rig: "Rig") -> Any:
    """Production's bucket holding one past season for the recording's teams (module
    docstring, "The synthesized past season"), written by the pipeline's own writer."""
    from src.db.models import Team, TeamYear, Year
    from src.google import parquet

    season = rec.manifest.season - 1
    teams: Dict[int, Team] = {}
    for path in rec.paths():
        if path.startswith("teams/"):
            for t in rec.json(path):
                teams[t["team_number"]] = Team(
                    team=t["team_number"], name=t.get("nickname") or str(t["team_number"]),
                    rookie_year=t.get("rookie_year"), country=t.get("country"), state=t.get("state_prov"),
                )
    team_years = {
        f"{n}_{season}": TeamYear(team=n, year=season, name=t.name, country=t.country, state=t.state,
                                  rookie_year=t.rookie_year, count=1, norm_epa=_norm_epa(n))
        for n, t in sorted(teams.items())
    }
    production = _asked_bucket(PRODUCTION_BUCKET, rig.store)
    with rig.buckets_as(production):
        parquet.write_parquet(season, (Year(year=season), team_years, {}, {}, {}, {}), list(teams.values()))
    return production


# Objects an earlier run leaves in the rehearsal buckets (design, "The starting data and the
# empty state"): a snapshot, tables and prepared files of the season, the row store's
# last-sent records and ledger, the TBA cache archive, failure records, the live copy record.
EARLIER_RUN = {
    "rehearsal": ["snapshots/{s}.pkl.zst", "v2/parquet/{s}/matches.parquet.aaaaaaaaaaaa",
                  "v2/events/{s}.bbbbbbbbbbbb", "state/row_store/main/{s}/matches.json",
                  "state/row_store/main/owed.json", "tba-cache/{s}.tar.zst", "state/blob_collection"],
    "site": ["v2/events/{s}.bbbbbbbbbbbb.bin", "manifest.bin", "live/_record.bin"],
    "private": ["failures/tick.json", "failures/cycle-current.json"],
}


def leave_earlier_run(rehearsal: Any, site: Any, private: Any, row_store: Any, season: int) -> None:
    """The rehearsal buckets and the row store as an earlier run leaves them: its objects,
    and rows the tables of the next morning do not hold (a match of the season and a team
    year of the season before)."""
    for name in EARLIER_RUN["rehearsal"]:
        rehearsal.put(name.format(s=season), b"an earlier run's " + name.encode(), cache_control="no-store")
    for name in EARLIER_RUN["site"]:
        site.put(name.format(s=season), b"an earlier run's", "public, max-age=60")
    for name in EARLIER_RUN["private"]:
        private.put(name, b"{}", "private, max-age=0")
    rows = row_store.stores["main"].rows
    rows.setdefault("matches", {})[f"{season}zzzz_qm1"] = {
        "ord": "0", "cols": {"year": season, "key": f"{season}zzzz_qm1"}, "h": "earlier", "body": "{}"}
    rows.setdefault("team_years", {})[f"{season - 1}_1"] = {
        "ord": "0", "cols": {"year": season - 1}, "h": "earlier", "body": "{}"}


# --------------------------------------------------------------------------- the row store


def _observed_row_store(rig: "Rig") -> Any:
    from tests.fake_row_store import FakeRowStore

    class ObservedRowStore(FakeRowStore):
        """The fake row store, keeping each publish: its source, its tables' upserts and
        deletes, the calls from its opening to its commit, the wall and rehearsal times of
        its commit and the scores of the season's committed match rows."""

        def __init__(self) -> None:
            # Whole: the day's season and the teams, which the day changes and whose rows the
            # record reads (`committed_scores`, `final_ranks`); every other season as digests
            # (`FakeRowStore`'s `keep_whole`), which answer the protocol the same.
            season = rig.rec.manifest.season
            super().__init__(ROW_STORE_TOKEN, keep_whole=lambda table, cols: "year" not in cols or cols["year"] == season)
            self.publishes: List[Dict[str, Any]] = []
            self.opening: Optional[Dict[str, Any]] = None

        def _begin(self, store: Any, body: Dict[str, Any]) -> Dict[str, Any]:
            answer = super()._begin(store, body)
            if store is self.stores["main"]:
                self.opening = {"publish": answer["publish"], "source": body["source"], "tables": {},
                                "first_call": len(self.calls) - 1}
            return answer

        def _rows(self, store: Any, n: int, body: Dict[str, Any]) -> Dict[str, Any]:
            answer = super()._rows(store, n, body)
            if store is self.stores["main"] and self.opening is not None:
                t = self.opening["tables"].setdefault(body["table"], {"upserts": 0, "deletes": 0})
                t["upserts"] += len(body["upserts"])
                t["deletes"] += len(body["deletes"])
            return answer

        def _commit(self, store: Any, n: int) -> Dict[str, Any]:
            answer = super()._commit(store, n)
            if store is self.stores["main"] and self.opening is not None and self.opening["publish"] == n:
                done = self.opening
                self.opening = None
                done.update(calls=len(self.calls) - done["first_call"], wall=_iso(rig.wall_now()),
                            rehearsal=_iso(rig.rehearsal_now()),
                            tick=len(rig.ticks) if rig.route != OUTSIDE else None,
                            scores=rig.committed_scores(store))
                del done["first_call"]
                self.publishes.append(done)
            return answer

    return ObservedRowStore()


# --------------------------------------------------------------------------- the rig


def _contained_send(adapter: Any, request: Any, **kwargs: Any) -> requests.Response:
    """Every plain `requests` call of the process (the pipeline's calls to `BACKEND_URL`):
    to the pipeline's application in this process; any other address is refused."""
    if RIG is not None and request.url.startswith(PIPELINE_URL + "/"):
        return RIG.pipeline(request)
    raise requests.exceptions.ConnectionError(f"contained: {request.url} is outside the rehearsal")


RIG: Optional["Rig"] = None


@dataclass
class Options:
    day: date
    recording: str
    production: Optional[str]
    out: Path
    # The slow hour's share of answers never sent; None keeps the plan's (matchday.env's).
    no_answer_share: Optional[float] = None
    second_run: bool = True
    # The suite's plan (`fast_plan`): fewer cycles that still hold every stage.
    fast: bool = False


FAST_RATE = 6  # the fastest rate `src/clock.py` allows


def fast_plan(plan: Any) -> Any:
    """The suite's plan: the day's plan with its real-pace stretch cut to its first hour and every
    other stretch at rate 6. Every stage stays (a stretch at rate 1, the clump hour, the slow
    hour, the corrections, the end) in about half the cycles; `make matchday-local` keeps the
    day's own plan."""
    from matchday import plan as mp
    from src.clock import Plan, Segment

    real_from, _ = mp.real_pace_hours(plan)
    real_to = real_from + timedelta(hours=1)
    segments = [Segment(plan.start, real_from, FAST_RATE)] if plan.start < real_from else []
    segments.append(Segment(real_from, real_to, 1))
    if real_to < plan.end:
        segments.append(Segment(real_to, plan.end, FAST_RATE))
    return Plan(plan.start_wall, tuple(segments))


class Rig:
    """The run's parts and its record."""

    def __init__(self, opts: Options, rec: Recording, cache_dir: str, store: ObjectFiles) -> None:
        global RIG
        import main as pipeline_main
        import src.tba.main as tba_main
        from matchday import plan as mp
        from matchday import setup
        from matchday.stand_in.app import StandIn, make_app
        from src import clock
        from src.failures import sentry
        from src.google import site_store
        from src.row_store import client as rc

        self.opts = opts
        self.rec = rec
        self.cache_dir = cache_dir
        self.store = store
        self.lock = threading.Lock()
        self.wall = MORNING_WALL.timestamp()
        clock._wall_s = lambda: self.wall
        self.plan, dist = mp.make_plan(rec, opts.day, START_WALL)
        if opts.fast:
            self.plan = fast_plan(self.plan)
        if opts.no_answer_share is not None:
            dist = replace(dist, slow=replace(dist.slow, no_answer_share=opts.no_answer_share))
        self.dist = dist
        os.environ["CLOCK_PLAN"] = mp.plan_json(self.plan)
        self.ticks: List[Dict[str, Any]] = []
        self.reads: List[Dict[str, Any]] = []
        self.route = OUTSIDE
        self.run_lines: List[Dict[str, Any]] = []
        self.sentry_events: List[Dict[str, Any]] = []
        sentry.RUN_LINE_SENDER = self.run_lines.append
        sentry.SENDER = self.sentry_events.append
        sentry.API_LINE_SENDER = lambda line: None
        # Production's waits between two writes of one record object, and between tries:
        # durations, which a contained run does not wait out.
        from src import failures

        failures.RETRY_WAIT_S = 0
        failures.MIN_WRITE_GAP_S = 0
        rc._sleep = lambda s: None

        self.rehearsal = _asked_bucket(setup.NAMES["rehearsal"], store)
        site_store.FAKE.bucket = setup.NAMES["site"]
        site_store.PRIVATE_FAKE.bucket = setup.NAMES["private"]
        site_store.FAKE.objects = OnDisk(store)  # type: ignore[assignment]
        site_store.PRIVATE_FAKE.objects = OnDisk(store)  # type: ignore[assignment]
        self.row_store = _observed_row_store(self)

        def row_store_session() -> requests.Session:
            s = requests.Session()
            s.mount(ROW_STORE_URL, self.row_store.adapter())
            return s

        rc.new_session = row_store_session
        # The contained day runs the tick over the rehearsed season alone: no past recording.
        self.stand_in = StandIn(STAND_IN_KEY, self.plan, dist, opener=lambda: rec, past_opener=lambda: (),
                                wall=self.wall_now)
        self.transport = StandInTransport(self, make_app(self.stand_in))
        self.stand_in.sleep = self.transport.wait
        asyncio.run(self.stand_in.open())
        tba_main.session.mount(STAND_IN_URL, self.transport)
        HTTPAdapter.send = _contained_send
        self.app = pipeline_main.app
        RIG = self

    # -- the clock

    def wall_now(self) -> datetime:
        return datetime.fromtimestamp(self.wall, timezone.utc)

    def rehearsal_now(self) -> datetime:
        from src import clock

        return clock.rehearsal_time(self.plan, self.wall_now())

    def advance(self, seconds: float) -> None:
        with self.lock:
            self.wall += seconds

    def set_wall(self, at: datetime) -> None:
        with self.lock:
            self.wall = max(self.wall, at.timestamp())

    # -- the buckets

    @contextlib.contextmanager
    def buckets_as(self, bucket: Any) -> Any:
        """The pipeline's store is `bucket` meanwhile."""
        from src.google import parquet, snapshot, storage

        held = (storage._bucket, parquet._bucket, snapshot._bucket)
        for module in (storage, parquet, snapshot):
            module._bucket = lambda: bucket
        try:
            yield bucket
        finally:
            storage._bucket, parquet._bucket, snapshot._bucket = held

    def use_rehearsal_bucket(self) -> None:
        from src.google import parquet, snapshot, storage

        for module in (storage, parquet, snapshot):
            module._bucket = lambda: self.rehearsal

    def new_process(self) -> None:
        """A new process of production (module docstring): the module state a process keeps
        between requests made new, and the TBA cache folder emptied."""
        _fresh_process()
        shutil.rmtree(self.cache_dir)
        os.mkdir(self.cache_dir)

    @contextlib.contextmanager
    def other_process(self) -> Any:
        """A job of its own (the fill) beside the pipeline: it starts from a new process's
        state, and the pipeline's comes back after it."""
        held = _fresh_process()
        try:
            yield
        finally:
            _restore_process(held)

    # -- what the parts see

    def read(self, path: str, at: datetime, status: Optional[int]) -> None:
        self.reads.append({"path": path, "at": _iso(at), "status": status, "route": self.route,
                           "tick": len(self.ticks)})

    def committed_scores(self, store: Any) -> Dict[str, List[int]]:
        season = self.rec.manifest.season
        return {
            k: [r["cols"].get("red_score"), r["cols"].get("blue_score")]
            for k, r in store.rows.get("matches", {}).items()
            if r["cols"].get("year") == season and r["cols"].get("status") == "Completed"
        }

    def pipeline(self, request: Any) -> requests.Response:
        """The pipeline's own call to `BACKEND_URL`, answered by its application."""
        held, self.route = self.route, request.url[len(PIPELINE_URL):]
        try:
            status, headers, body = asyncio.run(_asgi(self.app, request.url, request.method, dict(request.headers)))
        finally:
            self.route = held
        return _response(request, status, headers, body)

    def tick(self, stage: str) -> Dict[str, Any]:
        """One conductor tick: the gate, and every call it starts, to their end."""
        from matchday.conductor import CONDUCTOR, TICK_ROUTE
        from matchday.load import user_agent

        first_read, first_call = len(self.reads), len(self.row_store.calls)
        first_publish = len(self.row_store.publishes)
        first_line = len(self.run_lines)
        began = time.monotonic()
        wall, rehearsal = self.wall_now(), self.rehearsal_now()
        self.route = TICK_ROUTE
        try:
            status, headers, raw = asyncio.run(_asgi(self.app, PIPELINE_URL + TICK_ROUTE, "GET",
                                                     {"user-agent": user_agent("tick", CONDUCTOR)}))
        finally:
            self.route = OUTSIDE
        json_answer = dict((k.lower(), v) for k, v in headers).get("content-type", "").startswith("application/json")
        tick = {
            "stage": stage, "wall": _iso(wall), "rehearsal": _iso(rehearsal), "end_wall": _iso(self.wall_now()),
            "http": status, "answer": json.loads(raw) if json_answer else None,
            "reads": list(range(first_read, len(self.reads))),
            "row_store_calls": len(self.row_store.calls) - first_call,
            "publishes": list(range(first_publish, len(self.row_store.publishes))),
            "finished": [_finish(line) for line in self.run_lines[first_line:] if _is_finish(line)],
            # This process's seconds for the tick: where a run's time goes; judges nothing.
            "process_s": round(time.monotonic() - began, 2),
            # Its memory now and its peak so far, and what the fakes hold of it: where a run's
            # memory goes and what climbs through the day; judges nothing.
            **_memory(self),
        }
        self.ticks.append(tick)
        if self.stand_in.unrecorded:
            raise Stopped(f"the stand-in was asked a path it has not recorded: {sorted(self.stand_in.unrecorded)[0]}")
        return tick

    def morning(self, stage: str) -> None:
        """Ticks a minute apart, the clock held at the window's start, until one answers
        skipped (the conductor's morning)."""
        at = MORNING_WALL
        for _ in range(MORNING_TICKS):
            with self.lock:
                self.wall = at.timestamp()
            tick = self.tick(stage)
            if tick["http"] == 200 and (tick["answer"] or {}).get("status") == "skipped":
                return
            at += timedelta(seconds=MORNING_TICK_S)
        raise Stopped(f"the morning did not answer skipped in {MORNING_TICKS} ticks")

    def fill(self, check_only: bool) -> Dict[str, Any]:
        """The fill job (or its check), its lines kept."""
        from matchday.compare import LINE
        from src import failures
        from src.row_store import fill

        out = _Lines()
        with self.other_process(), contextlib.redirect_stdout(out):
            with failures.run(fill.SOURCE, long=True):
                equal = fill.fill(None, "main", check_only)
        lines = [line for line in out.text().splitlines() if line.startswith(LINE)]
        sys.stdout.write(out.text())
        return {"equal": equal, "lines": lines}

    def setup(self, production: Any) -> List[str]:
        """The setup job: steps 1 (empty) and 2 (past seasons)."""
        from matchday import setup
        from src import constants
        from src.google import site_store

        self.new_process()
        keep = setup.copy_list(production, setup.FIRST_SEASON, constants.CURR_YEAR)
        setup.empty(setup.Buckets(self.rehearsal, site_store.FAKE, site_store.PRIVATE_FAKE), keep)
        copied = setup.copy(production, self.rehearsal)
        self.new_process()
        return copied

    def final_ranks(self) -> Dict[str, Dict[str, int]]:
        """Each team's rank at each event of the day, from the row store's team events."""
        season = self.rec.manifest.season
        day_events = {a.event for a in _appearances(self)}
        out: Dict[str, Dict[str, int]] = {}
        for r in self.row_store.stores["main"].rows.get("team_events", {}).values():
            cols = r["cols"]
            if cols.get("year") == season and cols.get("event") in day_events and cols.get("rank") is not None:
                out.setdefault(cols["event"], {})[str(cols["team"])] = cols["rank"]
        return out

    def state(self) -> Dict[str, Any]:
        """The stored state the next run starts from: the rehearsal bucket, both R2 buckets
        and the row store, by name and bytes."""
        from src.google import site_store
        from src.google.publish import MANIFEST_OBJECT

        generation = self.rehearsal.generation_of(MANIFEST_OBJECT)
        stores = {"rehearsal": self.rehearsal.objects, "site": site_store.FAKE.objects,
                  "private": site_store.PRIVATE_FAKE.objects}
        return {
            **{place: {n: comparable(place, n, bytes(objects[n]), generation) for n in sorted(objects)}
               for place, objects in stores.items()},
            "row_store": {t: {k: json.dumps(r, sort_keys=True).encode() for k, r in rows.items()}
                          for t, rows in self.row_store.stores["main"].rows.items()},
        }


def _memory(rig: Rig) -> Dict[str, Any]:
    """The process's resident memory and its peak so far (MB), the names the fakes keep
    bookkeeping for (each name written, about 1.4 KB in the two buckets together), and the
    fake objects' files on disk and their peak (MB). Read from Linux's `/proc` and
    `ru_maxrss` in kilobytes: the contained run is run on Linux."""
    import resource

    from src.google import site_store

    with open("/proc/self/statm") as f:
        rss_pages = int(f.read().split()[1])
    return {"rss_mb": rss_pages * resource.getpagesize() // 2**20,
            "rss_peak_mb": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024,
            "names_held": len(rig.rehearsal.metadata) + len(site_store.FAKE.metadata),
            "objects_mb": rig.store.bytes // 2**20, "objects_peak_mb": rig.store.peak // 2**20}


def _held_rows(rig: Rig) -> Dict[str, Any]:
    """How the fake row store holds its rows at the end: whole, or as digests and of which
    seasons."""
    rows = [r for table in rig.row_store.stores["main"].rows.values() for r in table.values()]
    digested = [r for r in rows if r["body"].startswith("sha256:")]
    return {"whole": len(rows) - len(digested), "digested": len(digested),
            "digested_seasons": sorted({r["cols"]["year"] for r in digested})}


def _appearances(rig: Rig) -> List[Any]:
    from matchday.stand_in import timeline

    return timeline.appearances(rig.rec, rig.opts.day, rig.dist)


def _none() -> None:
    return None


# The module state a process of the pipeline keeps between requests (each a module, its
# name and how a new process starts it): what it last read or wrote of its own objects, the
# row store's digests, the TBA cache's archives, the record's pacing and its open runs, the
# gate's event windows and last probe, the table directory of the API's reads, the records'
# summaries, the trailing files rendered, the index entries, the districts warned of.
PROCESS_STATE: Tuple[Tuple[str, str, Callable[[], Any]], ...] = (
    ("src.google.state_objects", "_written", dict),
    ("src.google.state_objects", "_held", dict),
    ("src.row_store.rows", "_DIGESTED", dict),
    ("src.tba.cache", "_manifest", dict),
    ("src.tba.cache", "_hydrated", set),
    ("src.tba.cache", "_dirty", set),
    ("src.tba.cache", "_meta_dirty", set),
    ("src.tba.cache", "_meta_persisted", dict),
    ("src.tba.cache", "_blocked", set),
    ("src.tba.cache", "_sweep_cursor", _none),
    ("src.failures", "_last_put", dict),
    ("src.failures", "_CLEARED_ELSEWHERE", set),
    ("src.failures.open_runs", "_open", dict),
    ("src.data.router", "_event_windows", dict),
    ("src.data.router", "_last_probe_mono", lambda: float("-inf")),
    ("src.db_duckdb.main", "_current_dir", _none),
    ("src.db_duckdb.main", "_prev_dir", _none),
    ("src.db_duckdb.main", "_keys", dict),
    ("src.db_duckdb.main", "_manifest_generation", _none),
    ("src.db_duckdb.main", "_last_sync", float),
    ("src.site.records_publish", "_read", dict),
    ("src.google.trailing_publish", "_last_rendered", dict),
    ("src.google.site_store", "last_index_entries", _none),
    ("src.tba.clean_data", "_warned_districts", set),
)


def _fresh_process() -> Dict[Any, Any]:
    """Every entry of `PROCESS_STATE` as a new process starts it, and the team parts this
    process wrote (kept on the R2 client); returns what was there."""
    import importlib

    from src.google import site_store

    held: Dict[Any, Any] = {}
    for module_name, attr, fresh in PROCESS_STATE:
        module = importlib.import_module(module_name)
        held[(module_name, attr)] = getattr(module, attr)
        setattr(module, attr, fresh())
    held["parts"] = (site_store.FAKE.written_parts, site_store.FAKE.named_parts)
    site_store.FAKE.written_parts, site_store.FAKE.named_parts = set(), set()
    return held


def _restore_process(held: Dict[Any, Any]) -> None:
    import importlib

    from src.google import site_store

    for module_name, attr, _ in PROCESS_STATE:
        setattr(importlib.import_module(module_name), attr, held[(module_name, attr)])
    site_store.FAKE.written_parts, site_store.FAKE.named_parts = held["parts"]


class _Lines:
    """A text stream kept whole, safe to write from several threads."""

    def __init__(self) -> None:
        self.parts: List[str] = []
        self.lock = threading.Lock()

    def write(self, s: str) -> int:
        with self.lock:
            self.parts.append(s)
        return len(s)

    def flush(self) -> None:
        return None

    def text(self) -> str:
        with self.lock:
            return "".join(self.parts)


def _event_text(event: Dict[str, Any]) -> str:
    """A Sentry event the pipeline sent, as its type, value and innermost frame."""
    values = event.get("exception", {}).get("values") or []
    if not values:
        text = event.get("message") or event.get("logentry", {}).get("message")
        if text:
            return str(text)
        if "body" in event:  # a log line
            return f"log {event.get('level')}: {event['body']}"
        tags = event.get("tags") or {}
        return " ".join(f"{k}={tags[k]}" for k in ("source", "kind", "subject") if k in tags) or str(sorted(event))
    last = values[-1]
    frames = (last.get("stacktrace") or {}).get("frames") or [{}]
    top = frames[-1]
    return f"{last.get('type')}: {last.get('value')} at {top.get('filename')}:{top.get('lineno')}"


def _is_finish(line: Dict[str, Any]) -> bool:
    return line.get("attributes", {}).get("event") == "finish"


FIGURES = ("source", "outcome", "full", "files_written", "files_built", "r2_calls", "gcs_calls",
           "row_store_upserts", "row_store_deletes", "row_store_built", "probes", "probes_changed",
           "tba_200", "tba_304", "tba_fault", "failure_kinds", "note_kinds")


def _finish(line: Dict[str, Any]) -> Dict[str, Any]:
    attrs = line.get("attributes", {})
    return {k: attrs[k] for k in FIGURES if k in attrs}


_TIME = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d+)?(Z|[+-]\d\d:\d\d)?")


def _no_times(value: Any) -> Any:
    """`value` with every time (an ISO 8601 text) and every duration (a key ending `_s`)
    left out."""
    if isinstance(value, dict):
        return {k: "<duration>" if k.endswith("_s") else _no_times(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_no_times(v) for v in value]
    if isinstance(value, str) and _TIME.fullmatch(value):
        return "<time>"
    return value


def _member(name: str, data: bytes) -> str:
    """A TBA cache archive's member: its `manifest.json` without its times (each path's
    `last_validated`, the cache's tier ages, are on the process's wall clock: durations)."""
    if name == "manifest.json":
        return json.dumps(_no_times(json.loads(data)), sort_keys=True)
    return data.hex()


def comparable(place: str, name: str, data: bytes, generation: int) -> bytes:
    """What of a stored object a second run must give again, with what no two runs can
    share left out, each for its reason:

    - gzip's header holds the moment it was written (`manifest.json`, the TBA cache's
      archives), and a tar archive each member's: the content is compared, the archive's
      own `manifest.json` without its times (`_member`);
    - a last-sent record of the row store (`state/row_store/…`) names the row store's
      publish (`publish`), which counts on across runs, and the table index generation of
      its rows (`tables`), a number the store gives each write: kept is whether `tables`
      names the live table index (`generation`), the rule a payment reads it by;
    - the failure record (`failures/…`, the private bucket) is written in the failure
      record's own clock, the process's wall clock (a duration's): its times and its runs'
      durations are left out.
    """
    if data[:2] == b"\x1f\x8b":
        data = gzip.decompress(data)
        if name.endswith(".tar.gz"):
            with tarfile.open(fileobj=io.BytesIO(data)) as tar:
                members = sorted((m.name, _member(m.name, tar.extractfile(m).read()) if m.isfile() else "")  # type: ignore[union-attr]
                                 for m in tar.getmembers())
            data = json.dumps(members).encode()
    if place == "rehearsal" and name.startswith("state/row_store/") and name.endswith(".json"):
        record = json.loads(data)
        if isinstance(record, dict) and "publish" in record:
            record.pop("publish")
            record["tables"] = record.get("tables") == generation
            data = json.dumps(record, sort_keys=True).encode()
    if place == "private" and name.startswith("failures/"):
        data = json.dumps(_no_times(_not_compared(json.loads(data), not_compared(name))), sort_keys=True).encode()
    return data


# Entries of the failure record no two runs share, left out of the comparison, each for its
# reason. Leaving them out cannot hide state leaking from one run into the next: every
# object of the three buckets and every row of the row store after the fill is compared
# byte for byte (or by its digest), each fill must print `equal=yes` for every table or the
# run stops, and every other entry of the failure record, of every kind and subject, is
# still compared.
#
# - `memory-high` and `run-slow`: notes measured from this process (its memory against the
#   machine's limit, its durations against their limits), never from stored state. The
#   contained run holds in one process what the real run keeps in separate services, so a
#   later morning meets a fuller process; the note says so about the machine, not about
#   what the run starts from.
# - `row-store-differs`: the morning's cycles check the row store before the fill (setup
#   step 4) brings it to the tables, so they record what the previous run left there (the
#   design, "The contained rehearsal": "The morning's cycles record `row-store-differs`
#   while the row store still holds an earlier run's rows, which only the fill removes").
#   Its subjects name the tables that run touched, which differ from run to run by design;
#   the row store itself, after the fill, is compared row by row (`Rig.state`). Only the
#   records of the sources that run before the fill: in the fill's own record
#   (`failures/job-row-store-fill.json`) the kind means the fill ended unequal, and is
#   compared.
PROCESS_NOTES = frozenset({"memory-high", "run-slow"})
BEFORE_THE_FILL = frozenset({"row-store-differs"})
FILL_RECORD = "failures/job-row-store-fill.json"


def not_compared(name: str) -> frozenset:
    """The kinds left out of the failure record `name`."""
    return PROCESS_NOTES if name == FILL_RECORD else PROCESS_NOTES | BEFORE_THE_FILL


def _not_compared(value: Any, kinds: frozenset) -> Any:
    """`value` with every entry whose `kind` is in `kinds` left out of its lists."""
    if isinstance(value, dict):
        return {k: _not_compared(v, kinds) for k, v in value.items()}
    if isinstance(value, list):
        return [_not_compared(v, kinds) for v in value if not (isinstance(v, dict) and v.get("kind") in kinds)]
    return value


def differences(first: Dict[str, Any], second: Dict[str, Any]) -> List[str]:
    """Each place, name and how two stored states differ."""
    out = []
    for place in first:
        a, b = first[place], second[place]
        if place == "row_store":
            for table in sorted(set(a) | set(b)):
                ra, rb = a.get(table, {}), b.get(table, {})
                out += [f"row_store {table} {k}: {'only first' if k not in rb else 'only second' if k not in ra else 'differs'}"
                        for k in sorted(set(ra) | set(rb)) if ra.get(k) != rb.get(k)]
            continue
        out += [f"{place} {n}: {'only first' if n not in b else 'only second' if n not in a else 'differs'}"
                for n in sorted(set(a) | set(b)) if a.get(n) != b.get(n)]
    return out


def _keep_differences(folder: Path, first: Dict[str, Any], second: Dict[str, Any], found: List[str]) -> None:
    """Both runs' bytes of each object that differs, under `folder/{first,second}/{place}/`,
    for whoever reads why."""
    for line in found:
        head, _, _ = line.rpartition(": ")
        place, _, name = head.partition(" ")
        if place == "row_store":
            table, _, name = name.partition(" ")
            a, b = first[place].get(table, {}).get(name), second[place].get(table, {}).get(name)
            name = f"{table}/{name}"
        else:
            a, b = first[place].get(name), second[place].get(name)
        for run_name, data in (("first", a), ("second", b)):
            if data is not None:
                file = folder / run_name / place / name
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_bytes(data)


# --------------------------------------------------------------------------- the run


def stages(plan: Any, dist: Any) -> List[Tuple[str, datetime]]:
    """Each stage of the day and the rehearsal time it starts at: the first real-pace hour
    (rate 1), the clump hour, the slow hour, the last real-pace hour, the fast hours after
    them (the corrections among them) and the end."""
    from matchday import plan as mp

    real_from, real_to = mp.real_pace_hours(plan)
    marks = [("fast-before", plan.start), ("rate-1", real_from), ("clump", dist.clump.start),
             ("slow", dist.slow.start), ("after-slow", dist.slow.end), ("fast-after", real_to),
             ("end", plan.end)]
    return sorted(((name, at) for name, at in marks if plan.start <= at <= plan.end), key=lambda m: m[1])


def stage_at(marks: List[Tuple[str, datetime]], at: datetime) -> str:
    return [name for name, start in marks if start <= at][-1]


def run(opts: Options) -> Dict[str, Any]:
    started = time.monotonic()
    rec = Recording.open(opts.recording)
    cache_dir = tempfile.mkdtemp(prefix="matchday-tba-cache-")
    store = ObjectFiles(objects_folder())
    try:
        # matchday.env's name (`setup.NAMES`, which imports `src.constants`: not yet).
        apply_settings(rec.manifest.season, env_values()["MATCHDAY_GCS_BUCKET"], cache_dir)
        return _run(opts, rec, cache_dir, store, started)
    finally:
        shutil.rmtree(cache_dir, ignore_errors=True)
        # A clean-up that fails raises naming the folder; the next run removes it.
        shutil.rmtree(store.folder)


def _run(opts: Options, rec: Recording, cache_dir: str, store: ObjectFiles, started: float) -> Dict[str, Any]:
    from matchday.stand_in import timeline
    from src import clock
    from src.google import site_store

    rig = Rig(opts, rec, cache_dir, store)
    if opts.production is None:
        production = synthesize_production(rec, rig)
    else:
        production = load_production(Path(opts.production), store)
    leave_earlier_run(rig.rehearsal, site_store.FAKE, site_store.PRIVATE_FAKE, rig.row_store,
                      rec.manifest.season)
    copied = rig.setup(production)
    after_setup = set(rig.rehearsal.objects)
    rig.use_rehearsal_bucket()
    rig.rehearsal.misses.clear()
    rig.morning("morning")
    morning_misses = sorted(set(rig.rehearsal.misses))
    morning_fill = rig.fill(check_only=False)
    if not morning_fill["equal"]:
        raise Stopped("the morning's fill did not print equal=yes for every table")
    # Read back only when the second run will compare with it: it holds every object's bytes.
    first_morning = rig.state() if opts.second_run else {}

    marks = stages(rig.plan, rig.dist)
    at = START_WALL
    # Two ticks past the plan's end, the clock held there: the last appearance's cycle, then a
    # tick that sees nothing new (each event Completed, no longer probed).
    end = rig.plan.end_wall + timedelta(seconds=2 * TICK_S)
    while at <= end:
        rig.set_wall(at)
        rig.tick(stage_at(marks, clock.rehearsal_time(rig.plan, at)))
        at += timedelta(seconds=TICK_S)
    comparison = rig.fill(check_only=True)
    final_ranks = rig.final_ranks()

    second: Dict[str, Any] = {"ran": False}
    if opts.second_run:
        rig.setup(production)
        rig.use_rehearsal_bucket()
        with rig.lock:
            rig.wall = MORNING_WALL.timestamp()
        rig.morning("second-morning")
        second_fill = rig.fill(check_only=False)
        if not second_fill["equal"]:
            raise Stopped("the second run's fill did not print equal=yes for every table")
        second_morning = rig.state()
        found = differences(first_morning, second_morning)
        _keep_differences(opts.out / "second-run", first_morning, second_morning, found)
        second = {"ran": True, "fill": second_fill, "differences": found}

    return {
        "day": opts.day.isoformat(),
        "plan": json.loads(os.environ["CLOCK_PLAN"]),
        "disturbances": json.loads(timeline.dump_disturbances(rig.dist)),
        "stages": [[name, _iso(at)] for name, at in marks],
        "appearances": [
            {"match": a.match, "event": a.event, "at": _iso(a.at), "correction": a.correction,
             "red_score": a.red_score, "blue_score": a.blue_score,
             "wall": _iso(clock.wall_time(rig.plan, a.at))}
            for a in timeline.appearances(rec, opts.day, rig.dist)
        ],
        "recorded_paths": rec.paths(),
        "production": sorted(production.objects),
        "copied": copied,
        "after_setup": sorted(after_setup),
        "morning_misses": morning_misses,
        "morning_fill": morning_fill,
        "ticks": rig.ticks,
        "reads": rig.reads,
        "publishes": rig.row_store.publishes,
        "comparison": comparison,
        "final_ranks": final_ranks,
        "day_matches": len(timeline.day_matches(rec, opts.day)),
        "second_run": second,
        "row_store_rows": _held_rows(rig),
        "memory": _memory(rig),
        "sentry_errors": len(rig.sentry_events),
        "sentry_events": [_event_text(ev) for ev in rig.sentry_events],
        "seconds": round(time.monotonic() - started, 1),
    }


# The whole day's bounds (the design, "The volume figures"). The staying-current page computed
# the rows that change on 2026-03-21 from the recording with the sending step as it builds
# rows now: about 410 a scored match, a median 4,200 a tick; the bounds hold those within
# about half either way. The replay's older 1,174 a match counted every row of a team rebuilt
# whole. The slice holds far fewer teams (66 a match), so the bounds judge the whole day only.
UPSERTS_PER_MATCH = (250, 650)
MEDIAN_UPSERTS_PER_SCORED_PUBLISH = (2_500, 6_000)
HELD_FILE = "held-{release}.json"


def day_publishes(record: Dict[str, Any]) -> List[Dict[str, Any]]:
    """The first run's publishes of the day's cycles (neither the morning's nor the fill's)."""
    stages = [t["stage"] for t in record["ticks"]]
    return [p for p in record["publishes"] if p["source"] == "cycle-current" and p["tick"] is not None
            and stages[p["tick"]] not in ("morning", "second-morning")]


def per_publish(record: Dict[str, Any]) -> List[Dict[str, int]]:
    """Each publish of the day: matches scored (whose committed score is new), rows upserted
    and deleted, row store calls, prepared files its cycle wrote."""
    day = day_publishes(record)
    morning = [p for p in record["publishes"] if p["source"] == "cycle-current" and p["tick"] is not None
               and record["ticks"][p["tick"]]["stage"] == "morning"]
    previous = morning[-1]["scores"]
    out = []
    for p in day:
        cycle = [f for f in record["ticks"][p["tick"]]["finished"] if f.get("source") == "cycle-current"]
        out.append({
            "scored": sum(1 for k, s in p["scores"].items() if previous.get(k) != s),
            "upserts": sum(t["upserts"] for t in p["tables"].values()),
            "deletes": sum(t["deletes"] for t in p["tables"].values()),
            "calls": p["calls"],
            "files": cycle[0]["files_written"] if cycle else 0,
        })
        previous = p["scores"]
    return out


def _nearest_rank(values: List[int], p: float) -> int:
    """The nearest-rank percentile, as the report's."""
    ordered = sorted(values)
    return ordered[max(0, math.ceil(p / 100 * len(ordered)) - 1)] if ordered else 0


def summary(record: Dict[str, Any], rec: Recording, volume: bool = True) -> Tuple[List[str], List[str]]:
    """What `make matchday-local` prints: the volume figures beside their bounds, the rank
    comparison of every event of the day, the day's match count; no timing is a verdict. And
    the list of what did not hold, which fails the command."""
    figures = per_publish(record)
    scored = sum(f["scored"] for f in figures)
    upserts = sum(f["upserts"] for f in figures)
    per_match = upserts / scored if scored else 0.0
    low, high = UPSERTS_PER_MATCH
    scored_upserts = [f["upserts"] for f in figures if f["scored"]]
    median = statistics.median(scored_upserts) if scored_upserts else 0
    mlow, mhigh = MEDIAN_UPSERTS_PER_SCORED_PUBLISH
    files = [f["files"] for f in figures]
    failed: List[str] = []
    if volume and not low <= per_match <= high:
        failed.append(f"upserts per scored match {per_match:.0f} outside {low:,} to {high:,}")
    if volume and not mlow <= median <= mhigh:
        failed.append(f"median upserts of a publish with scores {median:,.0f} outside {mlow:,} to {mhigh:,}")
    if not record["comparison"]["equal"]:
        failed.append("the row store does not equal the tables at the end")
    lines = [
        f"matches of the day scored in the row store: {sum(1 for a in record['appearances'] if not a['correction'])}"
        f" (the recording's day: {record['day_matches']}; 1,572 on 2026-03-21)",
        f"upserts per scored match: {per_match:.0f} ({upserts} over {scored} scores;"
        f" bound {low:,} to {high:,}: {'within' if low <= per_match <= high else 'outside'})",
        f"median upserts of a publish with scores: {median:,.0f} (bound {mlow:,} to {mhigh:,}:"
        f" {'within' if mlow <= median <= mhigh else 'outside'})",
        f"publishes of the day: {len(figures)}; deletes {sum(f['deletes'] for f in figures)};"
        f" row store calls a publish {sorted({f['calls'] for f in figures})}",
        f"prepared files written a cycle: at most {max(files) if files else 0},"
        f" 99th percentile {_nearest_rank(files, 99)}"
        " (bound: production's 99th percentile of files_written over 30 days, read by the build)",
        f"row store equal to the tables at the end: {'yes' if record['comparison']['equal'] else 'no'}",
    ]
    for event, ranks in sorted(record["final_ranks"].items()):
        tba = rec.json(f"event/{event}/rankings")
        recorded = {r["team_key"][3:]: r["rank"] for r in (tba or {}).get("rankings", [])}
        differ = sorted(t for t in recorded if ranks.get(t) != recorded[t])
        lines.append(f"ranks at {event}: {len(recorded)} teams, {len(differ)} differ from TBA's final"
                     + (f" ({', '.join(differ[:5])})" if differ else ""))
    second = record["second_run"]
    if second.get("ran"):
        lines.append(f"second run's morning: {'the same' if not second['differences'] else str(len(second['differences'])) + ' differences'}")
        if second["differences"]:
            failed.append(f"the second run's morning differs from the first's in {len(second['differences'])} places")
    lines.append(f"run: {record['seconds']} s and a peak of {record['memory']['rss_peak_mb']:,} MB on this machine"
                 " (judges nothing)")
    return lines, failed


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m matchday.contained", description=__doc__.splitlines()[0])
    ap.add_argument("--day", required=True, type=date.fromisoformat)
    ap.add_argument("--recording", help="the recording's folder (default: make matchday-fetch's)")
    ap.add_argument("--production", help="production's past seasons, make matchday-fetch's folder "
                                         "(default: one past season synthesized for the recording's teams)")
    ap.add_argument("--out", help="where run.json and the pipeline's log are written (default: a new folder)")
    ap.add_argument("--no-answer-share", type=float, help="the slow hour's share of answers never sent "
                                                           "(default: matchday.env's)")
    ap.add_argument("--no-second-run", action="store_true", help="skip the second run's morning")
    ap.add_argument("--fast", action="store_true", help="the suite's plan: one real-pace hour, rate 6 elsewhere")
    ap.add_argument("--slice", action="store_true", help="a slice of the day: the whole day's volume bounds are"
                                                          " printed, not judged")
    ap.add_argument("--release", help="the commit rehearsed: when every bound holds, its record is written"
                                      " for make matchday's checks")
    a = ap.parse_args(argv)
    local = LOCAL_ROOT / a.day.isoformat()
    out = Path(a.out) if a.out else Path(tempfile.mkdtemp(prefix=f"matchday-contained-{a.day.isoformat()}-"))
    out.mkdir(parents=True, exist_ok=True)
    opts = Options(day=a.day, recording=a.recording or f"{local}/recording/", production=a.production,
                   out=out, no_answer_share=a.no_answer_share, second_run=not a.no_second_run,
                   fast=a.fast)
    log = out / "pipeline.log"
    try:
        with open(log, "w", encoding="utf-8") as f, contextlib.redirect_stdout(f), contextlib.redirect_stderr(f):
            record = run(opts)
    except Stopped as e:
        # The run stops saying why, its record kept for whoever reads why (as the conductor's).
        stopped: Dict[str, Any] = {"stopped": str(e)}
        if RIG is not None:
            stopped.update(ticks=RIG.ticks, reads=RIG.reads, publishes=RIG.row_store.publishes,
                           sentry_events=[_event_text(ev) for ev in RIG.sentry_events])
        (out / "run.json").write_text(json.dumps(stopped, indent=1, sort_keys=True), encoding="utf-8")
        sys.exit(f"matchday-contained: stopped: {e} (record {out / 'run.json'}, log {log})")
    (out / "run.json").write_text(json.dumps(record, indent=1, sort_keys=True), encoding="utf-8")
    lines, failed = summary(record, Recording.open(opts.recording), volume=not a.slice)
    for line in lines:
        print(f"matchday-contained: {line}")
    print(f"matchday-contained: record {out / 'run.json'}, log {log}")
    if failed:
        print("matchday-contained: did not hold: " + "; ".join(failed))
        return 1
    if a.release and not a.slice and not a.fast:
        # The record `make matchday`'s checks require for the release it rehearses.
        held = local / HELD_FILE.format(release=a.release)
        held.parent.mkdir(parents=True, exist_ok=True)
        held.write_text(json.dumps({"release": a.release, "day": a.day.isoformat(), "record": str(out / "run.json")}),
                        encoding="utf-8")
        print(f"matchday-contained: held for release {a.release[:12]} ({held})")
    return 0


if __name__ == "__main__":
    sys.exit(main())

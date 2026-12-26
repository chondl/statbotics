"""The watcher on the recorded slice, every outside system a fake (the plan's
Verification, "The fakes").

- **TBA**: the stand-in's `timeline.answer` over the slice
  (`tests/data/matchday/2026-03-21/`), behind a `requests` transport mounted on
  `src.tba.main.session` (`StandIn`); the clock it answers at is the calendar clock the
  test moves (`clock._wall_s`). A test can post an answer of its own (`post`) or make a
  path fail (`down`).
- **R2**: `site_store.FAKE` (the site bucket) and `site_store.PRIVATE_FAKE` (the private
  bucket, through unit 3's `src.watcher.store`), with ETag preconditions.
- **The row store**: `tests/fake_row_store.py`, the suite's autouse `row_store` fixture.
- **The grant**: `src.watcher.grant.Alone` (the plain process), or a test's own `post`.

The past seasons are one season synthesized for the slice's teams (as the contained
rehearsal's "synthesized past season"), written as the private bucket's copy
(`watcher/parquet/past/team_years.parquet`).

The season is the slice's, 2026: the current season is pinned to 2026 (`constants`, and
the two modules that copy it at import and that the season's renders read).

`Slice.tick_publish` is the comparison every equality test makes: the tick's own
whole-season computation of the same answers (`src.data.main.process_year`, a full
cycle, its publish left to the caller as the tick's full cycle does), its rows as the
tick builds them (`rows.with_boards(build_rows(...))`, each held to the rows the encodings
before orjson build, `tests/reference_encoders.py`) and every prepared file rendered
whole; and `Slice.published` reads what the watcher published: the fake row store's rows
and every file the private manifest names, read from the site bucket.
"""

from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Iterator, List, Optional, Set, Tuple

import requests
from requests.adapters import BaseAdapter
from requests.structures import CaseInsensitiveDict

import src.constants as constants
import src.tba.main as tba_main
from matchday.recording import Recording
from matchday.reference import differences, prepared  # noqa: F401 (the equality tests import both from here)
from matchday.stand_in import timeline
from src import clock, failures
from src.data import main as data_main
from src.db.models import Team, TeamYear, Year
from src.google import parquet, site_store, storage
from src.google.publish import Manifest
from src.row_store import rows as rs
from src.watcher import files as files_mod
from src.watcher import season, seed_copy, store
from src.watcher.answers import Answers
from src.watcher.config import GRANT_NONE, Settings
from src.watcher.files import Files
from src.watcher.grant import Alone
from src.watcher.past import Past
from src.watcher.rows import HolderClient, Rows
from src.watcher.uploads import Uploads
from src.watcher.watcher import Watcher
from tests import reference_encoders
from tests.fake_gcs import FakeBucket

SLICE = Path(__file__).parent / "data" / "matchday" / "2026-03-21"
SEASON = 2026
DAY = date(2026, 3, 21)
FAR = datetime(2000, 1, 1, tzinfo=timezone.utc)
ROW_STORE_URL = "http://127.0.0.1:8787"


def quiet() -> timeline.Disturbances:
    """No clump, no slow hour, no correction."""
    return timeline.Disturbances(
        seed=1,
        clump=timeline.Clump(FAR, FAR + timedelta(seconds=1), 60),
        slow=timeline.Slow(FAR, FAR + timedelta(seconds=1), 1, 1, 0.0),
        corrections=timeline.Corrections(0.0, 0),
    )


def with_corrections(share: float = 0.5, after_s: int = 180) -> timeline.Disturbances:
    d = quiet()
    return timeline.Disturbances(d.seed, d.clump, d.slow, timeline.Corrections(share, after_s))


class StandIn(BaseAdapter):
    """The stand-in's answers behind the TBA session, at the calendar clock."""

    def __init__(self, rec: Recording, dist: timeline.Disturbances, shift: Callable[[], timedelta]) -> None:
        super().__init__()
        self.rec = rec
        self.dist = dist
        self.shift = shift
        self.asks: List[Tuple[str, Optional[str]]] = []
        self.posted: Dict[str, bytes] = {}
        self.down: Set[str] = set()

    def send(self, request: Any, **kwargs: Any) -> requests.Response:
        path = request.url[len(tba_main.read_prefix) :].partition("?")[0]
        sent_etag = request.headers.get("If-None-Match")
        self.asks.append((path, sent_etag))
        if path in self.down:
            return self._response(request, 503, b"", None)
        if path in self.posted:
            body = self.posted[path]
            return self._answer(request, 200, body, timeline.etag_of(body), sent_etag)
        a = timeline.answer(self.rec, path, clock.now() - self.shift(), self.dist)
        if a is None:
            return self._response(request, 404, b"", None)
        return self._answer(request, a.status, a.body, a.etag, sent_etag)

    def _answer(self, request: Any, status: int, body: bytes, etag: str, sent: Optional[str]) -> requests.Response:
        if status == 200 and sent == etag:
            return self._response(request, 304, b"", etag)
        return self._response(request, status, body, etag)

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


def slice_teams(rec: Recording) -> Dict[int, Team]:
    """Every team of the slice's team pages, as TBA's team list gives it."""
    teams: Dict[int, Team] = {}
    for path in rec.paths():
        if path.startswith("teams/"):
            for t in rec.json(path):
                teams[t["team_number"]] = Team(
                    team=t["team_number"], name=t.get("nickname") or str(t["team_number"]),
                    rookie_year=t.get("rookie_year"), country=t.get("country"), state=t.get("state_prov"),
                )
    return teams


def past_season(rec: Recording) -> None:
    """One past season, 2025, for every team of the slice's team pages, each with a
    made-up normalised EPA (as the contained rehearsal's synthesized season), written to
    the pipeline's tables in Google's storage (the fake) by the pipeline's own writer."""
    teams = slice_teams(rec)
    year = SEASON - 1
    team_years = {
        f"{n}_{year}": TeamYear(team=n, year=year, name=t.name, country=t.country, state=t.state,
                                rookie_year=t.rookie_year, count=1, norm_epa=1300.0 + (n * 7919) % 500)
        for n, t in sorted(teams.items())
    }
    objs = (Year(year=year), team_years, {}, {}, {}, {})
    parquet.write_parquet(year, objs, list(teams.values()))


class Slice:
    """The slice, the clock and the fakes, set up for one test."""

    def __init__(
        self, monkeypatch: Any, tmp_path: Path, row_store: Any, dist: Optional[timeline.Disturbances] = None,
        season: int = SEASON,
    ) -> None:
        """``season``: the current season; one after the slice's makes the slice's season
        the trailing one (its window open while the calendar clock is before Dec 28)."""
        self.monkeypatch = monkeypatch
        self.season = season
        self.row_store = row_store
        self.rec = Recording.open(str(SLICE))
        self.now = datetime(2026, 3, 21, 18, 0, tzinfo=timezone.utc)
        self.shift_by = timedelta(0)
        self.stand_in = StandIn(self.rec, dist or quiet(), lambda: self.shift_by)
        import src.data.epa.main as epa_main
        import src.data.teams as data_teams
        import src.data.wins as data_wins
        import src.db.models.team_year as model_team_year
        import src.site.team_year as site_team_year
        from src.db_duckdb import main as duck

        # The season in force, where it is read at call time and where a module copies it.
        for module in (constants, model_team_year, site_team_year, epa_main, data_wins, data_teams):
            monkeypatch.setattr(module, "CURR_YEAR", season)
        # The tick's tables, read afresh at every read from what the index of this test's
        # bucket names (the real sync reads the index the client transcodes from gzip,
        # which the fake bucket does not).
        self.table_dirs = 0

        def tables_dir() -> str:
            self.table_dirs += 1
            base = tmp_path / f"tables{self.table_dirs}"
            manifest = storage.read_manifest()
            for logical, key in ({} if manifest is None else manifest.blobs).items():
                if logical.startswith("parquet/"):
                    path = base / logical
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(self.gcs.blob(key).download_as_bytes())
            base.mkdir(parents=True, exist_ok=True)
            return str(base)

        monkeypatch.setattr(duck, "_sync", tables_dir)
        monkeypatch.setattr(clock, "_wall_s", lambda: self.now.timestamp())
        monkeypatch.setenv("ROW_STORE_RECORDS", "r2")
        monkeypatch.setenv("ROW_STORE_URL", ROW_STORE_URL)
        monkeypatch.setenv("ROW_STORE_TOKEN", "row-store-token-for-tests")
        session = requests.Session()
        session.mount(tba_main.read_prefix, self.stand_in)
        monkeypatch.setattr(tba_main, "session", session)
        monkeypatch.setattr(tba_main, "TBA_CACHE_DIR", str(tmp_path / "tba"))
        self.gcs = FakeBucket()
        from src.google import snapshot

        for module in (storage, parquet, snapshot):
            monkeypatch.setattr(module, "_bucket", lambda: self.gcs)
        url = ROW_STORE_URL

        def new_session() -> requests.Session:
            s = requests.Session()
            s.mount(url, row_store.adapter())
            return s

        from src.row_store import client as rc

        monkeypatch.setattr(rc, "new_session", new_session)
        # The past season in the tick's tables, then the reprocess job's copy of the past
        # inputs into the private bucket, as production makes it.
        past_season(self.rec)
        with failures.run("job-reprocess", long=True):
            index = seed_copy.pipeline_index()
            seed_copy.copy_past_seasons(index)
            seed_copy.copy_past_inputs(index)
        self.tick_mirror = site_store.FakeMirror()
        self.run: Optional[failures.Run] = None

    # --- the clock ------------------------------------------------------------------

    def at(self, when: datetime) -> None:
        self.now = when

    def move(self, seconds: float) -> None:
        self.now = self.now + timedelta(seconds=seconds)

    def day_window(self) -> Tuple[datetime, datetime]:
        return timeline.day_window(self.rec, DAY)

    # --- a watcher ------------------------------------------------------------------

    def watcher(
        self, s: Optional[Settings] = None, grant: Any = None, data_url: Optional[str] = None,
        past: Optional[Callable[[], Any]] = None,
    ) -> Watcher:
        """``past``: how the watcher reads the past seasons (the private bucket's copy,
        ``Past.read``, unless given)."""
        s = s or Settings(grant=GRANT_NONE)
        grant = grant or Alone()
        client = HolderClient(ROW_STORE_URL, "row-store-token-for-tests", grant.holder)
        return Watcher(
            s,
            answers=Answers(),
            grant=grant,
            rows=Rows(client, s.row_batch_rows, s.row_pause_s),
            # The puts made in this thread by the upload process's own `run_batch`, into the
            # fake bucket in memory (the process itself: test_watcher_uploads.py).
            files=Files(store, grant, data_url, Uploads(s.upload_workers, separate=False)),
            store=store,
            past=past or (lambda: Past.read(store)),
            compute=season.compute_season,
            load_teams=season.load_teams,
            team_pages=season.team_pages,
            # A freeze lasts the process's life; the suite's process runs many watchers
            # (test_watcher_collector.py holds the real one).
            hold_frozen=lambda: None,
        )

    @contextmanager
    def running(self, w: Watcher) -> Iterator[Watcher]:
        with failures.run("watcher", long=True) as run:
            w.run = run
            yield w

    # --- the comparison -------------------------------------------------------------

    def tick_publish(self, answers: Answers, past: Any = None) -> Tuple[Dict[str, str], Dict[str, str]]:
        """The tick's own full cycle of these answers (``data_main._update_curr_year_held``:
        its reader over TBA's session, the rating steps, ``post_process``, the prune and
        ``publish_curr_year``), into its own site bucket: every row it sends
        (``table/key`` -> hash) and every prepared file a page reads (``prepared``). Run
        twice, so its tables, which ``events/all`` and the prune read, are its own. The
        normalised-EPA tables the process keeps (``agg._TABLES``, keyed by the season teams'
        EPAs) are emptied first, so the tick fits its own table and is never handed the one the
        watcher's computation fitted: a table that depended on anything but those EPAs would
        differ here instead of passing unseen."""
        from src.data.epa import agg

        agg.forget_norm_epa_tables()
        sent: List[Any] = []

        def publish_rows(year: int, objs: Any, teams: Any, **kwargs: Any) -> bool:
            sent.append((year, objs, teams))
            return True

        self.monkeypatch.setattr(data_main, "publish_rows", publish_rows)
        watcher_mirror = site_store.FAKE
        site_store.FAKE = self.tick_mirror
        try:
            with season.serving(answers):
                for _ in range(2):
                    if self.season != SEASON:
                        # The slice's season trailing: its full trailing cycle first, then the
                        # current season's full cycle, which the chain (``chain_pending``) runs
                        # after a trailing cycle that changed its team years.
                        with failures.run("cycle-trailing", long=True):
                            data_main._update_trailing_year_held(True)
                    with failures.run("cycle-current", long=True):
                        data_main._update_curr_year_held(False, False)
            manifest = storage.read_manifest()
        finally:
            site_store.FAKE = watcher_mirror
        rows: Dict[str, str] = {}
        for year in sorted({s[0] for s in sent}):
            _, objs, teams = [s for s in sent if s[0] == year][-1]
            tables = rs.with_boards(year, objs, rs.build_rows(year, objs, teams))
            # Every row the tick builds is the row the encodings before orjson built,
            # byte for byte, at every cycle of every slice test (week 1's included).
            with reference_encoders.reference():
                before = rs.with_boards(year, objs, rs.build_rows(year, objs, teams))
            assert reference_encoders.as_tuples(tables) == reference_encoders.as_tuples(before), year
            rows.update({f"{t}/{k}": r.h for t, table in tables.items() for k, r in table.items()})
        assert manifest is not None
        return rows, prepared(self.tick_mirror, manifest)

    def published(self) -> Tuple[Dict[str, str], Dict[str, str]]:
        """What the watcher published: the row store's rows of the live seasons and the
        teams, and every prepared file a page reads (``prepared``)."""
        held = self.row_store.stores["main"].rows
        seasons = {SEASON, self.season}
        rows = {
            f"{t}/{k}": r["h"]
            for t, table in held.items()
            for k, r in table.items()
            if t == "teams" or r["cols"].get("year") in seasons
        }
        got = store.read(files_mod.manifest_key())
        manifest = Manifest() if got is None else Manifest.from_json(got.body)
        return rows, prepared(site_store.FAKE, manifest)


# What a page reads, and the exclusions (the tables, the home files' stamps), are defined once,
# in the rehearsal's reference (`matchday.reference`), which judges a real watcher run the same
# way: `prepared` and `differences`.

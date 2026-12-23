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
tick builds them (`rows.with_boards(build_rows(...))`) and every prepared file rendered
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
from matchday.stand_in import timeline
from src import clock, failures
from src.data import main as data_main
from src.data.utils import create_objs
from src.db.models import Team, TeamYear, Year
from src.google import parquet, site_store, storage
from src.google.publish import Manifest, content_hash
from src.row_store import rows as rs
from src.watcher import files as files_mod
from src.watcher import season, store
from src.watcher.answers import Answers
from src.watcher.config import GRANT_NONE, Settings
from src.watcher.files import Files
from src.watcher.grant import Alone
from src.watcher.past import KEY as PAST_KEY, Past
from src.watcher.rows import HolderClient, Rows
from src.watcher.watcher import Watcher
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


def past_season(rec: Recording) -> bytes:
    """One past season, 2025, for every team of the slice's team pages, each with a
    made-up normalised EPA (as the contained rehearsal's synthesized season)."""
    teams: Dict[int, Team] = {}
    for path in rec.paths():
        if path.startswith("teams/"):
            for t in rec.json(path):
                teams[t["team_number"]] = Team(
                    team=t["team_number"], name=t.get("nickname") or str(t["team_number"]),
                    rookie_year=t.get("rookie_year"), country=t.get("country"), state=t.get("state_prov"),
                )
    year = SEASON - 1
    team_years = {
        f"{n}_{year}": TeamYear(team=n, year=year, name=t.name, country=t.country, state=t.state,
                                rookie_year=t.rookie_year, count=1, norm_epa=1300.0 + (n * 7919) % 500)
        for n, t in sorted(teams.items())
    }
    objs = (Year(year=year), team_years, {}, {}, {}, {})
    return parquet.build_parquet(year, objs, list(teams.values())).uploads[f"parquet/{year}/team_years.parquet"]


class Slice:
    """The slice, the clock and the fakes, set up for one test."""

    def __init__(self, monkeypatch: Any, tmp_path: Path, row_store: Any, dist: Optional[timeline.Disturbances] = None) -> None:
        self.monkeypatch = monkeypatch
        self.row_store = row_store
        self.rec = Recording.open(str(SLICE))
        self.now = datetime(2026, 3, 21, 18, 0, tzinfo=timezone.utc)
        self.shift_by = timedelta(0)
        self.stand_in = StandIn(self.rec, dist or quiet(), lambda: self.shift_by)
        for module, name in ((constants, "CURR_YEAR"),):
            monkeypatch.setattr(module, name, SEASON)
        import src.db.models.team_year as model_team_year
        import src.site.team_year as site_team_year

        monkeypatch.setattr(model_team_year, "CURR_YEAR", SEASON)
        monkeypatch.setattr(site_team_year, "CURR_YEAR", SEASON)
        monkeypatch.setattr(clock, "_wall_s", lambda: self.now.timestamp())
        monkeypatch.setenv("ROW_STORE_RECORDS", "r2")
        monkeypatch.setenv("ROW_STORE_URL", ROW_STORE_URL)
        session = requests.Session()
        session.mount(tba_main.read_prefix, self.stand_in)
        monkeypatch.setattr(tba_main, "session", session)
        monkeypatch.setattr(tba_main, "TBA_CACHE_DIR", str(tmp_path / "tba"))
        self.gcs = FakeBucket()
        monkeypatch.setattr(storage, "_bucket", lambda: self.gcs)
        url = ROW_STORE_URL

        def new_session() -> requests.Session:
            s = requests.Session()
            s.mount(url, row_store.adapter())
            return s

        from src.row_store import client as rc

        monkeypatch.setattr(rc, "new_session", new_session)
        store.write(PAST_KEY, past_season(self.rec), None)
        self.run: Optional[failures.Run] = None

    # --- the clock ------------------------------------------------------------------

    def at(self, when: datetime) -> None:
        self.now = when

    def move(self, seconds: float) -> None:
        self.now = self.now + timedelta(seconds=seconds)

    def day_window(self) -> Tuple[datetime, datetime]:
        return timeline.day_window(self.rec, DAY)

    # --- a watcher ------------------------------------------------------------------

    def watcher(self, s: Optional[Settings] = None, grant: Any = None, data_url: Optional[str] = None) -> Watcher:
        s = s or Settings(grant=GRANT_NONE)
        grant = grant or Alone()
        client = HolderClient(ROW_STORE_URL, "row-store-token-for-tests", grant.holder)
        return Watcher(
            s,
            answers=Answers(),
            grant=grant,
            rows=Rows(client),
            files=Files(store, grant, data_url),
            store=store,
            past=lambda: Past.read(store),
            compute=season.compute_season,
            load_teams=season.load_teams,
            team_pages=season.team_pages,
        )

    @contextmanager
    def running(self, w: Watcher) -> Iterator[Watcher]:
        with failures.run("watcher", long=True) as run:
            w.run = run
            yield w

    # --- the comparison -------------------------------------------------------------

    def tick_publish(self, answers: Answers, past: Past) -> Tuple[Dict[str, str], Dict[str, str]]:
        """The tick's whole-season publish of these answers: ``table/key`` -> row hash and
        logical path -> content digest (the four Upcoming files left out: they follow the
        clock of their render)."""
        teams = season.load_teams(answers)
        with season.serving(answers):
            with failures.run("cycle-current", long=True):
                teams, objs = data_main.process_year(
                    SEASON, False, False, False, teams, create_objs(SEASON), past.seed(SEASON, {})
                )
        tables = rs.with_boards(SEASON, objs, rs.build_rows(SEASON, objs, teams))
        rows = {f"{t}/{k}": r.h for t, table in tables.items() for k, r in table.items()}
        out = storage.Rendered(Manifest())
        with failures.run("cycle-current", long=True):
            files_mod.render_current(SEASON, objs, teams, past.by_team([SEASON]), None, None, {}, [], out)
        upcoming = set(storage.UPCOMING_PATHS.values())
        files = {p: content_hash(d) for p, d in out.files.items() if p not in upcoming}
        return rows, files

    def published(self) -> Tuple[Dict[str, str], Dict[str, str]]:
        """What the watcher published: the row store's rows of the season and the teams,
        and every file the private manifest names, as the site bucket holds it."""
        held = self.row_store.stores["main"].rows
        rows = {
            f"{t}/{k}": r["h"]
            for t, table in held.items()
            for k, r in table.items()
            if t == "teams" or r["cols"].get("year") == SEASON
        }
        got = store.read(files_mod.manifest_key(SEASON))
        manifest = Manifest() if got is None else Manifest.from_json(got.body)
        upcoming = set(storage.UPCOMING_PATHS.values())
        files: Dict[str, str] = {}
        for logical, key in manifest.blobs.items():
            if logical in upcoming:
                continue
            data = site_store.mirror_get(key)
            assert data is not None, f"the index names {key}, which the bucket does not hold"
            files[logical] = content_hash(data)
        return rows, files


def differences(mine: Dict[str, str], theirs: Dict[str, str]) -> List[str]:
    return sorted(k for k in set(mine) | set(theirs) if mine.get(k) != theirs.get(k))

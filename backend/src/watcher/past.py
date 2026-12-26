"""The past seasons' team years the watcher holds in memory (the details, "Writing",
"Prepared files"; "Starting, deploys and restarts").

They are read at the start (the rebuild), at each nightly pass, and again when the watcher
installs a past-season result, from the private bucket's copy,
``watcher/parquet/past/team_years.parquet`` (made by the adoption, `seed_copy`; a
past-season result's season merged into it by the watcher alone, `merge_season`), so the
nightly check and the running watcher always read the same copy. The index header
(``watcher/index_header.json``, the one home of ``hist_epoch`` and ``hist_epochs``) is read
with it. They
serve three needs: the EPA seed of each live season (its four earlier seasons, a live
earlier season taken from the watcher's own computation), the earlier years every team
page embeds, and the teams' career figures (``post_process``).

**Held compactly** (the details, "Prepared files"): each past team year is a
``PastTeamYear``, the columns those three needs read and nothing else, read straight from
the copy's columns, never made into the pipeline's ``TeamYear`` objects (every season's
as objects took about 2.7 GB). The values are the ones the pipeline's reader gives
(``db_duckdb``: a number or a text column is passed through as DuckDB returns it), so each
file rendered from them is byte for byte the file rendered from the objects
(``tests/test_watcher_publish.py``, "held past seasons render identical bytes").

A copy that is absent stops the start: every rating would regress to the rookie mean
(the tick's ``SeedMissing``). A copy that cannot be read, or lacks a column, raises where
it is read, which stops the rebuild or the nightly pass: there is no other reading.
"""

import os
import tempfile
from collections import defaultdict
from typing import Any, Dict, List, NamedTuple, Optional, Set

from src.db.models import Event
from src.db_duckdb import main as duck
from src.db_duckdb.schema import SPECS

KEY = "watcher/parquet/past/team_years.parquet"


class PastMissing(Exception):
    """The private bucket holds no copy of the past seasons' team years."""


class PastTeamYear(NamedTuple):
    """One past team year, the columns the watcher reads of it, named as ``TeamYear``
    names them: the team page's earlier years (``site.team._read_team``), the EPA seed
    (``norm_epa``, ``models.epa.init``) and the teams' career figures (``post_process``
    in ``src/data/wins.py``, ``src/data/epa/main.py``, ``src/data/teams.py``)."""

    year: int
    team: int
    norm_epa: Optional[float]
    unitless_epa: Optional[float]
    total_epa_rank: Optional[int]
    total_epa_percentile: Optional[float]
    country_epa_rank: Optional[int]
    country_epa_percentile: Optional[float]
    district_epa_rank: Optional[int]
    district_epa_percentile: Optional[float]
    state_epa_rank: Optional[int]
    state_epa_percentile: Optional[float]
    ca_half: Optional[str]
    ca_half_epa_rank: Optional[int]
    ca_half_epa_percentile: Optional[float]
    wins: int
    losses: int
    ties: int
    count: int
    district: Optional[str]


def parse(raw: bytes) -> List[PastTeamYear]:
    """Every team year of a team years Parquet file, in the file's order, as
    ``PastTeamYear``: its columns read by DuckDB as the pipeline's reader reads them."""
    columns = ", ".join(f'"{name}"' for name in PastTeamYear._fields)
    with tempfile.TemporaryDirectory(prefix="watcher-past-") as folder:
        path = os.path.join(folder, "team_years.parquet")
        with open(path, "wb") as f:
            f.write(raw)
        cursor = duck._connection().cursor()
        try:
            cursor.execute(f"SELECT {columns} FROM read_parquet('{path}')")
            return [PastTeamYear(*row) for row in cursor.fetchall()]
        finally:
            cursor.close()


def parse_events(raw: bytes) -> List[Event]:
    """Every event of an events Parquet file, in the file's order."""
    model_cls, orm = SPECS["events"]
    with tempfile.TemporaryDirectory(prefix="watcher-past-") as folder:
        path = os.path.join(folder, "events.parquet")
        with open(path, "wb") as f:
            f.write(raw)
        return duck._query(model_cls, orm, f"read_parquet('{path}')", [], [])  # type: ignore[return-value]


def merge_season(combined: bytes, year: int, season: bytes) -> bytes:
    """A combined table of every past season (``watcher/parquet/past/…``, `seed_copy.combined`)
    with ``year``'s rows replaced by ``season``'s table (a past-season result installed):
    seasons in order, columns unified by name as the copy makes them."""
    import io

    import pyarrow.compute as pc
    import pyarrow.parquet as pq

    from src.watcher import seed_copy

    old = pq.read_table(io.BytesIO(combined))
    new = pq.read_table(io.BytesIO(season))
    years = sorted(set(old.column("year").to_pylist()) | {year})
    parts = [new if y == year else old.filter(pc.equal(old["year"], y)) for y in years]
    return seed_copy.combined(parts)


def live_years(curr: int, past: "Past") -> List[int]:
    """The seasons the watcher and the nightly pass compute whole: the current season, and the
    trailing season while its window is open and after it until the past copy holds it (its
    window close's result installed). So a watcher started between a window close's date and
    the install of its result holds what a watcher already running holds, and the pass
    computes what both hold."""
    from src.data import trailing

    trailing_year = curr - 1
    if trailing.is_live_year(trailing_year) or trailing_year not in past.by_year:
        return [trailing_year, curr]
    return [curr]


class Past:
    """The past seasons' inputs (``seed_copy``): team years by season, then by team; every
    past event in season order; the teams with a past team event; the past record
    summaries and whether the All time pair is started; the home listing's last season."""

    def __init__(
        self,
        by_year: Dict[int, Dict[int, PastTeamYear]],
        events: Optional[List[Event]] = None,
        team_event_teams: Optional[Set[int]] = None,
        summaries: Optional[Dict[int, Dict[str, Any]]] = None,
        all_time_started: bool = False,
        prev_season: Optional[Dict[str, Any]] = None,
        index_header: Optional[Dict[str, Any]] = None,
    ) -> None:
        self.by_year = by_year
        # The pipeline's hist_epoch and hist_epochs, which past seasons' pages resolve by.
        self.index_header = index_header or {"hist_epoch": 1, "hist_epochs": {}}
        self.events = events or []
        self.team_event_teams = team_event_teams or set()
        self.summaries = summaries or {}
        self.all_time_started = all_time_started
        self.prev_season = prev_season or {"last_champions": None, "last_top": []}

    @classmethod
    def read(cls, store: Any) -> "Past":
        import json
        import zlib

        from src.watcher import seed_copy

        def required(key: str) -> bytes:
            got = store.read(key)
            if got is None:
                raise PastMissing(f"{key} is absent: run the past seasons' copy (python -m src.watcher.seed_copy)")
            return got.body

        by_year: Dict[int, Dict[int, PastTeamYear]] = defaultdict(dict)
        for ty in parse(required(KEY)):
            by_year[ty.year][ty.team] = ty
        summaries: Dict[int, Dict[str, Any]] = {}
        # The copy's own seasons: the past seasons are what the copy holds (made from an
        # index's past seasons, extended by each window close installed), never the clock's.
        for year in sorted(by_year):
            got = store.read(seed_copy.records_key(year))
            if got is not None:
                summaries[year] = json.loads(zlib.decompress(got.body))
        return cls(
            dict(by_year),
            events=parse_events(required(seed_copy.PAST_EVENTS_KEY)),
            team_event_teams=set(json.loads(required(seed_copy.TEAM_EVENT_TEAMS_KEY))),
            summaries=summaries,
            all_time_started=store.read(seed_copy.ALL_TIME_STARTED_KEY) is not None,
            prev_season=json.loads(required(seed_copy.PREV_SEASON_KEY)),
            index_header=json.loads(required(seed_copy.INDEX_HEADER_KEY)),
        )

    def seed(self, year: int, live: Dict[int, Dict[int, Any]]) -> Dict[int, Dict[int, Any]]:
        """The four seasons before ``year`` the ratings start from; a live season among
        them from ``live`` (the watcher's own computation of it, its ``TeamYear`` objects),
        a past one as held (``PastTeamYear``: the seed reads ``norm_epa``)."""
        out: Dict[int, Dict[int, Any]] = defaultdict(dict)
        for y in range(max(2002, year - 4), year):
            source = live.get(y, self.by_year.get(y, {}))
            for team, ty in source.items():
                out[y][team] = ty
        if year > 2002 and not out:
            raise PastMissing(f"no team years of the four seasons before {year}")
        return out

    def by_team(self, live_years: List[int]) -> Dict[int, List[PastTeamYear]]:
        """Every past season's team years by team, live seasons left out (the team pages
        add them from the watcher's own computation)."""
        out: Dict[int, List[PastTeamYear]] = defaultdict(list)
        for year in sorted(self.by_year):
            if year in live_years:
                continue
            for team, ty in self.by_year[year].items():
                out[team].append(ty)
        return out

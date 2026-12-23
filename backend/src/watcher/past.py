"""The past seasons' team years the watcher holds in memory (the details, "Writing",
"Prepared files"; "Starting, deploys and restarts").

They are read once at the start from the private bucket's copy,
``watcher/parquet/past/team_years.parquet`` (written by every past-season reprocess,
unit 3's `seed_copy`), and serve two needs: the EPA seed of each live season (its four
earlier seasons, a live earlier season taken from the watcher's own computation), and
the earlier years every team page embeds.

A copy that is absent stops the start: every rating would regress to the rookie mean
(the tick's ``SeedMissing``).
"""

import os
import tempfile
from collections import defaultdict
from typing import Any, Dict, List, Optional, Set

from src.db.models import Event, TeamYear
from src.db_duckdb import main as duck
from src.db_duckdb.schema import SPECS

KEY = "watcher/parquet/past/team_years.parquet"


class PastMissing(Exception):
    """The private bucket holds no copy of the past seasons' team years."""


def parse(raw: bytes) -> List[TeamYear]:
    """Every team year of a team years Parquet file, read as the server reads its
    tables."""
    model_cls, orm = SPECS["team_years"]
    with tempfile.TemporaryDirectory(prefix="watcher-past-") as folder:
        path = os.path.join(folder, "team_years.parquet")
        with open(path, "wb") as f:
            f.write(raw)
        return duck._query(model_cls, orm, f"read_parquet('{path}')", [], [])  # type: ignore[return-value]


def parse_events(raw: bytes) -> List[Event]:
    """Every event of an events Parquet file, in the file's order."""
    model_cls, orm = SPECS["events"]
    with tempfile.TemporaryDirectory(prefix="watcher-past-") as folder:
        path = os.path.join(folder, "events.parquet")
        with open(path, "wb") as f:
            f.write(raw)
        return duck._query(model_cls, orm, f"read_parquet('{path}')", [], [])  # type: ignore[return-value]


class Past:
    """The past seasons' inputs (``seed_copy``): team years by season, then by team; every
    past event in season order; the teams with a past team event; the past record
    summaries and whether the All time pair is started; the home listing's last season."""

    def __init__(
        self,
        by_year: Dict[int, Dict[int, TeamYear]],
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

        by_year: Dict[int, Dict[int, TeamYear]] = defaultdict(dict)
        for ty in parse(required(KEY)):
            by_year[ty.year][ty.team] = ty
        summaries: Dict[int, Dict[str, Any]] = {}
        for year in seed_copy.past_seasons():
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

    def seed(self, year: int, live: Dict[int, Dict[int, TeamYear]]) -> Dict[int, Dict[int, TeamYear]]:
        """The four seasons before ``year`` the ratings start from; a live season among
        them from ``live`` (the watcher's own computation of it)."""
        out: Dict[int, Dict[int, TeamYear]] = defaultdict(dict)
        for y in range(max(2002, year - 4), year):
            source = live.get(y, self.by_year.get(y, {}))
            for team, ty in source.items():
                out[y][team] = ty
        if year > 2002 and not out:
            raise PastMissing(f"no team years of the four seasons before {year}")
        return out

    def by_team(self, live_years: List[int]) -> Dict[int, List[TeamYear]]:
        """Every past season's team years by team, live seasons left out (the team pages
        add them from the watcher's own computation)."""
        out: Dict[int, List[TeamYear]] = defaultdict(list)
        for year in sorted(self.by_year):
            if year in live_years:
                continue
            for team, ty in self.by_year[year].items():
                out[team].append(ty)
        return out

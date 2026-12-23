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
from typing import Any, Dict, List

from src.db.models import TeamYear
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


class Past:
    """The past seasons' team years by season, then by team."""

    def __init__(self, by_year: Dict[int, Dict[int, TeamYear]]) -> None:
        self.by_year = by_year

    @classmethod
    def read(cls, store: Any) -> "Past":
        got = store.read(KEY)
        if got is None:
            raise PastMissing(f"{KEY} is absent: run a past season's reprocess to write it")
        by_year: Dict[int, Dict[int, TeamYear]] = defaultdict(dict)
        for ty in parse(got.body):
            by_year[ty.year][ty.team] = ty
        return cls(dict(by_year))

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

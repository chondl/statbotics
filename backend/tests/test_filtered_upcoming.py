"""The filtered Upcoming answer holds the same seasons' matches as the
Upcoming files (leftover 5.2): the trailing season's while its window is
open. Read through DuckDB over Parquet the pipeline writes, which is what a
test of the season rule alone cannot show (each season's own tables,
stacked)."""

import os
import time
from pathlib import Path

import pytest

import src.constants as constants
from records_data import event, match
from src.db.models.event import EventORM
from src.db.models.match import MatchORM
from src.db_duckdb import main as duck
from src.google.parquet import serialize_table
from src.site.noteworthy import upcoming_seasons
from src.types.enums import MatchStatus

CURR = 2027
TRAILING = 2026


def _write(base, year, events, matches):
    d = os.path.join(base, duck.PARQUET_PREFIX, str(year))
    os.makedirs(d, exist_ok=True)
    Path(d, "events.parquet").write_bytes(serialize_table(events, EventORM))
    Path(d, "matches.parquet").write_bytes(serialize_table(matches, MatchORM))


@pytest.fixture
def tables(tmp_path, monkeypatch):
    monkeypatch.setattr(constants, "CURR_YEAR", CURR)
    soon = int(time.time()) + 3600
    for year, state in ((CURR, "CA"), (TRAILING, "OR")):
        e = event(f"{year}ev", year, state=state)
        ms = [
            match(f"m{year}-{i}", e.key, year, [1, 2, 3], [4, 5, 6], None, None, soon + i,
                  status=MatchStatus.UPCOMING, predicted_time=soon + i, elim=i == 1)
            for i in range(2)
        ]
        _write(str(tmp_path), year, [e], ms)
    monkeypatch.setattr(duck, "_sync", lambda: str(tmp_path))
    monkeypatch.setattr(duck, "_con", None)


def years(rows):
    return sorted({m.year for m, _ in rows})


def test_with_the_trailing_window_open_a_filter_keeps_the_trailing_season_s_matches(
    tables, trailing_open
):
    assert upcoming_seasons() == [CURR, TRAILING]
    rows = duck.get_upcoming_matches("USA", None, None, False, -1, 100, "time")
    assert years(rows) == [TRAILING, CURR]
    assert all(not m.elim for m, _ in rows)
    only_or = duck.get_upcoming_matches(None, "OR", None, None, -1, 100, "max_epa")
    assert years(only_or) == [TRAILING] and {n for _, n in only_or} == {f"Event {TRAILING}ev"}


def test_once_the_window_has_closed_only_the_current_season_is_read(tables):
    assert upcoming_seasons() == [CURR]
    assert years(duck.get_upcoming_matches("USA", None, None, None, -1, 100, "time")) == [CURR]

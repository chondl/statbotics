"""Every list the server answers comes in the row store's order, whatever DuckDB's plan.

The API Worker answers a list from the row store in the order of its rows' ``ord``
(``rows._row``: the season, then the key) and, with a ``metric``, by the metric's value with
ties in ``ord`` order (``api-worker/src/queries.ts``); the filtered Upcoming answer by its
metric, then the season's place in ``upcoming_seasons()``, then ``ord``
(``api-worker/src/site/index.ts``). The server's reads (``src/db_duckdb/main.py``) must give
exactly that order, for every filter and page, with one season or several.

DuckDB keeps a scan's rows in the files' order (the tables of each season, the seasons in
the glob's order), but a read through a join (``district=norcal`` or ``socal`` on team
events, any ``district`` on matches: ``"event" IN (SELECT …)``) and the ties of a sort come
in an order that changes from run to run once DuckDB runs on more than one thread: on the
API fixture, the NorCal team events came 2027 first in 77 of 200 runs at four threads, 2026
first in the rest. So these reads are made on several threads, many times each.
"""

from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import duckdb
import pytest

from src.db_duckdb import main as duck
from src.db_duckdb.schema import SPECS, columns
from src.row_store import rows

FIXTURE = Path(__file__).resolve().parent / "data" / "api_fixture"
THREADS = 4
RUNS = 25


@pytest.fixture
def fixture_tables(monkeypatch):
    monkeypatch.setattr(duck, "_sync", lambda: str(FIXTURE))
    con = duckdb.connect(config={"threads": THREADS})
    monkeypatch.setattr(duck, "_con", con)
    yield
    con.close()


def ord_of(table: str, model: Any) -> str:
    """The row store's ``ord`` of a model's row (``rows._row``)."""
    year = None if table == "teams" else model.year
    return rows._row(table, columns(SPECS[table][1]), model, year).ord


def metric_value(table: str, model: Any, metric: str) -> Any:
    return getattr(model, metric)


def expected(table: str, got: List[Any], metric: Optional[str], ascending: Optional[bool]) -> List[str]:
    keyed = sorted(got, key=lambda m: ord_of(table, m))
    if metric is not None:
        # A stable sort by the metric over rows in ord order: ties keep ord order.
        keyed = sorted(keyed, key=lambda m: metric_value(table, m, metric), reverse=not ascending)
    return [m.pk() for m in keyed]


# (table, reader, keyword arguments): every list route's reader, with the filters whose
# rows span seasons in the fixture (2002, 2019, 2026, 2027; NorCal 2026 and 2027, Ontario's
# district 2019 and 2026).
CASES: List[tuple] = [
    ("year", duck.get_years, {}),
    ("year", duck.get_years, {"metric": "score_mean"}),
    ("teams", duck.get_teams, {}),
    ("teams", duck.get_teams, {"metric": "rookie_year"}),
    ("teams", duck.get_teams, {"district": "norcal"}),
    ("team_years", duck.get_team_years, {}),
    ("team_years", duck.get_team_years, {"district": "norcal"}),
    ("team_years", duck.get_team_years, {"country": "USA", "metric": "rookie_year", "ascending": True}),
    ("team_years", duck.get_team_years, {"team": 254}),
    ("events", duck.get_events, {}),
    ("events", duck.get_events, {"district": "norcal"}),
    ("events", duck.get_events, {"metric": "week"}),
    ("team_events", duck.get_team_events, {}),
    ("team_events", duck.get_team_events, {"district": "norcal"}),
    ("team_events", duck.get_team_events, {"district": "socal"}),
    ("team_events", duck.get_team_events, {"district": "ca"}),
    ("team_events", duck.get_team_events, {"district": "ont"}),
    ("team_events", duck.get_team_events, {"district": "norcal", "metric": "week"}),
    ("team_events", duck.get_team_events, {"team": 254}),
    ("matches", duck.get_matches, {}),
    ("matches", duck.get_matches, {"district": "ont"}),
    ("matches", duck.get_matches, {"district": "norcal"}),
    ("matches", duck.get_matches, {"district": "ont", "metric": "week"}),
    ("matches", duck.get_matches, {"elim": True, "metric": "week", "ascending": True}),
]


@pytest.mark.parametrize("table,reader,kwargs", CASES, ids=[f"{c[0]}-{c[2]}" for c in CASES])
def test_a_list_comes_in_the_row_stores_order_on_every_run(fixture_tables, table, reader, kwargs):
    whole = reader(**kwargs)
    assert len(whole) > 0, "the case reads no row of the fixture"
    want = expected(table, whole, kwargs.get("metric"), kwargs.get("ascending"))
    seasons = {getattr(m, "year", None) for m in whole}
    for _ in range(RUNS):
        assert [m.pk() for m in reader(**kwargs)] == want
    # Every page of the list is the same slice of it.
    for offset in range(0, len(want), 7):
        assert [m.pk() for m in reader(**kwargs, limit=7, offset=offset)] == want[offset: offset + 7]
    if table not in ("teams",) and "team" not in kwargs:
        # The two halves the fixture holds one season of keep their case for the join's
        # order within a season.
        one_season = {("team_events", "socal"), ("matches", "norcal")}
        assert len(seasons) >= 2 or (table, kwargs.get("district")) in one_season, (
            f"the case holds one season ({seasons}): it shows no season order")


def test_the_fixture_holds_two_seasons_of_every_join_read(fixture_tables):
    """The reads through a join span two seasons in the fixture, so a season order that
    differs between the server and the row store shows."""
    assert {m.year for m in duck.get_team_events(district="norcal")} == {2026, 2027}
    assert {m.year for m in duck.get_matches(district="ont")} == {2019, 2026}


# --- the filtered Upcoming answer --------------------------------------------------------

UPCOMING_AT = 1_800_000_000  # a clock inside every match's predicted time window below


@pytest.fixture
def upcoming_tables(tmp_path, monkeypatch):
    """Two seasons of upcoming matches: the fixture's 2026 matches and events made
    upcoming, and a copy of them as 2027, with predicted times of only five values so
    the sorts have ties within a season and across seasons."""
    from src import clock
    from src.site import noteworthy

    src_dir = FIXTURE / "parquet" / "2026"
    con = duckdb.connect()
    for year in (2026, 2027):
        out = tmp_path / "parquet" / str(year)
        out.mkdir(parents=True)
        rename = f"'{year}' || substr(key, 5)"
        con.execute(
            f"COPY (SELECT * REPLACE ({rename} AS key, {year} AS year) "
            f"FROM read_parquet('{src_dir}/events.parquet')) TO '{out}/events.parquet' (FORMAT parquet)"
        )
        con.execute(
            f"COPY (SELECT * REPLACE ({rename} AS key, {year} AS year, "
            f"'{year}' || substr(event, 5) AS event, 'Upcoming' AS status, "
            f"{UPCOMING_AT} + 600 + 60 * (hash(key) % 5) AS predicted_time, "
            f"{UPCOMING_AT} + 600 + 60 * (hash(key) % 5) AS time) "
            f"FROM read_parquet('{src_dir}/matches.parquet')) TO '{out}/matches.parquet' (FORMAT parquet)"
        )
    con.close()
    monkeypatch.setattr(duck, "_sync", lambda: str(tmp_path))
    threaded = duckdb.connect(config={"threads": THREADS})
    monkeypatch.setattr(duck, "_con", threaded)
    monkeypatch.setattr(clock, "_wall_s", lambda: float(UPCOMING_AT))
    monkeypatch.setattr(noteworthy, "upcoming_seasons", lambda: [2027, 2026])
    yield
    threaded.close()


def _upcoming_metric(metric: str) -> Callable[[Any], Any]:
    def max_epa(m):
        r, b = m.epa_red_score_pred, m.epa_blue_score_pred
        vals = [v for v in (r, b) if v is not None]
        return -max(vals) if vals else float("inf")

    return {
        "max_epa": max_epa,
        "sum_epa": lambda m: -(m.epa_red_score_pred + m.epa_blue_score_pred),
        "diff_epa": lambda m: abs(m.epa_red_score_pred - m.epa_blue_score_pred),
        "time": lambda m: m.time,
        "predicted_time": lambda m: 0,
    }[metric]


@pytest.mark.parametrize("metric", ["predicted_time", "time", "max_epa", "sum_epa", "diff_epa"])
def test_the_filtered_upcoming_answer_comes_in_the_api_workers_order(upcoming_tables, metric):
    from src.site import noteworthy

    seasons = noteworthy.upcoming_seasons()
    whole = [m for m, _ in duck.get_upcoming_matches(None, None, None, None, -1, 100_000, metric)]
    assert {m.year for m in whole} == {2026, 2027}
    value = _upcoming_metric(metric)
    want = [
        m.key
        for m in sorted(whole, key=lambda m: (value(m), seasons.index(m.year), ord_of("matches", m)))
    ]
    for _ in range(RUNS):
        got = [m.key for m, _ in duck.get_upcoming_matches(None, None, None, None, -1, 100_000, metric)]
        assert got == want
    top = [m.key for m, _ in duck.get_upcoming_matches(None, None, None, None, -1, 20, metric)]
    assert top == want[:20]


def test_every_list_route_has_a_case():
    """Each list reader of the public API is a case here."""
    readers: Dict[str, Callable] = {
        "get_years": duck.get_years,
        "get_teams": duck.get_teams,
        "get_team_years": duck.get_team_years,
        "get_events": duck.get_events,
        "get_team_events": duck.get_team_events,
        "get_matches": duck.get_matches,
    }
    covered = {c[1] for c in CASES}
    assert all(r in covered for r in readers.values())

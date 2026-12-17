"""The page exceptions' columns of the matches rows (interfaces, sections 3 and 7.5).

The pipeline gives each match its place on each match board (``nb_<board>``, then
``order_key``) and its MatchRow on each board (``board_rows``); the API Worker only
filters by scope and sorts. These tests hold that sorting by those columns gives the
boards' one definition, ``src.site.records.match_boards``, over a season of recorded
events run through the pipeline.
"""

import importlib.util
import json
from itertools import product
from pathlib import Path
from typing import Any, Dict, List

import pytest

from src.data.match_order import placement
from src.db.models import Match
from src.db.models.match import MatchORM
from src.db_duckdb.schema import columns
from src.row_store.boards import fastapi_json, season_board_columns, stored_model
from src.row_store.schema import BOARDS
from src.site.records import (
    CA_HALVES,
    NEW_BOARDS,
    OFFSEASON_WEEK,
    PART_BOARDS,
    SCORE_BOARDS,
    TOP,
    Scope,
    event_in_scope,
    has_breakdown,
    match_boards,
    match_record_row,
)
from src.types.enums import MatchStatus

_SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "make_board_vectors.py"
_spec = importlib.util.spec_from_file_location("make_board_vectors", _SCRIPT)
assert _spec is not None and _spec.loader is not None
vectors_script = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(vectors_script)

YEAR = vectors_script.YEAR


@pytest.fixture(scope="module")
def season() -> Any:
    return vectors_script.recorded_season()


@pytest.fixture(scope="module")
def board_columns(season) -> Dict[str, Dict[str, Any]]:
    return season_board_columns(YEAR, season)


def _scopes(season) -> List[Scope]:
    events = season[2].values()
    districts = sorted({e.district for e in events if e.district}) + ["regionals", *CA_HALVES]
    states = sorted({e.state for e in events if e.state})
    countries = sorted({e.country for e in events if e.country})
    weeks = [None, 0, *sorted({e.week for e in events}), OFFSEASON_WEEK]
    elims = [None, True, False]
    out = [Scope(week=w, elim=x) for w, x in product(weeks, elims)]
    out += [Scope(district=d, elim=x) for d, x in product(districts, elims)]
    out += [Scope(state=s, week=w) for s, w in product(states, [None, OFFSEASON_WEEK])]
    out += [Scope(country=c, elim=x) for c, x in product(countries, elims)]
    return list(dict.fromkeys(out))


def _worker_boards(season, cols, scope: Scope) -> Dict[str, List[str]]:
    """What the API Worker does: the scope's matches (by their event) with a value on
    the board, the comp level filter on every board but Closest playoff finishes,
    ordered by the board's column then ``order_key``, 30 of them."""
    events = season[2]
    boards = list(SCORE_BOARDS) + (list(PART_BOARDS) if YEAR >= 2016 else []) + list(NEW_BOARDS)
    out = {}
    for board in boards:
        pool = [
            m
            for m in season[4].values()
            if m.event in events
            and event_in_scope(events[m.event], scope)
            and cols[m.key][f"nb_{board}"] is not None
            and (board == "closest_playoff" or scope.elim is None or m.elim == scope.elim)
        ]
        pool.sort(key=lambda m: (cols[m.key][f"nb_{board}"], cols[m.key]["order_key"]))
        out[board] = [m.key for m in pool[:TOP]]
    return out


def test_ordering_by_each_board_s_column_then_order_key_gives_match_boards_lists(
    season, board_columns
):
    """For every scope of the noteworthy route's parameters over the season, ordering
    the scope's matches by each board's nb_ column then order_key gives match_boards'
    lists."""
    scopes = _scopes(season)
    assert len(scopes) > 40
    nonempty = 0
    for scope in scopes:
        want = match_boards(list(season[4].values()), season[2], YEAR, scope)
        got = _worker_boards(season, board_columns, scope)
        assert got == {b: [m.key for m in ms] for b, ms in want.items()}, scope
        nonempty += any(got.values())
    assert nonempty > 20


def test_board_rows_holds_match_record_row_for_each_offered_board(season, board_columns):
    cols = columns(MatchORM)
    offered = BOARDS if has_breakdown(YEAR) else SCORE_BOARDS + NEW_BOARDS
    completed = [m for m in season[4].values() if m.status == MatchStatus.COMPLETED]
    assert completed
    for m in completed:
        c = board_columns[m.key]
        stored = stored_model(Match, cols, m)
        event = season[2][m.event]
        want = {
            b: match_record_row(b, stored, event, YEAR)
            for b in offered
            if c[f"nb_{b}"] is not None
        }
        assert c["board_rows"] == fastapi_json(want), m.key


def test_a_match_not_completed_has_every_nb_column_null(season, board_columns):
    upcoming = [m for m in season[4].values() if m.status != MatchStatus.COMPLETED]
    assert upcoming
    for m in upcoming:
        c = board_columns[m.key]
        assert c == {"order_key": None, **{f"nb_{b}": None for b in BOARDS}, "board_rows": None}


def test_every_match_of_the_season_has_its_columns(season, board_columns):
    assert set(board_columns) == set(season[4])
    for c in board_columns.values():
        assert list(c) == ["order_key", *[f"nb_{b}" for b in BOARDS], "board_rows"]


def test_order_key_orders_as_the_season_s_order(season, board_columns):
    played = [m for m in season[4].values() if m.status == MatchStatus.COMPLETED]
    order, _ = placement(YEAR, season[2], played)
    by_order = sorted(played, key=lambda m: order[m.key])
    by_key = sorted(played, key=lambda m: board_columns[m.key]["order_key"])
    assert [m.key for m in by_key] == [m.key for m in by_order]


def test_adding_a_later_completed_match_changes_no_earlier_match_s_order_key(season, board_columns):
    played = [m for m in season[4].values() if m.status == MatchStatus.COMPLETED]
    order, _ = placement(YEAR, season[2], played)
    for event in sorted({m.event for m in played}):
        last = max((m for m in played if m.event == event), key=lambda m: order[m.key])
        before = (season[0], season[1], season[2], season[3],
                  {k: m for k, m in season[4].items() if k != last.key}, season[5])
        earlier = season_board_columns(YEAR, before)
        for key, c in earlier.items():
            assert c["order_key"] == board_columns[key]["order_key"], (event, key)


def test_board_rows_is_the_server_s_serialisation(board_columns):
    text = next(c["board_rows"] for c in board_columns.values() if c["board_rows"])
    assert text == json.dumps(json.loads(text), ensure_ascii=False, separators=(",", ":"))

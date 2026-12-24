"""The page exceptions' columns of the matches rows (interfaces, sections 3 and 7.5).

The boards' rules keep their one definition in ``src/site/records.py``; this module
only records each match's place on each board, so that the API Worker, which holds no
rule, answers the filtered match boards by filtering the scope's matches and sorting:

- ``order_key``: a text whose ascending order is the season's order
  (``src.data.match_order.placement``) over the season's completed matches, the
  boards' tie-break: ``{anchor:012d}\\t{event}\\t{index:05d}``, the order's own key
  written so that text order is tuple order.
- ``nb_<board>``: the board's sort value, ascending, then ``order_key``, is the
  board's order; ``NULL`` where the match is not on the board (every board of a match
  not completed, the part boards before 2016, the result boards for a match
  ``records`` leaves out). A score board's missing value sorts last, as
  ``match_boards`` puts it (``MISSING_LAST``). Closest playoff finishes orders by the
  margin, then the higher combined score, as one number (``TOTAL_SPAN``).
- ``board_rows``: JSON text, the board name to the match's MatchRow
  (``match_record_row``) for each board the season's record files offer
  (``record_boards``' rule) that the match is on.

The Worker filters the comp level on every board but Closest playoff finishes, which
holds playoff matches whatever the scope's comp level, as ``match_boards`` does.
"""

from typing import Any, Dict, List, Optional, Type

from src.data.match_order import placement
from src.data.utils import objs_type
from src.db.models import Event, Match
from src.db.models.main import Model
from src.db.models.match import MatchORM
from src.db_duckdb.schema import Column, columns, from_row, to_row
from src.row_store.answer import dumps
from src.row_store.schema import BOARDS
from src.site.records import (
    NEW_BOARDS,
    PART_BOARDS,
    SCORE_BOARDS,
    _clean_result,
    _margin,
    _winner_chance,
    board_value,
    has_breakdown,
    match_record_row,
)
from src.types.enums import MatchStatus

# Above every score board's sort value (a score, negated): a match whose value is
# missing is on the board, after every match with one.
MISSING_LAST = 1e12
# Closest playoff finishes: margin * TOTAL_SPAN - combined score; a combined score is
# far below it, so the margin decides first and the higher combined score next.
TOTAL_SPAN = 1e6

_ARROW_KIND = {"int": int, "float": float, "bool": bool}


def fastapi_json(content: Any) -> str:
    """``content`` as the server's FastAPI ``JSONResponse`` serialises a route's
    answer (the encoder FastAPI runs on a route's return value, then compact
    separators, ``ensure_ascii=False``, ``allow_nan=False``), written by the row store's
    encoder (``answer.dumps``): the boards' rows hold plain values and enums, which
    FastAPI's encoder and orjson write alike (``tests/test_row_store_encoding.py``)."""
    return dumps(content)


def stored_model(model: Type[Model], cols: List[Column], obj: Model) -> Model:
    """The model as the server reads it back from the season's Parquet table: each
    number in its column's type (``src.google.parquet.ARROW_TYPES``), then
    ``from_row``."""
    row: Dict[str, Any] = {}
    for (name, kind, _), value in zip(cols, to_row(obj, cols)):
        cast = _ARROW_KIND.get(kind)
        row[name] = value if value is None or cast is None else cast(value)
    return from_row(model, cols, row)


def offered_boards(year: int) -> tuple:
    """The boards the season's record files offer (``records.record_boards``)."""
    return BOARDS if has_breakdown(year) else SCORE_BOARDS + NEW_BOARDS


def breakdown_seasons(curr_year: int) -> List[int]:
    """The seasons whose record files offer the part boards, for the row store's
    ``meta``."""
    return [y for y in range(2016, curr_year + 1) if has_breakdown(y)]


def _sort_values(m: Match, year: int) -> Dict[str, Optional[float]]:
    out: Dict[str, Optional[float]] = {}
    for board in SCORE_BOARDS + PART_BOARDS:
        if board in PART_BOARDS and year < 2016:
            out[board] = None
            continue
        value = board_value(board, m, year)[0]
        out[board] = MISSING_LAST if value is None else -value
    clean = _clean_result(m)
    out["upsets"] = _winner_chance(m) if clean and m.epa_win_prob is not None else None
    out["blowouts"] = -_margin(m) if clean else None
    if m.elim and clean:
        total = m.red_score + m.blue_score
        if not abs(total) < TOTAL_SPAN:
            raise ValueError(f"{m.key}: combined score {total} outside the board's span")
        out["closest_playoff"] = _margin(m) * TOTAL_SPAN - total
    else:
        out["closest_playoff"] = None
    return {board: out[board] for board in BOARDS}


def _order_key(key: Any) -> str:
    anchor, event, index = key
    return f"{anchor:012d}\t{event}\t{index:05d}"


def season_order(year: int, objs: objs_type) -> Dict[str, Any]:
    """The season's order over its completed matches (``placement``), by match key:
    the boards' tie-break, computed over the whole season."""
    played = [m for m in objs[4].values() if m.status == MatchStatus.COMPLETED]
    order, _ = placement(year, objs[2], played)
    return order


def board_inputs(m: Match, events: Dict[str, Event], order: Dict[str, Any]) -> tuple:
    """Everything a match's board columns are made from besides the match itself and
    the season: for a completed match its event's name and week and its place in the
    season's order; nothing for another (its columns are all NULL)."""
    if m.status != MatchStatus.COMPLETED:
        return ()
    event = events[m.event]
    return (event.name, event.week, order[m.key])


def season_board_columns(year: int, objs: objs_type) -> Dict[str, Dict[str, Any]]:
    """Match key -> {"order_key": …, "nb_<board>": …, "board_rows": JSON text}, for every
    match of the season (NULLs for a match not completed)."""
    return board_columns(year, objs[2], list(objs[4].values()), season_order(year, objs))


def board_columns(
    year: int, events: Dict[str, Event], matches: List[Match], order: Dict[str, Any]
) -> Dict[str, Dict[str, Any]]:
    """``season_board_columns`` for these matches alone, given the season's order: a
    match's columns depend only on the match, ``board_inputs`` and the season."""
    cols = columns(MatchORM)
    offered = offered_boards(year)
    out: Dict[str, Dict[str, Any]] = {}
    for m in matches:
        if m.status != MatchStatus.COMPLETED:
            out[m.key] = {
                "order_key": None,
                **{f"nb_{board}": None for board in BOARDS},
                "board_rows": None,
            }
            continue
        stored = stored_model(Match, cols, m)
        values = _sort_values(stored, year)
        event = events[m.event]
        rows = {
            board: match_record_row(board, stored, event, year)
            for board in offered
            if values[board] is not None
        }
        out[m.key] = {
            "order_key": _order_key(order[m.key]),
            **{f"nb_{board}": values[board] for board in BOARDS},
            "board_rows": fastapi_json(rows),
        }
    return out

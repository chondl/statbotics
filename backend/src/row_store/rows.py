"""The rows a publish sends (interfaces, sections 3 and 6.1).

A row holds its key (the model's ``pk()``), its order key, every stored column in its
stored form, its row hash and its stored answer (``answer.answer_json``). A row is
built from the model as the Parquet file holds it: every value is first given its
column's type, as the Parquet writer gives it (``ARROW_TYPES``), so the rows built from
a run's objects equal the rows built from the tables the run wrote.

Stored forms: ``int`` and ``float`` as numbers, ``bool`` as 0 or 1, ``enum`` as its
value, ``json`` as ``json.dumps`` text, ``str`` as text. The ``year`` table stores
``year`` and one column ``cols``, a JSON object of every other column by name.
A float that is not a number cannot be sent as JSON: it raises ``ValueError``.
"""

import hashlib
import json
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

from src.data.utils import objs_type
from src.db.models import Team
from src.db.models.main import Model
from src.db_duckdb import main as duck
from src.db_duckdb.schema import SPECS, Column, columns, from_row, to_row
from src.row_store import boards
from src.row_store.answer import answer_json


@dataclass(frozen=True)
class Row:
    k: str
    ord: str
    cols: Dict[str, Any]
    h: str
    body: str


# table name -> k -> Row
Tables = Dict[str, Dict[str, Row]]

# The season's tables, in the order a publish sends them (interfaces, section 5);
# ``teams`` follows them.
SEASONAL: Tuple[str, ...] = ("year", "events", "team_years", "team_events", "matches")
# objs_type's place of each seasonal table but ``year`` (objs[0]).
OBJS_INDEX = {"team_years": 1, "events": 2, "team_events": 3, "matches": 4}


def _typed(kind: str, value: Any) -> Any:
    """A value as its Parquet column holds it."""
    if value is None:
        return None
    if kind == "bool":
        return bool(value)
    if kind == "int":
        return int(value)
    if kind == "float":
        return float(value)
    return value


def _stored(kind: str, value: Any) -> Any:
    if kind == "bool" and value is not None:
        return 1 if value else 0
    return value


def _dumps(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def row_hash(ord: str, cols: Dict[str, Any], body: str) -> str:
    """The first 16 hex of SHA-256 over ``ord``, the columns as sorted compact JSON and
    the body, joined by U+001F (interfaces, section 3)."""
    text = ord + "\x1f" + _dumps(cols) + "\x1f" + body
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def _row(table: str, cols: List[Column], obj: Model, year: Optional[int]) -> Row:
    model_cls = SPECS[table][0]
    values = {name: _typed(kind, v) for (name, kind, _), v in zip(cols, to_row(obj, cols))}
    model = from_row(model_cls, cols, values)
    stored = {name: _stored(kind, values[name]) for name, kind, _ in cols}
    if table == "year":
        rest = {name: v for name, v in stored.items() if name != "year"}
        stored = {"year": stored["year"], "cols": json.dumps(rest, allow_nan=False)}
    pk = model.pk()
    order = pk if year is None else f"{year:04d}\t{pk}"
    body = answer_json(model)
    return Row(k=pk, ord=order, cols=stored, h=row_hash(order, stored, body), body=body)


def _table_rows(table: str, objects: List[Model], year: Optional[int]) -> Dict[str, Row]:
    cols = columns(SPECS[table][1])
    out: Dict[str, Row] = {}
    for obj in objects:
        row = _row(table, cols, obj, year)
        out[row.k] = row
    return out


def _season_objects(objs: objs_type, table: str) -> List[Model]:
    if table == "year":
        return [objs[0]]
    return list(objs[OBJS_INDEX[table]].values())


def teams_rows(teams: List[Team]) -> Dict[str, Row]:
    """The ``teams`` table's rows: the newest season's teams."""
    return _table_rows("teams", list(teams), None)


def build_rows(year: int, objs: objs_type, teams: Optional[List[Team]]) -> Tables:
    """The season's five seasonal tables from the run's objects, base columns only;
    ``teams`` only when teams is given (the newest season's)."""
    tables: Tables = {table: _table_rows(table, _season_objects(objs, table), year) for table in SEASONAL}
    if teams is not None:
        tables["teams"] = teams_rows(teams)
    return tables


# --- the pipeline tables ---------------------------------------------------------


def models_from_tables(year: int, table: str) -> List[Model]:
    """Every row of one season's table, read as the server reads it (``db_duckdb``: a
    season the index has tables for, without this one, is ``TableMissing``)."""
    model_cls, orm = SPECS[table]
    return duck._query(model_cls, orm, duck._source(duck._sync(), table, year), [], [])


def newest_season() -> int:
    """The season whose teams file the server reads (``db_duckdb._teams_source``)."""
    years = duck._years(duck._sync())
    if not years:
        raise duck.TableMissing("the table index names no season")
    return max(years)


def objs_from_tables(year: int) -> objs_type:
    """The season's objects as the pipeline tables hold them."""
    years = models_from_tables(year, "year")
    if len(years) != 1:
        raise duck.TableMissing(f"season {year} has {len(years)} rows in its year table")
    by_pk = {t: {m.pk(): m for m in models_from_tables(year, t)} for t in OBJS_INDEX}
    return (
        years[0],  # type: ignore[return-value]
        by_pk["team_years"],
        by_pk["events"],
        by_pk["team_events"],
        by_pk["matches"],
        {},
    )


def teams_from_tables() -> List[Team]:
    return models_from_tables(newest_season(), "teams")  # type: ignore[return-value]


def rows_from_tables(year: int) -> Tables:
    """The same as ``build_rows``, from the pipeline tables (Parquet); ``teams`` when
    the season is the newest."""
    teams = teams_from_tables() if year == newest_season() else None
    return build_rows(year, objs_from_tables(year), teams)


def with_boards(year: int, objs: objs_type, tables: Tables) -> Tables:
    """The matches rows given the page exceptions' extra columns
    (``boards.season_board_columns``), their hashes made again. Every match of the
    season has its extra columns; one left out is a ``KeyError``."""
    extra = boards.season_board_columns(year, objs)
    matches: Dict[str, Row] = {}
    for k, row in tables["matches"].items():
        cols = {**row.cols, **extra[k]}
        matches[k] = Row(k=k, ord=row.ord, cols=cols, h=row_hash(row.ord, cols, row.body), body=row.body)
    return {**tables, "matches": matches}

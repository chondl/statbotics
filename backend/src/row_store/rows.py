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

import enum
import hashlib
import io
import json
import math
import pickle
import sys
from dataclasses import dataclass
from functools import lru_cache
from importlib import metadata
from operator import attrgetter
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import attr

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
    return {**tables, "matches": _boarded(tables["matches"], boards.season_board_columns(year, objs))}


def _boarded(matches: Dict[str, Row], extra: Dict[str, Dict[str, Any]]) -> Dict[str, Row]:
    out: Dict[str, Row] = {}
    for k, row in matches.items():
        cols = {**row.cols, **extra[k]}
        out[k] = Row(k=k, ord=row.ord, cols=cols, h=row_hash(row.ord, cols, row.body), body=row.body)
    return out


# --- the rows that changed --------------------------------------------------------
#
# A row is a function of its object's fields, the season, and the code that builds it;
# a matches row also of ``boards.board_inputs``. So the last-sent record keeps, beside
# each row's hash, the digest of those inputs as the row was built (``input_digests``),
# with ``inputs_version``, and a publish builds only the rows whose digest or version
# differs from the record's: a row whose inputs and code are the record's has the
# record's hash. The digest is over the field values pickled without pickle's memo
# (``_canonical``), so it depends on the values alone, not on which objects share them,
# and equal digests mean equal values (pickle is read back to the values it was made
# from); values equal but pickled otherwise (an int where a float was) only build a
# row again.


@lru_cache(maxsize=1)
def _code_digest() -> str:
    """Every module of ``src`` and the schema, the Python and the packages that make a
    row's bytes: a release that changes any of them builds every row again."""
    root = Path(__file__).resolve().parents[1]
    h = hashlib.sha256()
    for path in sorted(root.rglob("*.py")) + [root / "row_store" / "schema.json"]:
        h.update(str(path.relative_to(root)).encode("utf-8") + b"\0" + path.read_bytes() + b"\0")
    h.update(sys.version.encode("utf-8"))
    for dist in ("fastapi", "starlette", "pydantic", "pydantic_core", "numpy"):
        h.update(f"\0{dist}={metadata.version(dist)}".encode("utf-8"))
    return h.hexdigest()


def inputs_version() -> str:
    """The version an input digest is kept with: the code (read once a process) and
    the current season, which ``TeamYear.to_dict`` reads; 12 hex."""
    from src import constants

    return hashlib.sha256(f"{_code_digest()}:{constants.CURR_YEAR}".encode("utf-8")).hexdigest()[:12]


@lru_cache(maxsize=None)
def _fields(cls: type) -> Callable[[Any], Any]:
    names = tuple(a.name for a in attr.fields(cls))
    return attrgetter(*names)


def _canonical(parts: Any) -> bytes:
    """The values pickled with no memo: an object met twice is written twice, so the
    bytes do not depend on which objects share a value."""
    out = io.BytesIO()
    pickler = pickle.Pickler(out, protocol=5)
    pickler.fast = True
    pickler.dump(parts)
    return out.getvalue()


def _one_typing(value: Any) -> Any:
    """A value in one typing whichever path read it: a run holds an int where the
    pipeline tables (Parquet, read back through ``db_duckdb``) hold the column's float
    (``0`` against ``0.0``), so a float of a whole value is its int; a mapping's items in
    key order; a list or tuple as a tuple; an enum member (``MatchStatus.COMPLETED``, which a
    JSON column reads back as ``"Completed"``) as its value. Equal values digest the same,
    so a row a tick builds from the tables has the digest the cycle that wrote them gave
    it."""
    if isinstance(value, enum.Enum):
        return _one_typing(value.value)
    if isinstance(value, bool) or value is None or isinstance(value, (int, str, bytes)):
        return value
    if isinstance(value, float):
        return int(value) if math.isfinite(value) and value.is_integer() else value
    if isinstance(value, dict):
        return tuple((k, _one_typing(v)) for k, v in sorted(value.items(), key=lambda kv: str(kv[0])))
    if isinstance(value, (list, tuple)):
        return tuple(_one_typing(v) for v in value)
    return value


def _digest(*parts: Any) -> str:
    return hashlib.blake2b(_canonical(_one_typing(parts)), digest_size=8).hexdigest()


def season_index(objs: objs_type, table: str) -> Dict[str, Model]:
    """One seasonal table's objects by row key."""
    return {o.pk(): o for o in _season_objects(objs, table)}


def input_digests(
    year: int, table: str, index: Dict[str, Model], objs: objs_type, order: Optional[Dict[str, Any]]
) -> Dict[str, str]:
    """Row key -> the digest of what the row is built from. ``order``: the season's
    order (``boards.season_order``), for the matches table only."""
    if table == "matches":
        if order is None:
            raise ValueError("the matches table's digests need the season's order")
        events = objs[2]
        return {
            k: _digest(year, _fields(type(m))(m), boards.board_inputs(m, events, order))  # type: ignore[arg-type]
            for k, m in index.items()
        }
    season = None if table == "teams" else year
    return {k: _digest(season, _fields(type(o))(o)) for k, o in index.items()}


def build_some(
    year: int, table: str, objects: List[Model], objs: objs_type, order: Optional[Dict[str, Any]]
) -> Dict[str, Row]:
    """These objects' rows, as ``build_rows`` and ``with_boards`` build them for the
    whole season; ``teams`` rows when ``table`` is ``teams``. Each row's key is its
    object's key."""
    rows = _table_rows(table, objects, None if table == "teams" else year)
    if table == "matches":
        if order is None:
            raise ValueError("the matches table's board columns need the season's order")
        rows = _boarded(rows, boards.board_columns(year, objs[2], objects, order))  # type: ignore[arg-type]
    keys = [o.pk() for o in objects]
    if sorted(keys) != sorted(rows):
        raise ValueError(f"{table}: rows built under keys other than their objects'")
    return rows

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
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pyarrow as pa
import pyarrow.compute as pc

from src import failures
from src.data.utils import objs_type
from src.db.models import Team
from src.db.models.main import Model
from src.db_duckdb import main as duck
from src.db_duckdb.schema import SPECS, Column, columns, from_row, to_row
from src.row_store import boards
from src.row_store.answer import answer_json, dumps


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
    """Sorted compact JSON, as ``json.dumps(value, sort_keys=True, separators=(",", ":"),
    ensure_ascii=False, allow_nan=False)`` writes it (``answer.dumps``)."""
    return dumps(value, sort_keys=True)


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


def models_from_tables(year: int, table: str, base: Optional[str] = None) -> List[Model]:
    """Every row of one season's table, read as the server reads it (``db_duckdb``: a
    season the index has tables for, without this one, is ``TableMissing``). ``base``:
    the table directory to read (``duck.snapshot``), so several reads are of one
    generation; without it, the API's directory."""
    model_cls, orm = SPECS[table]
    return duck._query(model_cls, orm, duck._source(base or duck._sync(), table, year), [], [])


def newest_season(base: Optional[str] = None) -> int:
    """The season whose teams file the server reads (``db_duckdb._teams_source``)."""
    years = duck._years(base or duck._sync())
    if not years:
        raise duck.TableMissing("the table index names no season")
    return max(years)


def objs_from_tables(year: int, base: Optional[str] = None) -> objs_type:
    """The season's objects as the pipeline tables hold them (of ``base``, when given)."""
    years = models_from_tables(year, "year", base)
    if len(years) != 1:
        raise duck.TableMissing(f"season {year} has {len(years)} rows in its year table")
    by_pk = {t: {m.pk(): m for m in models_from_tables(year, t, base)} for t in OBJS_INDEX}
    return (
        years[0],  # type: ignore[return-value]
        by_pk["team_years"],
        by_pk["events"],
        by_pk["team_events"],
        by_pk["matches"],
        {},
    )


def arrow_from_tables(year: int, names: List[str], base: Optional[str] = None) -> Dict[str, pa.Table]:
    """The season's tables as their Parquet files hold them (the files ``db_duckdb`` reads,
    so the same rows ``objs_from_tables`` makes objects of, given the same ``base``), read
    straight into Arrow for the digests; ``teams`` is the newest season's, as
    ``teams_from_tables``."""
    import pyarrow.parquet as pq

    base = base or duck._sync()
    out: Dict[str, pa.Table] = {}
    for table in names:
        season = newest_season(base) if table == "teams" else year
        duck._source(base, table, season)  # a season with tables but not this one raises
        out[table] = pq.read_table(f"{base}/{duck.PARQUET_PREFIX}/{season}/{table}.parquet")
    return out


def teams_from_tables(base: Optional[str] = None) -> List[Team]:
    return models_from_tables(newest_season(base), "teams", base)  # type: ignore[return-value]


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
# A row is a function of its object's stored columns (``_row`` builds it from them
# alone), the season, and the code that builds it; a matches row also of
# ``boards.board_inputs``. So the last-sent record keeps, beside each row's hash, the
# digest of those inputs as the row was built (``input_digests``), with
# ``inputs_version``, and a publish builds only the rows whose digest or version differs
# from the record's: a row whose inputs and code are the record's has the record's hash.
#
# The digest is over the row's values as its Parquet table holds them (each column in
# its stored type: ``parquet.arrow_table``), so a run's objects, the tables it wrote and
# the tables read back digest alike, pickled without pickle's memo (``_canonical``):
# equal digests mean equal values. A process keeps each table's last values and digests
# (``_DIGESTED``) and digests again only the rows whose values differ from them,
# compared column by column in Arrow (floats by their bits), so a publish after one
# scored match encodes the rows that match moved, not the season.


@lru_cache(maxsize=1)
def _code_digest() -> str:
    """Every module of ``src`` and the schema, the Python and the packages that make a
    row's bytes: a release that changes any of them builds every row again."""
    root = Path(__file__).resolve().parents[1]
    h = hashlib.sha256()
    for path in sorted(root.rglob("*.py")) + [root / "row_store" / "schema.json"]:
        h.update(str(path.relative_to(root)).encode("utf-8") + b"\0" + path.read_bytes() + b"\0")
    h.update(sys.version.encode("utf-8"))
    for dist in ("fastapi", "starlette", "pydantic", "pydantic_core", "numpy", "pyarrow", "orjson"):
        h.update(f"\0{dist}={metadata.version(dist)}".encode("utf-8"))
    return h.hexdigest()


def inputs_version() -> str:
    """The version an input digest is kept with: the code (read once a process) and
    the current season, which ``TeamYear.to_dict`` reads; 12 hex."""
    from src import constants

    return hashlib.sha256(f"{_code_digest()}:{constants.CURR_YEAR}".encode("utf-8")).hexdigest()[:12]


def _canonical(parts: Any) -> bytes:
    """The values pickled with no memo: an object met twice is written twice, so the
    bytes do not depend on which objects share a value."""
    out = io.BytesIO()
    pickler = pickle.Pickler(out, protocol=5)
    pickler.fast = True
    pickler.dump(parts)
    return out.getvalue()


def _one_typing(value: Any) -> Any:
    """A board input in one typing whichever path read it (a run's event or a table's):
    a float of a whole value as its int, a mapping's items in key order, a list or tuple
    as a tuple, an enum member as its value."""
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


def season_index(objs: objs_type, table: str) -> Dict[str, Model]:
    """One seasonal table's objects by row key."""
    return {o.pk(): o for o in _season_objects(objs, table)}


# Each table's key columns: a row's key (``Model.pk()``) from its stored values.
KEY_COLUMNS: Dict[str, Tuple[str, ...]] = {
    "year": ("year",),
    "events": ("key",),
    "team_years": ("team", "year"),
    "team_events": ("team", "event"),
    "matches": ("key",),
    "teams": ("team",),
}


def table_keys(table: str, at: pa.Table) -> List[str]:
    """The row keys of a table's Arrow rows, in row order."""
    cols = [at.column(name).to_pylist() for name in KEY_COLUMNS[table]]
    return ["_".join(str(v) for v in values) for values in zip(*cols)]


def digest_columns(table: str, at: pa.Table) -> List[str]:
    """The columns a row's digest is over: every stored column (tests leave one out to
    make a digest that misses an input)."""
    return list(at.column_names)


@dataclass
class _Digested:
    """A table's values and digests as this process last digested them."""

    keys: List[str]
    position: Dict[str, int]
    columns: Dict[str, pa.Array]
    boards: Optional[List[Any]]
    digests: List[str]


# (season, table) -> what this process last digested of it; empty at start, so the first
# publish of a process digests every row.
_DIGESTED: Dict[Tuple[Optional[int], str], _Digested] = {}


def _comparable(column: Any) -> pa.Array:
    """A column to compare exactly: a float by its bits (0.0 and -0.0 differ, and a NaN
    equals the same NaN)."""
    arr = column.combine_chunks() if isinstance(column, pa.ChunkedArray) else column
    if pa.types.is_floating(arr.type):
        return arr.view(pa.int64())
    return arr


def _same_values(new: pa.Array, old: pa.Array) -> pa.Array:
    """Per row, whether the two values are equal or both null."""
    equal = pc.fill_null(pc.equal(new, old), False)
    return pc.or_(equal, pc.and_(pc.is_null(new), pc.is_null(old)))


def _row_digest(season: Optional[int], row: Tuple[Any, ...], board: Any) -> str:
    return hashlib.blake2b(_canonical((season, row, board)), digest_size=8).hexdigest()


def table_digests(year: int, table: str, at: pa.Table, board: Optional[List[Any]] = None) -> Dict[str, str]:
    """Row key -> the digest of what the row is built from, for a table as its Parquet
    file holds it; ``board``: each row's board inputs, in row order (matches only).
    Only the rows whose values or board inputs differ from what this process last
    digested of the table are encoded and digested; the others keep their digest."""
    season = None if table == "teams" else year
    keys = table_keys(table, at)
    if len(set(keys)) != len(keys):
        raise ValueError(f"{table}: a row key twice in the table")
    names = digest_columns(table, at)
    columns = {name: _comparable(at.column(name)) for name in names}
    held = _DIGESTED.get((season, table))
    digests: List[Optional[str]] = [None] * len(keys)
    if held is not None and list(held.columns) == names and (held.boards is None) == (board is None):
        if held.keys == keys:
            # The same rows in the same order (the common case): compared as they stand.
            old = held.columns
            same = pa.array([True] * len(keys), type=pa.bool_())
        else:
            # Rows added or gone: the held rows taken into this table's row order.
            index = pa.array([held.position.get(k) for k in keys], type=pa.int64())
            old = {name: pc.take(held.columns[name], index) for name in names}
            same = pc.is_valid(index)
        for name in names:
            same = pc.and_(same, _same_values(columns[name], old[name]))
        for i, (k, unchanged) in enumerate(zip(keys, same.to_pylist())):
            if not unchanged:
                continue
            j = held.position[k]
            if board is None or board[i] == held.boards[j]:  # type: ignore[index]
                digests[i] = held.digests[j]
    redo = [i for i, d in enumerate(digests) if d is None]
    if redo:
        part = at.select(names).take(pa.array(redo, type=pa.int64()))
        values = [part.column(j).to_pylist() for j in range(part.num_columns)]
        for i, row in zip(redo, zip(*values)):
            digests[i] = _row_digest(season, row, () if board is None else board[i])
    failures.count("row_store_digested", len(redo))
    done: List[str] = digests  # type: ignore[assignment]
    _DIGESTED[(season, table)] = _Digested(
        keys=keys, position={k: i for i, k in enumerate(keys)}, columns=columns, boards=board, digests=done
    )
    return dict(zip(keys, done))


def board_list(keys: List[str], index: Dict[str, Model], objs: objs_type, order: Dict[str, Any]) -> List[Any]:
    """Each match's board inputs (``boards.board_inputs``), in one typing, in key order."""
    events = objs[2]
    return [_one_typing(boards.board_inputs(index[k], events, order)) for k in keys]  # type: ignore[arg-type]


def input_digests(
    year: int,
    table: str,
    index: Dict[str, Model],
    objs: objs_type,
    order: Optional[Dict[str, Any]],
    at: Optional[pa.Table] = None,
) -> Dict[str, str]:
    """Row key -> the digest of what the row is built from (``table_digests``). ``at``:
    the table as the run built it for its Parquet file, when the caller has it; else it
    is built from the objects. ``order``: the season's order (``boards.season_order``),
    for the matches table only."""
    from src.google.parquet import arrow_table

    if at is None:
        at = arrow_table(list(index.values()), SPECS[table][1])
    keys = table_keys(table, at)
    if set(keys) != set(index):
        raise ValueError(f"{table}: the table's rows are not the objects' ({len(keys)} rows, {len(index)} objects)")
    board = None
    if table == "matches":
        if order is None:
            raise ValueError("the matches table's digests need the season's order")
        board = board_list(keys, index, objs, order)
    return table_digests(year, table, at, board)


# The code that decides a digest's value: whatever is here, the digest of the same row
# is the same. A digest is compared with the record's only under the same digest version
# (``digest_version``); a test holds this list to what ``table_digests`` calls.
def _digest_code() -> List[Any]:
    from src.db_duckdb import schema
    from src.google import parquet

    return [
        _canonical,
        _one_typing,
        _comparable,
        _same_values,
        _row_digest,
        table_keys,
        digest_columns,
        table_digests,
        board_list,
        input_digests,
        boards.board_inputs,
        parquet.arrow_table,
        schema.to_row,
        schema.columns,
        schema._kind,
    ]


@lru_cache(maxsize=1)
def digest_version() -> str:
    """How digests are made: the source of the code that makes them, the key columns and
    the stored types, the stored columns of every table (``schema.version``), and the
    Python and pyarrow that pickle and type the values; 8 hex. A row the record keeps
    under another digest version cannot be compared: it is owed as changed
    (``send.TablePlan``). Most releases leave it alone, so a real change after a release
    is still known as one."""
    import inspect

    from src.google.parquet import ARROW_TYPES
    from src.row_store.schema import version as columns_version

    h = hashlib.sha256()
    for f in _digest_code():
        h.update(inspect.getsource(f).encode("utf-8") + b"\0")
    h.update(repr(sorted(KEY_COLUMNS.items())).encode("utf-8"))
    h.update(repr(sorted((k, str(v)) for k, v in ARROW_TYPES.items())).encode("utf-8"))
    h.update(f"{columns_version()}\0{sys.version}\0{metadata.version('pyarrow')}".encode("utf-8"))
    return h.hexdigest()[:8]


def forget_season(year: int) -> None:
    """Drop what this process digested of one season's tables (a season no longer live)."""
    for key in [k for k in _DIGESTED if k[0] == year]:
        del _DIGESTED[key]


def reset_for_tests() -> None:
    _DIGESTED.clear()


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

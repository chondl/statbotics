import atexit
import os
import re
import shutil
import tempfile
import threading
import time
from typing import Any, Dict, List, Optional, Set, Tuple, Type

import duckdb

from src import clock, settings
from src.db.models.main import Model, ModelORM
from src.db.models.match import Match
from src.db_duckdb.schema import ORDER_KEYS, PARQUET_PREFIX, SPECS, columns, from_row
from src.types.enums import MatchStatus

SYNC_TTL = float(settings.tunable("DUCKDB_SYNC_TTL"))
# Each table's name by its ORM class, for its order (schema.ORDER_KEYS).
_TABLE_OF = {orm: name for name, (_, orm) in SPECS.items()}

_con: Optional[duckdb.DuckDBPyConnection] = None
_cache_root: Optional[str] = None
_current_dir: Optional[str] = None
_prev_dir: Optional[str] = None
_keys: Dict[str, str] = {}
_manifest_generation: Optional[int] = None
_last_sync: float = 0.0
_sync_lock = threading.Lock()


def _connection() -> duckdb.DuckDBPyConnection:
    global _con
    if _con is None:
        _con = duckdb.connect()
    return _con


CACHE_PREFIX = "duckdb_parquet_"
# A folder this code makes: the prefix, the process's id, then mkdtemp's 8 characters. No
# folder of the code before (the prefix and 8 characters only) has this shape.
_CACHE_NAME = re.compile(re.escape(CACHE_PREFIX) + r"(\d+)_[a-z0-9_]{8}")


def _make_cache_root() -> str:
    """The folder of this process's downloaded tables (hundreds of MB), named by the
    process's id. It is removed when the process exits; a process that never ran its exit
    (a server stopped by a signal, which uvicorn re-raises, or killed) leaves its folder,
    and the next process to make its own removes every folder whose process is gone."""
    parent = tempfile.gettempdir()
    for name in os.listdir(parent):
        match = _CACHE_NAME.fullmatch(name)
        if match and _live_pid(int(match.group(1))) is None:
            shutil.rmtree(os.path.join(parent, name), ignore_errors=True)
    root = tempfile.mkdtemp(prefix=f"{CACHE_PREFIX}{os.getpid()}_")
    atexit.register(shutil.rmtree, root, ignore_errors=True)
    return root


def _live_pid(pid: int) -> Optional[int]:
    """`pid` while a process has it; None when no process does. A process this one may not
    signal (another user's) still has the pid, so its folder is left alone."""
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return None
    except PermissionError:
        return pid
    return pid


def _sync() -> str:
    global _cache_root, _current_dir, _prev_dir, _keys
    global _manifest_generation, _last_sync

    now = time.monotonic()
    if _current_dir is not None and _last_sync and now - _last_sync < SYNC_TTL:
        return _current_dir

    with _sync_lock:
        now = time.monotonic()
        if _current_dir is not None and _last_sync and now - _last_sync < SYNC_TTL:
            return _current_dir

        from src.google.publish import MANIFEST_OBJECT, Manifest
        from src.google.storage import _bucket

        if _cache_root is None:
            _cache_root = _make_cache_root()

        # A failed read of the table index fails the read (F1.7): answering
        # from the tables of an older index would serve numbers that look
        # right and are not.
        blob = _bucket().blob(MANIFEST_OBJECT)
        blob.reload()

        if blob.generation == _manifest_generation and _current_dir is not None:
            _last_sync = now
            return _current_dir

        manifest = Manifest.from_json(blob.download_as_bytes())
        entries = {
            logical: key
            for logical, key in manifest.blobs.items()
            if logical.startswith(PARQUET_PREFIX + "/")
        }

        gen_dir = tempfile.mkdtemp(prefix="gen_", dir=_cache_root)
        for logical, key in entries.items():
            dest = os.path.join(gen_dir, logical)
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            prev = os.path.join(_current_dir, logical) if _current_dir else None
            if _keys.get(logical) == key and prev is not None and os.path.exists(prev):
                os.link(prev, dest)
            else:
                _bucket().blob(key).download_to_filename(dest)

        old_prev = _prev_dir
        _prev_dir = _current_dir
        _current_dir = gen_dir
        _keys = entries
        _manifest_generation = blob.generation
        _last_sync = now
        if old_prev is not None:
            shutil.rmtree(old_prev, ignore_errors=True)
        return _current_dir


def snapshot() -> Tuple[str, Optional[int]]:
    """A table directory taken at a fresh check of the table index, and the index's
    generation: the row store's payments read a season from one directory, never one the
    API's ``SYNC_TTL`` left older than the index a cycle has just written. The
    generation is None when the directory moved on between the check and this answer
    (another thread synced a newer index meanwhile): the caller cannot tell how new the
    directory is."""
    global _last_sync
    with _sync_lock:
        _last_sync = 0.0
    base = _sync()
    with _sync_lock:
        return base, (_manifest_generation if base == _current_dir else None)


def _years(base: str) -> List[int]:
    root = os.path.join(base, PARQUET_PREFIX)
    if not os.path.isdir(root):
        return []
    return sorted(int(y) for y in os.listdir(root) if y.isdigit())


class TableMissing(Exception):
    """The table index lists tables for a season but not this one (F1.7)."""


class InvalidMetric(ValueError):
    """A caller asked to sort by a metric that is no column of the table: the
    caller's error, answered 400 (``main.refuse_invalid_metric``)."""


def _source(base: str, table: str, year: Optional[int] = None) -> str:
    """The read of one table: one season's file, or every season's. A season
    the index has tables for, without this table's file, is an error, never
    "no rows"; a season with no tables at all has no rows."""
    if year is not None:
        season = os.path.join(base, PARQUET_PREFIX, str(year))
        if os.path.isdir(season) and not os.path.exists(os.path.join(season, f"{table}.parquet")):
            raise TableMissing(f"the table index has season {year} but no {table} table")
    elif _years(base) and not any(
        os.path.exists(os.path.join(base, PARQUET_PREFIX, str(y), f"{table}.parquet"))
        for y in _years(base)
    ):
        raise TableMissing(f"the table index has seasons but no {table} table")
    if year is None:
        # union_by_name: seasons reprocessed after a model gains a column sit
        # beside seasons written before it (community round 1 rollout); a
        # cross-year read takes the union of columns, NULL where absent.
        return (
            f"read_parquet('{base}/{PARQUET_PREFIX}/*/{table}.parquet', "
            "union_by_name=true)"
        )
    return f"read_parquet('{base}/{PARQUET_PREFIX}/{year}/{table}.parquet')"


def _teams_source(base: str) -> str:
    years = _years(base)
    if not years:
        # No parquet yet (first db-less deploy): glob resolves to no files, which
        # _query degrades to an empty result instead of crashing on max([]).
        return f"read_parquet('{base}/{PARQUET_PREFIX}/*/teams.parquet')"
    return _source(base, "teams", max(years))


def _execute_read(cursor: Any, sql: str, params: List[Any]) -> bool:
    """Run a filtered read; False when it must answer no rows: no Parquet
    file matched because the index has no tables for the season asked
    (``_source`` raises when it has some but not this one). Every season's
    tables carry ``ca_half`` (confirmed by check_shims.py, F8.3)."""
    try:
        cursor.execute(sql, params)
    except duckdb.IOException as e:
        if "No files found" in str(e):
            return False
        raise
    return True


def _query(
    model_cls: Type[Model],
    orm_type: Type[ModelORM],
    source: str,
    where: List[str],
    params: List[Any],
    metric: Optional[str] = None,
    ascending: Optional[bool] = None,
    limit: Optional[int] = None,
    offset: Optional[int] = None,
) -> List[Model]:
    cols = columns(orm_type)
    sql = f"SELECT * FROM {source}"
    clauses = list(where)
    if metric is not None:
        if metric not in {c[0] for c in cols}:
            raise InvalidMetric(f"metric {metric} is not a column of {orm_type.__tablename__}")
        clauses.append(f'"{metric}" IS NOT NULL')
    # Every clause a caller gives is an equality (or an IN or OR of equalities), so a
    # bound number no column can hold matches no row (`_names_no_row`).
    if _names_no_row(params):
        return []
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    # Always ordered: with no metric by the row store's order, with one by the metric and
    # its ties by the row store's order (schema.ORDER_KEYS).
    order = list(ORDER_KEYS[_TABLE_OF[orm_type]])
    if metric is not None:
        direction = "ASC" if ascending else "DESC"
        order.insert(0, f'"{metric}" {direction}')
    sql += " ORDER BY " + ", ".join(order)
    if limit is not None:
        sql += f" LIMIT {int(limit)}"
    if offset is not None:
        sql += f" OFFSET {int(offset)}"

    cursor = _connection().cursor()
    if not _execute_read(cursor, sql, params):
        return []
    names = [d[0] for d in cursor.description]
    return [
        from_row(model_cls, cols, dict(zip(names, row))) for row in cursor.fetchall()
    ]


# The widest integer column of any table is a signed 64-bit integer, so a key outside it
# names no row. Such a key is answered "no row" without asking DuckDB, which reads a
# bound number as at most a 128-bit integer and raises past it (a route's path number,
# which FastAPI takes at any size: Sentry STATBOTICS-SERVER-T, -V, -W, -Z).
_INT64_MIN = -(2**63)
_INT64_MAX = 2**63 - 1


def _names_no_row(params: List[Any]) -> bool:
    return any(
        isinstance(p, int) and not isinstance(p, bool) and not _INT64_MIN <= p <= _INT64_MAX
        for p in params
    )


def _one(
    model_cls: Type[Model],
    orm_type: Type[ModelORM],
    source: str,
    where: List[str],
    params: List[Any],
) -> Optional[Model]:
    rows = _query(model_cls, orm_type, source, where, params, limit=1)
    return rows[0] if rows else None


def get_team(team: int) -> Optional[Model]:
    model, orm = SPECS["teams"]
    return _one(model, orm, _teams_source(_sync()), ['"team" = ?'], [team])


def get_teams(
    country: Optional[str] = None,
    state: Optional[str] = None,
    district: Optional[str] = None,
    active: Optional[bool] = None,
    metric: Optional[str] = None,
    ascending: Optional[bool] = None,
    limit: Optional[int] = None,
    offset: Optional[int] = None,
) -> List[Model]:
    model, orm = SPECS["teams"]
    where, params = _filters(
        {"country": country, "state": state, "district": district, "active": active}
    )
    return _query(
        model,
        orm,
        _teams_source(_sync()),
        where,
        params,
        metric,
        ascending,
        limit,
        offset,
    )


def get_year(year: int) -> Optional[Model]:
    model, orm = SPECS["year"]
    return _one(model, orm, _source(_sync(), "year", year), ['"year" = ?'], [year])


def get_years(
    metric: Optional[str] = None,
    ascending: Optional[bool] = None,
    limit: Optional[int] = None,
    offset: Optional[int] = None,
) -> List[Model]:
    model, orm = SPECS["year"]
    return _query(
        model, orm, _source(_sync(), "year"), [], [], metric, ascending, limit, offset
    )


def get_team_year(team: int, year: int) -> Optional[Model]:
    model, orm = SPECS["team_years"]
    return _one(
        model,
        orm,
        _source(_sync(), "team_years", year),
        ['"team" = ?', '"year" = ?'],
        [team, year],
    )


def get_team_years(
    team: Optional[int] = None,
    teams: Optional[List[str]] = None,
    year: Optional[int] = None,
    country: Optional[str] = None,
    state: Optional[str] = None,
    district: Optional[str] = None,
    metric: Optional[str] = None,
    ascending: Optional[bool] = None,
    limit: Optional[int] = None,
    offset: Optional[int] = None,
) -> List[Model]:
    model, orm = SPECS["team_years"]
    where, params = _filters(
        {
            "team": team,
            "year": year,
            "country": country,
            "state": state,
            "district": district,
        }
    )
    if teams is not None:
        where.append(f'"team" IN ({", ".join("?" for _ in teams)})')
        params.extend(teams)
    return _query(
        model,
        orm,
        _source(_sync(), "team_years", year),
        where,
        params,
        metric,
        ascending,
        limit,
        offset,
    )


def get_event(event_id: str) -> Optional[Model]:
    model, orm = SPECS["events"]
    return _one(model, orm, _source(_sync(), "events"), ['"key" = ?'], [event_id])


def get_events(
    year: Optional[int] = None,
    country: Optional[str] = None,
    state: Optional[str] = None,
    district: Optional[str] = None,
    type: Optional[str] = None,
    week: Optional[int] = None,
    metric: Optional[str] = None,
    ascending: Optional[bool] = None,
    limit: Optional[int] = None,
    offset: Optional[int] = None,
) -> List[Model]:
    model, orm = SPECS["events"]
    where, params = _filters(
        {
            "year": year,
            "country": country,
            "state": state,
            "district": district,
            "type": type,
            "week": week,
        }
    )
    return _query(
        model,
        orm,
        _source(_sync(), "events", year),
        where,
        params,
        metric,
        ascending,
        limit,
        offset,
    )


def get_team_event(team: int, event: str) -> Optional[Model]:
    model, orm = SPECS["team_events"]
    return _one(
        model,
        orm,
        _source(_sync(), "team_events"),
        ['"team" = ?', '"event" = ?'],
        [team, event],
    )


def get_team_events(
    team: Optional[int] = None,
    teams: Optional[List[str]] = None,
    year: Optional[int] = None,
    event: Optional[str] = None,
    country: Optional[str] = None,
    state: Optional[str] = None,
    district: Optional[str] = None,
    type: Optional[str] = None,
    week: Optional[int] = None,
    metric: Optional[str] = None,
    ascending: Optional[bool] = None,
    limit: Optional[int] = None,
    offset: Optional[int] = None,
) -> List[Model]:
    model, orm = SPECS["team_events"]
    where, params = _filters(
        {
            "team": team,
            "year": year,
            "event": event,
            "country": country,
            "state": state,
            "district": district,
            "type": type,
            "week": week,
        },
        half_column=False,
    )
    if district in CA_HALVES:
        half_where, half_params = _event_district(year, district)
        where += half_where
        params += half_params
    if teams is not None:
        where.append(f'"team" IN ({", ".join("?" for _ in teams)})')
        params.extend(teams)
    return _query(
        model,
        orm,
        _source(_sync(), "team_events", year),
        where,
        params,
        metric,
        ascending,
        limit,
        offset,
    )


def get_team_event_teams() -> Set[int]:
    """Distinct team numbers with at least one TeamEvent across all years —
    the db-less twin of the DB read used by remove_teams_with_no_events (DB
    retirement Phase 1: feeds the publish-time no-event prune)."""
    base = _sync()
    sql = f'SELECT DISTINCT "team" FROM {_source(base, "team_events")}'
    cursor = _connection().cursor()
    try:
        cursor.execute(sql)
    except duckdb.IOException as e:
        if "No files found" in str(e):
            # An empty glob is NOT an authoritative "no TeamEvents exist" —
            # a bucket missing its team_events Parquet would otherwise prune
            # every historical-only team. Raise so the caller takes its
            # read-failure path (skip the prune for the cycle); never return
            # an empty authoritative set.
            raise RuntimeError(
                "no team_events Parquet files found; refusing to treat as an "
                "empty TeamEvent set (would prune every historical team)"
            ) from e
        raise
    return {row[0] for row in cursor.fetchall()}


def get_match(match: str) -> Optional[Model]:
    model, orm = SPECS["matches"]
    return _one(model, orm, _source(_sync(), "matches"), ['"key" = ?'], [match])


def get_matches(
    team: Optional[int] = None,
    year: Optional[int] = None,
    event: Optional[str] = None,
    week: Optional[int] = None,
    elim: Optional[bool] = None,
    metric: Optional[str] = None,
    ascending: Optional[bool] = None,
    limit: Optional[int] = None,
    offset: Optional[int] = None,
    district: Optional[str] = None,
) -> List[Model]:
    model, orm = SPECS["matches"]
    where, params = _eq({"year": year, "event": event, "week": week, "elim": elim})
    district_where, district_params = _event_district(year, district)
    where += district_where
    params += district_params
    if team is not None:
        cols = ["red_1", "red_2", "red_3", "blue_1", "blue_2", "blue_3"]
        where.append("(" + " OR ".join(f'"{c}" = ?' for c in cols) + ")")
        params.extend([team] * len(cols))
    return _query(
        model,
        orm,
        _source(_sync(), "matches", year),
        where,
        params,
        metric,
        ascending,
        limit,
        offset,
    )


# District filter values that name a half of the California district
# (contract 2.2): district == "ca" AND ca_half == value.
CA_HALVES = ("norcal", "socal")


def _filters(
    filters: Dict[str, Any], half_column: bool = True
) -> Tuple[List[str], List[Any]]:
    """_eq, reading district=norcal|socal as the California district's half.
    A table with its own ca_half column (teams, team_years, events) filters on
    it; one without (team_events, matches) joins through the event."""
    district = filters.get("district")
    if district not in CA_HALVES:
        return _eq(filters)
    where, params = _eq({**filters, "district": None})
    if half_column:
        where += ['"district" = ?', '"ca_half" = ?']
        params += ["ca", district]
    return where, params


def _event_district(
    year: Optional[int], district: Optional[str]
) -> Tuple[List[str], List[Any]]:
    """For tables without their own district or ca_half column: the row's
    event must be in the district (or half)."""
    if district is None:
        return [], []
    where, params = _filters({"district": district})
    events = _source(_sync(), "events", year)
    return (
        [f'"event" IN (SELECT "key" FROM {events} WHERE {" AND ".join(where)})'],
        params,
    )


def _eq(filters: Dict[str, Any]) -> Tuple[List[str], List[Any]]:
    where: List[str] = []
    params: List[Any] = []
    for name, value in filters.items():
        if value is not None:
            where.append(f'"{name}" = ?')
            params.append(value)
    return where, params


def _event_filters(
    country: Optional[str], state: Optional[str], district: Optional[str]
) -> Tuple[List[str], List[Any]]:
    where: List[str] = []
    params: List[Any] = []
    if country is not None:
        where.append("e.country = ?")
        params.append(country)
    if state is not None:
        where.append("e.state = ?")
        params.append(state)
    if district == "regionals":
        where.append("e.district IS NULL")
    elif district in CA_HALVES:
        where.append("e.district = ?")
        params.append("ca")
        where.append("e.ca_half = ?")
        params.append(district)
    elif district is not None:
        where.append("e.district = ?")
        params.append(district)
    return where, params


def get_completed_matches(year: int, fields: Tuple[str, ...]) -> List[Model]:
    """A season's completed matches holding only ``fields`` (every other
    field None): the filtered match boards rank on the fields their rules
    read (``src.site.records.RULE_FIELDS``), then read whole rows of the
    ranked matches with ``get_matches_by_key``. No board rule is written
    here (R4.1)."""
    model, orm = SPECS["matches"]
    cols = [c for c in columns(orm) if c[0] in fields]
    picked = ", ".join(f'"{c[0]}"' for c in cols)
    sql = f'SELECT {picked} FROM {_source(_sync(), "matches", year)} WHERE "status" = ?'
    cursor = _connection().cursor()
    if not _execute_read(cursor, sql, [MatchStatus.COMPLETED.value]):
        return []
    names = [d[0] for d in cursor.description]
    return [from_row(model, cols, dict(zip(names, row))) for row in cursor.fetchall()]


def get_matches_by_key(year: int, keys: List[str]) -> List[Model]:
    """Whole rows of one season's matches named by ``keys``."""
    if not keys:
        return []
    model, orm = SPECS["matches"]
    where = [f'"key" IN ({", ".join("?" for _ in keys)})']
    return _query(model, orm, _source(_sync(), "matches", year), where, list(keys))


def get_upcoming_matches(
    country: Optional[str],
    state: Optional[str],
    district: Optional[str],
    elim: Optional[bool],
    minutes: int,
    limit: int,
    metric: str,
) -> List[Tuple[Match, str]]:
    """The filtered Upcoming answer: the upcoming matches of the seasons the
    Upcoming files hold (``noteworthy.upcoming_seasons``: the current
    season, and the trailing season while its window is open), filtered and
    ordered, ``limit`` of them."""
    from src.site.noteworthy import upcoming_seasons  # src.site imports this module

    curr_timestamp = int(clock.now().timestamp()) - 60 * 5
    if minutes == -1:
        minutes = 60 * 24 * 7

    where = [
        "m.year = ?",
        "m.status = ?",
        "m.predicted_time > ?",
        "m.predicted_time < ?",
        "m.event = e.key",
    ]
    e_where, e_params = _event_filters(country, state, district)
    where += e_where
    if elim is not None:
        where.append("m.elim = ?")

    def season_params(year: int) -> List[Any]:
        params: List[Any] = [
            year,
            MatchStatus.UPCOMING.value,
            curr_timestamp,
            curr_timestamp + 60 * minutes,
        ]
        params += e_params
        if elim is not None:
            params.append(elim)
        return params

    exprs = {
        "max_epa": "greatest(epa_red_score_pred, epa_blue_score_pred)",
        "sum_epa": "(epa_red_score_pred + epa_blue_score_pred)",
        "diff_epa": "abs(epa_red_score_pred - epa_blue_score_pred)",
        "time": "time",
    }
    # Ordered by the metric (none for `predicted_time`), then the season's place in
    # `upcoming_seasons()`, then the match's key: the API Worker's order (its `season, ord`),
    # never DuckDB's plan, which leaves a join's rows and a sort's ties in an order that
    # changes from run to run (`tests/test_list_order.py`).
    order = ""
    if metric in ("max_epa", "sum_epa"):
        order = f"{exprs[metric]} DESC, "
    elif metric in ("time", "diff_epa"):
        order = f"{exprs[metric]} ASC, "

    model, orm = SPECS["matches"]
    cols = columns(orm)
    base = _sync()
    seasons = upcoming_seasons()
    # One select per season (each season's own tables), stacked by column name.
    parts = [
        f"(SELECT m.*, e.name AS event_name, {i} AS upcoming_season "
        f"FROM {_source(base, 'matches', year)} "
        f"AS m, {_source(base, 'events', year)} AS e WHERE {' AND '.join(where)})"
        for i, year in enumerate(seasons)
    ]
    params = [p for year in seasons for p in season_params(year)]
    sql = (
        f"SELECT * FROM ({' UNION ALL BY NAME '.join(parts)}) AS u "
        f'ORDER BY {order}upcoming_season, "key" LIMIT {int(limit)}'
    )
    cursor = _connection().cursor()
    if not _execute_read(cursor, sql, params):
        return []
    names = [d[0] for d in cursor.description]
    return [
        (
            from_row(model, cols, dict(zip(names, row))),
            dict(zip(names, row))["event_name"],
        )
        for row in cursor.fetchall()
    ]

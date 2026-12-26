"""The copy of the past seasons' team years into the private bucket, for the watcher, which
holds no Google credential (the match-day watcher's design details, "Running beside
production until the writer switch" and "Credentials").

The watcher reads two things from it:

- the EPA seed tables, ``watcher/parquet/{year}/team_years.parquet``: each past season's
  ``team_years`` table, byte for byte the pipeline's table (``parquet/{year}/team_years.parquet``
  in Google's storage), from which a live season's starting ratings are made
  (``src/data/main.py`` ``_read_epa_seed`` reads the four seasons before it);
- ``watcher/parquet/past/team_years.parquet``: every past season's team years in one table,
  each season's columns unified by name as the API's cross-season read does
  (``db_duckdb``'s ``union_by_name``), for the team files, which embed every season. The
  watcher reads it at its start (the rebuild) and the nightly pass each night; a change
  reaches a running watcher at its next start.

A past season is every season before the current one but the trailing season the index
copied from names (``past_seasons``): the index alone says which seasons are past, never the
clock, so a trailing season whose window close has not run stays out of the copy and the
watcher computes it until its close's result is installed. The tables are read from one
table directory taken at a fresh check of the table index (``db_duckdb.snapshot``). A season
the index holds no table of has no rows; a season with tables but no ``team_years`` is
``read-failed`` and stops the copy, as in the API (``db_duckdb.TableMissing``). An object
whose bytes are already the live copy's is not written, so its ETag stays. Each write is
conditional on the copy read just before it (``src/watcher/store.py``); a write that loses to
another copy is ``write-failed`` naming the key and stops the copy, and the next copy writes
it again.

Made in production by the adoption (``python -m src.watcher.adopt``, ``src/watcher/adopt.py``)
at the writer switch, from the same table directory as the rest of what it copies, each object
on its own ``ADOPT`` line; from then on the watcher installs each past-season run's result
into the copy and the index header (the watcher-in-production design, "Where Google's jobs
go": the past seasons' copy). ``python -m src.watcher.seed_copy`` (source ``job-reprocess``,
a job holding both Google's identity and the R2 key) makes it alone, for the rehearsal and
the measurements. Not refused under ``WATCHER_RUNS=starter``: it writes only the private
bucket's ``watcher/`` keys, which nothing in production reads before the adoption.
"""

import io
import os
from typing import Any, Callable, Dict, List, Optional

import pyarrow as pa
import pyarrow.parquet as pq

import src.constants as constants
from src import failures
from src.db_duckdb.schema import PARQUET_PREFIX
from src.google import store_calls
from src.watcher import store

PAST_KEY = "watcher/parquet/past/team_years.parquet"


def seed_key(year: int) -> str:
    return f"watcher/parquet/{year}/team_years.parquet"


def past_seasons(index: Any) -> List[int]:
    """Every season before the current one but the one ``index`` (the pipeline's index, a
    ``Manifest``: the one copied from, or the watcher's own) names as trailing. The index
    alone decides, never the clock: the index names the trailing season from its bootstrap
    until the index write of its window close, so a season past its close instant whose close
    has not run is not past, and a watcher over the copy computes it until its close's result
    is installed (``past.live_years``; the grant owes the close, ``closeOwedByWatcher``)."""
    return [y for y in range(2002, constants.CURR_YEAR) if y != index.trailing_year]


class SeedTableMissing(Exception):
    """The table index holds tables of a past season but not its team years."""


def _season_table(base: str, year: int) -> Optional[str]:
    """The path of the season's ``team_years`` table in ``base``; None when the index holds
    no table of the season."""
    season = os.path.join(base, PARQUET_PREFIX, str(year))
    if not os.path.isdir(season):
        return None
    path = os.path.join(season, "team_years.parquet")
    if not os.path.exists(path):
        logical = f"{PARQUET_PREFIX}/{year}/team_years.parquet"
        store_calls.record("read-failed", logical)
        raise SeedTableMissing(f"the table index has season {year} but no team_years table")
    return path


def _put(key: str, body: bytes) -> bool:
    """Write ``key`` unless the live copy already holds ``body``; True when written."""
    live = store.read(key)
    if live is not None and live.body == body:
        return False
    try:
        store.write(key, body, None if live is None else live.etag)
    except store.StoreConflict:
        store_calls.record("write-failed", key)
        raise
    return True


def combined(tables: List[pa.Table]) -> bytes:
    """Every season's team years in one table, columns unified by name (a column a season
    lacks is null in its rows), seasons in the order given."""
    table = pa.concat_tables(tables, promote_options="default")
    buf = io.BytesIO()
    pq.write_table(table, buf)
    return buf.getvalue()


Write = Callable[[str, bytes], bool]


def copy_past_seasons(index: Any, base: Optional[str] = None, write: Write = _put) -> Dict[str, int]:
    """Copy each past season's team years table, then the combined table; returns the
    counts ``written`` and ``unchanged`` (objects). ``index``: the pipeline's index the copy
    is made from, which says which seasons are past (``past_seasons``); ``base``: the table
    directory to read (one taken now when None); ``write``: how each object is written
    (``_put``; the adoption's prints its own line per object)."""
    from src.db_duckdb import main as db_duckdb

    if base is None:
        base, _ = db_duckdb.snapshot()
    counts = {"written": 0, "unchanged": 0}
    tables: List[pa.Table] = []
    for year in past_seasons(index):
        path = _season_table(base, year)
        if path is None:
            continue
        with open(path, "rb") as f:
            body = f.read()
        tables.append(pq.read_table(io.BytesIO(body)))
        outcome = "written" if write(seed_key(year), body) else "unchanged"
        counts[outcome] += 1
        print(f"SEED COPY {seed_key(year)} {outcome} bytes={len(body)}")
    if not tables:
        # Every team would start from the rookie mean, as _read_epa_seed refuses.
        store_calls.record("read-failed", f"{PARQUET_PREFIX}/team_years")
        raise SeedTableMissing("the table index holds no past season's team years")
    body = combined(tables)
    outcome = "written" if write(PAST_KEY, body) else "unchanged"
    counts[outcome] += 1
    print(f"SEED COPY {PAST_KEY} {outcome} bytes={len(body)} seasons={len(tables)}")
    return counts


# --- the other past inputs of the watcher's prepared files ------------------------------
#
# What the tick's publish reads of past seasons, beside their team years, for the prepared
# files it writes (src/google/storage.py write_objs, src/site/records_publish.py,
# src/site/home.py, src/data/main.py publish_curr_year):
#
# - ``watcher/parquet/past/events.parquet``: every past season's events table in one, for
#   ``events/all`` (the tick reads every season's events from its tables);
# - ``watcher/past/team_event_teams.json``: the teams with a team event in any past season,
#   for the prune of teams with no event (``prune_teams``, which ``teams/all``, the team
#   files and the teams table follow);
# - ``watcher/records/{year}``: each past season's record summary as the tick keeps it
#   (``state/records/{year}``), and ``watcher/records/all_time_started`` when the tick has
#   started the All time pair, for the All time record files;
# - ``watcher/home/prev_season.json``: the season before the current one's champions and top
#   teams (``home.prev_season``), which the home listing shows until the season starts.

PAST_EVENTS_KEY = "watcher/parquet/past/events.parquet"
TEAM_EVENT_TEAMS_KEY = "watcher/past/team_event_teams.json"
RECORDS_PREFIX = "watcher/records/"
ALL_TIME_STARTED_KEY = RECORDS_PREFIX + "all_time_started"
PREV_SEASON_KEY = "watcher/home/prev_season.json"
# The pipeline's index header that past seasons' pages resolve by (``manifest.json``'s
# ``hist_epoch`` and ``hist_epochs``): the watcher's index stamps it as the tick's
# ``update_manifest`` does.
INDEX_HEADER_KEY = "watcher/index_header.json"


def records_key(year: int) -> str:
    return f"{RECORDS_PREFIX}{year}"


def _table_path(base: str, year: int, table: str) -> Optional[str]:
    path = os.path.join(base, PARQUET_PREFIX, str(year), f"{table}.parquet")
    if not os.path.isdir(os.path.dirname(path)):
        return None
    if not os.path.exists(path):
        store_calls.record("read-failed", f"{PARQUET_PREFIX}/{year}/{table}.parquet")
        raise SeedTableMissing(f"the table index has season {year} but no {table} table")
    return path


def copy_past_inputs(index: Any, base: Optional[str] = None, write: Write = _put) -> Dict[str, int]:
    """Copy the past inputs above; returns the counts ``written`` and ``unchanged``.
    ``index``, ``base`` and ``write`` as ``copy_past_seasons``'s; the index header is
    ``index``'s."""
    import json

    import orjson

    from src.db_duckdb import main as db_duckdb
    from src.google import storage
    from src.site import home
    from src.site.records_files import summary_key
    from src.site.records_publish import ALL_TIME_STARTED

    if base is None:
        base, _ = db_duckdb.snapshot()
    counts = {"written": 0, "unchanged": 0}

    def put(key: str, body: bytes) -> None:
        counts["written" if write(key, body) else "unchanged"] += 1

    events: List[pa.Table] = []
    teams: set = set()
    for year in past_seasons(index):
        path = _table_path(base, year, "events")
        if path is not None:
            events.append(pq.read_table(path))
        path = _table_path(base, year, "team_events")
        if path is not None:
            teams |= set(pq.read_table(path, columns=["team"]).column("team").to_pylist())
    if events:
        put(PAST_EVENTS_KEY, combined(events))
    else:
        from src.db.models.event import EventORM
        from src.google import parquet

        put(PAST_EVENTS_KEY, parquet.table_bytes(parquet.arrow_table([], EventORM)))
    put(TEAM_EVENT_TEAMS_KEY, json.dumps(sorted(teams)).encode("utf-8"))
    bucket = storage._bucket()
    for year in past_seasons(index):
        blob = bucket.get_blob(summary_key(year))
        if blob is not None:
            put(records_key(year), blob.download_as_bytes())
    marker = bucket.get_blob(ALL_TIME_STARTED)
    if marker is not None:
        put(ALL_TIME_STARTED_KEY, marker.download_as_bytes())
    put(PREV_SEASON_KEY, orjson.dumps(home.prev_season(constants.CURR_YEAR)))
    header = {"hist_epoch": index.hist_epoch, "hist_epochs": index.hist_epochs}
    put(INDEX_HEADER_KEY, json.dumps(header, sort_keys=True).encode("utf-8"))
    print(f"SEED COPY past inputs written={counts['written']} unchanged={counts['unchanged']}")
    return counts


def main() -> None:
    from src.failures import sentry

    sentry.init()
    with failures.run("job-reprocess", long=True):
        index = pipeline_index()
        copy_past_seasons(index)
        copy_past_inputs(index)


def pipeline_index() -> Any:
    """The pipeline's index in Google's storage, which the copy is made from. A pipeline that
    has never published has no manifest: its first write starts from the empty one
    (``storage.update_manifest``), as the copy does then (no season trailing, the global
    epoch)."""
    from src.google import storage
    from src.google.publish import Manifest

    return storage.read_manifest() or Manifest()


if __name__ == "__main__":
    main()

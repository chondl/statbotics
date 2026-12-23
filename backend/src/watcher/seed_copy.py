"""The copy of the past seasons' team years into the private bucket, for the watcher, which
holds no Google credential (the match-day watcher's design details, "Running beside
production until the cutover" and "Credentials").

The watcher reads two things from it:

- the EPA seed tables, ``watcher/parquet/{year}/team_years.parquet``: each past season's
  ``team_years`` table, byte for byte the pipeline's table (``parquet/{year}/team_years.parquet``
  in Google's storage), from which a live season's starting ratings are made
  (``src/data/main.py`` ``_read_epa_seed`` reads the four seasons before it);
- ``watcher/parquet/past/team_years.parquet``: every past season's team years in one table,
  each season's columns unified by name as the API's cross-season read does
  (``db_duckdb``'s ``union_by_name``), for the team files, which embed every season. Its
  ETag is how the watcher sees the past seasons change (it computes whole when it differs).

A past season is every season before the current one that is not live (the trailing season
is live while its window is open, and the watcher computes it). The tables are read from one
table directory taken at a fresh check of the table index (``db_duckdb.snapshot``). A season
the index holds no table of has no rows; a season with tables but no ``team_years`` is
``read-failed`` and stops the copy, as in the API (``db_duckdb.TableMissing``). An object
whose bytes are already the live copy's is not written, so its ETag stays. Each write is
conditional on the copy read just before it (``src/watcher/store.py``); a write that loses to
another copy is ``write-failed`` naming the key and stops the copy, and the next copy writes
it again.

Run by the reprocess job, which holds both Google's identity and the R2 key:
``python -m src.watcher.seed_copy`` (source ``job-reprocess``). Every past-season reprocess
calls ``copy_past_seasons`` from the cutover on.
"""

import io
import os
from typing import Dict, List, Optional

import pyarrow as pa
import pyarrow.parquet as pq

import src.constants as constants
from src import failures
from src.data import trailing
from src.db_duckdb.schema import PARQUET_PREFIX
from src.google import store_calls
from src.watcher import store

PAST_KEY = "watcher/parquet/past/team_years.parquet"


def seed_key(year: int) -> str:
    return f"watcher/parquet/{year}/team_years.parquet"


def past_seasons() -> List[int]:
    """Every season before the current one that is not live."""
    return [y for y in range(2002, constants.CURR_YEAR) if not trailing.is_live_year(y)]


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


def copy_past_seasons() -> Dict[str, int]:
    """Copy each past season's team years table, then the combined table; returns the
    counts ``written`` and ``unchanged`` (objects)."""
    from src.db_duckdb import main as db_duckdb

    base, _ = db_duckdb.snapshot()
    counts = {"written": 0, "unchanged": 0}
    tables: List[pa.Table] = []
    for year in past_seasons():
        path = _season_table(base, year)
        if path is None:
            continue
        with open(path, "rb") as f:
            body = f.read()
        tables.append(pq.read_table(io.BytesIO(body)))
        outcome = "written" if _put(seed_key(year), body) else "unchanged"
        counts[outcome] += 1
        print(f"SEED COPY {seed_key(year)} {outcome} bytes={len(body)}")
    if not tables:
        # Every team would start from the rookie mean, as _read_epa_seed refuses.
        store_calls.record("read-failed", f"{PARQUET_PREFIX}/team_years")
        raise SeedTableMissing("the table index holds no past season's team years")
    body = combined(tables)
    outcome = "written" if _put(PAST_KEY, body) else "unchanged"
    counts[outcome] += 1
    print(f"SEED COPY {PAST_KEY} {outcome} bytes={len(body)} seasons={len(tables)}")
    return counts


def main() -> None:
    from src.failures import sentry

    sentry.init()
    with failures.run("job-reprocess", long=True):
        copy_past_seasons()


if __name__ == "__main__":
    main()

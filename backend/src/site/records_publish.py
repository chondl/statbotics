"""Writing the record files (R4.5 to R4.7).

The record files sit at fixed addresses, like ``home/…``: written with
``site_store.put_fixed`` (R2 first, skipped when unchanged), never through the
index or a season's year epoch, so writing them advances no epoch and
rewrites no other file of a past season (R4.6).

``publish_records`` runs wherever a season is published (src/data/main.py):
at every current-season and trailing cycle and at every recompute of a past
season (the daily sweep, ``reprocess_year``, window close). It writes the
season's four files, keeps the season's summary at ``state/records/{year}``
in the pipeline's store, and rebuilds ``records/all/teams`` from every
season's summary.

``fill_season`` and ``fill_seasons`` build past seasons' record files from
the tables the pipeline already stores (Parquet), without recomputing those
seasons (rollout step 2, R4.5).

A file that cannot be built from the data keeps its last copy, recorded as
``render-failed`` (``storage.Rendered``, F1.9); a store read or write that
fails is recorded with the file's path and raised. ``records/all/teams`` is
first written by ``fill_seasons``: until it exists a publish leaves it
alone, and from then on a season with no summary makes it a render failure.
"""

import zlib
from typing import Any, Dict, List, Optional

import orjson

import src.constants as constants
from src import failures
from src.data import trailing
from src.data.utils import objs_type
from src.db.models import Team
from src.failures import sentry
from src.google import site_store
from src.google.store_calls import read_tables, record, subject_of
from src.site.records_files import ALL_TEAMS, all_time_file, paths, season_files, summary_key

RECORDS_CACHE = "public, max-age=60"
SUMMARY_PREFIX = "state/records/"

# Summaries already read by this process, by season: (generation, summary).
# Each use lists the summaries first and reads again any whose generation
# changed, so another process's write is always seen.
_read: Dict[int, Any] = {}


def seasons() -> List[int]:
    """Every season with matches: 2002 to the current one, but 2021."""
    return [y for y in range(2002, constants.CURR_YEAR + 1) if y != 2021]


def _storage() -> Any:
    from src.google import storage  # storage imports src.site modules

    return storage


def _put(path: str, data: bytes) -> None:
    try:
        written = site_store.put_fixed(path, data, RECORDS_CACHE)
    except Exception:
        record("write-failed", path)
        raise
    if written:
        failures.count("files_written", 1)
        failures.count("bytes_written", len(data))


def _put_summary(year: int, data: bytes) -> None:
    import base64
    import hashlib

    key = summary_key(year)
    bucket = _storage()._bucket()
    try:
        live = bucket.get_blob(key)
        if live is not None and live.md5_hash == base64.b64encode(hashlib.md5(data).digest()).decode():
            return
        bucket.blob(key).upload_from_string(data, "application/octet-stream")
    except Exception:
        record("write-failed", key)
        raise


def _clear(paths_built: List[str]) -> None:
    if failures.in_run():
        for path in paths_built:
            failures.current().clear("render-failed", subject_of(path))


def _summaries() -> Dict[int, Dict[str, Any]]:
    """Every season's summary in the pipeline's store, by season."""
    bucket = _storage()._bucket()
    try:
        listed = list(bucket.list_blobs(prefix=SUMMARY_PREFIX))
    except Exception:
        record("read-failed", SUMMARY_PREFIX.rstrip("/"))
        raise
    out: Dict[int, Dict[str, Any]] = {}
    for blob in listed:
        year = int(blob.name[len(SUMMARY_PREFIX) :])
        held = _read.get(year)
        if held is None or held[0] != blob.generation:
            try:
                raw = bucket.blob(blob.name, generation=blob.generation).download_as_bytes()
            except Exception:
                record("read-failed", blob.name)
                raise
            held = (blob.generation, orjson.loads(zlib.decompress(raw)))
            _read[year] = held
        out[year] = held[1]
    return out


def _all_teams_started() -> bool:
    try:
        return _storage()._bucket().get_blob(ALL_TEAMS) is not None
    except Exception:
        record("read-failed", ALL_TEAMS)
        raise


class SeasonsMissing(Exception):
    """A season has no summary to build ``records/all/teams`` from."""


def publish_all_time(teams: Optional[List[Team]], fresh: Optional[Dict[int, Any]] = None) -> None:
    """Rebuild ``records/all/teams`` from every season's summary; ``fresh``:
    summaries this process has just built, which stand in for the stored
    ones of their seasons. ``teams``: the Team rows ``teams/all`` is built
    from (a current-season cycle's own); None reads them from the tables."""
    held = {**_summaries(), **(fresh or {})}
    by_num = {t.team: t for t in (teams if teams is not None else _read_teams())}

    def build() -> Any:
        missing = [y for y in seasons() if y not in held]
        if missing:
            raise SeasonsMissing(f"no team records for seasons {missing}")
        live = [y for y in held if trailing.is_live_year(y)]
        return all_time_file([held[y] for y in seasons()], by_num, live)

    out = _storage().Rendered(None)
    out.one(ALL_TEAMS, build)
    if ALL_TEAMS in out.files:
        _put(ALL_TEAMS, out.files[ALL_TEAMS])
        _clear([ALL_TEAMS])


def publish_records(
    objs: objs_type, teams: Optional[List[Team]], live: bool, all_time: bool = True
) -> None:
    """Write one season's record files and summary; then, when
    ``all_time`` and ``records/all/teams`` has been started, rebuild it.
    ``live``: the season is live, so its files carry their windows.
    ``teams``: as for ``publish_all_time``."""
    year = objs[0].year
    names = paths(year) + [summary_key(year)]
    out = _storage().Rendered(None)
    out.many(names, lambda: season_files(objs, live))
    fresh: Dict[int, Any] = {}
    if summary_key(year) in out.files:
        for path in paths(year):
            _put(path, out.files[path])
        _put_summary(year, out.files[summary_key(year)])
        fresh[year] = orjson.loads(zlib.decompress(out.files[summary_key(year)]))
        _clear(paths(year))
    if all_time and _all_teams_started():
        publish_all_time(teams, fresh)


# ------------------------------------------------------- filling past seasons


def read_season(year: int) -> objs_type:
    """A season's pipeline objects from the tables the pipeline stores
    (Parquet, through DuckDB); each read retried, then recorded and
    raised."""
    from src.db_duckdb import main as duck

    def table(name: str, read: Any) -> Any:
        return read_tables(f"parquet/{year}/{name}.parquet", read)

    year_obj = table("year", lambda: duck.get_year(year))
    if year_obj is None:
        record("read-failed", f"parquet/{year}/year.parquet")
        raise LookupError(f"the tables hold no year row for {year}")
    team_years = table("team_years", lambda: duck.get_team_years(year=year))
    events = table("events", lambda: duck.get_events(year=year))
    team_events = table("team_events", lambda: duck.get_team_events(year=year))
    matches = table("matches", lambda: duck.get_matches(year=year))
    return (
        year_obj,
        {ty.pk(): ty for ty in team_years},
        {e.pk(): e for e in events},
        {te.pk(): te for te in team_events},
        {m.pk(): m for m in matches},
        {},
    )


def _read_teams() -> List[Team]:
    from src.db_duckdb import main as duck

    return read_tables("teams/all", lambda: duck.get_teams())


def fill_season(year: int) -> None:
    """Rollout step 2, one season: its four record files and summary from
    the stored tables, without recomputing the season. Leaves
    ``records/all/teams`` to ``fill_seasons``. Runs as job-reprocess."""
    sentry.init()
    with failures.run("job-reprocess", long=True, season=year):
        publish_records(read_season(year), [], trailing.is_live_year(year), all_time=False)


def fill_seasons() -> None:
    """Rollout step 2, every season before the current one (the current
    season's files are written by its cycles), then ``records/all/teams``
    from every season's summary. Runs as job-reprocess."""
    sentry.init()
    with failures.run("job-reprocess", long=True):
        teams = _read_teams()
        for year in seasons():
            if year == constants.CURR_YEAR:
                continue
            publish_records(read_season(year), teams, trailing.is_live_year(year), all_time=False)
            print(f"RECORDS {year} filled")
        publish_all_time(teams)
        print("RECORDS all/teams filled")

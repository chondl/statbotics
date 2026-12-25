"""Writing the record files (R4.5 to R4.7).

The record files sit at fixed addresses, like ``home/…``: written with
``site_store.put_fixed`` (R2 first, skipped when unchanged), never through the
index or a season's year epoch, so writing them advances no epoch and
rewrites no other file of a past season (R4.6).

``publish_records`` runs wherever a season is published (src/data/main.py):
at every current-season and trailing cycle and at every recompute of a past
season (the daily sweep, ``reprocess_year``, window close). It writes the
season's five files, keeps the season's summary at ``state/records/{year}``
in the pipeline's store, and rebuilds the All time pair
(``records/all/teams``, ``records/all/teams_full``) from every season's
summary.

``fill_season`` and ``fill_seasons`` build past seasons' record files from
the tables the pipeline already stores (Parquet), without recomputing those
seasons (rollout step 2, R4.5).

A file that cannot be built from the data keeps its last copy, recorded as
``render-failed`` (``storage.Rendered``, F1.9); a store read or write that
fails is recorded with the file's path and raised.

The All time pair is first written by ``fill_seasons``, which first writes
the marker ``ALL_TIME_STARTED`` in the pipeline's store. A publish rebuilds
the pair when the marker exists, whether or not the pair's files are in
storage; a season with no summary is then a render failure. Before the
marker exists a publish leaves the pair alone. The marker, not the files,
tells the two apart, so a pair file absent after the fill is written again
(or its build fails, recorded) and never returns a publish to the skip.
"""

import zlib
from typing import Any, Dict, List, Optional

import orjson

import src.constants as constants
from src import clock, failures, settings
from src.data import trailing
from src.data.utils import objs_type
from src.db.models import Team
from src.failures import sentry
from src.google import site_store, state_objects
from src.google.store_calls import read_tables, record, subject_of
from src.site.records_files import (
    ALL_TIME_PATHS,
    EarlierSeasons,
    all_time_files,
    paths,
    season_files,
    summary_key,
)

RECORDS_CACHE = "public, max-age=60"
SUMMARY_PREFIX = "state/records/"
# Written once by fill_seasons; from then on every publish keeps the All
# time pair (outside SUMMARY_PREFIX, whose names are seasons).
ALL_TIME_STARTED = "state/records_all_time_started"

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
        state_objects.upload(bucket, key, data, "application/octet-stream")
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
        # The listing names each live generation (strongly consistent); the
        # download names it too, never a cached older copy (state_objects).
        try:
            state_objects.check_generation(blob.name, blob.generation)
            if held is None or held[0] != blob.generation:
                raw = state_objects.download_generation(bucket, blob.name, blob.generation)
        except Exception:
            record("read-failed", blob.name)
            raise
        if held is None or held[0] != blob.generation:
            held = (blob.generation, orjson.loads(zlib.decompress(raw)))
            _read[year] = held
        out[year] = held[1]
    return out


def all_time_started() -> bool:
    """Whether ``fill_seasons`` has started the All time pair: its marker
    is in the pipeline's store. The pair's own files are not asked."""
    try:
        return _storage()._bucket().get_blob(ALL_TIME_STARTED) is not None
    except Exception:
        record("read-failed", ALL_TIME_STARTED)
        raise


def _start_all_time() -> None:
    body = orjson.dumps({"started": clock.now().isoformat()})
    try:
        state_objects.upload(_storage()._bucket(), ALL_TIME_STARTED, body, "application/json")
    except Exception:
        record("write-failed", ALL_TIME_STARTED)
        raise


class SeasonsMissing(Exception):
    """A season has no summary to build the All time pair from."""


def publish_all_time(teams: Optional[List[Team]], fresh: Optional[Dict[int, Any]] = None) -> None:
    """Rebuild the All time pair from every season's summary; ``fresh``:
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
        return all_time_files([held[y] for y in seasons()], by_num, live)

    out = _storage().Rendered(None)
    out.many(ALL_TIME_PATHS, build)
    if all(p in out.files for p in ALL_TIME_PATHS):
        for path in ALL_TIME_PATHS:
            _put(path, out.files[path])
        _clear(ALL_TIME_PATHS)


def publish_records(
    objs: objs_type,
    teams: Optional[List[Team]],
    live: bool,
    earlier_seasons: EarlierSeasons,
    all_time: bool = True,
) -> None:
    """Write one season's record files and summary; then, when
    ``all_time`` and the All time pair has been started
    (``all_time_started``), rebuild it.
    ``live``: the season is live, so its files carry their windows.
    ``teams``: as for ``publish_all_time``. ``earlier_seasons``: the EPA
    seed the season was computed from (``season_files``)."""
    year = objs[0].year
    names = paths(year) + [summary_key(year)]
    out = _storage().Rendered(None)
    out.many(names, lambda: season_files(objs, live, earlier_seasons))
    fresh: Dict[int, Any] = {}
    if summary_key(year) in out.files:
        for path in paths(year):
            _put(path, out.files[path])
        _put_summary(year, out.files[summary_key(year)])
        fresh[year] = orjson.loads(zlib.decompress(out.files[summary_key(year)]))
        # Every name a failed build recorded, the summary's included.
        _clear(names)
    if all_time and all_time_started():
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


def read_earlier_seasons(year: int) -> EarlierSeasons:
    """The EPA seed of ``year`` from the stored tables: the team years of
    the four seasons before it, read as a recompute reads them
    (``src.data.main._read_epa_seed``)."""
    from src.data.main import _read_epa_seed  # src.data.main imports this module

    return _read_epa_seed(year)


def fill_season(year: int) -> None:
    """Rollout step 2, one season: its five record files and summary from
    the stored tables, without recomputing the season. Leaves the All time
    pair to ``fill_seasons``. Runs as job-reprocess. Refuses first while the watcher
    writes production's data (``settings.refuse_when_watcher_writes``)."""
    settings.refuse_when_watcher_writes("records_fill_season")
    sentry.init()
    with failures.run("job-reprocess", long=True, season=year):
        publish_records(
            read_season(year), [], trailing.is_live_year(year), read_earlier_seasons(year),
            all_time=False,
        )


def fill_seasons() -> None:
    """Rollout step 2, every season before the current one (the current
    season's files are written by its cycles), then the All time pair from
    every season's summary, after its marker (``ALL_TIME_STARTED``), so every
    later publish keeps the pair. Runs as job-reprocess. Refuses first while the watcher
    writes production's data (``settings.refuse_when_watcher_writes``)."""
    settings.refuse_when_watcher_writes("records_fill_seasons")
    sentry.init()
    with failures.run("job-reprocess", long=True):
        teams = _read_teams()
        for year in seasons():
            if year == constants.CURR_YEAR:
                continue
            publish_records(
                read_season(year), teams, trailing.is_live_year(year),
                read_earlier_seasons(year), all_time=False,
            )
            print(f"RECORDS {year} filled")
        _start_all_time()
        publish_all_time(teams)
        print("RECORDS all/teams filled")

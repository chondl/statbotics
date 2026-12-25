"""Writing the Events page's order files of every season but the current one
(design section 3, "Events order").

- ``team_to_events/{year}``: each team's events of the season, offseason
  ones included, in the current season's ``team_to_events`` shape
  (``{teams: {team: [event keys]}}``), for the step "events a followed team
  is registered at".
- ``event_places/{year}``: ``{places: {event key: [lat, lng]}}`` for the
  season's events the location table places (``site.event.coordinates``),
  for the step "Near you"; only for seasons from 2012
  (``locations.FIRST_PLACES_YEAR``). An event the table does not place is
  not in the map.

While the season is live (the trailing season inside its window) each file
carries ``unsettled``, the windows of every event of the season (rosters
change at offseason events too); a settled season's files carry none.

The files sit at fixed addresses, like the record files: written with
``site_store.put_fixed`` (R2 first, skipped when unchanged), never through
the index or a season's year epoch, so writing them advances no epoch and
rewrites no other file of a past season. ``publish_events_order`` runs at
every publish of a season (src/data/main.py): each trailing cycle, each
recompute of a past season (the daily sweep, ``reprocess_year``) and, after
its index write, window close. It runs at each current-season cycle too,
though the current season's page reads its own files (``team_to_events``
through the index, ``lat``/``lng`` on its events file): so the files exist,
with their windows, the moment the season becomes the trailing one at the
rollover, before the new build's first trailing cycle.

``fill_season`` and ``fill_seasons`` build past seasons' files from the
tables the pipeline already stores (Parquet), without recomputing those
seasons (``make fill-events-order``).

A file that cannot be built (a season from 2012 without its location table)
keeps its last copy, recorded as ``render-failed`` (``storage.Rendered``); a
store read or write that fails is recorded with the file's path and raised.
"""

from typing import Any, Dict, List

import src.constants as constants
from src import failures, settings
from src.data import trailing
from src.data.locations import FIRST_PLACES_YEAR, event_place, load_locations
from src.data.utils import objs_type
from src.failures import sentry
from src.google import site_store
from src.google.store_calls import read_tables, record, subject_of
from src.site.event import _read_team_to_events, coordinates
from src.site.freshness import season_windows

EVENTS_ORDER_CACHE = "public, max-age=60"


def team_to_events_path(year: int) -> str:
    return f"team_to_events/{year}"


def event_places_path(year: int) -> str:
    return f"event_places/{year}"


def paths(year: int) -> List[str]:
    """The season's files: ``event_places`` only from 2012."""
    out = [team_to_events_path(year)]
    if year >= FIRST_PLACES_YEAR:
        out.append(event_places_path(year))
    return out


def seasons() -> List[int]:
    """Every season with matches but the current one: 2002 to the previous
    season, but 2021."""
    return [y for y in range(2002, constants.CURR_YEAR) if y != 2021]


def _storage() -> Any:
    from src.google import storage  # storage imports src.site modules

    return storage


def team_to_events_file(objs: objs_type, live: bool) -> Dict[str, Any]:
    """Teams by number and each team's events by key, so the bytes do not
    depend on the order the objects were read in."""
    events = sorted(objs[2].values(), key=lambda e: e.key)
    team_events = sorted(objs[3].values(), key=lambda te: (te.team, te.event))
    out = _read_team_to_events(objs[0], events, team_events)
    if not live:
        del out["unsettled"]
    return out


class NoLocationTable(LookupError):
    """A season from 2012 has no location table: the table is code
    (backend/scripts/make_location_tables.py), so it was never made."""


def event_places_file(objs: objs_type, live: bool) -> Dict[str, Any]:
    year = objs[0].year
    loc = load_locations(year)
    if loc is None:
        raise NoLocationTable(f"no location table for {year}")
    places: Dict[str, List[float]] = {}
    for key in sorted(objs[2]):
        where = coordinates(lambda k: event_place(loc, k), key)
        if where["lat"] is not None and where["lng"] is not None:
            places[key] = [where["lat"], where["lng"]]
    out: Dict[str, Any] = {"places": places}
    if live:
        out["unsettled"] = season_windows(sorted(objs[2].values(), key=lambda e: e.key))
    return out


def _put(path: str, data: bytes) -> None:
    try:
        written = site_store.put_fixed(path, data, EVENTS_ORDER_CACHE)
    except Exception:
        record("write-failed", path)
        raise
    if written:
        failures.count("files_written", 1)
        failures.count("bytes_written", len(data))


def publish_events_order(objs: objs_type, live: bool) -> None:
    """Write one season's order files. ``live``: the season is live, so its
    files carry their windows."""
    year = objs[0].year
    out = _storage().Rendered(None)
    out.one(team_to_events_path(year), lambda: team_to_events_file(objs, live))
    if year >= FIRST_PLACES_YEAR:
        out.one(event_places_path(year), lambda: event_places_file(objs, live))
    for path in paths(year):
        if path in out.files:
            _put(path, out.files[path])
            if failures.in_run():
                failures.current().clear("render-failed", subject_of(path))


# ------------------------------------------------------- filling past seasons


def read_season(year: int) -> objs_type:
    """The parts of a season's pipeline objects the files are built from
    (year, events, team events), from the tables the pipeline stores; each
    read retried, then recorded and raised."""
    from src.db_duckdb import main as duck

    def table(name: str, read: Any) -> Any:
        return read_tables(f"parquet/{year}/{name}.parquet", read)

    year_obj = table("year", lambda: duck.get_year(year))
    if year_obj is None:
        record("read-failed", f"parquet/{year}/year.parquet")
        raise LookupError(f"the tables hold no year row for {year}")
    events = table("events", lambda: duck.get_events(year=year))
    team_events = table("team_events", lambda: duck.get_team_events(year=year))
    return (
        year_obj,
        {},
        {e.pk(): e for e in events},
        {te.pk(): te for te in team_events},
        {},
        {},
    )


def fill_season(year: int) -> None:
    """One season's order files from the stored tables, without
    recomputing the season. Runs as job-reprocess. Refuses first while the watcher
    writes production's data (``settings.refuse_when_watcher_writes``)."""
    settings.refuse_when_watcher_writes("events_order_fill_season")
    sentry.init()
    with failures.run("job-reprocess", long=True, season=year):
        publish_events_order(read_season(year), trailing.is_live_year(year))
        print(f"EVENTS ORDER {year} filled")


def fill_seasons() -> None:
    """Every season but the current one (whose files are its own, written by
    its cycles). Runs as job-reprocess. Refuses first while the watcher writes production's
    data (``settings.refuse_when_watcher_writes``)."""
    settings.refuse_when_watcher_writes("events_order_fill_seasons")
    sentry.init()
    with failures.run("job-reprocess", long=True):
        for year in seasons():
            publish_events_order(read_season(year), trailing.is_live_year(year))
            print(f"EVENTS ORDER {year} filled")

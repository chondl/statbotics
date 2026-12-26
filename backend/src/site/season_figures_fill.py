"""The fill of past seasons' season figures files (the season-file design, "The fill"):
``python -m src.site.season_figures_fill [--year YEAR] [--check-only]``, source
``job-season-figures-fill``, the Cloud Run job of ``make fill-season-figures``.

For each past season with matches (``seasons()``: the record files' seasons that are not
live, so 2002 to 2025 without 2021, and 2026 too once its trailing window has closed, Mon
2026-12-28 00:00 PT), from the tables the pipeline stores (year, team years, events, team
events), without recomputing the season:

1. **The check**: the season's normalised-EPA table (``agg.norm_epa_table_of``, built from
   the season teams' stored EPAs) must reproduce every stored ``norm_epa``, team years' and
   team events', applied and rounded as ``agg.process_year`` computes them. A season that
   fails is named, with up to ``SHOWN`` of its differing values, and is not written: the
   file would show values other than the season's other files, and ``hist/`` is never
   rewritten. Its remedy is a reprocess (``make reprocess-year``), which advances its epoch
   and writes the file with the rest of the season. Then the file's ``year`` must equal the
   ``year`` the season's event files under the epoch embed (``year_differs``, one event
   file read), since pages join the file with those files; a season that differs, or has no
   event file there, is named and not written, with the same remedy.
2. **The write**: ``hist/{epoch}/season_figures/{year}`` under the season's current year
   epoch (as ``year_epoch.publish_past_year`` resolves it), only where Google's storage holds
   no object of that name: a name no page has read, so no epoch moves and the index is not
   written. R2 is written first, then Google's storage, so a name Google holds is in R2
   too and a run stopped between the two writes both again. A file already there with
   other bytes stays; it passes when it shows what today's file would (the same ``year``,
   the same EPA quantiles and a table from which every stored ``norm_epa`` comes again:
   a file written by an earlier release's maths differs from today's computation in the
   table's last bits until the season is recomputed, `shows_the_same`), else the season
   fails, named.

``--check-only`` checks every season and writes nothing. Every season is checked (and,
passing, written) before the job fails, so one run names every season that fails; the run
then ends with ``SeasonsNotReproduced`` (``run-failed``), naming them.

3. **The marker** (a run over every past season, without ``--year``): once every past
   season passed, the run looks in the index (``manifest.json``) for each live season's
   season figures file and 11 team figures parts, which the season's first publish by the
   writers of the season-file design's ship 1 writes (nothing at the ship makes that publish
   happen). With all of them named, it writes ``FILLED_MARKER``,
   ``state/season_figures_filled``, to the site bucket (``no-store``), where the ship's check
   (``check_prepared.py``) reads it at the data address: from then on the check requires
   every season's season figures file and each live season's parts, as the declared list's
   ``until_marker`` says. A live season whose files the index does not name is named, with
   the command whose publish writes them, and the run ends with ``LiveSeasonsNotPublished``,
   writing no marker (a dry run says the same and writes nothing). The marker is written
   once all are there, as ``records_publish.fill_seasons`` writes the All time pair's.
"""

import argparse
import base64
import hashlib
import json
import sys
import zlib
from typing import Any, List, Optional, Tuple

import src.constants as constants
from src import clock, failures, settings
from src.constants import HIST_EPOCH
from src.data import trailing
from src.data.epa.agg import norm_epa_table_of
from src.data.utils import objs_type
from src.failures import sentry
from src.google import site_store, storage
from src.google.publish import Manifest, historical_key
from src.google.store_calls import read_tables, record
from src.google.year_path import effective_hist_epoch
from src.models.epa.unitless import norm_epa_from_table
from src.site import records_publish
from src.site.season_figures import season_figures, season_figures_path
from src.types.enums import EventType
from src.utils.utils import r

SOURCE = "job-season-figures-fill"
SHOWN = 5  # differing values printed per failing season
# In the site bucket (R2), at the data address as `state/season_figures_filled.bin`; the
# declared list's `until_marker` of both families names it.
FILLED_MARKER = "state/season_figures_filled"


class SeasonsNotReproduced(Exception):
    """Seasons whose stored normalised EPAs the table does not reproduce, or whose file under
    the epoch holds other bytes: none of them was written."""


class LiveSeasonsNotPublished(Exception):
    """Live seasons whose season figures file or team figures parts the index does not name
    yet: no marker was written."""


def seasons() -> List[int]:
    """Every past season with matches: the record files' seasons that are not live."""
    return [y for y in records_publish.seasons() if not trailing.is_live_year(y)]


def read_season(year: int) -> objs_type:
    """The parts of a season's pipeline objects the file and its check are built from (year,
    team years, events, team events), from the stored tables; each read retried, then
    recorded and raised."""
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
    return (
        year_obj,
        {ty.pk(): ty for ty in team_years},
        {e.pk(): e for e in events},
        {te.pk(): te for te in team_events},
        {},
        {},
    )


def check(objs: objs_type) -> Tuple[int, List[str]]:
    """(values checked, a line for each stored ``norm_epa`` the table does not reproduce)."""
    table = norm_epa_table_of(objs)
    differs: List[str] = []
    rows = [("team_year", f"{ty.team}", ty) for ty in objs[1].values()]
    rows += [("team_event", f"{te.event}:{te.team}", te) for te in objs[3].values()]
    for kind, name, x in rows:
        want = r(norm_epa_from_table(table, x.epa)) if table is not None else None
        if x.norm_epa != want:
            differs.append(f"{kind} {name} epa={x.epa!r} stored={x.norm_epa!r} table={want!r}")
    return len(rows), differs


def _epoch(bucket: Any, year: int) -> int:
    """The season's current year epoch, as ``year_epoch.publish_past_year`` resolves it."""
    try:
        manifest = storage.read_manifest(bucket) or Manifest()
    except storage.ManifestReadError:
        record("read-failed", "manifest.json")
        raise
    return max(effective_hist_epoch(manifest, year), HIST_EPOCH)


def _write(bucket: Any, key: str, data: bytes) -> None:
    try:
        site_store.mirror_put(key, data, storage.IMMUTABLE_CACHE)
        blob = bucket.blob(key)
        blob.cache_control = storage.IMMUTABLE_CACHE
        blob.upload_from_string(data, "application/octet-stream")
    except Exception:
        record("write-failed", key)
        raise
    failures.count("files_written", 1)
    failures.count("bytes_written", len(data))


def beside_event_key(objs: objs_type) -> str:
    """The event whose file under the epoch the season figures file's ``year`` is compared
    with: the first season event by key, else the first event (a season of offseason events
    alone)."""
    events = sorted(objs[2].values(), key=lambda e: e.key)
    if not events:
        raise LookupError(f"the tables hold no event for {objs[0].year}")
    season = [e for e in events if e.type != EventType.OFFSEASON]
    return (season or events)[0].key


def year_differs(bucket: Any, epoch: int, objs: objs_type, figures: Any) -> Optional[str]:
    """A line when the ``year`` the season figures file would carry is not the ``year`` the
    season's event files under the epoch embed (read from one of them,
    ``beside_event_key``), or when that event file is absent; None when they agree. A page
    joins the file with those event files, so a file rendered from newer tables than the
    event files (a season whose ``year`` row changed without its epoch moving) would show
    other values than the event files do."""
    key = historical_key(epoch, f"event/{beside_event_key(objs)}")
    try:
        blob = bucket.get_blob(key)
        raw = None if blob is None else blob.download_as_bytes()
    except Exception:
        record("read-failed", key)
        raise
    if raw is None:
        return f"no event file {key} under the season's epoch to compare its year with"
    embedded = json.loads(zlib.decompress(raw))["year"]
    built = json.loads(zlib.decompress(storage.compress(figures)))["year"]
    if embedded != built:
        fields = sorted(k for k in set(embedded) | set(built) if embedded.get(k) != built.get(k))
        return f"year differs from {key}'s in {', '.join(fields[:SHOWN])}"
    return None


def fill_one(year: int, check_only: bool) -> bool:
    """Check one season and, passing, write its file where absent; False when it fails."""
    say = f"season-figures-fill {year}"
    objs = read_season(year)
    n, differs = check(objs)
    print(f"{say} check: {n - len(differs)} of {n} stored values reproduced")
    for line in differs[:SHOWN]:
        print(f"{say} differs: {line}")
    if differs:
        print(f"{say} not written: {len(differs)} stored value(s) differ from the table; "
              f"make reprocess-year YEAR={year} writes the season again")
        return False
    bucket = storage._bucket()
    epoch = _epoch(bucket, year)
    figures = season_figures(objs)
    year_line = year_differs(bucket, epoch, objs, figures)
    if year_line is not None:
        print(f"{say} not written: {year_line}; make reprocess-year YEAR={year} writes the season again")
        return False
    if check_only:
        return True
    key = historical_key(epoch, season_figures_path(year))
    data = storage.compress(figures)
    try:
        held = bucket.get_blob(key)
    except Exception:
        record("read-failed", key)
        raise
    if held is None:
        _write(bucket, key, data)
        print(f"{say} written {key}")
        return True
    if held.md5_hash != base64.b64encode(hashlib.md5(data).digest()).decode("ascii"):
        try:
            present = json.loads(zlib.decompress(held.download_as_bytes()))
        except Exception:
            record("read-failed", key)
            raise
        if not shows_the_same(present, figures, objs):
            print(f"{say} present {key} differs from the file the tables give; left as it is")
            return False
        print(f"{say} present {key}, from an earlier release's maths: the same year and EPA quantiles, and its"
              " table gives every stored value; left as it is")
        return True
    print(f"{say} present {key}")
    return True


def shows_the_same(present: Any, figures: Any, objs: objs_type) -> bool:
    """Whether a file present under the epoch shows what today's file would: the same `year`,
    the same EPA quantiles and a table from which every stored `norm_epa` comes again, applied
    and rounded as pages apply it. A file written by an earlier release's maths differs from
    today's computation in the table's last bits (the table has been computed the same on
    every machine since Sat 2026-12-26) and stays until the season is recomputed, when its
    epoch advances (`year_epoch.publish_past_year`)."""
    built = json.loads(zlib.decompress(storage.compress(figures)))
    if present.get("year") != built["year"]:
        return False
    table, want = present.get("norm_epa"), built["norm_epa"]
    if (table is None) != (want is None):
        return False
    if table is None:
        return True
    if table.get("epa") != want["epa"] or len(table.get("norm") or []) != len(want["norm"]):
        return False
    rows = list(objs[1].values()) + list(objs[3].values())
    return all(x.norm_epa == r(norm_epa_from_table(table, x.epa)) for x in rows)


def live_seasons() -> List[int]:
    """The live seasons: the current one, and the trailing one while its window is open."""
    return [y for y in (constants.CURR_YEAR - 1, constants.CURR_YEAR) if trailing.is_live_year(y)]


def unpublished_live_files() -> List[Tuple[int, str]]:
    """(season, path) of each live season's season figures file and team figures part the
    index does not name."""
    bucket = storage._bucket()
    try:
        manifest = storage.read_manifest(bucket) or Manifest()
    except storage.ManifestReadError:
        record("read-failed", "manifest.json")
        raise
    out = []
    for y in live_seasons():
        for p in [season_figures_path(y)] + storage.team_figures_paths(y):
            if p not in manifest.blobs:
                out.append((y, p))
    return out


def mark_filled(years: List[int], check_only: bool) -> None:
    """The marker, once every live season's files are named by the index (module text,
    step 3); a dry run only says whether it would be written."""
    missing = unpublished_live_files()
    for y, p in missing:
        command = "make reprocess-curr-year" if y == constants.CURR_YEAR else f"make reprocess-year YEAR={y}"
        print(f"season-figures-fill {y} live: the index does not name {p}; {command} publishes it")
    if missing:
        raise LiveSeasonsNotPublished(
            f"live seasons not yet published with their season figures files: {sorted({y for y, _ in missing})}; "
            "no marker written")
    if check_only:
        print("season-figures-fill: every live season's files are named by the index")
        return
    body = storage.compress({"filled": clock.now().isoformat(), "seasons": years})
    try:
        site_store.mirror_put(FILLED_MARKER, body, "no-store")
    except Exception:
        record("write-failed", FILLED_MARKER)
        raise
    print(f"season-figures-fill: marker written {FILLED_MARKER}")


def fill(years: List[int], check_only: bool, whole: bool = False) -> None:
    """Every season of ``years``; raises ``SeasonsNotReproduced`` naming those that failed,
    after all were done. ``whole``: ``years`` is every past season, so the run ends with the
    marker (``mark_filled``)."""
    failed = [y for y in years if not fill_one(y, check_only)]
    if failed:
        raise SeasonsNotReproduced(f"seasons not written: {failed}")
    print(f"season-figures-fill: {len(years)} season(s) {'checked' if check_only else 'filled'}")
    if whole:
        mark_filled(years, check_only)


def main(argv: List[str]) -> int:
    """The job's entry. Refuses first while the watcher writes production's data
    (``settings.refuse_when_watcher_writes``), before its arguments are read."""
    settings.refuse_when_watcher_writes("season_figures_fill")
    parser = argparse.ArgumentParser(prog="python -m src.site.season_figures_fill")
    parser.add_argument("--year", type=int, default=None)
    parser.add_argument("--check-only", action="store_true")
    args = parser.parse_args(argv)
    years = seasons()
    if args.year is not None:
        if args.year not in years:
            parser.error(f"{args.year} is not a past season with matches (seasons: {years[0]} to "
                         f"{years[-1]} without 2021, a live season never)")
        years = [args.year]
    sentry.init()
    with failures.run(SOURCE, long=True, season=args.year):
        fill(years, args.check_only, whole=args.year is None)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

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
   and writes the file with the rest of the season.
2. **The write**: ``hist/{epoch}/season_figures/{year}`` under the season's current year
   epoch (as ``year_epoch.publish_past_year`` resolves it), only where Google's storage holds
   no object of that name: a name no page has read, so no epoch moves and the index is not
   written. R2 is written first, then Google's storage, so a name Google holds is in R2
   too and a run stopped between the two writes both again. A file already there with
   other bytes stays and fails the season, named.

``--check-only`` checks every season and writes nothing. Every season is checked (and,
passing, written) before the job fails, so one run names every season that fails; the run
then ends with ``SeasonsNotReproduced`` (``run-failed``), naming them.
"""

import argparse
import base64
import hashlib
import sys
from typing import Any, List, Tuple

from src import failures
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
from src.utils.utils import r

SOURCE = "job-season-figures-fill"
SHOWN = 5  # differing values printed per failing season


class SeasonsNotReproduced(Exception):
    """Seasons whose stored normalised EPAs the table does not reproduce, or whose file under
    the epoch holds other bytes: none of them was written."""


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
    if check_only:
        return True
    bucket = storage._bucket()
    key = historical_key(_epoch(bucket, year), season_figures_path(year))
    data = storage.compress(season_figures(objs))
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
        print(f"{say} present {key} differs from the file the tables give; left as it is")
        return False
    print(f"{say} present {key}")
    return True


def fill(years: List[int], check_only: bool) -> None:
    """Every season of ``years``; raises ``SeasonsNotReproduced`` naming those that failed,
    after all were done."""
    failed = [y for y in years if not fill_one(y, check_only)]
    if failed:
        raise SeasonsNotReproduced(f"seasons not written: {failed}")
    print(f"season-figures-fill: {len(years)} season(s) {'checked' if check_only else 'filled'}")


def main(argv: List[str]) -> int:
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
        fill(years, args.check_only)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

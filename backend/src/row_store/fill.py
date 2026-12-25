"""The fill (interfaces, section 6.5).

``python -m src.row_store.fill [--year YEAR] [--store main] [--check-only]``

Brings a row store to the pipeline tables, season by season: for each season the
pipeline's index names (or ``YEAR``), its rows from the tables (``rows_from_tables``
through ``with_boards``; the teams with the newest season), then ``send_season`` with
``previous`` the row store's own keys and no budget, then the last-sent record made
again from what the row store now holds, then the check. It runs as a Cloud Run job
inside ``failures.run("job-row-store-fill")``, with the scheduled jobs paused for its
length, so no publish of the service meets its publish.

It prints one line per table and season,
``row-store-fill {year} {table} upserts=… deletes=… count=… equal=yes|no``, and exits
1 when any table is not equal. ``--check-only`` sends nothing and prints the same lines
(the upserts and deletes a fill would send) from the row store's keys and check.
"""

import argparse
import sys
from typing import Dict, List, Optional, Tuple

from src import failures, settings
from src.db_duckdb import main as duck
from src.failures import sentry
from src.row_store import record
from src.row_store import rows as rs
from src.row_store import send as sd
from src.row_store.client import RowStoreClient

SOURCE = "job-row-store-fill"


def _season_tables(year: int, newest: int) -> Tuple[rs.Tables, Dict[str, Dict[str, str]], Optional[int]]:
    """The season's rows, each row's input digest (so the record the fill makes lets the
    next publish build only the rows whose inputs changed), and the generation of the
    table index they came from: rows, digests and generation all of one table directory
    (``duck.snapshot``)."""
    base, generation = duck.snapshot()
    objs = rs.objs_from_tables(year, base)
    teams = rs.teams_from_tables(base) if year == newest else None
    tables = rs.with_boards(year, objs, rs.build_rows(year, objs, teams))
    arrow = rs.arrow_from_tables(year, list(tables), base)
    _, digests, _ = sd.season_inputs(year, objs, teams, list(tables), arrow)
    return tables, digests, generation


def _owed(rows: Dict[str, rs.Row], held: Dict[str, str]) -> Dict[str, int]:
    return {
        "upserts": sum(1 for k, r in rows.items() if held.get(k) != r.h),
        "deletes": sum(1 for k in held if k not in rows),
    }


def fill_season(year: int, newest: int, client: RowStoreClient, store: str, check_only: bool) -> bool:
    """One season; whether every table is equal."""
    tables, digests, generation = _season_tables(year, newest)
    held = {t: client.keys(t, sd.season_of(t, year)) for t in tables}
    owed = {t: _owed(tables[t], held[t]) for t in tables}
    if not check_only:
        result = sd.send_season(
            year, tables, previous=lambda t, season: held[t], client=client, source=SOURCE, budget_s=None
        )
        sd.count_sent(result)
        if result.publish is None or not result.complete:
            raise RuntimeError(f"the fill of {year} sent with no budget and did not complete")
        for table, acked in result.acknowledged.items():
            now = dict(held[table])
            for k, h in acked.items():
                if h is None:
                    now.pop(k, None)
                else:
                    now[k] = h
            # A complete send: the row store holds every row built, each from its inputs.
            record.replace_record(
                store,
                table,
                sd.season_of(table, year),
                result.publish,
                now,
                {k: digests[table][k] for k in now},
                generation,
            )
        # Nothing of the season (and the teams, with the newest) is owed any more.
        ledger = record.read_owed(store)
        paid = {sd.owed_entry(t, year) for t in tables}
        if paid & set(ledger):
            record.write_owed(store, {k: v for k, v in ledger.items() if k not in paid})
    all_equal = True
    expected = sd.hashes(tables)
    for table in sd.TABLE_ORDER:
        if table not in tables:
            continue
        count, equal = sd.check_table(year, table, expected[table], client)
        all_equal = all_equal and equal
        print(
            f"row-store-fill {year} {table} upserts={owed[table]['upserts']} "
            f"deletes={owed[table]['deletes']} count={count} equal={'yes' if equal else 'no'}"
        )
    return all_equal


def fill(year: Optional[int], store: str, check_only: bool) -> bool:
    years = duck._years(duck._sync())
    newest = rs.newest_season()
    seasons: List[int] = years if year is None else [year]
    client = RowStoreClient(settings.required("ROW_STORE_URL"), settings.required("ROW_STORE_TOKEN"), store)
    results = []
    for y in seasons:
        results.append(fill_season(y, newest, client, store, check_only))
        if not sd.is_live_entry(str(y)):
            # As a publish of a season that is not live (`send.publish_rows`): what the step
            # holds of it goes, so the fill holds one past season at a time, not all 25.
            rs.forget_season(y)
            record.release_season(store, y)
    return all(results)


def main(argv: List[str]) -> int:
    """The job's entry. Refuses first while the watcher writes production's data
    (``settings.refuse_when_watcher_writes``), before its arguments are read."""
    settings.refuse_when_watcher_writes("row_store_fill")
    parser = argparse.ArgumentParser(prog="python -m src.row_store.fill")
    parser.add_argument("--year", type=int, default=None)
    parser.add_argument("--store", choices=("main", "replay"), default="main")
    parser.add_argument("--check-only", action="store_true")
    args = parser.parse_args(argv)
    sentry.init()
    with failures.run(SOURCE, long=True, season=args.year):
        equal = fill(args.year, args.store, args.check_only)
    return 0 if equal else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

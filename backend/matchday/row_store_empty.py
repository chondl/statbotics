"""The rehearsal's row store brought to its emptied records before the morning (the match-day
rehearsal's design, "The starting data and the empty state").

    python -m matchday.row_store_empty     # run as the fill job, after the setup, before the morning

The setup empties the rehearsal's buckets, the row store's last-sent records and ledger among
them, and copies the past seasons' tables; the row store itself keeps the previous run's rows.
The morning's first publishes then sent the current season against an absent record into a row
store already holding it, and every check answered `row-store-differs` (the short measurement,
Fri 2026-12-25). The fill reconciles a row store with its own keys, but only over seasons with
tables and only after the morning: before it the current season has none.

So this deletes from the row store `main` every row of each season from 2002 to the current one
that has no tables in the pipeline's index, and every team, against the row store's own keys,
with no budget, then checks each table empty. A season with tables (the past seasons the setup
copied) is left to the fill. It runs only in a rehearsal process, whose settings guard holds
`ROW_STORE_URL` to the rehearsal's own (`settings.rehearsal_problems`), and refuses when the
current season already has tables, which means the setup did not run before it. It prints one
line per table that held rows, `row-store-empty {year} {table} deleted=… count=…` (or
`row-store-empty teams …`), and a closing line.
"""

import sys
from typing import Dict, List

from src import failures, settings
from src.row_store import send as sd
from src.row_store.client import RowStoreClient

SOURCE = "job-row-store-fill"
STORE = "main"
FIRST_SEASON = 2002


def _seasons_with_tables() -> List[int]:
    from src.db_duckdb import main as duck

    return duck._years(duck._sync())


def _empty_season(client: RowStoreClient, year: int, tables: List[str]) -> bool:
    """Every row of ``tables`` for ``year`` deleted (the teams with the current season); whether
    each is empty after."""
    held: Dict[str, Dict[str, str]] = {t: client.keys(t, sd.season_of(t, year)) for t in tables}
    if any(held.values()):
        result = sd.send_season(
            year, {t: {} for t in tables}, previous=lambda t, season: held[t], client=client, source=SOURCE,
            budget_s=None,
        )
        if result.publish is None or not result.complete:
            raise RuntimeError(f"the deletes of {year} were sent with no budget and did not complete")
    empty = True
    for table in tables:
        count, equal = sd.check_table(year, table, {}, client)
        empty = empty and equal
        if held[table] or count:
            where = "teams" if table == "teams" else f"{year} {table}"
            print(f"row-store-empty {where} deleted={len(held[table])} count={count}")
    return empty


def empty() -> bool:
    import src.constants as constants

    curr = constants.CURR_YEAR
    with_tables = set(_seasons_with_tables())
    if curr in with_tables:
        raise SystemExit(f"row-store-empty: the current season {curr} already has tables: the setup did not run"
                         " before this step, so nothing is deleted")
    client = RowStoreClient(settings.required("ROW_STORE_URL"), settings.required("ROW_STORE_TOKEN"), STORE)
    seasons = [y for y in range(FIRST_SEASON, curr + 1) if y not in with_tables]
    results = []
    for year in seasons:
        tables = [t for t in sd.TABLE_ORDER if t != "teams" or year == curr]
        results.append(_empty_season(client, year, tables))
    print(f"row-store-empty: {len(seasons)} seasons without tables and the teams "
          f"{'empty' if all(results) else 'NOT empty'}; left to the fill: {sorted(with_tables)}")
    return all(results)


def main(argv: List[str]) -> int:
    if not settings.rehearsal():
        raise SystemExit("row-store-empty: deletes rows, so it runs only in a rehearsal process (none of "
                         f"{', '.join(settings.REHEARSAL_SETTINGS)} is set)")
    settings.refuse_outside_the_rehearsal()
    with failures.run(SOURCE, long=True):
        emptied = empty()
    return 0 if emptied else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

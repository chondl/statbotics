"""Write the API fixture's rows (server-on-Cloudflare interfaces, 9.1).

    PROD=False PYTHONPATH=backend python backend/scripts/make_fixture_rows.py \
        [--fixture backend/tests/data/api_fixture] [--out <fixture>/rows.jsonl]

Reads the fixture's Parquet tables (nothing outside the folder) and writes `rows.jsonl`:
a first line holding the `POST /publish` body, then one `POST /publish/{n}/rows` body a
line, as the publish step sends them (`with_boards(rows_from_tables(...))`), each
season's tables in the protocol's order, at most `--batch-rows` rows a line, then the
newest season's teams.

The fixture's seasons are those holding a `year` table; its newest season (2027) holds
the teams file alone, which the server reads for `/v3/teams`. The publish body's values
are those of the clock the fixture's answers were recorded at (`--now`, Sat 2026-03-07
18:00 UTC), so the file is the same at every run.
"""

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import List

from src.data import trailing
from src.db_duckdb import main as duck
from src.row_store import rows as rs
from src.row_store.client import dumps, rows_body
from src.row_store.send import TABLE_ORDER, publish_meta

FIXTURE = Path(__file__).resolve().parents[1] / "tests" / "data" / "api_fixture"
SOURCE = "fixture"


def lines(fixture: Path, batch_rows: int) -> List[str]:
    duck._sync = lambda: str(fixture)  # type: ignore[assignment]
    seasons = [y for y in duck._years(str(fixture)) if (fixture / "parquet" / str(y) / "year.parquet").exists()]
    out = [dumps({"source": SOURCE, **publish_meta()})]

    def add(table: str, table_rows: dict) -> None:
        ordered = [table_rows[k] for k in sorted(table_rows)]
        for start in range(0, len(ordered), batch_rows):
            out.append(dumps(rows_body(table, ordered[start : start + batch_rows], [])))

    for year in seasons:
        objs = rs.objs_from_tables(year)
        tables = rs.with_boards(year, objs, rs.build_rows(year, objs, None))
        for table in TABLE_ORDER:
            if table in tables:
                add(table, tables[table])
    add("teams", rs.teams_rows(rs.teams_from_tables()))
    return out


def main(argv: List[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--fixture", type=Path, default=FIXTURE)
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--batch-rows", type=int, default=500)
    parser.add_argument("--now", default="2026-03-07T18:00:00+00:00")
    args = parser.parse_args(argv)
    now = datetime.fromisoformat(args.now).astimezone(timezone.utc)
    window_open, sync = trailing.trailing_window_open, duck._sync
    trailing.trailing_window_open = lambda when=None: window_open(now)  # type: ignore[assignment]
    try:
        text = "\n".join(lines(args.fixture, args.batch_rows)) + "\n"
    finally:
        trailing.trailing_window_open = window_open  # type: ignore[assignment]
        duck._sync = sync  # type: ignore[assignment]
    out = args.out or args.fixture / "rows.jsonl"
    out.write_text(text, encoding="utf-8")
    print(f"{out}: {text.count(chr(10))} lines, {len(text.encode('utf-8')):,} bytes")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

"""Write the API fixture's rows (server-on-Cloudflare interfaces, 9.1).

    PROD=False PYTHONPATH=backend python backend/scripts/make_fixture_rows.py \
        [--fixture backend/tests/data/api_fixture] [--out <fixture>/rows.jsonl.gz.base64]

Reads the fixture's Parquet tables (nothing outside the folder) and writes the rows'
lines, kept gzipped as base64 text (`rows.jsonl.gz.base64`, see `pack`):
a first line holding the `POST /publish` body, then one `POST /publish/{n}/rows` body a
line, as the publish step sends them (`with_boards(rows_from_tables(...))`), each
season's tables in the protocol's order, at most `--batch-rows` rows a line, then the
newest season's teams.

The fixture's seasons are those holding a `year` table; its newest season (2027) also
holds the teams file, which the server reads for `/v3/teams`. The publish body's values
are those of the clock the fixture's answers were recorded at (`--now`, Sat 2026-03-07
18:00 UTC), so the file is the same at every run.
"""

import argparse
import base64
import gzip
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
ROWS_NAME = "rows.jsonl.gz.base64"
# The clock the fixture's answers were recorded at (test_api_answers_recorded.py).
NOW = "2026-03-07T18:00:00+00:00"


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


def make_text(fixture: Path = FIXTURE, batch_rows: int = 500, now_iso: str = NOW) -> str:
    """The rows' lines over the fixture, with the trailing window as the code decides it
    at the fixture's clock."""
    now = datetime.fromisoformat(now_iso).astimezone(timezone.utc)
    # The trailing window as the code's rule decides it at the clock, as the answers were
    # recorded (test_api_answers_recorded.py; the backend suite holds the window closed).
    window_open, sync = trailing.trailing_window_open, duck._sync
    trailing.trailing_window_open = lambda when=None: trailing._window_open_at(now)  # type: ignore[assignment]
    try:
        return "\n".join(lines(fixture, batch_rows)) + "\n"
    finally:
        trailing.trailing_window_open = window_open  # type: ignore[assignment]
        duck._sync = sync  # type: ignore[assignment]


def main(argv: List[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--fixture", type=Path, default=FIXTURE)
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--batch-rows", type=int, default=500)
    parser.add_argument("--now", default=NOW)
    args = parser.parse_args(argv)
    text = make_text(args.fixture, args.batch_rows, args.now)
    out = args.out or args.fixture / ROWS_NAME
    out.write_bytes(pack(text))
    print(f"{out}: {text.count(chr(10))} lines, {len(text.encode('utf-8')):,} bytes before packing")
    return 0


def pack(text: str) -> bytes:
    """The lines gzipped (no time stamp, so every run makes the same bytes) as base64 text
    in lines of 76 characters, as `answers.jsonl.gz.base64` is kept: about 21 MB as plain
    text, more than the Worker's test runtime takes as one module."""
    return base64.encodebytes(gzip.compress(text.encode("utf-8"), compresslevel=9, mtime=0))


def unpack(data: bytes) -> str:
    return gzip.decompress(base64.decodebytes(data)).decode("utf-8")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

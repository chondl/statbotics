# Engine comparison: DuckDB over Parquet against a SQLite file of stored answers

Measured Wed 2026-12-16 in the late afternoon PT (the scripts date from 16:45 and 16:48 PT) on
an aarch64 Linux machine, single thread, each query producing the JSON answer as text. Part of
[the research behind the server-on-Cloudflare design](README.md). The scripts are
[scripts/engines.py](scripts/engines.py) and [scripts/engines2.py](scripts/engines2.py).

## What was compared

- **DuckDB over Parquet**: the 150 live Parquet files of Wed 12-16 (the set described in
  [containers, first attempt](containers-first-attempt.md)), read with `read_parquet` (one
  season's file, or a glob over every season with `union_by_name=true`), as the server as built
  reads them ([the server as built](server-as-built.md), section 3). `SET threads=1`. Each
  result is turned into Python rows and serialised with `json.dumps`.
- **SQLite**: the local SQLite file of [the API from a SQLite row store](api-from-sqlite-store.md)
  (every scalar column plus each row's finished JSON answer in `body`, 1.50 GB), opened read-only
  with Python's built-in `sqlite3`. The answer is the stored `body` texts joined into a JSON
  array. Indexes on `matches`: `key`, `year`, `event` and the six team columns; on
  `team_years`: `year`, `team`, `epa`. **`time` and `red_score` are not indexed.**
- Two forms of the SQLite query: **selecting the stored answer directly** (`SELECT body … ORDER
  BY … LIMIT 1000 OFFSET n`), and **sorting row ids first, then fetching the answers**
  (`SELECT body FROM (SELECT rid … ORDER BY … LIMIT 1000 OFFSET n) JOIN matches USING rid`).
- Samples: 30 a row in the first script (10 for the all-season sorts), 20 a row in the second
  (8 for the all-season sorts). Offsets random, seeded.

## Results

Medians in ms, single thread, each producing the JSON answer:

| Request | DuckDB over Parquet | SQLite, stored answer selected directly | SQLite, row ids sorted first, then answers fetched |
|---|---|---|---|
| One match by key (2026) | 17.9 | 0.0 | |
| One team's team_years, all seasons | 138.8 | 0.0 | |
| 1,000 matches of 2026 by time | 97.0 | 765.3 | 137.1 |
| 1,000 matches, all seasons, by time | 1,364.9 | 12,918.7 | 239.1 |
| 1,000 matches, all seasons, by `red_score` | not measured | not measured | 1,130.3 |
| 100 team_years of 2026 by EPA | 49.0 | 5.0 | |

A median of 0.0 is under 0.05 ms.

**Caveat:** the DuckDB side serialised larger rows for the team tables than the stored answers
SQLite returns, so the team_years pair is not exact.

## Reading

- For one row or one team's rows, SQLite returning a stored answer does no work beyond the
  index lookup; DuckDB scans the Parquet and builds the rows each time.
- Selecting `body` directly in a sort drags each row's whole answer through the sorter: 765 ms
  for a season's bulk page and 12.9 s across all seasons, slower than DuckDB.
- Sorting row ids first and fetching only the 1,000 answers after brings SQLite to 137 ms for a
  season and 239 ms across all seasons by `time`, and 1,130 ms by `red_score`, both columns
  without an index.

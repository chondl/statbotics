# The public API from a SQLite row store

Measured Wed 12-16 11:07 to 12:04 PT from an aarch64 Linux machine on a home cable connection
in California. Part of [the research behind the server-on-Cloudflare design](README.md).
The row store measured here is a **SQLite-backed Durable Object** (Cloudflare's unit of code
with its own storage), loaded with the real tables and read through a test Worker
(`spike-statbotics-sqlite`) in the API Worker's role. **D1 was not measured**: it needs the
permission **Account D1 Edit**, which this run did not use.

## Short answer

- **Yes, the row store meets a 2 s 99th percentile for reads**, client-measured, 50
  samples a shape: ordinary requests 83 to 230 ms (median 50 to 72); bulk pages 556 ms
  (matches, 5.8 MB) and 285 ms (team events); worst case (all-season sort of matches on an
  unindexed column, offset 200,000) 1.6 s, no margin. Burst of 33 bulk pages (151 MB): last
  answer 1.9 to 3.1 s at the client, 1.2 to 2.1 s inside Cloudflare, none failed.
- **It fails as built in two ways, both design, not SQLite speed:** (1) a season republished
  in one transaction blocks every reader (2026's matches: 11.2 s, a reader waited 11.0 s;
  no reader saw a half-loaded season); fix with a version flip and small transactions
  (Q2). (2) One first request after idle took 6.8 s; seven others took 0.26 to 0.97 s; cause
  unknown, both slow ones followed a big write (Q5).
- **A whole-season republish costs about $0.35** (347,000 rows written for 2026, indexes
  included, $1.00 per million, D1 and Durable Objects alike): about $100 a day at one every
  5 minutes. The pipeline must write only changed rows. Reads cost $0 at 1 million a month.
- **Answer comparison:** 17 of 20 real requests byte-identical; the rest are a fault in the test
  Worker (fixed) and two row orders that DuckDB does not define (Q4).
- **Unproven:** all of D1; clients far from LAX, where the row store lives; latency while
  the pipeline writes (measured later in [changed rows per publish](changed-rows-per-publish.md));
  cold-start frequency at real traffic.

## Q1. Data

Measured from the 150 live Parquet files named by `manifest.json` (Wed 12-16 11:08 PT). The
`teams` route reads only the newest season's file (2027), so only that file is loaded.

| Table | Rows, all seasons | Rows 2026 | Parquet bytes | API JSON bytes (sum of `body`) | Avg `body` | Scalar columns |
|---|---|---|---|---|---|---|
| team_years | 59,973 | 3,835 | 146,842,483 | 49,980,030 | 833 | 56 |
| events | 3,091 | 341 | 1,152,467 | 2,517,262 | 814 | 39 |
| team_events | 120,519 | 11,775 | 9,019,149 | 116,785,227 | 969 | 54 |
| matches | 241,088 | 24,341 | 242,089,264 | 1,024,077,610 | 4,247 | 78 |
| teams | 237,279 (8,528 in 2027) | 9,602 | 7,514,405 | 2,880,169 (2027) | 337 | 20 |
| year | 24 (2027 has none) | 1 | 756,374 | 29,250 | 1,218 | **117** |

SQLite size (measured):

| Form | Size | Against 10 GB |
|---|---|---|
| Filter columns + `body` (local SQLite, after VACUUM) | 1.33 GB | 13% |
| Every scalar column + `body` (local SQLite, after VACUUM) | 1.50 GB | 15% |
| Every scalar column + `body`, in the row store (`databaseSize`, no VACUUM) | 1.75 GB | 17% |

Columns: 100 per table is the limit for both D1 and Durable Objects (read from
https://developers.cloudflare.com/d1/platform/limits/ and
https://developers.cloudflare.com/durable-objects/platform/limits/). Every table but `year`
fits with **every** scalar column as a real column plus `rid` and `body` (matches: 80
columns), so `metric` can name any column with plain SQL. **`year` has 117 scalar columns**:
it keeps `year` as a column and the rest in one JSON column `cols`, and its `metric` sort is
`json_extract(cols, '$.' || metric)` over 24 rows. With only filter columns + `body`,
`metric` could name only the filter columns, since the answer JSON renames and nests the
columns (`epa` becomes `epa.total_points`). The largest row, a match, is about 4 to 6 KB.

## Q2. Loading, republishing, cost

Measured, row store, through the test Worker in batched POSTs of at most 20 MB (rows inserted
one statement each inside `transactionSync`). Uploads went from the home cable connection, so
the times include its upload speed (matches are 1.3 GB of JSON).

| Load | When (PT) | Rows | Rows written (`rowsWritten`) | POSTs | Time |
|---|---|---|---|---|---|
| Everything once | Wed 12-16 11:19:39 to 11:25:52 | 433,223 | 3,159,201 | 175 | 373 s |
| of which matches | | 241,088 | 2,410,880 (10 per row: table + 9 indexes) | 75 | 305 s |
| 2026 into staging tables (no indexes) | Wed 12-16 11:31:40 | 40,292 | 40,292 | 12 | 22.4 s |
| Swap staging into the live tables, 4 transactions | Wed 12-16 11:32:11 | | deletes 40,292 + inserts 306,873 | 4 | 14.6 s (matches alone 11.2 s) |
| Repeat: staging, then swap | Wed 12-16 11:58:31 | 40,292 | same | 12 + 4 | 28.1 s, then 14.3 s (matches 11.4 s) |

The republish of 2026 rewrites about 40,300 rows (3,835 team years, 341 events, 11,775 team
events, 24,341 matches). Rows written per republish, by method:

| Method | Rows written | List price |
|---|---|---|
| Delete the season, insert it again (measured counts from the swap) | about 347,000 | $0.35 |
| Staging tables then swap (measured, as run) | about 428,000 | $0.43 |
| Everything once (measured) | 3,159,201 | $3.16 |

Prices read from documentation: D1 and Durable Object SQLite both $1.00 per million rows
written beyond 50 million a month, $0.001 per million rows read beyond 25 billion, 5 GB
included (D1 $0.75, Durable Objects $0.20 per GB-month beyond). D1 counts an index as one
more row written. https://developers.cloudflare.com/d1/platform/pricing/,
https://developers.cloudflare.com/durable-objects/platform/pricing/. The 50 million
included covers about 145 whole-season republishes a month.

D1 load: not measured. Documentation: `wrangler d1 execute --file` uploads the file (up to
5 GB) to R2 and imports it; a query or `batch()` runs at most 30 s. The conversion script
writes the D1 import files (multi-row INSERTs under the 100 KB statement limit).

**Half-loaded season and the atomic swap.** Measured: a reader loop requesting one 2026
event's matches every ~90 ms during the swap always saw 94 rows (118 requests), never a
partial season, because `transactionSync` is atomic. But the row store is single
threaded: readers waited 0.7 s, 1.9 s and **11.0 s** behind the four swap transactions.
The simplest swap that keeps readers fast: give each row a `version`, insert the new
season under a new version in small transactions (each a few hundred ms), flip one row
`live_version(table, year)` in one tiny transaction, then delete the old version in small
transactions. Queries add `AND version = (live version)`. Not measured. On D1 the same
holds: a `batch()` is one transaction, and the database runs one query at a time.

## Q3. Query latency

Row store, Wed 12-16 11:28:15 to 11:29:50 PT, shapes interleaved, one request at a time,
50 samples each (so the 99th percentile is the second-largest sample and the max the
largest). **Client** = the measuring machine, request to last byte. **Worker→row store** =
measured inside the test Worker, from the call to the row store to the last byte of its answer
(query, building the JSON, and transfer; a Worker's clock does not advance during pure CPU
work, so query and building cannot be timed apart inside it). `cf-ray` location: LAX for
every request but one (SJC); the row store's own outbound trace says `colo=LAX`.

| Shape | Client ms med / 90 / 99 / max | Worker→row store ms med / 90 / 99 / max | Bytes | Rows read |
|---|---|---|---|---|
| a. `/v3/team_year/254/2026` | 55 / 65 / 230 / 230 | 13 / 21 / 24 / 24 | 1,088 | 23 |
| a. `/v3/match/2026flwp_qm33` | 50 / 74 / 83 / 83 | 12 / 24 / 40 / 40 | 5,828 | 1 |
| b. `/v3/team_years?team=254` | 54 / 68 / 100 / 100 | 12 / 22 / 59 / 59 | 18,178 | 73 |
| b. `/v3/team_events?team=254&year=2026` | 69 / 85 / 102 / 102 | 28 / 39 / 48 / 48 | 9,228 | 11,792 |
| c. `/v3/matches?year=2026&limit=1000&offset=N`, N 0, 8000, 16000, 24000 (last) | 212 / 376 / 556 / 556 | 74 / 238 / 409 / 409 | 5.8 MB (last page 1.97 MB) | 3,000 to 25,023 |
| c. `/v3/team_events?year=2026&limit=1000&offset=N`, N 0, 5000, 11000 (last) | 98 / 172 / 285 / 285 | 30 / 76 / 214 / 214 | 0.9 to 1.1 MB | 3,000 to 13,326 |
| d. `/v3/team_years?year=2026&metric=epa&ascending=false&limit=100` | 72 / 88 / 107 / 107 | 22 / 42 / 59 / 59 | 103,996 | 7,771 |
| d. `/v3/team_years?metric=auto_epa&ascending=false&limit=1000&offset=30000` (all seasons, unindexed) | 202 / 264 / 289 / 289 | 123 / 190 / 216 / 216 | 959,448 | 98,050 |
| d. `/v3/matches?metric=red_score&ascending=false&limit=1000&offset=200000` (all seasons, unindexed, worst) | 943 / 1,335 / 1,588 / 1,588 | 822 / 1,198 / 1,441 / 1,441 | 3,630,013 | 483,176 |

Per-page medians (client / Worker→row store, ms): matches offset 0 210/72, 8000 228/77, 16000
220/82, 24000 (last) 127/36; team events offset 0 99/30, 5000 105/33, 11000 (last) 87/26.

**e. The burst**, 25 matches bulk pages + 8 team-events bulk pages of 2026 at the same moment,
151 MB of JSON, 5 repeats each way, every answer 200:

| Where measured | Time to last answer, ms |
|---|---|
| Client (Wed 12-16 11:30 PT) | 3,076, 1,895, 2,610, 3,022, 2,682 |
| Inside Cloudflare (test Worker fires 33 calls to the row store; Wed 12-16 11:31 PT) | 1,566 (first after a deploy), 2,111, 1,176, 1,323, 1,641, 1,510 |

Inside Cloudflare the first of the 33 answers completes after 0.9 to 1.5 s: the single
thread builds the pages one after another. D1 also runs queries one at a time
(documentation), with an "overloaded" error if the queue grows; not measured.

**CPU** (measured, `wrangler tail`, which sampled 202 of about 900 events): a matches bulk
page costs the row store 26 ms CPU median (36 max, wall 65 ms median) and the test Worker
5 ms (8 max); a team-events bulk page 7 ms and 1 ms; one row 0 to 1 ms; the worst sort 769 ms
median (1,197 max).

**Cost of reads at 1 million requests a month** (list prices above; the mix of the 30 days
to Tue 12-15 from [the API latency report](../2026-12-15-api-latency/api-latency.md): matches
41%, team years 38%, team events 20%). Upper bound if every request were the heaviest
ordinary page measured (matches 25,023, team years 7,771, team events 13,326 rows read): about
16 billion rows read a month, inside the 25 billion included: **$0**. Durable Object requests:
1 million included, then $0.15 per million. Duration: one object busy all month is 0.125 GB ×
2.6 million s = 324,000 GB-s, inside the 400,000 included. Storage 1.75 GB, inside 5 GB. Reads
cost nothing beyond the Workers Paid plan; writes (Q2) are the cost.

## Q4. Answer comparison

Measured Wed 12-16 11:26 PT, live API then the test Worker, one request at a time (20
requests, plus 2 to examine the differences). Comparison: bytes first, then parsed JSON.

| Request | Result |
|---|---|
| `/v3/team_year/254/2026`, `/v3/match/2026flwp_qm33`, `/v3/team_years?team=254`, `/v3/team_events?team=254&year=2026`, `/v3/matches?year=2026&limit=1000&offset=24000` (1.97 MB), `/v3/team_events?year=2026&limit=1000&offset=11000`, `/v3/team_years?year=2026&metric=epa&ascending=false&limit=100`, `/v3/event/2026caasv`, `/v3/events?year=2026&district=norcal`, `/v3/team/254`, `/v3/teams?state=CA&limit=20`, `/v3/year/2026`, `/v3/years?metric=score_mean&ascending=false&limit=5`, `/v3/matches?team=254&year=2026` (679 KB), `/v3/team_years?year=2002&limit=5`, `/v3/team_year/99999/2026` (404), `/v3/team_years?year=2026&metric=nope` (400) | all 17 byte-identical |
| `/v3/team_years?metric=auto_epa&ascending=false&limit=50&offset=30000` | differs: **ties**. Same sort values in the same sequence (3.25, 3.25, 3.24 × 48); 37 of 50 rows in common, each identical. DuckDB's order among equal values is not defined; the test Worker breaks ties by Parquet order |
| `/v3/team_events?year=2026&district=socal&limit=50` | differs: **order**. Live starts at team 3255, the test Worker at 10147 (Parquet order, which sorts the key `team_event` as text). DuckDB's `IN (subquery)` returns another order than the file's, so the live page depends on DuckDB's plan |
| `/v3/matches?event=2026flwp&elim=true` | the test Worker answered `[]`: a Durable Object stores a bound JS boolean as the text `'true'`. Fixed (stored as 1/0); then 15 rows, the same count and first key as live; bytes not compared again |

The answers' JSON was built by the repository's own `from_row(...).to_dict()` and serialised
as FastAPI 0.101 does (compact separators, `ensure_ascii=False`, NaN and infinity as `null`).

Seen in the Python that a port must reproduce or decide on:

- FastAPI's 422 bodies for bad parameters (`detail` lists with `type`, `loc`, `msg`, `input`,
  `url`) and its bool parsing (`true/1/yes/on`…); bounds `year` 2002 to `CURR_YEAR`, `team`
  below 100,000, `limit` 1 to 1000, `offset` up to 10^9. The test Worker reproduces only the
  404 and 400 bodies exactly.
- `limit` defaults to 1000. Without `ascending`, a `metric` sort is **descending**
  (`"ASC" if ascending else "DESC"`), though the docs say ascending. `metric` adds
  `IS NOT NULL`.
- Row order without `metric` is DuckDB's: the Parquet order (each table sorted by its `pk()`
  string, so team 10147 comes before 254) except where a subquery reorders it (district
  filters on team events and matches); ties in a `metric` sort have no defined order.
- `norcal`/`socal`: a `ca_half` column on teams, team years and events; through the events
  table for team events and matches (and `/v3/matches` takes any `district` that way).
- `active` on `/v3/teams`, which reads only the newest season's file (2027: 8,528 teams).
  2027 has no `year` file, so `/v3/year/2027` raises `TableMissing` (from the code).
- The 2-minute answer cache (`alru_cache`); CORS `*`; `/docs` and `/openapi.json` are
  generated by FastAPI, so a Worker would serve an exported copy.

## Q5. Surprises and what would change the design

1. **Republish blocks readers** (Q2): 11.2 s for one transaction over 2026's matches. Write
   in small transactions and flip a version.
2. **First request after idle** (measured, `/v3/team_year/254/2026`, client ms, with
   Worker→row store ms in brackets):

   | When (PT, Wed 12-16) | Idle before | First request | Second request |
   |---|---|---|---|
   | 11:36:38, 4 min after the 2026 swap | 3.5 min | **6,804 (6,560)** | 114 (32) |
   | 11:38:01 | 1 min | 280 (76) | 103 (22) |
   | 11:40:01 | 2 min | 349 (85) | 71 (25) |
   | 11:43:02 | 3 min | 294 (122) | 79 (41) |
   | 11:48:02 | 5 min | 282 (75) | 64 (33) |
   | 11:58:03 | 10 min | 329 (94) | 77 (13) |
   | 11:59:14, right after a second 2026 republish | 0 | 259 (18) | 95 (25) |
   | 12:02:45, 3.5 min after that republish | 3.5 min | 966 (278) | 405 (180) |

   An idle row store costs about 200 to 300 ms on its first request. The 6.8 s did not
   repeat; the two slow cases both followed a large write, so the row store's restart after
   big writes is the first suspect. Not explained; needs more samples before relying on it
   (followed up in [changed rows per publish](changed-rows-per-publish.md), Q3).

3. **Rows written make a whole-season rewrite cost about $0.35** (Q2); 9 indexes on matches
   make each match row 10 rows written. Write only changed rows, and keep the indexes few.
4. **A matches bulk page is 5.8 MB of JSON**, live and test Worker alike; the burst moves
   151 MB. The row store's time is mostly copying `body` text (26 ms CPU a page).
5. **A JS boolean bound in a Durable Object's `sql.exec` is stored as the text `'true'`.**
6. **No statistics for the planner**: `team=254&year=2026` used the `year` index and read
   11,792 rows for 4. A composite index `(team, year)` or `ANALYZE` fixes it.
7. **`OFFSET` reads every skipped row** (25,023 rows for the last matches page). Since a
   season's rows have contiguous `rid`s, a page can be a `rid` range: 1,000 rows read.
8. **Location**: the row store was created in LAX by the first request and stays
   there; a client in Europe pays the round trip to Los Angeles. D1 read replication
   (documentation: replicas in six regions, needs the Sessions API) addresses that for D1
   only; https://developers.cloudflare.com/d1/best-practices/read-replication/.
9. **Limits not hit**: 100 KB statement, 100 bound parameters, 2 MB / 8 MB row, 30 s CPU
   (the test Worker set 300 s and the account accepted it: Workers Paid).

## Test setup

The measurement scripts, the test Worker's source and the raw results are not kept in the
repository; the conversion from Parquet to SQLite and to the row store's row files takes
about 2.5 minutes. The test Worker `spike-statbotics-sqlite` (with the Durable Object class
`Store`, one object `main` holding 1.75 GB) was a test resource with no route and no custom
domain, removed after the work.

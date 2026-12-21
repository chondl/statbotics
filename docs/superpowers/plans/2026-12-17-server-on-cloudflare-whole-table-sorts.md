# Sorts that read a whole table in the row store: findings

Written Mon 2026-12-21 (Pacific). It records which public requests make the row store read a
whole table, why such a read takes about 20 s the first time, what each way of fixing it costs,
and the choice left to the owner. The figures come from three sources:

- the run lines and test-address measurements of the live release `e001f18dfab9`, Sun 12-20
  22:02 PT to Mon 12-21 00:22 PT, of which ten requests were sent for this document between
  Mon 12-21 00:20:52 and 00:22:43 PT;
- a local copy of the row store's big tables, measured with SQLite on an aarch64 Linux
  machine on Mon 12-21 ("How the local copy was made", below);
- the cost tables of [the design](../specs/2026-12-16-server-on-cloudflare-design.md#cost-through-the-year).

Nothing was changed or deployed.

## Terms

- **API Worker** and **row store**: as in
  [the design](../specs/2026-12-16-server-on-cloudflare-design.md#terms). The API Worker answers
  the public API, and the row store is the SQLite database in a Durable Object that it reads,
  which runs one call at a time.
- **Test address**: `api-test-statbotics.popcornpenguins.com`, where the API Worker answers
  from the row store before the cutover. **Primary API address**:
  `api-statbotics.popcornpenguins.com`. **Legacy API address**:
  `api-statbotics.iterativerefinement.com`. Before the cutover, both are answered by the server.
- **The live release**: the build deployed while this was measured, commit `e001f18dfab9`.
- **The rig**: the project's own test and deploy scripts under `docs/superpowers/rig`. **The
  synthetic test** is the rig's run of real and made-up requests against the test address
  ([the synthetic test](2026-12-17-server-on-cloudflare-synthetic-test.md)). A **synthetic
  line** is one request of that run, such as line 462.
- **`rid`, `k`, `ord`, `h`**: columns every table of the row store holds. `rid` is the row's
  number (SQLite's row id), `k` its key, `ord` the server's order (season, then key) and `h`
  its hash.
- **Side index**: the row store's own table that maps a filter value (a team, a state, …) to
  the rows holding it
  ([burst findings](2026-12-17-server-on-cloudflare-burst-findings.md#the-row-stores-filters)).
- **Replay slice**: part of a recorded match day, replayed publish by publish into a second row
  store, `replay`, to count its writes.
- **Page**: SQLite's unit of storage, 4,096 bytes. A row too long for one page keeps its first
  part on a **leaf page** of the table and the rest on **overflow pages**.
- **Cold** and **warm**: a page is cold when the row store must fetch it from Cloudflare's
  storage, and warm when it is already held in memory.
- **Stored answer**: a row's finished JSON answer, the column `body`.
- **Large JSON columns**: the matches columns `board_rows` (the Records boards' rows, about
  4.2 KB for a 2026 match), `pre_epas` and `epas` (about 2.2 KB each).
- **Whole-table read**: a request that makes SQLite visit every row of a table.
  **Whole-table sort**: a list request with `metric` that no filter narrows, which is the
  common case of a whole-table read.
- **Rows read** and **rows written**: Cloudflare's billed counts. **Rows read** is the API
  Worker's `x-row-store-rows-read` header.
- **Copy step** and **read step**: one call's share of a longer job, after which the calls
  waiting in the row store's queue run. A copy step moves a batch of rows during a migration,
  and a read step reads a range of `rid`s during a whole-table read. Whether queued calls
  really run between read steps at Cloudflare is not measured (option (e1)).

## What happens today

`listSql` in `api-worker/src/queries.ts` answers `/v3/matches?metric=key&limit=100` with
`SELECT rid, "key" AS sv, ord FROM "matches" WHERE "key" IS NOT NULL ORDER BY sv DESC, ord
LIMIT 100`, then reads the 100 stored answers. No index holds `key`, so the plan is `SCAN
matches` with a temporary b-tree for the order. The same holds for every column of the table
except the indexed `event`, `year` and `ord`.

| Measured | Figure |
|---|---|
| Rows in `matches`, all seasons (rows read by `/v3/matches?limit=1&offset=999999`, Mon 12-21 00:22 PT) | 241,088 |
| Rows read by `/v3/matches?metric=key&limit=100` | 482,276 |
| Its time, cold (synthetic line 462, Sun 12-20 22:02 PT; the test address Mon 12-21 00:09 PT) | 20.8 s, 19.7 s |
| Its time when repeated within seconds | 1.0 to 1.5 s |
| `metric=pre_epas`, `metric=epas` after warm `key` sorts | 8.3 s, 11.5 s |
| `/v3/team_years?metric=id&limit=1` cold (Mon 12-21 00:21 PT) | 2.9 s, 59,981 rows read of 59,980 |
| `/v3/site/noteworthy_matches/{year}` | 3.0 to 3.8 s |
| Copied real-client lookups waiting behind such a read (the synthetic test, Sun 12-20) | 3.0 to 8.5 s |

`RowStore.read` in `api-worker/src/row_store.ts` lets queued calls go first (a `setTimeout`
of 0) only for a list page of more than 100 rows, and then only once, before the page runs.
After that, the scan holds the row store from start to end, and every call that arrives
meanwhile waits for all of it.

**Rows read is twice the table, not the table.** Rows read counts each row the scan visits
and again each row that enters the sort: 241,088 + 241,088 + the 100 returned. A metric that
is empty on some rows counts fewer. For `team_years?metric=id`, where `id` is empty on every
row, the count is the table alone plus one, and that one is not explained. That request reads
the same pages as `team_years?metric=epa` (20,045 on the local copy), so its time stands for
any whole-table sort of `team_years`.

No real client has sent an unfiltered sort since the oldest entry of the server's request
log (2026-07-10). All 542 unfiltered `metric` sorts of `/v3/matches` in that log came from the
rig. For `team_events` and `team_years`, only the last 30 days were checked: all 12
unfiltered sorts came from the rig. The risk is a client's first such sort after the cutover.

## The cause

A whole-table sort reads every leaf page of the table, and a leaf page holds about one match.
Its time is inferred to be the time to fetch those pages while they are cold (the evidence is
below, and what would show it directly is under "What is not known").

Each 2026 match row stores about 16 KB: the stored answer (5.8 KB), the large JSON columns
(about 8.6 KB) and the filter and sort columns (about 1.4 KB). SQLite keeps at most about
4 KB of a row on its leaf page and puts the rest on overflow pages, so the table holds
`matches` at about 0.83 leaf pages a row. A sort column near the start of the row (`key`,
`time`, `red_score`, …) is read from the leaf page alone. `pre_epas` and `epas` lie beyond
it and need overflow pages too.

Pages read by each request, counted on the local copy with a counter of every page SQLite
fetched, with SQLite's cache empty at the start:

| Request | Pages read | MB |
|---|---|---|
| `matches?metric=key&limit=100` (also `time`, `red_score`, `epa_win_prob`, with or without `week` or `elim`) | 200,071 to 202,799 | 820 to 831 |
| `matches?metric=key&offset=100000` | 202,961 | 831 |
| `matches?metric=pre_epas` | 355,462 | 1,456 |
| `matches?metric=epas` | 444,938 | 1,823 |
| `team_years?metric=epa&limit=1000` | 20,045 | 82 |
| `team_events?metric=epa&limit=1000` | 40,365 | 165 |
| `site/noteworthy_matches/2026` (nine boards) | 48,183 | 197 |
| For comparison: `matches?year=2026&metric=key` | 23,496 | 96 |

The table itself has 199,307 leaf pages and 644,297 overflow pages (3.46 GB), and the whole
local file is 3.78 GB. The design gives the row store as 1.75 GB. That figure was read before
the matches gained the Records boards' columns (`board_rows`, `order_key`, `nb_*`, about
4.3 KB a 2026 match). The local copy also gives seasons before 2016 the large JSON columns of
2026 (below). The real table may therefore have fewer leaf pages and overflow pages, likely
somewhere between the two sizes. The figures for the 2026 season are real sizes. Those for
`team_years` give every season 2026's row size, which is likely close because a team year's
row does not depend on the game.

The figures agree with the times at Cloudflare:

- The repeat of a sort reads the same pages, does the same CPU work and takes 1.0 to 1.5 s.
  Of the 20 s cold, about 19 s is therefore spent waiting for pages, not computing.
- Cold, the row store spent about 100 µs a leaf page on `key` (about 20 s for about 200,000) and
  about 145 µs on `team_years` (2.9 s for 20,045). `pre_epas` ran after warm `key` sorts and
  spent about 54 µs on each overflow page beyond the leaf pages (8.3 s for about 155,000).
  `epas` ran 22 s after it, so only its overflow pages beyond those of `pre_epas` were cold:
  about 128 µs each (11.5 s for about 90,000).
- So a cold page costs about 100 to 145 µs on a leaf page and about 54 to 128 µs on an
  overflow page. The rest of this page uses these two ranges.
- Warm, it spent about 5 to 7.5 µs a page.
- The local copy shows the same shape: the first `key` sort after the file was written took
  15.5 s, and each repeat took 0.7 to 1.8 s.

The noteworthy boards read about 48,000 pages for a reason of their own. Their sort columns
(`nb_*`) come after the large JSON columns in the row, so each of the season's 24,341 matches
is read into its overflow pages. Choosing the rows first and reading the stored answers after
does not help (47,707 pages), because the sort columns themselves are on overflow pages.

The design's sentence "a query touches the stored answers of the rows it returns, not of the
rows it passes" holds for an index search. It does not hold for a scan, which passes through
every row's first 4 KB.

## Requests that read a whole table

From `api-worker/src/routes.ts` and `queries.ts`. `metric` accepts any column of the route's
table, and `ascending`, `limit` and `offset` change neither the pages nor the rows read.
Filters that narrow are those an index serves (`year`, `event`, `team` of a table indexed by
it) and those the side index serves (`team` of matches, and `country`, `state`, `district`,
`type`). `district` of matches narrows through the events (the plan searches `event`).
`week`, `elim` and `active` do not narrow.

| Route | Shapes that read the whole table | Count | Rows in the table | Rows read |
|---|---|---|---|---|
| `/v3/matches` | `metric` (80 columns) with no filter, or with `week`, `elim` or both | 320 | 241,088 | up to 482,276 |
| `/v3/team_events` | `metric` (54 columns) with no filter or with `week` | 108 | 120,653 | up to about 241,000 |
| `/v3/team_years` | `metric` (57 columns) with no filter | 57 | 59,980 | up to about 120,000 |
| **Big tables** | | **485** | | |
| `/v3/matches`, no `metric` | `week` or `elim` matching fewer rows than `offset + limit` (such as `week=0`): the `ord` index is walked to its end and each row is read | a class, not counted | 241,088 | 241,088 index entries and the rows |
| `/v3/teams` | `metric` (20 columns) with no filter or with `active` | 40 | every team: small | the table |
| `/v3/events` | `metric` (43 columns) with no `year` | many | about 3,500: small | the table |
| `/v3/years` | every request | 1 | 25 | 25 |
| `/v3/site/noteworthy_matches/{year}` | every season and scope: nine sorts of the season's matches | a class | a season | 265,000 to 363,000 (the synthetic test) |

The counts include sorts by the indexed columns (`year` and `event` of matches; `team`,
`year` and `event` of team events; `team` and `year` of team years). SQLite may answer
those through their indexes, which was not checked. Without them, the big tables have 469
shapes. Each count is the shapes that differ in pages read, so the two directions of a sort count
once. A `metric` sort with `week` or `elim` alone still reads every row (200,109 pages for
`week=3`). With no `metric`, `week` or `elim` reads only until the page is full: 9,083 pages
for `week=3`, 4,832 for `elim`, and 201,973 for `week=0`, which matches no row in the copy.
A deep `offset` with no `metric` reads the `ord` index alone (5,820 pages at offset 200,000)
and is not a whole-table read.

## The options

Five options stand alone: (a) to (d) and (e1). (e2) and (e3) combine them. Every option is
measured on the same local copy. Times at Cloudflare are computed from pages
at the per-page costs above: cold, 100 to 145 µs a leaf page and 54 to 128 µs an overflow page;
warm, 5 to 7.5 µs a page. They are estimates.
Costs use the design's list prices: $1 per million rows written beyond 50 million a month,
$0.001 per million rows read beyond 25 billion, and $0.20 per GB-month beyond 5 GB.

The design's own targets apply:

- an ordinary request within 2 s at the 99th percentile;
- a bulk page within 5 s;
- a sort of every season's matches at a deep offset within 5 s. This is a row of the design's
  latency table, which measured 1.6 s with 50 samples sent one after another (so every sample
  after the first read warm pages), before the Records boards' columns were added;
- one client must not slow others.

### (a) Stored answers and large JSON columns in a table of their own

Each table becomes two:

- a narrow table, with `rid`, `k`, `ord`, the filter and sort columns, `h` and the
  schema's indexes;
- `<table>_body (rid, body)`, which for matches also holds `board_rows`, `pre_epas` and
  `epas`.

A list chooses its rows from the narrow table and reads the stored answers by `rid`, as it does
today.

| | Today | (a) |
|---|---|---|
| `matches` sorted by `key`, `time`, `red_score`, … with no filter | 200,109 pages | 20,441 pages (the narrow table: 20,101) |
| `matches?metric=key&limit=1000` | 202,799 | 23,909 |
| `matches?metric=key&offset=100000` | 202,961 | 23,352 |
| `matches?metric=pre_epas` or `epas` | 355,462, 444,938 | 682,269: they now read the second table whole |
| `team_years?metric=epa&limit=1000` | 20,045 | 4,119 |
| `team_events?metric=epa&limit=1000` | 40,365 | 6,535 |
| `noteworthy_matches/2026`, rows chosen first | 48,183 | 2,494 |
| `matches?year=2026&metric=key` | 23,496 | 2,508 |

Moving only `body` (not the large JSON columns) leaves `matches` at 81,840 pages for the same
sort, because its narrow rows still spill over: the large JSON columns must move too.

- **What a client sees:** a whole-table sort of `matches` in about 2 to 3 s cold and 0.1 to
  0.2 s warm, inside the 5 s target. `team_years` takes about 0.4 to 0.6 s cold and
  `team_events` about 0.65 to 0.95 s. The noteworthy boards take about 0.25 to 0.4 s cold,
  against 3 to 3.8 s. A sort by `pre_epas` or `epas` gets slower and misses the 5 s target:
  it reads 682,000 pages, mostly overflow pages, which is about 37 to 87 s cold. Today, by the
  same sum (about 20 s of leaf pages, then the measured 8.3 or 11.5 s), it takes about 28 to
  32 s cold. Neither cold figure has been measured from start to end. These two metrics sort lists of team ratings as JSON text, and no
  real client has used them. Lookups and bulk pages read one more b-tree lookup per row
  returned: one more row read each.
- **What other clients see:** they wait behind the whole sort, as today, but for about a tenth
  as long: about 2 to 3 s cold. Behind a sort by `pre_epas` or `epas` they wait its 37 to
  87 s, longer than today. On its own, (a) does not meet "one client must not slow others".
- **Cost:** up to twice the rows written per publish. Today a usual upsert writes 1 row, the
  row itself, when no indexed column changes (measured, the
  [burst findings](2026-12-17-server-on-cloudflare-burst-findings.md#the-row-stores-filters),
  "Rows written per upsert"). Split, a changed row
  writes its narrow row and its stored answer. A rank or a rating that moves appears in both,
  so nearly every changed row writes two. "Twice" is the upper bound used below, not a count.
  - In a month with no events or with offseason events: $0, inside the 50 million included.
  - Competition season, low end: 36 million rows instead of 18 million, every month inside
    the 50 million included: $0.
  - Competition season, high end: the first competition month writes about 128 million
    instead of 64 million, so 78 million are charged instead of 14 million: **$64 more**.
    The second month stays inside the 50 million.
  - **$0 to $64 more a competition season.** Storage is unchanged (the local file goes from
    3.78 to 3.80 GB). Rows read are unchanged, at 482,276 for a whole-table sort of
    `matches`.
- **Migration:** a new schema version. The row store copies its rows into the new tables in
  copy steps, as the side index fill does: each copy step a call among the others, with
  reads served from the old tables until a table is done.
  - Locally a copy step of 2,000 matches took 0.09 to 0.24 s.
  - At Cloudflare each match row is about four cold pages, so a copy step of about 500 matches
    reads about 2,000 pages: about 0.1 to 0.3 s. A reader waits at most that long, plus the
    copy step's writes, whose time at Cloudflare is not known.
  - All of it is about 900,000 pages to read: about 1 to 2 minutes of the row store's time
    in all, spread over the copy steps. That figure counts reading only. The time to write
    the rows at Cloudflare is not known.
  - Rows written about 2.7 million: each row in its two new tables, and the narrow table's
    four indexes (the key's and the schema's three). That is $0 inside an offseason month's
    50 million, or $2.70 at list.
  - The fill (`make row-store-fill`) could rebuild the tables from the pipeline instead:
    about 3.16 million rows (measured, "Everything once" in
    [the research](../research/2026-12-16-server-on-cloudflare/api-from-sqlite-store.md)), with the scheduled jobs paused for
    its length.
  - The `rid` of every row stays, so the side index is kept.

### (b) An index for every sortable column

One index `(column, ord)` per column of the three big tables: 80 + 54 + 57 = **191 indexes**.
A whole-table sort then reads the index from its end and stops at `offset + limit` entries.

- **What a client sees:** a sort of `matches` by an indexed column read 441 pages for 100
  rows, and 1,337 at offset 100,000 (the index `(red_score, ord)`, measured): tens of
  milliseconds. Rows read are about `offset + limit` plus the rows returned.
- **What other clients see:** no wait to speak of.
- **Cost:** each index is rewritten for every upserted row whose column changes, one row
  written per index (the upsert's measured rule in the
  [burst findings](2026-12-17-server-on-cloudflare-burst-findings.md#the-row-stores-filters)).
  - A scored match in weeks 2 to 8 changes about 1,140 rows. Most are team years whose ranks
    moved: about 8 to 10 rank and percentile columns each. The played match's result columns
    move, as do the ratings and predictions of the teams' other rows. That comes to an
    estimated 8,000 to 10,000 index rows, about **8 times today's rows written**.
  - In week 1 every row of the season changes most of its rating and prediction columns:
    about **30 times**.
  - Through the design's write ranges this is roughly 300 million rows a competition season
    at the low end (10 million × 8 + 7.2 million × 30 + 1 million × 5). At the high end it is
    1.75 billion (22.8 million × 8 + 52 million × 30 + 1 million × 5). The 5 for offseason
    events and reprocessing is an assumption, and it moves the totals little. After the included rows, about **$200 to $1,650 a competition
    season**, against $0 to $14 today.
  - These multipliers are estimated from which columns a publish recomputes, not counted. A
    replay slice with the indexes would count them.
  - Storage: each index of `matches` is 2,066 pages (8.5 MB), so all 191 come to about 1.0 GB.
    The row store's present size is not read. It lies between the design's 1.75 GB and the
    local copy's 3.78 GB. 1 GB more most likely stays inside the 5 GB
    included ($0), and beyond 5 GB the excess costs $0.20 a GB-month.
- **Migration:** 191 `CREATE INDEX` statements, about 29 million rows written: $0 to $29 by
  the month's other writes.
  - Each statement reads its whole table in one call and cannot be split. Locally one
    `matches` index took 4.1 s from a cold file and 0.6 s warm.
  - At Cloudflare each of the 80 `matches` indexes holds the row store for up to the 20 s of
    a cold scan.

### (c) Indexes for a few sorts only, the rest refused or capped

Indexes as in (b) for a short list of columns. A whole-table sort by any other column is
refused, or answered from part of the table. The server's request log gives no list to
choose: no real client sent an unfiltered sort in the period it covers, and the rig's sorts
are by `key`, `time`, `year`, `pre_epas` and `epas`.

- **What a client sees:** the listed sorts as in (b). Any other sort gets a 400 where the
  server gives an answer, or a different answer. **Either breaks the owner's requirement that
  every route keeps its parameters and answers.**
- **What other clients see:** no wait.
- **Cost:** some columns change only once, when the match is played: its identity, its
  teams, its scores and their parts. An index on such a column costs one row written per
  scored match. An index on a rating or rank column costs as in (b), in proportion to how
  many there are.
- **Migration:** one `CREATE INDEX` per listed column, each one call over the whole table, as
  in (b).

### (d) A narrowing filter required for a `metric` sort

A whole-table sort is refused with a 422.

- **What a client sees:** an error where the server answers. **This changes the public API
  and breaks the owner's compatibility requirement.**
- **What other clients see:** no wait.
- **Cost:** nothing.
- **Migration:** none.

### (e1) Whole-table reads in steps that yield

The row store answers a whole-table read in read steps, with no change to the schema or the
answers. Each read step reads a range of `rid`s and keeps the best `offset + limit` rows so
far. Between read steps, the calls in the queue run. Each read step is sized to read at most
about 2,000 pages.

- **What a client sees:** the same total time as its table's whole read: about 20 s cold
  today, or 2 to 3 s with (a).
- **What other clients see:** if a yield between read steps lets the queued calls run and
  answer, they wait at most one read step, about 0.1 to 0.3 s cold. That would meet "one
  client must not slow others" on either schema, and also for `pre_epas` and `epas` under (a).
  **This is not measured.** The
  [burst findings](2026-12-17-server-on-cloudflare-burst-findings.md#what-remains) saw the row
  store send a run's answers only when the run ends, and the one yield built so far has not been
  measured in production. A contained test cannot show this. The first thing to measure, at
  the test address, is a lookup sent during a whole-table sort that reads in read steps.
- **Consistency:** an answer read across a publish's batches can hold rows of two publishes.
  The design already accepts this for a single row store with paced batches ("Writes against
  reads in the row store"). If one moment's rows are required, the read must start again when
  a write lands between its read steps, and a read that keeps meeting writes in week 1 needs
  a bound.
- **Cost:** nothing to write or store.
- **Migration:** none: a change to the API Worker only.

### (e2) (a) and (e1) together

- **What a client sees:** a whole-table sort of `matches` in about 2 to 3 s cold and 0.1 to
  0.2 s warm. `team_events` and `team_years` take under 1 s, and the noteworthy boards under
  0.4 s. A sort of `matches` by `pre_epas` or `epas` takes 37 to 87 s cold, against about 28
  to 32 s today, and misses the 5 s target. No real client has sent either.
- **What other clients see:** a wait of at most one read step, if the yield works at
  Cloudflare as (e1) needs. Otherwise the waits are as under (a).
- **Cost:** that of (a), $0 to $64 more a competition season, and its migration.

### (e3) (e2) and indexes on the columns a match keeps once played

Indexes as in (c) on the 60 to 70 `matches` columns that change only when the match is played:
its identity, teams, scores and their parts, and playoff names. Every other sort keeps (e2).
No request is refused.

- **What a client sees:** sorts by those columns in tens of milliseconds, and the rest as in
  (e2).
- **Cost:** about 60 more rows written per scored match (5%) and none in week 1's rerating:
  under $5 a season. About 580 MB more storage.
- **Migration:** a `CREATE INDEX` per column, each one call over the narrow table: about 1 to
  3 s cold, 0.1 to 0.2 s warm, plus about 16 million rows written.

### The options side by side

| | Whole-table sort of `matches`, cold | Others wait | Writes a competition season | Migration | API unchanged |
|---|---|---|---|---|---|
| Today | about 20 s | the whole read, up to 20 s | $0 to $14 | | yes |
| (a) | 2 to 3 s (`pre_epas`, `epas`: 37 to 87 s) | 2 to 3 s | $0 to $64 more | copy steps, about 2.7 M rows | yes |
| (b) | tens of ms | none | about $200 to $1,650 in all (estimated) | 191 calls that cannot be split, about 29 M rows | yes |
| (c) | tens of ms for the listed sorts | none | small to large, by the list | one call per index | **no** |
| (d) | refused | none | $0 | none | **no** |
| (e1) | about 20 s | one read step, if the yield works (not measured) | $0 | none | yes |
| (e2) | 2 to 3 s (`pre_epas`, `epas`: 37 to 87 s) | one read step, if the yield works (not measured) | $0 to $64 more | as (a) | yes |
| (e3) | tens of ms, or as (e2) | one read step, if the yield works (not measured) | $0 to $69 more | as (a), and about 65 calls | yes |

**Rows read** under every option but (b), (c) and (d) stay about twice the table's rows, as
today. 25 billion rows read are included a month: about 51,800 whole-table sorts of
`matches`. Beyond that each thousand costs $0.48. The row store runs one call at a time, so
how fast such sorts can arrive is set by how long each takes, not only by the API Worker's
budget of 600 requests a minute. Assume one client sends sorts that each miss the cache by a
different `offset`:

- **Today**, at 1.0 to 1.5 s warm, at most about 40 to 60 such sorts run a minute. The
  inclusion lasts about 14 to 22 hours, and after that they cost about $1.20 to $1.75 an hour.
- **Under (a) and (e2)**, at 0.1 to 0.2 s warm, about 300 to 600 run a minute. The inclusion
  lasts about 1.5 to 3 hours, and after that they cost about $9 to $17 an hour.

The faster the sort, the higher this exposure. The design's limits bound how fast a client
may send, not what its requests read.

## Recommendation

The choice is the owner's. **The recommendation is (e2): the stored answers and the large
JSON columns in a table of their own, and whole-table reads in read steps that yield. (e1)
would be built and measured first, because it needs no migration and the rest depends on
what it shows.**

(e2) keeps every route's answers and meets the targets for every whole-table sort except by
`pre_epas` and `epas`:

- a whole-table sort of `matches` takes about 2 to 3 s, against the 5 s target;
- the noteworthy boards take under 0.4 s, against 3 to 3.8 s today;
- if the yield works at Cloudflare, no other client waits more than one read step.

The sorts by `pre_epas` and `epas` take 37 to 87 s cold, against about 28 to 32 s today. No
real client has sent them. If the yield works, reading them in read steps keeps them from
holding other clients. If it does not, other clients wait their whole 37 to 87 s. (e2) costs
$0 to $64 more a competition season. Its migration in copy steps holds a reader for about
0.3 s of reading at most, plus each copy step's writes, whose time is not known. It raises the
exposure in rows read described above.

The other options fail on these grounds:

- (b) costs hundreds of dollars or more a season.
- (c) and (d) break compatibility.
- (a) alone leaves other clients waiting 2 to 3 s.

**The order of work:**

1. **(e1).** If a lookup sent during a whole-table sort in read steps is answered within a
   read step at the test address, the waits are solved on today's schema, and (a) is then
   about the sorting client's 20 s alone.
2. **(a).** It shortens the sorting client's read to 2 to 3 s whichever way step 1 goes.
   If the lookup in step 1 still waits for the whole sort, the read steps are made separate
   calls from the API Worker instead of yields inside one call, as copy steps are separate
   calls. That variant is not measured either. Until one of the two works, (a) alone limits
   other clients' waits to 2 to 3 s, except behind `pre_epas` and `epas`.
3. **(e3)** can follow if real clients turn out to sort `matches` by its result columns.

## What is not known

- **The cost of a cold page at Cloudflare for a narrow table.** The 2 to 3 s figures scale
  today's measurements (100 to 145 µs a leaf page). A table a tenth the size may also stay warm
  more often. Measured after the change, a cold whole-table sort at the test address settles
  it, sent after the row store has started.
- **Where the time goes inside the row store.** It is inferred to be storage, because the
  same pages and the same CPU work take 1 to 1.5 s warm. Cloudflare's Durable Object
  analytics (`cpuTime` against wall time for one cold call) would show it directly.
- **The real size of seasons before 2016.** The local copy gives their matches 2026's large
  JSON columns. The narrow table's pages, which (a)'s figures rest on, depend little on it.
- **The rows written per publish under (b), (c) and (e3).** Estimated from which columns a
  publish recomputes. A replay slice with the indexes would count them.
- **Whether a step's yield frees the queue at Cloudflare.** The
  [burst findings](2026-12-17-server-on-cloudflare-burst-findings.md#what-remains) found that
  the row store sends a run's answers only when the run ends, and the effect of the bulk
  page's yield in production is not yet measured. (e1) rests on the same mechanism.
- **The row store's page size and present total size.** SQLite's default of 4,096 bytes is
  assumed, and neither is read from the row store.
- **The rule for rows read.** The rule given above was inferred from four requests, not from
  Cloudflare's documentation.

## How the local copy was made

- **The 2026 rows are real.** The backend's own code (`rows.build_rows` and
  `rows.with_boards`) built them from a copy of the pipeline's 2026 Parquet tables of Tue
  12-15 12:05 PT: 24,341 matches, 11,775 team events, 3,835 team years and 341 events.
- **Other seasons are 2026 rows with that season's year and keys.** Their row counts are the
  test address's season counts, scaled so the tables hold the real 241,088 matches, 120,653
  team events and 59,980 team years. 2019 and 2010 were confirmed by rows read.
- **Matches before 2016** have their breakdown columns emptied and the stored answer of a
  real 2004 or 2012 match (about 0.9 KB). The test address's 2019 matches have stored answers
  of 2026's size (5.8 KB), so 2026 rows model seasons from 2016 fairly.
- **The schema** is `backend/src/row_store/schema.json` through the API Worker's DDL, with its
  indexes.
- **Pages** are counted per query on a new connection, by a file-system wrapper that records
  every page SQLite fetches (SQLite 3.55). The page counts of tables come from `dbstat`
  (SQLite 3.45).
- **Rows read** are from the API Worker's header at the test address.
- Local times are not Cloudflare's and are used only where stated.

## What this changes in other documents

- [The design](../specs/2026-12-16-server-on-cloudflare-design.md#sqlite-against-duckdb-for-these-requests),
  "The larger size costs no compute by itself": a scan reads every row's first 4 KB, stored
  answer included. The sentence holds for index searches only.
- [The design](../specs/2026-12-16-server-on-cloudflare-design.md#expected-latency-the-api),
  the latency table's row "Sort of every season's matches at a deep offset", 1.6 s: a warm
  figure, measured before the Records boards' columns were added. Cold, the same request
  takes about 20 s with the live release.

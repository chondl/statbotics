# The API Worker under client bursts: findings

Written Sun 2026-12-20 from 62 hours of copied real traffic (Thu 12-17 08:00 PT to Sat 12-19
23:59 PT) in the API Worker's log lines, Cloudflare's documentation, and measured bursts at
the test address on Sat 12-19 between 23:19 and 23:28 PT. Times are Pacific. It records the
facts of the bursts, their causes, what was changed, and the choices left to the owner.
The changes are in the interfaces, "Settled after the preparatory ship", "Bursts"
([interfaces](2026-12-17-server-on-cloudflare-interfaces.md)), and their difference from the
approved design in [the plan](2026-12-17-server-on-cloudflare-plan.md)'s "Differences from
the approved design", item 13.

## Terms

- **Copy**: a real API request that a proxy sent again to the API Worker after the client
  had the server's answer.
- **Row store**: the one SQLite Durable Object `main` that every read goes to.
- **Store read**: the `read` call a request makes when the cache does not hold its answer.
- **In-force read**: the `inForce()` call by which an isolate reads the publish number.
- **Run**: a stretch in which the row store handles queued calls one after another without
  its clock moving.
- **Wave**: a group of answers from the row store that arrive within about 0.1 s of each
  other.
- **Bursting client**: the client id (or ids) whose requests made a burst. **Other
  clients**: every other client id seen in the same five minutes.

## The bursts

Four bursts in the period made every slow answer of the API Worker:

| Burst | Client | Requests at 1 s or more | Latency of those | Other client slowed |
|---|---|---|---|---|
| Fri 12-18 10:18 | `Scouty/0.1`, 4 ids | 39 (26 a team's matches in 2026, 12 bulk pages) | median 5.0 s, max 7.0 s | none at 1 s or more seen; the burst's own 13 cache answers took 2.8 to 4.1 s |
| Fri 12-18 14:46 | `node`, 1 id | 23, a team's matches | median 2.2 s, max 4.9 s | a poller's cache answers: 2.80, 2.25, 1.71 s |
| Fri 12-18 20:53 | `Scouty/0.1`, 3 ids | 30, a team's matches | median 1.8 s, max 2.8 s | none at 1 s or more |
| Sat 12-19 11:11 | `node`, 1 id | 45, a team's matches | median 3.3 s, max 5.6 s | a poller's cache answer: 1.35 s |

Each burst showed the same three signs. The row store's age at its first answer was 36 to
546 ms (it "had just started"); the first answer came 2.2 to 5.6 s after the first copy
arrived; and answers came back in waves 0.6 to 2.4 s apart. Every slowed request of another
client was an answer the cache held, slowed by its isolate's in-force read.

## Cause of the slow starts and the waves

### The row store hibernates when no call reaches it for 10 s

Cloudflare's documentation (Durable Objects, "Lifecycle of a Durable Object"): an object with
no timer, no unfinished I/O and no request in progress is hibernated after 10 seconds without
a request, its memory discarded, and its constructor runs again at the next request. The row
store meets those conditions between calls.

Measured at the test address, Sat 12-19 23:19 PT, one store read at a time after gaps of 0,
3, 8, 15, 25 and 40 s: the row store's age was 9.7, 12.8 and 21.0 s, then, after the 15 s
gap, 0.10 s, and 0.105 s after each later gap. Each answer took 0.19 to 0.30 s at the
client in Honolulu, woken or not. **Waking costs well under a second; it is not where the
2 to 5 s went.** Production's traffic is mostly answered by the cache, and an isolate reads
the publish number at most every 5 s, so the row store often goes 10 s without a call: the
production slow lines show it at ages of seconds to minutes (the most, 632 s).

Ruled out as the cause of the slow start:

- **A reset by a fault or a limit** (memory, 30 s of CPU a request, 1,000 requests a second
  an object before "overloaded"). A reset fails the calls in flight, each failure a Sentry
  error from the API Worker. Sentry holds one such error in the period ("Network connection
  lost", Thu 12-17 15:07), none in a burst.
- **A deploy.** None in the bursts' minutes.
- **The constructor's work** (the schema's `CREATE … IF NOT EXISTS` statements and the
  column check). It runs before the first call and is inside the 36 to 546 ms of age at
  the first answer.

### The row store answers a burst only when it has handled every queued call

In every measured burst, and in production, all the store reads of a wave report the same
instance age and an idle time of 0: the row store's clock did not move between them. Its
clock moves only between runs (Cloudflare, "Performance and timers": timers advance only
after I/O). And the answers of a run leave together, when the run ends:

| Run at the test address, Sat 12-19 PT | Sent at once | Store reads' answers | Row store age on every read |
|---|---|---|---|
| 23:24:36 | 8 bulk pages, 21 lookups | lookups 4.52 to 4.81 s, pages 5.20 to 5.42 s | 7,691 ms (one page 6,640) |
| 23:25:59 | 29 lookups | 1.70 to 2.18 s | 6,272 ms |
| 23:26:46 | 14 bulk pages (one from the cache), 15 lookups | lookups 4.08 to 4.14 s, pages 4.31 to 5.12 s | 54,220 ms |
| 23:27:12 | 22 bulk pages (five from the cache), 7 lookups | lookups 4.84 to 4.88 s, pages 4.98 to 5.91 s | 6,379 ms (one page 6,280) |

A lookup alone took 0.25 s at the client (Sat 12-19 23:25 PT). Inside a burst every lookup,
whatever its place in the queue, waited for the whole run, also with no bulk page in it
(23:25:59). The pages' answers end later than the lookups' only by their download (5.4 to
5.9 MB each to Honolulu). That is the wave. A request that arrives while a run is under way
is not taken into it; it waits for the run to end and starts the next one. That is why the
production waves came 0.6 to 2.4 s apart while copies kept arriving. Cloudflare's
documentation does not describe this behaviour; it is what the measurements show.

The small instance age at a burst's first answer follows from the same clock: the age is
read when a call starts, so an object woken at the burst's start reports a few tens of
milliseconds on calls whose answers leave seconds later.

### The runs are long because a team's matches are read by scanning the season

The bursts' commonest request, `/v3/matches?team=N&year=Y` (most slow requests of every
burst: 26 of 39, 23 of 23, 30 of 30, 38 of 45), filters on six team columns (`red_1` … `blue_3`) that no index covers. The
table `matches` has indexes on `(event, ord)`, `(year, ord)` and `(ord)`, so SQLite reads
every match row of the season to find one team's. The 29 lookups of 23:25:59, 15 of them
this request and 14 a team's season by key, took about 1.45 s of run: about 0.1 s for each
team's matches. That fits the 0.10 to 0.15 s a read inferred from the production waves, and
it is far from the design's 1 to 5 ms for a warm lookup. A bulk page of matches costs about
0.2 to 0.3 s of run (the 23:26:46 run: 12 pages and 15 lookups in about 3.9 s). The row
store's account of each read now says how many rows it read (`rows_read`), which shows this
directly. Fixed: "The row store's filters", below.

In the 23:24:36 run, 7 s after the object woke, the first page held the row store for about
1 s (the next call's idle time was 1,051 ms); later pages took about 0.2 to 0.3 s. A cold page cache after waking may add to a burst's first run;
one sample does not settle it.

## The row store's filters

Every filter of the public routes, with how SQLite finds its page (`EXPLAIN QUERY PLAN` in
the local runtime). A filter "scans" when SQLite reads every row of a season or more to find
the few that match.

| Route | Filters | Before | Now |
|---|---|---|---|
| `matches` | `team` (with or without `year`) | scans the season, or every season | the side index |
| `matches` | `event`; `year`; `district` (through the events) | an index | unchanged |
| `matches` | `week`, `elim` | a season, or every season in order of `ord`; neither selective (about 1 in 9, 1 in 6) | unchanged |
| `team_years` | `team`, `year` | an index | unchanged |
| `team_years` | `country`, `state`, `district` | every season | the side index |
| `team_events` | `team`, `event`, `year` | an index | unchanged |
| `team_events` | `country`, `state`, `district`, `type` | every season | the side index (`district` of a half of California stays through the events, by `year`'s index) |
| `team_events` | `week` | every season; not selective | unchanged |
| `teams` | `country`, `state`, `district` | the whole table | the side index |
| `teams` | `active` | the whole table; not selective | unchanged |
| `events` | `year` | an index | unchanged |
| `events` | `country`, `state`, `district`, `type`, `week` | the whole table, about 3,500 rows in all seasons | unchanged: smaller than one season of matches |
| `years` | none | 25 rows | unchanged |
| `site/upcoming_matches` | the upcoming window, `country`, `state`, `district`, `elim` | the season's matches (`year`'s index) | unchanged: the window is `predicted_time`, which every usual publish changes, so an index on it would be rewritten at every upsert; the answer is cached for a minute |
| `site/noteworthy_matches` | `year`, `week`, scope | the season's boards, by design | unchanged |

**The side index** is a table of the row store's own, `side_index (tbl, col, val, yr, rid)`,
one entry for each value of a filter a row holds (a match: one for each of its teams). A
list page with such a filter reads the entries of that value (and season) and then only
those rows. The row store keeps the entries on every row it writes, writing only those that
change; the pipeline sends nothing for it.

**Rows written per upsert**, counted with the local runtime's `rowsWritten`:

| A match upsert | Before | Six indexes on the team columns | The side index (chosen) |
|---|---|---|---|
| Teams and indexed columns unchanged (the usual publish) | 4 | 10 before the upsert change below, 1 after it (by the same rule, not counted) | 1 |
| A new match | 5 | 11 | 11 |
| One team changed | 4 | 10 | 3 |

The store's upsert was `INSERT … ON CONFLICT(k) DO UPDATE SET` every column. SQLite rewrites
each index whose column an UPDATE sets, whether or not its value changed, so every usual
upsert wrote the row and its three schema indexes: 4 rows for each 1 that changed. It now
reads the row first and, when no indexed column changes, updates only the others: 1 row. In
week 1, about 20,000 rows a publish, that is about 60,000 fewer rows written each publish
(about 6 cents at $1 a million). A team_years or team_events upsert, also with three schema
indexes besides its key, falls the same way. The side index beat six indexes on the team columns on a team change (3 against
10) and on its migration (below), and equalled it otherwise.

**Reaching production.** No fill and no pipeline change: the schema's columns and version are
unchanged. At its first start after the ship the row store makes `side_index` (one
`CREATE TABLE IF NOT EXISTS`) and sets an alarm; each alarm fills the entries of at most
2,000 rows, then sets the next. Locally a step of 2,000 matches took 23 to 35 ms. The tables
it serves hold about 430,000 of the 433,226 rows: about 215 steps, about 5 to 8 s of work in
all, each step one call among the row store's others, so a reader waits at most one step.
Until a table is done its filters read the table as before, with the same answers. The fill
writes at most six entries a row, at most about 2.6 million rows once (at most about $2.60).
Six `CREATE INDEX` statements could not be split this way: each reads the whole table in one
call.

## What was changed

All in the API Worker; none of it deployed by this work.

1. **A cached answer does not wait on the row store** (fault B). An isolate uses a publish
   number up to 30 s old and reads it again in the background once it is 5 s old; only a
   number 30 s old or more is waited for. A cached answer can then outlast a publish by up
   to 30 s instead of 5 s: inside the owner's rule that identical requests may be cached at
   least one minute. When the row store cannot be reached, a cached answer is still given,
   as the design says.
2. **One in-force read per isolate**: every request needing the number while a reading is
   under way shares it.
3. **Identical requests in flight share one store read** in an isolate. In the Fri 12-18
   10:18 burst the four bulk pages were each read twice; in the measured run of 23:26:46 two
   pages were.
4. **A bulk page lets queued lookups go first.** A list read of more than 100 rows yields
   to the row store's queue once before it runs, so a one-row lookup queued behind it is
   answered before it. The page still runs whole, so its answer is one moment's rows. Its
   effect in production is not measured (below).
5. **No selective filter reads a season or more**: the side index serves a team's matches
   and the location and type filters (above), and an upsert rewrites a row's indexes only
   when one of their columns changes.
6. **The lines answer the owner's question.** The `slow` line carries `client`,
   `in_force_ms` and `store_wait_ms`; each `client-limits` line carries its client's latency
   (buckets, median, 99th percentile, maximum, answers of 1 s or more) and its waits on the
   row store, written by the client's queue object, which no isolate's end loses.
   `make limits-table` prints other clients' latency in the intervals of a burst against
   every other interval, and counts what the summary lines lost: in the hour before Sat
   12-19 23:50 PT, 384 of 4,307 public requests (9 %). `query_ms`, which was always 0 because
   the row store's clock cannot time a query, is replaced by `rows_read`.

Each change has a contained test under `api-worker/test/burst/`: a cached answer given while
the in-force read is held; four requests and one in-force read; three identical requests and
one store read; a lookup behind six list pages answered first; every filter's query plan,
answers unchanged by the side index, the rows written per upsert, and the fill in bounded
steps; the slow line's fields; the `client-limits` line's latency figures.

## What the limits would do once acting

The figures below are for team-match reads as they were, scans of about 0.1 s each; with the
side index each costs about a lookup, so every run shortens by that much (to be measured
after the ship). The cap of 4 in flight per client changes who waits where, not the row
store's work. With
the changes above, another client's cached answer no longer waits at all. Another client's
store read still joins a run of the row store:

- Behind one bursting id under the cap, a run holds at most 4 of its reads: about 0.4 s of
  team-match scans, plus the other client's own read.
- Behind a burst from several ids of one app (the `Scouty/0.1` bursts had 3 and 4 ids), 4
  reads per id: 12 to 16 reads, about 1.2 to 1.6 s a run.
- Without the cap, a run holds every read that arrived before it started: 26 in the Fri
  12-18 10:18 burst, about 2.5 s, and the next request waits for that run and its own.

## What remains

- **The effect of the bulk page's yield in production.** The local runtime answers each call
  as soon as it is handled, so the contained test shows the order of handling, not that
  answers leave earlier at Cloudflare. To be measured after the ship (below).
- **Why the row store sends a run's answers only at its end.** Inferred from the
  measurements, not documented by Cloudflare.
- **Fault B was not reproduced from one location**: the burst's own requests refreshed the
  isolate's number at its start, so the cached requests sent 0.3 s and 5.3 s into the
  measured bursts took 0.07 to 0.17 s. Its evidence is the production lines above.
- **The `ClientQueue` call's cost**, once the limits act.

## Measuring after the ship

From the repository's primary checkout, after `make ship` of this change:

```
make -C docs/superpowers/rig/deploy burst-measure
make -C docs/superpowers/rig/deploy burst-measure BULK=0 LOOKUPS=29
make -C docs/superpowers/rig/deploy burst-measure BULK=22 LOOKUPS=7 CACHED_AT=5300
make -C docs/superpowers/rig/deploy limits-table HOURS=1
```

Compare each with the run of the same mix above: the lookups' times against the pages'
(the yield works if lookups are answered before the pages' run ends), every read's
`rows_read` header against its time, and the `client-limits` lines of
`statbotics-burst-measure` and `statbotics-burst-other`.

## Options for the owner

Each is a trade-off this work does not decide.

1. **Act the limits as built** (`LIMITS_ACT` 1). Another client's store read waits for at
   most 4 reads of a single bursting id, about 0.4 s; behind several ids of one app, 4 per
   id. The bursting client's last answer comes about as late as now, its requests waiting
   in its own queue. Every request pays one more Durable Object call, at an unmeasured cost.
2. **Cap by user agent as well as by client id**, or cap total reads in flight at the row
   store with turns across clients. A burst from several ids of one app gets 4 in flight
   together. Clients of one app at one venue, or unrelated users of a popular app, then
   share one cap; a shared cap needs one coordinating object, one more call per request.
3. **A second row store holding the same rows**, or rows split by table or season. Reads
   stop queueing behind each other across objects. It costs a second copy of every row
   written at each publish, more storage and more publish work. The design has none.

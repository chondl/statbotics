# The fixes after the preparatory ship: adversarial review

Written Sun 2026-12-20 00:55 PT, of `git diff origin/cph-staging...HEAD` on the branch
`soc/after-prep` (pull request 132): the publish step's cost, burst isolation in the API
Worker, and the synthetic test's tooling. Read against
[the design](../specs/2026-12-16-server-on-cloudflare-design.md),
[the interfaces](2026-12-17-server-on-cloudflare-interfaces.md) ("Settled after the
preparatory ship"), [the burst findings](2026-12-17-server-on-cloudflare-burst-findings.md)
and [the plan](2026-12-17-server-on-cloudflare-plan.md) (Differences items 13 and 14,
cutover conditions 14 to 16).

Every finding below was verified by reading the code named, and findings 1 to 3 also by a
throwaway test that passed (kept outside the worktree at
`/tmp/claude-1000/s/979085931750/scratchpad/review-ap/test_review_probe.py`, three probes
written against the fixtures of `backend/tests/test_row_store_changed_rows.py`). No code
was changed and nothing was committed.

## Terms

- **Payment**: a publish made by `send.pay_owed` from the pipeline tables (`_tables_for`),
  by a tick (`live_only=True`) or by the daily sweep.
- **Table directory**: the local copy of the Parquet files that `db_duckdb._sync` returns.
- **Post-release window**: from a ship that changes `rows.inputs_version` until every row
  of a season is kept on the last-sent record under the new version.

## Severity

| Severity | Meaning | Count |
|---|---|---|
| High | must be fixed before this ship | 0 |
| High-C | must be fixed before the cutover | 3 |
| Medium | | 2 |
| Low | | 4 |

Nothing found stops this ship: while the routing switch names `statbotics-proxy` no client
reads the row store, and findings 1 to 3 change only what the row store holds. They do
bear on cutover conditions 15 and 16, which read the row store's state.

## Findings

### 1. High-C. A payment made from a table directory older than the last-sent record puts the older rows back and clears the ledger

**Where.** `backend/src/row_store/send.py:569` (`_tables_for`), `:582` (`_pay`), `:642`
(`_pay_live`); `backend/src/db_duckdb/main.py:75-77` (`_sync` returns the table directory
it holds while its last check is under `DUCKDB_SYNC_TTL`, 30 s, old;
`backend/src/settings.py:62`); `backend/src/data/router.py:523-538` (the payment that
follows a cycle).

**What happens.** A payment reads the season through `db_duckdb._sync`. Nothing makes
`_sync` look at the live manifest when a cycle of the same process has just written it
(no writer of `_last_sync` exists outside `_sync`; `src/data/main.py` and
`src/google/storage.py` never call `db_duckdb`). So a payment that starts less than 30 s
after `_sync`'s last check can read the tables as they were before the cycle. The plan is
then made from the older values against a record the cycle has already moved:

- the rows the cycle sent have a digest that differs from the record's, under the same
  code version, so they are candidates known as changed; they are built from the older
  objects, their hash differs from the record's, and they are sent: the row store goes
  back to the rows before the cycle;
- the rows the cycle did not send have the record's digest, so they are not planned;
- `owed_by` finds every planned row settled, so the ledger entry is removed.

The row store then holds the season as before the cycle, nothing is owed, no failure or
note is recorded, and the check agrees (it compares against the record the payment wrote).
The next publish of the season repairs it; when none follows (the last match of a day),
the daily sweep does not, because the ledger is empty.

**When it is reachable.** The payment that follows a cycle
(`_pay_live_debts_after_cycles`) runs when that cycle left rows owed as changed: a publish
its budget stopped, or a send that failed. The manifest is written at "Write Storage";
the snapshot and the publish step (up to 15 s) follow, then the payment. With API requests
keeping `_sync`'s check on a 30 s cycle, the last check precedes the manifest's write in
a share of such payments that falls as that interval grows (about a half at 15 s, none
past 30 s). Week 1, when every cycle is stopped by its budget with changed rows owed, is
the case that meets it at every cycle. A cycle run by the other instance (`maxScale` 2,
the cycle is a self-call; `PIPELINE_LOCK` is a `threading.Lock`,
`src/data/pipeline_lock.py:24`) and a job's publish are reached the same way. The comment
at `router.py:524-527` states the intent this breaks: "reads the tables the cycle left".
The mechanism is older than this diff (the tick's payment of the phase 3 join); the diff
keeps it and adds finding 2 to it.

**Evidence.** Probe 1: a cycle changes every match, the row store refuses its second
batch (40 rows sent, 157 owed as changed); the tick's payment from the tables before the
cycle upserts 40 rows; afterwards every match's stored answer equals its answer before
the cycle, `record.read_owed("main") == {}`, and the run did not fail.

**Smallest fix.** A payment reads the season from one table directory taken at a fresh
check of the manifest (a `_sync` that ignores the TTL, called once in `_tables_for`), and
refuses to plan when that manifest is older than the one the last-sent record was written
from: the record keeps the manifest generation of the tables its publish was planned
from, and a payment whose tables are of an older generation sends nothing and leaves the
debt its age. The first half alone covers one instance; the second covers a second
instance and a job. A test: a payment whose tables are older than the record sends
nothing and keeps the ledger entry.

### 2. High-C. `_tables_for` digests one generation of the tables and builds rows from another; the older row then stays for good

**Where.** `backend/src/row_store/send.py:569-579` (`_tables_for` reads
`rs.objs_from_tables` and then `rs.arrow_from_tables`);
`backend/src/row_store/rows.py:136-179` (each of the six `models_from_tables` calls and
`arrow_from_tables` calls `duck._sync()` for itself); `rows.py:405-407` (`input_digests`
checks only that the two hold the same keys).

**What happens.** Before this diff a payment's digests and rows both came from the
objects. Now the digests come from the Arrow tables and the rows from the objects, read
through seven separate `_sync()` calls over a read that takes 5 to 9 s in production. When
the 30 s TTL ends inside that read and another writer has written the manifest (the same
process's cycle seconds earlier, the other instance, a job), the Arrow tables are of the
newer generation and the objects, or some of them, of the older. A row whose values
changed between the two is then planned by its newer digest and built from its older
object: its hash is the record's, so nothing is sent, and the record keeps the **newer
digest beside the older hash**. Every later publish finds the digest equal and does not
build the row. The row store keeps the older row until the row's inputs change again, a
release rebuilds it, or the check's sample (50 rows a publish) draws it and records
`row-store-differs`.

**Evidence.** Probe 3: `publish_rows(SEASON, old_objs, None, tables=<tables of new
objs>, changed_only=True)` does not fail; the next publish from the new objects and their
own tables makes no `rows` call and does not fail, and the changed match's stored answer
is still the old one.

**Smallest fix.** With finding 1's single table directory, both readers take that one
directory as an argument (`objs_from_tables(year, base)`, `arrow_from_tables(year, names,
base)`), so digests and rows come from the same files. A guard that costs nothing more:
`input_digests` could digest the Arrow table the objects were made from rather than a
second read. A test: `_sync` moved to a newer directory between the two reads leaves
digests and rows of one generation.

### 3. High-C. In the post-release window a real change whose send failed is not counted as changed: no tick pays it and the 15-minute bound says nothing

**Where.** `backend/src/row_store/send.py:742-749` (`plan_publish`: a candidate the record
keeps under another code version is `released`), `:362-374` (`owed_by` counts `released`
rows as not changed), `:605` (`pay_owed(live_only=True)` pays only entries whose `changed`
is above 0), `:763` (`changed_only`).

**What happens.** `rows.inputs_version` is a digest of every file under `src`, so nearly
every ship opens a post-release window for each season, which lasts until the season's
publishes and the daily sweep have rebuilt every row. Inside it, a row whose inputs really
changed is a `released` candidate: it is built first, but when its send fails or its
budget ends it is owed with `changed` 0 and `changed_since` null. No tick reads or pays
the entry, and the failure `row-store-owed` with subject `row_store/{year}/changed` cannot
occur. The row waits for the season's next publish or the daily sweep, up to 26 h, with
one `row-store-failed` at the failing publish as the only record. The statement in
`backend/CLAUDE.md` ("by at most about 15 minutes for a live season before the lag is the
recorded failure `row-store-owed`") and cutover condition 15's "`row-store-owed 15 min 0`"
do not hold or mean nothing inside the window. In week 1 after a ship, every row is
`released` and the 15-minute bound is silent until the rebuild completes.

By the Fallbacks lens: what is absent is the knowledge of whether a digest made by older
code differs because an input changed. The change answers "not changed" for all such rows,
which hides the lag of the ones that did change; the failure stays visible only at the
26 h bound.

**Evidence.** Probe 2: after a first publish, `inputs_version` changes and one match's
`video` changes; the row store refuses the publish's first batch. The ledger entry is
`{"rows": 414, "changed": 0, "changed_since": None}`. Twelve ticks over an hour make no
call to the row store, none fails, no `row-store-owed` is recorded, and the stored answer
is still the old one. The suite's own test
(`test_after_a_release_the_rows_whose_inputs_changed_go_first…`, line 495) asserts
`changed == 0` for the same case with a budget stop.

**Smallest fix.** Keep, beside the code version, a version of how digests are made (the
digest code in `rows.py`, `parquet.arrow_table`'s typing, `pyarrow`), and write it into
the tag. A candidate whose tag carries the current digest version is known to have
changed inputs whatever the code version, and counts as changed; only a candidate under
another digest version is `released`. Thu 2026-12-17's release (which changed how digests
are made) stays owed for the release; an ordinary release keeps the 15-minute bound for
real changes. A test: probe 2 with `changed >= 1` and the tick's payment sending the row.

### 4. Medium. What the publish step holds in memory is never released for a season that is no longer live

**Where.** `backend/src/row_store/rows.py:316` and `:377` (`_DIGESTED`, written at every
`table_digests`, removed only by `reset_for_tests`);
`backend/src/google/state_objects.py:133` (`_held`, removed only when the object is absent
or a write fails).

**What happens.** Every season that publishes or is paid in the serving process leaves its
tables' Arrow columns, digests and records there until the process ends: the current
season (about 225 MB for 2026, the figure the documents give), the trailing season paid by
ticks, and each past season the daily sweep reprocesses or pays (`sweep.py:94-98` runs in
the serving process, one season a day in turn). Nothing removes a season once its window
closes or its debt is paid. The documents state the figure for one season only. An
estimate for every season held at once, by rows (433,226 in all against 40,293 for 2026):
about 2.2 GB, beside runs that reach 3.7 to 5.7 GB on a server of 8 GiB. That needs a
process that lives through many sweeps that each find a change, which is unlikely in an
offseason; two live seasons, about 450 MB, is the ordinary case. The note `memory-high`
is where growth would show.

**Smallest fix.** After a publish or payment of an entry that is not live
(`send.is_live_entry`), drop that season's `_DIGESTED` entries and release its records
(`state_objects.release`); and state the two-season figure in the documents. A test that
counts what is held after a past season's payment.

### 5. Medium. No test holds a payment to the generation of the tables it reads

**Where.** `backend/tests/test_row_store_owed.py:390`
(`test_a_tick_that_schedules_a_cycle_pays_after_the_cycle_never_ahead_of_it`) and the
tests of `test_row_store_changed_rows.py` that pay from tables: each writes the tables and
replaces `duck._sync` with a function returning that directory, so the tables are always
the newest. Guarantee A after a tick's or the sweep's payment therefore has no contained
test for the case findings 1 and 2 describe; the two tests named in their fixes close it.

### 6. Low. The side index's fill reports nothing: neither its end nor a step that fails

**Where.** `api-worker/src/row_store.ts:152-155` (`alarm`), `:147` (the constructor's
`setAlarm`); `api-worker/src/index.ts:26` (the class is exported without Sentry's
wrapper).

**What happens.** A step that raises is retried by Cloudflare's alarm rule and then
dropped until the object next starts; `alarm` sends nothing through `lines.error`, and no
line or meta value an operator reads says how far the fill has come (`side_index` is not
among `PUBLIC_META`). A fill that never ends leaves every filter on the scan it had,
with correct answers and no signal other than `rows_read` in `make burst-measure`. The
fill itself is sound by reading: each step and its `meta` value are one transaction, an
upsert or delete keeps a row's entries whether or not the fill has reached it, and
`INSERT OR IGNORE` makes a repeated step harmless.

**Smallest fix.** `alarm` reports a raised step through `lines.error` before raising
again, and `meta()` carries `side_index` so that a ship's check can require `done` to
name the four tables.

### 7. Low. Three behaviours of the burst isolation have no contained test

- A read shared by identical requests that fails: `cache.ts:171-173` and `:179` fail each
  sharer, by reading; `test/w1/cache.test.ts:162-164` fails two reads one after the other,
  never a shared one.
- A publish number 30 s old or more whose read fails: `cache.ts:75-78` serves the number
  held after the wait; `cache.test.ts:167` covers only the background read (15 s old).
- The fill beside a publish: `test/burst/filters.test.ts:152` runs the steps with no
  upsert or delete between them; a row upserted or deleted before the fill reaches its
  table, and one after, are correct by reading and untested.

### 8. Low. Each answered request now writes its client's interval a second time

**Where.** `api-worker/src/limits/index.ts:425-435` (`answered` calls `changed`),
`:603-609` (`keep` puts `interval` in the object's storage).

**What happens.** `enter` already wrote the interval once a request; `leave` now writes it
again, so each public request costs two written rows in its `ClientQueue` object instead
of one. The cost is in the estimate below; it is not in the burst findings or the plan's
item 13. A leave that arrives after its interval closed also opens an interval with
`requests` 0 and an empty `user_agent`, which the alarm writes as a line.

**Smallest fix.** Name the cost in the burst findings; or keep the latency figures in
memory and write them with the next `enter` and at the alarm.

### 9. Low. A budget spent before the publish opens is heard only through the owed bounds

**Where.** `backend/src/row_store/send.py:343-348`.

**What happens.** By the Fallbacks lens: what fails is the step's own fixed cost (the
records' reads and the digests) exceeding `ROW_STORE_SEND_BUDGET_S`; the row store is not
at fault, so the note in place of `row-store-failed` names the cause correctly, and
`row_store_plan_s` shows it. A step that can never open (a process that stays that slow)
notes `row-store-behind` at every publish and becomes a failure only through
`row-store-owed`: after 15 minutes for rows counted as changed, and after 26 h inside the
post-release window (finding 3), which is when a new process is slowest. No fix beyond
finding 3's is proposed.

## Checked and found sound

- **The record held in memory** (`state_objects.read_held`, `record._upload`): every read
  asks the live generation; a value is given again only for the generation it was parsed
  from or written as; a write releases first and holds only what the upload's answer
  names; readers copy (`record.read_held`, `read_owed`). A second instance's or a job's
  write is always downloaded. Two writers of one record still overwrite each other (no
  generation precondition, and the pipeline lock is per process), as before this diff; the
  memory does not widen it, and the check's count and checksum are where it shows.
- **`rows._DIGESTED`** is a store of a pure function's results: a digest is reused only
  for a row whose every stored column is equal (floats by their bits, nulls equal to
  nulls) and whose board inputs are equal, so a stale instance's memory cannot give a
  wrong digest. Ranks, percentiles and a season's averages are stored columns; a match's
  event name, week and place in the order are its board inputs;
  `test_every_field_a_row_reads_moves_its_input_digest` holds every model field.
- **The partial upsert** (`row_store.ts:229-255`): every column is either compared and
  unchanged (the indexed ones and `ord`, by strict equality of what SQLite holds and what
  the batch carries) or written (`setUnindexed` writes every other column, `h` and `body`
  included); a comparison that fails for a difference of type writes every column. No
  path leaves a column stale.
- **The side index against the rows**: an entry's key is the filter, its value and the
  row's season; a changed team or season removes one entry and adds one in the row's own
  transaction; a delete removes the entries first; a match holding one team twice has one
  entry, so no row is repeated. The page's SQL keeps the table path's `WHERE`, `ORDER BY
  ord`, `LIMIT` and `OFFSET`, so order and paging are the table path's
  (`filters.test.ts` "the side index changes no answer").
- **The publish number up to 30 s old**: a request takes its number before it reads, and
  the number never falls, so an answer's rows are at least as new as the number it is
  kept under; identical requests share a read only under one key, so under one number.
  Old rows under a newer number cannot occur. A cached answer outlasts a commit by at
  most 30 s (`isolation.test.ts`).
- **A list page's yield** (`row_store.ts:334`): one `setTimeout(0)` before the read; the
  read itself is synchronous, so a page is one moment's rows and cannot repeat or drop a
  row across the yield.
- **The limits do not act**: `LIMITS_ACT=0` in `ship.env:44`; with 0 the queue's work is
  under `waitUntil` and cannot reach the answer.
- **The collector**: `gc.freeze` at the step's start and `gc.unfreeze` at its end, nested
  by a counter under the pipeline lock; no threshold is changed, and no other code freezes.
  Cyclic garbage that existed at the freeze waits for the step's end, at most the budget
  for a publish and the sweep's payment for the sweep.
- **An idle tick with no debt** makes one metadata call (`send.py:604-611`).
- **The synthetic tooling**: `path-integer-too-large` is tried only after a 5xx of the API
  Worker has been classed a Worker defect, and needs the server's exact 500 body, the
  Worker's exact not-found body for the route, one content type and a path number outside
  a signed 128-bit integer; the stop rule still counts every other 5xx or missing answer
  of the server, `transient-5xx` included; the slowness rule compares within a size band
  and needs 20 answers of that band; a run's window is its run file's first line and a
  resume keeps to it; quiet hours leave out the test's and the rig's own requests, read
  from the request logs with a timestamp in the filter.

## Not verified

One risk was reasoned about and not tested, so it is not counted above. `cache.ts` now
shares promises between requests of one isolate (`reading`, `inFlight`). Cloudflare ends a
request's pending work when its client disconnects, unless `waitUntil` holds it; the
request that made a shared read holds a `waitUntil` (the limits' observation in
`index.ts`, for up to 30 s), so a shared read that completes within 30 s of a disconnect
settles for its sharers. A read that outlasts that would leave `reading` or an `inFlight`
entry unsettled in that isolate. Worth one run in the real runtime with an aborted first
request.

## Cost estimate

Against the design's cost table (row store writes $18 to $76 a competition season at $1 a
million rows; the plan includes 50 million written rows a month).

| Item | Rows or calls | Cost |
|---|---|---|
| Side index, one-time fill of `main` | at most 2.6 million rows written (six entries a match, three or four a row of the other three tables), about 430,000 rows read, about 215 alarms | at most $2.60 once, and nothing if the month stays inside the included 50 million |
| Side index, one-time fill of `replay` | the same rule on the rows it holds, at its next start | at most the same again |
| A usual upsert | 1 row written where 4 were; 1 more row read | a publish's row writes fall to about a quarter: week 1's about 170,000 rows a publish become about 40,000 |
| A new match | 11 rows written where 5 were | about 18,000 matches a season: about 110,000 more rows, $0.11 a season |
| A competition season's row writes | the design's 18 to 76 million rows, if counted at 4 a row, become about 5 to 19 million | $5 to $19 where the design has $18 to $76, and inside the included rows in most months |
| Background reading of the publish number | no more calls than before: at most one an isolate each 5 s, fewer where requests share one | $0 added |
| Each read's own bookkeeping | about 15 more rows read a read (`meta` twice, the fill's state) | under $0.10 a month at 3 million reads |
| `ClientQueue`, finding 8 | 1 more row written a public request: 0.65 million a month by the design's figure, about 3 million at the rate of the burst findings' hour | $0.65 to $3.10 a month once past the included rows, $0 inside them |

In all: about $2.60 to $5.20 once, a competition season's row writes lower by roughly
three quarters, and at most about $3 a month added by the limits' second write. Not
known: how the design's 18 to 76 million rows were counted (per row sent or per row
written), which decides how much of the fall is against the design's figure and how much
against what production wrote.

## Disposition

Sun 2026-12-20, on `soc/after-prep` (pull request 132). Each probe became a failing test
of the suite first, then the fix; the rules are in
[the interfaces](2026-12-17-server-on-cloudflare-interfaces.md), "Settled after the
preparatory ship".

| Finding | Disposition | Test |
|---|---|---|
| 1. High-C, a payment from an older table directory | Fixed. A payment reads one directory at a fresh check of the index (`db_duckdb.snapshot`); the record keeps the index generation of its newest rows (`tables`); a payment older than it, or of unknown generation, sends nothing, keeps the ledger and notes `row-store-behind` | `test_row_store_changed_rows.py` "a payment from tables older than the last-sent record sends nothing and keeps the debt" (probe 1); `test_duckdb_sync.py` "a snapshot checks the index whatever the API's TTL …", "a snapshot whose directory moved on …" |
| 2. High-C, digests and rows of two generations | Fixed. `_tables_for` reads its objects and its Arrow tables from the one snapshot directory (`objs_from_tables(year, base)`, `arrow_from_tables(year, names, base)`); the fill likewise | "a payment reads its objects and its tables from one directory" (probe 3) |
| 3. High-C, a real change after a release not counted as changed | Fixed by the ruled rule: the record keeps the digest version `g`; a row is owed only for a release when its digest under the same `g` is the record's; one under another `g`, or none, is owed as changed | "after a release a real change whose send failed is owed as changed and a tick pays it" (probe 2); "a release that changes how digests are made is owed as changed"; "the digest version covers every function of rows a digest is made by" |
| 4. Medium, memory never released for a season no longer live | Fixed. After a publish or payment of a season that is not live, its digests and records are let go; held: the live seasons and the teams, one past season more during its publish | "what the step holds of a season no longer live is let go" |
| 5. Medium, no test of a payment's table generation | Fixed by the tests of findings 1 and 2, which pin the snapshot's directory and generation apart from the API's | as findings 1 and 2 |
| 6. Low, the side index's fill reports nothing | Fixed. A raised step is a Sentry error through `lines.error`, then raised again; the meta answer carries `side_index` | `api-worker/test/burst/after_prep.test.ts` "a fill step that raises is a Sentry error …", "the meta answer says how far the fill has come" |
| 7. Low, three burst behaviours untested | Tested: a shared read that fails; a number 30 s old whose reading fails; the fill beside upserts and deletes | `after_prep.test.ts` |
| 8. Low, the limits' second write | Kept, its cost recorded: the leave's write carries the latency figures the line reports, so it is not a plain duplicate. Cost in the plan's "Differences from the approved design", item 13 | none needed |
| 9. Low, a budget spent before the opening heard only through the bounds | As proposed: covered by finding 3's rule, under which a real change keeps the 15-minute bound after a release | as finding 3 |
| Not verified, a shared read whose first requester goes away | Fixed: the request that starts a shared read (or the in-force read) holds it in its own `waitUntil` until it settles | `after_prep.test.ts` "the request that makes a shared read keeps it alive …", "a shared in-force read is kept alive …" (both fail without the fix) |

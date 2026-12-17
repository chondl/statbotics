# The mirror's server on Cloudflare: build plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build and ship the approved design in its six phases. Phases 1 and 2 are planned
here in full: the row store, filled from the pipeline tables and kept current by the
pipeline, answered by the API Worker at the test address (phase 1), then every real API
request copied to the API Worker in the background and compared (phase 2), with nothing a
client or reader sees changed. Phases 3 to 6 are outlined and are detailed when their turn
comes.

**Architecture:** A TypeScript Worker, `statbotics-api-worker`, answers the 12 public routes
and the two page exceptions from a SQLite-backed Durable Object, the row store, which holds
each row's filter columns and its finished JSON answer. The pipeline, still inside the
server, gains one step at the end of each run that sends the changed rows to the row store
in paced batches through an authenticated publish protocol, keeps its own last-sent record,
and checks the row store against the pipeline tables after each publish. In phases 1 and 2
that step runs after everything else the run writes and within a fixed time budget, so the
row store can neither repeat a run nor hold the server for long. The answer comparison
holds the API Worker to the server's answers over a checked-in slice of the real tables,
and live against production.

**Tech Stack:** TypeScript on Cloudflare Workers and Durable Objects (SQLite storage),
`wrangler`, `vitest` with `@cloudflare/vitest-plugin` (workerd run locally),
`@sentry/cloudflare`; the Python 3.11 pipeline (pytest, `requests`); rig scripts in the
Python standard library with `unittest`; GNU make and bash.

**Spec:** [the design](../specs/2026-12-16-server-on-cloudflare-design.md), approved
Thu 2026-12-17, and [its research](../research/2026-12-16-server-on-cloudflare/README.md).
Every shape that crosses between units is fixed in
[the interfaces](2026-12-17-server-on-cloudflare-interfaces.md), whose section numbers this
plan cites ("interfaces 5"). Progress is kept in
[the progress file](2026-12-17-server-on-cloudflare-progress.md). The plan's review is
[the plan review](2026-12-17-server-on-cloudflare-plan-review.md); its findings are folded
in here and its disposition table closes it.

## Differences from the approved design

For the owner to see before phase 1 ships; each is explained under "Decisions this plan
adds".

1. **The replayed match days are published one minute of match time at a time**, not one
   publish per match (decision 11). The design says the two days are run "match by
   match"; one partial run per scored match of a day of up to about 3,000 matches cannot
   finish in the time phase 1 has. The replay keeps each event's rankings and alliances
   as the pipeline tables hold them (TBA's final values; only the ingest writes them and
   the replay runs none) in every publish, so its measured row counts leave out ranking
   moves (15 to 35 rows a match by the design's computed figures).
2. **"Equal under ties" is wider than tied rows** (decision 14): without a `metric`,
   `/v3/matches` with any `district`, and `/v3/team_events` with `norcal` or `socal`, may
   come in any order. The design allows only rows that tie in a sort; the server's order in
   these lists depends on DuckDB's plan for a subquery and is already undefined as built.
3. **New identifiers** the design does not name: the publish number, a row's key, order key
   and row hash, the store names `main` and `replay`, and the client id. They are defined
   in interfaces 3, 5 and 8.4.
4. **A publish builds only the rows that changed**, not the whole season (decided Thu
   2026-12-17: the half-minute a whole-season build costs at every publish is not
   accepted; the whole build is the fill's). The design says a publish costs "seconds the
   sending takes"; building a whole season costs more. Measured Thu 2026-12-17 on an
   aarch64 Linux machine, from the 2026 season's pipeline tables read from production
   (read-only): 48,821 rows (24,341 matches, 11,775 team events, 3,835 team years, 341
   events, 1 year, 8,528 teams) took 28 to 30 s of CPU on one core over two runs
   (`build_rows` 11 s, the matches' board columns `with_boards` 17 s), held about 630 MB
   of Python objects at its peak (`tracemalloc`) and grew the process's resident memory by
   1.1 GB; the stored answers alone are 155 MB.

   **How.** The last-sent record keeps beside each row's hash the digest of what the row
   was built from (the object's field values, and for a match its event's name and week and
   its place in the season's order), under a version of the code that builds rows. Each
   publish digests every object of the season and builds only the rows whose digest
   differs from the record's, the board columns only for those matches: a row whose inputs
   are the record's has the record's hash, so it sends exactly what a whole-season build
   diffed against the record sends. Ranks and percentiles that move across the season
   move their rows' digests. The suite proves the equality batch for batch over partial
   runs of the recorded events, through a refused send and a change of code
   (`backend/tests/test_row_store_changed_rows.py`). The budget now covers building
   (interfaces, section 5): a publish with more to build than fits sends what it built,
   records `row-store-behind`, and the next publishes build the rest.

   **Result**, the same day and machine, the 2026 season's 40,293 seasonal rows (the
   trailing publish: no teams table), the season rated again from its tables, the row
   store a fake in the same process with its own time left out:

   | Publish | CPU | Rows built | Peak of Python objects (`tracemalloc`) |
   |---|---|---|---|
   | Whole season built (as before) | 21.8 s | 40,293 | 623 MB |
   | After one scored match (a qualification match of a championship division) | 4.3 s | 2,522, the rows it changed | 138 MB, the fake row store's copies of the rows sent included |
   | After a run that changed nothing | 3.0 to 3.1 s | 0 | 26 MB |

   The part that does not shrink with the change is the digests of the whole season, 1.3
   to 2.7 s of CPU at every publish (pickling every object's fields; the season's order
   0.2 s of it); building is under 1 ms a row. So the step still holds the interpreter
   for about 3 to 4 s at a publish of a full season, inside its budget of 15 s.

   **What a stopped publish owes** (decided Thu 2026-12-17, after the review of this
   change, [the changed-rows review](2026-12-17-server-on-cloudflare-changed-rows-review.md)).
   A new release changes the code version and builds every row again (about 20 s of CPU
   for 2026). Three rules keep a publish the budget stops from leaving a real change
   unsent with nothing to bring it: (a) a publish builds the rows whose inputs changed
   first, with the deletes, and the rows built again only because the code changed
   after them, so a real change never waits behind a rebuild; (b) what a publish planned
   and did not bring to the record is kept per season in the ledger of what is owed
   (interfaces, section 6.4), paid by the next publish of the season and by the daily
   sweep, which pays every season the ledger holds with no budget, from its pipeline
   tables; a past season, which publishes only at its reprocess, so ends caught up within
   a day without anyone acting; (c) the ship does not run the fill after a release:
   every release changes the code version, so the ship would run the fill at every ship,
   pausing the scheduled jobs for the fill's length each time, while a rebuild of the
   live seasons fits in their next few publishes and the sweep pays the rest the same
   day. The note `row-store-behind` gives the rows owed in its log line and is expected
   for a publish or two after a ship; the run figures `row_store_owed` and
   `row_store_owed_age_s` carry the ledger's size and its oldest debt's age; a debt older
   than 26 h (the sweep's day and 2 h of slack) is the failure `row-store-owed`. The check
   after a publish also builds a sample of 50 rows the publish did not build and
   compares them with the record, so a row a wrong digest skipped is `row-store-differs`.
   The first publish after the fill builds again, and does not send, the rows whose
   values a run holds in other types than its tables (an int in a float column, JSON
   read back). A step that fails before its plan (a last-sent record that cannot be
   read) writes no ledger entry; it is the failure `row-store-failed`, and for a past
   season the fill repairs it.
5. **The test address is open to reads in phase 1.** Publishing needs the token; reading
   does not, and every read that the cache does not hold reaches the one row store. The
   cache key holds only the parameters a route takes (FastAPI ignores the rest), so a
   varying unknown parameter no longer defeats the cache, but distinct real queries still
   reach the row store. The per-client limits arrive, logging only, in phase 2 as the design
   plans; until then a client that sends many distinct reads can keep the row store busy and
   delay the pipeline's batches (a delay the budget bounds, recorded `row-store-behind` or
   `row-store-failed`). This is phase 1's known exposure.

6. **A cost the design did not list: the limits' queue objects** (`ClientQueue`, phase 2
   on). The design's cost table has no line for them. Estimated Thu 2026-12-17 from the
   code at production's rate of about 32,000 public API requests a day (0.96 million a
   30-day month, every one copied in phase 2), at Cloudflare's prices read that day
   (Durable Objects on the Workers Paid plan: 1 million requests a month included, then
   $0.15 a million; 400,000 GB-s of duration included, then $12.50 a million GB-s, billed
   at 128 MB an object while it runs or is idle but cannot hibernate, and not while it
   could hibernate; SQLite rows written: 50 million included).

   | What | Per API request | A month | Cost |
   |---|---|---|---|
   | Queue object requests | 2 (`enter`, `leave`) and at most 1 alarm | 1.9 to 2.9 million | with the row store's own (up to 1.9 million), 2.8 to 4.8 million, less the 1 million included: **$0.27 to $0.57** |
   | Queue object duration | two short calls, each a few milliseconds of the object's work and its storage write (about 10 ms in all, up to 15 ms when the object wakes from hibernation and reads its figures); no timer and no open call keeps it awake in between (logging without acting sets none), so it can hibernate at once | about 0.0013 to 0.0019 GB-s, so 1,200 to 1,800 GB-s | **$0** while the row store's own duration and these stay inside the 400,000 GB-s included; past it, Cloudflare bills the excess rounded up to a million GB-s, $12.50 |
   | Queue object rows written | 1 to 3 (its interval's figures, its alarm, the delete) | 1 to 3 million | $0, inside the 50 million |

   **About $0.30 to $0.60 a month.** The phase 2 review's estimate of $5 to $10 assumed each
   request held its client's object in memory for about 10 s; by design it no longer does
   (the queue sets no timer in observe-only mode and answers each call at once). Not
   measured on Cloudflare: the duration per call is an estimate from the code, to be read
   from the account's Durable Objects usage after the switch ship.

7. **The replay runs slices of match days, not whole days** (decided Thu 2026-12-17,
   after the first run). The design's two days replayed in full are replaced by a slice of
   each: publish 0, then the day's first `PUBLISHES` minutes, a bound the job refuses to
   start without, with the slice's upserts and deletes printed before it writes. The
   question, how reads behave while publishes write, needs a slice; a whole day is long
   and dear. 2026-03-07, the busiest day of week 1, changes the whole season's 40,000 rows
   at every publish (week 1's matches make the season's score average, from which every
   starting rating is made, as the design's week 1 figure says), about 170,000 rows
   written, so the day would take about 18 hours and write about 94 million rows, about
   $94. The replay also overstates production's volume: it holds every later match of the
   season unplayed, and the tables do not say which schedules production then held, so
   those rows stay (23,747 of the 39,916 rows of 2026-03-07's first publish). The first day
   of week 1 cannot be replayed (its start holds no scored week 1 match to make the
   season's score spread from) and is refused.

   **Measured** from the cancelled run of 2026-03-07 (Thu 2026-12-17, 34 publishes after
   publish 0, about 37,000 to 40,000 rows each, 65 to 92 s each): 2,854 probe lines; the
   lookup's 50th percentile 256 ms, 90th 471 ms, 99th 838 ms, longest 3,575 ms; the bulk
   page's 99th 1,030 ms; 80 probes failed (7 of the page, 73 of both), nearly all at 07:00
   and 07:01 PT during publish 0, before a probe year was committed. The verdict, from the
   lookup's 99th percentile, is "paced batches hold" (at or under 1,000 ms): two row stores
   taking turns are not built on this evidence, though the 99th percentile is close to the
   line, under a volume above production's own in week 1. **Still to run:** a slice of
   2026-03-21, the busiest day of weeks 2 to 8 (2,300 to 4,500 rows a publish), after the
   ship carrying the bound and before phase 3's preparatory ship removes the publish probe
   that times its reads.

## Global constraints

The repository's rules that bind every unit and every step:

- **`make ship` is the only deploy, and every deploy is identical**
  ([DEPLOY.md §1](../rig/deploy/DEPLOY.md)). The API Worker is uploaded by `make ship`
  from phase 1 on and the two proxy Workers from phase 2 on; no `wrangler deploy`, `gcloud
  run deploy` or `deploy.sh proxy` by hand. Units never ship and never reach Cloudflare,
  Google Cloud, GitHub or Sentry; only the coordinator does, at the steps this plan names.
- **A phase leaves production's behaviour as it was until the design says otherwise.** In
  phases 1 and 2 every client is answered by the server; the API Worker answers only at the
  test address; the API addresses' routes keep naming `statbotics-proxy` (checked inside
  `make ship`, interfaces 11). A row store that fails costs a client nothing: the send runs
  after the snapshot, never makes a run happen again, and holds the server's process for at
  most `ROW_STORE_SEND_BUDGET_S` (15 s) a publish (interfaces 5 and 6.3).
- **The Fallbacks rule** ([the root CLAUDE.md](../../../CLAUDE.md#fallbacks)): when something
  expected is absent, find out why and fix the writer; no catch that carries on, no default
  for data that should be there, no second address. Every flagged site is on the
  allowed-fallbacks list (`backend/tests/data/allowed_fallbacks.json`); the Python guard
  (`backend/tests/test_allowed_fallbacks.py`) and the TypeScript guard
  (`frontend/tests/fallbacks.test.mjs`, whose scope gains `api-worker/src/**` at step 0,
  interfaces 12.3) fail on any site the list does not hold. The one designed catch the
  plan adds is the send's (decision 6), `kept` on the list. Each unit edits only its own
  files' entries and reports its counts; the coordinator sets both guards' `PINNED` counts
  and the list's `"round"` at each merge. The review lens is in every review brief and the
  brief line in every unit's brief, verbatim from the root CLAUDE.md.
- **Prepared files change only by adding.** Phases 1 and 2 write no prepared file and change
  none; the edge check's test file lives under `test/` in the site bucket, read by no page,
  and is deleted by the check.
- **The static-files rule.** No page's request reaches a Worker, in any phase; the two page
  exceptions keep calling the API address, which the server answers until phase 3.
- **Secrets come from environment variables only**, named, never printed, never written to a
  file: `POPCORNPENGUINS_CLOUDFLARE_API_TOKEN`, `POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID`,
  `CLOUDFLARE_API_TOKEN` and `CLOUDFLARE_ACCOUNT_ID` (the legacy account, phase 2 on),
  `SENTRY_AUTH_TOKEN`, `TBA_AUTH_KEY`. A tool that needs a missing one fails naming it.
  `ROW_STORE_TOKEN` and `COPY_TOKEN` are in no operator's environment: they are made by a
  rig command and kept in Google's secret store and the Workers, and a rig command that
  needs one reads it into its own process and sends it in a header, never on a command
  line (interfaces 11). Every `wrangler` call on the primary account maps the primary
  account's variables explicitly (interfaces 11).
- **No route and no log line prints the environment**, a secret, an `Authorization` header
  or the copy token; the publish protocol's refusal bodies name nothing of the request.
- **Tests are fast and contained.** Nothing reaches outside the machine; each outside system
  has a fake (interfaces 12) and one calibration run against the real thing during the
  build; the Worker suite's configuration refuses every outbound `fetch`. No test's length
  is set by a production timer: `ROW_STORE_PAUSE_S`, `ROW_STORE_RETRY_S`,
  `ROW_STORE_SEND_BUDGET_S`, the 5-second publish-number read, the 30-second queue wait,
  the per-minute budget and the five-minute line interval are settings or clocks the tests
  set. A passing run prints little more than its count and time; the whole of `make test`
  stays within a few minutes, the new `make test-api-worker` within one.
- **Documents**: impersonal, the design's terms, Markdown cross-references as links, times
  Pacific with weekday and date. Nothing in the public repository names the owner's
  machines or accounts' secret values.

## Review focus

The five inputs no unit's main tests exercise that are most likely to bite a client or the
mirror, each pinned by a test in the owning unit:

1. **A row store that refuses or hangs part way through a publish**: the run's prepared
   files and snapshot are already written, the run is not repeated, the send gives up within
   its budget with `row-store-failed` on record, and the next publish sends the accumulated
   difference, after which the check agrees. P1, `test_row_store_publish.py` "a send refused
   after two of five batches records `row-store-failed`, repeats no run, and the next
   publish sends the rows still owed and the check agrees"; "a row store that does not
   answer holds the run for no longer than the budget".
2. **Parameters FastAPI reads in its own way**: `elim=yes`, `limit=1.0`, `team=`, a
   parameter given twice, an unknown parameter, percent-encoding, `metric` naming a column
   of another table. The API Worker answers each with the server's status and bytes. C1
   generates them into the edge-case set; W1, `params.test.ts` "every parameter form of the
   edge-case set is read as FastAPI reads it".
3. **Thirty-three bulk pages of 5.8 MB at once at one isolate**: each answered whole, none
   held in memory twice, the cache put in the background. W1, `bulk.test.ts` "33 bulk pages
   of 1,000 rows of 6 KB answered at once are each whole and none fails".
4. **The publish protocol asked wrongly, or a Worker holding no token**: no token, a wrong
   token, the Worker's own token unset or empty, a body that does not parse, an unknown
   table or column, a batch over the limit, a commit of a publish never opened. Nothing is
   written, the answer names nothing of the request, no line holds the token. W1,
   `publish.test.ts` "each refused call writes nothing and its line holds no header"; "with
   `ROW_STORE_TOKEN` unset or empty every call is 401 and nothing is written".
5. **An answer made while a publish writes**: it may hold rows of two publishes (accepted by
   the design) but never an error, it is cached under the number in force, and the commit
   makes the next identical request read the row store again within 5 seconds. W1,
   `cache.test.ts` "an answer made during a publish is cached under the old number and the
   first request 5 s after the commit reads the row store".

## How the build runs

**Units** are cut by independence: two units are separate only when each can be built
without the other's result. Each is built by one builder in its own worktree on
`build/soc-<unit>`, cut from the build branch after step 0, against the interfaces alone;
the coordinator merges. File ownership is interfaces 14. Step 0 writes everything two
units would otherwise wait on: the schema, the protocol's contract vectors and its Python
fake, the Python and TypeScript skeletons, the settings with the roll's lines, and the
guard's new scope.

| When | Units that start together |
|---|---|
| after step 0 | phase 1: W1, W2, W3, P1, C1, D1 |
| after P1 and W2 have merged | P2 (its main test needs both units' real code) |
| if the timing rule calls for it (phase 1, coordinator step 9) | T1 |
| after phase 1 is verified in production | phase 2: Q1, Q2, Q3, Q4 |

**Commands**, `<lane>` being the unit's worktree:

| Name | Command |
|---|---|
| B | `make -C <lane>/docs/superpowers/rig/deploy test-backend` |
| B1 | `uv run --directory <lane>/backend --no-project --python 3.11 --with-requirements requirements.txt --with pytest --with httpx==0.24.1 python -m pytest tests/<file> -q` |
| A | `make -C <lane>/docs/superpowers/rig/deploy test-api-worker` |
| A1 | `yarn --cwd <lane>/api-worker -s vitest run test/<folder>/<file>` |
| F | `make -C <lane>/docs/superpowers/rig/deploy test-frontend` |
| D | `make -C <lane>/docs/superpowers/rig/deploy test-deploy` |
| D1 | `python3 -m unittest discover -s <lane>/docs/superpowers/rig/deploy -p <file>` |
| all | `make -C <lane>/docs/superpowers/rig/deploy test` |

Until D1 has merged, A runs as `yarn --cwd <lane>/api-worker install --frozen-lockfile`
then `yarn --cwd <lane>/api-worker -s vitest run`. Set `UV_CACHE_DIR` and `YARN_CACHE_FOLDER`
to one shared cache per machine, never pruned while units run.

**What cannot be used twice at once:** the Cloudflare account, the Google project, Sentry,
the row store, the replay row store, the Cloud Run jobs and `make ship` are the
coordinator's alone. No unit binds a fixed port: the local runtime of
`@cloudflare/vitest-plugin` runs in process. The page suite (`make test-pages`,
ports 6246 to 6248) is untouched by phases 1 and 2 and runs once at the join.

**Rules for every unit.** Read the design sections the unit cites, the whole interfaces
page, [the root CLAUDE.md](../../../CLAUDE.md) and [backend/CLAUDE.md](../../../backend/CLAUDE.md).
Do not change a shape of the interfaces; if one is unworkable, take the nearest workable
one and put it first in the report under "Interface deviations". Tests first, named as
below. A test may stand in for another unit's function only at the seams the interfaces
name (`boards.season_board_columns` for P1, interfaces 6.1). Edit files only with the Edit
and Write tools; shell commands are one plain command with absolute paths, no `cd … &&`,
no `rm` on paths built from variables, no `eval`, no heredocs that write files, no `pkill
-f`. Classify every flagged site in the unit's files and leave the pins alone, reporting
the counts. A degradation the design or this plan did not decide is not built; it goes in
the report under "Undecided degradations". Finish with the suites the unit touches
passing, quoting their last lines. Report: branch, last commit, done, not done, interface
deviations, undecided degradations, the allowed-fallbacks counts, files touched outside
ownership.

**Records:** the coordinator keeps [the progress file](2026-12-17-server-on-cloudflare-progress.md)
current at every merge, ship and check, with the evidence (a ship log's last line, a
command's summary line, a PR number). Each ship's output is its ship log
(`docs/superpowers/rig/deploy/ship-logs/`, ignored by git).

---

## Phase 1: the row store, filled from Google

**What must be true before starting:** the design approved (Thu 2026-12-17); `cph-staging`
shipped and `make failure-check` passing; `POPCORNPENGUINS_CLOUDFLARE_API_TOKEN`,
`POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID` and `gcloud` credentials in the coordinator's
environment; the Workers Paid plan (in place). The edge check alone also waits for the
deploy token's permission to purge the zone's cache and edit its cache rules (the design's
"What you need to do", item 2).

**What ships:** the API Worker and the row store at the test address; the publish step in
the pipeline, first switched off (`ROW_STORE_SEND=0`), then on after the fill; the fill and
replay jobs; the checks and rig commands. A client or reader sees nothing.

### Step 0 (coordinator)

As interfaces 15. Its output is one commit on the build branch; it deploys nothing.

- [ ] `test_row_store_schema.py`, then `schema.py` and `schema.json`. B1 passes.
- [ ] `row_store_protocol.json`; `test_row_store_protocol.py`, then `fake_row_store.py`. B1
      passes.
- [ ] The Python skeleton of `backend/src/row_store/`.
- [ ] `test_settings.py` cases, then the settings; `test_ship_target.py` cases, then the
      roll's and the jobs' lines of the `Makefile` and `ship.env`. B and D pass.
- [ ] The guard's sample tests, then its new scope and rule; `test_documents.py` and the
      root CLAUDE.md. F's guard and B pass.
- [ ] The API fixture's Parquet and `requests_real.txt` from production, read-only, with
      `make_api_fixture.py`; the commands and sizes in the progress file.
- [ ] `api-worker/` with every exported signature and `not built` bodies; `test/step0/`;
      `yarn install`; A passes; `yarn -s tsc --noEmit` passes.
- [ ] Commit.

### W1 The row store and the API Worker

Design: "The API Worker and the row store", "Heavy clients" (cache only), "Writes against
reads in the row store", "Errors, latency lines and tests". Files: interfaces 14, row W1.
Produces interfaces 3 (DDL), 5 (Worker and object side), 7.1 to 7.4, 7.6, 7.7.

- [ ] `test/w1/protocol.test.ts`, against `RowStore` in the local runtime: "every contract
      vector of `row_store_protocol.json` gives its status and answer"; "a boolean column is
      stored as 0 or 1"; "a batch is one transaction: a batch with one bad row writes none";
      "every stub is got through `rowStore`, which passes `locationHint: enam`". A1: fail.
- [ ] Implement `row_store.ts` (tables from `schema.ts`, `meta`, the publish methods,
      `check`, `keys`). A1 passes. Commit.
- [ ] `test/w1/publish.test.ts`: "each refused call writes nothing and its line holds no
      header" (no token, wrong token, unparsable body, unknown table or column, batch over
      `ROW_STORE_BATCH_ROWS`, commit never opened, unknown store); "with `ROW_STORE_TOKEN`
      unset or empty every call is 401 and nothing is written"; "calls reach the store
      their path names, `main` or `replay`"; "`POST /_row-store/main/sentry-test` calls
      `lines.sentryTest` once". Implement `publish.ts`. Commit.
- [ ] `test/w1/routes.test.ts` over a handful of hand-made rows loaded through the protocol:
      "each of the 12 routes and the seven roots answers from `main`"; "an absent row is the
      server's 404 body"; "an unknown metric is the server's 400 body naming the table";
      "`/v3/data/*`, `/v3/site/update_curr_year` and unknown paths are 404"; "every answer
      carries `access-control-allow-origin: *` and `x-statbotics-release`"; "a request the
      row store fails is a 500 and one call of `lines.error`". `test/w1/params.test.ts`:
      "every parameter form of the edge-case set is read as FastAPI reads it" (until C1
      merges, a hand-written list of the forms of Review focus 2; at the join, every line of
      `requests_edge.txt` against `answers.jsonl`); "bounds come from `meta.curr_year`".
      `test/w1/queries.test.ts`: "with no metric the order is `ord`"; "with a metric, rows
      without it are left out and ties are ordered by `ord`"; "a metric sort reads no body
      before the page is chosen" (each shape's plan read with `EXPLAIN QUERY PLAN`);
      "`/v3/matches` filters any district through events; `/v3/team_events` filters the
      halves through events"; "`year`'s metric is read from `cols`"; "`teams` reads the
      newest season's rows". Implement `routes.ts`, `params.ts`, `queries.ts`, `index.ts`.
      Commit.
- [ ] `test/w1/cache.test.ts`, the clock and `caches.default` of the local runtime: "an
      identical request is answered from the cache"; "the publish number is read at most every
      5 s"; "an answer made during a publish is cached under the old number and the first
      request 5 s after the commit reads the row store"; "only 200, 400, 404 and 422 are
      kept"; "when the row store cannot be reached, a cached request is answered and any
      other is a 5xx". Implement `cache.ts`. Commit.
- [ ] `test/w1/bulk.test.ts`: "33 bulk pages of 1,000 rows of 6 KB answered at once are each
      whole and none fails". `test/w1/store_timing.test.ts`: "every answer from the row store
      carries its query time, the object's age and its idle time; the first after a start
      says so". Commit.
- [ ] `test/w1/publish_probe.test.ts`: "each batch starts one lookup and one bulk page
      against the same row store, bypassing the cache, and one `publish-probe` fact is handed
      to `lines.publishProbe`"; "a probe read that fails does not change the batch's answer
      and sets `probe_failed`"; "with `PUBLISH_PROBE` 0 there is no probe".
      `test/w1/idle_probe.test.ts`: "the scheduled handler reads at 00, 01, 03, 07 and 15
      UTC and at no other hour"; "with `IDLE_PROBE` 0 it reads nothing". Implement. A
      passes. Commit.

### W2 The page exceptions

Design: "The two page exceptions of the static-files rule … are answered by the API Worker
too". Files: interfaces 14, row W2. Produces interfaces 7.5 and the matches table's extra
columns (interfaces 3). The boards' rules keep their one definition in
`src/site/records.py`: the pipeline computes each match's place on each board, and the
Worker only filters and sorts.

- [ ] `backend/tests/test_row_store_boards.py`, over the recorded 2026 events of
      `tests/data/tba` run through the pipeline as the existing record tests do: "for every
      scope of the noteworthy route's parameters over the season, ordering the scope's
      matches by each board's `nb_` column then `order_key` gives `match_boards`' lists";
      "`board_rows` holds `match_record_row` for each offered board"; "a match not completed
      has every `nb_` column NULL"; "adding a later completed match changes no earlier
      match's `order_key`". B1: fail. Implement `boards.py`. B1 passes. Commit.
- [ ] `backend/scripts/make_board_vectors.py` writes
      `backend/tests/data/row_store_board_vectors.json` (matches and events rows of the
      recorded events, the noteworthy and upcoming parameters, the server's answers, with
      the clock fixed); in W2's worktree it serialises rows with `answer.answer_json` once P1
      has merged and with `json.dumps` of `to_dict()` in FastAPI's form until then; the
      coordinator makes it again at the join. `test/w2/upcoming.test.ts` and
      `test/w2/noteworthy.test.ts`: "each vector's answer is the server's, byte for byte";
      "upcoming reads only `meta.upcoming_seasons`, from `now` minus five minutes";
      "noteworthy's part boards are in `records` only for `meta.breakdown_seasons`".
      Implement `src/site/`. A1 passes. Commit.

### W3 The Worker's lines and their readers

Design: "Errors, latency lines and tests", "Heavy clients" (the limits' log shape, used in
phase 2). Files: interfaces 14, row W3. Produces interfaces 8 and the readers of
interfaces 11.

- [ ] `test/w3/lines.test.ts`, with a recording transport and a clock: "one summary line per
      family per isolate per interval, with the server's attribute names and buckets"; "a
      request of 1 s or more is a slow line, its path cut to `PATH_BYTES`"; "publish-probe
      and idle-probe facts are lines of interfaces 8.2 and 8.3, `probe_failed` included";
      "`error` sends one Sentry error per route family and cause a day, with the path and
      query and no header"; "`sentryTest` sends one `sentry-test` line and one test error";
      "a line that cannot be sent is counted on the next summary and fails no answer"; "no
      line holds a header, the token or an IP address". A1: fail. Implement `src/lines/`.
      Commit.
- [ ] `test_sentry_setup.py`, against recorded Sentry answers: "`api-latency` prints the
      server's and the API Worker's lines side by side by `part`"; "stalls and gaps are read
      from the server's lines only"; "`row-store-timing` prints each store's lookup and page
      percentiles during publishes, the longest publish's writes and the lines with
      `probe_failed`, and the verdict line from the lookup's 99th percentile: `paced batches
      hold` at 1 s or under, `two row stores taking turns` over"; "`idle-probes` prints one
      line per probe with its gap". D1: fail. Implement in `sentry_setup.py`. D passes.
      Commit.

### P1 The publish step

Design: "A publish writes only what changed", "Rows change in place", "After each publish a
check compares", phase 1 "What ships" and "The way back". Files: interfaces 14, row P1.
Produces interfaces 4 and 6.1 to 6.5 and the kinds, sources and figures of interfaces 1.
Consumes the settings, the fake row store and the skeleton step 0 wrote; stands in for
`boards.season_board_columns` at the `with_boards` seam.

- [ ] `test_row_store_answer.py`: "`answer_json` of every fixture row equals the server's
      route answer for that row, byte for byte" (the app's test client over the API
      fixture). `test_row_store_rows.py`: "rows built from a run's objects equal rows built
      from the Parquet the run wrote"; "`ord` sorts as the server's order with no metric";
      "`teams` rows come only with the newest season's teams"; "`h` changes with any column
      or the body"; "`with_boards` adds the extra columns to matches rows and remakes their
      hashes". B1: fail. Implement `answer.py`, `rows.py`, and `make_fixture_rows.py`.
      Commit.
- [ ] `test_row_store_client.py` against the fake: "a 5xx is tried again after each wait of
      `ROW_STORE_RETRY_S` and raises after the last, and a call answered on a later try
      counts `row_store_retries`"; "401, 400, 404 and 409 are not retried"; "each call's
      time-out is the smaller of `ROW_STORE_TIMEOUT_S` and the budget left, and no call
      starts once it is spent"; "no exception's text holds the token". Implement
      `client.py`. Commit.
- [ ] `test_row_store_send.py`: "a publish sends exactly the rows whose hash changed and
      deletes the rows gone"; "batches hold at most `ROW_STORE_BATCH_ROWS` rows and go table
      by table in the interfaces' order, with a pause of `ROW_STORE_PAUSE_S` after each";
      "a send stopped by the budget commits what was sent, returns incomplete and lists the
      acknowledged rows"; "a refusal raises with the acknowledged rows attached";
      "with `ROW_STORE_SEND` 0 nothing is sent and nothing recorded"; "the last-sent record
      takes every acknowledged row, by generation, `no-store`". Implement `send.py`,
      `record.py`. Commit.
- [ ] `test_row_store_publish.py`, through `process_year` with the existing fakes and the
      row store's fake: "each of the five publish places sends its season's rows after every
      prepared file and the snapshot"; "a send refused after two of five batches records
      `row-store-failed`, repeats no run, and the next publish sends the rows still owed and
      the check agrees"; "a row store that does not answer holds the run for no longer than
      the budget, records `row-store-failed`, and the run's files and snapshot are as
      without it"; "a send stopped by the budget records the note `row-store-behind`";
      "`refresh_teams` sends the teams table alone"; "a past season's recompute sends its
      season and no teams". `test_row_store_check.py`: "a check that agrees records
      nothing"; "a differing count or checksum records `row-store-differs`"; "an incomplete
      send runs no check". Hook `publish_rows` into `src/data/main.py`; add the kinds and
      titles to `failures/__init__.py`, the sources to `sources.json`, the figures to
      `figures.py` (`test_run_lines.py` passes); the send's catch `kept` on the
      allowed-fallbacks list, deciding section this plan's decision 6. B passes. Commit.
- [ ] `test_row_store_fill.py`: "the fill brings a row store holding stale, extra and
      missing rows to the tables, writes each record, and prints one equal line per table";
      "`--check-only` sends nothing"; "the fill runs with no budget". Implement `fill.py`.
      Add "The row store" to `backend/CLAUDE.md` (what the step does, where it runs, how it
      fails, the budget). B passes. Commit.

### P2 The replay of two match days (after P1 and W2 have merged)

Design: phase 1, "No match is played between Sat 12-19 and the competition season … Phase 1
therefore replays two", and "The rows each real publish changes are counted, and a test in
the suite runs the pipeline through one match and through the next". Files: interfaces 14,
row P2. Consumes interfaces 6.1 to 6.3 as built by P1 and W2.

- [ ] `test_row_store_replay.py`, over the recorded 2026 events of `tests/data/tba`:
      "one match after another changes the rows the next publish sends, counted per table"
      (the suite's measured write figures, asserted against the counts the test computes
      from the two runs' tables); "publish 0 brings the replay row store to the season as at
      the day's start, from the store's own keys"; "each later publish holds the matches of
      one minute of the day, masked before it as unplayed, with rankings and alliances as at
      the day's start"; "the replay sends only to the replay row store, asks TBA nothing,
      keeps its record in memory, and writes nothing to Google's storage or the site bucket
      (its failure record in the private bucket excepted)"; "`--batch-rows` and `--pause-s`
      override the settings for this run alone"; "`--list-days` prints each match day of
      the season with its scored matches". B1: fail.
- [ ] Implement `replay.py`. B passes. Commit.

### C1 The answer comparison

Design: "Compatibility is proved by the answer comparison", phase 1 "How it is verified",
"Found along the way" (the `/v3/year` 5xx). Files: interfaces 14, row C1. Produces
interfaces 9.

- [ ] Find the cause of the `/v3/year` routes' 5xx answers in production (the latency lines'
      route errors, `make sentry-open`; read-only) and fix it where it is written, with a
      test in `test_api_errors.py`'s manner naming the cause. B passes. Commit.
- [ ] `make_edge_requests.py` and `requests_edge.txt` (interfaces 9.1);
      `test_api_answers_recorded.py`: "`answers.jsonl` holds the server's answer over the
      API fixture for every line of both request files, with the clock fixed"; record
      `answers.jsonl`. B1 passes. Commit.
- [ ] `test/c1/compare.test.ts`: "equal bytes are equal"; "a metric sort with a tie run in
      another order is equal under ties"; "a tie run cut at the page's end holding other rows
      of the run's value is equal under ties"; "`/v3/matches` with any district and
      `/v3/team_events` with a half, without metric, in another order are equal under
      ties"; "any other difference differs, with its first JSON pointer". Implement
      `src/compare/`. Commit.
- [ ] `test/c1/answers.test.ts` (interfaces 9.2). It passes at the join, once W1, W2 and P1
      have merged and the coordinator has made `rows.jsonl`.
- [ ] `scripts/compare-live.ts` (interfaces 9.3), with `test/c1/compare_live.test.ts`
      against two local stand-ins: "a difference asked again that agrees is not counted";
      "the summary line and exit status"; "`--headers` prints each differing header but the
      ones the Worker adds on purpose". A passes for C1's own files. Commit.

### D1 Deploy, rig and documents

Design: "Deploys", "Differences from the code as built" (the deploy guide, the root
CLAUDE.md), phase 1 "How it is verified" (the edge check). Files: interfaces 14, row D1.
Produces interfaces 11. Step 0 has already written the roll's lines; D1 owns
`test_ship_target.py` from step 0 on.

- [ ] `test_ship_target.py`: "the first part runs `api-worker-deps` and `deploy-api-worker`
      after `upload-tool` and before `roll`"; "`deploy-api-worker` sets
      `CLOUDFLARE_API_TOKEN` and `CLOUDFLARE_ACCOUNT_ID` from the primary account's and
      passes the release, the server's DSN and both probe switches as `--var`"; "the second
      part runs `api-worker-check`"; "`check-deploy-src` refuses uncommitted changes under
      `api-worker`"; "`row-store-fill` pauses the scheduled jobs and resumes them, also on
      failure"; "the fill and replay jobs are given every required setting";
      "`row-store-timing` and `idle-probes` call `sentry_setup.py`"; "`test` runs
      `test-api-worker` and prints its time". D1: fail. Implement in the `Makefile` and
      `ship.env`. Commit.
- [ ] `test_api_worker_check.py`: "the check passes when the test address answers `/v3`
      with the release's header within its bound"; "it fails when an API address's route
      names another Worker than `API_ADDRESSES_SERVED_BY`"; "a slow or refused read is
      tried again within the bound". `test_row_store_token.py`: "with no secret, it creates
      one, passes the value only through standard input, and grants the compute account
      access"; "run again it makes no new value, ensures the grant, and copies Google's
      latest into the Worker when the Worker exists"; "`ROTATE=1` adds a new version and
      prints that a ship must follow"; "the token appears in no output, argument or file";
      "every `wrangler` call maps the primary account's variables"; "a missing environment
      variable fails naming it". `test_api_worker_sentry_test.py`: "the token is read from
      Google's secret store into the process and sent in a header, never on a command line
      or in output". `test_edge_copy_check.py` with an opener stand-in: "the test file is
      written with `cache-control: public, s-maxage=86400, max-age=60`, read until the edge
      holds it, rewritten, read again old, purged, and the time to the new bytes printed";
      "the file is deleted at the end, also after a failure"; "a refused purge fails naming
      the missing permission". Implement `api_worker_check.py`, `row_store_token.py`,
      `api_worker_sentry_test.py`, `edge_copy_check.py` and the `deploy.sh` step. D passes.
      Commit.
- [ ] The root CLAUDE.md describes the API Worker at the test address and the row store
      (the server's description and the static-files rule stay as they are until phase 3).
      `DEPLOY.md`: the API Worker, the row store, the publish step, its switch and budget,
      the new targets, the token steps, the fill and the replay, in the sections where each
      belongs (§1's checks inside `make ship`, §6, §7, §9); `test_rig_documents.py` passes
      (every `make` target named exists). B and D pass. Commit.

### The coordinator, through phase 1

1. [ ] Merge the units into the build branch, setting `PINNED` and `"round"` at each merge.
       After W2 and P1 have merged: `uv run … python backend/scripts/make_fixture_rows.py`
       (rows.jsonl) and `… make_board_vectors.py` (the vectors), then
       `test_api_fixture_rows.py` ("both files are their scripts' output"); then start P2,
       and merge it. Run `all` once at the join (the C1 answers test included). Record each
       suite's time; a total past a few minutes is a finding fixed before the PR.
2. [ ] One review of the whole branch with the review lens, by a fresh reviewer given the
       design and the code; findings fixed.
3. [ ] `make row-store-token`: the secret created at Google and the compute account granted;
       the Worker does not exist yet. Open the PR into `cph-staging`, merge, `make ship`
       (`ROW_STORE_SEND=0`): the API Worker at the test address, the token attached to the
       service by the roll, the publish step present and off. Record the ship log's last
       line.
4. [ ] `make row-store-token` again: `worker set`. The calibration run (interfaces 12): the
       contract vectors against the replay row store, numbers relative to the first answer;
       `make api-worker-sentry-test`; `calibration.json` updated in a PR, merged, shipped.
5. [ ] `make row-store-fill` (the scheduled jobs paused for its length): every line
       `equal=yes`. Record the count of lines and the job's time.
6. [ ] A PR setting `ROW_STORE_SEND=1` in `ship.env`; merge; `make ship`. Then
       `make row-store-fill CHECK_ONLY=1`, every line `equal=yes`, so nothing published
       between the fill and the ship is missing.
7. [ ] `make compare-live` and `make compare-live HEADERS=1`: `D` is 0, or each difference
       is found, fixed at its cause and asked again; the boolean column's calibration read
       here. Recorded with the summary line.
8. [ ] `make replay-match-day DAY=list`; replay a slice (`PUBLISHES=`, difference 7) of the
       busiest match day of week 1 and of the busiest day of weeks 2 to 8, first with the
       settings of `ship.env`, then with batches of 100, 250 and 1,000 rows; each run starts
       with its publish 0 at the day's start; `make row-store-timing STORE=replay` after
       each. Record each run's lines. Week 1's slice is the cancelled run of 2026-03-07
       (difference 7); 2026-03-21's is still to run.
9. [ ] Apply the design's rule: with the largest batch that keeps a publish's row writes
       under 10 seconds, is the lookup's 99th percentile during publishes over 1 second? If
       not, set that batch and pause in `ship.env` and ship; paced batches hold. If so,
       start T1. Record the figures, the bulk page's beside them, and the outcome.
10. [ ] `make idle-probes` after three days, with the store timing of each slow first
        request: record the cause found (the object's start after eviction, or another), and
        the change it calls for, which is built and shipped as a fix of its own before
        phase 3.
11. [ ] `make edge-copy-check`, once the deploy token may purge: record whether the edge
        held the copy until the purge and the time to the new bytes.
12. [ ] Over every real publish of the phase: `make failure-check` names no
        `row-store-differs` or `row-store-failed`; `make runs` shows `row_store_checked` on
        each publishing run and `row_store_retries`; record the rows each real publish
        changed, per table, from the run lines, beside the design's computed figures.
13. [ ] Mark phase 1 verified in the progress file when 7, 9, 10 and 12 hold and a last
        `make row-store-fill CHECK_ONLY=1` prints every line `equal=yes`; 11 may follow
        (decision 9).

### T1 Two row stores taking turns (only if step 9 calls for it)

Design: "Writes against reads in the row store", second column. Built against the same
interfaces with these additions, fixed at the start of T1 in the interfaces page: objects
`main-a` and `main-b`; `meta` in a third object `pointer` holding the store read; the
publish writes the store not read, flips the pointer at commit, then brings the other up to
date from the same batches; the API Worker reads the pointer at each request with the
publish number. Tests: "a read during a publish never meets a write"; "a request arriving
while the pointer changes reads one store whole"; "the stores are equal by check after each
publish". Ships through `make ship`; verified by `make row-store-timing` over a replay and
real publishes.

### How phase 1 ships and is observed

Three ships, each by `make ship`: the first with the publish step off, the calibration's
(if `calibration.json` changed), and the one switching the step on; a fourth if step 9 or 10
changes a setting or code. Observed after: `api-worker-check` inside each ship; the
coordinator's steps 6 to 13. The way back: `ROW_STORE_SEND=0` in `ship.env` and one ship;
the server is otherwise untouched.

---

## Phase 2: real requests compared

**What must be true before starting:** phase 1 verified (its step 13); the legacy account's
token in the coordinator's environment (`CLOUDFLARE_API_TOKEN`, `CLOUDFLARE_ACCOUNT_ID`,
the design's item 5); `make compare-live` passing.

**What ships:** both proxy Workers copy each API request to the API Worker in the
background; the API Worker compares and logs; the limits run without acting and log. A
client or reader sees nothing.

### Q1 The copying proxies

Design: phase 2 "What ships", "What makes it risky". Files: `docs/superpowers/rig/deploy/proxy/`
(new), the proxy parts of `deploy.sh`, `api-worker/test/q1/`. Produces interfaces 10's
proxy side.

- [ ] `test/q1/proxy.test.ts`, the two scripts run with a stand-in for the Workers runtime
      (`addEventListener`, `fetch`, `crypto.subtle`): "the client's answer is the server's,
      byte for byte, returned before the copy completes"; "a copy that throws or hangs leaves
      the answer and its timing unchanged"; "requests under `/v3/data/` and
      `/v3/site/update_curr_year`, and every method but `GET`, are not copied"; "the copy
      carries the client's address, user agent, the address asked, and the server's status,
      SHA-256 and time"; "an `x-statbotics-*` header sent by the client is not passed into
      the copy"; "with `COPY_REQUESTS` 0 nothing is copied"; "the legacy script still
      redirects the legacy site's host". A1: fail.
- [ ] Move both inline scripts into `proxy/primary.js` and `proxy/legacy.js`, filled by
      `deploy.sh` as before (`MAP`, the redirect, `COPY_REQUESTS`); add the copy. A passes.
      Commit.

### Q2 The copy comparison in the API Worker

Design: phase 2 "How it is verified". Files: `api-worker/src/copy/`, `api-worker/test/q2/`,
the `copy-differences` reader in `sentry_setup.py`. Consumes interfaces 9.4. Produces
interfaces 8.5 and 10's Worker side.

- [ ] `test/q2/copy.test.ts`: "a copy whose answer matches the server's SHA-256 is counted
      equal"; "a differing one is fetched again from `SERVER_ORIGIN` and judged equal under
      ties or written as one `copy-difference` line with its pointer"; "a server answer that
      changed between the two fetches is counted `server_changed`, not a difference"; "a
      copy with an invalid token is 401 and compared with nothing"; "the copy token is
      compared in constant time"; "at most `COPY_LINES_PER_DAY` difference lines a day".
      `test_sentry_setup.py`: "`copy-differences` groups lines by route family and pointer".
      Implement. A, D pass. Commit.

### Q3 The limits, logging without acting

Design: "Heavy clients". Files: `api-worker/src/limits/`, `api-worker/test/q3/`, the
`limits-table` reader in `sentry_setup.py`. Produces interfaces 8.4.

- [ ] `test/q3/client_queue.test.ts`, the clock moved by the test: "a client is its IP and
      user agent; a copy's client is read from its headers"; "a request without a valid copy
      token is identified by its own address, whatever `x-statbotics-client-*` headers it
      carries"; "with `LIMITS_ACT` 0 a fifth request in flight is counted `would_wait` and
      answered at once"; "a request that would have waited past 30 s is counted
      `would_refuse_queue`"; "past 600 requests in a minute at one isolate is counted
      `would_refuse_budget`"; "one `client-limits` line per client per interval, holding no
      IP address"; "with `LIMITS_ACT` 1 the fifth waits and the queue's 31st second answers
      429" (built now, switched on in phase 3 by the owner's word); "what the queue adds to
      a request is a figure on the request's line". `test_sentry_setup.py`: "`limits-table`
      orders clients by nearness to a limit". Implement; the `v2` migration in
      `wrangler.toml` is Q4's. A, D pass. Commit.

### Q4 Deploy and rig for phase 2

Files: `Makefile`, `ship.env`, `deploy.sh`, `DEPLOY.md`, `test_ship_target.py`,
`row_store_token.py` (the copy token's mode), `wrangler.toml`.

- [ ] `test_ship_target.py`: "the first part runs `upload-proxies` after `deploy-api-worker`,
      uploading both accounts' proxies with `COPY_REQUESTS`, then the log export"; "a missing
      legacy token fails the ship before anything is built, naming it"; "`check-deploy-src`
      refuses uncommitted changes under the proxy folder"; "`limits-table` and
      `copy-differences` call `sentry_setup.py`". `test_row_store_token.py`: "`make
      copy-token` puts one value into the three Workers through standard input and is safe
      to run twice". `wrangler.toml` gains `ClientQueue`, `LIMITS_ACT` and `SERVER_ORIGIN`.
      `DEPLOY.md` describes the copy, its switch and the limits' log. D passes. Commit.

### The coordinator, through phase 2

1. [ ] Merge, review once, PR, merge; `make copy-token`. **Observe before any ship copies**
       (interfaces 10): ship with `COPY_REQUESTS=0`, read both proxies' bindings, and
       record whether `COPY_TOKEN` survived the upload; if not, Q4 makes `upload-proxies`
       set it at each upload, and that change ships before step 2.
2. [ ] `make ship` with `COPY_REQUESTS=1`, `LIMITS_ACT=0`.
3. [ ] Read `make copy-differences` and `make api-latency` daily; find and fix each
       difference at its cause, shipping each fix; the phase ends only after 3 days of real
       traffic with no difference left unexplained.
4. [ ] `make compare-live` passing against both at the end.
5. [ ] `make limits-table HOURS=72` handed to the owner (the design's item 4 follows in
       phase 3).
6. [ ] Mark phase 2 verified in the progress file.

### How phase 2 ships and is observed

One ship by `make ship` to observe the token, one that copies, then one per fix. Observed:
`make copy-differences`, `make api-latency` (both parts side by side), `make limits-table`,
`make sentry-open`. The way back: `COPY_REQUESTS=0` in `ship.env` and one ship.

---

## Phases 3 to 6, in outline

Each is detailed in this plan, with its units' tests, when the phase before it is verified.

### Phase 3: the API answered by the API Worker

- **Before starting:** phase 2 verified; the uptime monitor's change ready in
  `sentry_setup.py`.
- **Units:** an `/info` and failure-check unit (the pipeline adds interfaces 13's fields to
  each `POST /publish`; the Worker answers `/info` from `meta`, `RELEASE_COMMIT` and the
  failure record, and the failure check over `PRIVATE_BUCKET` in the server's answer shape,
  held to the server's by recorded answers); a documentation unit (a static copy of the
  server's `/docs` and `/openapi.json`); a routing unit (both API addresses answered by the
  API Worker: the primary address's route names it, the legacy proxy forwards to the
  primary address with the copy token's client headers; `BACKEND_URL` becomes the server's
  own address); a publish unit (the send moves before the snapshot, now that clients read
  the row store; `ROW_STORE_SEND` is removed and the step always sends; the publish and
  idle probes' code is removed); a rig unit (the ship check reads `/info` from the API
  Worker and the server's release from its own address; the uptime monitor calls the API
  Worker's failure check; `API_ADDRESSES_SERVED_BY` becomes `statbotics-api-worker`; the
  root CLAUDE.md's description of the server and the static-files rule's sentence on the
  public API).
- **Verification:** the latency lines against the targets (`make api-latency`), the 5xx
  share, the same user agents asking as before (`make limits-table`), every check inside
  `make ship`; the limits' table given to the owner; the later ship enforcing the limits
  (`LIMITS_ACT=1`) verified by the limits' log, with no 429 for any client seen before.
- **Ships:** one `make ship`; the way back is `API_ADDRESSES_SERVED_BY=statbotics-proxy` and
  one ship.

### Phase 4: the pipeline moves to Cloudflare

- **Before starting:** its first part may start while phases 1 to 3 run; the switch needs
  phase 3 verified and a day on which no event is live.
- **Units:** the pipeline's store moved from Google's storage to R2 (the 13 modules that use
  `storage._bucket()`, by a store interface with the generation semantics the code relies
  on, R2's conditional writes standing for Google's generations); the container image and
  its GitHub workflow, which `make ship` starts and waits for; the watcher Worker on the
  schedule as built (the five-minute tick and the daily jobs at their times); the scratch
  comparison (the container's results against Google's, table by table, with its memory and
  run times); the state copy and the switch, as rig commands.
- **Verification:** the scratch results equal Google's; after the switch the run lines, the
  check after each publish, the failure check, and the first changes at TBA reaching the
  prepared files and the row store.
- **Ships:** the first part by `make ship` writing only to the scratch place; the switch by
  `make ship` on the chosen day. The way back for seven days: resume Google's jobs with the
  state copied back.

### Phase 5: the watcher's calendar, the purge and the clean-up

- **Before starting:** phase 4 switched and verified; the purge-only token made by the owner
  (the design's item 3); the edge check of phase 1 done.
- **Units:** the first-seen record of each score; the watcher's calendar (every minute,
  every 5 minutes, every 2 hours) and its new changes (an event's teams, a correction to a
  settled event); the purge at a publish and the cache rule for live events' files; the
  removal of superseded files (once now, then twice a year), with its count recorded; the
  review of Cloudflare's protections and the test of a crowd from one address.
- **Verification:** a change in a test copy of TBA's data, published to the scratch place,
  reaches the edge within the designed lateness; the removal's count; the protections'
  review and the crowd test recorded; the lateness from the field read at the first event
  of 2027.
- **Ships:** by `make ship`; the way back is the schedule as built and the 60-second edge
  lifetime by one ship, except the removal, which cannot be undone.

### Phase 6: Google removed

- **Before starting:** seven days after phase 4's switch, and **the owner's yes**.
- **Units:** the code that served Google removed (the Python API routes, the DuckDB reads for
  the API, the storage clients for Google, `test_api_answers_recorded.py`, the Google steps
  of the deploy guide and its `Makefile`); the billing commands reading Cloudflare's
  figures; the project's deletion as a rig command run once.
- **Verification:** the suites, a ship, every regular check, and a search finding nothing
  that names Google.
- **Ships:** by `make ship`, then the deletion. No way back.

---

## Verification

Commands as under "How the build runs". Every guarantee the design states for phases 1 and
2, its contained test, the command, the owning unit, and how it is then observed in
production. Where a production check has no `make` target as of Thu 2026-12-17, adding it
is D1's or Q4's deliverable (interfaces 11).

### Phase 1

| The design's guarantee | Contained test | Cmd | Unit | In production |
|---|---|---|---|---|
| The check after each publish finds the row store equal to the pipeline tables | `test_row_store_check.py`; `test_row_store_send.py` "a publish sends exactly the rows whose hash changed …"; `protocol.test.ts` and `test_row_store_protocol.py` on the same contract vectors | B, A | P1, W1, step 0 | `make failure-check`, `make runs` (`row_store_checked`, `row_store_differs`), every real publish of the phase; `make row-store-fill CHECK_ONLY=1` at steps 6 and 13 |
| The row store is first filled with every season | `test_row_store_fill.py` | B | P1 | `make row-store-fill`, every line `equal=yes` |
| The answer comparison passes in the suite | `answers.test.ts`; `test_api_answers_recorded.py`; `compare.test.ts`; `test_api_fixture_rows.py` | A, B | C1, coordinator | — |
| The edge-case set passes | the edge-case set's lines in `answers.test.ts`; `params.test.ts` | A | C1, W1 | — |
| Both sets sent to the test address and to the server and compared | `compare_live.test.ts` | A | C1 | `make compare-live`, `make compare-live HEADERS=1` |
| Every route keeps its address, parameters and answers; tied rows in any order | `routes.test.ts`, `queries.test.ts`, `answers.test.ts` (equal under ties) | A | W1, C1 | `make compare-live` |
| The two page exceptions answered by the API Worker | `test_row_store_boards.py`; `upcoming.test.ts`, `noteworthy.test.ts` | B, A | W2 | `make compare-live` (their lines of the real-request set) |
| An identical request answered from the cache; a cached answer outlasts a publish by at most 5 s | `cache.test.ts` | A | W1 | — |
| When the row store cannot be reached, a cached request is answered and any other fails with a 5xx, which is a Sentry issue | `cache.test.ts` "when the row store cannot be reached …"; `routes.test.ts` "a request the row store fails is a 500 and one call of `lines.error`"; `lines.test.ts` "`error` sends one Sentry error …" | A | W1, W3 | `make sentry-open` |
| The row store is in eastern North America | `protocol.test.ts` "every stub is got through `rowStore`, which passes `locationHint: enam`" | A | W1 | the row store's location read once from its `cf` trace at the calibration run |
| Rows change in place, in small batches with a pause between | `test_row_store_send.py` "batches hold at most …, with a pause …"; `protocol.test.ts` "a batch is one transaction" | B, A | P1, W1 | `make row-store-timing` |
| Test reads timed against real publishes and the two replayed days decide between paced batches and two row stores taking turns | `publish_probe.test.ts`; `test_row_store_replay.py`; `test_sentry_setup.py` "`row-store-timing` prints … the verdict line from the lookup's 99th percentile" | A, B, D | W1, P2, W3 | `make replay-match-day` (two days, four batch sizes), `make row-store-timing STORE=replay` and `STORE=main`; coordinator step 9 |
| An edge copy lasts until purged; the purge is timed | `test_edge_copy_check.py` | D | D1 | `make edge-copy-check` |
| The rows each real publish changes are counted; a suite test runs the pipeline through one match and the next | `test_row_store_replay.py` "one match after another changes the rows the next publish sends, counted per table"; `test_run_lines.py` (the declared figures) | B | P2, P1 | `make runs` |
| The cause of the slow first requests after an idle period is found | `store_timing.test.ts`; `idle_probe.test.ts`; `test_sentry_setup.py` "`idle-probes` prints …" | A, D | W1, W3 | `make idle-probes`; coordinator step 10 |
| The sending step runs at the end of a run, lengthening it by the sending; its failure costs nothing a client sees | `test_row_store_publish.py` "each of the five publish places sends … after every prepared file and the snapshot"; "a send refused after two of five batches … repeats no run …"; "a row store that does not answer holds the run for no longer than the budget …"; `test_row_store_client.py` (the budget, the retries counted) | B | P1 | `make runs` (`row_store_send_s`, `row_store_retries`) |
| A client or reader sees nothing; the API Worker only at the test address | `test_api_worker_check.py` "it fails when an API address's route names another Worker …"; `test_ship_target.py` (the order of the steps) | D | D1 | `api-worker-check` and `ship-check` inside every `make ship` |
| The way back: the sending step switched off | `test_row_store_send.py` "with `ROW_STORE_SEND` 0 nothing is sent and nothing recorded"; `test_settings.py` "`ROW_STORE_SEND` other than 0 or 1 is refused naming it" | B | P1, step 0 | the ship log of a ship with `ROW_STORE_SEND=0` |
| The first ship holds every setting it needs | `test_settings.py` "`--list service` leaves out `SET_BY_ROLL` and `SET_BY_ROLL_SECRETS`"; `test_ship_target.py` "the roll's `--update-secrets` names equal `--list roll-secrets`"; `test_row_store_token.py` "… grants the compute account access" | B, D | step 0, D1 | the first ship's `settings-check` and `roll` lines |
| The API Worker's tests run on Cloudflare's local runtime and reach nothing outside | `test/step0/outbound.test.ts` "a `fetch` to an outside address fails"; `calibration.json` checked by `protocol.test.ts` | A | step 0, W1 | the calibration run, coordinator step 4 |
| Sentry stays the one error system; the API Worker writes the API latency lines | `lines.test.ts`; `test_sentry_setup.py` "`api-latency` prints … side by side"; "stalls and gaps are read from the server's lines only" | A, D | W3 | `make api-latency`, `make api-worker-sentry-test` |
| No secret printed or written | `test_row_store_token.py`; `test_api_worker_sentry_test.py`; `publish.test.ts` "… its line holds no header"; `test_row_store_client.py` "no exception's text holds the token" | D, A, B | D1, W1, P1 | — |
| The guards' scope gains the new Worker | `fallbacks.test.mjs` (the new rule's sample tests); `test_documents.py` | F, B | step 0 | — |

### Phase 2

| The design's guarantee | Contained test | Cmd | Unit | In production |
|---|---|---|---|---|
| A copy of each API request goes to the API Worker in the background; the client gets the server's answer, not delayed | `proxy.test.ts` "the client's answer is the server's … returned before the copy completes"; "a copy that throws or hangs leaves the answer and its timing unchanged" | A | Q1 | `make api-latency` (the server's part unchanged) |
| The pipeline's own calls are not copied | `proxy.test.ts` "requests under `/v3/data/` and `/v3/site/update_curr_year` … are not copied" | A | Q1 | `make runs` (no second run per tick) |
| Every difference between the two answers is a log line in Sentry | `copy.test.ts` | A | Q2 | `make copy-differences` |
| The limits run without acting and log what they would have queued or refused | `client_queue.test.ts` | A | Q3 | `make limits-table` |
| A client cannot choose its own identity | `client_queue.test.ts` "a request without a valid copy token is identified by its own address …"; `proxy.test.ts` "an `x-statbotics-*` header sent by the client is not passed into the copy"; `copy.test.ts` "the copy token is compared in constant time" | A | Q3, Q1, Q2 | — |
| 3 days of real traffic with no difference left unexplained | — | — | coordinator | `make copy-differences HOURS=72` |
| The edge-case set passing against both | `compare_live.test.ts` | A | C1 | `make compare-live` |
| The latency lines of both sides read side by side | `test_sentry_setup.py` "`api-latency` prints … side by side" | D | W3 | `make api-latency` |
| The way back: the copying switched off | `proxy.test.ts` "with `COPY_REQUESTS` 0 nothing is copied" | A | Q1 | the ship log of a ship with `COPY_REQUESTS=0` |
| Both proxies shipped by `make ship`, keeping their secret | `test_ship_target.py` "the first part runs `upload-proxies` …" | D | Q4 | the ship log; the observation of coordinator step 1 |

### Phases 3 to 6

Each phase's "How it is verified" in the design becomes its table here when the phase is
detailed; the production checks named in the outlines above are the ones it will map.

### Outside systems, fakes and calibration

As interfaces 12. Each fake carries what was seen from the real thing and what is only
believed; the calibration runs are coordinator steps 4 and 7 (the Worker runtime, the row
store, Sentry from the Worker), 11 (the edge and the purge), phase 2's step 1 (the proxies'
secret) and the first ship's output (the Cloudflare interface the rig reads). None is part
of the suite or runs on a schedule.

## Decisions this plan adds

1. **Units:** W1, W2, W3, P1, C1, D1 in phase 1, in parallel after step 0; P2 after P1 and
   W2 have merged, because its main test needs both units' real code; T1 only by the
   design's rule; Q1 to Q4 in phase 2. C1's suite comparison passes at the join.
2. **Step 0** writes the row store's schema, the protocol's contract vectors and its Python
   fake, the API fixture, the Python and TypeScript skeletons, the row store's settings
   with the roll's lines, and the TypeScript guard's new scope, so the units share one
   schema, one protocol and one guard and each unit's suites pass in its own worktree.
3. **Names:** Worker `statbotics-api-worker`, classes `RowStore` and `ClientQueue`, objects
   `main` and `replay`, the test address `api-test-statbotics.popcornpenguins.com`, secrets
   `ROW_STORE_TOKEN` and `COPY_TOKEN`, the settings and targets of interfaces 1 and 11.
4. **The row store's shape:** every column as a real column (`year`'s in one JSON column),
   key, order key, row hash and stored answer per row; indexes only on columns that never
   change after a row's insert; `teams` holds the newest season's teams, as the server reads
   them.
5. **The publish protocol** lives on the API Worker under `/_row-store/{store}/`, with a
   bearer token, numbers assigned by the row store at the publish's start and advanced at its
   commit, idempotent upserts and deletes, and `check` and `keys` for the check and the
   fill.
6. **In phases 1 and 2 the send runs after the snapshot, within a budget, and a failure is
   recorded, not repeated.** The send diffs against the last-sent record, not the snapshot,
   so the next publish of the season makes good whatever a failed one did not send; a
   rerun would buy only freshness of a row store no client reads. The step has one outer
   edge (`send.publish_rows`): a row store that refuses, does not answer within its retries
   or the budget, or answers another shape, at any call the check's included, and a
   last-sent record that cannot be read or written, are each one `row-store-failed` naming
   the table (a failure, so the failure record and Sentry show it), and nothing is raised:
   no run is stopped or repeated, and the daily sweep does not reprocess a season for it
   (it records the season's etags, as for `health-check-failed`). A send stopped by the
   15-second budget records the note `row-store-behind`, as does a complete send that left
   no time for the check. That edge is the one designed degradation the plan adds, `kept`
   on the allowed-fallbacks list with the design's phase 1 ("its failure costs nothing a
   client sees") as its deciding section. The budget counts from when the rows are built
   (record reads, calls, pauses, the check); the send stops sending batches while the
   commit and the check's calls, one a table, still fit. It is three times the largest
   publish the design foresees (week 1, about 5 s of paced writes) and a third of a slow
   partial run. Two effects of a recorded `row-store-failed` remain: the cycle's route
   answers 500, and the gate probes TBA at the next five-minute tick instead of waiting for
   the hourly probe; the probe finds the snapshot current and starts no cycle. In phase 3
   the send moves before the snapshot and `ROW_STORE_SEND` is removed.
7. **The last-sent record** is per table and season in the pipeline's store, by generation,
   and takes every acknowledged row whatever the outcome; the fill reconciles from the row
   store's own keys and rewrites it; the replay keeps its own in memory.
8. **The secret is made by a rig command** (`make row-store-token`), not by the owner: the
   design's list of what the owner does holds no such step. The command creates the secret
   and its grant once, never makes a new value unless asked to rotate (and a rotation is
   followed by a ship in the same step), and copies Google's latest into the Worker. Rig
   commands that need the token read it from Google's secret store into their own process.
   The roll attaches it to the service through `SET_BY_ROLL_SECRETS`, which `settings-check`
   leaves out, so the first ship passes.
9. **Phase 2 may start while only the edge check waits** on the owner's purge permission:
   phase 2 does not depend on it, and phase 5 does. Every other phase 1 check precedes
   phase 2.
10. **The publish probe and the idle probe** are how test reads are timed with no client
    reading the row store: reads made at each batch of a real or replayed publish, and reads
    after known idle gaps of 1 to 9 hours. A read made only to keep the row store busy is
    avoided, as the design asks. Both switch off by a setting once phase 1's questions are
    answered, and their code goes in phase 3.
11. **The replay** publishes one minute of match time at a time (a difference from the
    design's "match by match": one run per scored match would take longer than the phases
    allow), masks later matches as unplayed and holds rankings and alliances as at the day's
    start, so its measured row counts leave out ranking moves. Each run begins with a
    publish 0 that brings the replay row store to the day's start and is left out of the
    timing. The days: a slice of the busiest match day of week 1 and of the busiest of
    weeks 2 to 8, by scored matches (difference 7). It runs as a Cloud Run job of the server's image, with no budget, and
    writes nothing but the replay row store and its failure record.
12. **The two page exceptions** keep their board rules' one definition in Python: the
    pipeline stores each match's sort value per board, its season-order key and its MatchRow
    per board as extra columns; the Worker filters by event and sorts. The upcoming query and
    the scope's event filter are ported to TypeScript and held to the server's answers by
    vectors. They are built in phase 1 because phase 2 copies their requests too.
13. **The answer comparison's suite half** runs over the API fixture, a checked-in slice of
    the real tables, answered by the server's own app (recorded in `answers.jsonl`) and by
    the API Worker over the rows the publish step builds from the same slice. The real tables
    (1.75 GB) are compared live by `make compare-live`.
14. **Equal under ties** also counts as equal, without a `metric`, `/v3/matches` with any
    `district` and `/v3/team_events` with `norcal` or `socal` in another order: the server's
    order there depends on DuckDB's plan for its subquery, which the research found
    undefined, as for ties. A difference from the design's one exception, listed at the top.
15. **The design's "SQLite file" in tests** is the row store's own storage in the local
    runtime, not Node's SQLite: the tests run the real Durable Object, where SQLite's
    behaviour in Cloudflare (booleans, rows written, transactions) shows.
16. **`make ship` uploads the API Worker from phase 1 and the proxies from phase 2**, so
    every deploy stays identical; as built the proxies were uploaded only by `deploy.sh`.
    `check-deploy-src` covers `api-worker` (and the proxy folder from phase 2).
17. **The API Worker compares copies itself** (phase 2), fetching the server's answer again
    on a difference, because the legacy account's proxy exports no lines to Sentry; both
    proxies stay thin and identical in what they copy. A failure of the legacy proxy's copy
    is seen only as a fall in that address's `copies`. Whether a proxy's secret survives
    its upload is observed in phase 2's first step, not assumed.
18. **The limits identify a client by a hash of its IP and user agent**; their lines carry
    the user agent, country and network owner and no IP address.
19. **Settings:** `ROW_STORE_SEND`, `ROW_STORE_URL`, the batch and pause are set from
    `ship.env` by every roll; `ROW_STORE_SEND` takes only `0` or `1`; the 1,000-line daily
    cap on difference lines; the probes' switches.
20. **The `/v3/year` 5xx fix** is C1's, before `answers.jsonl` is recorded, as the design
    asks.
21. **The timing rule reads the lookup's 99th percentile**, the figure whose target (2 s)
    the design's "half the target" names; the bulk page's figures are printed beside it
    against their own 5 s target.

Costs this plan adds, beyond the design's: the replay's Cloud Run job hours (one publish
per minute of match play with matches, eight runs over two days); the publish probe's two
reads per batch during phase 1; the per-client queue's two calls per copied request in
phase 2; `make row-store-token` and `make copy-token` as operator steps; the legacy
account's token required by every ship from phase 2.

## What the design leaves open or gets wrong (checked against the code)

1. **The noteworthy boards' rules have one definition** (`src/site/records.py`, the root
   CLAUDE.md's "one definition"), which a TypeScript port would break; decision 12 keeps it.
2. **No source for `/info`'s fields in a Worker**: the server's `/info` reads the pipeline's
   index and trailing status from Google's storage; phase 3 has the pipeline send them with
   each publish (interfaces 13).
3. **The failure check is Python logic** over the failure record (`src/failures/route.py`);
   phase 3 ports it, held to the server's answers.
4. **"Match by match" replays** would mean one partial run of 10 to 51 s per scored match of
   a day of up to about 3,000 matches; decision 11.
5. **Test reads "while no client reads it"** need a reader; decision 10.
6. **The legacy account's proxy has no log export**, so phase 2's differences there would
   not reach Sentry from the proxy; decision 17.
7. **A client's IP behind the proxies**: in phases 2 and 3 the API Worker is reached through
   a proxy Worker, so `CF-Connecting-IP` is not the client's; the copy token's headers carry
   it (interfaces 10).
8. **The design's owner list has no step for the publish secret**; decision 8.
9. **The fallback guard's pinned counts name 14 `baseline` sites** while the root CLAUDE.md
    says none is left (the design's "Found along the way"); this plan does not change them,
    and each merge keeps the pins true.
10. **The 2027 teams table flips between two writers** (the design's "Found along the way"):
    each flip would write 352 rows to the row store; it is outside this design and is
    recorded here because phase 1's measured figures will show it.

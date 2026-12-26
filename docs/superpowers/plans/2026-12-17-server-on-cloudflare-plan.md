# The mirror's server on Cloudflare: build plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build and ship the approved design in its six phases. Phases 1 to 3 are planned
here in full: the row store, filled from the pipeline tables and kept current by the
pipeline, answered by the API Worker at the test address (phase 1), then every real API
request copied to the API Worker in the background and compared (phase 2), with nothing a
client or reader sees changed, then both API addresses answered by the API Worker
(phase 3). After phase 3 is shipped and verified the build pauses until the owner says to
go on. Phases 4 to 6 are outlined and are detailed when their turn comes.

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

For the owner to see: items 1 to 6 before phase 1 ships, items 7 to 11 before phase 3
ships, item 12 a record of phase 1's replays; each is explained under "Decisions this plan
adds" or in its item.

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
   A digest is taken over the values in one typing (a float of a whole value as its int,
   an enum as its value), so a season read from its tables digests as the run that wrote
   them and the first publish after the fill builds nothing again. A step that fails before its plan (a last-sent record that cannot be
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

7. **`/info` and the failure check are passed through to the server in phase 3** (decision
   23), not answered from the API Worker's own reading of the failure record in the private
   bucket; the API Worker gets no `PRIVATE_BUCKET` binding in phase 3. The design's address
   for both holds: the API Worker answers them at the API addresses, and the uptime monitor
   calls the API Worker. They move off the server in phase 4.
8. **The legacy API address reaches the API Worker through its proxy**, as forwarded
   requests to the primary API address (decision 22's D3; "What the design leaves open",
   item 11). The design says both addresses reach the API Worker; a route cannot do it
   across the two accounts.
9. **The API addresses stop answering the pipeline's paths** (`/v3/data/*` but the failure
   check, and `/v3/site/update_curr_year`) at the cutover (decision 24). They are not public
   routes of the API reference, but the design's "every API route keeps its address" read
   widely would cover them.
10. **Three headers change for a client at the API addresses** (decision 28):
    `x-statbotics-release` is added (the ship's checks read it); `x-cloud-trace-context`,
    Google's, is no longer sent; `cf-cache-status` reads `HIT` for an answer from the cache
    where the proxied answer read `DYNAMIC`. Every other header is the server's.
11. **A failed or slow row send is not repeated by the run in phase 3.** The design: "Writes
    are exact … so that a run repeated after a failure sends what the failed one did not".
    The plan keeps phase 2's send after the snapshot, within the 15 s budget, a failure
    recorded `row-store-failed` and not repeated, what was not sent owed on the ledger
    (decision 30). The reason is the owner's ruling of Thu 2026-12-17: live pages served
    fast outrank the API's freshness, so a slow or failing row store must never delay a
    publish of prepared files, which a send before the snapshot would (a week 1 publish of
    about 20,000 rows is 40 batches, each allowed 10 s, under the pipeline lock). What a
    client of the API sees instead: answers from the rows last sent, which after a stopped
    or failed send can lag the pages; each tick (every 5 minutes) pays a live season's debt,
    and a live season's debt of rows whose inputs changed, owed longer than 15 minutes, is
    the failure `row-store-owed` (rows rebuilt only for a release keep 26 h), so
    the API lags the pages by at most about 15 minutes before the lag is a recorded failure,
    unless the row store keeps refusing, which is `row-store-failed` at every publish. The
    phase 2 bound of 26 h stays for past seasons and for rows rebuilt only for a release.
    Writes stay exact: nothing is rounded or skipped, only delayed.
12. **The replay runs slices of match days, not whole days** (decided Thu 2026-12-17,
    after the first run). The design's two days replayed in full are replaced by a slice
    of each: publish 0, then the day's first `PUBLISHES` minutes, a bound the job refuses
    to start without, with the slice's upserts and deletes printed before it writes. The
    question, how reads behave while publishes write, needs a slice; a whole day is long
    and dear. 2026-03-07, the busiest day of week 1, changes the whole season's 40,000 rows
    at every publish (week 1's matches make the season's score average, from which every
    starting rating is made, as the design's week 1 figure says), about 170,000 rows
    written, so the day would take about 18 hours and write about 94 million rows, about
    $94. The replay also overstates production's volume: it holds every later match of the
    season unplayed, and the tables do not say which schedules production then held, so
    those rows stay (23,747 of the 39,916 rows of 2026-03-07's first publish). The first
    day of week 1 cannot be replayed (its start holds no scored week 1 match to make the
    season's score spread from) and is refused.

    **Measured**, both slices in production, Thu 2026-12-17. Week 1, from the cancelled run
    of 2026-03-07 (34 publishes after publish 0, about 37,000 to 40,000 rows each, 65 to
    92 s each): 2,854 probe lines; the lookup's 50th percentile 256 ms, 90th 471 ms, 99th
    838 ms, longest 3,575 ms; the bulk page's 99th 1,030 ms; 80 probes failed (7 of the
    page, 73 of both), nearly all at 07:00 and 07:01 PT during publish 0, before a probe
    year was committed. Weeks 2 to 8, a slice of 2026-03-21, its busiest day: 61
    publishes, 138 matches, 162,046 upserts (about 1,174 a match, against the design's
    1,140), 680,755 rows written, 9.3 s a publish on average (22.5 s the longest); 538
    probe lines, none failed; the lookup's 50th percentile 222 ms, 90th 532 ms, 99th
    739 ms, longest 1,074 ms; the bulk page's 50th 362 ms, 90th 668 ms, 99th 935 ms,
    longest 1,501 ms. The verdict of both, from the lookup's 99th percentile, is "paced
    batches hold" (at or under 1,000 ms): with both of the design's match days done, two
    row stores taking turns (T1) are not built. The replay's timing ended with these two
    slices: phase 3's step 0 removed the publish probe and the idle probe that timed its
    reads (DEPLOY.md §3, "The row store").
13. **Bursts: what changed after the preparatory ship** (Sun 2026-12-20,
    [the burst findings](2026-12-17-server-on-cloudflare-burst-findings.md); interfaces,
    "Settled after the preparatory ship", "Bursts"). Five differences from the design:
    (a) "The API Worker and the row store" reads the publish number at most every 5 s, so
    a cached answer outlasts a publish by at most 5 s; it now outlasts one by at most 30 s,
    because a number 5 to 30 s old is used while it is read again in the background, so a
    cached answer never waits behind other clients' reads (within the owner's rule that
    identical requests may be cached at least one minute), now stated in the design itself
    ("The API Worker and the row store", and its "Differences from the code as built"),
    since Fri 2026-12-25; (b) identical requests in flight
    in one isolate share one read of the row store, and an isolate has at most one in-force
    read in flight; (c) a list page of more than 100 rows lets the calls queued behind it in
    the row store go first; (d) the design's "What is not known" item "The cause of the two
    slow first requests after an idle period" is answered in part: the row store hibernates
    after 10 s without a call and wakes in well under a second; what made the first answers
    of a burst slow is that the row store runs every queued call before any answer leaves,
    and that a team's matches in a season are read by scanning the season; (e) the filters
    no index of the schema serves that would read a season or more (a team's matches; the
    location and type filters of team years, team events and teams) are served by the row
    store's own side index, filled in bounded steps after the ship, and an upsert writes a
    row's indexes only when one of their columns changes (a usual upsert 1 row written, not
    4). The header
    `x-row-store-query-ms` and the field `query_ms`, always 0, are replaced by the rows each
    read touched (`x-row-store-rows-read`, `rows_read`). A cost the design did not list
    (the after-prep review, finding 8): each answered public request writes its client's
    `ClientQueue` interval a second time, with its latency figures, so a public request
    costs two written rows in its queue object instead of one: 0.65 million more a month
    by the design's request figure, about 3 million at the rate of the burst findings'
    hour, $0.65 to $3.10 a month past the included rows and nothing inside them. It is not
    a plain duplicate of the entry's write (it carries the latency the line reports), so
    it stays.
14. **The publish step: what changed after the preparatory ship** (Sun 2026-12-20;
    interfaces, "Settled after the preparatory ship", "The publish step"). Three
    differences from the design and from items 4 and 11: (a) a tick pays only a live
    season's rows whose inputs changed; rows rebuilt only for a release are paid by the
    season's next publishes, each within its budget, and by the daily sweep, under the 26 h
    bound (a whole season's rebuild is 21.8 s of building, which no 15 s budget holds);
    (b) the step holds the last-sent records, the ledger and each table's last digests in
    the serving process's memory between publishes (about 225 MB for 2026), reading each
    record with one metadata call, so a publish digests only the rows whose values changed;
    (c) `row-store-owed` names its bound by its subject (`row_store/{entry}/changed`,
    15 minutes; `row_store/{entry}`, 26 h); (d) a payment reads one table directory at a
    fresh check of the table index and sends nothing when its tables are older than the
    last-sent record's, which keeps the index generation of its newest rows; (e) a row is
    owed only for a release when its digest, made the same way (the digest version), is the
    record's; a row whose digest cannot be compared is owed as changed. Not covered: week 1, when every publish changes
    every row of the season, which no publish's budget in the serving process holds
    (interfaces, "Open: week 1, when every publish changes every row").

## Server defects found

Defects of the server that the comparisons found, recorded and not imitated: the API
Worker answers as the server should, and the synthetic test's list of server defects
([the synthetic test](2026-12-17-server-on-cloudflare-synthetic-test.md#server-defects))
holds each one's signature.

1. **Tied sorts paging.** With a `metric` whose values tie, or with no `metric` on a list
   whose order the server leaves to its query plan (`/v3/matches` with a `district`,
   `/v3/team_events` with `norcal` or `socal`), the server's pages overlap and drop rows:
   `/v3/matches?district=ont` read 1,000 a page gave 834 rows twice and 834 never
   ([the live differences](2026-12-17-server-on-cloudflare-live-differences.md), causes A
   and B). Signatures `tied-pages` and `plan-pages`.
2. **A path number too large for the server.** The server answers 500
   `{"detail":"Internal Server Error"}` for a path number its query cannot hold:
   `/v3/team/{team}` and the `{team}` of `/v3/team_year` above 2^127 − 1; `/v3/year/{year}`,
   the `{year}` of `/v3/team_year` and the `{team}` of `/v3/team_event` above 2^128 − 1;
   each below −2^127. For a number it holds and no row has it answers 404 with the route's
   not-found body, which the API Worker answers for every such number
   ([the live differences](2026-12-17-server-on-cloudflare-live-differences.md), cause C).
   Signature `path-integer-too-large`.

## Choices made for the owner to confirm

The owner asked for the work to go on without questions. Each choice below is either the
approved design's own (its section cited) or, where the design is silent, the option that
adds no degradation, marked "decided by the build, open to the owner's change", or the
owner's own ruling. The plan is built on each as written.

**Every owner-level trade-off of phase 3**, as the phase 3 plan review named them, each
with what a client sees; the sections after the table give the backing of the first seven.

| Choice | As decided | What a client sees | The other option | What a client would see |
|---|---|---|---|---|
| The row store cannot be reached | cached answers served, any other request a 5xx (the design's) | repeated requests answered, new ones 500 until it answers | send them to the server | the server's stalls; a second address |
| A send that fails or is slow | after the snapshot within 15 s, owed and paid by the next ticks (the owner's ruling, Differences item 11) | API answers that can lag the pages, a recorded failure after 15 minutes for a live season; pages never wait for the row store | before the snapshot, no budget, the run repeated | API never behind the pages for long; pages wait while a slow row store is written |
| `/info` and the failure check | passed through to the server | as built; a server that is down is a 500 at the API address | ported to the API Worker | answers while the server is down; two definitions of the check |
| The pipeline's paths at the API addresses | 404 | a caller of them is refused (none is found by line 7 before the cutover) | passed through | as built: anyone may start a run through the API address |
| A passed-through path whose server does not answer | a 500 and a Sentry error | the uptime monitor sees the server down | the last answer kept | a healthy failure check while the server is down |
| Going back | the coordinator goes back without asking, on a verdict with its minimum sample | at most one ship of the fault | the coordinator asks first | the fault while the question waits |
| The legacy proxy without its copy token | a 500 to every legacy client; the ship's `proxy-secrets` stops a ship before anything changes when a proxy lacks it | none, unless the secret is lost between ships; then an outage of the legacy API address until `make copy-token` | forward without identity | nothing while the limits only log; legacy clients share one identity once they act |
| The slash redirect | names `https` and the address asked | a client that follows it stays at the API address | the server's bytes | a redirect to `http://` and the server's own address |
| Headers | `x-statbotics-release` added, `x-cloud-trace-context` gone, `cf-cache-status` `HIT` on a cached answer | three header differences | the server's set exactly | none |
| No comparison with the server after the cutover | `make compare-live` once a day for 72 hours | a wrong answer to a request form outside the fixed sets is found by a client first, though the 4xx share and the `refused` lines show a refused form | copy each answer back to the server | every request on the server's one thread again |
| The synthetic test's run against production | paced to a third of the server's time, in its stated window (`SYNTHETIC_WINDOW`, 11:00 to 17:00 PT), which holds unless the last 7 days show another window quieter by more than the noise of the mean difference, or the latest whole day quieter elsewhere by more than twice the earlier days' spread (a resume checks the window its run recorded), stopped when the server slows (decided by the build, open to the owner's change) | a client of the server waits at most one synthetic request's time (median 0.13 s, up to about 1.5 s for a sort across every season) about one time in three during the run | back to back, at any hour | slower answers from the server for one to two hours |
| The synthetic test's walk with no `metric` of a list the server's plan orders (`/v3/matches` with a district, `/v3/team_events` with `norcal` or `socal`) whose server pages do not overlap | order undefined at the server, not a Worker defect, when both sides hold the same rows, the API Worker's pages are its whole list in sequence and the server's pages disagree with the server's own whole list (decided by the build, open to the owner's change; [the synthetic test](2026-12-17-server-on-cloudflare-synthetic-test.md), class 3) | nothing: the API Worker gives these lists in its own fixed order, the server in one each request decides | a Worker defect unless the server's pages overlap or drop rows | the same answers; the synthetic test fails on runs where the server's pages happen not to overlap (`walks/2278` to `2284`, Sun 2026-12-20) |
| The synthetic test's legacy slice and the slash redirect | equal when the legacy side's `location` names the legacy API address and the test address's names the test address, same path and query, nothing else differing; any other `location` a Worker defect (decided by the build, open to the owner's change; the synthetic test, class 1) | nothing: a client at the legacy API address is redirected within it | `location` compared byte for byte | the same answers; the 14 slash redirects of every run a Worker defect |
| The synthetic test's bursts now that the limits act (decided by the build from the owner's requirements of Mon 2026-12-21, open to the owner's change; [the synthetic test](2026-12-17-server-on-cloudflare-synthetic-test.md), "The bursts and the limits" and item 5) | seven bursts: five page bursts, the bursting client's 33 pages at most 4 in flight (its limit), each page 200 within 5 s; the app burst, 4 clients at once (the most client ids of one burst in the copied traffic, `Scouty/0.1` on Fri 12-18), each at most 4 in flight, its pages within 5 s and its team's matches within 2 s at the 99th percentile; an over-limit burst (9 whole-table sorts and 20 bulk pages at once) whose client must be refused, each refusal after its 30 s in the limits' queue, its answered requests' times reported, not judged; beside every burst, for its whole length, the second client's lookups, each a request no other line asks so it is read from the row store, every one within 2 s (its slowest judged in each burst, the 99th percentile printed: stricter than the owner's line of a 99th percentile, because one lookup at a time makes a stall of any length one sample and a burst's 100 to 400 samples would leave it out), never refused. Every answer is judged by its time, with at least 90% of each kind from the row store required. The app burst is the heaviest burst of several clients on record; load from more clients than that is not tested. Why: the API Worker does not tell a client its wait in the limits' queue, so a page sent past the limit cannot have its wait taken out of its time, and the pages over 5 s of Mon 12-21 (6 to 11 s, none refused, the second client at most 0.59 s) were that wait | nothing: the test's own requests only | the Worker sends the wait in a header at the test address (as it sends the row store's timing), and the bursting client keeps sending 33 at once, its pages judged by their time less the wait; for the second client, the 99th percentile over all bursts together judged and its maximum only reported | the same answers; one more header at the test address, a change to the API Worker and a ship before the next run; a single stall of the second client reported but passing |
| Writes against a list read in steps (decided by the build, open to the owner's change; [interfaces](2026-12-17-server-on-cloudflare-interfaces.md), "Settled for list reads in steps") | a write waits for the stepped read under way and every read that arrives while it runs, so each answer is the table at one moment | every answer one moment's rows; behind a cold whole-table sort (about 20 s) a publish's send times out and leaves its rows owed (`row-store-behind` in the run lines), paid by the next ticks (the failure `row-store-owed` if still owed after 15 minutes); a batch sent again writes nothing | the read starts again when the table changes between its steps (bounded), and writes never wait | publishes never delayed by a read; a whole-table read during a publish takes longer, or answers rows of two moments if its restarts are bounded |
| A list page far past the start of a whole-table sort (decided by the build, open to the owner's change; [interfaces](2026-12-17-server-on-cloudflare-interfaces.md), "Passes at depth") | answered at any depth the route accepts (`offset` up to 1,000,000,000), in passes when its window outgrows 16 MiB, each pass a whole walk holding the turn; `passes` and `walk` on the read's line | the server's answer at every depth; measured on 16,000 matches with the window at 200,000 bytes, `metric=red_score&limit=1&offset=15000` 9 passes and 144,010 rows read against 32,001, at 16 MiB one pass; the 241,088 matches at offset 240,000: 2 passes with a numeric sort, an estimated 8 passes and 1.9 million rows with a JSON one; other whole-table sorts wait for it | refuse (or cap) a whole-table sort's page past a depth | a 4xx (or a different answer) past that depth where the server answers; the public API changes |
| The sending step to the row store (decided by the build while the owner was away, open to the owner's change; [staying current](2026-12-17-server-on-cloudflare-staying-current.md), options A and B) | options A and B built and shipped as small changes on that page's recommendation (PR #140, Mon 2026-12-21): the send budget follows the routing switch, 15 s a send while the server answers API clients and 30 s once the API Worker does, and the stop rule keeps back one batch and the commit priced from the publish's own calls, a check that does not fit skipped with the note `row-store-behind`; option A takes effect only when the routing switch changes | nothing while the server answers API clients (the budget stays 15 s); once the API Worker answers, scores reach the API within the tick on the modelled busy day where at 15 s they could lag up to seven ticks | revert PR #140 | the send's earlier stop rule at 15 s whichever Worker answers: on the modelled busy day up to 13,475 rows owed and a median score delay of 77 ticks |

### The row store cannot be reached after the cutover

- **What it is.** The API Worker reads every answer the cache does not hold from the row
  store; if the row store, or Cloudflare's path to it, fails, those requests cannot be
  answered from it.
- **What the code does today.** `cache.ts` keeps answers under the publish number in force
  for a day (`max-age=86400`) and, when the number cannot be read, uses the number it holds
  so a cached request is still answered; any other request is a 500 and one Sentry error per
  route family and cause a day (`cache.test.ts` "when the row store cannot be reached …").
  As of Thu 2026-12-17 the test address answered a cache hit 12,630 s old, so the cache does
  hold answers for hours when no publish happens.
- **Options.** (a) As built: cached answers served, every other request a 5xx. (b) Send
  the other requests to the server's own address: a second address, which the Fallbacks
  rule forbids without the owner's decision, and which puts the server's stalls back on
  clients. (c) Answer a stale copy for any request ever cached: a degradation of its own,
  hiding the failure.
- **What a client sees.** Under (a): repeated requests answered, new ones 500 until the row
  store answers; the failure is a Sentry issue at once.
- **Decision.** (a), the design's own: "When the row store cannot be reached, a request the
  cache holds is still answered and any other request fails with a 5xx, which is a Sentry
  issue" ([the design](../specs/2026-12-16-server-on-cloudflare-design.md#the-api-worker-and-the-row-store)).
  A long outage is a reason for decision 27's way back.
- **What is not known.** How often Cloudflare's Durable Objects in one location are
  unreachable; no outage was seen in phases 1 and 2.

### A send that fails once clients read the row store

- **What it is.** The publish step's send of changed rows, refused, not answered after its
  retries, or stopped by its budget.
- **What the code does today.** In phases 1 and 2 the send runs after the snapshot within a
  15 s budget; a failure is recorded `row-store-failed` and not repeated (decision 6); what
  was not sent is owed on the ledger, paid by the next publish of the season or the daily
  sweep, and a debt older than 26 h is `row-store-owed`.
- **Options.** (a) As in phase 2, with a debt of a live season paid by every tick and a
  failure after 15 minutes (decision 30). (b) Before the snapshot, no budget, a failure
  stops the run so the next tick repeats it: the design's wording, but a slow row store
  then holds the pipeline lock and the next scored match's prepared files (a week 1
  publish is 40 batches of 500 rows, each allowed 10 s). (c) As in phase 2 unchanged: a
  live season's API rows up to 26 h behind the pages before anything is recorded.
- **What a client sees.** Under (a): pages never wait for the row store. A client of the API
  gets the rows last sent; after a stopped or failed send those can lag the pages until a
  tick or a publish pays them, and a lag of a live season past 15 minutes is the failure
  `row-store-owed` in the failure check and Sentry. A row store that keeps refusing is
  `row-store-failed` at every publish.
- **Decision.** (a), the owner's ruling of Thu 2026-12-17: live pages served fast outrank
  the API's freshness. A difference from the design (Differences item 11).
- **What is not known.** How often the budget stops a send once clients read the row store
  (in phase 2 no client read it); `make runs` shows it as `row-store-behind` and
  `row_store_owed`.

### `/info` and the failure check during phase 3

- **What it is.** Where the two answers come from once the API addresses are the API
  Worker's, while the pipeline still runs at Google.
- **What the code does today.** The server answers both from its own process and from
  Google's storage and the private bucket; the failure check also sends alerts. The uptime
  monitor calls the server's own address.
- **Options.** (a) Passed through to the server (decision 23). (b) Ported to the API Worker
  now (the design's wording), `/info` built from figures the pipeline sends with each
  publish: two definitions of the failure check's rules and alerts while the server runs,
  and `/info` without `MANIFEST_CONFLICTS` and `PYTHON_VERSION`, whose sources are the
  server's process. (c) Not answered at the API addresses, the rig reading the server's
  own address: the uptime monitor then sees nothing of the API Worker.
- **What a client sees.** No client reads either as far as the request logs show; the rig
  and the uptime monitor do. Under (a) both answer as today, and a server that does not
  answer is a 500 at the API address.
- **Decision.** (a). Decided by the build, open to the owner's change.
- **What is not known.** Whether the uptime monitor's interval adds any load the server
  notices; it already calls the server's own address today.

### The pipeline's paths at the API addresses

- **What it is.** `/v3/data/*` (the failure check excepted) and `/v3/site/update_curr_year`,
  which start runs, reachable today by anyone through either API address.
- **What the code does today.** The proxies pass them to the server; the pipeline's own
  calls use them through `BACKEND_URL`; Cloud Scheduler uses the server's own address.
- **Options.** (a) 404 at the API addresses (decision 24). (b) Passed through to the
  server: keeps a public way to start a full run of up to 503 s, which stalls the pipeline
  for everyone.
- **What a client sees.** Nothing, unless a client calls them; `make outside-callers` is read
  before the cutover to find one, over the hours since the preparatory ship, from which
  the server's own calls and the rig's no longer pass through the proxies.
- **Decision.** (a). Decided by the build, open to the owner's change. It narrows who can
  start a run and does not close it: the server's own address stays open to unauthenticated
  requests, and until the cutover the server's slash redirects name it.
- **What is not known.** Callers that call only on days outside the hours read.

### A passed-through path whose server does not answer

- **What it is.** The API Worker asks the server's own address for `/info` or the failure
  check and gets no answer within `SERVER_PATH_TIMEOUT_MS`, or no HTTP.
- **What the code does today.** Nothing: the paths are new in phase 3.
- **Options.** (a) A 500 with the server's body and one Sentry error (interfaces 16.5).
  (b) The last answer seen, kept: a degradation that would show a healthy failure check
  while the server is down.
- **What a client sees.** Under (a) the uptime monitor counts a failure, which is what a
  down server is.
- **Decision.** (a). Decided by the build, open to the owner's change.
- **What is not known.** The failure check's own time at the server under a run; it is a
  threadpool route that answers during runs.

### Going back without asking

- **What it is.** Who decides to set the routing switch back once the cutover misbehaves.
- **What the code does today.** Nothing; the switch is new.
- **Options.** (a) The coordinator goes back when a guarantee of "Observing the cutover"
  fails (decision 27). (b) The coordinator asks first: clients meet the fault while the
  question waits.
- **What a client sees.** Under (a) at most the length of one ship after the fault is seen.
- **Decision.** (a). Decided by the build, open to the owner's change.
- **What is not known.** Which faults show only after 72 hours, when observing ends.

### The legacy proxy without its copy token after the cutover

- **What it is.** A forwarded request carries the copy token so the API Worker counts the
  legacy address's clients apart; a legacy proxy whose secret is gone cannot.
- **What the code does today.** In phase 2 a copy without the token is an exception of the
  proxy and the client's answer is untouched.
- **Options.** (a) The legacy proxy answers 500 naming the missing secret, and the ship's
  first-part step `proxy-secrets` proves before anything is built or uploaded that both
  proxies and the API Worker hold the token, stopping the ship otherwise. (b) Forward
  without identity: every legacy client counted as one, with one cap of 4 once the limits
  act.
- **What a client sees.** Under (a), nothing at a ship; legacy clients get 500 only if the
  secret is lost between ships, until it is set again (`make copy-token`, which takes effect
  at once).
- **Decision.** (a). Decided by the build, open to the owner's change.
- **What is not known.** Whether anything but an operator removes a Worker's secret between
  ships.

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
   makes the next identical request read the row store again within the cache's bound of
   30 seconds (Differences item 13 (a)). W1, `cache.test.ts` "an answer made during a
   publish is cached under the old number; 5 s after the reading the number is read again
   and the next request reads the row store".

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
| after phase 2's copying is on, and phase 3's step 0 | phase 3: R1, L1, O1, P3, D3, S1 |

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
ports 6246 to 6248) is untouched by phases 1 and 2 and runs once at the join. In phase 3,
also the coordinator's alone: the primary zone's routes, the production run of the
synthetic test, and `make compare-live`, never two of the last two at once (both ask the
server, whose one thread still answers clients until the cutover).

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

## Phase 3: the API answered by the API Worker

Detailed Thu 2026-12-17; not built. The shapes the units share are fixed in
[the interfaces](2026-12-17-server-on-cloudflare-interfaces.md#16-phase-3), section 16; the
edge-case run that gates the cutover is defined in
[the synthetic test](2026-12-17-server-on-cloudflare-synthetic-test.md).

Terms this phase adds (interfaces 16.1): **the API addresses** are
`api-statbotics.popcornpenguins.com` (the primary API address) and
`api-statbotics.iterativerefinement.com` (the legacy API address); **the server's own
address** is the Cloud Run service's `run.app` address; **the routing switch** is
`API_ADDRESSES_SERVED_BY` in `ship.env`; **the preparatory ship** is the first ship of
phase 3's code, with the routing switch still at `statbotics-proxy`; **the cutover ship**
is the ship whose only change is the routing switch set to `statbotics-api-worker`; **the
bake** is the period of phase 2 in which every real request is copied
(`COPY_REQUESTS=1`); **a forwarded request** is a request the legacy proxy sends on to the
primary API address after the cutover ship; **a test-forwarded request** is a request to
the legacy API address carrying the rig's forward-test headers (interfaces 16.4), which the
legacy proxy forwards from the preparatory ship on, whatever the routing switch, while it
answers every other request as before; **a passed-through path** is a path the API Worker
answers with the server's own answer, read from the server's own address.

**No belief is first exercised by real clients at the cutover.** Each thing about
Cloudflare or the server that phase 3 relies on and the code cannot show is exercised
after the preparatory ship and before the cutover ship, by the rig or the synthetic test
(interfaces 16.12 lists each with its exercise): the forward from the legacy account to a
route of the primary zone and to the API Worker (`make legacy-forward-check`), a route
changing its Worker under requests (`make route-flip-check`), each proxy holding its copy
token (the ship's first-part step `proxy-secrets`), the passed-through paths and the
documentation copies at the test address, the server's own calls at its own address, and
the server's headers as clients receive them (the synthetic test's HTTP part).

**What must be true before starting the build:** phase 2's code shipped and the copying on
(`COPY_REQUESTS=1`). The build changes nothing a client sees until the cutover ship, so it
may run during the bake. **What must be true before the cutover ship** is the list under
"Before the cutover ship" below.

**What ships:** in the preparatory ship, everything below with the routing unchanged; in the
cutover ship, the routing switch alone. A client sees faster answers, and tied rows in
another order, from the cutover ship on.

### The routing after the cutover

Every path either API address serves as built (from `backend/main.py`, its six routers, and
FastAPI's own pages), and where each goes once the routing switch is `statbotics-api-worker`:

| Path | Today | After the cutover ship |
|---|---|---|
| The 12 public `/v3` routes and `/v3/` (the six entity roots `/v3/team/` and so on are no route of the server's and stay 404) | the server, through the proxy | the API Worker, from the row store, through its cache |
| `/v3/site/upcoming_matches`, `/v3/site/noteworthy_matches/{year}` (the two page exceptions, `frontend/src/api/serverExceptions.ts`; the pages call `BACKEND_URL` = `https://api-statbotics.popcornpenguins.com/v3/site`) | the server | the API Worker, from the row store. The pages need no new build: their address is the primary API address |
| `/` (`{"Hello":"World"}`) | the server | the API Worker, the same bytes |
| `/docs`, `/redoc`, `/docs/oauth2-redirect`, `/openapi.json` | the server (FastAPI's pages) | the API Worker, static copies of the server's bytes (unit O1) |
| `/info` | the server | a passed-through path: the API Worker answers the server's `/info` (decision 23) |
| `/v3/data/failures` (the failure check) | the server | a passed-through path, `since` included (decision 23); the uptime monitor calls it here |
| `/v3/data/` and its pipeline routes (`reset_all_years`, `reset_curr_year`, `update_curr_year`, `update_curr_year_debug`, `revalidate_tba`, `refresh_teams`, `update_icons`, `gc_blobs`, `update_trailing_year`, `close_trailing_year`) and `/v3/site/update_curr_year` (the gate) | the server | `404 {"detail":"Not Found"}` at both API addresses (decision 24). The server answers them at its own address only: Cloud Scheduler already calls that address (`deploy.sh step_scheduler`); the pipeline's own calls move there by `BACKEND_URL` (below); the rig's targets move there (unit D3) |
| `/_row-store/…`, `/_compare/sort-values` | the API Worker, test address | the test address only; `404` at the API addresses (decision 25) |
| Any other path | the server's 404 | the API Worker's 404, the same bytes |

How each address reaches the API Worker:

- **The primary API address**: the primary zone's Worker route `api-statbotics.popcornpenguins.com/*`
  names `statbotics-api-worker` instead of `statbotics-proxy`, set by the new ship step
  `api-routes` from the routing switch. The proxy script is still uploaded at every ship,
  so the switch set back to `statbotics-proxy` restores it by one ship.
- **The legacy API address**: its zone and its route are in the second Cloudflare account,
  which cannot name a Worker of the primary account. The legacy proxy, uploaded with the
  routing switch, sends every request on to the primary API address as a forwarded request
  (interfaces 16.4): the same method, path, query and body, the client's headers, and the
  copy token with the client's address and user agent, so the limits count the client and
  not the proxy. It copies nothing. The legacy site's redirect is unchanged. Before the
  cutover the same forward is exercised by test-forwarded requests only (`make
  legacy-forward-check`, the synthetic test's legacy slice); every other request is answered
  as in phase 2. **The window**: the legacy proxy takes the routing switch at
  `upload-proxies`, the primary route at `api-routes`, minutes later; in between (and while
  a ship that failed between the two is left) a forwarded request reaches the primary proxy
  and is answered by the server, correctly. The primary proxy drops every `x-statbotics-*`
  header before asking the server and copies no request that carries the copy token (D3).
- **The test address**: unchanged; it answers what the API addresses answer, plus the
  publish protocol and the sort values read.

**The pipeline's own calls** (`src/data/router.py`: the background calls of
`update_curr_year`, `update_trailing_year`, `close_trailing_year` and `reset_curr_year`)
go to `BACKEND_URL`, which as built is `https://api-statbotics.popcornpenguins.com`, set once
by `deploy.sh step_backend`. From the preparatory ship every roll sets `BACKEND_URL` to the
server's own address (it joins `SET_BY_ROLL`), so the calls reach the server whichever way
the routing switch points, and the cutover ship changes nothing for the pipeline. From the
same ship they carry the user agent `statbotics-pipeline/<release 12>` (P3), and the rig's
five targets call the server's own address too (D3), so from then on any request for a
pipeline path that reaches the server through the proxies is an outside caller.

### What the server at Google still does after the cutover

- **The pipeline**, unchanged: every scheduled job at its own address, every run, every
  publish of prepared files to R2 and Google's storage, the snapshot, and the send of
  changed rows to the row store after it, within its budget, as in phase 2 (decision 30).
- **`/info` and the failure check**, read through the API Worker's passed-through paths and
  at its own address by the rig.
- **The public routes at its own address**, current because the pipeline tables are its
  own: `make compare-live` and the synthetic test read them, and the switch set back makes
  them the answer again.
- **Its API latency lines**, which now count only the calls made to its own address.

### The way back and what it costs

The routing switch set to `statbotics-proxy` in `ship.env`, a pull request, and one `make
ship`. Nothing needs rebuilding: the server is current, the row store keeps receiving every
publish, and going forward again is the same switch and one ship.

- **What clients see**: until the ship's `api-routes` step the API Worker answers; from it on,
  the server, with its latency as measured before phase 3 (99th percentile 3.8 to 30.7 s by
  route family; a burst of 33 bulk pages answered last after 39 s) and the order of tied
  rows as DuckDB leaves it. The route change is one write at Cloudflare, so no request finds
  no Worker.
- **How long**: one ship. The first phase 1 ship took 335 s to `ship: live` and about 12
  minutes to `ship: ok`; the routing changes at `api-routes`, after the roll.
- **What is lost**: nothing stored. The limits' figures for direct clients stop being
  written until the next cutover.
- **When the coordinator goes back without asking** (decision 27), each read from `make
  cutover-report` with `MIN_SAMPLE=100` (the rule in numbers, set after the phase 3
  review): (1) a Worker defect giving a wrong answer (`make compare-live` `D` > 0 on a line
  that is not equal under ties, or a client's report); (2) a family and size whose block
  after holds at least 100 requests with a 99th percentile over 2 s (ordinary) or 5 s
  (bulk), the verdict `over`; (3) a 5xx or 4xx share `above` the server's: the block after
  and the server's lines in the same hours of the day over the bake (the row `like`, the
  synthetic test's hours left out) each hold at least 100 requests, and the API Worker's
  share exceeds the server's by more than 1 percentage point (one request in 100); (4) a
  user agent marked `fell to none`: at least 100 requests a day before, none after, and its
  rate in the same hours of the day before made at least 10 requests expected over the
  hours after (a Poisson count expected at 10 is 0 about one time in 22,000), with errors
  of its requests at the API Worker; (5) the legacy API address answering anything but
  the API Worker's answers (`make synthetic-test PART=http-legacy`, a line not equal). A verdict of `too
  few` acts on nothing, and the passed-through paths' own row is not a reason to go back
  (going back does not change them). The fix then follows as its own pull request and the
  cutover is repeated.

### Before the cutover ship

The cutover ship is made only when every line holds, each recorded in the progress file with
its evidence:

1. **Phase 1 verified** (its step 13), including step 9's timing rule applied (and T1 built
   if it called for it) and step 10's cause of the slow first requests found, with its fix
   shipped.
2. **The bake**: 72 hours of real traffic since the ship that set `COPY_REQUESTS=1` (the
   design's 3 days), or a shorter period the owner chose after an assessment of the traffic
   seen, recorded with its date (the owner may assess on Fri 2026-12-18).
3. **Every difference classified**: `make copy-differences HOURS=<the bake's hours>` read
   whole; each pointer and route family is equal under ties, an order the server leaves
   undefined, or a server defect of the list in
   [the synthetic test](2026-12-17-server-on-cloudflare-synthetic-test.md#server-defects),
   none a Worker defect; and `make compare-live` prints `D` = 0.
4. **The synthetic test passed**: `make synthetic-test` against the test address and the
   server, its legacy slice included, its pass condition met, on the release the cutover
   ship carries (the preparatory ship's, since the cutover ship changes only `ship.env`).
5. **The timing verdict** from `make cutover-report AT=<now> BEFORE_HOURS=<the bake's hours>`
   over the bake (its block after `AT` empty until the cutover; the server's block includes
   the synthetic test's hours, which the report names): the API Worker's answers to copies,
   by route family and size, with at least the minimum sample, have a 99th percentile of at
   most 2 s for ordinary requests and 5 s for bulk pages, and the synthetic test's latency
   part passed (items 4 and 5 of its pass condition: its bursts, its second client and its
   over-limit client).
6. **The 5xx share**: the API Worker's 5xx share on copies over the bake, the passed-through
   paths left out, is at most the server's over the same hours, and each of its 5xx Sentry
   issues is found and fixed.
7. **No outside caller of the pipeline's paths**: `make outside-callers SINCE=<the
   preparatory ship's start>` over every hour since the preparatory ship, at least 24, names
   no request for `/v3/data/*` (the failure check excepted) or `/v3/site/update_curr_year`
   that reached the server through the proxies (from Cloudflare's addresses), whatever its
   user agent (decision 24).
8. **The preparatory ship's checks held**: its ship log ends `ship: ok`; `proxy-secrets` saw
   the copy token in both proxies and the API Worker; `api-worker-check` saw the primary API
   address still served by the proxy; the run lines show the pipeline's own calls reaching
   the server at its own address with their user agent (a tick that found a change, then its
   cycle).
9. **The forward verified at the legacy API address**: `make legacy-forward-check` passed
   after the preparatory ship (a test-forwarded request reaches the primary zone's route and
   the API Worker; its answers equal the test address's, headers compared; the API Worker
   counted the rig's own client, not the proxy's).
10. **A route flipped under requests**: `make route-flip-check` passed (no request to the
    rig's route-test address answered by anything but a Worker while its route changed
    Worker twice).
11. **`content-length` through the legacy forward**: a Worker's request to another zone asks
    for compression, so an answer passed back to a client that asked for none may lose its
    `content-length`. Observed by `make legacy-forward-check` after the preparatory ship
    (it compares that header for each request of its set) and by `make synthetic-test
    PART=http-legacy` (every `Accept-Encoding` form of the HTTP part through the forward);
    a difference is fixed in the legacy proxy, or listed with its evidence, before the
    cutover.
12. **A read in flight while a ship uploads the API Worker**: every ship uploads it, which
    starts the row store's object again, and the Worker has no second try, so a read in
    flight then would be a 500. Observed at the preparatory ship: `make sentry-open` (an API
    Worker 5xx is a Sentry error) and `make api-latency DAYS=1` (the API Worker's 5xx at the
    test address and in the copies) over the minutes of the ship log's `deploy-api-worker`
    step, against the copies the bake sends through every minute. None is the evidence; any
    is a defect found and fixed before the cutover.
13. **Cloudflare's analytics script in the Worker's HTML documentation pages**: the primary
    zone writes its Web Analytics beacon into HTML it serves (seen in the server's `/docs`,
    `/redoc` and `/docs/oauth2-redirect` through the proxy Worker: 1,310, 1,270 and 3,379
    bytes against the copies' 943, 903 and 3,012). Cloudflare's documentation (Web
    Analytics, "Get started" and "Rules", read Thu 2026-12-17) states the automatic setup
    injects the beacon on every page of a proxied zone by default, scoped by Web Analytics
    rules per hostname and path, and not at all for an answer sent with `Cache-Control:
    no-transform`; it does not say whether Worker answers are excluded, and the proxy's
    answers show they are not. So the API Worker's pages at the API addresses are expected
    to carry the same script as the server's do now. Observed by `make synthetic-test
    PART=http` (it compares the three pages at the primary API address with the test
    address, headers and bytes): equal bytes, or a difference recorded with its evidence in
    the progress file and added to the synthetic test's allowed differences or server
    defects, before the cutover.
14. **Burst isolation measured at the test address** after the ship that carries it
    ([the burst findings](2026-12-17-server-on-cloudflare-burst-findings.md), "Measuring
    after the ship"): the three `make burst-measure` runs, then `make limits-table`. The
    target is the owner's for ordinary requests: other clients' requests within 2 s at the
    99th percentile during a burst. It passes when (a) in each of the three runs the
    `cached` line (the other client's requests, at most six, so its max stands for the 99th
    percentile) has a max of at most 2,000 ms, and (b) `make limits-table HOURS=24`, over a
    day after the ship holding at least one burst interval, prints in "Other clients during
    a burst" a "during … burst intervals" line whose 99% is at most 2 s. The line does not
    split other clients' requests by size, so a bulk page of another client counts against
    the 2 s too; a 99% over 2 s is read against those intervals' slow lines and recorded with
    its evidence, never passed by judgment.
15. **The publish step's production cost**: `make runs HOURS=24`, over a day after the ship
    that made a publish cost what changed, holding at least one cycle that published a
    scored match. Its "row store step" line for the cycle that played (`cycle-current`, or
    `cycle-trailing` when only the trailing season played) shows `send_s max` at most
    `ROW_STORE_SEND_BUDGET_S` (15 s), and each run it counts under `row-store-behind` is
    found in `make sentry-recent-logs MIN=1440` and is not a partial cycle (it is a full
    cycle or pays a release's rebuild, which one budget does not cover). Every
    source's line shows `row-store-owed 15 min 0`; and `make
    failure-check` shows no standing `row-store-owed` with a subject ending `/changed`. The
    `row_store_plan_s` figures are recorded in the progress file beside the estimates of
    the interfaces' "Settled after the preparatory ship". Week 1, in which every publish
    changes every row, is outside this condition (the progress file's open item).
16. **The synthetic test passed after these fixes shipped**: condition 4 again, on the
    release that carries the burst isolation, the publish step's fix and the synthetic
    test's own fixes, its latency part re-run whole (its bursts and its second client).
17. **The answers Cloudflare shapes, seen at the test address** after the ship that carries
    the fixes of the synthetic test's first run (interfaces, "Settled after the synthetic
    test's first run"): two facts no contained test can show. Whether the runtime gives the
    Worker's slash redirect, sent with no stated length, the same framing a client receives
    from the server (no `content-length` over HTTP/2, `transfer-encoding: chunked` over
    HTTP/1.1, neither to a `HEAD`); and whether Cloudflare's managed robots.txt keeps the
    Worker's `cache-control: max-age=14400` on `/robots.txt`. Observed by `make
    synthetic-test PART=http` (lines `http/134` to `http/172`) or by the same requests read
    by hand at both addresses: equal, or the difference recorded with its evidence before
    the cutover. Neither zone has a rate limiting rule: the legacy zone's (`statbotics API:
    60 req per 10s per IP`, on `/v3` paths of the legacy API address, since Fri 2026-07-10)
    was deleted Mon 2026-12-21 12:16 PT, so a legacy client meets only the API Worker's
    limits after the cutover, as a primary one does.

### Step 0 (coordinator)

As interfaces 16.10. Its output is one commit on the phase 3 build branch, cut from
`cph-staging` after phase 2's last fix merged; it deploys nothing.

- [ ] Remove the publish probe and the idle probe (decision 10): `PUBLISH_PROBE` and
      `IDLE_PROBE` from `ship.env`, the `Makefile`'s `deploy-api-worker` and `wrangler.toml`'s
      `[triggers]`; the probe in `publish.ts`, `index.ts`'s `scheduled`, `queries.ts`'
      `PROBE_LOOKUP` and `PROBE_PAGE`; `lines.publishProbe` and `lines.idleProbe`;
      `sentry_setup.py`'s `row-store-timing` and `idle-probes` and their `Makefile` targets;
      their tests and their mentions in DEPLOY.md. A, D and `test_rig_documents.py` pass.
- [ ] Remove `ROW_STORE_SEND` (interfaces 1 said phase 3's first ship removes it):
      `settings.py`, `test_settings.py`, the roll's `ROLL_ENV`, `ship.env`, the switch's one
      call in `send.py`, and every test that sets it. B and D pass.
- [ ] `BACKEND_URL` joins `SET_BY_ROLL`; the roll reads the service's `status.url` into
      `server_url` (`SERVER_URL_READ`, as `DEPLOY_API_WORKER_CMD` reads its `origin`) and sets
      `BACKEND_URL=$server_url`; `test_settings.py` and `test_ship_target.py` cases ("the
      roll sets `BACKEND_URL` to the server's own address"; "`--list roll` names
      `BACKEND_URL`").
- [ ] `TEST_ADDRESS` passed to the API Worker as `--var TEST_ADDRESS:…`; `types.ts`'s `Env`
      gains it, and the shapes R1 and L1 share (interfaces 16.3 and 16.7): `type Address =
      "primary" | "legacy" | "test"`, `type Size = "ordinary" | "bulk"`, `RequestFacts`
      gaining `address`, `size` and `synthetic`, and `requestClass(request, env)` in
      `api-worker/src/request_class.ts` (owned by R1 after step 0) with its call in
      `index.ts`, its body deriving the three values as 16.7 says, with its test
      `test/step0/request_class.test.ts`. L1 builds against these and changes none.
- [ ] The skeletons, each body `not built`: `api-worker/src/server_paths.ts`,
      `api-worker/src/docs/index.ts`, `api-worker/src/synthetic/index.ts`,
      `api-worker/scripts/synthetic-test.ts`, `backend/scripts/make_api_docs.py`,
      `backend/scripts/record_synthetic_answers.py`, `backend/scripts/make_api_routes.py`,
      and in `docs/superpowers/rig/deploy/` `outside_callers.py`, `proxy_secrets.py`,
      `legacy_forward_check.py` and `route_flip_check.py`, with the signatures of
      interfaces 16.
- [ ] Commit. `all` passes (the page suite left for the join).

### R1 The API Worker at the API addresses

Design: phase 3 "What ships"; "The API Worker and the row store" (both addresses, the page
exceptions, `/info`, the failure check). Files: interfaces 16.11, row R1. Produces
interfaces 16.3 to 16.6.

- [ ] `test/r1/addresses.test.ts`: "at an API address `/_row-store/…` and
      `/_compare/sort-values` are the server's 404 and reach no row store"; "at the test
      address they answer as in phase 2"; "the `x-row-store-*` headers are on answers at
      the test address only"; "`/` answers the server's `{"Hello":"World"}`"; "`/v3/data/*`
      other than `/v3/data/failures`, and `/v3/site/update_curr_year`, are the server's 404
      at every address and reach neither the server nor the row store". A1: fail.
- [ ] `test/r1/server_paths.test.ts`, the server's own address stood in for by the
      runtime's fetch mock: "`/info` and `/v3/data/failures?since=…` answer the server's
      status, content type and bytes, a 503 included"; "the query is passed whole and no
      client header but `user-agent` is sent"; "a passed-through path is never cached";
      "a server that does not answer within `SERVER_PATH_TIMEOUT_MS`, or answers no HTTP,
      is a 500 with the server's body and one `lines.error`". Implement
      `server_paths.ts`. Commit.
- [ ] `test/r1/headers.test.ts`, against `backend/tests/data/cors_vectors.json` (made by
      `backend/scripts/make_cors_vectors.py` with the server's app, held by
      `backend/tests/test_cors_vectors.py`: "the vectors are the script's output"): "an
      answer from the cache carries no `age`, `last-modified` or `accept-ranges`"; "with no
      `Origin` an answer has no `access-control-*` header, with one it has the headers the
      vector of that origin and method has, a preflight included"; "a `Range` header is
      ignored: 200 and the whole body"; "`If-None-Match` and `If-Modified-Since` are
      answered 200 with the whole body". Commit.
- [ ] `test/r1/forwarded.test.ts`: "a request with a valid copy token and the
      `x-statbotics-client-*` headers but no `x-statbotics-server-*` header is a forwarded
      request: answered as the client's own, its client taken from the headers, never
      compared"; "a forwarded request with an invalid token is 401"; "a request with no
      token is identified by its own address whatever `x-statbotics-client-*` it carries";
      "a copy (with the `x-statbotics-server-*` headers) is compared as in phase 2"; "a copy
      of a passed-through path is answered and not compared"; "a copy whose client user
      agent is the synthetic test's writes no `copy-difference` line". The phase 2 tests in
      `test/w1/`, `test/q2/`, `test/q3/`, `test/c1/` and `test/join/` that the new behaviour
      changes are changed with it. Commit.
- [ ] `test/r1/headers.test.ts` also: "a slash redirect (307) carries the server's
      `content-type` and `content-length` and a `location` naming `https` and the address
      asked"; "a `HEAD` answered 405 carries the server's `content-length`".
      `test/r1/route_table.test.ts`: "`ROUTES` names exactly the routes and query parameters
      of `backend/tests/data/api_routes.json`", the file made from the server's app by
      `backend/scripts/make_api_routes.py` and held by `backend/tests/test_api_routes_file.py`
      ("the file is the script's output"). A and B pass. Commit.

### L1 The lines and their readers

Design: phase 3 "How it is verified" (the latency lines against the targets, the 5xx share,
the same user agents asking as before). Files: interfaces 16.11, row L1. Produces
interfaces 16.7.

- [ ] `test/l1/lines.test.ts`, given `RequestFacts` as step 0 fixed them: "one summary line
      per family, size, address and `synthetic` per isolate per interval"; "a passed-through
      path is counted in its own family `server_path`"; "`slow` lines carry `size`,
      `address` and `synthetic`"; "a request answered 400, 404 or 422 writes one `refused`
      line per route family, status and set of query keys a day, at most 500 a day".
      A1: fail. Implement. Commit.
- [ ] `test_sentry_setup.py`, against recorded Sentry answers: "`cutover-report` prints, per
      family and size, the server's lines over the `--before-hours` before `--at`, the API
      Worker's lines from copies over the same hours, and its lines from the API addresses
      after `--at`: requests, p50, p90, p99, max, 4xx share, 5xx share and cache hits, and
      the verdict against 2 s (ordinary) and 5 s (bulk)"; "a block of fewer than
      `--min-sample` requests has the verdict `too few`"; "the family `server_path` is
      printed in its own row and left out of the 5xx and 4xx verdicts"; "it names the hours
      of synthetic runs inside the server's block"; "it prints each user agent of the
      `client-limits` lines with at least `--min-requests` a day before `--at`, with its
      requests a day after, and names each that fell to none"; "lines with `synthetic` are
      left out of the latency blocks and kept in the user agents"; "`quiet-hours` prints the
      server's public requests per Pacific hour over `--days` and names the quietest window
      of `--hours`"; "`api-latency` reads `size` and `address`". D passes. Commit.

### O1 The documentation pages

Design: "The two page exceptions … are answered by the API Worker too, as are `/info`, the
failure check and the API's documentation page, which is a static page with the content of
the server's interactive one". Files: interfaces 16.11, row O1. Produces interfaces 16.6.

- [ ] `backend/tests/test_api_docs_copy.py`: "the copies in `api-worker/src/docs/` are
      `make_api_docs.py`'s output from the server's app" (`/openapi.json`, `/docs`,
      `/redoc`, `/docs/oauth2-redirect`, each its bytes and content type). B1: fail.
      Implement `make_api_docs.py`; make the copies. Commit.
- [ ] `test/o1/docs.test.ts`: "each of the four paths answers its copy's bytes with the
      server's status and content type"; "another method is the server's 405"; "the page's
      reference to `/openapi.json` names the same address". Implement `src/docs/`. A1
      passes. Commit.

### P3 The publish step, now that clients read the row store

Design: "A publish writes only what changed"; phase 3 "What ships" (the pipeline's own calls
by a setting). The send stays where phases 1 and 2 put it, after the snapshot within its
15 s budget (decision 30, a difference from the design listed at the top); what changes is
how soon a debt of a live season is paid and when it is a failure. Files: interfaces 16.11,
row P3. Produces interfaces 16.8.

- [ ] `test_row_store_owed.py`: "each tick pays the debts of the live seasons (the current
      season, the trailing season while its window is open) and of the teams table, within
      `ROW_STORE_SEND_BUDGET_S`, after its probe"; "a debt of a live season or of the teams
      table older than `send.OWED_LIVE_S` (900 s, three ticks) records `row-store-owed`";
      "a debt of a past season is paid by the daily sweep and is `row-store-owed` after
      `send.OWED_MAX_S` (26 h), as in phase 2"; "a tick that finds the pipeline lock
      held pays nothing and the debt's age keeps counting". `test_row_store_publish.py`
      (kept as in phases 1 and 2): "each of the five publish places sends after every
      prepared file and the snapshot", "a send refused … records `row-store-failed`, repeats
      no run …", "a row store that does not answer holds the run for no longer than the
      budget …". B1: fail.
- [ ] Implement the tick's payment (`send.pay_owed(live_only=True)` from `src/data/router.py`'s
      tick, under the lock it already holds) and the two bounds; the server's own calls in
      `src/data/router.py` and `src/data/main.py` send `User-Agent:
      statbotics-pipeline/<release 12>` (`test_pipeline_user_agent.py`: "every call through `BACKEND_URL`
      carries the pipeline's user agent"). The send's catch keeps its `kept` entry on the
      allowed-fallbacks list, its deciding section now the plan's Differences item 11 (the
      owner's ruling of Thu 2026-12-17). `backend/CLAUDE.md`'s "The row store" states what a
      client of the API sees when the row store is behind and the two bounds. B passes.
      Commit.

### D3 Deploy, rig and documents for phase 3

Design: phase 3 "What ships" (the pipeline's own calls by a setting, the uptime monitor),
"Deploys", "Differences from the code as built". Files: interfaces 16.11, row D3. Produces
interfaces 16.2, 16.4 (the proxy's side), 16.9.

- [ ] `test_ship_target.py`: "the first part runs `api-routes` after `roll` and before
      `upload-files`"; "`api-routes` points the primary API address's route at
      `API_ADDRESSES_SERVED_BY` and writes nothing when it already names it"; "a routing
      switch other than `statbotics-proxy` or `statbotics-api-worker` stops the ship before
      anything is built, naming it"; "`reprocess-curr-year`, `update-curr-year`, `tba-sweep`,
      `refresh-teams` and `update-icons` call the server's own address"; "`sentry-setup`
      gives the uptime monitor `https://<API_DOMAIN>/v3/data/failures`"; "`synthetic-test`,
      `synthetic-catalogue`, `cutover-report`, `quiet-hours`, `outside-callers`,
      `legacy-forward-check` and `route-flip-check` call their scripts with the addresses
      they name"; "the first part runs `proxy-secrets` after `proxy-permissions`, before
      anything is built or uploaded"; "the first part runs `legacy-forward-check` directly
      after `upload-proxies`, before the roll" (moved there after the phase 3 review). `test_proxy_secrets.py`: "it reads the bindings of
      `statbotics-api-worker` and of `statbotics-proxy` in both accounts and fails, naming
      the Worker, when one holds no `COPY_TOKEN`"; "it writes nothing". D1: fail. Implement
      in the `Makefile`, `ship.env`, `proxy_secrets.py` and the `deploy.sh` step
      `api-routes`. Commit.
- [ ] `test_legacy_forward_check.py` with an opener stand-in: "with the routing switch at
      `statbotics-proxy` it sends test-forwarded requests through the legacy API address,
      one aimed at the primary API address (its answer is the server's, as the primary
      address answers it directly) and the set aimed at the test address (a small answer, a
      bulk page, a 404, a 422, a `HEAD`, a preflight with an `Origin`), and compares each
      with the test address asked directly, status, body and headers but the allowed
      list"; "with `statbotics-api-worker` it sends the same set as plain requests to the
      legacy API address and compares them with the primary API address"; "it reads back the
      `client-limits` line of its own user agent and fails when the client is the proxy's";
      "the copy token is read from Google's secret store into the process and sent in a
      header only". `test_route_flip_check.py`: "with the route-test address's route naming
      the proxy, it sends 10 requests a second, writes the route to the API Worker, back to
      the proxy, and fails on any answer that is not a Worker's (a 5xx of Cloudflare's, a
      52x, no answer)". Implement both and the `deploy.sh` step that makes the route-test
      address once (its placeholder record and route, as `step_dns_pp` makes the API
      address's). Commit.
- [ ] `test/q1/proxy.test.ts` and `test_proxy_scripts.py`: "with the routing switch
      `statbotics-api-worker` the legacy proxy sends every request, any method, to the
      primary API address with the copy token, the client's address and user agent and
      the legacy address, and copies nothing"; "with `statbotics-proxy` it answers from the
      server's own address and copies as in phase 2"; "the legacy site's redirect is the
      same under both"; "a legacy proxy holding no copy token, with the switch at the API
      Worker, answers 500 naming the missing secret and forwards nothing"; "under either
      value, a request carrying the forward-test headers with a valid token is forwarded to
      the target it names, and one with a wrong token is answered as any request";
      "the primary proxy drops every `x-statbotics-*` header before asking the server and
      copies no request that carries the copy token".
      `test_api_worker_check.py`: "with `--served-by statbotics-api-worker` the primary
      route names the API Worker and each API address's `/v3/` carries the release's header
      within the bound"; "with `statbotics-proxy` the primary API address's `/v3/` carries
      no `x-statbotics-release`"; "the legacy API address is judged by its answer, read
      through its own address". `test_outside_callers.py` with a fake `gcloud`: "it reads
      the service's request logs for the pipeline's paths since `--since`, read-only, and
      prints each caller by remote network (Cloudflare's addresses, Google's, other) and
      user agent with its count, the pipeline's, Cloud Scheduler's and the rig's user agents
      marked"; "a request from Cloudflare's addresses is named an outside caller whatever its
      user agent". Implement `proxy/legacy.js`'s forward and test forward, `proxy/primary.js`'s
      header drop, `api_worker_check.py`, `outside_callers.py`. D and A pass. Commit.
- [ ] `smoke.py --run-update` asks `/v3/data/update_curr_year` at the server's own address
      (`--server-url`), and `make smoke` passes it (`test_smoke.py` "the update call goes to
      `--server-url`"); [RIG.md](../rig/RIG.md) says so. Commit.
- [ ] DEPLOY.md: the routing switch and both values, `api-routes`, `proxy-secrets`,
      `legacy-forward-check`, `route-flip-check`, the forwarded and test-forwarded legacy
      requests, the passed-through paths, the new targets, where the pipeline's own calls go,
      and the two bounds of `row-store-owed`. [DATA-REFRESH.md](../rig/DATA-REFRESH.md): the
      self-calls at the server's own address with their user agent, and the tick's payment
      of live debts. The root CLAUDE.md: the server's description, the static-files rule's
      sentences (the public API and the page exceptions answered by the API Worker when the
      routing switch says so), and the row store's bullet of "Checking that the mirror runs
      well" (a live season's debt is `row-store-owed` after 15 minutes, a past season's after
      26 h). `test_rig_documents.py` and `test_documents.py` pass. Commit.

### S1 The synthetic test

Defined in [the synthetic test](2026-12-17-server-on-cloudflare-synthetic-test.md). Files:
interfaces 16.11, row S1. Consumes `equalUnderTies` (interfaces 9.4) as built.

- [ ] `test/s1/generator.test.ts`: "the production profile's set is the same bytes on every
      run"; "its size per part is the document's table"; "every route of `ROUTES` and every
      parameter of each appears with each of its value classes"; "every column of
      `schema.json` appears as `metric` with `ascending` absent, `true` and `false`"; "a
      line holds only a method, a path, a query and the headers its part names". A1: fail.
- [ ] `test/s1/classify.test.ts`: "each class has its vectors: equal, equal under ties, order
      undefined at the server, each server defect of the list, unstable (each kind of
      evidence), Worker defect"; "a line with a listed server defect and another difference
      is a Worker defect"; "an unstable line with no evidence is a Worker defect"; "a walk
      on the Worker side whose pages overlap, drop a row or disagree with the whole list's
      length is a Worker defect"; "a header outside the allowed list differs"; "a Worker 5xx
      is a Worker defect whatever the server answered"; "`/info` is compared by status,
      content type and its keys". Implement `src/synthetic/`. Commit.
- [ ] `backend/tests/test_synthetic_answers_recorded.py`: "`synthetic_answers.jsonl` holds
      the server's answers over the API fixture for the fixture profile's set, the clock
      fixed as `answers.jsonl`'s"; record them with `record_synthetic_answers.py`.
      `test/s1/fixture_run.test.ts`: "the fixture profile's set sent to the API Worker over
      `rows.jsonl` classifies with no Worker defect" (passes at the join, after R1 and O1).
      Commit.
- [ ] `test/s1/runner.test.ts`, with four local stand-ins and a clock the test moves: "the
      server side is asked one request at a time, with a pause after each answer of twice
      its time and at least 0.25 s"; "it refuses to start a part that asks the server
      outside the window it is given"; "it stops, writing where, when the median of the
      server's last 20 answers is over three times its part's baseline or three of its last
      20 answers are 5xx"; "`--resume` goes on from the line after the last one written";
      "bursts, idle, publish and the pipeline's paths go to the test address only, and no
      pipeline path is ever sent to the server"; "the legacy slice goes through the legacy
      stand-in with the forward-test headers"; "the summary line, the run file and the exit
      status". Implement `scripts/synthetic-test.ts`. A passes. Commit.

### The coordinator, through phase 3

1. [ ] Step 0. Then R1, L1, O1, P3, D3 and S1 in parallel, each in its own worktree; merge
       each, setting `PINNED` and `"round"`; run `all` once at the join with the page suite,
       recording each suite's time (a total past a few minutes is a finding fixed before the
       pull request).
2. [ ] One review of the whole branch with the review lens, by a fresh reviewer given the
       design, this section and the code; findings fixed.
3. [ ] The preparatory ship: pull request, merge, `make ship` with the routing switch at
       `statbotics-proxy`. Record the ship log's last line and its start (the `SINCE` of
       line 7); check line 8 of "Before the cutover ship"; read `/info`, `/v3/data/failures`
       and the four documentation paths at the test address beside the server's own
       address. Then `make sentry-setup`: the uptime monitor moves to the primary API
       address's failure check (the server answers it there until the cutover, the API
       Worker passes it through after). Then `make legacy-forward-check` and `make
       route-flip-check` (lines 9 and 10), and the other exercises of interfaces 16.12.
4. [ ] `make synthetic-catalogue` (once; the catalogue checked in by a pull request), then
       `make synthetic-test`, in the window `SYNTHETIC_WINDOW` once `make quiet-hours` says it holds, resumed after
       any stop. Each Worker defect is fixed at its cause, shipped, and the run repeated
       until it passes; each server defect is checked against its listed signature. Record
       the summary line and the run file's name.
5. [ ] At the end of the bake (or of the owner's shortened period): lines 2 to 7 of "Before
       the cutover ship", each recorded.
6. [ ] The cutover ship: a pull request setting `API_ADDRESSES_SERVED_BY=statbotics-api-worker`,
       merge, `make ship`. Record the ship log, the time of its `api-routes` step (the
       cutover's `--at`) and `api-worker-check`'s lines for both API addresses.
7. [ ] "Observing the cutover", below, at 1 hour, 24 hours and 72 hours after it. Going back
       is decision 27's.
8. [ ] `make limits-table HOURS=72` over the API Worker's direct clients, given to the owner
       (the design's item 4).
9. [ ] Mark phase 3 verified in the progress file. **The build pauses here** until the owner
       says to go on; phase 4 is not started, its first part included.

### Observing the cutover

| What | Command | Holds when |
|---|---|---|
| Latency against the targets | `make cutover-report AT=<api-routes time> BEFORE_HOURS=72` | per route family and size with at least 100 requests (`MIN_SAMPLE`; a block with fewer says `too few` and decides nothing), the API Worker's 99th percentile at the API addresses is at most 2 s for ordinary requests and 5 s for bulk pages; the server's figures over the bake are printed beside it |
| The 5xx share | the same report; `make sentry-open` | the API Worker's 5xx share at the API addresses, the passed-through paths left out, is at most the server's over the bake (blocks of at least `MIN_SAMPLE`), and every 5xx issue is found |
| The 4xx share | the same report | per family, the API Worker's 4xx share is at most the server's over the bake (blocks of at least `MIN_SAMPLE`), and each request form in its `refused` lines (interfaces 16.7) is read and found: a client broken by an incompatibility is answered 400, 404 or 422, not 5xx |
| The passed-through paths | the same report's `server_path` row; `make failure-check` | they answer as the server does; a 500 there is the server's, read in its own row, and not a reason to go back |
| The legacy API address the same as the primary | the synthetic test's HTTP part with `PART=http-legacy`, at 1 hour | every line equal between the two API addresses, headers included but the allowed list |
| The same clients asking | the same report's user agents | every user agent with at least 100 requests a day during the bake asks after the cutover; one that fell to none is found before phase 3 is verified |
| Both API addresses on the API Worker | `api-worker-check` inside the ship; `make api-latency` (`address` `primary` and `legacy`) | both carry the release's header; both have summary lines |
| The pipeline still runs | `make runs`, `make failure-check`, `make info` | ticks, cycles and daily jobs finish as before; the failure check is ok through the API address |
| The row store keeps up | `make runs` (`row_store_send_s`, `row_store_owed`, `row_store_owed_age_s` per publish and tick, beside the bake's); `make failure-check` | no `row-store-owed` and no `row-store-failed`; a send's length within the bake's range. A slow send delays no page (it runs after the snapshot, within 15 s); a debt that outlives its bound is a failure to find, not a reason to go back, since going back leaves the send as it is |
| Answers still the server's | `make compare-live`, once a day for the 72 hours | `D` = 0 |
| The limits, still logging | `make limits-table HOURS=24` | no line with `acting` 1; the figures are now the clients' own |

The comparison is not continued in the other direction (decision 26): copying each answer
back to the server would put every request on its one thread again; the daily
`make compare-live` reads both over the real-request and edge-case sets instead.

**The limits enforced later.** The owner reads the limits' table and says when they act;
that ship sets `LIMITS_ACT=1`, is verified by the limits' log (requests waiting, no 429 for
any client seen before), and is undone by `LIMITS_ACT=0` and one ship. It is made on the
owner's word whenever it comes; the pause after phase 3 does not hold it.

### How phase 3 ships

Two ships by `make ship`, every deploy identical: the preparatory ship (all of phase 3's
code, the routing switch at `statbotics-proxy`), then the cutover ship (only the routing
switch changed); one more per fix. The preparatory ship changes three things for the
server while it still answers clients: its own calls go to its own address with their user
agent, each tick pays the live seasons' debts within the 15 s budget (after the cycle it
scheduled, never in a daily job's minute), and a live season's rows whose inputs changed,
owed longer than 15 minutes, are a failure. The publish itself is as in phase 2.

**What the cutover leaves unused, and when it goes.** The primary proxy, both proxies' copy
code, the copy comparison in the API Worker, `make copy-differences`, the test forward and
`make route-flip-check` have no caller after the cutover but through going back. They stay
while going back is one ship, and go in phase 6, when the server is deleted and no going
back remains.

---

## Phases 4 to 6, in outline

Each is detailed in this plan, with its units' tests, when the phase before it is verified
and the owner has said to go on (the build pauses after phase 3).

### Phase 4: the pipeline moves to Cloudflare

- **Before starting:** phase 3 verified and the owner's word to go on (Thu 2026-12-17: the
  build pauses after phase 3, so the first part, which the design allows to start while
  phases 1 to 3 run, waits too); the switch needs a day on which no event is live.
  `/info` and the failure check move off the server in this phase (decision 23).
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
| An identical request answered from the cache; a cached answer outlasts a publish by at most 30 s (`IN_FORCE_MAX_AGE_MS`) | `cache.test.ts`; `classify.test.ts` "the read after a publish's commit" | A | W1, S1 | `make synthetic-test PART=publish` (its read at the cache's bound) |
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

### Phase 3

Makefile targets this phase adds, each D3's deliverable (its `Makefile` line) with the
script's owner in brackets: `make synthetic-test` and `make synthetic-catalogue` (S1),
`make cutover-report` and `make quiet-hours` (L1), `make outside-callers`, `make
legacy-forward-check` and `make route-flip-check` (D3); the ship steps `api-routes`,
`proxy-secrets` and `legacy-forward-check` (D3).
`make row-store-timing` and `make idle-probes` are removed at step 0.

| The design's guarantee | Contained test | Cmd | Unit | In production |
|---|---|---|---|---|
| Both API addresses are answered by the API Worker | `test_ship_target.py` "the first part runs `api-routes` …", "`api-routes` points the primary API address's route …"; `proxy.test.ts` "with the routing switch `statbotics-api-worker` the legacy proxy sends every request …"; `forwarded.test.ts`; `test_api_worker_check.py` "with `--served-by statbotics-api-worker` …" | D, A | D3, R1 | `api-worker-check` inside the cutover ship; `make api-latency` (`address` `primary` and `legacy`) |
| Every route keeps its address, its parameters and its answers; tied rows in any order | `answers.test.ts`, `params.test.ts` (phase 1); `fixture_run.test.ts`; `classify.test.ts`; `headers.test.ts` | A | C1, W1, S1, R1 | `make synthetic-test` before the cutover; `make compare-live` daily for 72 hours after |
| The two page exceptions answered by the API Worker | `upcoming.test.ts`, `noteworthy.test.ts` (phase 1); the synthetic test's fixture run (their lines) | A | W2, S1 | `make synthetic-test`; `make cutover-report` (their families) |
| `/info` and the failure check answered at the API addresses | `server_paths.test.ts` | A | R1 | `make info`, `make failure-check` through the API address after the cutover |
| The documentation page | `test_api_docs_copy.py`; `docs.test.ts` | B, A | O1 | the four paths at the API address, read once after the cutover ship |
| The cache, for everyone | `cache.test.ts` (phase 1); `headers.test.ts` "an answer from the cache carries no `age` …" | A | W1, R1 | `make cutover-report` (`cache_hits` on the summary lines) |
| The limits still logging without acting | `client_queue.test.ts` (phase 2); `forwarded.test.ts` "… its client taken from the headers …" | A | Q3, R1 | `make limits-table HOURS=24`: `acting` 0, a client's own figures |
| The pipeline's own calls go to the server's own address, by a setting | `test_settings.py` "`--list roll` names `BACKEND_URL`"; `test_ship_target.py` "the roll sets `BACKEND_URL` to the server's own address" | B, D | step 0 | `make runs` after the preparatory ship: a tick's change followed by its cycle |
| The uptime monitor calls the API Worker | `test_ship_target.py` "`sentry-setup` gives the uptime monitor `https://<API_DOMAIN>/v3/data/failures`" | D | D3 | `make sentry-setup`'s line `uptime monitor changed (url)`, then `found` |
| Writes are exact, delayed and never skipped; the pages never wait for the row store (Differences item 11) | `test_row_store_owed.py` "each tick pays the debts of the live seasons …", "a debt of a live season … older than `send.OWED_LIVE_S` … records `row-store-owed`", "a debt of a past season … after `send.OWED_MAX_S`"; `test_row_store_publish.py` (phases 1 and 2) | B | P3 | `make runs` (`row_store_owed`, `row_store_owed_age_s`, `row_store_send_s`), `make failure-check` |
| The pipeline's paths and the publish protocol are not answered at the API addresses (decisions 24, 25) | `addresses.test.ts` | A | R1 | the synthetic test's HTTP part |
| The legacy API address's forward works before any client depends on it | `proxy.test.ts` "under either value, a request carrying the forward-test headers …"; `forwarded.test.ts`; `test_legacy_forward_check.py` | A, D | D3, R1 | `make legacy-forward-check` after the preparatory ship and inside every ship; the synthetic test's legacy slice |
| A route changes its Worker with no request unanswered | `test_route_flip_check.py`; `test_ship_target.py` "`api-routes` points …" | D | D3 | `make route-flip-check` |
| Every proxy holds its copy token before a ship changes anything | `test_proxy_secrets.py`; `test_ship_target.py` "the first part runs `proxy-secrets` …" | D | D3 | the `proxy-secrets` line of every ship log |
| Nothing but the pipeline itself is counted as the server's own calls | `test_pipeline_user_agent.py` "every call through `BACKEND_URL` carries the pipeline's user agent"; `test_outside_callers.py` | B, D | P3, D3 | `make outside-callers SINCE=…` |
| The route table matches the server's | `route_table.test.ts`; `test_api_routes_file.py` | A, B | R1 | — |
| The latency lines against the targets (2 s; 5 s for bulk pages) | `lines.test.ts` (L1) "one summary line per family, size and address …"; `test_sentry_setup.py` "`cutover-report` prints …" | A, D | L1 | `make cutover-report`, before the cutover over the bake and after it |
| The 5xx share | `test_sentry_setup.py` "`cutover-report` prints … 5xx share …"; `routes.test.ts` "a request the row store fails is a 500 …" (phase 1) | D, A | L1, W1 | `make cutover-report`; `make sentry-open` |
| The same user agents asking as before | `test_sentry_setup.py` "it prints each user agent of the `client-limits` lines …" | D | L1 | `make cutover-report` |
| No client broken by a refused request form; no verdict on too few requests | `test_sentry_setup.py` "… 4xx share …", "a block of fewer than `--min-sample` requests has the verdict `too few`"; `lines.test.ts` (L1) "a request answered 400, 404 or 422 writes one `refused` line …" | D, A | L1 | `make cutover-report` (the 4xx row, the `refused` lines) |
| Every check inside `make ship` | `test_ship_target.py`; `test_api_worker_check.py` "with `statbotics-proxy` the primary API address's `/v3/` carries no `x-statbotics-release`" | D | D3 | the preparatory and cutover ships' logs |
| An extensive synthetic test passes before the cutover (the owner's condition) | `generator.test.ts`, `classify.test.ts`, `fixture_run.test.ts`, `runner.test.ts`, `test_synthetic_answers_recorded.py` | A, B | S1 | `make synthetic-test`, its pass condition |
| Nothing outside the mirror calls the pipeline's paths at the API addresses | `test_outside_callers.py` | D | D3 | `make outside-callers SINCE=<the preparatory ship's start>` |
| The way back: the two addresses answered by the server again | `test_ship_target.py` "`api-routes` points …" (both values); `proxy.test.ts` "with `statbotics-proxy` it answers from the server's own address …"; `test_api_worker_check.py` (both values) | D, A | D3 | the ship log of a ship with the routing switch at `statbotics-proxy` (the preparatory ship shows it) |
| The limits enforced by a later ship, on the owner's word | `client_queue.test.ts` "with `LIMITS_ACT` 1 the fifth waits and the queue's 31st second answers 429" (phase 2) | A | Q3 | `make limits-table` after that ship: requests waiting, no 429 for a client seen before |

### Phases 4 to 6

Each phase's "How it is verified" in the design becomes its table here when the phase is
detailed; the production checks named in the outlines above are the ones it will map.

### Outside systems, fakes and calibration

As interfaces 12. Each fake carries what was seen from the real thing and what is only
believed; the calibration runs are coordinator steps 4 and 7 (the Worker runtime, the row
store, Sentry from the Worker), 11 (the edge and the purge), phase 2's step 1 (the proxies'
secret) and the first ship's output (the Cloudflare interface the rig reads), and in phase
3 interfaces 16.12 (each exercised after the preparatory ship and before the cutover: the
forward from the legacy account, a route's Worker changed under requests, the proxies'
secrets, the request logs `outside_callers.py` reads) and the production run of the
synthetic test. None is part of the suite or runs on a
schedule.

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
   the send stays after the snapshot (decision 30) and `ROW_STORE_SEND` is removed.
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
22. **Phase 3's units:** R1 (the API Worker at the API addresses), L1 (the lines and their
    readers), O1 (the documentation pages), P3 (the publish step), D3 (deploy, rig and
    documents) and S1 (the synthetic test), all in parallel after step 0, which removes the
    probes and `ROW_STORE_SEND`, puts `BACKEND_URL` in the roll, fixes the line shapes R1
    and L1 share (`RequestFacts`, `requestClass`) and writes the skeletons, so
    no file is owned twice and each unit's suites pass in its worktree. S1's fixture run
    passes at the join.
23. **`/info` and the failure check stay with the server in phase 3, reached through the
    API Worker** as passed-through paths. Their content is the pipeline's process and store:
    `/info` reads the manifest and the trailing status from Google's storage, which no Worker
    holds a credential for, and reports `MANIFEST_CONFLICTS` (the server process's own
    counter) and the server's Python version; the failure check judges the record by rules
    in `src/failures/__init__.py` (`verdict`, `_visible`, sources' lateness, `CURR_YEAR`)
    and sends its alerts (`alert`, a conditional write of `_alerted.json`). A port now would
    make a second definition of those rules for as long as the server runs, and `/info`
    from publish-time copies would show figures as old as the last publish. Passed through,
    one definition answers, the uptime monitor at the primary API address sees the API
    Worker, the server and the record at once, and a server that does not answer is a 500
    and a Sentry issue. Phase 4, which moves the pipeline and its store off Google, moves
    both. A difference from the design, listed at the top.
24. **The pipeline's paths are not answered at the API addresses** after the cutover:
    `/v3/data/*` (the failure check excepted) and `/v3/site/update_curr_year` are the
    server's 404 there. The design sends the pipeline's own calls to the server's own
    address by a setting, and Cloud Scheduler already calls that address; the paths are
    left out of the server's API reference (`include_in_schema=False`) and let anyone start
    a full run through an API address. The 404 narrows that and does not close it: the
    server's own address stays open to unauthenticated requests. `make outside-callers` is
    read before the cutover over the hours since the preparatory ship; a caller found there
    is a reason to hold it.
25. **The publish protocol and the sort values read answer at the test address only**,
    and the `x-row-store-*` headers ride only there, so the API addresses serve exactly the
    server's paths.
26. **The comparison is not continued in the other direction after the cutover.** The
    design does not ask for it, and copying every answer back to the server would load its
    one thread with every request again. `make compare-live` runs once a day for the first
    72 hours instead.
27. **The coordinator goes back without asking** when a verdict of "Observing the
    cutover" fails with at least its minimum sample (100 requests a block): the owner asked
    for the work to go on without questions, and going back restores what clients had,
    fails nothing visibly, and costs one ship. A `too few` verdict acts on nothing.
28. **Headers as the server sends them** at the API addresses: an answer from the cache
    drops `age`, `last-modified` and `accept-ranges`; the CORS headers are the server's
    middleware's (none without an `Origin`); `Range` and conditional headers are ignored as
    the server ignores them; a slash redirect and a `HEAD` answered 405 carry the server's
    `content-type` and `content-length`. Added on purpose: `x-statbotics-release`. Gone:
    `x-cloud-trace-context`, Google's. `cf-cache-status` is kept as Cloudflare sets it
    (`HIT` for an answer from the cache, where the proxied answer read `DYNAMIC`): it is
    Cloudflare's and says nothing of the answer. Seen Thu 2026-12-17 at 07:24 PT: the test
    address answered a cache hit with `age: 12630`, `last-modified`, `accept-ranges: bytes`
    and `access-control-allow-origin: *` to a request with no `Origin`; the primary API
    address answered the same request with none of them.
29. **`BACKEND_URL` is set by every roll** to the server's own address, read from the
    service as the API Worker's `SERVER_ORIGIN` is, from the preparatory ship on, whatever
    the routing switch: the cutover then changes nothing for the pipeline, and going back
    needs no setting.
30. **The send stays after the snapshot, within its 15 s budget, in phase 3** (the owner's
    ruling of Thu 2026-12-17; Differences item 11): a slow or failing row store never
    delays a publish of prepared files. The ledger, `row-store-behind`, `row-store-owed`
    and `row-store-failed` stay as in phase 2, and the send's catch keeps its `kept` entry.
    For a live API the debt's bound is set from the tick's cadence: every tick (every 5
    minutes) pays the live seasons' and the teams table's debts within the budget, and such
    a debt older than three ticks (`send.OWED_LIVE_S`, 900 s) is `row-store-owed`. A
    past season's debt keeps the daily sweep's payment and its 26 h bound
    (`send.OWED_MAX_S`).
31. **The synthetic test is paced against the production server.** Side A is asked one
    request at a time with a pause after each answer of twice its time, and at least
    0.25 s, so the run holds the server at most a third of the time: at the server's
    median service time of 0.13 s that is about 2.6 requests a second, and a real client
    arriving waits behind a synthetic request about one time in three, at most that
    request's time (0.13 s at the median, about 1.5 s for a sort across every season). The
    run asks the server only inside its window, the stated setting `SYNTHETIC_WINDOW`, which
    `make quiet-hours` checks against the server's summary lines over the last 7 days (it
    holds unless another window is quieter by more than the noise of the mean difference,
    or on the latest whole day by more than twice the earlier days' spread; the synthetic
    test document's "Hours"), and stops (writing where)
    when the median of the server's last 20 answers is over three times its part's baseline
    (its first 20 answers' median) or three of its last 20 answers are 5xx; `--resume` goes on
    from there. Bursts, idle and publish parts go to the test address only: 33 bulk pages at
    once held other clients of the server up to 39 s.
32. **The API Worker's lines carry `size`, `address` and `synthetic`**: `size` `ordinary` or
    `bulk`; `address` one of the three addresses (`primary`, `legacy`, `test`); `synthetic`
    true for the synthetic test's user agent, kept apart from the address. The synthetic
    test's lines are left out of the latency blocks only and stay in the limits' lines, so
    a client sending that user agent cannot leave the table the owner reads.
33. **The probes go at step 0** of phase 3 (decision 10's "their code goes in phase 3"),
    after phase 1's timing rule and the cause of the slow first requests are settled
    (line 1 of "Before the cutover ship").
34. **The forward and the route are exercised before clients depend on them.** The legacy
    proxy forwards a test-forwarded request (the copy token in `x-statbotics-forward-test`,
    the target in `x-statbotics-forward-target`, `primary` or `test`) from the preparatory
    ship on, and answers every other request as before; `make legacy-forward-check` reads
    the legacy API address through it, and runs as a first-part step of every ship directly
    after `upload-proxies` and before the roll, the first moment its subject is live, so a
    ship whose forward fails stops before the server or the pages change (at the cutover ship
    the primary route still names the proxy then; `api-worker-check` sees both API
    addresses on the API Worker after `api-routes`). `make route-flip-check` changes the Worker of a rig-only route-test address's
    route twice under requests. Both are listed in interfaces 16.12.
35. **The ship proves each proxy holds its copy token** (`proxy-secrets`, first part, before
    anything is built): the 500 of a legacy proxy without it stays as the visible failure,
    met only if the secret is lost between ships.
36. **A difference that does not repeat is `unstable`** in the synthetic test, asked again
    three times and judged only on evidence (the publish number in force changed between
    the asks, or the server's answers differ among themselves while the API Worker's do
    not); without evidence it is a Worker defect. A server-defect signature covers the
    whole difference of its line, every differing header and the body; anything outside it
    is a Worker defect.
37. **The route table is held to the server**: `backend/tests/data/api_routes.json`, made
    from the server's app, is compared with `ROUTES` (R1), so the synthetic test's generator,
    built from `ROUTES`, cannot miss a parameter the server takes.

Costs this plan adds, beyond the design's: the replay's Cloud Run job hours (one publish
per minute of match play with matches, eight runs over two days); the publish probe's two
reads per batch during phase 1; the per-client queue's two calls per copied request in
phase 2; `make row-store-token` and `make copy-token` as operator steps; the legacy
account's token required by every ship from phase 2. In phase 3: the synthetic test's
production run (about 6,350 request lines asked of both sides, about 2.5 GB sent from each, [the synthetic test](2026-12-17-server-on-cloudflare-synthetic-test.md#size-and-length));
a forwarded request is two Worker requests (the legacy proxy's and the API Worker's), both
inside the plans' included requests at the API's rate; each passed-through path is one
request to the server (the uptime monitor's, at its interval, and the rig's); the operator
steps phase 3 adds: `make sentry-setup` after the preparatory ship, `make
synthetic-catalogue` with its pull request, `make outside-callers`, `make quiet-hours`,
`make legacy-forward-check`, `make route-flip-check`, and `make cutover-report` at 1, 24 and
72 hours; the route-test address's placeholder record and route.

## What the design leaves open or gets wrong (checked against the code)

1. **The noteworthy boards' rules have one definition** (`src/site/records.py`, the root
   CLAUDE.md's "one definition"), which a TypeScript port would break; decision 12 keeps it.
2. **No source for `/info`'s fields in a Worker**: the server's `/info` reads the pipeline's
   index and trailing status from Google's storage, and two of its fields
   (`MANIFEST_CONFLICTS`, `PYTHON_VERSION`) are facts of the server's process that no
   publish can carry. Settled by decision 23: passed through to the server in phase 3,
   moved with the pipeline in phase 4.
3. **The failure check is Python logic** over the failure record (`src/failures/route.py`,
   `verdict` and `alert` in `src/failures/__init__.py`), alerting included; a port would be
   a second definition while the server runs. Settled by decision 23.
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
11. **The legacy API address cannot be routed to the API Worker**: its zone and route are in
    the second Cloudflare account, and a route names only a Worker of its own account. The
    legacy proxy forwards its requests to the primary API address instead (phase 3, "The
    routing after the cutover").
12. **The design names no outside caller of the pipeline's paths** and moves only the
    pipeline's own calls; the API addresses would otherwise keep serving them. Decision 24.
13. **The design's phase 3 does not say where the send runs** once clients read the row
    store; its "a run repeated after a failure" would put it before the snapshot, where a
    slow row store delays the pages. The owner ruled against that (decision 30,
    Differences item 11).

# The mirror's server on Cloudflare: review of phase 1

Review of `git diff origin/cph-staging...HEAD` on the branch `spec/server-on-cloudflare`,
made Thu 2026-12-17 against [the design](../specs/2026-12-16-server-on-cloudflare-design.md),
[the plan](2026-12-17-server-on-cloudflare-plan.md) and
[the interfaces](2026-12-17-server-on-cloudflare-interfaces.md). The replay
(`backend/src/row_store/replay.py`) is out of scope.

Every finding was verified by reading the code named, and where a test is named, by
running it. The throwaway tests were kept outside the repository and are described by
what they did, so each can be written again in a few lines.

**Severity.** High: fix before shipping. Medium: fix before phase 2. Low: the rest.

**Terms.** The publish step is `send.publish_rows`. The check is `send.check_season`, the
comparison of counts and checksums after a complete send. The budget is
`ROW_STORE_SEND_BUDGET_S`. The answer comparison is `api-worker/test/c1/answers.test.ts`.

## Summary

| Severity | Count | Findings |
|---|---|---|
| High | 3 | 1, 2, 3 |
| Medium | 6 | 4 to 9 |
| Low | 7 | 10 to 16 |

**Guarantee 1 (production's behaviour unchanged).** It holds for the first ship, where
`ROW_STORE_SEND=0`: the publish step returns at its first line
(`backend/src/row_store/send.py:204`) and nothing else on the server's request or
pipeline path changed. It does not yet hold for the ship that sets `ROW_STORE_SEND=1`:
a row store that is slow or failing at the check, or that answers wrongly, stops the run
with an exception (findings 1 and 2), and a recorded row store failure makes the daily
sweep reprocess the season again (finding 3). In none of these does a client or a page
lose anything: the prepared files and the snapshot are written before the publish step.
What is lost is the run's remaining steps, and in two paths the run is repeated.

The three suites pass on the branch: `test-backend` 50 s, `test-deploy` 21 s,
`test-api-worker` 18 s (8 CPUs, 12 GiB).

## High

### 1. A row store that fails or is slow at the check stops the run

- **Where:** `backend/src/row_store/send.py:230-237` (the check is called outside the
  `try` of lines 211-229); `backend/src/row_store/client.py:94-101, 143`.
- **Evidence.** The catch of `RowStoreRefused` covers `send_season` only. After a complete
  send, `check_season` calls `client.check`, which raises `RowStoreRefused` when the call
  is answered 5xx three times, is answered 4xx, or finds the budget spent. Nothing
  catches it. Two throwaway tests through `process_year` with the suite's own fixtures
  (`tests/test_row_store_publish.py`'s `pipeline`, `transport`, `season`):
  - every `GET /check` answered 500: `RowStoreRefused: GET /check: answered 500 after 3
    tries` left `process_year`; the run ended `RUN job-reprocess stopped … RowStoreRefused`.
  - a healthy row store taking 2 s a call (opening, five batches and the commit use 14 s
    of the 15 s budget, the send is complete): the second check call raised
    `RowStoreRefused: GET /check: the send's budget is spent`.
  So slowness alone, with every call answered 200, stops the run. The check runs inside
  the budget the send has already used, and the send keeps time for the commit only
  (`nearly_spent`), not for the check's calls (five or six, one per table).
- **What it costs.** The exception leaves `process_year`, so `tba_cache.persist()` and
  `run_invariants` (`backend/src/data/main.py:275-280`) do not run and the run is
  `run-failed`. In two paths the run is repeated: the trailing bootstrap
  (`main.py:846-848`: `stamp_trailing_bootstrap` is skipped, so the gate starts the full
  trailing cycle again) and window close (`main.py:928-955`: the exception comes before
  the index write that retires the season, so every tick runs the close's full cycle
  again). This is what the plan's decision 6 and global constraint 2 say cannot happen.
- **No test covers it.** The suite's "a row store that does not answer" hangs from the
  first call; no test fails or slows the check.
- **Smallest fix.** Bring the check inside the decision-6 catch (record
  `row-store-failed` with the table's subject, do not raise), and give the check its own
  time allowance instead of what the send left: either a separate budget started before
  the check, or `nearly_spent` reserving the check's calls. Add the two tests above.

### 2. A row store that answers 200 with another shape stops the run

- **Where:** `backend/src/row_store/client.py:148, 152, 159, 163`.
- **Evidence.** `begin`, `rows`, `check` and `keys` index the answer (`answer["publish"]`,
  `answer[key]`, `answer["count"]`) and call `int()` on it. An answer that is a JSON
  object without the key raises `KeyError`; a value that is not a number raises
  `ValueError` or `TypeError`. None is `RowStoreRefused`. Throwaway test: the opening
  answered `200 {"ok":true}`; `KeyError: 'publish'` left `process_year` and the run ended
  `stopped … KeyError`. The client already turns "200, not JSON" and "200, not a JSON
  object" into `RowStoreRefused` (lines 136-141); the shape of the object is the one
  case left.
- **What it costs.** As finding 1: the run stops after its snapshot, and the trailing
  bootstrap and window close are repeated. A wrong address in `ROW_STORE_URL`, or a
  Worker of another version, is enough.
- **Smallest fix.** Read each answer through one function that raises `RowStoreRefused`
  naming the call and the missing or mistyped field. Add a test per call.

### 3. A recorded row store failure makes the daily sweep reprocess the season again

- **Where:** `backend/src/data/sweep.py:195-211`.
- **Evidence.** After `reprocess_year`, the sweep counts the season as failed when the run
  gained any failure whose kind is not `health-check-failed`; it then records no etag, and
  by its own comment "the next visit retries". The publish step records
  `row-store-failed` or `row-store-differs` inside that run (`reprocess_year` joins the
  sweep's run), so a season that reprocessed and published in full is reprocessed again at
  its next visit, with its chained current-season re-render, for as long as the row store
  fails. The comment exempts `health-check-failed` for exactly this reason ("recorded
  after the publish … reprocessing it again at every visit would change nothing"); the
  two new kinds are in the same position and are not exempt.
- **Smallest fix.** Exempt `row-store-failed` and `row-store-differs` beside
  `health-check-failed` (one named tuple), with a test: "a sweep whose reprocess records
  `row-store-failed` records its etags".

## Medium

### 4. A failed read or write of the last-sent record stops the run after its snapshot

- **Where:** `backend/src/row_store/record.py:26-47`; called from `send.py:215` (reads,
  before the budget starts) and `send.py:224, 230` (a read and a write per table).
- **Evidence.** Throwaway test with `state_objects.upload` raising: the run ended
  `stopped … could not write state/row_store/main/2019/year.json`, `persist` and
  `invariants` not run. Stopping on a failed store call is the repository's rule (F1), and
  the failure is recorded (`write-failed`). What is new is where it stops: after the
  snapshot, with the same consequences as finding 1 for the trailing bootstrap and window
  close. Before this change no store call stood between the snapshot and the end of
  `process_year` (`tba_cache.persist` never raises).
- **Smallest fix.** Decide and write down which rule holds here. If decision 6 is meant to
  cover the whole step, a record failure is recorded (`read-failed`/`write-failed` already
  is) and the step ends without raising; the next publish then sends from the older
  record, which the idempotent upserts allow. Add the test either way.

### 5. The budget bounds the calls to the row store, not the publish step

- **Where:** `backend/src/row_store/send.py:206-210, 224, 230`; the plan's global
  constraint 2 ("holds the server's process for at most `ROW_STORE_SEND_BUDGET_S` (15 s)
  a publish").
- **Evidence.** Three parts of the step run outside the budget, in the serving process,
  under the pipeline lock:
  1. Building every row of the season (`_tables`), on every publish, whatever changed.
     Measured on the API fixture's 2026 cut (1,209 rows: 476 matches, 219 team events,
     200 team years, 8 events, 1 year, 305 teams): 0.29 s of CPU, 0.24 ms a row, and under
     `tracemalloc` 14 MB held (3 MB of it the bodies), about 12 KB a row. The work is pure
     Python (model rebuild, `json.dumps`, SHA-256) and holds the interpreter lock in the
     pipeline's thread while the event loop answers API requests.
  2. Six reads of the last-sent record before the send, then a read and a write per table
     after it (each read two store calls), with the store client's own time-outs.
  3. The check, which is inside the budget but may find it spent (finding 1).
- **Not known.** The cost for a whole season was not measured: the suite has no fixture of
  one. Scaled linearly from the cut, a season of 40,000 rows would be about 10 s of CPU
  and several hundred MB held for the length of the step, on each publishing cycle; that
  figure is an estimate, not a measurement. The gauge `row_store_send_s` covers the whole
  step, so the first real publishes will show it; memory shows in `rss_peak_mb`.
- **Smallest fix.** Measure one whole season before `ROW_STORE_SEND=1` (the fill job
  builds the same rows: print its CPU seconds and peak memory per season), and state the
  bound the step actually has. If the build is seconds of CPU, build only the tables a
  cycle changed, or compare hashes without building bodies for unchanged objects.

### 6. Nothing bounds reads at the test address

- **Where:** `api-worker/src/index.ts:27-34`, `api-worker/src/cache.ts:53-55`,
  `api-worker/src/queries.ts:114-138`, `api-worker/wrangler.toml:11-13`.
- **Evidence.** Publishing needs the token (checked first, constant time, a Worker with
  no token answers 401: `publish.ts:44-51, 182`), so nobody can write. Reading needs
  nothing: the address is public and is named in this repository. Every request whose
  full URL is not cached is a read of the one `main` Durable Object. The cache key holds
  the query as sent, and a parameter the route does not take is ignored by the route but
  is part of the key (`cacheKey`), so `?x=1`, `?x=2`, … are each a miss. A list with a
  `metric` and no filter sorts its whole table (no index holds a metric). The limits are
  phase 2's and log only. So in phase 1 anyone can keep the row store busy and billed
  for as long as they like.
- **What it costs.** The object answers one call at a time, so reads from outside delay
  the pipeline's batches and the check, which with finding 1 unfixed stops runs. They
  also enter the publish probe's and idle probe's figures, on which the plan's step 9
  decides between paced batches and two row stores.
- **Smallest fix.** Until phase 3, require a token for the public routes at the test
  address (the row store's, or a second read-only one that `compare-live` and the phase 2
  copy send), or put a rate limiting rule on the hostname. Leave out of the cache key the
  parameters the route does not take.

### 7. The row store has no path for a table gaining a column

- **Where:** `api-worker/src/schema.ts:40-58` (`CREATE TABLE IF NOT EXISTS` only),
  `api-worker/src/row_store.ts:86-101, 191-198`.
- **Evidence.** The tables are made once from `schema.json`. When a model gains a column
  (the last such change was `Year.derived_percentiles`; `year` is spared by its `cols`
  column, the other five tables are not), `schema.json` is regenerated (a test requires
  it), the Worker ships expecting the column, and the existing table does not have it:
  `INSERT … ("new_column")` fails in SQLite, the method throws, the call is a 500, and
  every publish records `row-store-failed` until someone alters the table by hand. No
  code alters a table, the schema's `"schema": 1` is read by nothing, and neither the plan
  nor the interfaces say what a column change does. Between the Worker's deploy and the
  roll of the same ship, the older server also sends rows without the column and is
  answered `400 missing column`.
- **Smallest fix.** In the object's constructor, compare each table's columns
  (`PRAGMA table_info`) with the schema and `ALTER TABLE … ADD COLUMN` what is absent;
  state in the interfaces that a new column is filled by the next fill. Test: "a row
  store made with an older schema takes a batch of the newer one".

### 8. The answer comparison holds no Upcoming answer with a match in it

- **Where:** `backend/tests/data/api_fixture/answers.jsonl.gz.base64`;
  `api-worker/test/c1/answers.test.ts:89-92`; the interfaces' "Settled at the phase 1
  join", "The page exceptions".
- **Evidence.** Of the 2,451 recorded answers, 40 are for `/v3/site/upcoming_matches`: 12
  are 422 and all 28 with status 200 have the body `[]` (counted from the file). The
  comparison also does not hold the Worker to the recorded clock: the answers were made
  at Sat 2026-03-07 18:00 UTC and the row store reads `Date.now()`
  (`row_store.ts:277`), which nothing in the test sets. It passes only because both
  sides are empty. The Upcoming rules are tested, against the server's answers, in
  `test/w2/upcoming.test.ts`, which calls `answerUpcoming` directly; the path through
  `fetch`, the parameter parsing, the defaults (`minutes`, `limit`, `metric`) and the
  cache is compared for the empty list only. The live comparison of step 7 will meet the
  same emptiness in December.
- **Smallest fix.** Give the fixture a season with upcoming matches at the recorded clock
  and let the test set the row store's clock (the `nowMs` it passes is already a
  parameter of `answerRead`), or send W2's vectors through `fetch`.

### 9. The Upcoming answer depends on the time and is cached for up to a day

- **Where:** `api-worker/src/cache.ts:53-83`, `api-worker/src/site/index.ts:86-93`.
- **Evidence.** `answerUpcoming` chooses matches from now minus five minutes over a span
  from now. Its answer is cached like every other under the publish number with
  `max-age=86400`. While no publish is committed (a quiet night, the off-season's hourly
  probes that find nothing), the same answer is served for up to 24 hours, listing
  matches whose time has passed and leaving out those that entered the span. The server
  holds its answer for two minutes. Nothing a client sees in phases 1 and 2; a difference
  the phase 2 copy comparison will report and a defect in phase 3.
- **Smallest fix.** Keep time-dependent answers out of the cache, or put a time bucket
  (two minutes, as the server) in their key.

## Low

### 10. A recorded row store failure changes two things the plan says it does not

- **Where:** `backend/src/data/router.py:49-53, 72-74, 173-176`.
- **Evidence.** `row-store-failed` makes the run failed (`run.failed`). The cycle's route
  then answers 500, and the gate's probe is left due (`_probe_due_again`), so the next
  five-minute tick probes TBA where it would have waited for the hourly probe. The probe
  finds the snapshot current and starts no cycle, so no run is repeated; the extra probe
  and the 500 are the change.
- **Smallest fix.** State it in the plan's decision 6, or leave the probe as it was when
  the run's only failures are the row store's.

### 11. A path integer past 2^53 is answered with other digits than the server's

- **Where:** `api-worker/src/params.ts:138`, `api-worker/src/queries.ts:148-155`.
- **Evidence.** `readInt` keeps the value as a `BigInt` and returns `Number(n)`. The
  one-row routes' path integers have no bound, and their 404 body holds the number. The
  server's app, asked through the suite's fixture, answers
  `/v3/team/9007199254740993` with `Team 9007199254740993 not found` and
  `/v3/team/1000000000000000000000` with those digits; the Worker's text is
  `9007199254740992` and `1e+21`. The edge-case set holds no such request.
- **Smallest fix.** Carry the integer's decimal text into the key and the 404 body; add
  the two requests to `make_edge_requests.py`.

### 12. `api-worker-check` reads one API address's route, and says every

- **Where:** `docs/superpowers/rig/deploy/Makefile:238-239`,
  `docs/superpowers/rig/deploy/api_worker_check.py:15-20`.
- **Evidence.** The ship passes `--api-host $(API_DOMAIN)` only. The legacy API address
  is in the other Cloudflare account, whose scripts list this check does not read. The
  check's text, `ship.env` and the root CLAUDE.md say "every API address".
- **Smallest fix.** Say "the primary API address" in the three places, or read the legacy
  account's route too when phase 2 gives the ship its credentials.

### 13. The ship does not check that the token exists before it changes anything

- **Where:** `docs/superpowers/rig/deploy/Makefile:295-302`.
- **Evidence.** `settings-check` reads the names of `--list service`, which leave out the
  roll's secrets. When the secret `row-store-token` is absent or not granted,
  `deploy-api-worker` has already replaced the API Worker when `roll` fails. The order
  `make row-store-token`, then `make ship` is in DEPLOY.md §9 and the plan, not in a
  check. The server keeps its previous revision, so nothing a client sees.
- **Smallest fix.** A read-only step in the ship's first part: the secret has a version
  the compute account may read.

### 14. A rotation changes the Worker's token at once and the server's at the next roll

- **Where:** `docs/superpowers/rig/deploy/row_store_token.py:112-126`.
- **Evidence.** With `--rotate` the new version is copied into the Worker in the same
  run; the service reads `:latest` only at its roll. Every publish between the two is
  answered 401, which is not tried again, and records `row-store-failed` (and, by finding
  3, marks a swept season for another reprocess). The command prints that a ship must
  follow; nothing holds the Worker's copy back until the roll.
- **Smallest fix.** On a rotation, leave the Worker's secret to the ship (a step after
  `roll`), or have the Worker accept the previous version until the next ship.

### 15. The answer comparison does not say how many answers are equal and how many equal under ties

- **Where:** `api-worker/test/c1/answers.test.ts:102-107`, `api-worker/src/compare/index.ts:101-127`.
- **Evidence.** The test counts only differences. "Equal" compares status, content type
  and whole bodies, and the fixture covers every route family and the 400, 404 and 422
  answers (counted: 1,970, 166, 207 and 108 by status; every list family has over 100
  non-empty answers). "Equal under ties" is weaker in one case worth knowing: in a run of
  equal metric values that reaches the page's end, or starts a page with an offset, a row
  only one side holds passes without comparison. When a metric has one value over the
  whole page, the page is one such run, and a wrong filter under that metric would pass.
  Filters are compared exactly in the requests without a metric.
- **Smallest fix.** Print the two counts in the test's message and record them with the
  claim; in a cut run, check that each side's unmatched rows satisfy the request's
  filters, or cap the share of answers that may be judged by ties.

### 16. Derived fixtures of 13 MB, and two noisy lines in passing runs

- **Where:** `backend/tests/data/api_fixture/*.base64` (3.3 MB each),
  `backend/tests/data/row_store_board_vectors.json` (6.5 MB).
- **Evidence.** All three are the output of scripts over the checked-in Parquet (a test
  holds two of them to their scripts). They are justified: the Worker's suite cannot run
  the server's Python to make them, and the suites stay fast with them (above). Their
  cost is the repository's history: each remake, which any change to a model or to an
  answer's serialisation forces, adds about 13 MB that does not diff. A passing
  `test-api-worker` prints an uncaught-exception stack ("the row store holds no
  curr_year"), and a passing `test-backend` ends with a Sentry setup hint.
- **Smallest fix.** None needed before shipping. Remake the fixtures only when a test
  requires it; silence the two lines.

## Checked and found sound

- **The switch.** With `ROW_STORE_SEND=0` the publish step builds nothing, reads nothing
  and sends nothing; a value other than 0 or 1 is refused at the container's start.
- **Where the pipeline runs.** Every pipeline route is a plain `def` (threadpool), so the
  publish step never runs on the event loop.
- **The first fill** is a Cloud Run job of its own (2 CPU, 8 GiB), with the scheduled
  jobs paused, not the serving process.
- **Secrets.** The token is compared in constant time in the Worker and the fake; a
  Worker with the token unset or empty answers 401 before reading the store's name; no
  refusal body, exception text or log line holds a request header; `RowStoreRefused`
  names method, path and status only; the rig reads the token from the secret store into
  its process and passes it through standard input, and removes it from any error text it
  prints.
- **The protocol.** A batch is validated whole before its one transaction; upserts set
  the row whole and a batch sent twice leaves the same rows; a publish opened over
  another makes the older one's batches 409, recorded; the publish number advances only
  at a commit; a send stopped by the budget commits and is a note.
- **SQL.** Every value is bound; a `metric` is checked against the schema before it is
  written into SQL; board names are constants.
- **Tests.** None reaches outside the machine (the Worker suite refuses outbound `fetch`);
  the clocks and waits are the tests' own.

## Not verified

- Whether the deploy token may create a Worker custom domain, a Durable Object migration
  and a cron trigger: the first ship shows it. DEPLOY.md lists where the token is used,
  not the permissions these three need.
- Anything at Cloudflare, Google or Sentry: no outside service was called.
- The cost of the publish step for a whole season (finding 5).

## Disposition

Thu 2026-12-17, on the build branch, each fix test-first.

| # | Severity | Disposition |
|---|---|---|
| 1 | High | Fixed. The step has one outer edge (`send.publish_rows`) that takes every `PublishStepFailed`, the check's refusals included, as one `row-store-failed` and raises nothing; the send keeps time for the commit and the check's calls (one a table), and a complete send that left no time for the check records `row-store-behind`. Tests: "a check the row store fails records row-store-failed and the run goes on"; "a slow row store whose every call is answered never stops the run and the step keeps its budget" (0.5 to 3 s a call). |
| 2 | High | Fixed. Every answer is read through `client._int`/`_str` (and a checked `keys` list): another shape is a `RowStoreRefused` naming the call and field. Tests: one per call in `test_row_store_client.py`; "a row store answering another shape records row-store-failed and the run goes on". |
| 3 | High | Fixed. `sweep.AFTER_THE_PUBLISH` exempts `row-store-failed` and `row-store-differs` beside `health-check-failed`. Test: "a sweep whose reprocess records a row store failure records its etags" (both kinds). |
| 4 | Medium | Fixed, as decision 6 covering the whole step: a last-sent record that cannot be read or written raises `record.RecordUnavailable` (no longer the pipeline's `read-failed`/`write-failed`), one `row-store-failed` at the outer edge. The record is read once a publish and written from that copy. Tests for an unreadable and an unwritable record. |
| 5 | Medium | Measured and stated. The budget now counts from the built rows and holds the record's reads, the calls and the check (test: "the budget counts from the built rows and holds the record's reads"). Building is outside it: the 2026 season read from production, 48,821 rows, 28 to 30 s of CPU, about 630 MB of objects at peak and 1.1 GB more resident memory. Written into the plan ("Differences from the approved design", item 4) as the owner's decision before `ROW_STORE_SEND=1`. |
| 6 | Medium | Fixed in part, as ruled. The cache key holds the query as the route reads it (the last value of each parameter the route takes, `params.canonicalQuery`); test: "a parameter the route does not take is not part of the key". The open reads are stated in the plan as phase 1's known exposure ("Differences", item 5); the per-client limits come in phase 2. |
| 7 | Medium | Fixed. `schema.json` carries a column version; each publish's opening carries it and a row store with another answers 409; the row store adds a stored column its tables lack, at its start and at each opening, and answers 409 to every opening while a table holds a column it cannot reconcile. Tests: the version test in `test_row_store_schema.py`, a new contract vector (both sides), "a row store made with an older schema takes a batch of the newer one", "a table the schema cannot reach by adding columns makes every publish a 409 naming it". |
| 8 | Medium | Fixed. The row store's clock is `storeClock`, which the suite sets: the answer comparison runs at the recording's clock, and W2's 18 recorded Upcoming requests, most listing matches, go through the Worker's `fetch` at their recording's clock ("each vector's request through the Worker's fetch …"). |
| 9 | Medium | Fixed. An Upcoming answer's key holds its minute and its `max-age` is 60. Test: "an Upcoming answer, which depends on the time, is kept no longer than one minute". |
| 10 | Low | Stated in the plan's decision 6 (the 500 and the earlier probe). |
| 11 | Low | Not done: carrying a path integer's decimal text past 2^53 touches the parameter reading and every one-row route; left for phase 2's copy comparison to weigh. |
| 12 | Low | Fixed: "the primary API address" in `api_worker_check.py`, the Makefile, `ship.env` and the root CLAUDE.md. |
| 13 | Low | Not done: the ship still learns of a missing `row-store-token` at `roll`, after the Worker is deployed; the order `make row-store-token`, then `make ship` stays in DEPLOY.md §9 and the plan's step 3. |
| 14 | Low | Not done: a rotation still sets the Worker's secret before the roll; follow `ROTATE=1` with `make ship` at once, as the command prints. |
| 15 | Low | Fixed in part: the comparison counts equal and equal-under-ties answers, prints both, and fails when ties judge a tenth of the answers or more. |
| 16 | Low | Not done: the fixtures are remade only when a test requires it; the two noisy lines remain. |

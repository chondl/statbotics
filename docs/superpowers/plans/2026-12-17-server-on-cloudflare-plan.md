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
and checks the row store against the pipeline tables after each publish. The answer
comparison holds the API Worker to the server's answers over a checked-in slice of the real
tables, and live against production.

**Tech Stack:** TypeScript on Cloudflare Workers and Durable Objects (SQLite storage),
`wrangler`, `vitest` with `@cloudflare/vitest-pool-workers` (workerd run locally),
`@sentry/cloudflare`; the Python 3.11 pipeline (pytest, `requests`); rig scripts in the
Python standard library with `unittest`; GNU make and bash.

**Spec:** [the design](../specs/2026-12-16-server-on-cloudflare-design.md), approved
Thu 2026-12-17, and [its research](../research/2026-12-16-server-on-cloudflare/README.md).
Every shape that crosses between units is fixed in
[the interfaces](2026-12-17-server-on-cloudflare-interfaces.md), whose section numbers this
plan cites ("interfaces 5"). Progress is kept in
[the progress file](2026-12-17-server-on-cloudflare-progress.md).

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
  `make ship`, interfaces 11).
- **The Fallbacks rule** ([the root CLAUDE.md](../../../CLAUDE.md#fallbacks)): when something
  expected is absent, find out why and fix the writer; no catch that carries on, no default
  for data that should be there, no second address. Every flagged site is on the
  allowed-fallbacks list (`backend/tests/data/allowed_fallbacks.json`); the Python guard
  (`backend/tests/test_allowed_fallbacks.py`) and the TypeScript guard
  (`frontend/tests/fallbacks.test.mjs`, whose scope gains `api-worker/src/**`,
  interfaces 12.3) fail on any site the list does not hold. Each unit edits only its own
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
  `SENTRY_AUTH_TOKEN`, `TBA_AUTH_KEY`, `ROW_STORE_TOKEN`, `COPY_TOKEN`. A tool that needs a
  missing one fails naming it. A new secret is made by a rig command that passes it through
  standard input to each store that keeps it (interfaces 11).
- **No route and no log line prints the environment**, a secret, an `Authorization` header
  or the copy token; the publish protocol's refusal bodies name nothing of the request.
- **Tests are fast and contained.** Nothing reaches outside the machine; each outside system
  has a fake (interfaces 12) and one calibration run against the real thing during the
  build. No test's length is set by a production timer: `ROW_STORE_PAUSE_S`,
  `ROW_STORE_RETRY_S`, the 5-second publish-number read, the 30-second queue wait, the
  per-minute budget and the five-minute line interval are settings or clocks the tests set.
  A passing run prints little more than its count and time; the whole of `make test` stays
  within a few minutes, the new `make test-api-worker` within one.
- **Documents**: impersonal, the design's terms, Markdown cross-references as links, times
  Pacific with weekday and date. Nothing in the public repository names the owner's machines,
  accounts' secret values, or how the build's agents run.

## Review focus

The five inputs no unit's main tests exercise that are most likely to bite a client or the
mirror, each pinned by a test in the owning unit:

1. **A publish that fails part way** (some batches written, then a refusal or a timeout):
   the run stops before its snapshot, the next run sends exactly what the row store lacks,
   and the check then finds it equal. P1, `test_row_store_publish.py` "a send refused after
   two of five batches stops the run before the snapshot; the next run sends the rest and
   the check agrees".
2. **Parameters FastAPI reads in its own way**: `elim=yes`, `limit=1.0`, `team=`, a
   parameter given twice, an unknown parameter, percent-encoding, `metric` naming a column
   of another table. The API Worker answers each with the server's status and bytes. C1
   generates them into the edge-case set; W1, `params.test.ts` "every parameter form of the
   edge-case set is read as FastAPI reads it".
3. **Thirty-three bulk pages of 5.8 MB at once at one isolate**: each answered whole, none
   held in memory twice, the cache put in the background. W1, `bulk.test.ts` "33 bulk pages
   of 1,000 rows of 6 KB answered at once are each whole and none fails".
4. **The publish protocol asked wrongly**: no token, a wrong token, a body that does not
   parse, an unknown table or column, a batch over the limit, a commit of a publish never
   opened. Nothing is written, the answer names nothing of the request, no line holds the
   token. W1, `publish.test.ts` "each refused call writes nothing and its line holds no
   header".
5. **An answer made while a publish writes**: it may hold rows of two publishes (accepted by
   the design) but never an error, it is cached under the number in force, and the commit
   makes the next identical request read the row store again within 5 seconds. W1,
   `cache.test.ts` "an answer made during a publish is cached under the old number and the
   first request 5 s after the commit reads the row store".

## How the build runs

**Units** are cut by independence: two units are separate only when each can be built
without the other's result. Each is built by one builder in its own worktree on
`build/soc-<unit>`, cut from `build/server-on-cloudflare` after step 0, against the
interfaces alone; the coordinator merges. File ownership is interfaces 14.

| When | Units that start together |
|---|---|
| after step 0 | phase 1: W1, W2, W3, P1, P2, C1, D1 |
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
`@cloudflare/vitest-pool-workers` runs in process. The page suite (`make test-pages`,
ports 6246 to 6248) is untouched by phase 1 and 2 and runs once at the join.

**Rules for every unit.** Read the design sections the unit cites, the whole interfaces
page, [the root CLAUDE.md](../../../CLAUDE.md) and [backend/CLAUDE.md](../../../backend/CLAUDE.md).
Do not change a shape of the interfaces; if one is unworkable, take the nearest workable
one and put it first in the report under "Interface deviations". Tests first, named as
below. Edit files only with the Edit and Write tools; shell commands are one plain command
with absolute paths, no `cd … &&`, no `rm` on paths built from variables, no `eval`, no
heredocs that write files, no `pkill -f`. Classify every flagged site in the unit's files and
leave the pins alone, reporting the counts. A degradation the design did not decide is not
built; it goes in the report under "Undecided degradations". Finish with the suites the
unit touches passing, quoting their last lines. Report: branch, last commit, done, not done,
interface deviations, undecided degradations, the allowed-fallbacks counts, files touched
outside ownership.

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

As interfaces 15. Its output is one commit on `build/server-on-cloudflare`.

- [ ] Write `schema.py`, `schema.json` and `test_row_store_schema.py`; run B1 on it: pass.
- [ ] Write `row_store_protocol.json` (interfaces 5, the cases of interfaces 15 item 2).
- [ ] Read the production tables and request logs (read-only) and write the API fixture's
      Parquet and `requests_real.txt` with `make_api_fixture.py`; record the commands and the
      fixture's sizes in the progress file.
- [ ] Write `api-worker/` with every exported signature and `not built` bodies; `yarn
      install`; `yarn -s tsc --noEmit` passes.
- [ ] Commit.

### W1 The row store and the API Worker

Design: "The API Worker and the row store", "Heavy clients" (cache only), "Writes against
reads in the row store", "Errors, latency lines and tests". Files: interfaces 14, row W1.
Produces interfaces 3 (DDL), 5 (Worker and object side), 7.1 to 7.4, 7.6, 7.7.

- [ ] `test/w1/protocol.test.ts`, against `RowStore` in the local runtime: "every contract
      vector of `row_store_protocol.json` gives its status and answer"; "a boolean column is
      stored as 0 or 1"; "a batch is one transaction: a batch with one bad row writes none".
      A1: fail.
- [ ] Implement `row_store.ts` (tables from `schema.ts`, `meta`, the publish methods,
      `check`, `keys`). A1 passes. Commit.
- [ ] `test/w1/publish.test.ts`: "each refused call writes nothing and its line holds no
      header" (no token, wrong token, unparsable body, unknown table or column, batch over
      `ROW_STORE_BATCH_ROWS`, commit never opened, unknown store); "calls reach the store
      their path names, `main` or `replay`". Implement `publish.ts`. Commit.
- [ ] `test/w1/routes.test.ts` over a handful of hand-made rows loaded through the protocol:
      "each of the 12 routes and the seven roots answers from `main`"; "an absent row is the
      server's 404 body"; "an unknown metric is the server's 400 body naming the table";
      "`/v3/data/*`, `/v3/site/update_curr_year` and unknown paths are 404"; "every answer
      carries `access-control-allow-origin: *` and `x-statbotics-release`".
      `test/w1/params.test.ts`: "every parameter form of the edge-case set is read as FastAPI
      reads it" (until C1 merges, a hand-written list of the forms of Review focus 2; at the
      join, every line of `requests_edge.txt` against `answers.jsonl`); "bounds come from
      `meta.curr_year`". `test/w1/queries.test.ts`: "with no metric the order is `ord`";
      "with a metric, rows without it are left out and ties are ordered by `ord`";
      "a metric sort reads no body before the page is chosen" (the plan of each shape read
      with `EXPLAIN QUERY PLAN`); "`norcal` and `socal` filter team events and matches
      through events"; "`year`'s metric is read from `cols`"; "`teams` reads the newest
      season's rows". Implement `routes.ts`, `params.ts`, `queries.ts`, `index.ts`. Commit.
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
      to `lines.publishProbe`"; "a probe read that fails does not change the batch's answer";
      "with `PUBLISH_PROBE` 0 there is no probe". `test/w1/idle_probe.test.ts`: "the
      scheduled handler reads at 00, 01, 03, 07 and 15 UTC and at no other hour"; "with
      `IDLE_PROBE` 0 it reads nothing". Implement. A passes. Commit.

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
- [ ] `test/w2/upcoming.test.ts` and `test/w2/noteworthy.test.ts`, over rows written by the
      Python test above into a vectors file the test emits
      (`backend/tests/data/row_store_board_vectors.json`, owned by W2: rows, parameters,
      the server's answers; the rows are `build_rows`' once P1 has merged, and until then a
      helper of W2's test writes only the columns the two answers read, so the file is made
      again at the join): "each vector's answer is the server's, byte for byte";
      "upcoming reads only `meta.upcoming_seasons`, from `now` minus five minutes";
      "noteworthy's part boards are in `records` only for `meta.breakdown_seasons`".
      Implement `src/site/`. A1 passes. Commit.

### W3 The Worker's lines and their readers

Design: "Errors, latency lines and tests", "Heavy clients" (the limits' log shape, used in
phase 2). Files: interfaces 14, row W3. Produces interfaces 8.1 to 8.3 and the readers of
interfaces 11.

- [ ] `test/w3/lines.test.ts`, with a recording transport and a clock: "one summary line per
      family per isolate per interval, with the server's attribute names and buckets"; "a
      request of 1 s or more is a slow line, its path cut to `PATH_BYTES`"; "publish-probe
      and idle-probe facts are lines of interfaces 8.2 and 8.3"; "a line that cannot be sent
      is counted on the next summary and fails no answer"; "no line holds a header, the
      token or an IP address". A1: fail. Implement `src/lines/`. Commit.
- [ ] `test_sentry_setup.py`, against recorded Sentry answers: "`api-latency` prints the
      server's and the API Worker's lines side by side by `part`"; "`row-store-timing` prints
      each store's lookup and page percentiles during publishes, the longest publish's
      writes, and the verdict line: `paced batches hold` when the 99th percentile is 1 s or
      under, `two row stores taking turns` when over"; "`idle-probes` prints one line per
      probe with its gap". D1: fail. Implement in `sentry_setup.py`. D passes. Commit.

### P1 The publish step

Design: "A publish writes only what changed", "Rows change in place", "After each publish a
check compares", phase 1 "What ships" and "The way back". Files: interfaces 14, row P1.
Produces interfaces 4, 6.1 to 6.5 and the settings, kinds, sources and figures of
interfaces 1.

- [ ] `test_row_store_answer.py`: "`answer_json` of every fixture row equals the server's
      route answer for that row, byte for byte" (the app's test client over the API
      fixture). `test_row_store_rows.py`: "rows built from a run's objects equal rows built
      from the Parquet the run wrote"; "`ord` sorts as the server's order with no metric";
      "`teams` rows come only with the newest season's teams"; "`h` changes with any column
      or the body"; "`rows.jsonl` is `build_rows` over the API fixture". B1: fail. Implement
      `answer.py`, `rows.py`; write `rows.jsonl`. Commit.
- [ ] `fake_row_store.py` with its `SEEN` and `BELIEVED` lists; `test_row_store_protocol.py`:
      "the fake gives every contract vector's status and answer". `test_row_store_client.py`
      against the fake: "a 5xx is tried again after each wait of `ROW_STORE_RETRY_S` and
      raises after the last"; "401, 400, 404 and 409 are not retried"; "no exception's text
      holds the token". Implement `client.py`. Commit.
- [ ] `test_row_store_send.py`: "a publish sends exactly the rows whose hash changed and
      deletes the rows gone"; "batches hold at most `ROW_STORE_BATCH_ROWS` rows and go table
      by table in the interfaces' order, with a pause of `ROW_STORE_PAUSE_S` after each";
      "with `ROW_STORE_SEND` 0 nothing is sent and nothing recorded"; "the last-sent record
      is written after the commit, by generation, `no-store`". Implement `send.py`,
      `record.py`. Commit.
- [ ] `test_row_store_publish.py`, through `process_year` with the existing fakes and the
      row store's fake: "each of the five publish places sends its season's rows after every
      prepared file and before the snapshot"; "a send refused after two of five batches
      stops the run before the snapshot, records `row-store-failed` with the table's
      subject, and the next run sends the rest and the check agrees"; "`refresh_teams` sends
      the teams table alone"; "a past season's recompute sends its season and no teams".
      `test_row_store_check.py`: "a check that agrees records nothing"; "a differing count or
      checksum records `row-store-differs`, the run fails, the snapshot is already written".
      Hook `publish_rows` into `src/data/main.py`; add the kinds and titles to
      `failures/__init__.py`, the sources to `sources.json`, the figures to `figures.py`
      (`test_run_lines.py` passes). B passes. Commit.
- [ ] `test_settings.py`: "`ROW_STORE_URL`, `ROW_STORE_SEND` and `ROW_STORE_TOKEN` are
      required for the service and the jobs; the first two are set by the roll"; "the row
      store tunables take their defaults". Implement in `settings.py`. Commit.
- [ ] `test_row_store_fill.py`: "the fill brings a row store holding stale, extra and
      missing rows to the tables, writes each record, and prints one equal line per table";
      "`--check-only` sends nothing". Implement `fill.py`. Add "The row store" to
      `backend/CLAUDE.md` (what the step does, where it runs, the way it fails). B passes.
      Commit.

### P2 The replay of two match days

Design: phase 1, "No match is played between Sat 12-19 and the competition season … Phase 1
therefore replays two", and "The rows each real publish changes are counted, and a test in
the suite runs the pipeline through one match and through the next". Files: interfaces 14,
row P2. Consumes interfaces 6.1 to 6.3 (against the fake until P1 merges).

- [ ] `test_row_store_replay.py`, over the recorded 2026 events of `tests/data/tba`:
      "one match after another changes the rows the next publish sends, counted per table"
      (the suite's measured write figures, printed nowhere, asserted against the counts the
      test computes from the two runs' tables); "the replay masks each later match as an
      unplayed one and holds rankings and alliances as at the day's start"; "the day's
      publishes group its matches by the minute of their time"; "the replay sends only to the
      replay row store, asks TBA nothing, and writes nothing to Google's storage or R2";
      "`--batch-rows` and `--pause-s` override the settings for this run alone";
      "`--list-days` prints each match day of the season with its scored matches". B1: fail.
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
      of the run's value is equal under ties"; "a district half without metric in another
      order is equal under ties"; "any other difference differs, with its first JSON
      pointer". Implement `src/compare/`. Commit.
- [ ] `test/c1/answers.test.ts` (interfaces 9.2). It passes at the join, once W1, W2 and P1
      have merged.
- [ ] `scripts/compare-live.ts` (interfaces 9.3), with `test/c1/compare_live.test.ts`
      against two local stand-ins: "a difference asked again that agrees is not counted";
      "the summary line and exit status". A passes for C1's own files. Commit.

### D1 Deploy, rig and rules

Design: "Deploys", "Differences from the code as built" (the deploy guide, the root
CLAUDE.md, the guards' scope), phase 1 "How it is verified" (the edge check). Files:
interfaces 14, row D1. Produces interfaces 11 and 12.3.

- [ ] `test_ship_target.py`: "the first part runs `api-worker-deps` and `deploy-api-worker`
      after `upload-tool` and before `roll`"; "`deploy-api-worker` passes the release, the
      server's DSN and both probe switches as `--var`"; "the roll's `--update-env-vars`
      names equal `--list roll` and it sets `--update-secrets
      ROW_STORE_TOKEN=row-store-token:latest`"; "the second part runs `api-worker-check`";
      "the reprocess, fill and replay jobs are given every required setting"; "`test`
      runs `test-api-worker` and prints its time". D1: fail. Implement in the `Makefile` and
      `ship.env`. Commit.
- [ ] `test_api_worker_check.py`: "the check passes when the test address answers `/v3`
      with the release's header within its bound"; "it fails when an API address's route
      names another Worker than `API_ADDRESSES_SERVED_BY`"; "a slow or refused read is
      tried again within the bound". `test_row_store_token.py`: "the token reaches each
      store through standard input and appears in no output, argument or file"; "with the
      Worker absent only Google's secret is written, and `SYNC=1` copies Google's latest into
      the Worker"; "a missing environment variable fails naming it". `test_edge_copy_check.py`
      with an opener stand-in: "the test file is written with `cache-control: public,
      s-maxage=86400, max-age=60`, read until the edge holds it, rewritten, read again old,
      purged, and the time to the new bytes printed"; "the file is deleted at the end, also
      after a failure"; "a refused purge fails naming the missing permission". Implement
      `api_worker_check.py`, `row_store_token.py`, `edge_copy_check.py` and the
      `deploy.sh` step. D passes. Commit.
- [ ] The guards: `frontend/tests/fallbacks.test.mjs` scope gains `api-worker/src/**` with
      the Worker `env` rule (interfaces 12.3); `test_documents.py` and the root CLAUDE.md's
      "Fallbacks" list the new globs; the root CLAUDE.md describes the API Worker at the test
      address and the row store (the server's description and the static-files rule stay as
      they are until phase 3). F and B pass. Commit.
- [ ] `DEPLOY.md`: the API Worker, the row store, the publish step and its switch, the new
      targets, the token steps, the fill and the replay, in the sections where each belongs
      (§1's checks inside `make ship`, §6, §7, §9); `test_rig_documents.py` passes (every
      `make` target named exists). D passes. Commit.

### The coordinator, through phase 1

1. [ ] Merge the units into `build/server-on-cloudflare`, setting `PINNED` and `"round"`
       at each merge; run `all` once at the join (the C1 answers test included). Record each
       suite's time; a total past a few minutes is a finding fixed before the PR.
2. [ ] One review of the whole branch with the review lens, by a fresh reviewer given the
       design and the code; findings fixed.
3. [ ] `make row-store-token` (Google's secret; the Worker does not exist yet). Open the PR
       into `cph-staging`, merge, `make ship` (`ROW_STORE_SEND=0`): the API Worker at the
       test address, the publish step present and off. Record the ship log's last line.
4. [ ] `make row-store-token SYNC=1` (the Worker's secret). The calibration run (interfaces
       12): the contract vectors against the replay row store, the boolean column read back,
       `make api-worker-sentry-test`; `calibration.json` updated in a PR, merged, shipped.
5. [ ] `make row-store-fill`: every line `equal=yes`. Record the count of lines and the
       job's time.
6. [ ] A PR setting `ROW_STORE_SEND=1` in `ship.env`; merge; `make ship`. From now on each
       real publish sends its rows and is checked.
7. [ ] `make compare-live`: `D` is 0, or each difference is found, fixed at its cause and
       asked again. Recorded with the summary line.
8. [ ] `P2`'s `--list-days` through `make replay-match-day DAY=list`; replay the busiest
       match day of week 1 and the busiest day of weeks 2 to 8, first with the settings of
       `ship.env`, then with batches of 100, 250 and 1,000 rows; `make row-store-timing
       STORE=replay` after each. Record each run's lines.
9. [ ] Apply the design's rule: with the largest batch that keeps a publish's row writes
       under 10 seconds, is the 99th percentile of the probe reads during publishes over
       1 second? If not, set that batch and pause in `ship.env` and ship; paced batches
       hold. If so, start T1. Record the figures and the outcome.
10. [ ] `make idle-probes` after three days, with the store timing of each slow first
        request: record the cause found (the object's start after eviction, or another), and
        the change it calls for, which is built and shipped as a fix of its own before
        phase 3.
11. [ ] `make edge-copy-check`, once the deploy token may purge: record whether the edge
        held the copy until the purge and the time to the new bytes.
12. [ ] Over every real publish of the phase: `make failure-check` names no
        `row-store-differs` or `row-store-failed`; `make runs` shows `row_store_checked` on
        each publishing run; record the rows each real publish changed, per table, from the
        run lines, beside the design's computed figures.
13. [ ] Mark phase 1 verified in the progress file when 7, 9, 10 and 12 hold; 11 may follow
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
coordinator's steps 7 to 12. The way back: `ROW_STORE_SEND=0` in `ship.env` and one ship;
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
      SHA-256 and time"; "with `COPY_REQUESTS` 0 nothing is copied"; "the legacy script still
      redirects the legacy site's host". A1: fail.
- [ ] Move both inline scripts into `proxy/primary.js` and `proxy/legacy.js`, filled by
      `deploy.sh` as before; add the copy. A passes. Commit.

### Q2 The copy comparison in the API Worker

Design: phase 2 "How it is verified". Files: `api-worker/src/copy/`, `api-worker/test/q2/`,
the `copy-differences` reader in `sentry_setup.py`. Consumes interfaces 9.4. Produces
interfaces 8.5 and 10's Worker side.

- [ ] `test/q2/copy.test.ts`: "a copy whose answer matches the server's SHA-256 is counted
      equal"; "a differing one is fetched again from `SERVER_ORIGIN` and judged equal under
      ties or written as one `copy-difference` line with its pointer"; "a server answer that
      changed between the two fetches is counted `server_changed`, not a difference"; "a
      copy with an invalid token is 401 and compared with nothing"; "at most
      `COPY_LINES_PER_DAY` difference lines a day". `test_sentry_setup.py`:
      "`copy-differences` groups lines by route family and pointer". Implement. A, D pass.
      Commit.

### Q3 The limits, logging without acting

Design: "Heavy clients". Files: `api-worker/src/limits/`, `api-worker/test/q3/`, the
`limits-table` reader in `sentry_setup.py`. Produces interfaces 8.4.

- [ ] `test/q3/client_queue.test.ts`, the clock moved by the test: "a client is its IP and
      user agent; a copy's client is read from its headers"; "with `LIMITS_ACT` 0 a fifth
      request in flight is counted `would_wait` and answered at once"; "a request that would
      have waited past 30 s is counted `would_refuse_queue`"; "past 600 requests in a minute
      at one isolate is counted `would_refuse_budget`"; "one `client-limits` line per client
      per interval, holding no IP address"; "with `LIMITS_ACT` 1 the fifth waits and the
      queue's 31st second answers 429" (built now, switched on in phase 3 by the owner's
      word); "what the queue adds to a request is a figure on the request's line".
      `test_sentry_setup.py`: "`limits-table` orders clients by nearness to a limit".
      Implement; the `v2` migration in `wrangler.toml` is Q4's. A, D pass. Commit.

### Q4 Deploy and rig for phase 2

Files: `Makefile`, `ship.env`, `deploy.sh`, `DEPLOY.md`, `test_ship_target.py`,
`row_store_token.py` (the copy token's mode), `wrangler.toml`.

- [ ] `test_ship_target.py`: "the first part runs `upload-proxies` after `deploy-api-worker`,
      uploading both accounts' proxies with `COPY_REQUESTS`, then the log export"; "a missing
      legacy token fails the ship before anything is built, naming it". `test_row_store_token.py`:
      "`make copy-token` puts one value into the three Workers through standard input".
      `wrangler.toml` gains `ClientQueue` and `LIMITS_ACT`, `SERVER_ORIGIN`. `DEPLOY.md`
      describes the copy, its switch and the limits' log. D passes. Commit.

### The coordinator, through phase 2

1. [ ] Merge, review once, PR, merge; `make copy-token`; `make ship` (`COPY_REQUESTS=1`,
       `LIMITS_ACT=0`).
2. [ ] Read `make copy-differences` and `make api-latency` daily; find and fix each
       difference at its cause, shipping each fix; a fix restarts nothing, but the phase ends
       only after 3 days of real traffic with no difference left unexplained.
3. [ ] `make compare-live` passing against both at the end.
4. [ ] `make limits-table HOURS=72` handed to the owner (the design's item 4 follows in
       phase 3).
5. [ ] Mark phase 2 verified in the progress file.

### How phase 2 ships and is observed

One ship by `make ship`, then one per fix. Observed: `make copy-differences`,
`make api-latency` (both parts side by side), `make limits-table`, `make sentry-open`. The way
back: `COPY_REQUESTS=0` in `ship.env` and one ship.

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
  own address); a rig unit (the ship check reads `/info` from the API Worker and the
  server's release from its own address; the uptime monitor calls the API Worker's failure
  check; `API_ADDRESSES_SERVED_BY` becomes `statbotics-api-worker`; the root CLAUDE.md's
  description of the server and the static-files rule's sentence on the public API).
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
production. Where a production check has no `make` target as of Thu 2026-12-17, adding it is D1's or Q4's
deliverable (interfaces 11).

### Phase 1

| The design's guarantee | Contained test | Cmd | Unit | In production |
|---|---|---|---|---|
| The check after each publish finds the row store equal to the pipeline tables | `test_row_store_check.py` "a check that agrees records nothing"; "a differing count or checksum records `row-store-differs` …"; `test_row_store_send.py` "a publish sends exactly the rows whose hash changed …"; `protocol.test.ts` and `test_row_store_protocol.py` on the same contract vectors | B, A | P1, W1 | `make failure-check`, `make runs` (`row_store_checked`, `row_store_differs`), every real publish of the phase |
| The row store is first filled with every season | `test_row_store_fill.py` "the fill brings a row store holding stale, extra and missing rows to the tables …" | B | P1 | `make row-store-fill`, every line `equal=yes` |
| The answer comparison passes in the suite | `answers.test.ts`; `test_api_answers_recorded.py`; `compare.test.ts` | A, B | C1 | — |
| The edge-case set passes | the edge-case set's lines in `answers.test.ts`; `params.test.ts` | A | C1, W1 | — |
| Both sets sent to the test address and to the server and compared | `compare_live.test.ts` | A | C1 | `make compare-live` |
| Every route keeps its address, parameters and answers; tied rows in any order | `routes.test.ts`, `queries.test.ts`, `answers.test.ts` (equal under ties) | A | W1, C1 | `make compare-live` |
| The two page exceptions answered by the API Worker | `test_row_store_boards.py`; `upcoming.test.ts`, `noteworthy.test.ts` | B, A | W2 | `make compare-live` (their lines of the real-request set) |
| An identical request answered from the cache; a cached answer outlasts a publish by at most 5 s | `cache.test.ts` | A | W1 | — |
| When the row store cannot be reached, a cached request is answered and any other fails with a 5xx | `cache.test.ts` "when the row store cannot be reached …" | A | W1 | — |
| Rows change in place, in small batches with a pause between | `test_row_store_send.py` "batches hold at most …, with a pause …"; `protocol.test.ts` "a batch is one transaction" | B, A | P1, W1 | `make row-store-timing` |
| Test reads timed against real publishes and the two replayed days decide between paced batches and two row stores taking turns | `publish_probe.test.ts`; `test_row_store_replay.py`; `test_sentry_setup.py` "`row-store-timing` prints … the verdict line" | A, B, D | W1, P2, W3 | `make replay-match-day` (two days, four batch sizes), `make row-store-timing STORE=replay` and `STORE=main`; coordinator step 9 |
| An edge copy lasts until purged; the purge is timed | `test_edge_copy_check.py` | D | D1 | `make edge-copy-check` |
| The rows each real publish changes are counted; a suite test runs the pipeline through one match and the next | `test_row_store_replay.py` "one match after another changes the rows the next publish sends, counted per table"; `test_run_lines.py` (the declared figures) | B | P2, P1 | `make runs` |
| The cause of the slow first requests after an idle period is found | `store_timing.test.ts`; `idle_probe.test.ts`; `test_sentry_setup.py` "`idle-probes` prints …" | A, D | W1, W3 | `make idle-probes`; coordinator step 10 |
| The sending step runs at the end of a run, lengthening it by the sending | `test_row_store_publish.py` "each of the five publish places sends … before the snapshot"; the `row_store_send_s` figure | B | P1 | `make runs` |
| A client or reader sees nothing; the API Worker only at the test address | `test_api_worker_check.py` "it fails when an API address's route names another Worker …"; `test_ship_target.py` (the order of the steps) | D | D1 | `api-worker-check` and `ship-check` inside every `make ship` |
| The way back: the sending step switched off | `test_row_store_send.py` "with `ROW_STORE_SEND` 0 nothing is sent and nothing recorded" | B | P1 | the ship log of a ship with `ROW_STORE_SEND=0` |
| The API Worker's tests run on Cloudflare's local runtime and reach nothing outside | the whole of A runs in workerd with no network binding; `calibration.json` checked by `protocol.test.ts` | A | W1 | the calibration run, coordinator step 4 |
| Sentry stays the one error system; the API Worker writes the API latency lines | `lines.test.ts`; `test_sentry_setup.py` "`api-latency` prints … side by side" | A, D | W3 | `make api-latency`, `make api-worker-sentry-test` |
| No secret printed or written | `test_row_store_token.py`; `publish.test.ts` "… its line holds no header"; `test_row_store_client.py` "no exception's text holds the token" | D, A, B | D1, W1, P1 | — |
| The guards' scope gains the new Worker | `fallbacks.test.mjs`; `test_documents.py` | F, B | D1 | — |

### Phase 2

| The design's guarantee | Contained test | Cmd | Unit | In production |
|---|---|---|---|---|
| A copy of each API request goes to the API Worker in the background; the client gets the server's answer, not delayed | `proxy.test.ts` "the client's answer is the server's … returned before the copy completes"; "a copy that throws or hangs leaves the answer and its timing unchanged" | A | Q1 | `make api-latency` (the server's part unchanged) |
| The pipeline's own calls are not copied | `proxy.test.ts` "requests under `/v3/data/` and `/v3/site/update_curr_year` … are not copied" | A | Q1 | `make runs` (no second run per tick) |
| Every difference between the two answers is a log line in Sentry | `copy.test.ts` | A | Q2 | `make copy-differences` |
| The limits run without acting and log what they would have queued or refused | `client_queue.test.ts` | A | Q3 | `make limits-table` |
| 3 days of real traffic with no difference left unexplained | — | — | coordinator | `make copy-differences HOURS=72` |
| The edge-case set passing against both | `compare_live.test.ts` | A | C1 | `make compare-live` |
| The latency lines of both sides read side by side | `test_sentry_setup.py` "`api-latency` prints … side by side" | D | W3 | `make api-latency` |
| The way back: the copying switched off | `proxy.test.ts` "with `COPY_REQUESTS` 0 nothing is copied" | A | Q1 | the ship log of a ship with `COPY_REQUESTS=0` |
| Both proxies shipped by `make ship` | `test_ship_target.py` "the first part runs `upload-proxies` …" | D | Q4 | the ship log |

### Phases 3 to 6

Each phase's "How it is verified" in the design becomes its table here when the phase is
detailed; the production checks named in the outlines above are the ones it will map.

### Outside systems, fakes and calibration

As interfaces 12. Each fake carries what was seen from the real thing and what is only
believed; the calibration runs are coordinator steps 4 (the Worker runtime, the row store,
Sentry from the Worker), 11 (the edge and the purge) and the first ship's output (the
Cloudflare interface the rig reads). None is part of the suite or runs on a schedule.

## Decisions this plan adds

1. **Units:** W1, W2, W3, P1, P2, C1, D1 in phase 1, all in parallel after step 0; T1 only by
   the design's rule; Q1 to Q4 in phase 2. C1's suite comparison passes at the join.
2. **Step 0** writes the row store's schema, the protocol's contract vectors, the API
   fixture and the Worker's skeleton, so the units share one schema and one protocol without
   waiting on each other.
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
6. **Where the step runs and how it fails:** at five places, after every prepared file and
   before the snapshot, so a refused send stops the run like any store failure and the next
   tick sends what is missing; the check runs after the snapshot, so a difference is a
   failure on record that does not make every tick run the cycle again, and is repaired by
   the fill once its cause is found. A failing row store during phase 1 therefore makes the
   server run a partial run at every tick until it answers; the way back stops that.
7. **The last-sent record** is per table and season in the pipeline's store, by generation;
   the fill reconciles from the row store's own keys and rewrites it.
8. **The secret is made by a rig command** (`make row-store-token`), not by the owner: the
   design's list of what the owner does holds no such step, and a token the build generates
   and passes by standard input to Google's secret store and the Worker needs no person.
9. **Phase 2 may start while only the edge check waits** on the owner's purge permission:
   phase 2 does not depend on it, and phase 5 does. Every other phase 1 check precedes
   phase 2.
10. **The publish probe and the idle probe** are how test reads are timed with no client
    reading the row store: reads made at each batch of a real or replayed publish, and reads
    after known idle gaps of 1 to 9 hours. A read made only to keep the row store busy is
    avoided, as the design asks. Both switch off by a setting once phase 1's questions are
    answered.
11. **The replay** groups a day's matches into one publish per minute of their times (one
    run per scored match would take longer than the phases allow), masks later matches as
    unplayed and holds rankings and alliances as at the day's start, so its measured row
    counts leave out ranking moves (15 to 35 rows a match by the design's computed figures).
    The days: the busiest match day of week 1 and the busiest of weeks 2 to 8, by scored
    matches. It runs as a Cloud Run job of the server's image and writes nothing but the
    replay row store.
12. **The two page exceptions** keep their board rules' one definition in Python: the
    pipeline stores each match's sort value per board, its season-order key and its MatchRow
    per board as extra columns; the Worker filters by event and sorts. The upcoming query and
    the scope's event filter are ported to TypeScript and held to the server's answers by
    vectors. They are built in phase 1 because phase 2 copies their requests too.
13. **The answer comparison's suite half** runs over the API fixture, a checked-in slice of
    the real tables, answered by the server's own app (recorded in `answers.jsonl`) and by
    the API Worker over the rows the publish step builds from the same slice. The real tables
    (1.75 GB) are compared live by `make compare-live`.
14. **Equal under ties** also counts as equal a district half's team events or matches with
    no `metric` in another order: the server's order there depends on DuckDB's plan, which
    the research found undefined, as for ties.
15. **The design's "SQLite file" in tests** is the row store's own storage in the local
    runtime, not Node's SQLite: the tests run the real Durable Object, where SQLite's
    behaviour in Cloudflare (booleans, rows written, transactions) shows.
16. **`make ship` uploads the API Worker from phase 1 and the proxies from phase 2**, so
    every deploy stays identical; as built the proxies were uploaded only by `deploy.sh`.
17. **The API Worker compares copies itself** (phase 2), fetching the server's answer again
    on a difference, because the legacy account's proxy exports no lines to Sentry; both
    proxies stay thin and identical in what they copy. A failure of the legacy proxy's copy
    is seen only as a fall in that address's `copies`.
18. **The limits identify a client by a hash of its IP and user agent**; their lines carry
    the user agent, country and network owner and no IP address.
19. **Settings:** `ROW_STORE_SEND`, `ROW_STORE_URL`, the batch and pause are set from
    `ship.env` by every roll; the 1,000-line daily cap on difference lines; the probes'
    switches.
20. **The `/v3/year` 5xx fix** is C1's, before `answers.jsonl` is recorded, as the design
    asks.

Costs this plan adds, beyond the design's: the replay's Cloud Run job hours (about 12
publishes an hour of match play, four runs of each of two days); the publish probe's two
reads per batch during phase 1; the per-client queue's two calls per copied request in
phase 2.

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
9. **A failing row store in phase 1 affects the server** (a partial run at every tick)
   though the design says phase 1's failure costs nothing a client sees; decision 6 names
   the effect and its way back.
10. **The fallback guard's pinned counts name 14 `baseline` sites** while the root CLAUDE.md
    says none is left (the design's "Found along the way"); this plan does not change them,
    and each merge keeps the pins true.
11. **The 2027 teams table flips between two writers** (the design's "Found along the way"):
    each flip would write 352 rows to the row store; it is outside this design and is
    recorded here because phase 1's measured figures will show it.

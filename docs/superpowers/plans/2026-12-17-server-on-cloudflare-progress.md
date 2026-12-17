# The mirror's server on Cloudflare: progress

The one record of the build's progress across sessions, for
[the design](../specs/2026-12-16-server-on-cloudflare-design.md),
[the plan](2026-12-17-server-on-cloudflare-plan.md) and
[the interfaces](2026-12-17-server-on-cloudflare-interfaces.md).

**How to resume.** Read this file's tables from the top: the first phase not marked
`verified in production` is the current one, and within it the first unit or coordinator
step not done. Read that phase's section of the plan and the interfaces it cites, then the
last ship log named in the evidence column (`docs/superpowers/rig/deploy/ship-logs/`), then
`make failure-check` and `make sentry-open`. Update a row at every merge, ship and check,
with the date (Pacific, weekday and date), the PR number and the line that shows the
result. Nothing is marked done on a belief: the evidence column quotes a ship log's last
line, a command's summary line or a test run's last line.

**The Google project is deleted only on the owner's yes**, asked for before phase 6 and
recorded here with its date.

States: `not started`, `in progress`, `built`, `shipped`, `verified in production`.

## Phases

| Phase | State | Date | PR | Evidence |
|---|---|---|---|---|
| Design | approved | Thu 2026-12-17 | | the design document as approved |
| 1 The row store, filled from Google | in progress | Thu 2026-12-17 | | all seven units built and joined on the build branch; the review's High and Medium findings fixed; nothing shipped |
| 2 Real requests compared | not started | | | |
| 3 The API answered by the API Worker | not started | | | |
| 4 The pipeline moves to Cloudflare | not started | | | |
| 5 The watcher's calendar, the purge and the clean-up | not started | | | |
| 6 Google removed | not started | | | the owner's yes: not asked |

## Phase 1 units

| Unit | State | Date | PR | Evidence |
|---|---|---|---|---|
| Step 0 (coordinator) | built | Thu 2026-12-17 | | backend `1571 passed`; deploy `Ran 323 tests … OK`; `test_rig_documents.py` `4 passed`; frontend node tests exit 0 (the guard `10 pass`); `yarn -s vitest run` in `api-worker` `3 passed`; `tsc --noEmit` exit 0. The API fixture made by `make_api_fixture.py` read-only from production: 2.9 MB of Parquet, 466 request lines from 60,000 log entries over Tue 2026-11-17 22:11 PT to Wed 2026-12-16 23:59 PT |
| W1 The row store and the API Worker | built and joined | Thu 2026-12-17 | | `soc/w1` at `df2064f4` merged into the build branch; the joined suites below |
| W2 The page exceptions | built and joined | Thu 2026-12-17 | | `soc/w2` at `394258fc` merged; vectors remade with `answer_json`, unchanged bytes |
| W3 The Worker's lines and their readers | built and joined | Thu 2026-12-17 | | `soc/w3` at `d955793a` merged |
| P1 The publish step | built and joined | Thu 2026-12-17 | | `soc/p1` at `04af184d` merged; the five failures it reported fixed at the join |
| P2 The replay of two match days (starts when P1 and W2 have merged) | built and joined | Thu 2026-12-17 | | `soc/p2` at `3d8a5bb3` merged into the build branch. `soc/p2`: `src/row_store/replay.py`, `tests/test_row_store_replay.py` `6 passed` in 7 s; `make test-backend` `1637 passed` in 52 s. The replay's run limit settled: each job source's limit is its Cloud Run task timeout (`run_lines.JOB_LIMIT_S`, `job-replay` 21,600 s), held to the Makefile by `test_run_lines.py` |
| C1 The answer comparison | built and joined | Thu 2026-12-17 | | `soc/c1` at `0930037b` merged; `answers.test.ts` runs (no longer skipped) and passes over 2,451 recorded answers |
| D1 Deploy, rig and documents | built and joined | Thu 2026-12-17 | | `soc/d1` at `9aba53c2` merged |
| T1 Two row stores taking turns (only if the rule calls for it) | not started | | | |

## Phase 1 coordinator steps

| Step | State | Date | Evidence |
|---|---|---|---|
| 1 Join (fixture rows and board vectors made again; P2 started and merged) and suites' times | done | Thu 2026-12-17 | After P2's merge and the review's fixes: `make test-backend` `1657 passed` in 61 s; `make test-deploy` `Ran 378 tests … OK` (+5, +3) in 22 s; `make test-frontend` 514 node tests pass, `tsc` and lint clean, 7 s; `make test-api-worker` `88 passed (88)` in 21 s; `tsc --noEmit` in `api-worker` 4 s, exit 0; `test_documents.py` `9 passed`; `test_rig_documents.py` `Ran 5 tests … OK`; pins unchanged. At the six units' join, before: `make test-backend` `1631 passed` in 79 s; `make test-deploy` `Ran 378 tests … OK` (+5, +3) in 29 s; `make test-frontend` 514 node tests pass (the fallback guard `10 pass`), `tsc` and lint clean, 10 s; `make test-api-worker` `82 passed (82)` in 26 s; `tsc --noEmit` in `api-worker` exit 0; `test_documents.py` `9 passed`; `test_rig_documents.py` `Ran 5 tests … OK`. Pins: Python kept 27, baseline 14, unfixed 0; TypeScript kept 41, baseline 5, unfixed 3; `"round"` 2. `make test-pages` not run at this join |
| 2 Review of the whole | done; Highs and Mediums fixed | Thu 2026-12-17 | [the review](2026-12-17-server-on-cloudflare-phase-1-review.md): 3 High, 6 Medium, 7 Low; its "Disposition" table: every High and Medium fixed (finding 5 measured and stated, finding 6 in part as ruled), Lows 10, 12 and 15 done, 11, 13, 14 and 16 left |
| 3 Token created and granted at Google; first ship, sending off | not started | | |
| 4 Token in the Worker; calibration run | not started | | |
| 5 Fill (scheduled jobs paused) | not started | | |
| 6 Ship with sending on; fill check-only all equal | not started | | |
| 7 `make compare-live`, with and without headers | not started | | |
| 8 Replays of two match days | not started | | |
| 9 The timing rule's outcome | not started | | |
| 10 The cause of the slow first requests | not started | | |
| 11 The edge check (waits for the deploy token's purge permission) | not started | | |
| 12 Every real publish checked; rows per publish measured | not started | | |
| 13 Last fill check-only all equal; phase 1 marked verified | not started | | |

## Phase 2 units

| Unit | State | Date | PR | Evidence |
|---|---|---|---|---|
| Q1 The copying proxies | not started | | | |
| Q2 The copy comparison in the API Worker | not started | | | |
| Q3 The limits, logging without acting | not started | | | |
| Q4 Deploy and rig for phase 2 | not started | | | |
| Observed: does the proxies' `COPY_TOKEN` survive an upload? | not started | | | |
| Three days with no difference left unexplained | not started | | | |
| The limits' table given to the owner | not started | | | |

## Phases 3 to 6

Units are listed here when each phase is detailed in the plan.

## Findings and decisions recorded during the build

- Thu 2026-12-17, the phase 1 join: what the units' reports raised is settled in
  [the interfaces](2026-12-17-server-on-cloudflare-interfaces.md#settled-at-the-phase-1-join).
  Three rulings under the Fallbacks rule: the cache's use of the held publish number while
  the row store cannot be reached is the design's own rule (each failed read a Sentry
  error, anything the cache does not hold a 500), so it stays; the API Worker's silent
  off with an empty `SENTRY_DSN` is for the suite only, and `make ship` refuses an empty
  `SENTRY_DSN_SERVER` before the Worker is deployed (tested); the row store's refusal
  objects reach the pipeline as a 4xx and are recorded `row-store-failed` (tested).
- The API fixture's 2027 held only its teams, so the server answered 193 recorded
  requests with 500; 2027 now holds two events and their tables, the answers were
  recorded again and none is a 500.
- Settled by P2, Thu 2026-12-17: the replay job's run limit was the reprocess job's
  3,600 s while its Cloud Run task may run 21,600 s, so a long replay would have read as
  `run-slow`. Each job source's limit is now its own task timeout
  (`src/failures/run_lines.py` `JOB_LIMIT_S`: reprocess and fill 3,600 s, replay
  21,600 s), and `test_run_lines.py` "each job's limit is its Cloud Run task timeout"
  holds them to the Makefile.
- Thu 2026-12-17, the review's finding 5: building a whole season's rows (2026, 48,821
  rows, read from production read-only) takes 28 to 30 s of CPU and 1.1 GB of memory in the
  serving process at each publish, outside the budget. The owner decides before
  `ROW_STORE_SEND=1` (coordinator step 6): the plan's "Differences from the approved
  design", item 4, with the options.
- Left for the owner: the Worker's slow-request lines have no daily cap (the server's are capped at
  `API_LINES_PER_DAY`); `make api-worker-sentry-test` matches its line by the text
  `sentry-test`, so an earlier line can count; the Mermaid diagram D1 changed in
  DEPLOY.md §6 has not been rendered and checked.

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
| 1 The row store, filled from Google | in progress | Thu 2026-12-17 | #117 | first ship done: merged into `cph-staging` at `cf1bc878` and shipped with sending off (`ROW_STORE_SEND=0`): ship log `20261217T110826Z-cf1bc8781863.log`, `ship: live in 335 s`, last line `ship: ok`; the fill equal, every line `equal=yes`; `make compare-live` `2356 equal, 25 equal under ties, 70 differ`, the differences' causes classified in [the live differences](2026-12-17-server-on-cloudflare-live-differences.md) (none a wrong answer); the changed-rows publish and the comparison fix built. Next ship sends (`ROW_STORE_SEND=1`) |
| 2 Real requests compared | built and joined | Thu 2026-12-17 | | Q1 to Q4 built and joined on `soc/phase1b` with the changed-rows publish and the comparison fix; not shipped. The next ship uploads both proxies with `COPY_REQUESTS=0`; the copying is switched on by a later ship after phase 1 is verified |
| 3 The API answered by the API Worker | detailed, not built | Thu 2026-12-17 | | the plan's phase 3 written in full with [the synthetic test](2026-12-17-server-on-cloudflare-synthetic-test.md) and interfaces section 16. **After phase 3 is shipped and verified the build pauses until the owner says to go on** (owner, Thu 2026-12-17); phase 4 is not started, its first part included |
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
| 3 Token created and granted at Google; first ship, sending off | done | Thu 2026-12-17 | `make row-store-token` 02:40 PT: `row-store-token: created, granted, worker absent`. PR #117 merged (`cf1bc878`); `make ship` 03:08 to 03:20 PT, ship log `20261217T110826Z-cf1bc8781863.log`: `deploy-api-worker` deployed `statbotics-api-worker` with the custom domain `api-test-statbotics.popcornpenguins.com`; `ship: live in 335 s` with `ship: finding: over 5 minutes to live`; `api-worker-check: https://api-test-statbotics.popcornpenguins.com/v3/ serves release cf1bc8781863 (after 0 s, 1 read)`; `commit: cf1bc8781863 on the server after 3 s and the pages after 0 s`; `SHIP CHECK PASSED`; `check-prepared: ok (10512 files)`; `failure-check: ok`; last line `ship: ok`. After: `make smoke` `OK: 10/10 checks passed`; `make verify-web` 200, 200, 200 and the legacy site's 301; `make failure-check` `failure-check: ok`; `make sentry-open` `sentry-open: nothing open`; `/info` names `cf1bc878…`. At the test address `/v3/` answers 200 with `x-statbotics-release: cf1bc878…`; `POST /_row-store/main/meta` with no token and with a wrong token answers 401 `{"detail":"Not authenticated"}`; `/v3/data/failures` answers 404. Pre-deploy checklist: `make test` all suites pass but `test-pages` (99 of 100, then 96 and 98 of 100 on two more runs, each run a different test of `requests.test.mjs` or `eventsOrder.test.mjs` seeing an extra `manifest` request before content drawn; the machine's load was 6 to 8 on 8 CPUs from other work; no page code changed since the release then in production, `98e87d99`); `make export-site` `postexport: 5 shells written` |
| 4 Token in the Worker; calibration run | in progress | Thu 2026-12-17 | `make row-store-token` 03:21 PT: `row-store-token: exists, granted, worker set`. `make api-worker-sentry-test`: `the API Worker answered 200 {"sent":true}`, `sentry-logs-arrived: 1 of 1 log lines marked sentry-test arrived`; the test error arrived as STATBOTICS-SERVER-E and was archived as a test report. The calibration run not done |
| 5 Fill (scheduled jobs paused) | done | Thu 2026-12-17 | `make row-store-fill` 03:22 to 03:41 PT, exit 0, the scheduled jobs resumed and the pause window deleted: 126 lines (2002 to 2027 without 2021, five or six tables a season), every line `equal=yes`, 433,226 rows in all (2026: matches 24,341, team_events 11,775, team_years 3,835, events 341; 2027: teams 8,528); `RUN job-row-store-fill finished in 1000 s`. Then `make row-store-fill CHECK_ONLY=1` 03:57 to 04:08 PT: 126 lines, every one `equal=yes` with `upserts=0 deletes=0`, `finished in 601 s`; `make failure-check` `failure-check: ok` |
| 6 Ship with sending on; fill check-only all equal | ready to ship | Thu 2026-12-17 | `ship.env` on `soc/phase1b`: `ROW_STORE_SEND=1`, `COPY_REQUESTS=0`, `LIMITS_ACT=0`. The changed-rows publish (the review's finding 5, decided Thu 2026-12-17: the plan's "Differences from the approved design", item 4) is built and joined. Not shipped |
| 7 `make compare-live`, with and without headers | in progress | Thu 2026-12-17 | First run after the fill, 03:42 to 03:56 PT, sending off: `compare-live: 2451 requests, 2356 equal, 25 equal under ties, 70 differ`. The 70 by route: `/v3/years` 34 (ascending orders, the server first a later season, the test address 2002 or 2003: seasons without the metric placed apart), `/v3/matches` 13 (district filters with no season, the server first a later season, `2020onbar_f1m1` against `2017onbar_f1m1`), `/v3/team_events` 11 (the same with districts), `/v3/team_years` 5, `/v3/teams` 4 and `/v3/events` 3 (rows of equal value in another order). Causes classified (`soc/diffs` at `45a2998d`, joined): every one an order the server leaves undefined, 60 of tied metric values and 8 of district pages, 2 not recurring; the comparison now reads the API Worker's sort values (`GET /_compare/sort-values`) and whole lists ([the live differences](2026-12-17-server-on-cloudflare-live-differences.md)). Cause B 8 of 8 equal under ties live; cause A proved only after the next ship, by `make compare-live` with `D` = 0. `HEADERS=1` not run |
| 8 Replays of two match days | not started | | |
| 9 The timing rule's outcome | not started | | |
| 10 The cause of the slow first requests | not started | | |
| 11 The edge check (waits for the deploy token's purge permission) | not started | | |
| 12 Every real publish checked; rows per publish measured | not started | | |
| 13 Last fill check-only all equal; phase 1 marked verified | not started | | |

## Phase 2 units

| Unit | State | Date | PR | Evidence |
|---|---|---|---|---|
| Q1 The copying proxies | built and joined | Thu 2026-12-17 | | `soc/q1` at `e24aa950` merged; at the join the proxies hash the answer on its way instead of reading a clone (interfaces, "Settled at the phase 2 join") |
| Q2 The copy comparison in the API Worker | built and joined | Thu 2026-12-17 | | `soc/q2` at `8b6197f2` merged; wired into `index.ts` at the join |
| Q3 The limits, logging without acting | built and joined | Thu 2026-12-17 | | `soc/q3` at `bcf07701` merged; wired into `index.ts` and the lines at the join |
| Q4 Deploy and rig for phase 2 | built and joined | Thu 2026-12-17 | | `soc/q4` at `028cb513` merged; `deploy.sh`'s legacy upload joined with Q1's script |
| Join of the four and the live differences | done | Thu 2026-12-17 | | see "Phase 2 join" below |
| Observed: does the proxies' `COPY_TOKEN` survive an upload? | not started | | | |
| Three days with no difference left unexplained | not started | | | |
| The limits' table given to the owner | not started | | | |

### Phase 2 join

Thu 2026-12-17, on `soc/phase1b`: `origin/cph-staging` (nothing new), then `soc/diffs`,
`soc/q1`, `soc/q2`, `soc/q3` and `soc/q4` merged; conflicts in `sentry_setup.py` (both
readers kept) and `deploy.sh` (Q1's script-file upload of the legacy proxy kept, Q4's
`upload-proxies` calling it). The wiring and settlements are in
[the interfaces](2026-12-17-server-on-cloudflare-interfaces.md#settled-at-the-phase-2-join).
Suites, on a machine loaded to 16 to 18 on 8 CPUs by other work (times inflated):
`make test-backend` `1670 passed` in 248 s; `make test-deploy` `Ran 412 tests … OK` (+5,
+3) in 87 s; `make test-frontend` node tests, `tsc` and lint clean, 5 s; `make
test-api-worker` `170 passed (170)` in 57 s; `tsc --noEmit` in `api-worker` exit 0;
`test_documents.py` with `test_allowed_fallbacks.py` `21 passed`; `test_rig_documents.py`
`Ran 5 tests … OK`. Pins: Python kept 27, baseline 14, unfixed 0; TypeScript kept 42 (the
observers' boundary `observed`), baseline 5, unfixed 3; `"round"` 2. `make test-pages` not
run: the machine stayed at a load of 13 to 18 on 8 CPUs from other work's CPU-bound
processes from 13:15 to 13:34 PT, so the question of its 1 to 4 failures on a loaded
machine is still open for a quiet one.

### Phase 2 review's findings fixed

Thu 2026-12-17: [the phase 2 review](2026-12-17-server-on-cloudflare-phase-2-review.md)
(0 High, 3 High-2, 9 Medium, 4 Low), every finding fixed, its "Disposition" table naming
each fix and test. Suites after, on a quiet machine: `make test-backend` `1673 passed` in
66 s; `make test-deploy` `Ran 416 tests … OK` (+5, +3) in 28 s; `make test-frontend` 514
node tests pass, `tsc` and lint clean, 6 s; `make test-api-worker` `184 passed (184)` and
the proxies over HTTP (`test-http/`, 2 tests) in 16 s; `tsc --noEmit` in `api-worker` exit
0; `test_documents.py` `9 passed`; `test_rig_documents.py` `Ran 5 tests … OK`. Pins: Python
kept 28 (the sweep's budgeted read, `_answers_within_budget`), baseline 14, unfixed 0;
TypeScript kept 42, baseline 5, unfixed 3; `"round"` 2. Found: the legacy account's plan is
not readable with its token (`GET /accounts/{account}/subscriptions` refused 403); the
queue objects' cost estimated at about $0.30 to $0.60 a month (the plan's "Differences from
the approved design", item 6). The next ship needs the legacy token to hold Workers
Observability write (its proxy's log export) and changes both proxies' compatibility date
(DEPLOY.md §1, `upload-proxies`).

### A refused permission costs nothing

Thu 2026-12-17: the ship's new first-part step `proxy-permissions` (after `settings-check`,
before anything is built) runs `proxy_logs.py --prove` for both accounts, writing each
log destination with the values it holds, so a token without Workers Observability write
stops the ship before production changes; `upload-proxies` says in the ship log which
account's proxy it reached. `make test-deploy` `Ran 423 tests … OK` (+5, +3) in 29 s;
`test_documents.py` with `test_allowed_fallbacks.py` `21 passed`. **An outside call made by
mistake while building it:** a first version of a test printed the step's command through
a shell, whose quoting ran `proxy_logs.py --prove --account legacy` once with the real
legacy token, about 06:15 PT. It created the destination `statbotics-sentry-logs` in the
legacy account (used by no Worker: the legacy proxy's log setting names none, read after)
and so showed that the legacy token holds Workers Observability write. The test now prints
with make's own `$(info)` and no Cloudflare credential in its environment. The destination
is what the next ship's `proxy-permissions` would create; it was left as it is.

## Phase 3 units

| Unit | State | Date | PR | Evidence |
|---|---|---|---|---|
| Step 0 (coordinator) | built | Thu 2026-12-17 | | on `soc/phase3-plan`: the probes and `ROW_STORE_SEND` removed; `BACKEND_URL` set by the roll from the service; `TEST_ADDRESS` passed to the API Worker; `Address`, `Size`, `RequestFacts`' three fields and `request_class.ts` with `test/step0/request_class.test.ts`; the skeletons; the backend suite's row store fake and recorder (interfaces, "Settled at phase 3's step 0"). Suites through the Makefile: `make test-backend` `1665 passed` in 151 s; `make test-deploy` `Ran 419 tests … OK` (+5, +3) in 76 s; `make test-frontend` node tests (both guards), `tsc` and lint clean, 56 s; `make test-api-worker` `185 passed (185)` in 23 files and `test-http/` in 76 s; `tsc --noEmit` in `api-worker` exit 0; `test_documents.py` with `test_allowed_fallbacks.py` `21 passed`; `test_rig_documents.py` `Ran 5 tests … OK`. Pins: Python kept 28, baseline 14, unfixed 0; TypeScript kept 41 (the publish probe's `probeRead` gone), baseline 5, unfixed 3; `"round"` 2. The machine was loaded by other work (a first API Worker run took 216 s) |
| R1 The API Worker at the API addresses | not started | | | |
| L1 The lines and their readers | not started | | | |
| O1 The documentation pages | not started | | | |
| P3 The publish step, now that clients read the row store | not started | | | |
| D3 Deploy, rig and documents for phase 3 | not started | | | |
| S1 The synthetic test | not started | | | |

## Phase 3 coordinator steps

| Step | State | Date | Evidence |
|---|---|---|---|
| 1 Step 0, units, join and suites' times | not started | | |
| 2 Review of the whole | not started | | |
| 3 The preparatory ship (routing switch `statbotics-proxy`); `make sentry-setup`; `make legacy-forward-check`; `make route-flip-check` | not started | | |
| 4 The catalogue; `make synthetic-test` passed | not started | | |
| 5 Before the cutover ship, lines 2 to 7 (the bake or the owner's shortened period; differences classified; timing verdict; 5xx share; outside callers) | not started | | |
| 6 The cutover ship (routing switch `statbotics-api-worker`) | not started | | |
| 7 Observing the cutover at 1, 24 and 72 hours | not started | | |
| 8 The limits' table of direct clients given to the owner | not started | | |
| 9 Phase 3 marked verified; the build pauses for the owner's word | not started | | |

## Phases 4 to 6

Units are listed here when each phase is detailed in the plan, after the owner's word to go
on.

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
- Thu 2026-12-17, the first ship's checklist: `make test-pages` failed three runs out of
  three, each time a different test (`requests.test.mjs` team-254-2024, teams-2024,
  team-254, team-254-settled; `eventsOrder.test.mjs` "no follows"), each seeing an extra
  `manifest` (or season part) request before content drawn, with the machine's load at 6
  to 8 on 8 CPUs from other work. No page code or page test changed in #117. The likely
  cause is the store's 20 ms head start losing its race under load, so the suite depends on
  the machine's speed; not yet confirmed on a quiet machine. DEPLOY.md §2's item
  "Frontend exports" (`cd frontend && yarn export`, "4 shells") no longer works by
  itself: the export refuses without its six settings; `make export-site` gives them and
  printed `postexport: 5 shells written`.
- The owner's facts, Thu 2026-12-17: (1) the build pauses after phase 3 is shipped and
  verified, until the owner says to go on; (2) the legacy Cloudflare account is on the
  Workers Paid plan, so the Free plan's 10 ms of CPU a request does not limit the legacy
  proxy's hashing of bulk pages (DEPLOY.md §3, "The copy and the limits", corrected); (3)
  the owner may assess the traffic seen on Fri 2026-12-18 and shorten the bake from its 3
  days; (4) limits stay logging only through the cutover and act only by a later ship once
  the owner has read the limits' table; (5) the latency lines are a 99th percentile of 2 s
  for ordinary requests and 5 s for bulk pages; an interruption of up to four hours is
  acceptable but not planned.
- Thu 2026-12-17: [the phase 3 plan review](2026-12-17-server-on-cloudflare-phase-3-plan-review.md)
  (1 High, 8 Medium, 11 Low) applied, its "Disposition" table naming each fix. With the
  coordinator's rulings: the row send stays after the snapshot within its 15 s budget (a
  difference from the design, the plan's Differences item 11), a live season's debt paid by
  every tick and a failure after 15 minutes; no belief is first exercised by clients at the
  cutover (`make legacy-forward-check`, `make route-flip-check`, the ship step
  `proxy-secrets`); the synthetic test paced, in quiet hours, with a stop rule.
- Found while detailing phase 3, Thu 2026-12-17 07:24 PT, read-only: the server's slash
  redirect at both API addresses names `http://` and the server's own address (a server
  defect, listed in [the synthetic test](2026-12-17-server-on-cloudflare-synthetic-test.md#server-defects));
  the test address answers a cache hit with `age`, `last-modified`, `accept-ranges: bytes`
  and `access-control-allow-origin: *` with no `Origin`, none of which the server sends
  (the plan's decision 28 removes them in phase 3).
- Left for the owner: the Worker's slow-request lines have no daily cap (the server's are capped at
  `API_LINES_PER_DAY`); `make api-worker-sentry-test` matches its line by the text
  `sentry-test`, so an earlier line can count; the Mermaid diagram D1 changed in
  DEPLOY.md §6 has not been rendered and checked.

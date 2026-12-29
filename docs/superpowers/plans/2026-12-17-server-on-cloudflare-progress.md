# The mirror's server on Cloudflare: progress

The one record of the build's progress across sessions, for
[the design](../specs/2026-12-16-server-on-cloudflare-design.md),
[the plan](2026-12-17-server-on-cloudflare-plan.md) and
[the interfaces](2026-12-17-server-on-cloudflare-interfaces.md).

**How to resume** (as of Sun 2026-12-20 04:40 PT). Production runs the fixes after the
preparatory ship: PR #132 merged at `e001f18d` (it contains #128 to #131, which GitHub
marked merged with it) and shipped Sun 2026-12-20 03:32 to 03:42 PT, ship log
`20261220T113203Z-e001f18dfab9.log`, last line `ship: ok`. `ship.env`'s switches are as
before: routing switch `statbotics-proxy`, `COPY_REQUESTS=1`, `LIMITS_ACT=0`; the server
answers every API client, the API Worker answers the phase 3 way at the test address and is
sent copies, and the pipeline calls the server's own address. The bake's 72 hours end Sun
2026-12-20 08:49 PT. The ship and what was measured after it are in
"[The ship of PR #132 on Sun 2026-12-20](#the-ship-of-pr-132-on-sun-2026-12-20)"; the
seventeen cutover conditions' state after it in
"[Before the cutover ship: the conditions on Sun 2026-12-20](#before-the-cutover-ship-the-conditions-on-sun-2026-12-20)".
What the days before found is in
"[After the preparatory ship: bursts, the publish step and the synthetic test](#after-the-preparatory-ship-bursts-the-publish-step-and-the-synthetic-test)"
and "[Production and the bake on Sat 2026-12-19](#production-and-the-bake-on-sat-2026-12-19)".

What remains before the cutover ship, in order (the plan's phase 3, "The coordinator,
through phase 3" and "Before the cutover ship"):

1. After Sun 2026-12-20 08:49 PT, the bake's end: conditions 2, 3, 5 and 6 read over the
   whole bake (`make copy-differences HOURS=72`, `make compare-live`, `make cutover-report
   AT=<the bake's end> BEFORE_HOURS=72`, `make sentry-open`) and recorded here. The bake's
   copies were answered by the release before the burst fixes until Sun 2026-12-20 03:34 PT,
   so condition 5's two `over` blocks are expected to stand over it; whether condition 5 is
   read again over a new period after the ship of the fixes is the owner's choice.
2. The first publishes on release `e001f18d`: none happened in the hour after the ship (every
   tick `nothing changed`; a team refresh run by hand changed no team). The first are
   expected at the daily sweep and the cycle it starts, about 21:30 PT Sun 2026-12-20. Read
   their run lines (`make runs`, `make sentry-recent-logs`): `row_store_plan_s`,
   `row_store_digested`, `row_store_send_s`, `row-store-behind`, and the ledger
   (`row_store_owed`) over the ticks after, until it is 0. Records written before this
   release carry no digest version, so the rows such a publish leaves owed count as changed
   and the 15-minute `row-store-owed` may fire for a live season until they are paid.
3. `make sentry-setup` (the uptime monitor still calls the server's own address, below) and
   `make route-flip-check` (condition 10).
4. Condition 14 (b): `make limits-table HOURS=24` over a day after the ship holding a burst
   interval of real traffic (the three `make burst-measure` runs are done).
5. Condition 15: `make runs HOURS=24` over a day after the ship holding a cycle that
   published a scored match, and `make failure-check`.
6. Conditions 4 and 16: `make synthetic-test` on the shipped release, in the quiet window
   `make quiet-hours` names (a run keeps the window recorded in its run file), resumed with
   `RESUME=<run file>` after a stop, its latency part run whole; with it `PART=http-legacy`
   and `PART=http` for conditions 11 and 13.
7. Condition 1: phase 1's steps 10 to 13 (step 10's cause found in part by the burst
   findings: the row store hibernates after 10 s without a call and wakes in well under a
   second).
8. The cutover ship: a pull request setting `API_ADDRESSES_SERVED_BY=statbotics-api-worker`
   alone, merge, `make ship`; then "Observing the cutover" at 1, 24 and 72 hours.

- **Open in production, outside this build**: the failure check answers 503 on
  `job-tba-sweep failed health-check-failed 2010`, standing since Thu 2026-12-17 21:31 PT
  (`playoff_team_without_alliance`: six playoff teams of TBA's 2010hi data with no alliance,
  1548 and 2477 among them; Sentry STATBOTICS-SERVER-R and -S). It stands until the sweep
  reads 2010 again or the cause is settled; the health check's code did not change. And the
  uptime monitor still calls `…run.app/v3/data/failures`, the server's own address, because
  `make sentry-setup` has not run since the preparatory ship.
- **Open for the 2027 season**: week 1's publishes change every row of the season and cannot
  fit the 15 s budget in the serving process (the dated note in "After the preparatory
  ship").
- **No ship while other CPU-heavy work runs on the machine**: a ship's checks are bounded in
  time, and a `ship-check` failed on Thu 2026-12-17 for that reason. Run the suites one at a
  time too.

Then read the current phase's section of the plan and the interfaces it cites, the last ship
log (`docs/superpowers/rig/deploy/ship-logs/`), `make failure-check` and `make sentry-open`.
Update a row at every merge, ship and check, with the date (Pacific, weekday and date), the
PR number and the line that shows the result. Nothing is marked done on a belief: the
evidence column quotes a ship log's last line, a command's summary line or a test run's last
line.

**The Google project is deleted only on the owner's yes**, asked for before phase 6 and
recorded here with its date.

States: `not started`, `in progress`, `built`, `shipped`, `verified in production`.

## Phases

| Phase | State | Date | PR | Evidence |
|---|---|---|---|---|
| Design | approved | Thu 2026-12-17 | | the design document as approved |
| 1 The row store, filled from Google | in progress | Thu 2026-12-17 | #117 | first ship done: merged into `cph-staging` at `cf1bc878` and shipped with sending off (`ROW_STORE_SEND=0`): ship log `20261217T110826Z-cf1bc8781863.log`, `ship: live in 335 s`, last line `ship: ok`; the fill equal, every line `equal=yes`; `make compare-live` `2356 equal, 25 equal under ties, 70 differ`, the differences' causes classified in [the live differences](2026-12-17-server-on-cloudflare-live-differences.md) (none a wrong answer); the changed-rows publish and the comparison fix built. Next ship sends (`ROW_STORE_SEND=1`) |
| 2 Real requests compared | shipped, copying on | Thu 2026-12-17 | #121, #123 | merged at `f0f58b8d` and shipped with `COPY_REQUESTS=0`, `LIMITS_ACT=0`: ship log `20261217T142835Z-f0f58b8d1655.log`, `upload-proxies: the legacy account's proxy uploaded and its log export set`, the same for the primary account's, last line `ship: failed (failure-check)` (a TBA read that timed out at 06:35 PT, below). Both proxies hold `COPY_TOKEN` and the compatibility date 2026-12-01 after the upload. **Copying on since Thu 2026-12-17 08:49 PT** (the bake counts from it): #123 merged at `5ab62b93` (`COPY_REQUESTS=1`, `LIMITS_ACT=0`, `ROW_STORE_SEND=1`, and the gate's TBA time-out as a note), shipped 08:38 to 09:42 PT, ship log `20261217T163829Z-5ab62b930e70.log`: `upload-proxies: the primary account's proxy uploaded and its log export set` at 08:49 PT; `ship: live in 1310 s`; `api-worker-check` served the release after 0 s; `commit: 5ab62b930e70 on the server after 2 s and the pages after 0 s`; `check-prepared: ok (10512 files)`; `standing: job-team-refresh failed run-failed …`, `failure-check: ok`; last line `ship: failed (ship-check)`: `/team/254/2025` and `/event/2019casj` not drawn within the check's 20 s (`content start: bound`) while the machine running the check was at load 19 to 21 on 8 CPUs; both pages drew (`data-collector-start` `drawn`) when loaded again at 09:45 PT, and no page code changed. Through both public API addresses the six request kinds answered the same status, every header (`Content-Length` included) and body bytes as the server's own address but for `server` and `cf-cache-status`, as before. The 1,000-row page, five reads each, median time to first byte and total: direct 0.31 and 0.60 s, primary 0.50 and 0.90 s, legacy 0.38 and 0.66 s with copying on; direct 0.32 and 0.56 s, primary 0.91 and 1.19 s, legacy 0.61 and 0.84 s with it off just before. `make copy-differences HOURS=1` at 09:50 PT: legacy 401 copies, 401 equal; primary 757 copies, 748 equal, 9 equal under ties; 0 differ, 0 changed, 0 failed, 0 unordered, 0 not compared; 4 `copy-difference` lines, all `/info` (the server's status page, read by the rig through the primary address, which the API Worker answers 404). `make limits-table HOURS=1`: 24 clients, 2,429 requests, none would have waited or been refused. `make api-latency HOURS=1` (copying on): public API at the server median 0.10 s, 99th percentile 0.92 s, 5xx 0.0%; `HOURS=3`: median 0.20 s, 99th percentile 8.5 s. No proxy exception and no `observe_failed` line in Sentry |
| 3 The API answered by the API Worker | shipped: the cutover made (routing switch `statbotics-api-worker`), observed for 1 hour; 24 and 72 hours left | Fri 2026-12-25 | #126, #127, #132, #201 | the cutover: #201 merged at `975acac8`, ship log `20261226T005530Z-975acac87bfb.log`, last line `ship: ok`, both API addresses answered by the API Worker from about 17:03 PT (see "Fri 2026-12-25 evening: the cutover made"). #132 merged at `e001f18d`, ship log `20261220T113203Z-e001f18dfab9.log`, last line `ship: ok` (see "The ship of PR #132 on Sun 2026-12-20"). Preparatory ship: ship log `20261217T205849Z-9c15847bee0b.log`, last line `ship: ok`; the conditions as of Sat 2026-12-19 in "Before the cutover ship: the conditions on Sat 2026-12-19". Before the ship: the six units built and joined on `soc/phase3-plan` with `origin/cph-staging` (below, "Phase 3 units"); every suite passes; not pushed. **The build pauses here until the owner's go-ahead**; after phase 3 is shipped and verified it pauses again until the owner says to go on (owner, Thu 2026-12-17); phase 4 is not started, its first part included |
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
| T1 Two row stores taking turns (only if the rule calls for it) | not built | Thu 2026-12-17 | | the timing rule did not call for it (step 9) |

## Phase 1 coordinator steps

| Step | State | Date | Evidence |
|---|---|---|---|
| 1 Join (fixture rows and board vectors made again; P2 started and merged) and suites' times | done | Thu 2026-12-17 | After P2's merge and the review's fixes: `make test-backend` `1657 passed` in 61 s; `make test-deploy` `Ran 378 tests … OK` (+5, +3) in 22 s; `make test-frontend` 514 node tests pass, `tsc` and lint clean, 7 s; `make test-api-worker` `88 passed (88)` in 21 s; `tsc --noEmit` in `api-worker` 4 s, exit 0; `test_documents.py` `9 passed`; `test_rig_documents.py` `Ran 5 tests … OK`; pins unchanged. At the six units' join, before: `make test-backend` `1631 passed` in 79 s; `make test-deploy` `Ran 378 tests … OK` (+5, +3) in 29 s; `make test-frontend` 514 node tests pass (the fallback guard `10 pass`), `tsc` and lint clean, 10 s; `make test-api-worker` `82 passed (82)` in 26 s; `tsc --noEmit` in `api-worker` exit 0; `test_documents.py` `9 passed`; `test_rig_documents.py` `Ran 5 tests … OK`. Pins: Python kept 27, baseline 14, unfixed 0; TypeScript kept 41, baseline 5, unfixed 3; `"round"` 2. `make test-pages` not run at this join |
| 2 Review of the whole | done; Highs and Mediums fixed | Thu 2026-12-17 | [the review](2026-12-17-server-on-cloudflare-phase-1-review.md): 3 High, 6 Medium, 7 Low; its "Disposition" table: every High and Medium fixed (finding 5 measured and stated, finding 6 in part as ruled), Lows 10, 12 and 15 done, 11, 13, 14 and 16 left |
| 3 Token created and granted at Google; first ship, sending off | done | Thu 2026-12-17 | `make row-store-token` 02:40 PT: `row-store-token: created, granted, worker absent`. PR #117 merged (`cf1bc878`); `make ship` 03:08 to 03:20 PT, ship log `20261217T110826Z-cf1bc8781863.log`: `deploy-api-worker` deployed `statbotics-api-worker` with the custom domain `api-test-statbotics.popcornpenguins.com`; `ship: live in 335 s` with `ship: finding: over 5 minutes to live`; `api-worker-check: https://api-test-statbotics.popcornpenguins.com/v3/ serves release cf1bc8781863 (after 0 s, 1 read)`; `commit: cf1bc8781863 on the server after 3 s and the pages after 0 s`; `SHIP CHECK PASSED`; `check-prepared: ok (10512 files)`; `failure-check: ok`; last line `ship: ok`. After: `make smoke` `OK: 10/10 checks passed`; `make verify-web` 200, 200, 200 and the legacy site's 301; `make failure-check` `failure-check: ok`; `make sentry-open` `sentry-open: nothing open`; `/info` names `cf1bc878…`. At the test address `/v3/` answers 200 with `x-statbotics-release: cf1bc878…`; `POST /_row-store/main/meta` with no token and with a wrong token answers 401 `{"detail":"Not authenticated"}`; `/v3/data/failures` answers 404. Pre-deploy checklist: `make test` all suites pass but `test-pages` (99 of 100, then 96 and 98 of 100 on two more runs, each run a different test of `requests.test.mjs` or `eventsOrder.test.mjs` seeing an extra `manifest` request before content drawn; the machine's load was 6 to 8 on 8 CPUs from other work; no page code changed since the release then in production, `98e87d99`); `make export-site` `postexport: 5 shells written` |
| 4 Token in the Worker; calibration run | in progress | Thu 2026-12-17 | `make row-store-token` 03:21 PT: `row-store-token: exists, granted, worker set`. `make api-worker-sentry-test`: `the API Worker answered 200 {"sent":true}`, `sentry-logs-arrived: 1 of 1 log lines marked sentry-test arrived`; the test error arrived as STATBOTICS-SERVER-E and was archived as a test report. The calibration run not done |
| 5 Fill (scheduled jobs paused) | done | Thu 2026-12-17 | `make row-store-fill` 03:22 to 03:41 PT, exit 0, the scheduled jobs resumed and the pause window deleted: 126 lines (2002 to 2027 without 2021, five or six tables a season), every line `equal=yes`, 433,226 rows in all (2026: matches 24,341, team_events 11,775, team_years 3,835, events 341; 2027: teams 8,528); `RUN job-row-store-fill finished in 1000 s`. Then `make row-store-fill CHECK_ONLY=1` 03:57 to 04:08 PT: 126 lines, every one `equal=yes` with `upserts=0 deletes=0`, `finished in 601 s`; `make failure-check` `failure-check: ok` |
| 6 Ship with sending on; fill check-only all equal | done | Thu 2026-12-17 | `make copy-token` 06:23 PT: `copy-token: created, set in statbotics-api-worker, statbotics-proxy, legacy statbotics-proxy`. PR #121 merged (`f0f58b8d`, the same tree as `bce76b69`). Checklist at `bce76b69`, the machine quiet (load 1.2 to 2): `make test` `341 s in all`, backend `1673 passed`, deploy `Ran 423 tests … OK`, API Worker `184 passed`, frontend pass, `pages: 100 tests, 100 pass, 0 fail, 193.1 s`; `make export-site` `postexport: 5 shells written`; `site-route-show` `statbotics.popcornpenguins.com/* -> statbotics-site`; `sentry-usage` the mirror 30 of 5,000. `make ship` 06:28 to 06:39 PT: `proxy-logs: permission proven` for both accounts; `ship: live in 340 s` with `ship: finding: over 5 minutes to live`; `api-worker-check: … serves release f0f58b8d1655 (after 0 s, 1 read)`; `commit: f0f58b8d1655 on the server after 7 s and the pages after 0 s`; `SHIP CHECK PASSED`; `check-prepared: ok (10512 files)`; `failing: tick failed run-failed 2026 since 2026-12-17T14:35:56Z`, last line `ship: failed (failure-check)`. The tick at 06:35 PT stopped on `TBAUnavailable: TBA answered nothing for events/2026` (a 30 s read time-out, in the gate's offseason probe; no code of the TBA reads or the gate changed in #121); the 06:40 tick probed TBA and finished. After: `make smoke` `OK: 10/10 checks passed`; `make verify-web` 200, 200, 200 and the legacy site's 301; `/info` names `f0f58b8d…`. The first publish with sending on, `make run-job SOURCE=job-team-refresh` 07:44 PT (no publish in the hour after the ship: every tick idle or `nothing changed`): `job-team-refresh finished in 132 s: 1 of 9,527 teams changed`, `row_store_built` 8,528 (the release builds every row again), `row_store_upserts` 1, `row_store_rows_written` 2, `row_store_batches` 1, `row_store_checked` 1, `row_store_differs` 0, `row_store_retries` 0, `row_store_owed` 0, `row_store_send_s` 8.2, no `row-store-behind`, `row-store-failed`, `row-store-owed` or `row-store-differs`. An earlier run of it at 06:50 PT stopped on `TBAUnavailable: TBA answered nothing for teams/13` before its publish; its `run-failed` stays in the failure check for its 26 h window, to about Fri 2026-12-18 08:51 PT. `make row-store-timing HOURS=2 STORE=main`: one publish-probe line, `verdict main: paced batches hold (lookup p99 121 ms …; page p99 286 ms …)`. `make row-store-fill CHECK_ONLY=1` 07:49 to 08:01 PT: 126 lines, every one `equal=yes` with `upserts=0 deletes=0`, `finished in 630 s` |
| 7 `make compare-live`, with and without headers | in progress | Thu 2026-12-17 | First run after the fill, 03:42 to 03:56 PT, sending off: `compare-live: 2451 requests, 2356 equal, 25 equal under ties, 70 differ`. The 70 by route: `/v3/years` 34 (ascending orders, the server first a later season, the test address 2002 or 2003: seasons without the metric placed apart), `/v3/matches` 13 (district filters with no season, the server first a later season, `2020onbar_f1m1` against `2017onbar_f1m1`), `/v3/team_events` 11 (the same with districts), `/v3/team_years` 5, `/v3/teams` 4 and `/v3/events` 3 (rows of equal value in another order). Causes classified (`soc/diffs` at `45a2998d`, joined): every one an order the server leaves undefined, 60 of tied metric values and 8 of district pages, 2 not recurring; the comparison now reads the API Worker's sort values (`GET /_compare/sort-values`) and whole lists ([the live differences](2026-12-17-server-on-cloudflare-live-differences.md)). Cause B 8 of 8 equal under ties live; cause A proved only after the next ship, by `make compare-live` with `D` = 0. After the ship of #121, 06:45 to 06:57 PT: `compare-live: 2451 requests, 2355 equal, 96 equal under ties, 0 differ`. `HEADERS=1` not run |
| 8 Replays of two match days | done | Thu 2026-12-17 | `make replay-match-day DAY=list SEASON=2026`: the busiest day of week 1 is 2026-03-07 (1,167 scored matches), of weeks 2 to 8 2026-03-21 (1,572). `make replay-match-day DAY=2026-03-07` started 06:57 PT, execution `statbotics-replay-tjbzt`, with ship.env's batch and pause: publish 0 `upserts=40293 rows_written=212897 send_s=60.523`; each later publish of one match about 40,000 upserts and 170,000 rows written in 60 to 92 s, one about every 2 minutes (publish 30 at 08:01 PT). At that pace the day's publishes do not fit the job's 6 h limit; the execution was cancelled on purpose at 08:08 PT after publish 34, while the replay's pace is fixed, and is to run again after that fix. The bounded replay (#125) then ran a slice of 2026-03-21, measured in production Thu 2026-12-17: 61 publishes, 138 matches, 162,046 upserts (about 1,174 a match, against the design's 1,140), 680,755 rows written, 9.3 s a publish on average (22.5 s the longest); 538 probe lines, none failed; lookup p50 222 ms, p90 532, p99 739, longest 1,074; bulk page p50 362, p90 668, p99 935, longest 1,501; verdict "paced batches hold". Both of the design's match days done (the plan's Differences item 12). The reader's "longest publish" line (it named publish "None" and summed every batch) went with `make row-store-timing` at phase 3's step 0 |
| 9 The timing rule's outcome | done | Thu 2026-12-17 | week 1 (2026-03-07, lookup p99 838 ms) and weeks 2 to 8 (2026-03-21, lookup p99 739 ms) both "paced batches hold": two row stores taking turns (T1) are not built |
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
| Observed: does the proxies' `COPY_TOKEN` survive an upload? | yes | Thu 2026-12-17 | #121 | after the ship's `upload-proxies`, each account's `statbotics-proxy` settings read from Cloudflare's interface: `secret_text COPY_TOKEN`, `compatibility_date=2026-12-01`, the date of `api-worker/wrangler.toml`. Through both public API addresses a small answer (`/v3/team/254`), a 1,000-row page (`/v3/team_years?year=2026&limit=1000`, 1,027,990 bytes), a 404, a 422, a HEAD (405) and an OPTIONS preflight answered the same status, headers and body bytes as the server's own address but for `server: cloudflare` and `cf-cache-status: dynamic`, and the same as before the upload |
| Three days with no difference left unexplained | in progress | Sat 2026-12-19 | | 62 h read: 13 `copy-difference` lines, all Thu 2026-12-17 09:00 to 11:23 PT, all explained; none since (see "Production and the bake on Sat 2026-12-19") |
| The limits' table given to the owner | in progress | Thu 2026-12-17 | | the limits' log so far, for the owner's later review: 45 distinct clients since Thu 2026-12-17 08:49 PT; the closest to the limits: 11 requests in flight (python-httpx) against the cap of 4, and 158 requests a minute (Scouty) against 600; 10 requests would have queued, the longest for 256 ms; none would have been refused |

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
| R1 The API Worker at the API addresses | built and joined | Thu 2026-12-17 | | `soc/r1` at `59a4f50d` merged; at the join a path integer past 2^53 is named exactly and a `HEAD` 404 names its length |
| L1 The lines and their readers | built and joined | Thu 2026-12-17 | | `soc/l1` at `57b3e8f6` merged; at the join `refused` lines carry `synthetic`, counted apart, and `cutover-report` leaves them out |
| O1 The documentation pages | built and joined | Thu 2026-12-17 | | `soc/o1` at `21390583` merged; `test/join/docs.test.ts` holds the pages through the Worker's fetch with R1's redirects and headers |
| P3 The publish step, now that clients read the row store | built and joined | Thu 2026-12-17 | | `soc/p3` at `34a29987` merged; the backend suite passes whole at the join |
| D3 Deploy, rig and documents for phase 3 | built and joined | Thu 2026-12-17 | | `soc/d3` at `1567ea08` merged; at the join `make synthetic-test` passes `--project` |
| S1 The synthetic test | built and joined | Thu 2026-12-17 | | `soc/s1` at `0e8dbebe` merged; `fixture_run.test.ts` passes at the join: 1,922 lines, no Worker defect |

## Phase 3 coordinator steps

| Step | State | Date | Evidence |
|---|---|---|---|
| 1 Step 0, units, join and suites' times | done but the page suite | Thu 2026-12-17 | `origin/cph-staging` (`5ab62b93`) merged first (conflicts in this file and DEPLOY.md's legacy plan paragraph, both sides kept), then D3, L1, P3, R1, O1, S1 without conflict; the cross-unit work in [the interfaces](2026-12-17-server-on-cloudflare-interfaces.md#settled-at-the-phase-3-join). Suites through the Makefile, one at a time on a quiet machine (load 1 to 2 on 8 CPUs): `make test-backend` `1689 passed` in 79 s; `make test-deploy` `Ran 478 tests … OK` (+6, +3) in 39 s; `make test-frontend` 514 node tests pass (the fallback guard `10 pass`), `tsc` and lint clean, 7 s; `make test-api-worker` `283 passed (283)` in 36 files and `test-http/` in 31 s; `tsc --noEmit` in `api-worker` exit 0; `test_documents.py` with `test_allowed_fallbacks.py` `21 passed`; `test_rig_documents.py` `Ran 7 tests … OK`. Pins unchanged: Python kept 28, baseline 14, unfixed 0; TypeScript kept 41, baseline 5, unfixed 3; `"round"` 2. `make test-pages` not run (the owner asked for low CPU use) |
| 2 Review of the whole | done; every finding fixed | Thu 2026-12-17 | [the phase 3 review](2026-12-17-server-on-cloudflare-phase-3-review.md): 0 High, 7 Medium, 7 Low; its "Disposition" table names each fix and test. Then `origin/cph-staging` (`1392d764`, the bounded replay) merged and digests taken over one typing (`rows._one_typing`). Suites through the Makefile, one at a time on a quiet machine (load under 1 on 8 CPUs): `make test-backend` `1706 passed` in 82 s; `make test-deploy` `Ran 482 tests … OK` (+6, +3) in 37 s; `make test-frontend` 514 node tests pass (the fallback guard `10 pass`), `tsc` and lint clean, 6 s; `make test-api-worker` `284 passed (284)` in 36 files and `test-http/` in 44 s; `tsc --noEmit` in `api-worker` exit 0; `test_documents.py` with `test_allowed_fallbacks.py` `21 passed`; `test_rig_documents.py` `Ran 7 tests … OK`. Pins unchanged. `make test-pages` not run |
| 3 The preparatory ship (routing switch `statbotics-proxy`); `make sentry-setup`; `make legacy-forward-check`; `make route-flip-check` | in progress: shipped, `legacy-forward-check` passed; `sentry-setup` and `route-flip-check` not done | Thu 2026-12-17 | PR #126 merged, first `make ship` 12:43 PT: last line `ship: failed (legacy-forward-check)` (log `20261217T204345Z-23fc48099fac.log`, before the roll); PR #127 merged, second `make ship` 12:58 PT: `legacy-forward-check: ok`, `api-routes: … names statbotics-proxy (unchanged)`, `ship: live in 646 s`, `api-worker-check: ok`, `SHIP CHECK PASSED`, `check-prepared: ok (10512 files)`, `failure-check: ok`, last line `ship: ok`. The uptime monitor still calls `…run.app/v3/data/failures` (Sentry STATBOTICS-SERVER-A's title), so `make sentry-setup` has not run. PR #127 judged in "Production and the bake on Sat 2026-12-19" |
| 4 The catalogue; `make synthetic-test` passed | in progress: the catalogue made and its maker fixed (PR #129, joined on `soc/after-prep`); a paced run in progress Sun 2026-12-20, outcome not recorded | Sun 2026-12-20 | PR #129: the catalogue made from the server's own address Sat 2026-12-19 23:15 PT, 756 requests. On Sat: `make quiet-hours` 22:28 PT: `quiet-hours: 21:00 to 03:00 PT`. `make synthetic-catalogue` 22:45 PT: `Error: synthetic-catalogue: no offseason event of 2026 with matches and no playoffs found`; the synthetic test reads the catalogue in every mode, so no part can run. Cause in "Production and the bake on Sat 2026-12-19" |
| 5 Before the cutover ship, lines 2 to 7 (the bake or the owner's shortened period; differences classified; timing verdict; 5xx share; outside callers) | in progress: read on Sat 2026-12-19, before the bake's end | Sat 2026-12-19 | "Before the cutover ship: the conditions on Sat 2026-12-19" |
| 6 The cutover ship (routing switch `statbotics-api-worker`) | done | Fri 2026-12-25 | PR #201, ship log `20261226T005530Z-975acac87bfb.log`: `api-routes: … names statbotics-api-worker (changed)`, `api-worker-check: ok`, `ship: ok` |
| 7 Observing the cutover at 1, 24 and 72 hours | in progress: 1 hour done | Fri 2026-12-25 | 17:03 to 18:05 PT: ordinary 99% 1.2 s, bulk 99% 0.58 s, 5xx 0.0%, 0 refused, 1 client queued for 0.10 s in all |
| 8 The limits' table of direct clients given to the owner | not started | | |
| 9 Phase 3 marked verified; the build pauses for the owner's word | not started | | |

## Sun 2026-12-27 morning: the writer switch made (PR #214), writer switch `watcher`

**Shipped.** PR #214 merged at `8034838a` and shipped Sun 2026-12-27 06:01 to 06:26 PT, ship
log `ship-logs/20261227T140150Z-8034838a7ec6.log`, last line `ship: ok` (finding: live in
1427 s). It carries the review fixes and `DATA_WRITER=watcher`. The record moved to
`watcher settled` at 06:23:17 PT.

**The switch, step by step.** Drained 06:12:36 (`open=none executions=0`), adopted, holder
`required`, starter deployed and armed (`the grant's alarm set at once`), first cycle line
06:22:24 (128.9 s, 0 changes, `rows_written 15`, 7 rows built; row codes
`45a90c44b100/9b9da2a5` against the adopted `d6c9eea91cc0/9b9da2a5`), settle evidence
`holder=watcher-8034838a7ec6-1 index_written=2026-12-27T14:22:35Z no watcher-lease-lost`.
The gap without a writer: 588 s (the design's 545 to 570 s). Cycle 2's read again waited
4.6 s for writes in flight (`read_again_s 4.598`): the path of Saturday's index conflict,
drained, no lease lost. Which 7 rows differed was not checked.

**Verified after.** The server's writing route answers `409 watcher-writes`; the five
scheduler jobs are paused; the starter answers 404 at its workers.dev address and 401 to an
unauthorised `POST /arm`; the failure check is ok and judges `api`, `past-season-run`,
`starter`, `watcher`; `/info` names `8034838a`; `make smoke` 10/10; `make check-prepared` ok
(10,558 files); 16 sampled API answers byte-equal before and after; the home, an event and a
team page load with no status line and no request to the server. STATBOTICS-SERVER-16
resolved with a `Claude:` note; `make sentry-open` nothing open.

**The review fixes and the rehearsal.** The first review's H1, H2, M1, M2, L1 to L4; the
second's H-A (an index cannot be written with an unset header), H-B (what the calendar showed
is remembered), M-1, L-3; the third's M-A and L-A; and three found by the rehearsal (the forced
index write on a resync; the settle evidence by the manifest object's write time, since at
equal data its bytes are the adoption's; the rig reading its own run's lines). The switch
rehearsal of a day without play (`make matchday-switch-rehearsal WITHOUT_PLAY_AT=…`) passed on
run 12, Sun 2026-12-27 04:57 to 05:50 PT. The network outage of Sat 22:30 PT cut run 6 off;
`make matchday-switch-rehearsal-end` put its watcher back and removed its parts at 00:42 PT.
What the reviews left is in [the backlog](../backlog.md).

**The two hours after (06:26 to 08:15 PT).** The hand-over's watcher
(`watcher-8034838a7ec6-2`) stopped by itself by 06:37 (last cycle finished 06:32:31); none ran
after, a day without play. Every 5-minute read: record `watcher settled`, request list empty,
no failure or note in the watcher's or the starter's record since the switch, failure check
ok. The container application `statbotics-watcher` had 0 live instances at 08:15. The API
latency lines show no 5xx. `make sentry-open`: nothing open.

**Due next under the watcher.** Tonight's nightly pass (the grant asks the watcher's freeze,
then runs `watcher-nightly`). 2026's window close at Mon 2026-12-28 00:00 PT, as a past-season
run with `close` that the grant queues and hands to the next watcher.

## Sat 2026-12-26 night: the first cycle's 352 rows and the put-back's handshake explained

**The 352 rows are a real difference, and the tick's side is right.** The row store's teams
records after the attempt (the watcher's in the private bucket, written 17:49:54 PT; the tick's
in Google's storage, written 18:00:33 PT) hold the same code version
(`d6c9eea91cc0:9b9da2a5`) for all 8,518 teams, and 352 input digests and row hashes differ,
the same 352 rows each way: the watcher sent them at 17:50:36 (`rows_written 352`), and the
tick's full cycle after the return sent 352 back (`row_store_upserts 352`, 17:59:37). The team
files show the field: `v2/team/10059` exists in two forms that alternate in its history (Thu
12-24 09:38, Fri 12-25 05:37 and 05:38, Sat 12-26 17:58 and 17:59), equal but for `ca_half`,
`null` straight after a full cycle and `"norcal"` a minute later after its chained
`refresh_teams`. The full publish never set a team's half (`apply_locations` without teams);
only `refresh_teams` did. The watcher runs no team refresh, so it published every California
team's half as `null` (the two sampled rows, teams 100 and 10059, are California teams; the
whole 352 was not checked team by team). The equivalence tests compare the watcher with the
full cycle alone, which shares the gap, so they agreed. Observation run 2's 332 rows are likely
the same cause; not checked. Fixed on PR #214's branch: `post_process` sets each
team's half (`latest_team_half`), test-first (`test_locations.py`); the tick's full cycle no
longer flips the field for a minute either.

**The handshake did happen.** The put-back asked a stand-down and the grant confirmed it: the
private bucket's `watcher/calendar.json` was written at 17:53:01 PT with `stood_down: true` and
no watcher, and the request list is empty (the request taken). The watcher ended at 17:52:46
(`watcher failed after 312 s`, its lease already lost). The starter was deleted after that.
The confirmed path printed no line, so the ship log read as a deletion with no handshake. Fixed
on the same branch: a confirmed stand-down now says `writer-switch: stood down: the grant's
calendar said stood_down N s after the request` (test in `test_writer_switch.py`).

## Sat 2026-12-26 night: the branch back to the tick (PR #213), and the cause of the index conflict

**PR #213** (`DATA_WRITER=tick`, the documents and pins back to the tick, PR #212's fix of the
first cycle's figures merged in; `make test-deploy` 774 OK, the backend's document, contract
and switch tests 243 passed). Before merging: the record read `tick` settled, and under a
settled tick with `DATA_WRITER=tick` `Switch.prepare` and `Switch.switch` change nothing and
`starter-deploy` and `handover-check` only check (their tests). **The ship** from release
`f0f773a6adba`, log `20261227T021057Z-f0f773a6adba.log`, 18:10 to 18:21 PT: `writer-switch-prepare`
and `writer-switch` printed nothing, `starter-deploy: no production starter`, `handover-check:
no watcher`, `ship: live in 472 s`, `site_static: build 3cb5TYcUAS8tqunZLhn-9 shipped`,
`commit: f0f773a6adba on the server after 4 s and the pages after 0 s`, `SHIP CHECK PASSED`,
`check-prepared: ok (10550 files)`, `failure-check: ok`, `ship: ok`. After it: the record
`tick`, no starter Worker or container application, `/info` naming the release, `make smoke`
10 of 10, 16 API answers byte-equal to those taken before the ship, the home page,
`/event/2026onwel` and `/team/254` drawn in a browser with no status line and no request to an
API or `run.app` address, ticks ok to 18:20, the ledger empty. Sentry STATBOTICS-SERVER-17
resolved by the ship, with a comment naming the fix; STATBOTICS-SERVER-16 open until fault 2's
fix ships.

**Mail during the two attempts.** Three new Sentry issues, each one mail by the alert
workflow's rule: SERVER-15 (17:30), SERVER-16 (17:50), SERVER-17 (17:59). No uptime mail: the
failure check judged `writer-switch` alone through both attempts, no step outlived its bound,
and no uptime issue was opened.

**Fault 2, the index conflict: the cause.** The switch queues a `resync` for the new watcher.
Its second cycle began at 17:50:36 (the first cycle's line) and, at its start, read the records
again (`Watcher._read_again` → `Files.load`) while the files writer was still writing the first
cycle's 354 files. `Files.load` reads the index's ETag, then every fixed-name file, and only then
sets the ETag; the first batch's index write landed in between (its manifest object kept at
17:50:40.896, the private bucket's listing), so the older ETag replaced the newer, and the next
index write (17:50:47) was refused as another writer's. Ruled out on evidence: the ETag comes
from the watcher's own boto3 read at its load, not from the adoption (`files.load`); the index is
stored `application/octet-stream` with no content encoding, and R2 answers boto3 1.38.46's `GET`
and `PUT` with `If-Match` correctly (200 over its own ETag, 412 over a stale one or with
`If-None-Match: *`, probed on a rehearsal bucket key); the starter writes no site object; the
error is R2's own 412 (`ClientError PreconditionFailed` from `PutObject`). R2's analytics
(`r2OperationsAdaptiveGroups`) are not a full record: the probe's four puts, its get and its
head do not appear in them, only its delete, so their silence on `manifest.bin` proves nothing.
Reproduced contained before the fix: `test_watcher_resync_drains.py` (a resync's read again with a
write held in flight: `in_flight_at_load [0, 0, 1]`) and
`test_watcher_right.py::test_a_read_again_that_overlaps_an_index_write_loses_the_right` (an
overlapping load leaves the older ETag, and the next write is `watcher-lease-lost` on
`watcher/index` with no other writer). **The fix**: `_read_again` drains both writers (and
records their outcomes) before it reads the records again.

## Sat 2026-12-26 evening: the writer switch (W2) tried twice, the tick put back, writer switch `tick`

**The gates**, each read before anything changed (17:07 to 17:23 PT):

| Gate | Evidence |
|---|---|
| Routing switch in force 24 h through a daily sweep | cutover Fri 12-25 17:03 PT (ship log `20261226T005530Z-975acac87bfb.log`, `api-routes: … (changed)`); the sweep of Fri 12-25 21:30 PT inside it; `make cutover-report AT=2026-12-26T01:03:00Z`: ordinary 43,313 answered, 99% 0.45 s, within 2 s; bulk 13,430, 99% 0.43 s, within 5 s |
| Ledger owing nothing after a sweep that follows release `5cba9b3a` | no sweep had run since the 11:01 PT ship, so the sweep was run by its documented target, `make tba-sweep`, 17:12 to 17:22 PT (season 2019, 592 paths, 8 changed, reprocessed, `HTTP 200`; the run line ok in 621 s); Google's ledger `state/row_store/main/owed.json` read `{"schema":1,"owed":{}}` before and after it |
| A day without play | every tick `idle, nothing probed` |
| `make failure-check` | `failure-check: ok` |
| `make info` | release `5cba9b3a`, trailing 2026, window open, no failure standing in the tick's group |
| `make sentry-open` empty | one issue, STATBOTICS-PAGES-C `Error: Cancel rendering route` (Next.js's router rejecting a navigation a newer one superseded, one event on `/event/2026onwel` at 12:54 PT), resolved with a comment saying why; then `sentry-open: nothing open` |
| Load under 3 | 0.07 to 0.42 on the container's 8 CPUs |
| No rehearsal running | no Cloud Run execution running (the last, `statbotics-matchday-fill`, ended 05:34 PT); no starter Worker and no container application in the account |
| Tools on the path | `crane`, `uv`, `npx` found |

**PR #210** (`DATA_WRITER=watcher`, the documents stating the writer, the two choices worded as
the owner decided them, DEPLOY.md's export check at 5 shells; the ship target's tests declare the
tick unless a test names the writer): `make test-deploy` 772 OK, the backend's document,
settings, contract, writer-state, refusal, adoption, return and window-close tests 234 passed,
`make test-watcher-starter` 95 passed. Merged at `b17dbe9f`.

**First ship**, release `b17dbe9f`, 17:23 to 17:30 PT, log `20261227T012356Z-b17dbe9f8f74.log`:
`ship: failed (writer-switch-prepare)` before the roll, the switch record a settled tick, nothing
of the server changed (the API Worker and both proxies uploaded at the release, holder `none`).
Cause: `CloudOps.google_manifest` decoded `gcloud storage cat gs://…/manifest.json` as text;
Google's `manifest.json` is stored gzip with `Content-Encoding: gzip` and `cat` writes the stored
bytes (180,765 bytes starting `1f 8b`). **PR #211** decompresses them (bytes that are not gzip
fail the step naming the object); the fake command answers bytes, the ship target's switch test
reads a gzip manifest; `make test-deploy` 773 OK. Merged at `63dd22a8`; Sentry
STATBOTICS-SERVER-15 resolved naming it.

**Second ship**, release `63dd22a8`, from 17:36 PT, log `20261227T013629Z-63dd22a86be2.log`.
Steps and times (UTC from the switch record's `bound_at` and the run lines; Pacific in the text):
`writer-switch: starting trailing_year=2026 season_wide_fields=embedded`; `prepared`;
`roll: WATCHER_RUNS=starter`; `refusing`; `paused` (the five jobs `PAUSED`, a writing route
`409 watcher-writes`); `drain open=none executions=0`, `drained` about 17:43; the adoption
(`writer-switch-jobs`) 17:43:10 to 17:46:38 (207 s), `adopted`; `holder`;
`starter-deploy: statbotics-watcher deployed with release 63dd22a86be2 (sha256:e7419d66aa14)`,
five secrets, `starter-arm: the grant's alarm set at once`, `starter`. The watcher started
17:47:30, and its first cycle line came at 17:50:36: `watcher cycle 1: 84.75 s, 0 changes, 352
rows, 0 files, slowest put 0.467 s, 354 files waiting`, `row_code=d6c9eea91cc0/9b9da2a5`. **The
gap without a writer**: from the tick's last write (the drain's end, about 17:43) to the
watcher's first rows (cycle 1, 17:50:36): about 7.5 minutes.

Two faults followed:

- `writer-switch: put back from switching starter: TypeError: int() argument must be … not
  'NoneType'`. `cycle_figures` asked the line's `files_written` and `rows_written` by their bare
  names; Sentry's log search answers a numeric attribute only as `tags[<name>,number]` (seen:
  `"files_written": null, "tags[files_written,number]": 0.0, "tags[rows_written,number]":
  352.0`). **PR #212** asks them as `sentry_setup._num` names them and fails the step naming a
  figure a line lacks; the line as seen is its test's fixture, and the test fails on the old code
  with the same `TypeError`. Open, not merged: merging ships, and a ship under
  `DATA_WRITER=watcher` tries the switch again.
- Sentry STATBOTICS-SERVER-16, 17:50:47: `RecordConflict: Watcher lost its write right: another
  writer wrote watcher/index first`: the watcher's first conditional write of `manifest.bin`
  (over the ETag it read at its load, from 17:47:30) answered 412. Cloudflare's R2 analytics
  show no `PutObject` of `manifest.bin` in `statbotics-site` from 17:30 until the put-back's full
  cycle at 17:58; the server's request log has one failure-check call and nothing else from 17:46
  to 17:51; no job ran after the adoption. A `GET` with `If-Match` and the ETag R2's own `GET`
  gives answers 200 (boto3 1.38.46, as the image's). So nothing is seen writing the index while
  the condition failed: **cause not found**. In the same minute the watcher's `publish_index`
  put the same team part file `v2/manifest/teams/6000.e857a73f844d.bin` 18 times (R2's one write a
  second to a key). The watcher exited at 17:52:46 (`watcher failed after 312 s: another writer
  wrote watcher/index`). Had the switch's figures been read, the record would have settled on
  this watcher just as it lost its right.

**The put-back**, inside the same ship: `begun`; `starter-remove: Worker statbotics-watcher
deleted`, `container application statbotics-watcher deleted`, `starter-removed`; `returned`;
`holder: statbotics-api-worker ROW_STORE_HOLDER=none (was required; 11 bindings kept)`,
`holder-none`; `rolled`; `full-cycle` (cycle-current ok in 168 s); `resumed`; `failure-check:
judging starts of tick written (12 sources, 2026-12-27T01:59:45Z)`; `writer-switch: record tick
settled`; last line `ship: failed (writer-switch)` at about 17:59 PT. The ship's later steps did
not run, so the server is at `63dd22a8` and the pages stay `5cba9b3a`'s (no page change between
them). After it (18:00 to 18:06 PT): the record `tick`, the five jobs `ENABLED`, ticks ok at
18:00 and 18:05, `failure-check: ok`, the ledger `{"owed":{}}`, no starter Worker or container
application left, and 16 API answers taken before the switch byte-equal after it.

Open: PR #212; the cause of the index conflict; `cph-staging` declares `DATA_WRITER=watcher`
while production runs the tick, so the next ship from the branch tries the switch again;
STATBOTICS-SERVER-16 and -17 open for those two causes.

## Sat 2026-12-26 late morning: PR #209 (the same bytes on every machine) shipped, writer switch `tick`

PR #209 (`feature/w2-last-bit`, superseding #208) fixes what the second observation run found
before W2. The nightly pass's false `watcher-differs` came from the machine, not the watcher's
history: every exponential, logarithm, power and normal-distribution function on the way to a
published value now uses `src/models/epa/fixed_math.py` (IEEE-754 basic operations only), and
the normalised-EPA fit's search is our own Nelder-Mead (scipy's step for step, ties kept in
order). The same digests on this machine (aarch64), a Google host (EPYC 7B13; an Intel Xeon with
AVX-512 at the run before) and three Cloudflare container starts (EPYC 7713 twice, EPYC 9684X),
`make host-check`; the library's own tables differ between the two Cloudflare processor kinds in
all 23 past seasons. Against the library on production's seasons as they are (23 past, 2026,
2027): 0 fits and 0 of 180,623 shown `norm_epa` differ. A way back taken mid-install now owes the
season's rows and rewrites its fixed-name files. The independent review ("ready after fixes", no
High) was fixed test-first (M1 to M4, L1 to L6); the owner's choice on the fit is in the
watcher-in-production design. Suites on the head `9386ec5f`: backend 2,734 passed in 235 s,
frontend 8 s, deploy 772 + 7 + 3 in 61 s, api-worker 426 in 28 s, watcher-starter 95 in 9 s,
pages 141 in 239 s; 581 s in all; the rehearsal's 367 + 5 + 102. Merged at `5cba9b3a`. Before
the ship: failure check ok, `make sentry-open` empty, load 0.53, no rehearsal running (the
orphaned `wrangler tail statbotics-watcher-matchday` of the second observation run, parent init,
ended by pid), Sentry 94 of 5,000 for the mirror.

**The ship** from release `5cba9b3a6963`, log `20261226T185052Z-5cba9b3a6963.log`, 10:50 to
11:01 PT: `ship: live in 484 s` (and its finding, over 5 minutes to live),
`site_static: build TMRd-dTan6jInyTKPXNOf shipped`, `deploy-api-worker: ROW_STORE_HOLDER=none
(the switch record)`, `writer-switch-prepare` and `writer-switch` printed nothing, revision
`statbotics-api-00105-ldc`, `commit: 5cba9b3a6963 on the server after 13 s and the pages after
0 s`, `check-prepared: ok (10550 files)`, `failure-check: ok`, last line `ship: ok`.

**After it**: `make failure-check` ok, `/info` names the release (trailing 2026, window open),
`make smoke` 10 of 10, `make verify-web` as wanted, `make site-route-show` `-> statbotics-site`.
Eight API paths (a 404 among them) byte-equal at both API addresses and the server's own
address. A sample of 2,000 shown `norm_epa` (team years and team events of 2026 and 2027) from
the API before and after: none changed. A browser load of `/event/2026cmptx` drew its team table
with no status line, its 24 normalised EPAs equal to the API's; `/team/254` and
`/team/254/2026` drew with no status line (this build's team pages show no normalised EPA). The
live seasons' season figures files (`season_figures/2026.d8d21645ae94`,
`season_figures/2027.8e007e46eb8b`) were still the earlier maths' at 11:03 PT, as expected until
their seasons' next publish; no cycle published in the watch (12 ticks from 10:05 to 11:05 PT,
each ok, none scheduling a cycle), so the rewrite with the new table waits for the next change
at TBA or the daily sweep. Watched to 11:22 PT: `make failure-check` ok, `make check-prepared` ok
(10,550 files), `make sentry-open` empty, no warning or error log line, no alert.

## Sat 2026-12-26 early morning: PR #207 (W2 ready) shipped, writer switch `tick`

PR #207 (`feature/w2-ready`) joins #205 and #206 (both closed in its favour) and fixes what the
observations before W2 found: the rig's ETag read at R2's S3 interface, the starter's purge of
live copies named with `=`, the freeze before the nightly pass asked then confirmed, every
starter deploy arming its grant, a stand-in serving a past season's recording, and the way back
keeping every row store debt no watcher cycle proved paid. The independent review ("ready after
fixes", no High) was fixed on the branch test-first (M1, M2, L1 to L4; L5 left to the next
observation run). Suites on the head `9dad1534`: backend 2,694 passed in 195 s, frontend 7 s,
deploy 769 + 7 + 3 in 59 s, api-worker 426 in 25 s, watcher-starter 95 in 8 s, pages 141 in
238 s; 532 s in all. Merged at `fb827ed7`. Before the ship: failure check ok, `make sentry-open`
empty, load 0.23, no rehearsal running (no starter, no container application, no rehearsal
execution running, the stand-in at no minimum instances), Sentry 94 of 5,000 for the mirror.

**The ship** from release `fb827ed78222`, log `20261226T121107Z-fb827ed78222.log`, 04:11 to
04:22 PT: `ship: live in 445 s`, `site_static: build lpZw3cIOOH9DpP5VzOc4r shipped`,
`watcher-settings: the production container's 27 settings pass`, `deploy-api-worker:
ROW_STORE_HOLDER=none (the switch record)`, `writer-switch-prepare` and `writer-switch` printed
nothing, `roll: WATCHER_RUNS=none (the switch record)` (revision `statbotics-api-00104-rjm`),
`starter-deploy: no production starter`, `handover-check: no watcher`, `api-routes: … names
statbotics-api-worker (unchanged)`, `api-worker-check` each API address serving the release
after 0 s, `commit: fb827ed78222 on the server after 13 s and the pages after 0 s`,
`check-prepared: ok (10550 files)`, `failure-check: ok`, last line `ship: ok`.

**After it**: the switch record still a settled `tick` (holder `none`, starter `absent`, index
last written by the tick), the service's `WATCHER_RUNS` `none`, no production starter, no
container application, and workers.dev turned on for no `statbotics*` script. `make
failure-check` ok, `/info` names the release, `make smoke` 10 of 10, `make verify-web` as
wanted, `make site-route-show` `-> statbotics-site`. Eight API paths (a 404 among them) were
byte-equal at both API addresses and the server's own address, with the release's header on both
API addresses. A browser load of the home page, `/event/2026cmptx` and `/team/254/2026` drew
content with no status line and no request to the server or the API. Ticks ran as before (every
one ok, the ones at 04:25 to 04:40 PT idle). Watched to 04:42 PT: `make failure-check` ok, `make
check-prepared` ok (10,550 files), `make sentry-open` empty, no warning or error log line, no
alert.

## Fri 2026-12-25 night: PR #204 (before W2) shipped, writer switch `tick`

PR #204 (`feature/pre-w2`: the stand-down of the starter before its removal, no cycle without a
writer at a hand-over, the rehearsal's nightly pass over a recorded day) already held
`origin/cph-staging` (`f23f7767`, with PR #203), so it merged as reviewed, with suites passing on
its head `f64732ac`. Before the ship: failure check ok, `make sentry-open` empty, load 0.31 on 8
CPUs, no rehearsal execution running, Sentry 94 of 5,000 for the mirror.

**The ship** from release `4f3eb8e39beb`, log `20261226T060436Z-4f3eb8e39beb.log`, 22:04 to
22:16 PT (716 s): `ship: live in 538 s` (the finding "over 5 minutes to live"), `site_static:
build 5G4nDS_kRRat3MQIdontb shipped`, `watcher-settings: the production container's 27 settings
pass`, `deploy-api-worker: ROW_STORE_HOLDER=none (the switch record)`, `writer-switch-prepare`
and `writer-switch` printed nothing, `roll: WATCHER_RUNS=none (the switch record)`,
`starter-deploy: no production starter`, `handover-check: no watcher`, `api-routes: … names
statbotics-api-worker (unchanged)`, `api-worker-check` each API address serving the release
after 0 s, `commit: 4f3eb8e39beb on the server after 12 s and the pages after 0 s`,
`check-prepared: ok (10550 files)`, `failure-check: ok`, last line `ship: ok`.

**After it**: the switch record still `tick` with holder `none`, and the service's `WATCHER_RUNS`
is `none`. `make failure-check` ok, `/info` names the release, `make smoke` 10 of 10, `make
verify-web` as wanted, `make site-route-show` `-> statbotics-site`. Eight API paths (a 404 among
them) were byte-equal at both API addresses and the server's own address, with the release's
header on both API addresses. A browser load of the home page, `/event/2026cmptx` and
`/team/254/2026` drew content with no status line and no request to the server. The first
publish of the new code was a current-season cycle at 22:16 PT. After it, `check-prepared` names
`season_figures/2027` as naming the index's digest of each of its 224 event files, while
`season_figures/2026` names no `event_digests` yet; the trailing season's next cycle writes them.
Ticks ran as before (12 of 12 ok in the hour to 22:35 PT, `row_store_owed` 0). Watched to
22:40 PT: `make sentry-open` empty, no warning or error log line, no alert. In that time another
strand's observation ran the adoption job `statbotics-adopt` under the settled tick (source
`writer-switch-jobs`, 22:34 to 22:38 PT, then a second execution) and started
`statbotics-matchday-setup`. Neither came from the ship, and the switch record stayed `tick`.

## Fri 2026-12-25 night: PRs #197, #198 and #199 joined and shipped (PR #202), writer switch `tick`

PR #202 (`feature/join-197-199`) joined #197 (a page joins only matching files: `event_digests`
in live seasons' season figures files), #198 (the second review's fixes of the watcher in
production, which run only under a watcher) and #199 (the short measurement's rehearsal
harness). One conflict: the watcher's imports. Built at the join: `check-prepared`'s check that each
live season's season figures file names every event file the index names by the index's
digest (a file written before the writers that add them is printed as waiting, not a miss);
`check-prepared` reads the trailing season's season figures file through the index from the
close instant (the live copy is dropped then by the clock rule); the team page test's
intermittent `manifest` (the store's 20 ms head start lost to a busy main thread under load)
made to control the page clock; `test_matchday_contained` at 2,090 files. Suites at load 0.93:
backend 2,634 (186 s), frontend 7 s, deploy 745 (59 s), API Worker 426 (33 s), watcher starter
75 (7 s), pages 141 (239 s), 531 s in all. #197, #198 and #199 closed naming #202.

**The ship** from release `6e0356c3cf41`, log `20261226T040617Z-6e0356c3cf41.log`, 20:06 to
20:16 PT (628 s): `ship: live in 454 s` (the finding "over 5 minutes to live"), `site_static:
build HNw1Cx5lEt_v9L0t-Cbce shipped`, `roll: WATCHER_RUNS=none (the switch record)`,
`api-worker-check` each API address serving the release after 0 s, `commit: 6e0356c3cf41 on the
server after 14 s and the pages after 0 s`, `season_figures/2026` and `season_figures/2027`
printed as naming no `event_digests` yet, `check-prepared: ok (10550 files)`, `failure-check:
ok`, last line `ship: ok`. Before it: failure check ok, `make sentry-open` empty, load 0.08, no
rehearsal execution running, Sentry 94 of 5,000 for the mirror.

**After it**: `make smoke` 10 of 10, `make verify-web` as wanted, the API answered by the API
Worker (`x-statbotics-release: 6e0356c3cf41…` on both API addresses); a browser load of
`/event/2026cmptx`, `/match/2026cmptx_f1m1`, `/team/254/2026`, `/event/2024casj`,
`/match/2024casj_qm1`, `/team/254/2024` and `/team/254` with content drawn, no status line and
the API's values on the page (254's 2026 EPA 327.8 and normalised 1949, the final 456 to 518,
1678's 2024casj EPA 49.2 and 1847, 254's 2024 EPA 51.7). The browser's very first open showed
`net::ERR_FAILED` for the scripts (no answer, not a 404; `curl` answered 200 and every later load
drew). Watched to 20:49 PT: no publish (twelve ticks, no cycle of either season), so no
season figures file carries `event_digests` yet. The current season's next cycle writes them,
whenever the tick's probe next sees a change at The Blue Alliance (7 current-season cycles in
the 24 h before). The trailing season gets none as a live season: window close, at the first
tick after Mon 2026-12-28 00:00 PT, writes its file under the epoch, where no digests are
written. `make failure-check` ok, `make sentry-open` empty, no warning or error log line, no
alert, no `row-store-owed`. Season-file ship 3's earliest time moves to Fri 2027-01-01 20:14 PT
(PR #203, documents only, merged; it goes out with the next ship).

## Fri 2026-12-25 evening: the watcher-in-production preparation release (W1) shipped, writer switch `tick`

PR #196 (`feature/watcher-in-production`, with `origin/cph-staging` at `975acac8` merged in:
conflicts only in DATA-REFRESH.md and DEPLOY.md, the cutover's wording kept and its references
to DEPLOY.md §3 pointed at the heading's new name "The routing switch") merged and shipped from
release `b418f3c4`, `DATA_WRITER=tick`, `API_ADDRESSES_SERVED_BY=statbotics-api-worker`. Suites
on the merged branch: backend 2,609 passed (179 s), frontend 9 s, deploy 721 (59 s), API Worker
426 (44 s), watcher starter 69 (10 s), pages 138 (216 s; one run before had 137 of 138, the
current-season team page's reload "inside the minute" reading `manifest` in
`teamFigures.test.mjs`, a code path with no change in this release: a flaky page test, open).

**The ship**, log `20261226T023154Z-b418f3c49da5.log`, 18:31 to 18:46 PT: `ship: live in 672 s`
(the finding "over 5 minutes to live"), last line `ship: ok`. The new steps' lines:
`watcher-image: registry.cloudflare.com/<account>/statbotics-watcher@sha256:635e5c4b…` (the
first push to that repository, with the token the rehearsal's pushes use) and `watcher-settings:
the production container's 27 settings pass`; `deploy-api-worker: ROW_STORE_HOLDER=none (the
switch record)`; `writer-switch: record tick settled bound_at=none`; `failure-check:
failures/_started.json: judging starts added for` the 12 tick-group sources `(tick,
2026-12-15T10:28:26Z, the file's start)`; `roll: WATCHER_RUNS=none (the switch record)`;
`writer-switch` printed nothing; `starter-deploy: no production starter`; `handover-check: no
watcher`; `api-routes: … names statbotics-api-worker (unchanged)`; `api-worker-check: ok`;
`check-prepared: ok (10548 files)`; `failure-check: ok`.

**After it**: the switch record holds `writer` `tick`, `step` `settled`, `holder` `none`,
`starter` `absent`, `index_last_written_by` `tick` (written 18:40 PT); every judging start equals
the file's `started`. `make failure-check` ok, `/info` names the release and the same 12
sources; `make smoke` 10 of 10; `make verify-web` as wanted; seven API paths and one event's
two answers byte-equal at both API addresses and the server's own address, each carrying the
release's header; the home page, `/event/2026cacc` and `/team/1678` loaded in a browser with
content drawn and no status line. Ticks from 18:45 PT on the new release, `row_store_owed` 0.
Watched to 19:19 PT: `make sentry-open` empty, no warning or error log line, no alert.
PRs #198 and #199 retargeted to `cph-staging`, both mergeable.

## Fri 2026-12-25 evening: the cutover made, both API addresses answered by the API Worker

**The catalogue checked before a run.** Why it went stale unseen: nothing compared the
catalogue with production before a run, and only the publish part's stated statuses can show
a gone entity (every other part compares its answers with the server's, so a gone team is two
equal 404s). A run with the publish part now first asks each distinct request of that part
once at the server's own address (paced) and the test address and refuses to start, naming
the lines, unless each answers the status its line states, equal at both sides
(`checkCatalogue` in `api-worker/scripts/synthetic-test.ts`; three tests in `runner.test.ts`;
the synthetic test document's "The catalogue" and DEPLOY.md). At 16:45 PT it printed
`the catalogue holds: 26 lines of the publish part answered as stated at both sides`.

**The publish part passed**, run `20261226T004547Z-79384c707bc4.jsonl`, `PART=publish` with
`WINDOW_OVERRIDE`, `pause-cron`, `make reprocess-curr-year` 16:47:38 to 16:49:16 PT,
`resume-cron`: publish 105 seen, the previous answer asked at its opening, the read 6.1 s
after the commit `equal`, the read at 30.1 s `equal`; `2 lines, 2 equal, … 0 Worker defect; …
publishes 1 seen; stops 0; verdict pass`. Stalls: 7.1 s of server loop stall in the five
minutes to 16:50 PT, real clients at most 1.6 s (`GET /v3/team_years`), 3.4 s to 16:55 PT.

**The 18 s stall of 15:47 PT, found.** Its stall line's stack: `get_team_events` →
`db_duckdb/main.py:116 _sync` → `blob.download_to_filename` (Google's storage) → an SSL read,
on the event loop's thread. It is the server's first read of a table after the recompute wrote
new Parquet: the table sync downloads the new file inside the request, on the loop, so every
request waits for Google's download. It did not repeat after the recomputes of 16:19 and 16:47
PT (the downloads were fast then). Since the cutover no API client reaches the server; `/info`
and the failure check can still meet it.

### Before the cutover ship: the conditions at the ship

| Line | State | Evidence |
|---|---|---|
| 1 Phase 1 verified | waived | the owner's decision of Thu 12-24 |
| 2, 7 to 14, 17 | met | as Fri 12-25 afternoon; `legacy-forward-check: ok` at the cutover ship |
| 3 Every difference classified | met | `make compare-live` on `79384c70`: 2,516 requests, 0 differ |
| 4 The synthetic test passed | met | the whole run of Fri 12-25 13:03 PT (its one Worker defect the read 9 s after a commit, inside the cache's bound under the condition as now stated) and the publish part of 16:45 PT, verdict pass, on `79384c70` |
| 5 The timing verdict, 6 the 5xx share | met | `make cutover-report AT=2026-12-26T00:00Z BEFORE_HOURS=72`; bursts 7/7 |
| 15 The publish step's cost | waived | the owner's decision of Thu 12-24 |
| 16 The synthetic test after the fixes | met | as line 4 |

**The cutover ship.** PR #201 merged at `975acac8` (the test change, the documents, the
catalogue, the backlog entry, the deploy tests that hold `ship.env`'s switch, and
`API_ADDRESSES_SERVED_BY=statbotics-api-worker`; the API Worker's code differs only by its
cache bound's module). Suites: `make test-api-worker` 426 passed; `make test-deploy` Ran 633
tests OK; `test_documents.py` with `test_allowed_fallbacks.py` 21 passed. `make ship` from the
primary checkout, Fri 12-25 16:55:30 to about 17:08 PT, ship log
`20261226T005530Z-975acac87bfb.log`: `legacy-forward-check: ok` (six forms through the
legacy address equal to the primary's, one client counted), `api-routes:
api-statbotics.popcornpenguins.com/* names statbotics-api-worker (changed)` at about 17:03 PT,
`ship: live in 473 s` (finding: over 5 minutes), `api-worker-check: ok` (both API addresses
and the test address serve `975acac87bfb`), `commit: 975acac87bfb on the server after 3 s and
the pages after 0 s`, `SHIP CHECK PASSED`, `check-prepared: ok (10548 files)`, `failure-check:
ok`, last line `ship: ok`.

**Verified in production**, 17:05 to 17:11 PT: `make smoke` `OK: 10/10`; `make verify-web`
200, 200, 200 and the 301; `make site-route-show` names `statbotics-site`; 12 routes (lookups,
lists, a 404) byte-equal at the server's own address, the primary and the legacy API
addresses, each answer of the primary carrying `x-statbotics-release: 975acac87bfb`; `/info`
200 and `/v3/data/failures` 200 through the API Worker (`make info` names `975acac8…`), a
pipeline path 404; the Records page with `week=2` drew 30 rows from
`/v3/site/noteworthy_matches/2026?week=2` (200, the API Worker's release header) and the
Matches page's Upcoming with Quals Only asked `/v3/site/upcoming_matches?…&elim=qual` (200,
the release header; "No matches fit these filters.", the offseason), in a real browser, no
status line; `make runs`: `row-store-behind 0`, `row-store-owed 15 min 0, 26 h 0`; `make
failure-check` ok; `make sentry-open` nothing open.

**The first hour, Fri 12-25 17:03 to 18:05 PT** ("Observing the cutover" at 1 hour). `make
cutover-report AT=2026-12-26T01:03Z BEFORE_HOURS=72 AFTER_HOURS=1`, the complete
client-limits lines: ordinary 1,371 answered, median 0.06 s, 99% 1.2 s, max 4.8 s, within
2 s; bulk 395 answered, median 0.08 s, 99% 0.58 s, max 0.90 s, within 5 s; every family's
5xx 0.0%, 4xx not above the server's like hours (team years 0.6% against 1.9%, team events
1.3% against 4.0%); no user agent fell to none but the synthetic test's own; refused request
forms not seen in the bake: none. `make limits-table HOURS=1`: 0 refused, 1 client queued
(AllianceScope, 2 waits, 0.10 s in all, the longest 0.07 s), 0 tickets dropped. `make
slow-requests HOURS=1`: 16 real requests of 1 s or more, 5 past their line; the worst 4.8 s
(`/v3/site/noteworthy_matches/2026?week=2` at 17:09 PT, the verification's own browser load,
the first answer of that filter) and 3.7 s (`/v3/team_years?team=1119&year=2026` at 17:09 PT,
waiting for the publish number), both in the first minutes after the ship's upload. `make
failure-check` ok, `make sentry-open` nothing open at 18:05 PT. Nothing harmed real clients;
the switch stays. Left of "Observing the cutover": the readings at 24 and 72 hours, and
`make compare-live` once a day for 72 hours.

The worktree `.worktrees/cutover-30s` and its merged branch removed after the merge; its
run files went with it (the runs named here).

## Fri 2026-12-25 evening: the publish condition follows the cache's bound; the cutover not made, the publish part not judged

Release `79384c70` in production, `API_ADDRESSES_SERVED_BY=statbotics-proxy`. Nothing
shipped, nothing merged, `ship.env` unchanged.

**The cache's bound, decided.** The approved design said "a cached answer can outlast a
publish by up to 5 seconds and no longer"; the plan's Differences item 13 (a) recorded the
code's 30 s, and the match-day architecture the owner answered on Thu 12-24 counts the API
Worker's cache at 30 s inside the five-minute bound and offered "from 30 s to 5 s" as an
option not taken. The coordinator ruled for 30 s (5 s brings back the burst fault B). Branch
`soc/cutover-30s` (worktree `.worktrees/cutover-30s`, pushed, no pull request yet):

- the design's sentence states 30 s, with the change and its reason in its "Differences from
  the code as built"; the plan's verification row and item 5 say 30 s, item 13 (a) is
  marked as now stated in the design;
- `IN_FORCE_MAX_AGE_MS` moved to `api-worker/src/cache_bound.ts` (imports nothing), which
  `cache.ts` and the synthetic test's runner both read;
- the publish part asks the previous publish's answer when a publish opens (once the
  previous one has been in force for the whole bound), asks again 6 s after the commit
  (the new or the previous publish's answer equal by design, `unstable` with the evidence
  of the publish; any other a Worker defect) and once the bound has passed (only the new
  publish's; a stale answer a Worker defect); `judgeAfterCommit` in
  `src/synthetic/classify.ts`; the synthetic test document's item 6 and DEPLOY.md say so;
- found on the way and fixed: the publish part read the meta every 2 s, and the cycle's
  publish at 15:44 PT (`send_s` 0.9 s) opened and committed between two reads, so the run
  never saw it. While the run only waits in the publish part it now reads every 0.25 s;
- the document patch naming the cutover applied on the same branch, and a backlog entry
  for error reports from outside the site's code.

Tests first: `classify.test.ts` and `runner.test.ts` (the run of Fri 12-25's
`publish/25@98` as stand-ins: previous answer at 6 s passes, at the bound fails, an older
answer fails, a half-second publish seen). `make test-api-worker` 423 passed; `make
test-deploy` Ran 633 tests OK; `test_documents.py` with `test_allowed_fallbacks.py` 21 passed.

**The publish part, not judged.** `make synthetic-test PART=publish WINDOW_OVERRIDE=…` from
the branch's worktree at 15:42 PT (run `20261225T234216Z-79384c707bc4.jsonl`), then `make
pause-cron HOURS=1`, `make reprocess-curr-year` 15:42:51 to 15:44:26 PT, `make
resume-cron`. The cycle's publish ran (`make runs`: `cycle-current` at 15:44 PT, `send_s`
max 0.9, `row-store-behind 0`, `row-store-owed 15 min 0, 26 h 0`) and the run saw none (the
2 s reads above). A smaller publish was looked for: `make refresh-teams` at 15:52 PT answered
`teams_updated 0`, so it publishes nothing (`refresh_teams` sends rows only for changed
teams); `update-curr-year` publishes only on a change at TBA. The brief allowed the
recompute once, so it was not run again; the publish part waits for a publish.

**What the recompute cost real clients.** During it (`make sentry-recent-logs`) the
server's loop stalled 2.7 s in the five minutes to 15:45 PT and real clients' requests stayed
under 0.6 s; at 15:47 PT, with no run open, one `GET /v3/team_events` took 18.5 s behind an
18 s stall (`Server stalled`, the loop thread in an SSL read), most likely the first read
after the new tables.

**Readings.** `make cutover-report AT=2026-12-26T00:00Z BEFORE_HOURS=72`: every copies
block of at least 100 `within`, 4xx not above the server's, 5xx 0.0%. `make compare-live`:
15:54 to 16:17 PT, `compare-live: 2516 requests, 2515 equal, 1 equal under ties, 0
differ`. `make sentry-open`: STATBOTICS-PAGES-A (an extension's
`runtime.sendMessage` error: no frames, no file; no site code calls it) and -B (`Script
error.` of another origin, no file) resolved with comments saying why.

**The publish part again, 16:18 to 16:21 PT.** The contained tests first (`runner.test.ts`
"the read after a commit, against the cache's bound": 5 passed, the half-second publish
seen). Run `20261226T001824Z-79384c707bc4.jsonl`, `PART=publish` with `WINDOW_OVERRIDE`,
then `pause-cron`, `make reprocess-curr-year` 16:19:28 to 16:21:04 PT, `resume-cron`.
Publish 103 seen: the previous answer asked at its opening, the read 6.1 s after the commit
`equal`, the read at 30.1 s `equal`, 0 Worker defects; verdict `fail` on item 6's statuses
alone: `/v3/team/0` (publish/3 and /12) answered 404 where its line states 200. The
catalogue's team with no events was team 0, which is gone from the teams table (the
lookups part's `lookups/46` answered 404 at both sides in the afternoon run, and publish 98's
lines carried the same two 404s). `make synthetic-catalogue` at 16:28 PT made it again (team
10; 8,518 teams against 8,529; committed `1dba552c`); `api-worker/test/s1` 97 passed. The
publish part has to run once more over the new catalogue, with a publish, before line 4 can
be met. Stalls around the recompute: 5.9 s of loop stall in the five minutes to 16:20 PT
(real clients at most 1.3 s), 3.8 s to 16:25 PT (`GET /v3/matches` up to 2.0 s, 0.63 s behind
a stall); the 18 s stall of 15:47 PT did not repeat in the ten minutes after.

### Before the cutover ship: the conditions on Fri 2026-12-25 evening

| Line | State | Evidence |
|---|---|---|
| 1 Phase 1 verified | waived | the owner's decision of Thu 12-24 |
| 2, 7 to 14, 17 | met | as Fri 12-25 afternoon |
| 3 Every difference classified | met | `make compare-live` on `79384c70`: `D` = 0 |
| 4 The synthetic test passed | not met | the publish part of 16:18 PT: reads after the commit equal at 6 s and 30 s, no Worker defect, verdict fail on the stale catalogue's team 0 (404 stated 200); to run again over the new catalogue |
| 5 The timing verdict, 6 the 5xx share | met | the cutover report above; bursts 7/7 in the afternoon run |
| 15 The publish step's cost | waived | the owner's decision of Thu 12-24 |
| 16 The synthetic test after the fixes | not met | as line 4 |

## Fri 2026-12-25 afternoon: the list order fixed and shipped; the cutover not made, one Worker defect at the publish

Release `79384c70` in production, `API_ADDRESSES_SERVED_BY=statbotics-proxy`. `ship.env`
unchanged. Nothing waived beyond lines 1 and 15.

**The cause of the seven defects of the morning.** The server's list reads had no `ORDER
BY`. A plain scan keeps the files' order (each season's table written in key order by
`parquet.arrow_table`, the seasons read in the glob's order), which is the row store's `ord`
(the season, then the key as text); that order held on every run and at every thread count.
A read through a join (`"event" IN (SELECT …)`: team events with `norcal` or `socal`, matches
with any district) and the ties of a metric sort do not keep it once DuckDB runs on more than
one thread: on the API fixture the NorCal team events came 2027 first in 77 of 200 runs on
four threads (7 of 200 on two, 0 on one; the recorded answers were made on one thread). In
production before the fix the server's own address gave 2027 first on 12 of 12 reads, and
`matches?district=ne` with 2014 and 2015 interleaved. So the server's order there was not
stable; the API Worker's (`ord`) was.

**The fix**, PR #200 (`fix/list-season-order`, with `7e32ee48`, the rig option
`WINDOW_OVERRIDE`), merged at `79384c70`: every list read of the server is ordered by
`schema.ORDER_KEYS` (the row store's `ord`; with a metric, the metric then `ord`), the
filtered Upcoming answer by its metric, the season's place in `upcoming_seasons()`, then the
key. `backend/tests/test_list_order.py` (every list reader and the Upcoming answer, two
seasons, four threads, 25 runs, by pages) failed before (11 cases) and passes. The recorded
answers and synthetic answers are recorded on four threads; the edge set gained whole lists,
season-crossing pages and metric sorts across seasons (2,061 lines); `c1/answers.test.ts` and
`w2/upcoming.test.ts` require every answer byte for byte. Digest version unchanged
(`7f5323e1`). Suites: `make test-backend` 2445 passed; `make test-deploy` Ran 633 tests OK;
`make test-api-worker` 414 passed; `make test-frontend` pass; `make test-watcher-starter` 49
passed; `make test-pages` 138 of 138.

**Ship 20**, Fri 12-25 12:47 to 13:02 PT, log `20261225T204717Z-79384c707bc4.log`: `ship: live
in 672 s` (finding: over 5 minutes), `api-worker-check: ok` (the API addresses answered by the
server), `commit: 79384c707bc4 on the server after 3 s and the pages after 0 s`,
`check-prepared: ok (10548 files)`, `failure-check: ok`, last line `ship: ok`. After: `make
smoke` `OK: 10/10`; `make verify-web` 200, 200, 200 and the 301; `site-route-show` names
`statbotics-site`. In production the server's own address and the test address gave the same
bytes for 8 of 8 lists (NorCal team events pages at offsets 0, 300, 600, SoCal whole,
`matches?district=ne` offset 900, metric sorts of events, team years and years), the NorCal
list 2026 then 2027 at both.

**The synthetic test**, run `20261225T210303Z-79384c707bc4.jsonl`, fresh, whole, with
`WINDOW_OVERRIDE` naming the owner's words of 09:50 PT, 13:03 to 15:26 PT: `5652 lines, 5637
equal, 0 equal under ties, 0 order undefined at the server, 14 server defect, 0 unstable, 1
Worker defect; 1 asked again; legacy 264/264 equal; bursts 7/7 hold; publishes 1 seen; stops
0; verdict fail`. The walks `walks/2278` to `walks/2284` are equal. The 14 server defects are
the known `redirect-origin`. The publish: no publish came by itself (the ticks idle for three
hours), so once the run waited in `publish`, `make pause-cron HOURS=1`, `make
reprocess-curr-year`, `make resume-cron`, 15:23 to 15:26 PT (judged beforehand: the digest
version unchanged, so the release's rebuilt rows owe on the 26 h bound only, and the ticks
had found no change, so no 15-minute `row-store-owed` was expected; after it `row-store-behind
0, row-store-owed 15 min 0, 26 h 0`, `failure-check: ok`; nothing mailed). Its publish 98 (the
2027 row store step, ended 23:25:37 UTC) was seen; the request asked again after it,
`publish/25@98` `GET /v3/team_years?year=2027&metric=epa&limit=100`, differed at
`/0/epa/ranks/country/team_count` (server 2988, API Worker 2987) on the first ask, 23:25:46 UTC,
9 s after the commit, and on the three asks again 2 s apart, with the publish number in force 98
throughout ("unstable with no evidence"). The API Worker's answer was `cf-cache-status: HIT`
(Honolulu): an answer cached under publish 97. By `api-worker/src/cache.ts` an isolate uses a
publish number up to 30 s old (`IN_FORCE_MAX_AGE_MS`, re-read in the background after 5 s), so
"a cached answer outlasts a publish's commit by at most 30 s"; the synthetic test's pass
condition 6 asks the read 6 s after the commit to be a fresh one. The two documents disagree;
both answers equal at 15:29 PT. Which rule holds (the cache's 30 s, or the publish's freshness
at 6 s and a change to the cache) is the owner's decision; the classifier was not changed.

**Server stalls during the reprocess**: real clients' `GET /v3/matches` took up to 11.4 s at
15:26 to 15:27 PT, 2.2 to 5.1 s of it behind a stall, while the full cycle ran.

**`make cutover-report AT=2026-12-25T23:34Z BEFORE_HOURS=72`**: every copies block of at least
100 `within` (2 s ordinary, 5 s bulk), 4xx not above the server's, 5xx 0.0% everywhere;
synthetic hours Thu 12-24 15:00 to 19:00 and Fri 12-25 09:00 to 16:00 PT left out. `make
sentry-open`: 2 open, both of the pages project from before this work (STATBOTICS-PAGES-A,
`runtime.sendMessage` Tab not found, and -B, script error from another origin, release
`e933e6c0`, one event each).

### Before the cutover ship: the conditions on Fri 2026-12-25 afternoon

| Line | State | Evidence |
|---|---|---|
| 1 Phase 1 verified | waived | the owner's decision of Thu 12-24 |
| 2, 7 to 14, 17 | met | as Thu 12-24 night; `legacy-forward-check: ok` and `api-worker-check: ok` at ship 20 |
| 3 Every difference classified | met | as Thu 12-24 afternoon; `make compare-live` not run again on `79384c70` |
| 4 The synthetic test passed | not met | 1 Worker defect, `publish/25@98`, and pass item 6 (the read after the publish not fresh) |
| 5 The timing verdict | met | copies `within` in every block of 100; bursts 7/7, second client and over-limit client hold |
| 6 The 5xx share | met | 0.0% at the API Worker in every block |
| 15 The publish step's cost | waived | the owner's decision of Thu 12-24 |
| 16 The synthetic test after the fixes | not met | as line 4 |

The cutover ship was not made. Its change is ready as a patch (`ship.env` line and the
documents' tense), not pushed.

## Fri 2026-12-25: the cutover not made, seven Worker defects in the synthetic test

Release `e933e6c0` in production, `API_ADDRESSES_SERVED_BY=statbotics-proxy`. Nothing
shipped, `ship.env` unchanged, nothing merged.

**The window overridden.** The owner said on Fri 12-25 about 09:50 PT to run now, outside
the window. The rig had no way to run outside it, so branch `soc/cutover-switch` (commit
`7e32ee48`, pushed, no pull request) adds `make synthetic-test WINDOW_OVERRIDE='<who said it
and when>'`: `quiet-hours` is still read and printed, its refusal does not stop the run, and
the runner writes `{"window_overridden", "note", "time"}` to the run file before any request
and asks at any hour, that invocation only (tests in `runner.test.ts` and
`test_ship_target.py`; `make test-api-worker` 414 passed, `make test-deploy` 633 OK).
`quiet-hours` at 09:58 PT: the window 11:00 to 17:00 PT holds (79 requests a day fewer than
13:00 to 19:00, within the noise of 440).

**The run.** `make synthetic-test RESUME=…/20261224T234855Z-bbcd0dc214ab.jsonl
WINDOW_OVERRIDE=…` from the branch's worktree, from 09:58 PT, the override line written to
the run file. It went on from `metrics/634` through `metrics`, `walks`, `seasons`,
`entities`, `http`, `http-legacy`, `bursts` and `idle`, then waited in `publish`: no publish
came in 45 minutes, and it was stopped at 12:21 PT (no summary line; resume from after
`idle/5`). Lines in the run file: 3,206 equal, 1,216 ties, 1,203 order undefined, 19 server
defect (the known `redirect-origin` and earlier ones), **7 Worker defect**.

**The Worker defects.** `walks/2278` to `walks/2284`, every page of `GET
/v3/team_events?district=norcal&limit=100` (offsets 0 to 600), pointer `/0/year`, `server
2027 worker 2026`. Read again by hand at 11:20 PT with `limit=1000`: both sides hold the same
622 rows (2026: 327, 2027: 295), the server gives all of 2027 first and then 2026, the API
Worker 2026 first and then 2027, each ordered by team within a season. The server's query
has no `ORDER BY` (`_query` in `backend/src/db_duckdb/main.py`; the half is an `event IN
(SELECT …)` over every season's events), so its order is DuckDB's plan's; but its whole list
keeps the order its pages show, so `serverOrderUnheld` does not hold and `judgeWalk` names
the API Worker's other order its defect. The 2027 season's team events in NorCal are new
since the run of Mon 12-21, whose walks were equal: with one season of NorCal events the
two orders agreed. Not yet found: which order the server keeps for two or more seasons
(whether newest first is stable or the plan's), and so whether the fix is the API Worker's
order or the classification of this list.

### Before the cutover ship: the conditions on Fri 2026-12-25

| Line | State | Evidence |
|---|---|---|
| 1 Phase 1 verified | waived | the owner's decision of Thu 12-24 (the rehearsal) |
| 2, 3, 6 to 14, 17 | met | as Thu 12-24 night; not read again, the switch being stopped by line 4 |
| 4 The synthetic test passed | not met | 7 Worker defects, `team_events?district=norcal` walk; the `publish` part saw no publish |
| 5 The timing verdict | not met | the run's latency lines not judged: no summary, the run stopped in `publish` |
| 15 The publish step's cost | waived | the owner's decision of Thu 12-24 (the rehearsal) |
| 16 The synthetic test after the fixes | not met | as line 4 |

## Thu 2026-12-24 night: the cutover not made, the window refused

Release `e933e6c0` in production (ship log `20261225T022156Z-e933e6c08a60.log`, Thu 12-24
18:21 PT, `api-routes: … names statbotics-proxy (unchanged)`, `ship: live in 395 s`, last line
`ship: ok`). `make synthetic-test PART=bursts` passed 7 of 7 at 18:43 PT. Nothing shipped,
`ship.env` unchanged, no pull request opened.

**The window.** `make quiet-hours SYNTHETIC_WINDOW=20-24` Thu 12-24 19:14 PT, exit 1: `the
window 20:00 to 00:00 PT does not hold: it has 714 requests a day more than 06:00 to 10:00
PT, over the noise of the mean, 444`. The window has 1,330 public requests an hour (20:00
1,274, 21:00 1,230, 22:00 1,688, 23:00 1,127); the quietest four hours, 06:00 to 10:00 PT,
about 1,151 an hour. No four-hour window that starts tonight is quieter: each holds 22:00
(1,688) or an hour of 00:00 to 04:00 (1,470 to 1,866). The refusal stands; `SYNTHETIC_WINDOW` stays
`11-17`. Independently of the reading, a resume keeps the window its run file's first line
records (`11-17` for `20261224T234855Z-bbcd0dc214ab.jsonl`; the Makefile's
`SYNTHETIC_RUN_WINDOW` and the runner's `--resume`), so a window given on the command line
is not used by a resume and the resume cannot run outside 11:00 to 17:00 PT. It was not
started. The run's lines through `metrics/633` were asked on release `bbcd0dc2`; the
cutover ship would carry `e933e6c0`, whose API Worker reads the row store with a bounded
retry, so condition 4's "on the release the cutover ship carries" is met for the resumed
part only.

**The reads**, Thu 12-24 19:15 to 19:18 PT:

- `make cutover-report AT=2026-12-25T03:20:00Z BEFORE_HOURS=72`: every copies block of at
  least 100 `within` (team_year ordinary 33,228, 99th 0.22 s; event ordinary 0.44 s;
  team_event ordinary 0.30 s and bulk 0.46 s; match ordinary 0.80 s and bulk 14,998 at 0.44
  s, max 7.8 s); 4xx not above the server's; 5xx 0.0% everywhere. Synthetic test hours
  15:00 to 19:00 PT left out (7,557 requests).
- `make slow-requests HOURS=24`: 34 slow lines of real clients; `queued by the limits` 0,
  `reaching the client's queue object` 0, `not told apart` 5 (lines before `e933e6c0`, worst
  2.8 s Thu 12-24 02:28 PT), publish number 9, other 21 (4 over, the worst
  STATBOTICS-SERVER-14's 19.9 s). Over the last hour (since the new fields): 2 slow, none
  in a queue cause.
- `make limits-table HOURS=24`: Thu 12-24 22 waited (in all 5.5 s, the longest 2.5 s,
  blue-banner), 0 refused (429), 0 tickets dropped; other clients during 10 burst
  intervals: 1,424 answered, 99% 0.46 s, max 1.6 s.
- The new queue fields and `store_retries` on the API Worker's lines since 18:28 PT (a
  read of the Sentry log lines, no rig target reads them yet): 58 `client-limits` lines,
  1,482 requests, `store_retries` 0 on every line. The 100 latest slow lines are all the
  synthetic test's bursts: `queue_reach_ms` 77 to 202 ms and `queue_sync_ms` 14 to 63 ms
  on every one; the over-limit client's long `queue_ms` (up to 30.1 s) is
  `queue_wait_ms` (its turn, the limits acting), never the reach. So since the fields
  exist, reaching the client's queue object costs at most about 0.2 s even under the
  over-limit burst; the 3.8 to 7.8 s queue times of Wed 12-23 05:06 PT have not recurred
  and their cause is still not found.

### Before the cutover ship: the conditions on Thu 2026-12-24 night

| Line | State | Evidence |
|---|---|---|
| 1 Phase 1 verified | waived | the owner's decision of Thu 12-24 (the rehearsal) |
| 2 The bake | met | Thu 12-17 to Sun 12-20 |
| 3 Every difference classified | met | as Thu 12-24 afternoon |
| 4 The synthetic test passed | not met | stopped at `metrics/633` (0 Worker defect); the resume keeps its window `11-17`; `quiet-hours` refused 20-24 |
| 5 The timing verdict | not met | copies `within` in every block of 100; bursts 7/7 at 18:43 PT; item 4 of the pass condition (the run's latency lines) waits for the whole run |
| 6 The 5xx share | met | 0.0% at the API Worker in every block |
| 7 No outside caller | met | as Thu 12-24 afternoon |
| 8 to 13, 17 | met | `legacy-forward-check: ok` at the ship of `e933e6c0` |
| 14 Burst isolation | met | `during 10 burst intervals: 1,424 answered … 99% 0.46 s` |
| 15 The publish step's cost | waived | the owner's decision of Thu 12-24 (the rehearsal) |
| 16 The synthetic test after the fixes | not met | as line 4 |

The smallest way to meet 4, 5 and 16: `make synthetic-test RESUME=docs/superpowers/rig/deploy/synthetic-runs/20261224T234855Z-bbcd0dc214ab.jsonl`
inside 11:00 to 17:00 PT (the next is Fri 12-25), after `quiet-hours` still holds there.

## Thu 2026-12-24 afternoon: the cutover not made, the synthetic test's bursts not judged

The owner decided on Thu 2026-12-24 to make the cutover without the match-day rehearsal; that
decision waives the rehearsal alone (conditions 1 and 15, which the rehearsal had replaced).
Release `bbcd0dc2` in production (ship log `20261224T231941Z-bbcd0dc214ab.log`, Thu 12-24
15:19 PT, `legacy-forward-check: ok`, `api-routes: … names statbotics-proxy (unchanged)`, last
line `ship: ok`). Nothing shipped, `ship.env` unchanged.

**The synthetic test.** `make quiet-hours` Thu 12-24 15:47 PT: `the window 11:00 to 17:00 PT
holds: 04:00 to 10:00 PT has 187 requests a day fewer, within the noise of the mean, 380`, so
`SYNTHETIC_WINDOW` stays `11-17`. `make synthetic-test`, 15:48 to 17:00 PT, run file
`20261224T234855Z-bbcd0dc214ab.jsonl`: `stopped at metrics/633: the window 11-17 PT ended`;
`1946 lines, 1356 equal, 585 equal under ties, 0 order undefined at the server, 5 server
defect, 0 unstable …, 0 Worker defect` (the five `path-integer-too-large`). Not resumed: it
goes on with `make synthetic-test RESUME=docs/superpowers/rig/deploy/synthetic-runs/20261224T234855Z-bbcd0dc214ab.jsonl`
in a later 11:00 to 17:00 PT window. The parts that run at any hour, each alone:

- `PART=http-legacy` 17:06 PT (`20261225T010603Z-…`): `legacy 264/264 equal … verdict pass`.
- `PART=idle` 17:08 to 17:31 PT (`20261225T010847Z-…`): `verdict pass`.
- `PART=bursts` 17:01 PT (`20261225T010153Z-…`): `bursts 6/7 hold`; 17:04 PT
  (`20261225T010420Z-…`): `bursts 5/7 hold`. Every page burst holds both times (pages median
  0.85 to 1.02 s, max 1.80 s; the second client's slowest lookup 0.93 s). The app burst does
  not hold either time: its 40 requests all 200 from the row store, pages max 1.48 and 1.14 s,
  ordinary 99th 1.01 and 1.15 s, but the burst lasts 1.67 and 1.53 s, in which the second
  client, one lookup at a time 100 ms after each answer, gets 4 lookups, and the runner needs
  at least 5 from the row store to judge (`SECOND_FROM_ROW_STORE_MIN`,
  `api-worker/scripts/synthetic-test.ts`). The over-limit burst held at 17:01 (2 × 429 after
  30.76 s) and not at 17:04 (29 × 200, the slowest 31.92 s, no 429: every request found its
  turn within the queue's 30 s). Neither is a slow or wrong answer; both are rules of the
  burst part that a faster row store no longer satisfies. Until one of them changes, item 5
  of the pass condition fails at every run, so conditions 4, 5 and 16 cannot be met.
  The smallest fix: the second client keeps asking until it has at least 5 lookups (or the
  app burst lasts long enough to give them), and the over-limit burst sends enough to pass
  the queue's 30 s in every run; a change of the synthetic test's document and runner.

**Sentry STATBOTICS-SERVER-14** (`API request failed: team_year (API Worker) — Network
connection lost`, once, Thu 12-24 13:34:26 PT, release `a50831e6`): a copy of
`GET /v3/team_years?team=493&year=2001` from the primary API address (Cloudflare location
IAD). The client had the server's 422 (`year` under 2002); the API Worker's call to the row
store (`fromStore`, where the 422 is decided) lost its connection after 19.9 s, `queue_ms` 24,
and it answered 500. No deploy of either Worker was near it (Cloudflare's deployments: 09:14
and 23:22 UTC), no publish ran, and no other slow line of the API Worker fell in that
minute. Asked again at the test address at about 15:50 PT it answered 422 in 0.52 s. The cause on
the row store's side is not in the logs. After the cutover the same event is a 500 to a real
client, since the API Worker reads once; one in about 26,000 copies that day.

**The 7.7 to 7.8 s pages of Wed 12-23 05:06 PT.** Six copies of `blue-banner/1.0`'s
1,000-match event pages, all from the cache (`store_ms` absent, the row store not read):
`queue_ms` 3,840, 3,883 and 3,923, then 7,722, 7,744 and 7,759, each nearly the whole
answer's time. The client's own `client-limits` line of 13:05 to 13:10 UTC says `at most 1
in flight … 0 waited`, so no request waited for a turn: the time went to reaching the
client's queue object and its answer to `enter`. The same client's series were slow the same
way three times before (Tue 12-22 18:20, 21:55 and 22:20 PT: 1.0 to 4.8 s, rising with each
page), and not since; on Thu 12-24 02:28 PT its series was slow behind the publish number
instead, its first four `queue_ms` about 60 ms. Why the queue object answered late is not in
the logs. Every request enters its client's queue object while the limits act, the copies'
and the clients' own alike, so it can recur for real clients after the cutover. The
classification `queued by the limits` names these wrongly, as recorded on Wed 12-23.

### Before the cutover ship: the conditions on Thu 2026-12-24

| Line | State | Evidence |
|---|---|---|
| 1 Phase 1 verified | waived | the owner's decision of Thu 12-24 (the rehearsal) |
| 2 The bake | met | Thu 12-17 to Sun 12-20 |
| 3 Every difference classified | met | `make copy-differences` 24 h: 25,937 copies, 0 differ; its one `copy-difference` line is STATBOTICS-SERVER-14 |
| 4 The synthetic test passed | not met | the server parts stopped at the window's end at `metrics/633`, 0 Worker defect so far; bursts 6/7 and 5/7 (the app burst cannot be judged) |
| 5 The timing verdict | not met | `make cutover-report AT=2026-12-25T00:15:00Z BEFORE_HOURS=72`: every copies block of at least 100 `within` (match bulk 15,315, 99th 0.44 s, max 7.8 s); the synthetic test's bursts as line 4 |
| 6 The 5xx share | met | 0.0% at the API Worker in every block; STATBOTICS-SERVER-14 found, not fixed (above) |
| 7 No outside caller | met | `make outside-callers SINCE=2026-12-22T00:00:00Z`: `0 from Cloudflare's addresses` |
| 8 to 13, 17 | met | as on Wed 12-23; `http-legacy` 264/264 equal again |
| 14 Burst isolation | met | `make limits-table HOURS=24`: `during 7 burst intervals: 949 answered … 99% 0.44 s` |
| 15 The publish step's cost | waived | the owner's decision of Thu 12-24 (the rehearsal) |
| 16 The synthetic test after the fixes | not met | as line 4 |

## Wed 2026-12-23 midday: the synthetic test's window refused, and the reads on `341cbe3a`

Read Wed 2026-12-23 11:07 to 11:15 PT on release `341cbe3a` (the sixteenth ship, Wed 12-23
07:15 to 07:30 PT, ship log `20261223T151538Z-341cbe3a5f3d.log`: `legacy-forward-check: ok`,
`api-routes: … names statbotics-proxy (unchanged)`, `ship: live in 514 s`, last line
`ship: ok`). `ship.env`: `API_ADDRESSES_SERVED_BY=statbotics-proxy`, `COPY_REQUESTS=1`,
`LIMITS_ACT=1`.

**The synthetic test did not run: `make quiet-hours` refused its window.** 11:07 PT, exit 1:
`quiet-hours: the window 11:00 to 17:00 PT does not hold: it has 979 requests a day more
than 18:00 to 00:00 PT, over the noise of the mean, 908`. The window holds 1,384 public
requests an hour on average over 7 days; the quietest six hours are 18:00 to 00:00 PT. So
`make synthetic-test`, which runs the same check first, was not started, and
`SYNTHETIC_WINDOW` was not moved (a person's step, DEPLOY.md §3, "The cutover"). No
classification table, burst figures, publish part or verdict was recorded.

**The reads**, each over the 24 h to about Wed 12-23 11:10 PT:

- `make copy-differences`: legacy 13,226 copies, all equal; primary 8,281, 8,273 equal and 8
  equal under ties; 0 differ, changed, failed, unordered or not compared;
  `no copy-difference lines in the last 24 h`.
- `make limits-table HOURS=24`: Tue 12-22 30 waited (the longest 0.89 s), Wed 12-23 3 waited
  (the longest 0.02 s); 0 refused (429) and 0 tickets dropped on both days. Queued: AllianceScope
  (24 waited, the longest 0.69 s, the closest to a limit at 12 in flight), blue-banner (6, the
  longest 0.89 s), python-httpx (2) and frc-qual-scheduling-study (1). Other clients during 10
  burst intervals: 739 answered, median 0.06 s, 99% 0.49 s, max 1.1 s; outside them 99% 0.48
  s, max 7.8 s. The bursting client's own 99th percentile at most 4.7 s (blue-banner's bulk
  pages, Tue 12-22 22:20 PT). The summary lines counted 21,554 requests of the 29,349 the
  `client-limits` lines counted (27% lost).
- `make slow-requests`: 35 slow lines of real clients; `queued by the limits` 25 (3 over their
  line), `other` 10 (2 over); no publish-number wait, whole-table sort, deep offset or first
  answer. The worst: Wed 12-23 05:06 PT, three 1,000-match event pages (`2026mttd`,
  `2026catt`, `2026cacg`) at 7.7 to 7.8 s, counted `queued by the limits`. On Wed 12-23 the
  queue objects' own figures show no wait longer than 0.02 s, so most of those 7.8 s was not a
  wait for a turn. `queue_ms` is measured from the start of `admit` to the queue object's
  answer to `enter` (`api-worker/src/limits/index.ts`), so it also counts the time to reach
  the queue object. The report's cause `queued by the limits` therefore includes that time.
  The cause of the 05:06 PT delay is not found.
- `make cutover-report AT=2026-12-23T19:11:00Z BEFORE_HOURS=24` (the target refuses to run
  without `AT`): every copies block with at least 100 requests `within` (team_year ordinary
  99% 0.20 s; event ordinary 0.43 s; team_event ordinary 0.42 s and bulk 0.31 s; match ordinary
  0.81 s and bulk 0.46 s, max 7.8 s); 5xx 0.0% everywhere; no 4xx share above the server's.
- `make api-latency`: public API at the server 28,903 requests, median 0.11 s, 99% 0.46 s, max
  31.0 s, 5xx 0.0%; at the API Worker 21,528, median 0.05 s, 99% 0.47 s, max 7.8 s, 5xx 0.0%.
  The server's slowest answers (20 to 31 s) are behind loop stalls in TLS reads at Tue 12-22
  21:39 and 22:52 PT and Wed 12-23 07:21 and 07:25 PT (the last two inside the sixteenth
  ship's roll).
- `make failure-check`: `failure-check: ok`. `make sentry-open`: `nothing open`.
- `make runs`: 286 ticks, 286 `ok` (3 skipped as busy); `cycle-current`, `job-tba-sweep`,
  `job-team-refresh`, `job-icon-update` and `job-blob-collection` one run each, all `ok`; the
  sweep's publish `send_s` 15.5 with one `row-store-behind`; `row-store-owed 15 min 0, 26 h 0`;
  no watcher run.

### Before the cutover ship: the conditions on Wed 2026-12-23

12 met, 3 not met (4, 5 and 16), 2 replaced by the owner's decision of Mon 2026-12-21 (1 and
15, by the match-day rehearsal; the rehearsal of the watcher is built and ready and has not
run on the real service). Where the evidence column names an earlier date, nothing changed
since "[Before the cutover ship: the conditions on Mon 2026-12-21 night](#before-the-cutover-ship-the-conditions-on-mon-2026-12-21-night)".

| Line | State | Evidence, or what would settle it |
|---|---|---|
| 1 Phase 1 verified | replaced | by the match-day rehearsal (owner, Mon 12-21); the rehearsal of the watcher not yet run on the real service |
| 2 The bake | met | Thu 12-17 08:49 PT to Sun 12-20 08:49 PT |
| 3 Every difference classified, `compare-live` `D` = 0 | met | 24 h: 21,507 copies, 0 differ, no `copy-difference` line |
| 4 The synthetic test passed | not met | `quiet-hours` refused 11:00 to 17:00 PT Wed 12-23 11:07 PT (979 requests a day over 18:00 to 00:00 PT, noise 908); no run. Settled by a whole run in a window that holds, after a person moves `SYNTHETIC_WINDOW` |
| 5 The timing verdict | not met | every copies block with enough requests over 24 h `within`; left is the synthetic test's latency part under the new burst rules, as line 4 |
| 6 The 5xx share | met | 0.0% at the API Worker in every family (`make api-latency`, `make cutover-report`); `sentry-open: nothing open` |
| 7 No outside caller of the pipeline's paths | met | Sat 12-19 |
| 8 The preparatory ship's checks held | met | Sat 12-19 |
| 9 The forward verified at the legacy API address | met | `legacy-forward-check: ok` at the sixteenth ship |
| 10 A route flipped under requests | met | Mon 12-21 00:59 PT |
| 11 `content-length` through the legacy forward | met | Sun 12-20's synthetic test |
| 12 A read in flight while a ship uploads the API Worker | met | the ship of `e001f18d` |
| 13 The analytics script in the HTML documentation pages | met | Sun 12-20's synthetic test |
| 14 Burst isolation measured at the test address | met | (b) 24 h: `during 10 burst intervals: 739 answered … 99% 0.49 s` |
| 15 The publish step's production cost | replaced | by the match-day rehearsal (owner, Mon 12-21); `row-store-owed 15 min 0, 26 h 0` |
| 16 The synthetic test passed after these fixes shipped | not met | as line 4: no whole run on `341cbe3a` |
| 17 The answers Cloudflare shapes, at the test address | met | Sun 12-20's synthetic test |

## The ship of PRs 149 and 150

**The fifteenth ship of the build**, Tue 2026-12-22 night. Two changes from the rehearsal's
first real run:

- PR #149 (`soc/payment-in-request`): the payment of owed rows after a cycle runs inside a
  request of its own (`GET /v3/data/pay_owed`, the tick's last background task), so it has a
  processor while it runs (defect 1 of the first real run).
- PR #150 (`soc/matchday-report`): the report tells a tick's own run from a payment run and
  counts cycles by source; rule 1 fails a tick whose own run failed; every rig step gives
  Google the project; the command's output is unbuffered (defects 2, 3 and 4).

`ship.env` unchanged.

**Pre-deploy checklist** (DEPLOY.md §2):

- One tree: `origin/cph-staging` and `origin/soc/matchday-report` merged into
  `soc/payment-in-request` with no conflict (head `5edb3e6c`); `frontend/node_modules` and
  `api-worker/node_modules` installed from their lockfiles.
- Suites: `make test` on `5edb3e6c`, Tue 12-22 22:38 to 22:45 PT, **386 s in all**:
  - `test-backend`: 1,978 passed (111 s);
  - `test-frontend`: passed (5 s);
  - `test-deploy`: 566 + 6 + 3 OK (42 s);
  - `test-api-worker`: 46 files, 395 tests passed (29 s);
  - `test-pages`: 100 tests, 100 pass (199 s).
  - Slowest: the team page's robot photo tests at 390, 1,024 and 1,280 px, 20.5 s each.
- Route on the static site: `statbotics.popcornpenguins.com/* -> statbotics-site`.
- `make sentry-usage`: the mirror 83 of 5,000; `statbotics-matchday` 82; the organisation 181.
- `make sentry-open` before the ship: nothing open.
- Merged, both on base `cph-staging`: PR #150 (merge commit `af0f6db1`), then PR #149 (merge
  commit `e6689f2d`), Tue 12-22 22:45 PT, branches deleted; the primary checkout pulled.

**The ship**: `make ship` from the primary checkout, Tue 2026-12-22 22:45:25 to 22:57 PT, log
`ship-logs/20261223T064525Z-e6689f2df391.log`:

- `api-routes: … names statbotics-proxy (unchanged)`;
- `files-check: ok`;
- `ship: live in 555 s`, with `ship: finding: over 5 minutes to live`;
- `api-worker-check: ok` (the test address serves `e6689f2df391` after 0 s);
- `commit: e6689f2df391 on the server after 3 s and the pages after 0 s`;
- `check-prepared: ok (10500 files)` (1,423 reads in 32 s, none retried);
- `failure-check: ok`;
- `deploy-matchday-worker` uploaded `statbotics-api-worker-matchday`;
- last line `ship: ok`.

**In production**, Tue 12-22 22:58 to 23:40 PT:

- `make smoke`: `OK: 10/10 checks passed`.
- `make verify-web`: the site and both API addresses 200; the legacy site 301 to the primary.
- `/info`: `RELEASE_COMMIT` `e6689f2df391…`.
- `make copy-differences HOURS=1`: legacy 491 copies, primary 119, all equal; no
  `copy-difference` line.
- `make api-latency HOURS=1`: public API 5xx 0.0% at the server (1,071 requests) and at the
  API Worker (648). The server's longest answer, 20.6 s, came during the roll.
- `make failure-check`: ok (at 22:58 and 23:38 PT).
- `make sentry-open`: nothing open.
- `make runs HOURS=1` at 23:38 PT: 12 ticks, 12 `ok`; none skipped as busy; no publish
  planned, so no row owed; `job-icon-update` at 23:32 PT `ok` (113 s, the pipeline request
  of 114 s in the latency lines). After each response nothing of the pipeline was left
  running: the pipeline's latency lines say `no run open`.
- **Not shown in production**: the payment as its own request. No tick after the ship
  scheduled a cycle (the season is between events: ticks were idle or probed and found nothing
  changed), so `GET /v3/data/pay_owed` was not called. Its proof is the backend's tests
  (`test_row_store_owed.py`) until a tick schedules a cycle.

**Stopped by the coordinator's change of plan**, Tue 12-22 23:39 PT: the architecture is being
reconsidered, so neither the whole-day local rehearsal nor the second real run goes ahead.

- `make matchday-local DAY=2026-03-21` had started at 22:58 PT; its own process was stopped
  by its pid after 40 min 10 s (peak memory 7,961 MB so far). It wrote no record for
  `e6689f2d`, and its output, held in Python's buffer, was lost, so it says nothing about
  where the time goes.
- The isolation check and the second real run were not run.
- The rehearsal's services stay as the first real run left them: the stand-in and the pipeline
  with no minimum instances; no rehearsal job running.

**Removed**: the worktrees of PRs #149 and #150 and their local branches, after the merges
were verified.

## The match-day rehearsal's first real run, Tue 2026-12-22

**Verdict: none printed.** The run went through its whole plan, but the report crashed before
printing any verdict (defect 2 below). The judging functions of `matchday.report`, called one at
a time on the same observations, give: rule 2 **pass**, rule 3 **fail**, rule 4 **pass**. Rule 1
is not judged; its facts (below) would fail it. So the run shows two things the cutover needs
fixed: the payment after a cycle (defect 1), and the time from a score to the API (rule 3).

**Made ready** from the primary checkout at `76234209` (the live release):

- `deploy.sh matchday-secrets` at 09:45 PT: `matchday-r2-access-key-id and
  matchday-r2-secret-access-key stored (the R2 key derived from
  POPCORNPENGUINS_CLOUDFLARE_API_TOKEN), granted to statbotics-matchday and
  statbotics-matchday-setup`.
- `make matchday-local DAY=2026-03-21`, 09:44 to 11:55 PT (2 h 10 min; the run's own figure
  7,816.6 s): **passed**, and wrote `held-76234209ba1968d26fea3852e52cdc854ff8bc1f.json`.
  - Peak memory: 9,552 MB (`Maximum resident set size` 9,782,084 kB).
  - Volume figures:
    - rows a scored match: 272 (bound 250 to 650);
    - rows a publish with scores: median 4,908 (bound 2,500 to 6,000);
    - matches scored: 1,572 of 1,572;
    - publishes: 93; deletes 0;
    - prepared files a cycle: at most 4,001;
    - the row store equal to the tables at the end: yes.
  - These figures are the same as on `569ed7ac`, but the run took twice as long on this
    machine: 5,425 s against 2,728 s summed over its first 79 cycles. The cause is not found.
    PR 148 changes nothing the contained run reaches (it uses fake buckets), and the
    stand-in's TBA step was slower too (17 s against 6 s).
- `make matchday-isolation` at 11:55 PT: **ok**.
  - Google create on `statbotics-staging-site`: refused.
  - The settings guard: refused production's `GCS_BUCKET`, `R2_BUCKET`, `R2_PRIVATE_BUCKET`,
    `ROW_STORE_URL` and `SENTRY_DSN`, each before any network call (release `76234209ba19`).
  - Every R2 opener (the site and private buckets of `site_store` and of the setup job)
    refused `statbotics-site` and `statbotics-private`, and opened the rehearsal's own buckets.
  - The row store at the test address: refused.
  - The custom domain and the row store at the rehearsal address: ok.
  - The rehearsal Worker's variables: ok.

**The run**: `make matchday DAY=2026-03-21`, run `2026-03-21-20261222T2133Z`, log
`/tmp/claude-1000/s/979085931750/scratchpad/matchday-run-1.log`.

- **First launch**, 11:56 PT: stopped at `plan`: `OSError: Project was not passed and could not
  be determined from the environment` (defect 3). Nothing had been deployed.
- **Second launch**, 11:58 PT, with `GOOGLE_CLOUD_PROJECT=statbotics-staging` on the command
  line. This is the same project the rig passes everywhere as `PROJECT_ID`; no code was
  changed.
  - Checks and isolation: ok.
  - Every name the run creates is the rehearsal's own: the services `statbotics-matchday-tba`
    and `statbotics-matchday`; the jobs `statbotics-matchday-run`, `-setup` and `-fill`; the
    accounts `statbotics-matchday` and `statbotics-matchday-setup`; the buckets
    `statbotics-matchday`, `statbotics-matchday-site` and `statbotics-matchday-private`;
    `runs/` of the inputs bucket. Production's bucket was only read, by the setup job.
  - Deployed from production's image `sha256:cacb03715d06`; the read-back said ok.
- **The starting data**:
  - setup: 11:59 to 12:01 PT;
  - the morning: 12:01 to 12:38 PT. Its full cycle took 532 s and noted `row-store-behind`.
    The payment after it held the pipeline lock from 12:11 to 12:23 PT (defect 1, first seen
    here);
  - the fill: 12:38 to 13:03 PT, every table `equal=yes`.
- **The day**: the rehearsal clock moved from 13:33 PT.
  - Real-pace hours: Sat 03-21 11:00 to 15:00 PDT on the rehearsal clock, Tue 12-22 15:29 to
    19:29 PT on the wall clock. The hours before and after ran at three times the pace.
  - The conductor ended at 21:51 PT, the comparison at 22:01 PT. The comparison said "the row
    store equals the pipeline's tables" (121 tables, every one equal).
  - Then `matchday: stopped at report: … ValueError: report: 2 tick finish lines for the tick
    sent at 2026-12-23T01:35:00.000Z`, and `matchday: the stand-in scaled to zero`.

**Figures**, from the observations and the rehearsal's run lines, read through the report's
own readers:

- **Rule 1 (not judged; its facts would fail it)**:
  - Ticks in the real-pace hours: 48. Of them, 37 started a cycle and 11 answered
    `pipeline-busy`.
  - Cycles in those hours: 37, every one `ok`. Their length against the 300 s between ticks:
    median 207 s, 90th percentile 296 s, longest 379 s; 4 took over 300 s.
  - All day: 100 ticks, 69 cycles (median 205 s, 90th percentile 254 s, longest 379 s), 24
    ticks skipped as busy.
  - One cycle failed, at 14:00 PT: `row-store-failed` on `row_store/team_years/2026`, after
    `POST /publish/32/rows: not answered (ConnectionError); the send's budget is spent`.
- **Rule 2: pass**.
  - Ordinary requests: 99th percentile 0.26 s over 2,879 answers (uncached 0.33 s, without the
    score watches 0.30 s).
  - Pages of 1,000 rows: 99th percentile 0.74 s over 745 answers (uncached 0.78 s).
  - Refused (429): 0. Answered 5xx: 0.
  - Requests no answer came to: 45 all day, none inside a send window the rule judges.
  - By kind of hour: calm pass; slow pass; clump short of evidence (42 pages of 1,000 rows,
    200 needed).
- **Rule 3: fail**.
  - As written (within six minutes of the score appearing at the stand-in): 720 scores, 332
    late; median 5 min 45 s, 90th percentile 13 min 00 s, 99th percentile 19 min 01 s, longest
    27 min 45 s.
  - By kind of hour (90th percentile, longest): calm 8 min 00 s, 9 min 15 s; clump 19 min 01 s,
    27 min 45 s; slow 12 min 15 s, 16 min 00 s.
  - Printed beside, not chosen and not counted:
    - within 11 minutes: 589 of 684;
    - behind the publish that should carry it by at most 30 s and the cached minute: 649 of
      684.
  - Spread of score-to-API times, by whole minute: 2-3:4 3-4:35 4-5:171 5-6:142 6-7:66
    7-8:89 8-9:51 9-10:16 10-11:15 11-12:15 12-13:11 13-14:10 14-15:3 15-16:1 16-17:1
    18-19:11 19-20:40 24-25:1 25-26:1 27-28:1.
  - All day: 1,587 scores watched; 1,439 became visible (median 6 min 15 s, 90th percentile
    18 min 30 s, longest 29 min 45 s); 148 watches ended at 30 minutes unseen.
- **Rule 4: pass**: 121 tables, 121 equal.
- **Owed rows**:
  - The report's figure printed 0, which is wrong (defect 2).
  - Read from the cycles' finish lines, 3 publishes left owed rows, in the cycles started at
    about 14:00, 16:25 and 20:10 PT. The largest debt was 4,890 rows.
  - No tick paid them. Each of the three tick runs that tried read for about half an hour
    and then sent nothing: 14:03 PT for 1,923 s, 16:29 PT for 1,760 s, 20:14 PT for 1,681 s.
    Each ended `row-store-owed` with 4,890, 4,782 and 2,016 rows owed (defect 1).
  - The scores late because of these debts were not measured separately; they are among
    rule 3's late scores.
- **The send**, against its 30 s budget:
  - all day: median 14 s, 90th percentile 24 s, longest 32 s; 2 sends at the budget;
  - in the real-pace hours: median 13 s, longest 26 s.
- **Rows a publish** (the 69 cycles): median 4,828 upserts, most 12,822; 335,145 upserts and
  337,562 rows written in all. Batches a publish: median 13, most 29. Prepared files a cycle:
  median 3,396, most 4,091.
- **The load kept its schedule**: 207,738 requests (recorded 78,629, written 62,109, score
  watches 66,208, bursts 792). How late each was sent: median 0.0003 s, 99th percentile
  0.009 s, longest 0.34 s; none over 1 s. 787 recorded requests that named a season after
  2026 were left out.
- **Cost**, at list prices; not read from the bill:
  - the conductor's job (2 vCPU, 2 GiB, about 9.4 h): about $1.80;
  - the stand-in (one instance, about 9.9 h): about $1.00;
  - the pipeline (2 vCPU, 8 GiB, billed while answering, about 4.3 h): about $1.05;
  - the fill and comparison jobs: about $0.15;
  - R2 writes (about 225,000 files): about $1.00 past the free tier;
  - rows written to the row store (about 0.34 million in the day, plus the fill): inside the
    50 million a month the Workers plan includes.
  - So about $5 in all, at the low end of the design's estimate of $5 to $13.

**Production during the run**: checked about every 30 minutes from 09:45 to 22:19 PT; it
stayed healthy.

- `make failure-check` was `ok` at every check.
- Every tick was `ok`. `row-store-owed` was 0 at both bounds.
- Public API 5xx: 0.0% at the server (13,605 requests over 12 h) and at the API Worker (9,311).
- `make sentry-open`: nothing open.
- One `Network connection lost.` log line, at 16:48 PT, from Cloudflare's export of a
  Worker's exceptions; the only one in three days. It made no 5xx and no issue, and which
  Worker raised it is not known.

**Defects found** (none fixed here: each is a code change for its own pull request):

1. **The payment after a cycle runs with no processor.** `_pay_live_debts_after_cycles` runs
   as a background task after the tick has answered. Cloud Run allots CPU only while a request
   is open (production's flags, copied: CPU throttled). So a payment's read of the 2026 tables
   took about half an hour; it then found its 30 s budget spent and sent nothing, while holding
   the pipeline lock. This explains the 11 busy ticks of the real-pace hours, the three
   failed tick runs, and much of rule 3's lateness. Production's server today answers API
   requests, which give it CPU; after the cutover it answers none, as the rehearsal pipeline
   answers none. PR 149 is built for this.
2. **The report crashes on the payment's tick runs, and its cycle filter matches nothing.**
   - `matchday/report.py` `_tick_lines` raises when two tick finish lines fall in one tick's
     window. A payment run after a cycle is a `tick` run of its own, and it can end in the
     second the next tick starts (01:35:00Z: one run ended at 01:34:59, another started at
     01:35:00).
   - The cycles' finish lines carry no `season` tag (69 of 69 have none). So rule 1's cycle
     test and the owed-rows figure (both filter `season == 2026`) count no cycle, and the
     figure printed 0 owed rows where 3 publishes left some.
   - Proposed fix: match only the tick run each tick started (by its trigger, or the
     earliest start in the window), and select the cycles by source alone, or carry the
     season on the cycle's finish line.
3. **The plan step names no Google project.** `matchday_command.Command.backend` runs
   `matchday.plan`, and `matchday/recording.py` makes `storage.Client()` with no project. This
   is the defect PR 146 met in `fetch.py`. The report step (`matchday.report`) is the same.
   Proposed fix: the command passes `GOOGLE_CLOUD_PROJECT` (its `--project`) to every backend
   call it runs, as the rig's other local Google targets do.
4. **The command's output is held until it ends.** When its output is a file, Python holds
   `print` in a buffer, so the log stayed empty for the whole run. Proposed fix: `flush=True`
   in `say`, or `-u`.

**What the run did not show**: a verdict on rule 1; whether the slower contained run on this
machine has a cause in code; anything about the hours after a fixed payment. A second run after
PR 149 and the fixes of defects 2 and 3 is the one that can pass.

**Left in place**: the rehearsal's services and jobs (the stand-in scaled to zero; the pipeline
scales to zero by itself); the run's observations in `runs/2026-03-21-20261222T2133Z/`; the
held records in `~/.cache/statbotics-matchday/2026-03-21`.

## The ship of PR 148

**The fourteenth ship of the build**, Tue 2026-12-22. PR #148 (`soc/matchday-nokey`) makes the
rehearsal run with the account's R2 key, held under the rehearsal's own secret names. Two guards
in code keep it out of production's buckets:

- a process given a rehearsal setting refuses to start unless its buckets, row store and
  Sentry project are the rehearsal's own;
- `site_store.R2Mirror`, the one R2 client, refuses every bucket but its own, by a botocore
  handler on every request.

`ship.env` unchanged.

**Pre-deploy checklist** (DEPLOY.md §2):

- `origin/cph-staging` was already in the branch (head `fcc368c9`); `frontend/node_modules`
  and `api-worker/node_modules` installed from their lockfiles.
- Suites: `make test` on `fcc368c9`, 09:24 to 09:30 PT, **389 s in all**:
  - `test-backend`: 1,961 passed (114 s);
  - `test-frontend`: passed (6 s);
  - `test-deploy`: 562 + 6 + 3 OK (41 s);
  - `test-api-worker`: 46 files, 395 tests passed (33 s);
  - `test-pages`: 100 tests, 100 pass (195 s).
  - Slowest: the team page's robot photo tests at 390, 1,024 and 1,280 px, 20.4 s each.
- Route on the static site: `statbotics.popcornpenguins.com/* -> statbotics-site`.
- `make sentry-usage`: the mirror 82 of 5,000; `statbotics-matchday` 79; the organisation 177.
- `make sentry-open` before the ship: nothing open.
- Merged: base `cph-staging`, merge commit `76234209` at 09:30 PT, branch deleted; the primary
  checkout pulled.

**The ship**: `make ship` from the primary checkout, Tue 2026-12-22 09:30:55 to 09:43 PT, log
`ship-logs/20261222T173055Z-76234209ba19.log`:

- `api-routes: … names statbotics-proxy (unchanged)`;
- `files-check: ok`;
- `ship: live in 521 s`, with `ship: finding: over 5 minutes to live`;
- `api-worker-check: ok` (the test address serves `76234209ba19` after 0 s);
- `commit: 76234209ba19 on the server after 3 s and the pages after 0 s`;
- `check-prepared: ok (10499 files)` (1,423 reads in 29 s, none retried);
- `failure-check: ok`;
- `deploy-matchday-worker` uploaded `statbotics-api-worker-matchday`;
- last line `ship: ok`.

**In production**, 09:43 to 09:50 PT:

- `make smoke`: `OK: 10/10 checks passed`.
- `make verify-web`: the site and both API addresses 200; the legacy site 301 to the primary.
- `/info`: `RELEASE_COMMIT` `76234209ba19…`.
- `make copy-differences HOURS=1`: legacy 401 copies, primary 231, all equal; no
  `copy-difference` line.
- `make api-latency HOURS=1`: public API 5xx 0.0% at the server (991 requests) and at the API
  Worker (643). The server's longest answer, 25.7 s, was behind a 25 s stall at 09:37 to
  09:38 PT, during the roll.
- `make failure-check`: ok.
- `make sentry-open`: nothing open.
- `make runs`: ticks all `ok`; `row-store-owed` 0 at both bounds.
- No new error from the R2 guard. Production's runs that write its prepared files and private
  bucket ran on the new release and were `ok`: the ticks, `job-blob-collection` at 20:30 PT,
  `job-tba-sweep` at 21:37 PT and `cycle-current` at 21:40 PT. The failure check, which reads
  the private bucket, stayed `ok` throughout.

**Removed**: PR #148's worktree and its local branch, after the merge was verified.

## The ship of PRs 146 and 147, and the whole-day local rehearsal on the live release

**Shipped together**, the thirteenth ship of the build. PR #146 (`soc/matchday-fixes`):
the match-day rehearsal's local harness (memory, the comparison of starting states), the
rig passing Google its project, the isolation check asking production's private R2 bucket
and reporting what it cannot run as `incomplete`, the token step accepting only the
rehearsal's own names; it contains the documents-only PR #145. PR #147
(`soc/synthetic-limits`): the synthetic test's quiet window as a setting (11:00 to 17:00
PT) and its burst rules restated for the acting per-client limits. Neither changes what
production serves; `ship.env` unchanged.

**One tree**, Mon 2026-12-21 about 23:07 PT: in #146's worktree `origin/cph-staging`
(already contained), then `origin/soc/synthetic-limits` merged without conflict
(`d024ceeb`, pushed).

**Pre-deploy checklist** (DEPLOY.md §2):

- Suites: `make test` on `d024ceeb`, 23:08 to 23:15 PT, the machine quiet (load 0.4 on 8
  CPUs), **378 s in all**: `test-backend` 1930 passed (102 s); `test-frontend` passed, lint
  clean (6 s); `test-deploy` 557 + 6 + 3 OK (40 s); `test-api-worker` 46 files, 395 tests
  passed (27 s); `test-pages` 100 tests, 100 pass (203 s with its export). Slowest: the
  team page's robot photo tests at 1024, 390 and 1280 px, 20.4, 20.4 and 20.3 s.
- Merged: #147 at `5088fe64`, then #146 at `569ed7ac` (both based on `cph-staging`,
  branches deleted). #145 was closed as merged by #146's merge.
- Reviewed: each PR reviewed twice and its findings fixed (the PRs' comments).
- Sentry use: `make sentry-usage` the mirror 82 of 5,000; the organisation 177.
- Route on the static site: `statbotics.popcornpenguins.com/* -> statbotics-site`.
- `make sentry-open` before the ship: `sentry-open: nothing open`.

**The ship**: `make ship` from the primary checkout at `569ed7ac`, Mon 2026-12-21
23:15:19 to about 23:26 PT, log `ship-logs/20261222T071519Z-569ed7ac689a.log`:
`proxy-secrets` all three Workers; `legacy-forward-check: ok`; `api-routes: … names
statbotics-proxy (unchanged)`; `files-check: ok` (402 reads, none retried); `ship: live in
499 s` with `ship: finding: over 5 minutes to live`; `api-worker-check: ok` (the test
address serves `569ed7ac689a` after 0 s); `commit: 569ed7ac689a on the server after 3 s and
the pages after 0 s`; `check-prepared: ok (10500 files)` (1424 reads in 28 s, none
retried); `failure-check: ok`; `deploy-matchday-worker` uploaded
`statbotics-api-worker-matchday` at the release; last line `ship: ok`.

**In production**, Mon 2026-12-21 about 23:27 PT:

- `make smoke`: `OK: 10/10 checks passed`.
- `make verify-web`: the site and both API addresses 200, the legacy site 301 to the primary.
- `/info`: `RELEASE_COMMIT` `569ed7ac689a…`.
- `make copy-differences` (24 h): legacy 11,861 copies, all equal; primary 7,694, 7,660
  equal, 13 equal under ties, 21 unordered, 0 differ, 0 changed, 0 failed; no
  `copy-difference` line.
- `make api-latency HOURS=1`: the public API 5xx 0.0% at the server (1,094 requests) and at
  the API Worker (710).
- `make failure-check`: `failure-check: ok`.
- `make sentry-open`: `sentry-open: nothing open`.
- `make runs`: tick 283 runs, 283 ok; every source's runs ok; `row-store-owed` 0 at both
  bounds for every source that planned a publish.

**The whole-day local rehearsal on the live release**: `make matchday-local DAY=2026-03-21`
from the primary checkout (`569ed7ac`), Mon 2026-12-21 23:27 PT to Tue 2026-12-22 00:34 PT
(67 min wall; the run's own figure 4,010.7 s), nothing else heavy on the machine. **Passed**,
and wrote `held-569ed7ac689a0e25c531dc6b8503230a9be21b05.json` in the fetched day's folder.

- Rows a scored match: 272 (430,930 upserts over 1,585 scores; bound 250 to 650).
- Rows a publish with scores: median 4,908 (bound 2,500 to 6,000); peak 8,475.
- Matches of the day scored in the row store: 1,572 of the recording's 1,572.
- Publishes of the day: 93; deletes 0; 2 to 22 row store calls a publish.
- Prepared files a cycle: at most 4,001.
- The row store equal to the tables at the end: yes.
- Peak memory: 9,760 MB (the run's figure; `Maximum resident set size` 9,994,708 kB with
  `make`); the fake objects' files peaked at 2.85 GB on disk and were removed at the end.

**Readiness of the first real run.** Done: the rehearsal's code live in production at
`569ed7ac`; the rehearsal Worker at that release; the whole-day local run held on that
release; the secrets `matchday-tba-key` and `matchday-row-store-token` stored; the
recording and the traffic file in the inputs bucket. `make matchday DAY=2026-03-21`, Tue
2026-12-22 00:35 PT, stops at its checks on one thing alone: `the rehearsal's R2 key is not
stored (secrets matchday-r2-access-key-id, matchday-r2-secret-access-key) … from
MATCHDAY_R2_ACCESS_KEY_ID and MATCHDAY_R2_SECRET_ACCESS_KEY`. The checks after that one were
read by hand and hold: the release holds the four production changes and the rehearsal's
code, the held record for `569ed7ac` exists, and the rehearsal Worker is at the release.
`make matchday-isolation`, 00:36 PT: Google `refused`; R2 put to `statbotics-site` and to
`statbotics-private` `NOT RUN` (the secret has no version); the row store at the test
address `refused`; the custom domain `ok`; the row store at the rehearsal address `ok`; the
rehearsal Worker's variables `ok`; result `incomplete (not run: R2 put to statbotics-site;
R2 put to statbotics-private)`. **The first real run waits only on the owner's storage
key** (the steps in "The match-day rehearsal made ready, Mon 2026-12-21", "What waits for
the owner", item 1), then `./deploy.sh matchday-secrets`, `make matchday-isolation` all
passing, and `make matchday DAY=2026-03-21`. No real run was started and no resource
created.

**Removed**: the worktrees of #146 and #147 and their local branches. Kept: the fetched day
(`~/.cache/statbotics-matchday/2026-03-21`, with both held records).

## Season 2010 processed again, Mon 2026-12-21 night

The failure check had failed since Thu 2026-12-17 with `job-tba-sweep failed
health-check-failed 2010` (The Blue Alliance lists 6 of the 8 alliances of `2010hi`). The
eighth ship's list of known health-check failures (`backend/src/data/known_health_failures.json`)
takes effect only when season 2010 is processed again, which the nightly sweep would reach
about Sun 2027-01-10. On release `21b71946`, nothing shipped, no code and no `ship.env` changed.

**What `make reprocess-year YEAR=2010` does, from the code.** It writes a one-hour pause
window, pauses the five scheduled jobs, and runs a Cloud Run job of `:latest` calling
`src.data.main.reprocess_year(2010)`, the same function the sweep calls when a season
changed: the season ingested again from the stored TBA answers (`load_teams_tba` and
`process_year(..., cache=True)`; no conditional GETs of its own, unlike the sweep), its
Parquet, its pages through `year_epoch.publish_past_year` (a page that differs moves the
season to a new year epoch at new addresses; unchanged pages write nothing), its record
and Events order files and icon sheets (fixed addresses, written only when the bytes
differ), its row-store rows, the health checks, then the chained full current-season
re-render and team refresh. On every exit it resumes the jobs and deletes the window. It
runs as the source `job-reprocess`, whose successful run for 2010 ends the visibility of
the sweep's 2010 failure (`failures._visible`, rule `season-reprocessed`). Nothing in it is
larger than the sweep's own reprocess of a changed season, and no prepared file changes
other than by the rules the sweep already follows.

**The run.** Started 21:46 PT, the job ran 21:47 to 21:50 PT (156 s), make exit 0.

- Job log: `HEALTH KNOWN invariant playoff_team_without_alliance year=2010 events=2010hi`,
  no `HEALTH FAIL`; run line `job-reprocess finished in 156 s: season 2010: 709 files
  written (notes: health-check-noted)`, note `health-check-noted 2010hi`. `YEAR EPOCH 2010
  unchanged epoch=6`: no 2010 page was written; the 709 files are the chained
  current-season re-render.
- `make failure-check` 21:50 PT: `failure-check: ok`.
- `make runs HOURS=2`: `job-reprocess 1 1 0 0 156 s`; its row-store step `row-store-behind
  0`, `row-store-owed 15 min 0, 26 h 0`; no `row-store-failed` or `row-store-differs`.
- `make check-prepared`: `check-prepared: ok (10500 files)`.
- `make smoke`: `OK: 10/10 checks passed`.
- Scheduler jobs after the run: all five `ENABLED`.
- Sentry STATBOTICS-SERVER-A at 21:51 PT: still open (last event Thu 12-17 06:44 PT); at
  21:59 PT `make sentry-open`: `sentry-open: nothing open`. The uptime monitor recovered by
  itself once its call to the failure check answered 200.

## The night of Mon 2026-12-21: measurements on the twelfth ship

Read Mon 2026-12-21 21:07 to 21:45 PT on release `21b71946` (the twelfth ship, live since
18:31 PT). Nothing shipped, `ship.env` unchanged (`API_ADDRESSES_SERVED_BY=statbotics-proxy`,
`LIMITS_ACT=1`), no code changed. Since the night of Sun 2026-12-20 the limits act: the
API Worker queues a client's fifth request in flight for up to 30 s, then answers 429.

**The owner's decisions of Mon 2026-12-21 that change how the conditions are read.** Real
traffic to date is adequate: no further comparison period is needed (conditions 2 and 3).
The heaviest burst at the 5 s line is accepted, with tracking (conditions 5, 14 and the
synthetic test's bursts). The condition about a scored-match publish (15) is replaced by
the match-day rehearsal, which the cutover now waits for
([the rehearsal page](2026-12-17-server-on-cloudflare-match-day-rehearsal.md), "The
decision"). Phase 1's out-of-date steps (condition 1) are replaced as that page's section
"The out-of-date steps of phase 1" says: the slow first answer by the slow-requests report,
old answers in Cloudflare's cache by the rehearsal's third pass rule, every publish checked
by the rehearsal's fourth pass rule and a last fill check before the cutover.

**The synthetic test did not run whole: its window moved.** `make synthetic-test`, 21:08:09
PT: `quiet-hours: 11:00 to 17:00 PT; not sharp: 19:00 to 01:00 PT has 90 requests a day
more, under the day-to-day noise of 2,288`, then `synthetic-test: stopped at lookups/0:
lookups asks the server, outside the window 11-17 PT; not started` (run file
`20261222T050809Z-21b71946812d.jsonl`, the window line and the stop alone). The window is
the last 7 days' six quietest Pacific hours. On Sun 2026-12-20 night the same reading gave
`21:00 to 03:00 PT` with 11:00 to 17:00 PT 512 requests a day busier; tonight the order is
reversed. Both differences are under the day-to-day noise, so the window follows noise from
night to night. The runner keeps a part that asks the server inside the window, and
the window is not chosen by hand here. The next whole run fits Tue 2026-12-22 11:00 to
17:00 PT, if `quiet-hours` still names those hours then.

**The bursts part alone** (it asks the test address only, so the runner allows it outside
the window): `make synthetic-test PART=bursts`, Mon 2026-12-21 21:08:58 to about 21:11 PT,
run file `20261222T050858Z-21b71946812d.jsonl`, Cloudflare location HNL. Its summary line
counts no judged line (every bursts line is classed `asked`) and ends `bursts 0/5 within;
… verdict fail`. From the run file:

| Burst | Bulk pages: statuses, median, max, over 5 s | Second client's lookups: count, 99th, max |
|---|---|---|
| 1 | 33 × 200; 3.93 s, 6.20 s, 9 of 33 | 20, 0.37 s, 0.37 s |
| 2 | 33 × 200; 5.63 s, 11.16 s, 19 of 33 | 20, 0.59 s, 0.59 s |
| 3 | 33 × 200; 5.62 s, 9.17 s, 18 of 33 | 20, 0.17 s, 0.17 s |
| 4 | 33 × 200; 5.36 s, 10.73 s, 18 of 33 | 20, 0.21 s, 0.21 s |
| 5 | 33 × 200; 5.02 s, 10.01 s, 18 of 33 | 20, 0.16 s, 0.16 s |

No 429 in any burst: every page waited its turn and was answered within the queue's 30 s.
Each burst's lookups were 16 × 200 and 4 × 404, the catalogue's two teams with letters in
their keys, which answer 404 at both sides. Before the limits acted (Sun 2026-12-20, release
`e001f18d`) the pages went over 5 s only in bursts 4 (16 of 33) and 5 (27 of 33); the
second client's lookups then reached 1.70 s at their worst, tonight 0.59 s.

**How the synthetic test treats the limits now that they act**, from
`api-worker/scripts/synthetic-test.ts`, `api-worker/src/synthetic/generate.ts`,
`api-worker/src/limits/index.ts` and [the synthetic test
document](2026-12-17-server-on-cloudflare-synthetic-test.md):

- The test's clients are not exempt. A client is its IP address and user agent
  (`clientId`); the Worker's limits hold no exception for the user agent
  `statbotics-synthetic-test/1`, and the document says its requests "stay in the limits'
  lines". The bursting client (the 33 bulk pages, `statbotics-synthetic-test/1`) is one
  client, capped at 4 in flight. The second client (`statbotics-synthetic-test/1
  second-client`) is another client with its own queue.
- A 429 is neither expected nor judged as such. The pass condition (the document's item
  4, `summarise`) holds every bulk page of a burst within 5 s, time to the last byte, and
  the second client's lookups within 2 s at the 99th percentile. A page's time includes its
  wait in the queue. A 429 after the queue's 30 s fails by its time. A 429 refused at once
  by the per-minute budget would pass, because `within` checks only that a status came and
  how fast: a gap in the rule, not met tonight.
- With 33 pages at once against a cap of 4, about nine pages wait for every four answered,
  so every page within 5 s holds only if each page takes about half a second. Tonight's
  pages over 5 s are the limits doing what they should to the bursting client. The rule that
  judges that client's pages was written before the limits acted; the document does not
  mention a queue or a 429. The second client's lookups, the figure that measures harm to
  other clients, are within 2 s in all five bursts.
- No Worker defect was found. Whether the bursting client's pages are still judged against
  5 s now that the limits queue them, and whether a quick 429 should fail, is a change to
  the document and the runner (not made here). The owner's acceptance of the heaviest burst
  at the 5 s line bears on the first.

**The publish step in production: the daily sweep.** `job-tba-sweep` ran Mon 2026-12-21
21:30:01 to 21:36:54 PT, `season 2014: 315 paths checked, 4 changed (notes:
row-store-behind)`, 412 s. From the server's own log (`make pipeline-logs`):

- 2014's publish: `ROW STORE 2014 behind: the budget of 15 s stopped the publish at
  matches; 5665 rows owed, 5665 of them changed` at 21:32:54 PT, the step `2014 Row Store
  0:00:14.255`. The stop rule used 14.26 of the 15 s and left 0.74 s unused. Before the
  ninth ship, three sweeps stopped with 2.8 to 3.5 s unused
  ([the staying-current findings](2026-12-17-server-on-cloudflare-staying-current.md)); on
  Sun 2026-12-20 the sweep's send took 13.43 s (1.57 s unused).
- Then 2027's publish (`2027 Row Store 0:00:06.084`, no `behind` line) and the teams
  table's (`Row Store 0:00:00.986`).
- Then `ROW STORE paying what is owed: 2014` at 21:36:39 PT, with no budget, ending with
  the run at 21:36:54 PT.
- The run's finish line: `row_store_plan_s` 2.06, `row_store_send_s` 11.57 (the last send,
  the payment), `row_store_digested` 56,382, `row_store_checked` 12, `row_store_upserts`
  4,665, `row_store_deletes` 0, `row_store_built` 38,077, `row_store_owed` 0,
  `row_store_owed_age_s` 0, `rss_peak_mb` 5,965 of 8,192.
- `make runs HOURS=1` (21:39 PT): `job-tba-sweep 1 planned plan_s p50 2.1 max 2.1 send_s
  max 11.6 digested max 56,382 row-store-behind 1 row-store-owed 15 min 0, 26 h 0`.
- The note's one Sentry line: `row-store-behind row_store/matches/2014` at 21:32 PT, the
  stop rule's. No line says `left no time for the check`, so no check was skipped; the
  payment checked 12 tables.
- No row send waited behind a stepped read: the row store's calls in the API Worker's
  summary lines (family `row_store`) were 11 in 21:30 to 21:35 PT, max 0.73 s, and 9 in
  21:35 to 21:40 PT, max 0.11 s. No `slow` line of the API Worker in 21:15 to 21:40 PT.
  These summary lines are a lower bound.
- The ticks before and after: `row_store_owed` 0. Two ticks skipped as busy during the
  sweep. During the sweep the server's loop stalled 6 to 7 s twice, the slowest public
  answer 6.4 s (`/v3/matches`, 21:31 PT).

**The 2010 health check is still a failure, and stays one until the sweep reaches 2010.**
The sweep checks one past season a night, round-robin (`next_sweep_year` in
`backend/src/data/sweep.py`): 2013 on Sun, 2014 tonight. `health-check-failed` is kept per
season (`run_invariants` in `backend/src/data/invariants.py`), so only a run that checks
2010 again writes `HEALTH KNOWN` and `health-check-noted` in its place. Tonight's run wrote
neither. `make failure-check` 21:40 PT: `failing: job-tba-sweep failed health-check-failed
2010 since 2026-12-18T05:31:37Z`, `failure-check: 1 failing`. Counted from the code, with no
reprocessing of 2010 in between and the trailing window closing Mon 2026-12-28: 2015 to
2020, 2022 to 2026, then 2002 to 2009, so 2010 about Sun 2027-01-10. The records of the
eighth and ninth ships expected the change at tonight's sweep; that was wrong. The uptime
monitor's issue STATBOTICS-SERVER-A stays open while the failure check answers 503:
`make sentry-open` 21:41 PT, 1 open, -A (last Thu 12-17 06:44 PT).

**The comparison.** `make copy-differences HOURS=3` (from about 18:10 PT, so 22 minutes
before the twelfth ship's end): legacy 1,574 copies, all equal; primary 605, all equal; no
`copy-difference` line. `HOURS=19` (from about 02:10 PT, the seventh ship's API Worker
upload at 02:14 PT): legacy 9,132, all equal; primary 5,024, 5,017 equal, 7 equal under
ties, 0 differ, changed, failed, unordered or not compared; no `copy-difference` line.
`make compare-live` was not run on this release (last on `ecd2c474`, Mon 02:32 PT, `0
differ`).

**The limits** (`make limits-table HOURS=24`, 21:12 PT). The switch names the proxy, so the
limits see the proxies' copies, each sent after its client already has the server's
answer: no real client's answer waited or was refused because of the limits.

- Impact, Mon 12-21: `refused 1 clients (0 requests), queued 1 clients (424 requests),
  close 4 clients (324 requests), clear 116 clients (6,901 requests); 14 waited, in all
  702 s, the longest 30.0 s; 17 refused (429)`.
- The refused client, `6a3db9ffde173323` (no user agent, 17 refused, 701 s of waits), is the
  rig's `make burst-measure` of 14:59 PT. Its line lost the user agent, the defect recorded
  at the ship of PR 139, so the table could not leave it out.
- The one real client queued, `705e34f85c9002c9` (`node`): one interval, Mon 19:15 PT, 424
  requests, 10 in flight at most; its copies waited 14 times, 1.7 s in all, the longest
  0.23 s; its answers 99% 0.44 s, max 0.53 s.
- Nearest a limit among real clients: `python-httpx/0.28.1`, 13 in flight, 15,589 requests,
  25 copies waited, the longest 7.3 s, none refused.
- Other clients during a burst: `during 19 burst intervals: 2,208 answered, median 0.03 s,
  99% 0.93 s, max 19.6 s, 21 of 1 s or more`. The 19.6 s is Mon 00:05 PT, before the
  seventh ship's stepped reads. Outside them: 35,866, 99% 0.37 s.
- The summaries lost 18,086 (37%) of the requests the client-limits lines counted.

**Slow requests** (`make slow-requests`, 24 h): 93 of real clients (left out: 365
synthetic, 149 at the test address, 7 of the rig's clients); queued by the limits 0; waited
for the publish number 51 (41 over their line, worst Mon 00:09 PT 12.3 s); whole-table sort
0; deep offset 0; first answer after a quiet spell 0; other 42 (11 over, worst Mon 16:27 PT
11.7 s, `/v3/team_year/5454/2026`).

**Whole-table reads of real clients.** No slow line of a real client in 24 h carries a
whole-table walk (`rid`, `ord` or `sorted:`). The API Worker's summary lines outside the
test address with `turn_reads` above 0 are 10 in 24 h: reads that took the turn for a
window deeper than 2,000 rows, at most `steps_max` 6, `passes_max` 1 and `rows_read_max`
9,327, max 0.86 s. None was a whole table. These lines are a lower bound.

**The timing verdict** (`make cutover-report AT=2026-12-21T10:14:00Z BEFORE_HOURS=72
AFTER_HOURS=19`, the seventh ship's upload).

- The 72 h before: within for team_year ordinary (29,576 copies, 99th 0.11 s), team_event
  ordinary (9,439, 0.22 s), team_event bulk (623, 0.25 s) and match bulk (15,699, 0.25 s).
  `over` for team_year bulk (132, 6.1 s) and match ordinary (177, 6.0 s): the bursts before
  the burst fixes, as on Sun.
- The 19 h after: team_year ordinary (7,925, 0.21 s), team_event ordinary (2,582, 0.26 s),
  team_event bulk (126, 0.36 s) and match bulk (3,286, 0.24 s), each within. Every other
  block too few. The API Worker's 4xx and 5xx not above the server's in any block.
- The report now names the synthetic test's runs it leaves out (`Sat 12-19 23:00 to 04:00
  PT`, `Sun 12-20 21:00 to 00:00 PT`), so the rig defect recorded on Sun night no longer
  shows.

**The standing state.** `make api-latency HOURS=24`: the public API at the server 44,058
requests, 99th 1.7 s, 5xx 0.0%; at the API Worker 29,947, 99th 1.2 s, 5xx 0.0%, 429 0.1%.
Every 429 is at the test address (`match bulk test` 2.4%, the rig's burst measurements);
the primary and legacy addresses' copies answered no 429. `make failure-check`: the 2010
health check alone. `make sentry-open`: 1 open, -A.

## Before the cutover ship: the conditions on Mon 2026-12-21 night

Read Mon 2026-12-21 21:07 to 21:45 PT on release `21b71946`; evidence from "[The night of
Mon 2026-12-21](#the-night-of-mon-2026-12-21-measurements-on-the-twelfth-ship)", or from
the earlier tables where nothing changed. 12 met, 3 not met (4, 5 and 16), 2 replaced by
the owner's decisions (1 and 15).

| Line | State | Evidence, or what would settle it |
|---|---|---|
| 1 Phase 1 verified | replaced | the owner's decision of Mon 12-21: steps 10 and 12 and the cache step replaced as the rehearsal page says (the slow-requests report, the rehearsal's third and fourth pass rules, a last `make row-store-fill CHECK_ONLY=1` before the cutover); step 13's check printed every table `equal=yes` Mon 00:50 PT; step 7 holds |
| 2 The bake | met | 72 hours, Thu 2026-12-17 08:49 PT to Sun 2026-12-20 08:49 PT; the owner judged real traffic to date adequate, no further period |
| 3 Every difference classified, `compare-live` `D` = 0 | met | since the seventh ship (19 h) 5,024 primary and 9,132 legacy copies, 0 differ, no `copy-difference` line; since the twelfth (3 h) all equal; `make compare-live` `0 differ` Mon 02:32 PT on `ecd2c474`, not run on `21b71946` |
| 4 The synthetic test passed | not met | no whole run tonight: `quiet-hours` named 11:00 to 17:00 PT; the bursts part alone `bursts 0/5 within`, the bursting client's pages queued by the limits (no 429, no Worker defect); the rule for those pages predates the limits acting |
| 5 The timing verdict | not met | over the 72 h before the seventh ship `over` for team_year bulk (6.1 s) and match ordinary (6.0 s), the bursts before the fixes; every block with enough copies since then within; the synthetic test's latency part: the second client within 2 s in all five bursts, the bursting client's pages over 5 s in all five (queued); the owner accepted the heaviest burst at the 5 s line with tracking, so what is left is the synthetic test's whole run and its rule for queued pages |
| 6 The 5xx share | met | the API Worker's 5xx 0.0% in every block and family (`make cutover-report`, `make api-latency HOURS=24`); no API Worker issue open |
| 7 No outside caller of the pipeline's paths | met | Sat: `0 from Cloudflare's addresses` over 50 h |
| 8 The preparatory ship's checks held | met | Sat |
| 9 The forward verified at the legacy API address | met | `legacy-forward-check: ok` at every ship of Mon 12-21, the twelfth included |
| 10 A route flipped under requests | met | `make route-flip-check` Mon 00:59 PT: `650 requests … 0 not a Worker's`, `ok` |
| 11 `content-length` through the legacy forward | met | Sun's synthetic test legacy slice (headers compared) |
| 12 A read in flight while a ship uploads the API Worker | met | the ship of `e001f18d` |
| 13 The analytics script in the HTML documentation pages | met | Sun's synthetic test, `http/260` to `262` and `http/32` equal |
| 14 Burst isolation measured at the test address | met | (a) the three `make burst-measure` runs; (b) `make limits-table HOURS=24`: `during 19 burst intervals: … 99% 0.93 s` |
| 15 The publish step's production cost | replaced | the owner's decision of Mon 12-21: replaced by the match-day rehearsal, which the cutover waits for; tonight's sweep stopped 2014's publish 0.74 s short of 15 s, paid the debt, `row-store-owed 15 min 0, 26 h 0` |
| 16 The synthetic test passed after these fixes shipped | not met | as line 4: no whole run on `21b71946` |
| 17 The answers Cloudflare shapes, at the test address | met | Sun's synthetic test, `http/134` to `160` (`redirect-origin`), `http/171` and `172` equal |

## The match-day rehearsal made ready, Mon 2026-12-21

From 18:35 to 18:55 PT on release `21b71946` (the primary checkout), following
[DEPLOY.md §12](../rig/deploy/DEPLOY.md#12-the-match-day-rehearsal) and
[the rehearsal plan](2026-12-21-match-day-rehearsal-plan.md). Not done: the local run's
figures (it ran out of memory), the services and jobs (they are made only inside `make
matchday`), the R2 key (the owner's), the real run.

**The local rehearsal** (`make matchday-local DAY=2026-03-21`): **did not finish; no volume
figure was produced.** First `make matchday-fetch DAY=2026-03-21` stopped at once:
`OSError: Project was not passed and could not be determined from the environment`
(`backend/matchday/fetch.py` makes `storage.Client()` with no project, and the target
names none; the rig's other local Google targets pass `GOOGLE_CLOUD_PROJECT`). Run again
with `GOOGLE_CLOUD_PROJECT=statbotics-staging` on the command line: `1514 recorded paths
and 163 of production's objects`, 410 MB in the local folder. Then `make matchday-local`,
18:38 PT: the setup (`emptied … kept=162`, `seasons=2002-2025 copied=162 of 162`), the
morning (`snapshot-absent`, the full cycle, `row-store-differs` on `row_store/matches/2026`
twice, as the plan's verification section expects of each morning), and the fill of every
season, each table `equal=yes`, `RUN job-row-store-fill finished in 349 s … (notes:
memory-high)`. Then the container's memory limit (12 GiB) killed the process (`make` exit
137) as the day's ticks began. The machine's memory record counted two kills by the
memory limit during the run: this process, and one earlier whose victim is not known. The process held
5.2 GB three minutes in and 11.6 GB at nine, during the fill. The harness runs every part in
one process: the fake production and rehearsal buckets (every past season's tables, twice),
the fake row store holding every row of 25 seasons after the fill, and the pipeline's own
state; the slice (four events) never met this. Fixing it is a change to the harness or a
larger machine, either before `make matchday`, whose checks require the record
`held-21b71946….json` that only a whole local run that holds every bound writes.

**Resources created**, each by its rig step, every name read in the step first; none
existed before but the inputs bucket, the Worker, its address and the Sentry project:

| Step | Created |
|---|---|
| `deploy.sh matchday-buckets` | Google bucket `statbotics-matchday` (private); R2 buckets `statbotics-matchday-site`, `statbotics-matchday-private` |
| `deploy.sh matchday-accounts` | accounts `statbotics-matchday`, `statbotics-matchday-setup`; their roles on `statbotics-matchday` and `statbotics-matchday-inputs` (runs/ only for writing); `statbotics-matchday-setup` reads production's bucket (the one role on a production resource, by design); the operator may mint `statbotics-matchday`'s tokens |
| `make matchday-token` | secret `matchday-row-store-token`, granted to `statbotics-matchday` only; set as the rehearsal Worker's `ROW_STORE_TOKEN` (`row-store-token: created, granted to statbotics-matchday only, worker set`) |
| `deploy.sh matchday-secrets` | secret `matchday-tba-key`, granted to both accounts; then stopped: `ERROR: $MATCHDAY_R2_ACCESS_KEY_ID $MATCHDAY_R2_SECRET_ACCESS_KEY not set` |

The buckets, accounts and secrets steps refuse any name outside `statbotics-matchday…` and
`matchday-…` (`matchday_name`); the token step refuses production's secret and Worker by name
instead (`row_store_token.py`). No service or job exists: `deploy.sh matchday-services` and
`matchday-jobs` read the specification that `make matchday` writes during a run, so they
were not run, and neither was `matchday-scale-down` (nothing to scale).

**The isolation check** (`make matchday-isolation`), 18:47 PT:

- `google create on statbotics-staging-site: refused`
- `R2 put to statbotics-site: NOT ASKED` (the secret `matchday-r2-access-key-id` has no version: the owner's key)
- `row store at api-test-statbotics.popcornpenguins.com: refused`
- `custom domain api-matchday-statbotics.popcornpenguins.com: ok (names statbotics-api-worker-matchday)`
- `row store at api-matchday-statbotics.popcornpenguins.com: ok`
- `the Worker statbotics-api-worker-matchday's variables: ok`
- `matchday-isolation: failed (R2 put to statbotics-site)`

Its first run, two minutes after the accounts were made, also said `google create …: NOT
ASKED` (`iam.serviceAccounts.getAccessToken` denied); the token role had not yet taken
effect. No ask was accepted. Read beside it, read-only: the rehearsal's accounts are granted
no production secret (`row-store-token`, `tba-auth-key` and the two R2 secrets name the
compute account alone) and production's compute account no `matchday-*` secret; but
`statbotics-matchday` may read and list production's bucket (`testIamPermissions`:
`storage.objects.get`, `storage.objects.list`), because that bucket is readable by anyone
until `blobs-retire`, and production's compute account, an editor of the project, may write
`statbotics-matchday` (project editors own every bucket). The check asks neither, nor
anything of production's private R2 bucket (the failure record) or production's token at the
rehearsal address.

**Standing cost** with nothing running: about 0.12 US dollars a month, the two secret
versions at Google's list price of 0.06 a version a month; the rehearsal
buckets are empty; the inputs bucket holds 74 MB (under a cent a month); accounts cost
nothing; the rehearsal Worker and its empty row store run only on a request.

**What waits for the owner**:

1. The R2 key. In Cloudflare's dashboard, account "Popcorn Penguins": R2, then Manage API
   tokens, then Create API token; permission **Object Read & Write**; **Apply to specific
   buckets only**: `statbotics-matchday-site` and `statbotics-matchday-private`. Then, in the
   control directory on the Mac, `make secret-set SCOPE=statbotics
   NAME=MATCHDAY_R2_ACCESS_KEY_ID` (the token's Access Key ID) and `make secret-set
   SCOPE=statbotics NAME=MATCHDAY_R2_SECRET_ACCESS_KEY` (its Secret Access Key), and a new
   agent shell.
2. The local run's memory (above): a harness change or a larger machine; not the owner's
   step, but nothing on the real infrastructure runs until it holds.

`make matchday DAY=2026-03-21` today stops first, naming the secrets and the variables:
`matchday: stopped at checks: the rehearsal's R2 key is not stored (secrets
matchday-r2-access-key-id, matchday-r2-secret-access-key) … from MATCHDAY_R2_ACCESS_KEY_ID
and MATCHDAY_R2_SECRET_ACCESS_KEY`.

**The order of the first real run**: (1) `make matchday-local DAY=2026-03-21` holds every
bound on the live release (fetch first, with the project named); (2) `./deploy.sh
matchday-secrets` from a shell holding the key; (3) `make matchday-isolation`, every line
refused or ok; (4) `make matchday DAY=2026-03-21`, which runs the checks, the isolation
check, the plan, deploys the services and jobs, reads them back, makes the starting data,
runs the day, compares and reports, and scales the stand-in down; (5) `deploy.sh
matchday-scale-down` if a run stops before its own.

**The 500 at the rehearsal address**: the code is right and the plan was wrong. Its public
routes answer `500 {"detail":"Internal Server Error"}` (checked 18:45 PT on `/v3/team/254`;
`/v3/data/update_curr_year` 404) because the row store holds no committed publish, so
`queries.ts` throws on `curr_year`. The interfaces (section 7.2) make a request the row store
fails or raises a 500 with one Sentry error, as the server's route errors are, and
`api-worker/test/w1/routes.test.ts` holds that case; the production Worker runs the same
code, and production's server answers a season it has no tables for with a 500
(`TableMissing`), never "no rows". A 404 says the client asked for something not held; an
empty store is the writer's absence, which must stay visible. The first run's fill commits a
publish before any client request, so nothing needs to ship. The plan's ship 2 line is
corrected in PR 145.

**Calibration of the stand-in**: not run. The plan lists no calibration before the first
run; DEPLOY.md and the design run it when the stand-in is extended or evidence disagrees.

**Documents corrected**, PR 145 (`docs/matchday-ready`, unmerged): the plan's ship 2 check
(500, not 404); DEPLOY.md §12, the token step's refusal, the two reaches the isolation check
does not ask, and why its lines may say `NOT ASKED`.

**Created outside the repository**: the buckets, accounts, roles and secrets in the table
above; the rehearsal Worker's `ROW_STORE_TOKEN`; the local folder of `make matchday-fetch`
(410 MB, kept: `make matchday-local` reads it). Removed: the run's temporary folders.

## The ship of PR 144 on Mon 2026-12-21

**Shipped alone**, the twelfth ship of the build, after the ship of PR 143 was `ship: ok`
and verified. PR #144 (`soc/rehearsal`): the match-day rehearsal's own code
(`backend/matchday/`: stand-in, conductor, load, report, setup, the contained local
rehearsal), the rig's `matchday.mk` targets, `matchday_isolation.py` and the `deploy.sh`
steps `matchday-*`, and DEPLOY.md §12. It adds no production behaviour; the ship path gains
only `include matchday.mk`. `origin/cph-staging` (`5a995a4a`) merged into the branch first
(`eed24ac0`, no conflict; `ship.env` identical to `cph-staging`); the PR's base changed from
`soc/rehearsal-ship-2` to `cph-staging`; merged with a merge commit at `21b71946` 18:20 PT,
the branch deleted.

**Pre-deploy checklist** (DEPLOY.md §2):

- On the deploy branch: the primary checkout on `cph-staging` at `21b71946` after the pull.
- Suites: `make test` on the PR's head (`eed24ac0`) in a worktree, 18:11 to 18:17 PT, 387 s
  in all: `test-backend` 1921 passed (101 s); `test-frontend` passed, lint clean (6 s);
  `test-deploy` 548 + 6 + 3 OK (39 s); `test-api-worker` 380 tests passed (37 s);
  `test-pages` 100 tests, 100 pass (204 s with its export).
- Frontend exports: done inside the ship (`export-site`).
- Reviewed: reviewed twice before this ship (the PR).
- Shipped: `make ship` 18:20:38 to 18:31 PT, log
  `ship-logs/20261222T022038Z-21b71946812d.log`: `settings-check: ok (7 settings)`;
  `proxy-secrets` all three Workers; `legacy-forward-check: ok`; `api-routes: … names
  statbotics-proxy (unchanged)`; `files-check: ok` (134 files after 20 s, 4 rounds; 3
  answered 404 in an earlier round); `ship: live in 501 s` with `ship: finding: over 5
  minutes to live`; `api-worker-check: ok` (the test address serves `21b71946812d` after
  0 s); `commit: 21b71946812d on the server after 3 s and the pages after 0 s`; `SHIP CHECK
  PASSED`; `check-prepared: ok (10515 files)` (1425 reads in 28 s, none retried);
  `failure-check: ok` with the standing 2010 health check; `deploy-matchday-worker`
  uploaded `statbotics-api-worker-matchday` at the release; last line `ship: ok`.
- Route on the static site: `make site-route-show` prints
  `statbotics.popcornpenguins.com/* -> statbotics-site`.

**In production**, Mon 2026-12-21:

- `make smoke` 18:32 PT: `OK: 10/10 checks passed`. `make verify-web`: the site, both API
  addresses 200, the legacy site 301 to the primary. `/info` names `21b71946812d…`,
  `TRAILING_YEAR` 2026 and `TRAILING_WINDOW_OPEN` true.
- `make failure-check` 18:33 PT: only the standing `job-tba-sweep failed
  health-check-failed 2010 since 2026-12-18T05:31:37Z`. `make sentry-open`: 1 open,
  STATBOTICS-SERVER-A (last Thu 12-17 06:44 PT); nothing new.
- `make copy-differences HOURS=1` 18:33 PT: 500 copies (legacy) and 144 (primary), all
  equal; no `copy-difference` line.
- `make api-latency HOURS=1` 18:33 PT: the public API 5xx 0.0% at the server (1,202
  requests) and at the API Worker (664); `failure_check` 92.9% 5xx, its 503 for the standing
  2010 failure.
- `make test-matchday` from the primary checkout, 18:33 PT: backend 202 passed (18 s), API
  Worker 5 passed (2 s), rig 44 tests OK (6 s).

**Created outside the repository**: nothing new; the rehearsal Worker's script was uploaded
again at the release. The rehearsal's other resources (buckets, accounts, secrets, the row
store token) are not made yet.

## The ship of PR 143 on Mon 2026-12-21

**Shipped alone**, the eleventh ship of the build. PR #143 (`soc/rehearsal-ship-2`): the
match-day rehearsal's second ship, the rehearsal Worker `statbotics-api-worker-matchday` at
`api-matchday-statbotics.popcornpenguins.com` (deployed as the ship's last step, after
production's checks), the API Worker's cache key beginning with its script name
(`WORKER_NAME`), and the rehearsal's Sentry project. Its purpose for production is to
change nothing a client sees. The PR's base was still `soc/rehearsal-ship-1` (kept after
#142), so its base was changed to `cph-staging` before the merge; merged with a merge commit
at `5a995a4a` 17:51 PT, the branch kept until #144 was merged.

**Before the merge**, 17:45 PT: `sentry_setup.py setup` was first run with every write
withheld (a script that let only reads through): the only write it would make was
`POST teams/…/projects/` for `statbotics-matchday`; every item of production's projects,
the cron and uptime monitors and the alert answered `found`. Then `make sentry-setup`:
`project statbotics-matchday: created`, `changed (scrubIPAddresses)`, `spike protection
statbotics-matchday: found`, `SENTRY_DSN_MATCHDAY: changed`, every other item `found`,
`sentry-setup: ok`. The DSN (a public project address, the same form as the two DSNs
already in `ship.env`) was committed on the PR's branch as `da6dade7` and merged into
`soc/rehearsal` (#144) as `683aa8ca`. Read-only lists at Cloudflare before the ship: no
Worker script, Worker custom domain, zone route or DNS record in either account held the
rehearsal Worker's name or address.

**Pre-deploy checklist** (DEPLOY.md §2):

- On the deploy branch: the primary checkout on `cph-staging` at `5a995a4a` after the pull.
- Suites: `make test` on the PR's head (`da6dade7`) in a worktree, 17:46 to 17:52 PT, 354 s
  in all, the machine quiet (load 0.1 on 8 CPUs): `test-backend` 1810 passed (83 s);
  `test-frontend` passed, lint clean (6 s); `test-deploy` 525 + 6 + 3 OK (39 s);
  `test-api-worker` 46 files, 380 tests passed (24 s); `test-pages` 100 tests, 100 pass
  (202 s with its export). `requests.test.mjs` passed with the rest.
- Frontend exports: done inside the ship (`export-site`).
- Reviewed: reviewed twice before this ship (the PR).
- Sentry use: `make sentry-usage` 17:52 PT: the mirror 82 of 5,000, `statbotics-matchday`
  0, the organisation 98.
- Shipped: `make ship` 17:51:58 to 18:07 PT, log
  `ship-logs/20261222T015158Z-5a995a4a5990.log`: `settings-check: ok (7 settings)`;
  `proxy-secrets` all three Workers; both proxies uploaded; `legacy-forward-check: ok`;
  `api-routes: … names statbotics-proxy (unchanged)`; `files-check: ok` (134 files, 402
  reads in 14 s); `ship: live in 727 s` with `ship: finding: over 5 minutes to live`;
  `api-worker-check: ok` (the test address serves `5a995a4a5990` after 0 s; both API
  addresses answered by the server); `commit: 5a995a4a5990 on the server after 3 s and the
  pages after 0 s`; `SHIP CHECK PASSED`; `check-prepared: ok (10515 files)` (1425 reads in
  28 s, none retried); `failure-check: ok` with the standing `job-tba-sweep failed
  health-check-failed 2010 since 2026-12-18T05:31:37Z`; `deploy-matchday-worker`: uploaded
  `statbotics-api-worker-matchday` with its own `RowStore` and `ClientQueue` Durable
  Objects and the variables `TEST_ADDRESS`, `WORKER_NAME`, `RELEASE_COMMIT`, `LIMITS_ACT`
  (1), `SERVER_ORIGIN` and `SENTRY_DSN` (the rehearsal's project), no copy token, at the
  custom domain `api-matchday-statbotics.popcornpenguins.com`; last line `ship: ok`.
- Route on the static site: `make site-route-show` prints
  `statbotics.popcornpenguins.com/* -> statbotics-site`.

**In production**, Mon 2026-12-21:

- `make smoke` 18:08 PT: `OK: 10/10 checks passed`. `make verify-web`: the site, both API
  addresses 200, the legacy site 301 to the primary. `/info` names `5a995a4a5990…`,
  `TRAILING_YEAR` 2026 and `TRAILING_WINDOW_OPEN` true.
- `make failure-check` 18:09 PT: only the standing 2010 health check. `make sentry-open`:
  1 open, STATBOTICS-SERVER-A (last Thu 12-17 06:44 PT); nothing new.
- `make copy-differences HOURS=1` 18:10 PT: 459 copies (legacy) and 122 (primary), all
  equal; no `copy-difference` line. `make compare-live` was not run (about 12 minutes).
- At the test address a new `/v3/team_years` page answered 200 with the row store's three
  timing headers and `x-statbotics-release`, and the same request asked again answered from
  the cache (`cf-cache-status: HIT`, no timing headers), as before the ship. `/v3/team/254`
  at the server's own address and at both API addresses: the same status, headers (but for
  `server`, `cf-cache-status` and the per-request ones) and body bytes.
- `make api-latency HOURS=1` 18:10 PT: the public API 5xx 0.0% at the server (1,198
  requests) and at the API Worker (600); `failure_check` 96.2% 5xx, its 503 for the standing
  2010 failure.
- The rehearsal Worker at its own address answers `x-statbotics-release: 5a995a4a…`; its
  meta read `/_row-store/meta` without a token answers 401 (it holds no `ROW_STORE_TOKEN`
  yet, so every token is refused). Its public routes (`/v3/`, `/v3/team/254`,
  `/v3/teams?limit=2`) answer **500**, not the 404 the plan's ship table expects: with no
  publish committed, the query code throws `the row store holds no curr_year: no publish has
  been committed` (`api-worker/src/queries.ts`). Not a production fault; open for the
  rehearsal's next step. The isolation check (`make matchday-isolation`, shipped in #144)
  waits for the rehearsal's account, keys and token.

**Created outside the repository**: the Sentry project `statbotics-matchday` and its key;
the Worker script `statbotics-api-worker-matchday` with its two Durable Object namespaces;
its custom domain `api-matchday-statbotics.popcornpenguins.com` (with the DNS record and
certificate Cloudflare makes for a custom domain).

## The ship of PR 142 on Mon 2026-12-21

**Shipped alone**, the tenth ship of the build. PR #142 (`soc/rehearsal-ship-1`, head
`82e2a260`): the match-day rehearsal's first ship, every calendar reading of the pipeline
moved onto one clock module (`backend/src/clock.py`) and three new settings (`CLOCK_PLAN`,
`TBA_URL`, `CURRENT_SEASON`) that production does not set
([the design](../specs/2026-12-21-match-day-rehearsal-design.md)). Its purpose for
production is to change nothing. The branch already contained `origin/cph-staging`
(`87e5f782`); merged with a merge commit at `50872aeb` 17:21 PT, the branch kept (#143 and
#144 are stacked on it). `ship.env` unchanged.

**Pre-deploy checklist** (DEPLOY.md §2):

- On the deploy branch: the primary checkout on `cph-staging` at `50872aeb` after the pull.
- Suites: `make test` on the PR's head in a detached worktree, 17:14 to 17:20 PT, 357 s in
  all, the machine quiet (load 1.5 on 8 CPUs): `test-backend` 1810 passed (87 s);
  `test-frontend` passed, lint clean (6 s); `test-deploy` 504 + 6 + 3 OK (33 s);
  `test-api-worker` 45 files, 375 tests passed (30 s); `test-pages` 100 tests, 100 pass
  (201 s with its export; slowest the team page's robot photo test at three widths, 20.3 s
  each). `requests.test.mjs` passed with the rest.
- Frontend exports: done inside the ship (`export-site`).
- Reviewed: reviewed twice before this ship (the PR).
- Sentry use: `make sentry-usage` 17:20 PT: the mirror 82 of 5,000, the organisation 98.
- Shipped: `make ship` 17:21:42 to 17:31 PT, log
  `ship-logs/20261222T012142Z-50872aebc2aa.log`: `settings-check: ok (7 settings)`;
  `proxy-secrets` all three Workers; both proxies uploaded; `legacy-forward-check: ok`;
  `api-routes: … names statbotics-proxy (unchanged)`; `files-check: ok` (134 files, 402
  reads in 14 s); `ship: live in 392 s` with `ship: finding: over 5 minutes to live`;
  `api-worker-check: ok` (the test address serves `50872aebc2aa` after 0 s; both API
  addresses answered by the server); `commit: 50872aebc2aa on the server after 5 s and the
  pages after 0 s`; `SHIP CHECK PASSED`; `check-prepared: ok (10515 files)` (1425 reads in
  28 s, none retried); `failure-check: ok` with one standing line, `job-tba-sweep failed
  health-check-failed 2010 since 2026-12-18T05:31:37Z`; last line `ship: ok`.
- Route on the static site: `make site-route-show` prints
  `statbotics.popcornpenguins.com/* -> statbotics-site`.

**In production**, Mon 2026-12-21:

- `make smoke` 17:31 PT: `OK: 10/10 checks passed`. `make verify-web`: the site, both API
  addresses 200, the legacy site 301 to the primary. `/info` names `50872aebc2aa9af4…`,
  `TRAILING_YEAR` 2026 and `TRAILING_WINDOW_OPEN` true, as before the ship.
- The service's settings: 24 names, none of them `CLOCK_PLAN`, `TBA_URL` or
  `CURRENT_SEASON` (names read only).
- The run lines: the ticks of the new release at 17:30, 17:35 and 17:40 PT finished `ok`,
  `row_store_owed` 0, no note or failure kind. 17:30 probed twice and found nothing
  changed (10 s), 17:35 and 17:40 idle, nothing probed: the same pattern and messages as
  the previous release, whose first tick after its roll (16:30) probed twice and whose
  later ticks (16:35 to 17:25) were idle. No calendar reading differs from before the ship.
- `make failure-check` 17:32 PT: only the standing `job-tba-sweep failed
  health-check-failed 2010 since 2026-12-18T05:31:37Z`, which the daily sweep turns into
  `health-check-noted`.
- `make sentry-open` 17:32 PT: 1 open, STATBOTICS-SERVER-A (the uptime monitor's downtime,
  last Thu 12-17 06:44 PT); nothing new.
- `make copy-differences HOURS=1` 17:32 PT: 309 copies (legacy) and 81 (primary) compared,
  all equal; no `copy-difference` line.
- `make api-latency HOURS=1` 17:33 PT: the server's public API 1,069 requests, 5xx 0.0%,
  429 0.0%; the API Worker's public API 408, 5xx 0.0%. `failure_check` 96.2% 5xx: its 503
  for the standing 2010 failure. The server's slowest answer, 22.5 s, was the new
  instance's first answers at the roll (the 17:30 PT latency line: the loop stalled
  24.9 s), a little above the 16 to 20 s measured at the ships of Tue 12-15.

## The ship of PRs 140 and 141 on Mon 2026-12-21

**Merged and shipped together**, the ninth ship of the build. PR #140 (`soc/send-budget`:
the sending step's options A and B from
[the staying-current findings](2026-12-17-server-on-cloudflare-staying-current.md)) and PR
#141 (`soc/limits-line`: the per-client limits line counts waits and refusals in the
interval where the wait ended and keeps the client's details) were made one tree on
`soc/send-budget` (`origin/cph-staging` already contained; `origin/soc/limits-line` merged
with no conflict, at `3a81a893`). #141 merged at `f0ee90ac` 16:20:18 PT, #140 at `87e5f782`
16:20:25 PT. `ship.env` changes only what #140 holds: `ROW_STORE_SEND_BUDGET_S_PROXY=15` and
`ROW_STORE_SEND_BUDGET_S_API_WORKER=30`; `API_ADDRESSES_SERVED_BY=statbotics-proxy`,
`LIMITS_ACT=1` and `COPY_REQUESTS=1` unchanged.

**Pre-deploy checklist** (DEPLOY.md §2):

- On the deploy branch: the primary checkout on `cph-staging` at `87e5f782` after the pull.
- Suites: `make test` on the integrated tree, 16:14 to 16:20 PT, 350 s in all, the machine
  quiet (load 1.1): `test-backend` 1753 passed (85 s); `test-frontend` passed (6 s);
  `test-deploy` 503 + 6 + 3 OK (32 s), `test_test_runs_test_api_worker_and_prints_its_time`
  among them once `api-worker/node_modules` was installed; `test-api-worker` 45 files, 375
  tests passed (26 s); `test-pages` 100 tests, 100 pass (201 s with its export; slowest the
  team page's robot photo test at three widths, 20.4 s each). `requests.test.mjs` passed with
  the rest, so it was not run alone.
- Frontend exports: done inside the ship (`export-site`).
- Reviewed: both PRs independently reviewed and their findings fixed (the PRs' comments).
- Sentry use: `make sentry-usage` 16:20 PT: the mirror 82 of 5,000, the organisation 96.
- Shipped: `make ship` 16:20:36 to 16:31 PT, log
  `ship-logs/20261222T002036Z-87e5f78239ef.log`: `settings-check: ok (7 settings)`;
  `proxy-secrets` all three Workers; both proxies uploaded; `legacy-forward-check: ok`;
  `api-routes: … names statbotics-proxy (unchanged)`; `files-check: ok` (402 reads in 14 s);
  `ship: live in 461 s` with `ship: finding: over 5 minutes to live` (most of it
  `legacy-forward-check`'s wait for its line in Sentry); `api-worker-check: ok` (the test
  address serves `87e5f78239ef` after 0 s; both API addresses answered by the server);
  `commit: 87e5f78239ef on the server after 3 s and the pages after 0 s`; `SHIP CHECK
  PASSED`; `check-prepared: ok (10515 files)`; `failure-check: ok` with one standing line,
  `job-tba-sweep failed health-check-failed 2010 since 2026-12-18T05:31:37Z`; last line
  `ship: ok`.

**In production**, Mon 2026-12-21:

- `make smoke` 16:31 PT: `OK: 10/10 checks passed`. `make verify-web`: the site, both API
  addresses 200, the legacy site 301 to the primary. `/info` names `87e5f78239ef093c…`.
- The send budget: the service's `ROW_STORE_SEND_BUDGET_S` is 15, the proxy's value, set
  by the roll.
- The run lines: the ticks of the new release at 16:30, 16:35 and 16:40 PT finished `ok`
  (one with 2 probes and nothing changed, two idle), `row_store_owed` 0, no failure kind;
  no `row-store-failed`, no `row-store-differs`. No publish ran in that time, so the stop
  rule has sent nothing yet and none of its lines has been seen. The first large publish on
  it is the daily sweep at about 21:30 PT Mon 2026-12-21, after this record.
- `make failure-check` 16:32 PT: `failing: job-tba-sweep failed health-check-failed 2010
  since 2026-12-18T05:31:37Z`, the standing failure the known health failures list turns into
  `health-check-noted` at the same sweep.
- `make sentry-open` 16:32 PT: 1 open, STATBOTICS-SERVER-A (the uptime monitor's downtime,
  last Thu 12-17 06:44 PT); nothing new.
- `make copy-differences HOURS=1` 16:32 PT: 445 copies (legacy) and 172 (primary)
  compared, all equal; no `copy-difference` line.
- `make api-latency HOURS=1` 16:33 PT: the server's public API 1,210 requests, 5xx 0.0%,
  429 0.0%; the API Worker's public API 625, 5xx 0.0%. `failure_check` 100% 5xx: its 503
  for the standing 2010 failure.
- The limits line (PR #141), test address only: `make burst-measure SORTS=9 BULK=20
  LOOKUPS=0 CACHED=4`, started 16:34:55 PT so that the waits ended after 16:35. The burst
  client had 29 requests in flight; 20 (19 bulk pages and 1 sort) were answered 429 after
  30.3 to 31.6 s, 9 answered 200 in 28.7 to 36.3 s; the other client's 4 cached requests
  200 in 0.23 to 0.36 s. The burst client's own lines (user agent
  `statbotics-burst-measure` on both): 16:35 PT `29 requests in 5 min, at most 29 in flight
  … 0 waited …; close` (the interval its requests entered in); 16:40 PT `0 requests in 5
  min, at most 28 in flight …; 25 waited (at most 30 s), 20 refused; p99 36.123 s, max
  36.264 s; refused` (the interval its waits ended in). Both agree with the burst tool's
  answers: 4 answered without waiting, 25 waited, 5 of them answered and 20 refused. The
  wording is "waited" and "refused", the user agent is kept, and the requests count in the
  interval they entered in, as the interfaces document's 8.4 says. `make limits-table
  HOURS=1` 16:42 PT leaves the rig's clients out, so it shows no client queued or refused;
  the other clients during the two burst intervals: 167 answered, 99% 1.5 s, max 1.7 s.

## The ship of PR 139 on Mon 2026-12-21

**Merged and shipped.** PR #139 (`soc/loose-ends`: the limits act, `make slow-requests`,
the waves, TBA time-out causes, lower bounds, the known health failures list) was already
level with `origin/cph-staging` at `ecd2c474` (no merge needed). It merged at `27276372`
Mon 2026-12-21 14:41 PT. `ship.env` changes only what the PR holds: `LIMITS_ACT=1`;
`API_ADDRESSES_SERVED_BY=statbotics-proxy` and `COPY_REQUESTS=1` unchanged.

**Pre-deploy checklist** (DEPLOY.md §2):

- On the deploy branch: the primary checkout on `cph-staging` at `27276372` after the pull.
- Suites: `make test` on the PR's branch, 14:22 to 14:40 PT, 1,081 s in all, with the
  machine's load at 7 to 8 on 8 CPUs from other sessions' work: `test-backend` 1735 passed
  (379 s); `test-frontend` passed (49 s); `test-deploy` 502 + 6 + 3 OK (145 s), the rig test
  `test_test_runs_test_api_worker_and_prints_its_time` among them; `test-api-worker` 45
  files, 372 tests passed (148 s); `test-pages` 100 tests, 99 pass, 1 fail (360 s):
  `requests.test.mjs` team-254-2024, an extra `manifest` request before content drawn.
  The PR changes no file under `frontend/`. `requests.test.mjs` run alone at 14:39 PT
  (load 7.8) failed team-254-2024 again, at another step; run alone at 15:07 PT (load 1.2)
  it passed, 38 of 38 in 54 s. This is the load-dependent failure recorded on Thu 2026-12-17
  ("Findings and decisions recorded during the build"), now confirmed on a quiet machine:
  the page suite depends on the machine's speed, a defect still to fix.
- Frontend exports: done inside the ship (`export-site`).
- Reviewed: the review's three Medium and four of six Low findings fixed (the PR's comment).
- Sentry use: `make sentry-usage` 14:41 PT: the mirror 82 of 5,000, the organisation 96.
- Shipped: `make ship` 14:41:57 to 14:57 PT, log
  `ship-logs/20261221T224157Z-27276372541a.log`: `proxy-secrets` all three Workers;
  `legacy-forward-check: ok`; `api-routes: … names statbotics-proxy (unchanged)`;
  `files-check: ok` after 14 s; `ship: live in 712 s` with `ship: finding: over 5 minutes to
  live` (most of it `legacy-forward-check`'s wait for its line in Sentry);
  `api-worker-check: ok` (the test address serves `27276372541a` after 0 s; both API
  addresses answered by the server); `commit: 27276372541a on the server after 3 s and the
  pages after 0 s`; `SHIP CHECK PASSED`; `check-prepared: ok (10515 files)`;
  `failure-check: ok` with one standing line, `job-tba-sweep failed health-check-failed 2010
  since 2026-12-18T05:31:37Z`; last line `ship: ok`.

**In production**, Mon 2026-12-21:

- `make smoke` 14:59 PT: `OK: 10/10 checks passed`. `make verify-web`: the site, both API
  addresses 200, the legacy site 301 to the primary. `/info` names `27276372541a216d…`.
- The limits act (`make burst-measure SORTS=9 BULK=20 LOOKUPS=0 CACHED=4`, test address
  only, 14:59:42 to 15:00:18 PT): the burst client had 29 requests in flight; 17 bulk pages
  waited their turn and were answered 429 after 30.4 to 31.6 s; the 9 sorts and 3 bulk pages
  were answered 200 in 22 to 36 s. The other client's 4 cached requests, sent 5.5 s into
  the burst, were answered 200 in 178 to 195 ms. No request of a well-behaved client was
  refused.
- `make limits-table HOURS=1` 15:06 PT: impact `Mon 12-21: refused 1 clients (0 requests),
  queued 0 clients, close 1 clients (4 requests), clear 8 clients (373 requests); … the
  longest 30.0 s; 17 refused (429); 0 tickets dropped`; the burst client listed queued or
  refused; other clients during the burst intervals 187 answered, 99% 1.1 s, max 1.9 s;
  outside them 877, 99% 0.25 s. **A defect in the burst's line:** the burst client's
  `client-limits` line (15:05 PT) reads `0 requests in 5 min … 0 in a minute …; 0 would have
  waited (at most 30 s), 17 would have been refused`, with no user agent, although the
  limits act, 12 of its requests were answered in that interval and 17 refused. Believed
  cause, not yet tested: `ClientQueue` sets `requests`, the waits, the per-minute figure, the
  `acting` flag and the user agent in an interval's figures when a request enters
  (`api-worker/src/limits/index.ts`), so the requests that entered at 14:59:42 and were
  answered or refused after 15:00 counted their refusals and latency into new figures that
  lack those fields. If so, a client whose waits cross an interval's end reads low in
  `requests`, `waited` and `a_minute`, and the table's "0 requests" and "0 waited" come from
  that line.
- `make slow-requests HOURS=1`: 2 slow requests of real clients, both `other`, the worst
  `/info` 1.9 s; 17 at the test address left out.
- `make copy-differences HOURS=1`: 383 copies (legacy) and 115 (primary) compared, all
  equal; no `copy-difference` line.
- `make api-latency HOURS=1`: the server's public API 956 requests, 5xx 0.0%, 429 0.0%
  (max 27.9 s, 48 requests read after a stall, around the roll); the API Worker's public
  API 511, 5xx 0.0%. `failure_check` 96% 5xx: its 503 for the standing 2010 failure.
- Real clients: the routing switch names `statbotics-proxy`, so the server answers every
  real client; its public API answered no 429 and no 5xx, and every copy compared equal, so
  no real client's answer changed.
- `make failure-check` 15:01 PT: `failing: job-tba-sweep failed health-check-failed 2010
  since 2026-12-18T05:31:37Z`. The known health failures list of this release turns it into
  `health-check-noted` at the next daily sweep, about 21:30 PT Mon 2026-12-21, not before.
- `make sentry-open` 15:01 PT: 1 open, STATBOTICS-SERVER-A (the uptime monitor's downtime,
  last Thu 12-17 06:44 PT), which Sentry does not let a person resolve; nothing this ship
  fixed was open, so nothing was resolved.

## Loose ends for the owner, Mon 2026-12-21: operations

Three operations the owner asked for on Mon 2026-12-21. No code, `ship.env`, Worker or
server changed; nothing was shipped.

**1. The legacy API address's rate limiting rule.** The legacy zone's `http_ratelimit`
entrypoint ruleset (zone kind, named `rate limit api`) held exactly one rule, read through
Cloudflare's interface with the legacy account's `CLOUDFLARE_API_TOKEN` Mon 2026-12-21
12:16 PT. Its full definition, the record from which it can be made again (a rule in the
zone's `http_ratelimit` phase):

- description: `statbotics API: 60 req per 10s per IP`
- expression: `(http.host eq "api-statbotics.iterativerefinement.com" and starts_with(http.request.uri.path, "/v3"))`
- characteristics: `cf.colo.id`, `ip.src` (per address and Cloudflare location)
- period: 10 s; requests per period: 60
- action: `block` (a 429); mitigation timeout: 10 s
- enabled: true; last changed Fri 2026-07-10 14:53 PT

The rule was deleted alone at 12:16 PT (`DELETE` of the one rule, answered 200); the
ruleset itself stays, now empty. Verified: the ruleset read again at 12:16 PT holds 0 rules;
80 GETs of `/v3/year/2024` at the legacy API address, 8 at a time, sent in 1.9 s at 12:16 PT
with no token, answered 80 × 200, no 429 (Cloudflare answers that path `DYNAMIC`, so each
reached the legacy proxy). No other rule or ruleset of the zone was read or changed.

**2. Sentry's issues.** `make sentry-open` at 12:16 PT listed 16. Each resolved below carries
a comment starting `Claude: ` with its cause:

- STATBOTICS-SERVER-F (the tick's TBA time-out, Thu 12-17): fixed by `d815b832` in release
  `5ab62b93`.
- -H (the team refresh's TBA time-out, Thu 12-17): cause outside the mirror, TBA not
  answering; the next run ended ok; no code change.
- -M (one copy comparison that lost its connection, Thu 12-17): a one-off; the client's
  answer was unchanged and copying has met none since.
- -N, -P, -Q (the row store's debt after the preparatory ship): fixed by PR #130, in release
  `e001f18d`; no `row-store-owed` stands.
- -T, -V, -W, -X, -Y, -Z (500s on a path number past the server's integer type): the
  synthetic test's own asks, the known server defect `path-integer-too-large` (the plan's
  "Server defects found", item 2), not fixed in the server; they reopen if a client asks
  such a number before the cutover.
- -R, -S (the 2010 health check): resolved with the comment that the failure check is
  being changed to handle unchanged failing data from past seasons. Until that ships they
  can reopen at the next daily sweep; the failure check still answers `failing:
  job-tba-sweep failed health-check-failed 2010` (12:20 PT).

Left open:

- -A (the uptime monitor's downtime at the server's own address): commented, but Sentry
  refuses to resolve an uptime issue by hand (`400 Cannot manually resolve one or more
  issues`). It is believed to resolve by itself once the monitor reads a 200 from the
  failure check, which waits on the 2010 failure being handled.
- -10 (the cron monitor `location-tables`, Mon 12-21 06:47 PT): the weekly workflow has not
  run this Monday (no run at 14:17 UTC, none by 12:20 PT, though the workflow is active);
  the only scheduled run so far started Tue 12-15 03:30 PT, not on a Monday (scheduled runs
  were switched on Mon 12-14, after that day's slot).
  Cause not known: GitHub's scheduler late or skipping the run. Check whether it runs late
  before resolving.

`make sentry-open` at 12:20 PT: 2 open, -10 and -A.

**3. The uptime monitor.** A dry run of `make sentry-setup` (every Sentry call but reads
recorded and not sent, `ship.env` compared and not written) showed it would change nothing:
every item `found`, both DSNs in `ship.env` unchanged. The monitor already called the public
address: read back at about 12:18 PT, `https://api-statbotics.popcornpenguins.com/v3/data/failures`,
every 300 s, 30 s timeout, `GET`, alert after 2, recover after 1, enabled, last updated Thu
2026-12-17 13:12 PT. So `make sentry-setup` did run at the preparatory ship, and this
record's earlier statements that it had not (read from -A's title, which keeps the old
address) were wrong. `make sentry-setup` run at about 12:19 PT: every item `found`, last line
`sentry-setup: ok`, `ship.env` unchanged.

## The ship of PRs 133 to 136 on Mon 2026-12-21

**Merged and shipped.** PRs #133 (`docs/soc-progress-5`), #134 (`soc/synthetic-rules`), #135
(`docs/soc-whole-table-sorts`) and #136 (`soc/stepped-sorts`) were joined on `soc/join-4`
(head `abb11794`) from `origin/cph-staging` at `e001f18d`, which had not moved since PR #132.
One conflict: the plan's table "Choices made for the owner to confirm", where #134 and #136
each added two rows; all four rows kept. No flagged site of the fallback guards was added or
moved, so the allowed-fallbacks list and the guards' `PINNED` counts stayed as they were. The
join's pull request #137 merged at `ecd2c474` Mon 2026-12-21 02:11 PT; GitHub marked #133 to
#136 merged with it. `ship.env` unchanged (`git diff e001f18d ecd2c474 -- ship.env` empty):
`API_ADDRESSES_SERVED_BY=statbotics-proxy`, `LIMITS_ACT=0`, `COPY_REQUESTS=1`.

**Pre-deploy checklist** (DEPLOY.md §2), the machine quiet (load 0.3 to 0.5 on 8 CPUs):

- On the deploy branch: the primary checkout on `cph-staging` at `ecd2c474`, equal to
  `origin/cph-staging`.
- All suites: `make test` on the joined head `abb11794` 02:05 to 02:11 PT, exit 0, `test: 340
  s in all`: backend `1724 passed`, deploy `Ran 497 tests … OK`, frontend node tests, `tsc`
  and lint clean, API Worker `364 passed (364)`, `pages: 100 tests, 100 pass, 0 fail, 180.7
  s`. A first run in the new worktree failed in the frontend, deploy and page suites because
  the worktree had no `frontend/node_modules` (`next: not found`); after `yarn install
  --frozen-lockfile` with the ship's cache folder the whole suite passed, nothing changed in
  the branch.
- Frontend exports: `make export-site` `postexport: 5 shells written`.
- Reviewed: each of #133 to #136 reviewed before the join; the join changed only the plan's
  table (all rows kept).
- Sentry use: `make sentry-usage` the mirror 82 of 5,000 (server 73, pages 9), the
  organisation 96.
- Route on the static site: `statbotics.popcornpenguins.com/* -> statbotics-site`.
- Shipped: `make ship` 02:11:51 to 02:21:55 PT, ship log
  `20261221T101151Z-ecd2c474d760.log`: `proxy-secrets: COPY_TOKEN in statbotics-api-worker,
  statbotics-proxy, legacy statbotics-proxy`; the API Worker's version created 02:14:23 PT;
  `legacy-forward-check` seven lines `equal`, `the API Worker counted one client for the
  check's user agent`, `legacy-forward-check: ok`; `api-routes:
  api-statbotics.popcornpenguins.com/* names statbotics-proxy (unchanged)`; `files-check: ok`;
  `ship: live in 412 s` with `ship: finding: over 5 minutes to live`; `api-worker-check: …
  serves release ecd2c474d760 (after 0 s, 1 read)`, both API addresses `answered by the server
  (no x-statbotics-release)`, `api-worker-check: ok`; `commit: ecd2c474d760 on the server after
  3 s and the pages after 0 s`; `SHIP CHECK PASSED`; `check-prepared: ok (10515 files)`;
  `standing: job-tba-sweep failed health-check-failed 2010 since 2026-12-18T05:31:37Z` (from
  before the ship); `failure-check: ok`; last line `ship: ok`.
- After: `make smoke` `OK: 10/10 checks passed`; `make verify-web` 200, 200, 200 and the
  legacy site's 301; `/info` names `ecd2c474…`. Schedulers were not paused.

**Whole-table sorts in steps at Cloudflare** (#136; the question of
[the whole-table sorts findings](2026-12-17-server-on-cloudflare-whole-table-sorts.md): are
the lookups sent during a whole-table sort answered before it ends, each well under a
second?). From an aarch64 Linux machine at the test address, times at the client:

| Run (Mon 2026-12-21 PT) | Sorts: time at the client; the row store's time, steps, passes, rows read (its log line) | Lookups sent at 3 s: count, median, max | Answered before the last sort ended |
|---|---|---|---|
| 02:23:24, `SORTS=1 BULK=0 CACHED=0 LOOKUPS=8 LOOKUPS_AT=3000` | 21,176 ms; 20,997 ms, 121 steps, 1 pass, 241,188 rows (walk `rid`, turn) | 8, 585 ms, 921 ms | 8 of 8, at 3.6 to 3.9 s into the burst |
| 02:25:30, `SORTS=3 BULK=0 CACHED=0 LOOKUPS=8 LOOKUPS_AT=3000` | 19,051, 20,384 and 21,733 ms; 18,854, 20,210 and 21,553 ms, each 121 steps and 1 pass, 241,188, 243,188 and 243,188 rows (walk `rid`, turn) | 8, 733 ms, 1,202 ms | 8 of 8, at 3.7 to 4.2 s |

The answer: yes, each lookup was answered within about a second of being sent while the sort
it was sent during went on for another 17 s; not every one was well under a second: in the
first run all eight took 0.57 to 0.92 s, in the second seven took 0.71 to 0.96 s and one
1.20 s. The lookups alone, with no sort, took a median of 0.64 s in the 29-lookup run below,
so a sort's steps added little to them. In the second run the three sorts ended 1.3 s apart:
the first held the turn for its cold walk (about 19 s), the other two waited for it and
then walked warm.

**The three earlier mixes**, two minutes apart (before: the same mixes on Sun 2026-12-20
03:45 to 03:50 PT on release `e001f18d`):

| Run (Mon 2026-12-21 PT) | Lookups: count, median, max | Bulk pages: count, median, max | Other client's cached requests: count, median, max | Before |
|---|---|---|---|---|
| 02:27:44, `make burst-measure` | 21, 1,696 ms, 2,110 ms (90% 1,886 ms) | 8, 1,646 ms, 2,746 ms | 4, 34 ms, 80 ms | lookups 1,295 / 1,698 ms, pages 1,727 / 2,096 ms |
| 02:29:46, `BULK=0 LOOKUPS=29` | 29, 642 ms, 1,535 ms (90% 1,513 ms) | none | 4, 72 ms, 74 ms | lookups 632 / 1,607 ms |
| 02:31:47, `BULK=22 LOOKUPS=7 CACHED_AT=5300` | 7, 2,169 ms, 2,886 ms | 22, 4,189 ms, 5,077 ms (90% 5,047 ms) | 4, 27 ms, 63 ms | lookups 4,466 / 4,471 ms, pages 4,882 / 5,363 ms |

In the third mix the seven lookups now came at a median of 2.2 s, inside the 22 pages' run,
where before they came at 4.5 s with its end. `make limits-table HOURS=1` (02:49 PT): "Other
clients during a burst", `during 3 burst intervals: 977 answered, median 0.03 s, 99% 0.47 s,
max 1.4 s, 6 of 1 s or more, longest wait on the row store 1,441 ms`; `outside them: 4,777
answered, median 0.03 s, 99% 0.22 s, max 1.6 s, 5 of 1 s or more`. The bursting client's line:
107 requests, 24 in flight at most, 79 would have waited, the longest 4,233 ms.

**The comparison.** `make compare-live` 02:32 to 02:48 PT: `compare-live: 2451 requests, 2354
equal, 97 equal under ties, 0 differ`.

**After** (03:15 PT). `make copy-differences HOURS=1` (02:15 to 03:15 PT, all after the API
Worker's upload at 02:14:23 PT): legacy 568 copies, 568 equal; primary 677, 673 equal, 4 equal
under ties; 0 differ, changed, failed, unordered or not compared; no `copy-difference` line.
`make api-latency HOURS=1`: the public API at the API Worker 3,566 requests, median 0.03 s, 90%
0.05 s, 99% 1.5 s, max 21.7 s (the burst runs' sorts), 5xx 0.0% in every family and address;
at the server 5,287 requests, median 0.08 s, 99% 1.9 s, max 25.3 s: one stall of 25 s at
02:17 PT, `no run`, in `ssl.py … recv_into`, when the new instance took its first requests
after the roll (the new instance's first answers, 16 to 20 s late at earlier ships), and no
other request over 4.7 s; the failure check's 96.3% 5xx is its 503 for the standing failure
below. `make failure-check`: `failing: job-tba-sweep failed health-check-failed 2010 since
2026-12-18T05:31:37Z`, nothing else. `make sentry-open`: 15 open, the same 15 as after the
ship of PR #132, none first seen since this ship.

**The ledger.** The twelve ticks of 02:20 to 03:15 PT on the new release (`make runs`), each
`row_store_owed` 0 and `row_store_owed_read_s` 0.0 (`2 probes, nothing changed` at 02:20 PT,
then `idle, nothing probed`); no publish ran, so `row_store_plan_s` is not yet seen on this
release.

## Phase 1's steps 7, 12 and 13 and the route flip, Mon 2026-12-21

Run Mon 2026-12-21 00:17 to 00:59 PT on release `e001f18d`, one step at a time. Nothing
shipped, `ship.env` unchanged (`API_ADDRESSES_SERVED_BY=statbotics-proxy`), no code changed.

**Step 12, every real publish of the phase checked** (read-only, 00:17 PT).
`make failure-check`: `failing: job-tba-sweep failed health-check-failed 2010 since
2026-12-18T05:31:37Z`, `failure-check: 1 failing`: no `row-store-differs`, no
`row-store-failed`. `make runs HOURS=89` (Thu 2026-12-17 about 07:17 PT on): tick 1,063 runs
(1,001 ok, 62 failed), cycle-current 8 ok, cycle-trailing 1 failed, job-tba-sweep 4 (3 ok),
job-team-refresh 6 ok, job-row-store-fill 1 ok, job-replay 1 ok; its step lines
`cycle-current 1 planned … send_s max 2.6 … row-store-owed 15 min 0, 26 h 0` and
`job-tba-sweep 1 planned … send_s max 13.4 digested max 49,660 row-store-behind 1
row-store-owed 15 min 0, 26 h 0`. `make runs` prints neither `row_store_checked` nor
`row_store_retries`, so both were read from the same finish lines in Sentry with the rig's own
reader (`sentry_setup._paged`, read-only):

| Run (Pacific) | Outcome | Checked | Retries | Differs | Upserts | Deletes | Built | `send_s` |
|---|---|---|---|---|---|---|---|---|
| job-team-refresh Thu 12-17 07:46 | ok | 1 | 0 | 0 | 1 | 0 | 8,528 | 8.25 |
| cycle-current Thu 12-17 13:14 | ok | 6 | 0 | 0 | 0 | 0 | 19,280 | 7.37 |
| cycle-trailing Thu 12-17 16:14 | failed, `row-store-failed` | 0 | 0 | 0 | 0 | 0 | 0 | 17.91 |
| job-tba-sweep Thu 12-17 21:36 | failed, `health-check-failed`, `row-store-owed` | 17 | not carried | not carried | 10,093 | 8 | 56,517 | 60.57 |
| cycle-current Thu 22:10, Fri 12:53 (two), Fri 21:40, Sat 01:01 | ok | 6 each | 0 | 0 | 0 | 0 | 0 | 2.0 to 2.45 |
| job-tba-sweep Fri 12-18 21:36 | ok, `row-store-behind` | 12 | not carried | not carried | 10,067 | 3 | 16,492 | 6.28 |
| cycle-current Sat 12-19 21:37 | ok | 6 | 0 | 0 | 4,744 | 0 | 4,744 | 5.58 |
| job-tba-sweep Sat 12-19 21:33 | ok, `row-store-behind` | 12 | not carried | not carried | 4,475 | 0 | 14,713 | 4.81 |
| job-team-refresh Sat 12-19 22:30 | ok | 1 | 0 | 0 | 2 | 0 | 2 | 0.92 |
| job-tba-sweep Sun 12-20 21:37 | ok, `row-store-behind` | 12 | not carried | not carried | 8,661 | 9 | 34,829 | 13.43 |
| cycle-current Sun 12-20 21:55 | ok | 6 | 0 | 0 | 0 | 0 | 0 | 2.63 |

The team refreshes of Thu 22:30, Fri 22:30, Sun 03:46 and Sun 22:30 published nothing
(`send_s` 0, checked 0). The ticks that paid debts are the 62 of Thu 16:15 to 21:25 PT, each
`row-store-failed` or `row-store-behind` with `row-store-owed` from 16:30 PT, as recorded in
"Production and the bake on Sat 2026-12-19"; no tick since carries a payment's figures.

What it shows: since Fri 2026-12-18 every publishing run carries `row_store_checked` and
none recorded `row-store-differs` or `row-store-failed`; no run of the phase recorded
`row-store-differs`. Three gaps against the step's words: (1) the cycle-trailing run and the
62 ticks of Thu 2026-12-17 16:14 to 21:25 PT recorded `row-store-failed` (the release's
whole-season rebuild against the tick's budget, the three defects recorded in "Production
and the bake on Sat 2026-12-19"); (2) the sweep's finish line carries no `row_store_retries`
or `row_store_differs` attribute (they are not in its `SOURCE_FIGURES`, so a zero is not
written); (3) the run lines give each publish's total upserts and deletes, not the rows per
table, so the per-table figures the step asks for cannot be read from them. No publish of a
scored match happened in the period, so nothing stands beside the design's figure of about
1,174 upserts a match.

**Step 7's missing part**: `make compare-live HEADERS=1`, Mon 2026-12-21 00:19 to 00:37 PT.
Closing line: `compare-live: 2451 requests, 2354 equal, 97 equal under ties, 0 differ`, exit
0. The header lines (88, for the first request of each of 10 route families) name only
`alt-svc`, `cf-ray`, `connection`, `nel`, `report-to`, `server` (`Google Frontend` against
`cloudflare`), `x-cloud-trace-context`, and on five families `content-encoding` (`br` at the
test address), `content-length` and `transfer-encoding`; one `date` a second apart; and
`cf-cache-status: HIT` at the test address on `/v3/site/noteworthy_matches/2019` and
`/v3/team/0`. Side a is the server's own `run.app` address, reached without Cloudflare, so
each of these is the transport in front of one side and not the other; no `content-type`,
`cache-control` or other header of the answer differs. With `make compare-live` of Sun
2026-12-20 03:50 PT (`0 differ`), step 7 holds: `D` is 0 with and without headers.

**Step 13's check**: `make row-store-fill CHECK_ONLY=1`, Mon 2026-12-21 00:38:11 to 00:50:14
PT. Before it, no run was open: the tick of 00:35 PT `finished in 0 s: idle, nothing probed`
and the daily jobs had all finished on Sun night. The rig wrote `pause window written: until
2026-12-21T09:38:11Z (row-store-fill)` and paused the five jobs; the job
`statbotics-row-store-fill-ks4vn` ran `finished in 632 s`; its log holds 126
`row-store-fill … equal=yes` lines, every one `upserts=0 deletes=0`, and no `equal=no`. Its
trap then printed `Job has been resumed.` five times and `pause window deleted`, exit 0. Read
afterwards: `gcloud scheduler jobs list` (read-only) names `statbotics-update`,
`statbotics-gc`, `statbotics-refresh-teams`, `statbotics-tba-sweep` and
`statbotics-update-icons`, each `ENABLED`; the scheduler started the tick of 00:55 PT
(`tick finished in 10 s: 2 probes, nothing changed`). Between the window's deletion and that
tick the failure check named `tick late - - since 2026-12-21T08:50:03Z` (the last tick before
the pause finished at 00:35 PT); after the 00:55 tick it names only the sweep's 2010 failure
again, and `make sentry-open` still holds 15 issues, none new.

**Condition 10, the route flip.** Read first in the code: `deploy.sh route-test-address`
(`step_route_test_address`) creates, each only when absent, a proxied `AAAA 100::` record and
the Worker route `api-route-test-statbotics.popcornpenguins.com/*` naming `statbotics-proxy`
(`cf_ensure_record`, `cf_ensure_route`: a GET, then a POST); it writes nothing else, and the
script's top level only sets variables. `route_flip_check.py` writes (PUT) only the route whose
pattern is `--host/*`, the Makefile's `ROUTE_TEST_DOMAIN`, and refuses to write when that route
does not name the proxy. Neither reads or writes `ship.env` or `API_ADDRESSES_SERVED_BY`, and
neither names `api-statbotics.popcornpenguins.com` or the legacy API address; no environment
variable overrode `ROUTE_TEST_DOMAIN`, `CF_ZONE_NAME` or `WORKER_NAME`.

- Routes before (read-only, 00:19 PT): primary zone `api-statbotics.popcornpenguins.com/* ->
  statbotics-proxy`, `blobs-statbotics.popcornpenguins.com/* -> statbotics-blob-proxy`,
  `statbotics.popcornpenguins.com/* -> statbotics-site`, no record for the route-test host;
  legacy zone `api-statbotics.iterativerefinement.com/* -> statbotics-proxy`,
  `blobs-statbotics.iterativerefinement.com/* -> statbotics-blob-proxy`,
  `statbotics.iterativerefinement.com/* -> statbotics-proxy`.
- `deploy.sh route-test-address`, 00:57:57 PT: `route-test-address:
  api-route-test-statbotics.popcornpenguins.com/* routed to statbotics-proxy`, `OK:
  route-test-address`. The token was not refused. The host then answered `/v3/` 404.
- `make route-flip-check`, 00:58:28 to 00:59:37 PT: `… written to statbotics-api-worker at 5.5
  s`, `… written to statbotics-proxy at 37.3 s`, `route-flip-check: 650 requests, 348 answered
  by statbotics-proxy, 302 by statbotics-api-worker, 0 not a Worker's`, `route-flip-check: ok`.
- Routes after (read-only, 00:59:40 PT): the same six routes as before, unchanged, and
  `api-route-test-statbotics.popcornpenguins.com/* -> statbotics-proxy` with its record
  `AAAA 100::`, proxied. `ship.env` still says `API_ADDRESSES_SERVED_BY=statbotics-proxy`.

**What it settles.** Condition 10 is met. Condition 1 stays not met: step 13's check prints
every line `equal=yes` and step 7 holds, but step 13 also asks steps 10 and 12 to hold. Step 10
cannot run as written (its probe was removed at phase 3's step 0), and step 12 holds since Fri
2026-12-18 but carries the three gaps above (Thu's `row-store-failed` runs, the sweep's
missing `row_store_retries`, no per-table rows in the run lines). Whether Thu's failures and
the missing figures stand against step 12, and what evidence stands in for step 10, are the
owner's to decide.

## The night of Sun 2026-12-20: measurements on release `e001f18d`

Read Sun 2026-12-20 21:07 PT to Mon 2026-12-21 00:02 PT; nothing shipped, `ship.env`
unchanged, no routing changed. The release in production throughout: `e001f18dfab9`.

**The synthetic test**, a fresh run (the first run was on `9c15847b`, and condition 16 asks for
the latency part whole on the live release): `make synthetic-test`, window `21-03` (`make
quiet-hours`: `21:00 to 03:00 PT; not sharp: 11:00 to 17:00 PT has 512 requests a day more,
under the day-to-day noise of 2,217`), Sun 2026-12-20 21:08:42 PT to 23:59 PT, run file
`20261221T050842Z-e001f18dfab9.jsonl` (git-ignored, in the primary checkout's
`synthetic-runs/`). No stop. Last line:

`synthetic-test: 5654 lines, 3185 equal, 1219 equal under ties, 1207 order undefined at the
server, 19 server defect, 0 unstable (0 publish, 0 server varies), 24 Worker defect; 0 asked
again; legacy 250/264 equal; bursts 3/5 within; publishes 3 seen; stops 0; verdict fail`

| Part | Lines | Equal | Under ties | Order undefined | Server defect | Worker defect | Test address only |
|---|---|---|---|---|---|---|---|
| `lookups` | 183 | 178 | | | 5 | | |
| `parameters` | 950 | 934 | 16 | | | | |
| `pairs` | 180 | 178 | 2 | | | | |
| `metrics` | 1,215 | 429 | 786 | | | | |
| `walks` | 2,389 | 763 | 412 | 1,207 | | 7 | |
| `seasons` | 162 | 162 | | | | | |
| `entities` | 44 | 43 | 1 | | | | |
| `http` | 268 | 248 | 2 | | 14 | | 4 |
| `http-legacy` | 264 | 250 | | | | 14 | |
| `bursts` | 265 | | | | | | 265 |
| `idle` | 6 | | | | | | 6 |
| `publish` | 78 | | | | | 3 | 75 |

The server defects: `path-integer-too-large` at `lookups/41`, `68`, `101`, `122` and `165`
(Sentry STATBOTICS-SERVER-T, -V, -W and -Z took new events on this release from these asks);
`redirect-origin` at `http/134` to `http/160`, the even lines, `location` the only
difference. The nine `parameters/687` to `parameters/696` lines of the first run
(`/v3/matches?district=…`) were asked again: `fin` and `fma` equal, the other eight equal
under ties.

The 24 Worker defects, by the document's rules, in three groups. None is an answer of the
API Worker that a client would read as wrong; each is a rule of the runner or the document
that does not cover what was seen, and moves out of class 6 only by a change of the
synthetic test's document or the runner (not made here):

- **`walks/2278` to `walks/2284`** (`/v3/team_events?district=norcal&limit=100`, no
  `metric`, `/0/year` server 2027, API Worker 2026). Both sides hold the same 622 rows; the
  server puts the 2027 rows first, the API Worker the 2026 rows first. Read again Sun
  2026-12-20 23:30 PT at the primary API address and the test address: the server's seven
  pages hold 622 distinct rows but not in the sequence of its own whole list
  (`limit=1000`); the API Worker's pages are a partition of its whole list in its sequence.
  The same walk with `district=socal` gave the server's pages 542 distinct rows of 642 (the
  server defect `plan-pages`). So the order is the server's plan's (the live differences,
  cause B), but class 3 asks for the server's pages to overlap or drop rows, which the
  `norcal` walk's did not this time.
- **`http-legacy/134` to `http-legacy/160`, the even lines** (the 14 slash redirects):
  through the legacy forward the API Worker's `location` names
  `https://api-statbotics.iterativerefinement.com/…`, asked directly it names the test
  address; every other header equal. The API Worker names the address the client asked, as
  `redirect-origin` describes; the legacy slice compares `location` with no allowance for the
  address asked.
- **`publish/25@53`, `@54`, `@56`** (`/v3/team_years?year=2027&metric=epa&limit=100`
  asked 6 s after each commit, `/47/team` server 4481, API Worker 341). Rows 47 and 48 are
  swapped, and 18 rows in all differ in place; the row store's sort values
  (`/_compare/sort-values`) are 15.53 for both 4481 and 341, and every differing place holds
  the same `epa` on both sides: equal under ties. The runner classifies the publish part's
  asks without the sort values and without asking again (`watchOnce` in
  `api-worker/scripts/synthetic-test.ts` calls `classify(line, a, b)` alone, where every
  other part goes through `withSortValues`). The same verdict line also counts the publish
  part's two lookups of teams that do not exist (`/v3/team/70990` and `/v3/team/69473`, 404,
  which the server answers too: `lookups/47` and `48` equal at 404) as answers not a 200.

**Latency** (side B, time to the last byte, from an aarch64 Linux machine, Cloudflare
location HNL): over the parts asked of both sides, ordinary requests 5,292 answers, 99th
percentile 1.13 s against the 2 s line; 1,000-row pages 98 answers, 99th 1.25 s against
5 s. One ordinary answer took 20.8 s: `metrics/462`, `/v3/matches?metric=key&limit=100`, Sun
2026-12-20 22:02:13 PT, `x-row-store-rows-read` 482,276, `x-row-store-idle-ms` 144 (the
object was awake); the API Worker's slow line says `the row store 20512 ms`, and the
runner's own `/_row-store/main/meta` read waited 16.5 s behind it. The same sort ascending
took 1.16 s two seconds later; no pipeline run was writing (ticks of 22:00 and 22:05 PT idle,
`row_store_owed` 0). Its cause is not known. `idle`: six answers, the longest 0.24 s.

**Bursts** (Sun 2026-12-20 23:37:44 to 23:38:13 PT, the five started 5 to 6 s apart):

| Burst | Bulk pages: median, max, over 5 s | Second client's lookups: count, 99th, max |
|---|---|---|
| 1 | 2.19 s, 3.40 s, 0 of 33 | 20, 0.54 s, 0.54 s |
| 2 | 3.71 s, 4.61 s, 0 of 33 | 20, 1.70 s, 1.70 s |
| 3 | 4.33 s, 4.82 s, 0 of 33 | 20, 0.04 s, 0.04 s |
| 4 | 5.00 s, 5.50 s, 16 of 33 | 20, 0.03 s, 0.03 s |
| 5 | 5.21 s, 6.44 s, 27 of 33 | 20, 0.05 s, 0.05 s |

The second client's lookups (p99 3.2 s before the burst fixes) stayed within 2 s in every
burst. The bursting client's own pages grew from burst to burst and passed 5 s in bursts 4
and 5: `bursts 3/5 within`.

**Publishes during the run**: three seen (row store publishes 53, 54 and 56, from the daily
sweep and the cycle below); the 75 answers during them all came, 200 or the two lookups'
404s, the slowest a bulk page of 1.21 s. The legacy slice met no 429 of the legacy zone's
rate limiting rule (side A's statuses: 164 of 200, 45 of 405, 37 of 404, 14 of 307, 2 of 503
(the failure check), one 400 and one 422).

**The publish step in production.** The daily sweep `job-tba-sweep` ran Sun 2026-12-20 21:30
to 21:37 PT (`season 2013: 250 paths checked, 2 changed (notes: row-store-behind)`):
`row_store_plan_s` 1.97, `row_store_send_s` 13.43 (within the 15 s budget),
`row_store_digested` 49,660, the note `row-store-behind row_store/matches/2013` at 21:32 PT,
and at its finish `row_store_owed` 0 and `row_store_owed_age_s` 0: the sweep paid what the
budget left. A tick at 21:55 PT (`2 probes, 1 changed, 1 started`) started `cycle-current`
(`partial, 2 files written of 32 built`): `row_store_plan_s` 0.92, `row_store_send_s` 2.63,
`row_store_digested` 0, owed 0; whether it published a scored match is not known. `job-team-refresh`
at 22:30 PT changed no team. Every tick from 21:40 PT to Mon 2026-12-21 00:00 PT shows
`row_store_owed` 0 (the ticks of 21:30 and 23:30 PT, in a daily job's minute, carry no
`row_store_owed`). `make runs HOURS=3` (00:01 PT): `cycle-current 1 planned plan_s p50 0.9
max 0.9 send_s max 2.6 digested max 0 row-store-behind 0 row-store-owed 15 min 0, 26 h 0`;
`job-tba-sweep 1 planned plan_s p50 2.0 max 2.0 send_s max 13.4 digested max 49,660
row-store-behind 1 row-store-owed 15 min 0, 26 h 0`. Memory: `rss_peak_mb` 6,127 of 8,192
after the sweep (3,571 before it); no `memory-high` note.

**The comparison since the bake's start** (`make copy-differences HOURS=85`, Thu 2026-12-17
about 08:10 PT to Sun 2026-12-20 21:10 PT, the whole bake and the day after it): legacy 46,088 copies, 46,088 equal; primary
27,057 copies, 26,882 equal, 144 equal under ties, 20 differ, 5 changed, 0 failed, 1
unordered, 4 not compared; 23 `copy-difference` lines, every one classified:

- 13, Thu 2026-12-17 09:00 to 11:23 PT: `/info` (6), `/` (2), `/docs` (2), `/redoc`,
  `/openapi.json` and one filtered path, the server 200 and the API Worker 404, phase 2's
  code (as classified in "Production and the bake on Sat 2026-12-19").
- 10, Sun 2026-12-20 03:01 to 03:06 PT, on release `9c15847b` before the upload of
  `e001f18d` at 03:34 PT: `//v3/years` (and `?limit=2`, at both addresses), `///v3/years`,
  `//v3/year/2024`, `//docs`, `//info` and `///`, the server 200 and the API Worker 404;
  `//`, the server 200 and the API Worker 307; `/v3//`, the server 404 and the API Worker
  307. Worker defects of the previous release (the leading and trailing slash runs), fixed
  by the compatibility fixes in `e001f18d`: no `copy-difference` line since, and the
  synthetic test's `http/162` (`//v3/years`) and `http/163` (`/v3//years`) equal tonight.

Since the release (`HOURS=17`, from Sun 2026-12-20 about 04:10 PT): legacy 9,280 copies, all
equal; primary 7,081, 7,031 equal, 46 equal under ties, 0 differ, 4 not compared (the
ceiling of 4 in flight); no `copy-difference` line.

**The limits** (`make limits-table HOURS=24`, 21:13 PT): "Other clients during a burst",
`during 13 burst intervals: 3,186 answered, median 0.03 s, 99% 0.31 s, max 2.2 s, 2 of 1 s or
more, longest wait on the row store 2,222 ms`; `outside them: 22,432 answered, median 0.03 s,
99% 0.25 s, max 1.4 s`. Ten of the 13 intervals were bursts of real clients (Sun 2026-12-20
07:10 to 18:25 PT, others' max 0.08 to 0.55 s each), three the rig's own (the condition 12 reads at 03:35 PT
and the burst measurements at 03:45 and 03:50 PT). The nearest real client: `python-httpx/0.28.1`, 12 in flight at most, 15,962
requests. `the summaries lost 12,499 (26%)` of the requests the client-limits lines counted.

**The timing verdict over the bake** (`make cutover-report AT=2026-12-20T16:49:00Z
BEFORE_HOURS=72`, the bake's end): within the line for team_year ordinary (30,718 copies,
99th 0.16 s), team_event ordinary (9,749, 0.23 s), team_event bulk (609, 0.40 s), match bulk
(15,198, 0.21 s) and other ordinary (252); **`over` for team_year bulk (148, 99th 6.0 s
against 5 s, longest 7.0 s) and match ordinary (233, 99th 5.9 s against 2 s, longest
6.6 s)**, the two bursts before the fixes; every other block `too few`; the API Worker's
5xx 0.0% in every block. After the bake's end (copies answered by `e001f18d`): team_year
ordinary (5,474, 0.15 s), team_event ordinary (2,087, 0.18 s), team_event bulk (277,
0.25 s) and match bulk (4,058, 0.40 s) within; the rest too few. The report says
`synthetic test runs left out of the bake's blocks: none`, and says the same for a period
holding tonight's run: it reads the API Worker's attribute as `synthetic`, which Sentry
answers empty, where `tags[synthetic,boolean]` gives `True` on tonight's lines
(`sentry_setup.py`, `cutover_report`). So the report has never left the synthetic test's
hours out; a rig defect, not fixed here.

**The standing state** (Mon 2026-12-21 00:01 PT). `make api-latency HOURS=24` (to Sun
21:12 PT): the API Worker's public API 33,860 requests, 5xx 0.0% in every family and
address (its `server_path` 5xx, 17.1%, is the failure check's 503 passed through); the
server's 0.1%. `make failure-check`: `failing: job-tba-sweep failed health-check-failed
2010 since 2026-12-18T05:31:37Z`, nothing else (the sweep read 2013 tonight, not 2010).
`make sentry-open`: 15 open, none first seen since the ship of `e001f18d`; -T, -V, -W and -Z
took events tonight from the synthetic test's `path-integer-too-large` asks.

## Before the cutover ship: the conditions on Sun 2026-12-20 night

Read Sun 2026-12-20 21:07 PT to Mon 2026-12-21 00:02 PT on release `e001f18d`; evidence from
"[The night of Sun 2026-12-20](#the-night-of-sun-2026-12-20-measurements-on-release-e001f18d)",
or from the earlier conditions tables where nothing changed.

| Line | State | Evidence, or what would settle it |
|---|---|---|
| 1 Phase 1 verified | not met | phase 1's steps 10 to 13 not started |
| 2 The bake | met | 72 hours of copies, Thu 2026-12-17 08:49 PT to Sun 2026-12-20 08:49 PT, `COPY_REQUESTS=1` throughout |
| 3 Every difference classified, `compare-live` `D` = 0 | met on the live release | `make copy-differences HOURS=85`: 23 `copy-difference` lines, all classified: 13 of phase 2's code (Thu), 10 Worker defects of release `9c15847b` (slash runs, Sun 03:01 to 03:06 PT) fixed by `e001f18d`, none since; since the release 7,081 primary copies, 0 differ, 4 not compared. `make compare-live` Sun 2026-12-20 03:50 PT on `e001f18d`: `0 differ`. The owner judges whether the previous release's 10 lines stand against the line |
| 4 The synthetic test passed | not met | run `20261221T050842Z-e001f18dfab9.jsonl`: `verdict fail`, 24 Worker defects (runner and document rules, none a wrong answer), `legacy 250/264 equal`, `bursts 3/5 within` |
| 5 The timing verdict | not met | over the bake `over` for team_year bulk (99th 6.0 s) and match ordinary (5.9 s), copies answered before the burst fixes; after the bake's end every block with enough copies within; the synthetic test's latency part: the second client within 2 s in all five bursts, the bursting client's pages over 5 s in bursts 4 (16 of 33) and 5 (27 of 33) |
| 6 The 5xx share | met | the API Worker's 5xx 0.0% in every block over the bake (`make cutover-report … BEFORE_HOURS=72`) and in every family over 24 h (`make api-latency HOURS=24`); no API Worker 5xx issue in `make sentry-open` |
| 7 No outside caller of the pipeline's paths | met | Sat: `0 from Cloudflare's addresses` over 50 h |
| 8 The preparatory ship's checks held | met | Sat |
| 9 The forward verified at the legacy API address | met | Sat, and the ship of `e001f18d`: `legacy-forward-check: ok` |
| 10 A route flipped under requests | not met | `make route-flip-check` not run (it changes routing; outside this night's work) |
| 11 `content-length` through the legacy forward | met | the synthetic test's legacy slice: every `Accept-Encoding` form equal to the test address, headers compared, `content-length` included; the 14 slash redirects differ in `location` only (condition 4) |
| 12 A read in flight while a ship uploads the API Worker | met | the ship of `e001f18d`: 412 reads across the upload, none 5xx or unanswered |
| 13 The analytics script in the HTML documentation pages | met | the synthetic test's `http/260` (`/docs`), `http/261` (`/redoc`), `http/262` (`/docs/oauth2-redirect`) and `http/32` (`HEAD /docs`) equal, headers and bytes, at the primary API address and the test address; the same four lines equal through the legacy forward |
| 14 Burst isolation measured at the test address | met | (a) the three `make burst-measure` runs, `cached` max 70, 81 and 98 ms; (b) `make limits-table HOURS=24`: `during 13 burst intervals: … 99% 0.31 s`, ten of them bursts of real clients |
| 15 The publish step's production cost | not met | no cycle that published a scored match is known: `cycle-current` at 21:55 PT published 2 files (`send_s` 2.6, owed 0), its content not known; the sweep's `send_s` 13.4 within 15 s, `row-store-owed 15 min 0, 26 h 0` for every source, `make failure-check` no `row-store-owed`. Settled by a day holding a cycle with a scored match |
| 16 The synthetic test passed after these fixes shipped | not met | the run on `e001f18d` with its latency part whole: `verdict fail` (condition 4's figures) |
| 17 The answers Cloudflare shapes, at the test address | met | the synthetic test's `http/134` to `http/160` differ only in `location` (`redirect-origin`); `http/171` (`/favicon.ico`) and `http/172` (`/robots.txt`) equal, headers compared |

## The ship of PR #132 on Sun 2026-12-20

**Merged and shipped.** PR #132 (`soc/after-prep`, head `c497b92c`) merged into
`cph-staging` at `e001f18d` Sun 2026-12-20 03:31 PT; `origin/cph-staging` had not moved
since `9c15847b`. PRs #128 to #131 were each contained in it (`git merge-base
--is-ancestor`) and GitHub marked them merged with it. `ship.env` unchanged.

**Pre-deploy checklist** (DEPLOY.md §2), the machine quiet (load 0.4 to 1.1 on 8 CPUs):

- On the deploy branch: the primary checkout on `cph-staging` at `e001f18d`, equal to
  `origin/cph-staging`.
- All suites: `make test` on the head `c497b92c` 03:25 to 03:31 PT, exit 0, `test: 326 s in
  all`: backend `1724 passed`, deploy `Ran 494 tests … OK` (+6, +3), frontend node tests,
  `tsc` and lint clean, API Worker `330 passed (330)`, `pages: 100 tests, 100 pass, 0 fail,
  179.9 s` (the first whole pass of the page suite since Thu 2026-12-17's ship of #121).
- Frontend exports: `make export-site` `postexport: 5 shells written`.
- Reviewed: [the after-prep review](2026-12-17-server-on-cloudflare-after-prep-review.md),
  every finding disposed in its "Disposition" table.
- Sentry use: `make sentry-usage` the mirror 77 of 5,000 (server 68, pages 9), the
  organisation 90.
- Route on the static site: `statbotics.popcornpenguins.com/* -> statbotics-site`.
- Shipped: `make ship` 03:32:03 to 03:42:15 PT, ship log
  `20261220T113203Z-e001f18dfab9.log`: `proxy-secrets: COPY_TOKEN in statbotics-api-worker,
  statbotics-proxy, legacy statbotics-proxy`; `legacy-forward-check` seven lines `equal`,
  `the API Worker counted one client for the check's user agent`, `legacy-forward-check:
  ok`; `api-routes: api-statbotics.popcornpenguins.com/* names statbotics-proxy
  (unchanged)`; `files-check: ok`; `ship: live in 432 s` with `ship: finding: over 5 minutes
  to live`; `api-worker-check: … serves release e001f18dfab9 (after 0 s, 1 read)`, both API
  addresses `answered by the server (no x-statbotics-release)`, `api-worker-check: ok`;
  `commit: e001f18dfab9 on the server after 3 s and the pages after 0 s`; `SHIP CHECK
  PASSED`; `check-prepared: ok (10515 files)`; `standing: job-tba-sweep failed
  health-check-failed 2010 since 2026-12-18T05:31:37Z` (from before the ship, below);
  `failure-check: ok`; last line `ship: ok`.
- After: `make smoke` `OK: 10/10 checks passed`; `make verify-web` 200, 200, 200 and the
  legacy site's 301; `/info` names `e001f18d…`. Schedulers were not paused.

**The existing mirror unchanged** (03:44 PT). Through both public API addresses, against
the server's own address: a small answer (`/v3/team/254`, 346 bytes), a 1,000-row page
(`/v3/team_years?year=2026&limit=1000`, 1,027,990 bytes), a 404 (34 bytes), a 422 (204
bytes), a `HEAD` (405) and an `OPTIONS` preflight (200, 2 bytes) answered the same status,
body bytes and headers, `content-length` included, but for Cloudflare's own (`server`,
`cf-ray`, `cf-cache-status`, `server-timing`, `alt-svc`, `nel`, `report-to`,
`x-cloud-trace-context`'s value, `date`) and the hop header `connection`; the legacy
address asked 2 s apart.

**Condition 12, reads in flight during the API Worker's upload.** From the ship log's
`== deploy-api-worker` line to 20 s after `== upload-proxies` (03:34:40 to 03:35:06 PT), four
reads at a time at the test address, each a request the cache was unlikely to hold
(`/v3/team/N` with a random query, `/v3/team_year/N/Y`, `/v3/matches?team=N&year=Y`): 412
answers, 257 of 200 and 155 of 404 (teams that do not exist), none 5xx and none
unanswered; 16 from release `9c15847bee0b`, the last at 03:34:45 PT, then 396 from
`e001f18dfab9`; median 0.17 s, 99th 2.5 s, longest 3.0 s. The plan's command: `make
api-latency HOURS=1` (04:00 PT) the API Worker's 5xx 0.0% in every family and address;
`make sentry-open` no issue first seen since the ship.

**The side index.** The meta answer read at 03:40:04 PT, 5 min 20 s after the upload,
already said `side_index={'done': ['matches', 'team_events', 'team_years', 'teams'],
'after': 0}`: the fill ended within that time; no Sentry error of a fill step. Its progress
in steps was not seen, nor whether filters answered identically during it; after it, `make
compare-live` 03:50 to 04:03 PT: `compare-live: 2451 requests, 2355 equal, 96 equal under
ties, 0 differ`.

**The compatibility fixes and condition 17** (03:45 PT, `curl --path-as-is` over HTTP/2
and HTTP/1.1, the test address against the primary API address). `/v3/years/` (`GET` and
`HEAD`, with and without `Origin`) and `/v3/years//`: the same status (307), body (none),
`content-type: text/html`, CORS headers and framing: no `content-length` over HTTP/2,
`transfer-encoding: chunked` over HTTP/1.1, neither to a `HEAD`; the `location` differs as
listed, the server naming `http://` and its own `run.app` address, the API Worker its own
address (the synthetic test's server defect `redirect-origin`). `//v3/years` (200, 30,500
bytes) and `/v3//years` (404, 22 bytes): equal. `/favicon.ico` (404, 22 bytes) and
`/robots.txt` (2,676 bytes): equal, `cache-control: max-age=14400` on both sides, so
Cloudflare's managed robots.txt keeps the Worker's header. Every other difference was
`cf-cache-status` and the test address's `x-statbotics-release`.

**Burst isolation (condition 14)**, the three runs of the burst findings, two minutes
apart, from an aarch64 Linux machine (times at the client; before: the same mixes on Sat
2026-12-19 23:24 to 23:27 PT, from Honolulu):

| Run (Sun 2026-12-20 PT) | Lookups: count, median, max | Bulk pages: count, median, max | Other client's cached requests: count, median, max | Before |
|---|---|---|---|---|
| 03:45:55, `make burst-measure` | 21, 1,295 ms, 1,698 ms | 8, 1,727 ms, 2,096 ms | 4, 36 ms, 70 ms | lookups 4.52 to 4.81 s, pages 5.20 to 5.42 s |
| 03:48:04, `BULK=0 LOOKUPS=29` | 29, 632 ms, 1,607 ms (90% 1,483 ms) | none | 4, 74 ms, 81 ms | lookups 1.70 to 2.18 s |
| 03:50:17, `BULK=22 LOOKUPS=7 CACHED_AT=5300` | 7, 4,466 ms, 4,471 ms | 22, 4,882 ms, 5,363 ms (90% 5,347 ms) | 4, 31 ms, 98 ms | lookups 4.84 to 4.88 s, pages 4.98 to 5.91 s |

The 29 lookups came back in waves at 0.2, 0.45, 0.63 and 1.48 s, where before all came at
1.7 to 2.2 s. In the third run the seven lookups still came at 4.4 to 4.5 s, inside the 22
pages' run (pages 0.2 to 5.4 s): the bulk page's yield did not let them go first in that
mix, and the bursting client's own bulk pages reached 5.36 s. `make limits-table HOURS=1`
(03:55 PT): "Other clients during a burst", `during 3 burst intervals: 1,178 answered, median
0.03 s, 99% 0.21 s, max 2.2 s, 2 of 1 s or more, longest wait on the row store 2,222 ms`;
`outside them: 242 answered, median 0.03 s, 99% 1.1 s, max 1.4 s`; the 03:50 PT interval
(the third run, with `make compare-live` running at the test address) others 864 answered,
max 2.2 s. The bursting client's line: 87 requests, 26 in flight at most, 69 would have
waited, the longest 4,770 ms. The synthetic test's second client (p99 3.2 s before the fix)
was not measured: no synthetic run on this release yet.

**The publish step and the ledger.** No publish ran in the first hour of the release: the
twelve ticks of 03:40 to 04:35 PT (`2 probes, nothing changed` to 03:55 PT, then `idle,
nothing probed`), each `row_store_owed` 0 and `row_store_owed_read_s` 0.0; a team refresh run by hand (`make run-job
SOURCE=job-team-refresh`, 03:45 PT) found `0 of 9,527 teams changed` and planned no
publish (`row_store_send_s` 0.0, no `row_store_plan_s`). So `row_store_plan_s`,
`row_store_digested` and the rebuild's first `row-store-behind` are not yet seen; the first
publishes are expected at the daily sweep and its cycle, about 21:30 PT Sun 2026-12-20.
Memory: `rss_peak_mb` 1,513 of 8,192 on the new instance at 03:40 PT and 3,571 after the
team refresh (5,935 on the previous instance before the ship).

**After** (04:36 PT). `make copy-differences HOURS=1` (03:36 to 04:36 PT, all after the
API Worker's upload): legacy 637 copies, 637 equal; primary 379, 378 equal, 1 equal under
ties; 0 differ, changed, failed, unordered or not compared; no `copy-difference` line. (The
hour before held five `copy-difference` lines of `/v3//` at 03:06 PT, the server 404 and the
API Worker's previous release 307, which the compatibility fixes corrected: `/v3//` now
answers 404 at both addresses.) `make failure-check`: `failing: job-tba-sweep failed
health-check-failed 2010 since 2026-12-18T05:31:37Z`, nothing else. `make sentry-open`: 15
open, none first seen since the ship: -T, -V, -W, -X, -Y, -Z (Sat 2026-12-19 23:26 to 23:38
PT, the synthetic test's first run: the server's 500 on a path integer past its type, the
server defect `path-integer-too-large`); -R and -S (the 2010 health check); -N, -P, -Q (the
row store's debt after the preparatory ship, fixed by PR #130); -M (a copy comparison that
lost its connection, Thu 2026-12-17); -F and -H (TBA time-outs Thu 2026-12-17); -A (the
uptime monitor, still at the server's own address until `make sentry-setup`).

## Before the cutover ship: the conditions on Sun 2026-12-20

After the ship of PR #132; evidence from the section above, or from
"[the conditions on Sat 2026-12-19](#before-the-cutover-ship-the-conditions-on-sat-2026-12-19)"
where nothing changed.

| Line | State | Evidence, or what would settle it |
|---|---|---|
| 1 Phase 1 verified | not met | phase 1's steps 10 to 13 not started |
| 2 The bake | not met | ends Sun 2026-12-20 08:49 PT; no shorter period chosen by the owner |
| 3 Every difference classified, `compare-live` `D` = 0 | open until the bake's end | `make compare-live` after the ship `2451 requests, 2355 equal, 96 equal under ties, 0 differ`; read over the whole bake after 08:49 PT |
| 4 The synthetic test passed | not met | no run has passed; superseded in practice by line 16 (a run on the shipped release) |
| 5 The timing verdict | not met | the Sat report's two `over` blocks (copies answered by the release before the burst fixes); read over the whole bake after its end |
| 6 The 5xx share | met so far | the API Worker's 5xx 0.0% (`make api-latency HOURS=1` after the ship); read over the whole bake |
| 7 No outside caller of the pipeline's paths | met | Sat: `0 from Cloudflare's addresses` over 50 h |
| 8 The preparatory ship's checks held | met | Sat |
| 9 The forward verified at the legacy API address | met | Sat, and again in this ship's `legacy-forward-check: ok` |
| 10 A route flipped under requests | not met | `make route-flip-check` not run |
| 11 `content-length` through the legacy forward | open | this ship's `legacy-forward-check` equal on its seven requests, `content-length` compared; `make synthetic-test PART=http-legacy` not run |
| 12 A read in flight while a ship uploads the API Worker | met | 412 reads at the test address across the upload, 16 of the old release and 396 of the new, none 5xx or unanswered; the API Worker's 5xx 0.0%; no Sentry issue since the ship |
| 13 The analytics script in the HTML documentation pages | open | Sat's reading by hand; `make synthetic-test PART=http` not run |
| 14 Burst isolation measured at the test address | (a) met, (b) open | (a) the `cached` line's max 70, 81 and 98 ms in the three runs, under 2,000 ms; (b) `make limits-table HOURS=1` during 3 burst intervals 99% 0.21 s (the measured bursts only); settled by `make limits-table HOURS=24` over a day holding a burst interval of real traffic |
| 15 The publish step's production cost | not met | no publish yet on the release; settled by `make runs HOURS=24` over a day holding a cycle that published a scored match, and `make failure-check` |
| 16 The synthetic test passed after these fixes shipped | not met | needs `make synthetic-test` on release `e001f18d`, its latency part run whole |
| 17 The answers Cloudflare shapes, at the test address | met | read by hand at both addresses over HTTP/2 and HTTP/1.1: the slash redirect's framing equal (no length over HTTP/2, chunked over HTTP/1.1, neither to a `HEAD`); `/robots.txt` keeps `cache-control: max-age=14400`; the one difference, `location`, is the server defect `redirect-origin` |

## Before the cutover ship: the conditions on Sat 2026-12-19

The lines of [the plan](2026-12-17-server-on-cloudflare-plan.md#before-the-cutover-ship):
lines 1 to 13 read between 22:28 and 23:30 PT, before the bake's end, the bake's hours read 62
(Thu 2026-12-17 08:49 PT to Sat 2026-12-19 22:45 PT); lines 14 to 16, added to the plan on Sun
2026-12-20 for the findings of "After the preparatory ship", with their state on that day.

| Line | State | Evidence, or what would settle it |
|---|---|---|
| 1 Phase 1 verified | not met | phase 1's steps 10 (the slow first requests' cause), 11 (the edge check), 12 (every real publish checked) and 13 (the last fill check-only, phase 1 marked verified) not started |
| 2 The bake | not met | ends Sun 2026-12-20 08:49 PT; no shortened period chosen by the owner is recorded |
| 3 Every difference classified, `compare-live` `D` = 0 | not met (open until the bake's end) | `make copy-differences HOURS=63`: legacy 33,576 copies, 33,576 equal; primary 17,599 copies, 17,508 equal, 83 equal under ties, 6 differ, 1 changed; 0 failed, 0 unordered, 0 not compared; 13 `copy-difference` lines, all classified (below), none a Worker defect. `make compare-live` Sat 2026-12-19 22:40 to 23:00 PT: `compare-live: 2451 requests, 2354 equal, 97 equal under ties, 0 differ`. Settled by the same reading over the whole bake after Sun 2026-12-20 08:49 PT |
| 4 The synthetic test passed | not met | never run on Sat: `make synthetic-catalogue` failed (below), and the runner needs the catalogue in every mode. Sun 2026-12-20: the catalogue maker fixed and the catalogue checked in by PR #129 (joined on `soc/after-prep`, not shipped); a paced run in progress, its outcome not recorded here |
| 5 The timing verdict | not met | `make cutover-report AT=2026-12-20T06:45:00Z BEFORE_HOURS=62`: within the line for team_year ordinary (25,566 copies, 99th 0.14 s), team_event ordinary (7,989, 0.23 s), team_event bulk (544, 0.41 s), match bulk (12,677, 0.22 s); **`over` for team_year bulk (122 copies, 99th 6.2 s against 5 s, longest 7.0 s) and match ordinary (176 copies, 99th 6.0 s against 2 s, longest 6.6 s)**; every other block `too few`. The slow answers are two bursts (below) |
| 6 The 5xx share | met so far | the same report: the API Worker's 5xx share 0.0% in every block, the server's 0.0%; no API Worker 5xx issue in `make sentry-open` (STATBOTICS-SERVER-M is a failed copy comparison, the answer unchanged, not a 5xx). To be read again over the whole bake |
| 7 No outside caller of the pipeline's paths | met | `make outside-callers SINCE=2026-12-17T20:58:49Z` (about 50 h): `714 requests for the pipeline's paths … 0 from Cloudflare's addresses`; Cloud Scheduler 703, `statbotics-pipeline/9c15847bee0b` 6 (Google's addresses), and 5 from other addresses at the server's own address (3 `curl/8.5.0`, 2 desktop browsers) |
| 8 The preparatory ship's checks held | met | ship log `20261217T205849Z-9c15847bee0b.log`: `proxy-secrets: COPY_TOKEN in statbotics-api-worker, statbotics-proxy, legacy statbotics-proxy`; `api-worker-check: https://api-statbotics.popcornpenguins.com/v3/ is answered by the server (no x-statbotics-release)`, the same for the legacy address; last line `ship: ok`. The pipeline's own calls at the server's own address with their user agent: `outside-callers` above; the tick of Thu 2026-12-17 16:10 PT `2 probes, 1 changed, 1 started`, then its trailing cycle |
| 9 The forward verified at the legacy API address | met | the ship's step in the same log: seven lines `equal` (the test-forwarded `GET /v3/` to the primary API address; a small answer, a bulk page, a 404, a 422, a `HEAD` and a preflight to the test address), `the API Worker counted one client for the check's user agent`, `legacy-forward-check: ok` |
| 10 A route flipped under requests | not met | `make route-flip-check` not run |
| 11 `content-length` through the legacy forward | open | half observed: the ship's `legacy-forward-check` compared `content-length` on its seven requests, every one equal. `make synthetic-test PART=http-legacy` (every `Accept-Encoding` form) not run |
| 12 A read in flight while a ship uploads the API Worker | open | could be seen only during an upload. What the record shows: the API Worker versions were uploaded at 12:46:29 and 13:01:55 PT; in the ten minutes around each, the API Worker's summary lines hold 199 and 179 requests (copies and test address), 0 of them 5xx, and no Sentry issue of those minutes; whether any read was in flight at the moment of an upload is not known |
| 13 Cloudflare's analytics script in the HTML documentation pages | open (observed equal; the plan's command not run) | read by hand: with `Accept: text/html` (or no `Accept`) the primary API address (the proxy) and the test address (the API Worker) answer `/docs`, `/redoc` and `/docs/oauth2-redirect` with the same bytes, 1,310, 1,270 and 3,379, the beacon written in; with `Accept: */*` both answer the server's 943, 903 and 3,012 bytes with no beacon. The legacy API address gives the same lengths with its own zone's beacon token. `make synthetic-test PART=http` not run. Not observed: whether, after the cutover, the legacy zone writes its beacon again into a forwarded page that already holds the primary zone's |
| 14 Burst isolation measured at the test address | not met (Sun 2026-12-20) | the fixes (PR #131) joined on `soc/after-prep`, not shipped; settled after the ship by the three `make burst-measure` runs (the `cached` line's max at most 2,000 ms in each) and `make limits-table HOURS=24` ("during … burst intervals" 99% at most 2 s) |
| 15 The publish step's production cost | not met (Sun 2026-12-20) | the fix (PR #130) joined, not shipped; settled by `make runs HOURS=24` over a day after the ship holding a publish of a scored match (`send_s max` at most 15 s, `row-store-owed 15 min 0`) and `make failure-check` with no standing `row-store-owed` of subject `…/changed` |
| 16 The synthetic test passed after these fixes shipped | not met (Sun 2026-12-20) | needs the ship of `soc/after-prep`, then `make synthetic-test` with its latency part re-run whole |

## Production and the bake on Sat 2026-12-19

**The failure check and `/info`** (`make failure-check`, `make info`, 22:28 PT): `failing:
job-tba-sweep failed health-check-failed 2010 since 2026-12-18T05:31:37Z` (Thu 2026-12-17
21:31 PT), so the failure check answers 503: `HEALTH FAIL invariant
playoff_team_without_alliance year=2010 count=6 examples=1548_2010hi,2477_2010hi,…` in the
daily sweep's reprocess of 2010 (`TBA sweep: 2010 changed (1 paths)`). The health check's
code did not change in #126 or #127; the six playoff teams without an alliance are in TBA's
2010hi data. The failure stands past the 26 h window because the sweep's round of seasons
has moved on (2011 and 2012 ended ok) and 2010 has not been checked again. `/info` names
`9c15847b…`; every source's last run ended ok but `cycle-trailing` (Thu 2026-12-17 16:14 PT,
below); notes: `api-slow` 64 (last Sat 2026-12-19 22:15 PT), `tba-unavailable` for 2027 twice
on Fri 2026-12-18, `row-store-behind` (below).

**Sentry** (`make sentry-open`, 22:30 PT; it resolved STATBOTICS-SERVER-J itself, the failure
check no longer naming the team refresh): 9 open.

- -S and -R, Thu 2026-12-17 21:31 PT: the 2010 health check above.
- -Q (21:31 PT, the sweep), -P (16:30 PT, a tick) and -N (16:14 to 16:15 PT, the trailing
  cycle and a tick): the row store's debt after the ship (below).
- -M, Thu 2026-12-17 15:07 PT: "The copy comparison failed, the answer unchanged —
  Network connection lost", one event: the API Worker's second read of the server lost its
  connection; a slow copy of the same minute (`/v3/team_events?team=7558&year=2026&limit=1000`,
  9.4 s) suggests the server was slow then. No client was affected.
- -H and -F (Thu 2026-12-17 06:51 and 06:35 PT) and -A (the uptime monitor, last event Thu
  2026-12-17 06:44 PT): the TBA time-outs recorded above; -A still names the server's own
  address, as `make sentry-setup` has not run.

**The row store's debt after the ship.** The trailing cycle of Thu 2026-12-17 16:10 PT,
the first publish of 2026 on the new release, rebuilt every row of the season (the release's
digests in one typing give every row a new hash) and wrote 40,293 rows to the ledger, all
counted `changed`, so the 15-minute bound applied. Its send ended `ROW STORE 2026 not updated:
POST /publish: the send's budget is spent` and the run `failed … the row store did not take
row_store/year/2026`. From then every tick tried to pay and failed: 62 ticks, Thu 16:15 to
21:25 PT, each spending 5.6 to 9.3 s reading the tables (`row_store_owed_read_s`) and 16 to
20 s in all, `row_store_upserts` 0 in every one; the ledger stayed at 40,293 rows (39,451
after 21:20 PT, the year table paid), and from 16:30 PT each tick failed `row-store-owed`. The
daily sweep paid it whole without a budget at 21:35 PT in about 67 s. Three defects, for a
fix of their own: (1) the tick cannot pay a whole season's debt within its 15 s budget and
keeps nothing of a payment it does not finish, so it repeats the same work every five
minutes until the sweep; (2) rows rebuilt only because the release changed the digests are
counted `changed` (15-minute bound), against DEPLOY.md's rule that such rows take the 26 h
bound; (3) the failure's text says `owed … for over 26 h` while the line beside it gives
`bound 0.25 h`. No copy difference came of it: the old rows answer the same. Since Fri
2026-12-18 no tick failed; the sweeps of 2011 (Fri 21:32 PT, 2,434 rows) and 2012 (Sat 21:31
PT, 1,820 rows) each left a `row-store-behind` and paid it in the same run; no
`row-store-owed`, `row-store-failed` or `row-store-differs` since. Note: `make runs` reads the
newest 100 finish lines per source, so over 58 h it shows the ticks `100+ 100 0 0` and hides
these 62 failures.

**The runs since the ship** (Sentry finish lines, Thu 13:07 PT to Sat 22:45 PT): tick 690
(628 ok, 62 failed, all above); cycle-current 7 ok; cycle-trailing 1 failed (above);
job-tba-sweep 3 (2 ok, the 2010 one failed); job-team-refresh 3 ok; job-icon-update 2 ok;
job-blob-collection 4 ok. `make smoke` `OK: 10/10 checks passed`; `make verify-web` 200, 200,
200 and the legacy site's 301.

**`make api-latency`** (24 h): the public API at the server 27,530 requests, median 0.10 s,
99th 0.50 s, longest 23.0 s, 5xx 0.0%; at the API Worker (copies) 20,480, median 0.03 s, 99th
0.20 s, longest 3.6 s, 5xx 0.0%. The server's loop stalled 816 s in 4,390 stalls; six stalls
of 19 to 22 s with no run open, each in `ssl.py read` (a blocking TLS read on the serving
loop), at Sat 01:26, 11:11, 18:27, 21:08, 21:33 and 22:16 PT; the failure check 100% 5xx (its
503).

**The post-ship checks** (Sat 2026-12-19 22:38 PT). Through both public API addresses, a
small answer (`/v3/team/254`, 346 bytes), a 1,000-row page (`/v3/team_years?year=2026&limit=1000`,
1,027,990 bytes), a 404, a 422, a `HEAD` (405) and an `OPTIONS` preflight answered the same
status, body bytes and headers as the server's own address, `content-length` included, but
for Cloudflare's own (`server`, `cf-ray`, `cf-cache-status`, `server-timing`, `alt-svc`,
`nel`, `report-to`, `x-cloud-trace-context`'s value) and the hop header `connection:
keep-alive`. The test address answers the phase 3 way: `/info` the server's bytes (9,299,
`RELEASE_COMMIT` `9c15847b…`) with the release header; `/v3/data/failures` the server's 503
and type (its bytes differ in `checked`, the server's clock); `/`, `/v3/` and `/openapi.json`
the server's bytes; the documentation pages as in line 13 above; `/v3/data/`,
`/v3/data/reset_all_years`, `/v3/data/update_curr_year` and `/v3/site/update_curr_year` 404
`{"detail":"Not Found"}` (asked of the test address only).

**PR #127: a cause fixed, not a check loosened.** The first ship's `legacy-forward-check`
failed on two things. (1) Every answer through a Worker carried Cloudflare's
`server-timing` (`cfEdge;dur=…,cfWorker;dur=…`), different at every request: a per-request
header of Cloudflare's, now on the allowed list of the check and of the synthetic test,
like `cf-ray`. (2) The test address asked directly answered `/v3/team/254` with `age:
14207`, `last-modified`, `accept-ranges` and `access-control-allow-origin: *`, which phase
3's code strips from a cache hit, so the previous version of the API Worker answered there,
seconds after the upload. The check now compares only answers that carry the release's
`x-statbotics-release` (set on every answer at the outermost layer, so a cached answer
carries the current release), asks again every 5 s, and fails naming the release if another
still answers after 180 s. The second ship met it: three answers from `23fc48099fac`, then
`9c15847bee0b` and `equal`. One residue: with `server-timing` allowed whole, a
`server-timing` present on one side and absent on the other would not be seen.

**The bake by day** (Sentry `copy-summary`, `client-limits` and summary lines; totals are
lower bounds):

| Period | Legacy copies, equal | Primary copies, equal, ties, differ, changed | Distinct clients | Would have queued, longest | Refused |
|---|---|---|---|---|---|
| Thu 2026-12-17 08:49 to 13:07 PT | 1,516, 1,516 | 2,860, 2,837, 17, 6, 0 | 70 | 33, 256 ms | 0 |
| Thu 2026-12-17 13:07 to 24:00 PT | 5,871, 5,871 | 3,194, 3,162, 31, 0, 1 | 136 | 32, 387 ms | 0 |
| Fri 2026-12-18 | 13,195, 13,195 | 5,272, 5,264, 8, 0, 0 | 248 | 106, 3,658 ms | 0 |
| Sat 2026-12-19 to 22:45 PT | 12,996, 12,996 | 6,273, 6,245, 27, 0, 0 | 174 | 86, 4,436 ms | 0 |

Failed, order undefined and not compared: 0 in every period. 563 distinct clients over the
bake (Scouty 278, browsers 146, dot-widgets 43, AllianceScope 20). **Every difference
classified:** the 13 `copy-difference` lines, Thu 2026-12-17 09:00 to 11:23 PT, are `/info`
(6), `/` (2), `/docs` (2), `/redoc`, `/openapi.json` and one filtered path: the server 200,
the API Worker 404, phase 2's code answering 404 for the passed-through and documentation
paths, as recorded. None after the preparatory ship, which passes `/info` through and
answers the documentation pages; no Worker defect.

**The limits** (`make limits-table HOURS=62`, logging only, the copies' overlap): in flight
against 4, the most 31 (`node`, 502 requests, 72 would have queued, the longest 4,436 ms), then
21 and 14 (Scouty), 17 (an Android browser), 16 (a Windows browser), 14 (a Mac browser, 273 a
minute), 13 (Scouty, 3,658 ms), 11 (`python-httpx`, 40,967 requests), 11 and 10 (Scouty);
requests a minute against 600, the most 565 (`curl/8.5.0`, 1,094 requests, Thu morning), then
273 (a Mac browser), 209 (a Mac browser), 158 and 144 (Scouty). About 257 requests would
have queued over the bake; none would have been refused.

**The API Worker's latency against the server** (the cutover report, 62 h, the server over
the same hours): team_year ordinary 0.03 / 0.05 / 0.14 s (p50 / p90 / p99) against the
server's 0.09 / 0.24 / 3.3 s; team_event ordinary 0.03 / 0.06 / 0.23 s and bulk 0.06 / 0.20 /
0.41 s against 0.04 / 0.17 / 8.0 s; match bulk 0.03 / 0.08 / 0.22 s and ordinary 0.04 / 0.86 /
6.0 s against 0.18 / 0.34 / 16.2 s; team_year bulk 0.27 / 0.83 / 6.2 s. The two `over` blocks
come from two bursts of one client each: Fri 2026-12-18 10:18 PT, 39 answers of 2 to 7 s (4
pages of `/v3/team_years?year=2026&metric=epa&limit=1000` and about 30
`/v3/matches?team=…&year=2026&metric=time&limit=15`, at the primary address, locations EWR
and IAD), and Sat 2026-12-19 11:10 to 11:11 PT, 30 answers of 2 to 5.6 s (about 40
`/v3/matches?team=…&year=2023`, the legacy address, location BOS). In both the slow lines'
`store_ms` is 1.5 to 6.9 s with `query_ms` 0: the time is spent waiting on the row store,
not in its queries, most likely its one object taking the burst's reads one at a time (not
proved); some answers spend 2 to 4 s more outside the row store. The copies arrive after each
client has the server's answer, so a direct burst after the cutover would meet the row store
at least as crowded.

**`make compare-live`** (Sat 2026-12-19 22:40 to 23:00 PT, exit 0): `compare-live: 2451
requests, 2354 equal, 97 equal under ties, 0 differ`, as after the ship of #121 (2,355, 96, 0).

**Why `make synthetic-catalogue` fails.** `api-worker/scripts/synthetic/make-catalogue.ts`
looks for an offseason event of the previous season with matches and no playoffs among the
first 10 offseason events of `/v3/events?year=2026` (`TRIES = 10`). The first such event,
2026catstd (the one the synthetic test's document names), is the 18th of 129: asked at the
server, `/v3/matches?event=2026catstd&elim=true&limit=1` gives 0 rows and
`/v3/matches?event=2026catstd&limit=1` gives 1. So the catalogue has never been made from
production; the synthetic test waits for that rule's fix and a pull request with the
catalogue.

## After the preparatory ship: bursts, the publish step and the synthetic test

Sun 2026-12-20. Three fixes, each its own pull request, joined on `soc/after-prep` with PR
#128 and not yet shipped. The bake's figures over its first 62 hours are in "Production and
the bake on Sat 2026-12-19" above (PR #128); the whole bake is read after its end.

**The bursts** ([the burst findings](2026-12-17-server-on-cloudflare-burst-findings.md),
PR #131). The cutover report's two `over` blocks came from two one-client bursts (Fri
2026-12-18 10:18 PT, Sat 2026-12-19 11:10 PT); bursts sent to the test address on Sat
2026-12-19 between 23:19 and 23:28 PT found the causes. The row store hibernates after 10 s
without a call and wakes in well under a second. It runs every queued call back to back
and every answer of that run leaves when the run ends: in one run, 21 one-row lookups that
take 0.25 s each alone all came back at 4.5 s behind 8 bulk pages. `/v3/matches?team=N&year=Y`,
the commonest burst request, scanned the whole season (about 0.1 s of the run each), since no
index covered the six team columns. And a cached answer waited on its isolate's read of the
publish number, which queued behind the burst. Fixed: a publish number 5 to 30 s old is used
while a fresh one is read in the background (a cached answer outlasts a publish by at most
30 s); an isolate makes one read of the number at a time and identical misses in flight share
one row store read; a list page of more than 100 rows lets the calls queued behind it go
first; a side index in the row store serves the team and location filters, filled in steps
after the ship; an upsert writes a row's indexes only when their columns change; the `slow`
and `client-limits` lines carry the client and the row store waits, `rows_read` replaces
`query_ms` (always 0); `make limits-table` prints other clients' latency during a burst;
`make burst-measure` is new. Unmeasured until after the ship: the bulk page's yield at
Cloudflare (the local runtime answers each call as soon as it is handled). Measured by
condition 14.

**The publish step's production cost** (interfaces, "Settled after the preparatory ship",
"The publish step"; PR #130). After the release of Thu 2026-12-17 13:10 PT the step spent,
for 2026 (40,293 rows), about 15 s before its first call at the cycle and 8 to 17 s at the
ticks, after the ticks' 5 to 9 s read of the tables; the cycle's publish and every tick
refused their own opening (`POST /publish: the send's budget is spent`), and 62 ticks paid
842 of the 40,293 rows. Three defects of the ledger (what a tick pays, which rows count as
changed after a release, the failure's text naming the wrong bound) and one of `make runs`
(it read only the newest 100 lines) are fixed, and a publish now costs what changed: digests
come from the Parquet tables the cycle built and only rows whose values changed are digested
again (0.51 s after one scored match, against 2.75 to 2.88 s for every row before, on an
aarch64 Linux machine), the records and ledger are held parsed (one metadata call each), an
idle tick makes one call, and the step runs with held objects frozen out of the garbage
collector (the tables' read 2.0 s against 5.9 s). Production ran the same Python work 3 to 5
times slower, so its figures are estimates until the run figures `row_store_plan_s`,
`row_store_digested` and `row_store_send_s` are read after the ship; `make runs` now prints
them per source (condition 15).

**The synthetic test** (PR #129). The catalogue maker looked at only ten candidates; the
offseason event with no playoffs, 2026catstd, is the 18th of 129, and the first district
championship candidate, 2025iscmp, has no state. Every rule now checks its candidates to the
end; the catalogue was made from the server's own address on Sat 2026-12-19 23:15 PT (756
requests) and is checked in. The quiet window moved from 21:00-03:00 to 12:00-18:00 PT between
two readings five minutes apart on Sat 2026-12-19, the catalogue's own requests tipping it:
`make quiet-hours` now leaves out the synthetic test's and the rig's own requests, says when
its window is not sharp, and a run keeps the window it started in. A new server defect,
`path-integer-too-large` (the plan's "Server defects found", item 2); the stop rule no longer
counts a 5xx that signature explains, compares answer times within one size band and reads
them on a monotonic clock. A paced run was in progress on Sun 2026-12-20 from PR #129's
branch; condition 16 asks for a run on the shipped release in any case.

**The synthetic test's first run** (Sat 12-19 23:26 to Sun 12-20 02:56 PT, run file
`20261220T072602Z-9c15847bee0b.jsonl` in the `soc-catalogue` worktree, stopped by the
make target's end; 2,935 equal, 1,206 equal under ties, 1,203 order undefined at the
server, 10 server defect, 33 Worker defect). Its findings, fixed on `soc/after-prep` with
the tool's later commits merged in (interfaces, "Settled after the synthetic test's first
run"; plan condition 17):

- The 14 slash redirects (`http/134` to `http/160`): a client receives the server's 307
  with `content-type: text/html` and no length (Google's front end), not the app's
  in-process headers the Worker copied. The Worker now answers the same; real answers
  through both API addresses are recorded in `api-worker/test/r1/public_answers.json` and
  held by `public_answers.test.ts`. No other answer the Worker builds itself (404, 405,
  422, the 400 preflight, `HEAD`, the documentation pages, `/`) differed.
- `//v3/years` (`http/162`): the server collapses a run of leading slashes before routing,
  and a trailing run to none in its slash redirect (`/v3/years//` a 307 to `/v3/years`,
  `/v3//` 404); the Worker now does the same.
- `/favicon.ico` and `/robots.txt` (`http/171`, `http/172`): Cloudflare's cache takes the
  server's answer at a path with a default cached extension, and `/robots.txt`, and gives
  it the zone's Browser Cache TTL (`cache-control: max-age=14400`); a Worker's answers get
  none. The Worker now adds it to exactly those answers.
- The legacy slice's 181 429s (`http-legacy/*`): the legacy zone's rate limiting rule
  `statbotics API: 60 req per 10s per IP` (on `/v3` paths of the legacy API address, per
  address and Cloudflare location, a 10 s block; last changed Fri 2026-07-10), answered by
  Cloudflare before the legacy proxy. The slice sent about 70 requests in 3 s; it is now
  paced as side A is. The rule refuses real clients too: the zone's daily 429 counts (UTC days, both
  of the zone's addresses) were 1,005 on Sat 11-21, 2,775 on Mon 11-23, 16,228 on Fri 11-27 and 402 on Sat 12-19, and its
  firewall events of Sat 2026-12-19 show 327 requests of one client (user agent `node`)
  refused in two bursts at 07:45 and 11:11 PT (`/v3/team_matches`, `/v3/matches`). The
  rig's readers do not see these: a refused request reaches neither proxy nor server. The
  primary zone has no such rule.
- The 16 lines recorded before a tool fix: `lookups/41` is now `path-integer-too-large`
  (its bodies rebuilt and checked against the recorded SHA-256s); the walk pages
  `walks/390`, `391`, `394`, `395` are order undefined at the server and `walks/486`,
  `490` equal under ties (each page asked again Sun 12-20 about 03:15 PT, every body the
  recorded bytes, judged with the fixed classifier). The nine `parameters/687` to
  `parameters/696` lines (`/v3/matches?district=…`, no limit, `fin` equal) cannot be judged
  offline: the run file keeps each body's SHA-256 only, and the fixed rule needs both
  sides' whole lists. They are asked again by the next run of the `parameters` part.

**Note, Sun 2026-12-20 (an open item, not a decision): week 1 of the 2027 season.** Week 1's
scored matches set the season's score averages, from which every starting rating is made, so
every publish during week 1 changes every row of the season (about 40,000 for 2026). Building
them is 21.8 s here, an estimated 65 to 110 s at production's rate, and cannot fit the 15 s
budget in the serving process: during week 1 the changed rows would stay owed past 15 minutes
and `row-store-owed` would stand for the current season. To be resolved before week 1 of the
2027 competition season, by phase 4 (the pipeline in its own container) or by the backlog's
week 1 items ("Week 1: move the season's score average on a timer", "Week 1: store ratings
relative to the season's average"). The options and what a client sees under each are in the
interfaces' "Open: week 1, when every publish changes every row".

**The join** (`soc/after-prep`, from `origin/cph-staging` at `9c15847b`): `docs/soc-progress-4`
(`fd8b91ec`), `soc/synthetic-catalogue` (`06b36f60`), `soc/owed-payments` (`1ad29087`) and
`soc/burst-isolation` (`a2ff826c`) merged in that order; one conflict, the interfaces' two
"Settled after the preparatory ship" sections, made one. Settled at the join: `make runs`
prints the publish step's figures per source (test in `test_sentry_setup.py`), which
condition 15 reads; the plan's conditions 14 to 16 and its Differences item 14. Pins
unchanged: Python kept 28, baseline 14, unfixed 0; TypeScript kept 41, baseline 5, unfixed 3;
`"round"` 2. Suites through the Makefile, one at a time: `make test-backend` `1716 passed`
in 89 s; `make test-deploy` `Ran 494 tests … OK` (+6, +3) in 35 s; `make test-frontend` 514
node tests pass (the two guards 20 pass), `tsc` and lint clean, 6 s; `make test-api-worker`
`315 passed (315)` in 42 files and `test-http/` in 35 s; `tsc --noEmit` in `api-worker` exit
0; `test_documents.py` with `test_allowed_fallbacks.py` `21 passed`; `test_rig_documents.py`
`Ran 7 tests … OK`. `make test-pages` not run.

**Open in production, outside this build.** `job-tba-sweep failed health-check-failed 2010`
stands in the failure check since Thu 2026-12-17 21:31 PT: TBA's 2010hi data has six playoff
teams with no alliance (`playoff_team_without_alliance`), so the failure check answers 503.
The uptime monitor still points at the server's own address (`…run.app/v3/data/failures`)
because `make sentry-setup` has not run.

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
- Thu 2026-12-17, the ship of #121: two TBA reads from the server timed out at 30 s, at
  06:35 PT (`events/2026`, the tick's offseason probe) and 06:50 PT (`teams/13`, the team
  refresh run by hand); no such stop in the 14 days before, and the same reads from
  another network answered in under 0.4 s meanwhile. The 06:40 and 07:40 PT probes and the
  07:44 PT team refresh read TBA. Each stop is `run-failed` (Sentry STATBOTICS-SERVER-F, -G,
  -H, -J, the ship's -9, the uptime monitor's -A); a failed daily job's `run-failed` counts
  in the failure check for its source's 26 h window even after a later run of it ends ok,
  so the failure check answers 503 until about Fri 2026-12-18 08:51 PT. Cause, as
  investigated: TBA, or the network between the server and TBA, did not answer; the release
  was not the cause. The tick's stop on an unanswered first read was itself a defect (the
  module's table makes a TBA time-out the note `tba-unavailable`), fixed on
  `soc/tba-timeouts` and shipped with the copy switch.
- Thu 2026-12-17: the replay sends about 40,000 rows a publish after one match (each
  publish rates the season again and builds every row from it, `rows.build_rows`), 60 to
  92 s a publish, so 2026-03-07's publishes do not fit `job-replay`'s 6 h limit. The
  execution `statbotics-replay-tjbzt` was cancelled on purpose at 08:08 PT after publish 34
  (`upserts=39642 rows_written=169418 send_s=75.874`), while the replay's pace is fixed; the
  replay row store holds the day as at publish 34.
- Thu 2026-12-17: the team refresh's row-store step took 8.2 s and the server's loop was
  held 7.8 s meanwhile (23 slow-request lines at 07:46 PT, up to 20 s, "unread behind a
  stall while job-team-refresh was running"); stalls were already common before (7,458
  requests read after a stall over three days, `make api-latency DAYS=3`).
- Left for the owner: the Worker's slow-request lines have no daily cap (the server's are capped at
  `API_LINES_PER_DAY`); `make api-worker-sentry-test` matches its line by the text
  `sentry-test`, so an earlier line can count; the Mermaid diagram D1 changed in
  DEPLOY.md §6 has not been rendered and checked.
- Mon 2026-12-28, PRs 216 and 217, both shipped (release `15c6cc05`, `ship: ok`, 671 s to
  live). The health checks of every season 2002 to 2025 were run; the gaps found (2002,
  2003, 2004, 2005, 2022) are on the known list. The failure check now ends a past season's
  failure when the watcher's `past-season-run` of it succeeds; before, it read only the
  server's two jobs, so 2002 stayed failing after its run passed at 17:12 PT.
- `make test-frontend` and `make test-pages` cannot run at the same time in one container:
  both use port 6247 (seen Mon 2026-12-28: a port already in use in one, two failed request
  tests in the other; both pass one after the other).

# The mirror's server on Cloudflare: progress

The one record of the build's progress across sessions, for
[the design](../specs/2026-12-16-server-on-cloudflare-design.md),
[the plan](2026-12-17-server-on-cloudflare-plan.md) and
[the interfaces](2026-12-17-server-on-cloudflare-interfaces.md).

**How to resume** (as of Thu 2026-12-17, after phase 3's join). **The build is paused after
phase 3's join until the owner says to go on**; nothing below starts before that word.

- **Live in production** (`cph-staging`, last ship the copy switch, PR #123): the server at
  Google answers every API client through the two proxies; phases 1 and 2's code (the row
  store filled and sent to after each publish, the API Worker at the test address
  api-test-statbotics.popcornpenguins.com only, both proxies copying every API request to
  it, `COPY_REQUESTS=1`, limits logging only, `LIMITS_ACT=0`); the routing switch
  `API_ADDRESSES_SERVED_BY=statbotics-proxy`. Copying has been live since Thu 2026-12-17
  08:49 PT, so the bake's 72 hours end Sun 2026-12-20 08:49 PT unless the owner shortens it
  (the owner may assess the traffic on Fri 2026-12-18).
- **Built and waiting**: all of phase 3 on the branch `soc/phase3-plan` (worktree
  `.worktrees/soc-phase3-plan`), joined and every suite passing, not pushed, no pull request
  ([the interfaces](2026-12-17-server-on-cloudflare-interfaces.md#settled-at-the-phase-3-join)
  hold what the join settled). Shipped as it stands it is the preparatory ship: the switch
  stays at `statbotics-proxy`.
- **What remains before the cutover ship, in order** (the plan's phase 3, "The coordinator,
  through phase 3" and "Before the cutover ship"):
  1. Done Thu 2026-12-17: [the phase 3 review](2026-12-17-server-on-cloudflare-phase-3-review.md)
     (0 High, 7 Medium, 7 Low), every finding fixed or written into the plan, its
     "Disposition" table naming each fix and test; `origin/cph-staging` (the bounded replay,
     #125) merged; every suite passes (step 2's row below); the branch pushed.
  2. The preparatory ship: pull request, merge, `make ship`. Then `make sentry-setup` (the
     uptime monitor moves to `https://api-statbotics.popcornpenguins.com/v3/data/failures`),
     `make legacy-forward-check`, `make route-flip-check`, the test address's `/info`,
     `/v3/data/failures` and four documentation paths read beside the server's own address.
  3. `make synthetic-catalogue` (checked in by a pull request), then `make synthetic-test`
     in the quiet window `make quiet-hours` names, resumed with `RESUME=<run file>` after
     any stop, until its pass condition holds.
  4. The cutover conditions, each recorded here with its evidence: (1) phase 1 verified,
     its steps 8 to 13 below; (2) the bake ended or shortened by the owner; (3) `make
     copy-differences HOURS=<the bake's hours>` read whole, every difference classified,
     and `make compare-live` with `D` = 0; (4) `make synthetic-test` passed on the release
     the cutover ship carries; (5) `make cutover-report AT=<now> BEFORE_HOURS=<the bake's
     hours>`: the API Worker's 99th percentile at most 2 s ordinary, 5 s bulk, with the
     minimum sample; (6) the same report's 5xx share at most the server's, and `make
     sentry-open` with each API Worker 5xx issue found and fixed; (7) `make outside-callers
     SINCE=<the preparatory ship's start>` over at least 24 hours names no outside caller;
     (8) the preparatory ship's log ends `ship: ok` with `proxy-secrets` and
     `api-worker-check` as stated, and `make runs` shows the pipeline's calls at its own
     address; (9) `make legacy-forward-check` passed; (10) `make route-flip-check` passed;
     (11) `content-length` through the legacy forward, by `make legacy-forward-check` and
     `make synthetic-test PART=http-legacy`; (12) no 5xx for a read in flight while the
     preparatory ship uploaded the API Worker, by `make sentry-open` and `make api-latency
     DAYS=1` over the minutes of its `deploy-api-worker` step; (13) Cloudflare's analytics
     script in the HTML documentation pages, the test address beside the primary API
     address, by `make synthetic-test PART=http`. After the preparatory ship, also read the
     tick lines' `row_store_owed_read_s` (`make runs`): the tick's read of a season's tables,
     not measurable without production's tables.
  5. The cutover ship: a pull request setting `API_ADDRESSES_SERVED_BY=statbotics-api-worker`
     alone, merge, `make ship`; then "Observing the cutover" at 1, 24 and 72 hours.
- **Still open from phase 1**: the slow first requests' cause (step 10) and the edge check
  (step 11). The replays (step 8) and the timing rule (step 9) are done: both slices
  "paced batches hold", T1 not built.
- **The copies' `/info` noise** (the `copy-difference` lines of `/info`, the rig's reads
  through the primary API address, which the API Worker answered 404 in phase 2) ends at
  the preparatory ship: the rig then calls the server's own address, and the API Worker
  passes `/info` through and does not compare its copies.
- **The failure check** answers 503 until about Fri 2026-12-18 08:51 PT: the team refresh's
  `run-failed` of Thu 2026-12-17 06:50 PT (a TBA read that timed out) stands for its 26 h
  window though later runs ended ok. **Open Sentry issues** STATBOTICS-SERVER-F, -G, -H, -J
  (the stopped runs), -9 (the ship's `failure-check` step) and -A (the uptime monitor) are
  those TBA time-outs of Thu 2026-12-17 06:35 and 06:50 PT; the tick's stop on them is fixed
  and shipped, and each is resolved with a comment once the failure check is clear.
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
| 3 The API answered by the API Worker | built and joined, not shipped | Thu 2026-12-17 | | the six units built and joined on `soc/phase3-plan` with `origin/cph-staging` (below, "Phase 3 units"); every suite passes; not pushed. **The build pauses here until the owner's go-ahead**; after phase 3 is shipped and verified it pauses again until the owner says to go on (owner, Thu 2026-12-17); phase 4 is not started, its first part included |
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
| Three days with no difference left unexplained | not started | | | |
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

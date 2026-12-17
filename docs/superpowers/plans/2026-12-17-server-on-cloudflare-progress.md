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
| 1 The row store, filled from Google | not started | | | |
| 2 Real requests compared | not started | | | |
| 3 The API answered by the API Worker | not started | | | |
| 4 The pipeline moves to Cloudflare | not started | | | |
| 5 The watcher's calendar, the purge and the clean-up | not started | | | |
| 6 Google removed | not started | | | the owner's yes: not asked |

## Phase 1 units

| Unit | State | Date | PR | Evidence |
|---|---|---|---|---|
| Step 0 (coordinator) | built | Thu 2026-12-17 | | backend `1571 passed`; deploy `Ran 323 tests … OK`; `test_rig_documents.py` `4 passed`; frontend node tests exit 0 (the guard `10 pass`); `yarn -s vitest run` in `api-worker` `3 passed`; `tsc --noEmit` exit 0. The API fixture made by `make_api_fixture.py` read-only from production: 2.9 MB of Parquet, 466 request lines from 60,000 log entries over Tue 2026-11-17 22:11 PT to Wed 2026-12-16 23:59 PT |
| W1 The row store and the API Worker | not started | | | |
| W2 The page exceptions | not started | | | |
| W3 The Worker's lines and their readers | not started | | | |
| P1 The publish step | not started | | | |
| P2 The replay of two match days (starts when P1 and W2 have merged) | not started | | | |
| C1 The answer comparison | not started | | | |
| D1 Deploy, rig and documents | not started | | | |
| T1 Two row stores taking turns (only if the rule calls for it) | not started | | | |

## Phase 1 coordinator steps

| Step | State | Date | Evidence |
|---|---|---|---|
| 1 Join (fixture rows and board vectors made again; P2 started and merged) and suites' times | not started | | |
| 2 Review of the whole | not started | | |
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

None yet.

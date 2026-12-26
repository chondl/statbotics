# The watcher in production, and Google retired: the plan

Builds [the design](../specs/2026-12-24-watcher-in-production-design.md) and
[its details](../specs/2026-12-24-watcher-in-production-design-details.md). The units are
cut so that each owns its files and meets the others only at the interfaces below, which
are settled before any unit starts: a unit that needs another shape changes this section
first. After the interfaces, every unit can run in parallel; unit 2 merges last before
W2, and unit 6 is shipped as W3. This design's ships are W1, W2 (the writer switch), W3,
G1 and G2; the season-file ships are always named in full.

When something expected is missing or failing, find out why and fix it where it is
written; never add a fallback, default, catch or second address to make the symptom go
away; a degradation is the owner's decision, not yours.

## Interfaces (unit 0, first)

Each interface is code and the contract file named here, which every side's tests read. A
contract file changes only at a joining step: a unit that needs another shape stops and
reports it.

1. **`DATA_WRITER`** (`ship.env`, built): `tick` or `watcher`; `make ship` refuses any other
   value before anything is built. Derived, in the Makefile only: `WATCHER_RUNS` (`none` for
   `tick`, `starter` for `watcher`), in `ROLL_ENV` and `JOB_ENV`, so the roll and every Cloud
   Run job are given it (`settings.ROLL_TUNABLES` and `settings.JOB_TUNABLES` name it, so
   `--list roll` and `--list job` print it). The production API Worker's `ROW_STORE_HOLDER`
   is the switch record's `holder` (interface 13), printed by `writer_switch.py --holder`,
   never derived from `DATA_WRITER` or the live revision. The derivation is the contract's
   `data_writer` (`backend/tests/data/writer_state_contract.json`).
2. **The refusal** (`backend/tests/data/watcher_writes_contract.json`, built):
   `settings.refuse_when_watcher_writes(entry: str) -> None` raises
   `settings.WatcherWrites(entry)` when `settings.watcher_runs() == "starter"`, and does nothing
   under `none` and `plain`; a malformed `WATCHER_RUNS` is `BadSetting`. A route that meets it
   answers 409 `{"detail": "the watcher writes production's data", "code": "watcher-writes"}`
   (`main.refuse_watcher_writes`, nothing at Sentry). A job's entry function calls the same
   refusal; the exception's text is `WATCHER WRITES: <entry> refused`, the last line of the
   job's traceback, and the process ends non-zero having written nothing. The contract file
   lists the routes and job entry functions, the store write functions the walk starts from
   (unit 1's `test_watcher_writes_refusal.py`), and the two writers that are not refused.
3. **Judging and starts** (`writer_state_contract.json`, `judged`): `failures/_started.json`
   gains `"sources": {"<name>": "<iso>"}`. `python -m failure_check --judged-since GROUP` (rig)
   writes the entry of every source of `GROUP` (`tick` or `watcher`) as now. In production the
   verdict judges the group the switch record's `writer` names (`judged.by_writer`): the
   `tick` group, the `watcher` group, or the source `writer-switch` alone under `switching` and
   `returning`; the groups are `judged.groups` (`src/writer_state.py` `GROUPS`). Each rule
   counts from the later of the last finish (the calendar's time for `calendar-age`) and the
   source's entry; a judged source without an entry is the item `no-start`; `writer-switch`
   is late after the record's `bound_at` (`writer_state.late`). The two new sources' entries
   in `sources.json` are `judged.new_sources`. The verdict takes the switch record
   (`writer_state.read(site_store.private())`) as an input beside the records, the start file
   and the calendar; a record that does not parse is `record-unreadable`.
4. **The adoption** (`python -m src.watcher.adopt`, source `writer-switch-jobs`, which has no
   `open_s`, so a failed adoption never holds the next drain; the return job runs under it too;
   `backend/tests/data/watcher_production_contract.json`, `jobs.adopt`): exits 3 writing
   nothing unless `writer_state.read` gives `switching` at step `drained` with
   `index_last_written_by: tick`, or a settled `tick` (the timing run); writes the keys tabled
   in the details, "The writer switch, step by step", step 4, and prints
   `ADOPT <key> written|unchanged bytes=<n>` and `ADOPT row-code inputs=<v> digests=<g>`;
   exit 0 only when every key is written or unchanged.
5. **The return job** (`python -m src.watcher.return_to_tick`, `jobs.return`): the details,
   "The way back", step 2; runs only from `returning` at `starter-removed` (the return job
   applies only when a watcher wrote the index, and the starter was deployed then), else exits
   3 writing nothing; prints `RETURN <key> written|unchanged bytes=<n>`. No restore branch.
6. **Past-season runs** (`python -m src.watcher.past_run --year Y [--close] [--rows-only]`;
   `backend/tests/data/watcher_grant_contract.json`, `past_runs`): the grant starts it as
   instance `past-{Y}-{serial}` with the nightly size and the container settings of a watcher;
   it writes `hist/{e+1}/…`, its season's fixed-name files and icons, and everything else
   under `watcher/past_runs/{Y}-{serial}/` only; it ends by `POST /past-done {"year": Y,
   "serial": int, "epoch": int, "close": bool, "rows": true | "whole"}` at
   `starter.internal` (403 from any instance not a past-season run, 400 for a year that is
   live); a `--rows-only` run sends the same five fields, its season's epoch unchanged and
   `rows: "whole"`. The grant hands the result to the watcher by `POST /past` with the same
   body on port 8080, after the nightly pass's check has ended, or at once on a day without
   play when no check runs, starting a watcher if none runs. The watcher installs the result
   (tables, answers, past copy part, index header) holding the right;
   `watcher/index_header.json` is the one home of `hist_epoch` and `hist_epochs`, written only
   by the watcher, which stamps it into every index write and writes the index after a `/past`
   even when no file changed. An instance that ends without `/past-done` is the failure
   `past-run-ended` (source `past-season-run`, subject the season); the request runs once
   more, then is dropped.
7. **The request list** (`backend/tests/data/watcher_requests_contract.json`, built):
   `watcher/requests.json` `{"schema": 1, "requests": [{"id": uuid, "kind": "past-season" |
   "resync", "year": int | null, "close": bool, "rows_only": bool, "by": str, "at": iso}]}`,
   with the rules of the contract (a resync has no year, close or rows_only; close and
   rows_only never together). The rig adds an entry with `requests_list.add` (read, append,
   `r2_api.put_conditional` over the ETag read, through R2's S3 interface, five tries); the
   grant parses with
   `watcher-starter/src/requests.ts` `parseRequests`, takes every entry at each alarm into its
   own storage and writes the list back without them over the ETag it read. A list that breaks
   the rules is refused whole by both sides. The contract's `makers` say which request each
   make target and `writer-switch` adds.
8. **Settings of the switch** (`writer_state_contract.json`, `bounds`; rig `writer_state.py`
   `BOUNDS`, `STEP_BOUND`): `WRITER_SWITCH_READ_S` (15), `WRITER_SWITCH_DRAIN_S` (3,615: the
   longest open window the drain judges by a record, 3,600, plus one read),
   `WRITER_SWITCH_FIRST_CYCLE_S` (900), `WRITER_SWITCH_STARTER_GONE_S` (300),
   `WRITER_SWITCH_ROLL_S` (900), `WRITER_SWITCH_STEP_S` (600), `WRITER_SWITCH_ADOPT_S` (1,800,
   until the fourth observation times the adoption), `WRITER_SWITCH_RETURN_S` (1,800),
   `WRITER_SWITCH_FULL_CYCLE_S` (1,800), `HANDOVER_CHECK_S` (600). Each record version's
   `bound_at` is its time plus the bound of the next step that applies. The clock
   `writer_switch.py` reads (`writer_switch._now`, `_sleep`) is one the tests move.
9. **The manifest object**: `watcher/manifest.json` (`files.manifest_key()` takes no year).
10. **The live copies**: `Files.sync_live(now_ms) -> List[str]` (the addresses to purge),
    called by `Watcher.cycle` after `_keep_right` when the right is held.
11. **Failure check vectors** (`backend/tests/data/failure_check_vectors.json`): written by
    unit 6 from the Python verdict before that code is removed: each case a set of records,
    `_started.json`, the switch record, a calendar, `WATCHER_RUNS`, a time and `since`, and
    the verdict and `/info` body expected.
12. **Production names** (`ship.env`, built; `watcher_production_contract.json`,
    `ship_env`, `resources`, `starter_settings`, `ship_steps`): `DATA_WRITER=tick`,
    `WATCHER_STARTER=statbotics-watcher`, `WATCHER_SIZE=2x6144x8000`,
    `NIGHTLY_SIZE=2x6144x8000`; the private bucket and data address as production's already
    are. The starter's own `CURRENT_SEASON` is `CURR_YEAR` read as text from
    `backend/src/constants.py` and its `TBA_URL` TBA's own address, neither passed to a
    container. The one-off jobs are `statbotics-adopt` and `statbotics-return`. The order of
    `make ship`'s steps, the new ones among them, and what each new step does under `tick`.
13. **The switch record** (`writer_state_contract.json`, built: `backend/src/writer_state.py`
    reads, `docs/superpowers/rig/deploy/writer_state.py` reads, moves and writes):
    `watcher/writer_state.json` `{"schema": 1, "writer": "tick" | "switching" | "watcher" |
    "returning", "step": str, "index_last_written_by": "tick" | "watcher", "holder": "none" |
    "required", "starter": "absent" | "deployed", "release": commit, "at": iso, "bound_at":
    iso | null}`. The steps of `switching` are `prepared`, `refusing`, `paused`, `drained`,
    `adopted`, `holder`, `starter`, `first-cycle`; of `returning` `begun`, `starter-removed`,
    `returned`, `holder-none`, `rolled`, `full-cycle`, `resumed`; a settled record's step is
    `settled`. The step `holder` sets `holder: required`, `starter` sets `starter: deployed` and
    `index_last_written_by: watcher`, `starter-removed`, `holder-none` and `full-cycle` undo
    them; a step of `returning` that does not apply (`step_effects.applies`) is passed over.
    `writer_state.advance` makes every move and refuses any other (`BadMove`);
    `writer_state.remaining` gives the way back's steps left. Absent reads as a settled `tick`.
    Written only by `writer_switch.py`, conditional on its ETag (`writer_state.write`,
    `r2_api.put_conditional`; a lost write is `Lost`). `r2_api.put_conditional` sends the
    write to R2's S3 interface (`R2_S3`, the scripts' `--s3`), signed with the S3 key derived in
    memory from the Cloudflare token (key id the token's id, secret the SHA-256 of its value),
    and reads stay on the v4 interface (`get_tagged`), whose ETag the S3 interface compares;
    the judging starts (`failures/_started.json`, interface 3) are written the same way. The
    holder is the record's `holder`
    (`writer_state.holder`).
14. **A run's open window** (`backend/tests/data/run_open_vectors.json`, built): a record's run
    is open while `last_started` is after `last_finished` and the time is before
    `last_started` plus the source's `open_s` in `sources.json` (3,600 for the server's
    sources: the service's request limit; each Cloud Run job's task time-out for the job
    sources): `failures.run_open(source, record, at) -> bool` and the rig's
    `run_window.run_open`, the drain's rule. A source without `open_s` raises `KeyError`.

The shared fixtures: `backend/tests/writer_fakes.py` (`record`, `seed_record`,
`seed_started`: switch records of every step and per-source starts in the suite's private
bucket); in the deploy suite `test_fakes.writer_record`, `CloudflareModel.seed` and
`CloudflareModel.stored`, whose S3 route honours `If-Match` and `If-None-Match: *` with a 412
and whose v4 route ignores them, each as seen.

The nightly pass's write right and the removal are not interfaces of this build: they ship
at G1 (unit 9).

## Units

| Unit | Builds | Depends on | Ship |
|---|---|---|---|
| 1. Server refusal and judging | the refusal called from every writing entry point; the verdict judging by the switch record, the later-of rule, `no-start`, `writer-switch` late at its bound; `failure_check.py --judged-since` and `--init` adding missing starts | interfaces 1 to 3, 13, 14 | W1 |
| 2. The ship | the new ship steps, `writer_switch.py` (both steps, the put-back, the drain, `--holder`), `watcher_deploy.py` (with `--check watcher`), `handover_check.py`, the jobs of the adoption and the return job, the make targets' request-list branch, `make smoke` without its update call under `watcher` | interfaces 1, 4, 5, 7, 8, 12, 13, 14 | W1 (tick branch), enables W2 |
| 3. Adoption and return | `adopt.py` (with its permission check), `return_to_tick.py` | interfaces 4, 5, 9, 13 | W1 |
| 4a. Watcher and past-season runs | `past_run.py`; the watcher's `/past` and the install, live copies each cycle, the season-independent manifest key, a past season's rows from its tables | interfaces 6, 9, 10 | W1 |
| 4b. Starter | the past-season queue, the request list taken, `/past-done`, the hand-over's timing, `past-run-ended`, production names | interfaces 6, 7 | W1 |
| 5. Nightly additions | the past seasons' recheck (`sweep.py`), icons, health checks, dated frozen answers, dated index copies | interface 6 | W1 |
| 6. Failure check and `/info` in the API Worker | the verdict and `/info` ported, held to vectors; the server's routes for them removed | interfaces 3, 11, 13 | W3 |
| 8. Documents | DEP §1 (season-file ship 3 and W2 in either order), DEP §3 heading and §12, `/info`'s epochs between W2 and W3, DR §3, §5, §9, CLAUDE.md, backend CLAUDE.md, WD, WDD, SD, the overview: the corrections listed in the details and in "Differences from the design" below | all units' names | W1 and W3 |
| 9. G1 | `Makefile` without `build-api`, `roll`, scheduler and Cloud Run steps and the rehearsal's Google parts; billing commands on Cloudflare's figures; the removal (`backend/src/watcher/removal.py`) and the nightly pass's write right for it, to the rules in the details | W2, W3, the rehearsal, weeks 1 and 2 | G1 |
| 10. G2 | the project's deletion steps (DEP §11), Google's code and documents removed | the owner's yes | G2 |

There is no unit 7: pages keeping the index and files 30 s left this plan for
[the backlog](../backlog.md), since the switch meets the 5-minute requirement without it.

### File ownership

A unit edits only the files listed for it, and adds new test files of its own named in
"Verification". Every other file is shared and is edited only at a joining step: the contract
files of the interfaces (`backend/tests/data/writer_state_contract.json`,
`watcher_writes_contract.json`, `watcher_production_contract.json`,
`watcher_requests_contract.json`, `run_open_vectors.json`, `watcher_grant_contract.json`),
`backend/src/writer_state.py`, the rig's `writer_state.py`, `run_window.py` and
`requests_list.py`, `backend/tests/writer_fakes.py`, `backend/tests/conftest.py`,
`backend/src/settings.py` and the allowed-fallbacks list's `PINNED` and `"round"` (the
coordinator's). A unit edits the allowed-fallbacks entries of its own files only and reports
its counts.

| Unit | May edit |
|---|---|
| 1 | `backend/src/data/router.py`, `backend/src/data/main.py`, `backend/src/row_store/fill.py`, `backend/src/site/season_figures_fill.py`, `backend/src/site/records_publish.py`, `backend/src/site/events_order_publish.py` (one refusal call each, at each entry); `backend/src/failures/__init__.py`, `backend/src/failures/sources.json`, `backend/src/failures/route.py` (until unit 6 removes its verdict route); `docs/superpowers/rig/deploy/failure_check.py`, `test_failure_check.py`; `backend/tests/test_failures.py`, `test_failure_route.py`, `test_route_failures.py` |
| 2 | `docs/superpowers/rig/deploy/Makefile`, `ship.env`, `deploy.sh`, `watcher_image.py` (accepting the production repository beside the rehearsal's), `r2_api.py`, new `writer_switch.py`, `watcher_deploy.py`, `handover_check.py`; `test_ship_target.py`, `test_fakes.py`, `test_matchday_rig.py`, `test_r2_api.py`; `docs/superpowers/rig/smoke/**`; `docs/superpowers/rig/deploy/DEPLOY.md` (its step lists and a new section "The writer switch"; the rest is unit 8's after unit 2 merges) |
| 3 | new `backend/src/watcher/adopt.py`, `backend/src/watcher/return_to_tick.py`; `backend/src/watcher/seed_copy.py` (docstring and calls) |
| 4a | new `backend/src/watcher/past_run.py`; `backend/src/watcher/watcher.py`, `files.py`, `server.py`, `rows.py`, `past.py`; `backend/tests/test_watcher_contract.py`, `test_watcher_publish.py` |
| 4b | `watcher-starter/src/*` (`requests.ts` extended, not its parser's rules), `watcher-starter/test/*` but `requests_contract.test.ts`, `watcher-starter/wrangler.toml` (comment) |
| 5 | `backend/src/watcher/nightly.py`, new `backend/src/watcher/sweep.py`; `backend/tests/test_watcher_nightly.py` |
| 6 | `api-worker/src/failure_check/` (new), `api-worker/src/index.ts`, `api-worker/wrangler.toml`, `api-worker/test/failure_check/` (new); `backend/src/failures/route.py` (after unit 1 merges), `backend/main.py` (`/info`'s failure part) |
| 8 | the documents in its row of the units table, `backend/tests/test_documents.py`, `docs/superpowers/rig/deploy/test_rig_documents.py`; it starts after units 1 to 5 have merged |

Units 1, 2, 3, 4a, 4b, 5 and 6 can start at once when unit 0 is merged: each owns its files
and meets the others only through interfaces 1 to 14. Unit 2 merges last before W2; unit 6
builds now and ships as W3, after unit 1 (both edit `route.py`, unit 6 after unit 1); unit 8
starts after units 1 to 5 have merged. Each merge is shipped at once under
`DATA_WRITER=tick`; the coordinator sets `PINNED` at each merge.

### Before W2 (checked, not built)

Each is read from its own records. W2 waits neither for 2026's window close nor for
season-file ship 3 (the owner's decision of Fri 2026-12-25): `writer-switch-prepare` prints
which has come (`writer-switch: starting trailing_year=<2026|none>
season_wide_fields=<embedded|left_out>`). Before Mon 2026-12-28 00:00 PT the grant queues
2026's window close and a past-season run does it; after the tick's close nothing is queued;
before season-file ship 3 the watcher writes the old fields embedded, as the tick does, and
ship 3 is then a hand-over (the design, "Season-file ship 3 under the watcher" and "2026's
window close in either order").

1. The routing switch in force for 24 h, through a daily sweep; `make cutover-report` meets
   2 s and 5 s; no `row-store-owed` or `row-store-differs` standing.
2. The observations, on rehearsal-named resources, each recorded in the details' table of
   outside systems: `make matchday-watcher DAY=2026-03-21 COMMIT=<release>` at `2x6144x8000`
   reaches a ready watcher; a nightly pass and a past-season run of 2025 run to their end,
   with the run's peak memory; two watchers through a handover, and a watcher, a nightly pass
   and a past-season run at once, start without a refusal; the adoption, run once under
   `tick`, timed. Run Sat 2026-12-26; the fixes they called for (the design's "W2's gates
   after the observations") shipped in a W1 before W2. The past-season run of 2025 to its end
   and the three containers at once are left to the next observation run
   (`make matchday-record-past SEASON=2025` once, then `make matchday-past-request YEAR=2025`
   before 03:00 Pacific of the plan's watch day); neither gates W2.
3. The calibration of conditional writes through R2's S3 interface (below, "Outside
   systems"): done Thu 2026-12-24, honoured; run again if the writer changes.
4. `make failure-check` answers 200; no 2027 event window falls on the day (a day without
   play).
5. Google's row store ledger owes nothing (`writer-switch-prepare` refuses otherwise): a daily
   sweep after the last ship that changed `backend/src` pays it.
6. For the next observation run, not gating W2: the seconds from a starter's deploy to its
   answered arm on a newly turned-on workers.dev address (the review of pull request 207, L5).

### W2

`DATA_WRITER=watcher` in `ship.env`, merged and shipped. The ship's log holds each step of
`writer-switch-prepare` and `writer-switch` (and of a put-back) and the first cycle's
counts. After it: `make failure-check`, `make info`, `make sentry-open`, the first nightly
pass's verdict the next morning. A W2 that ends `ship: failed (writer-switch)` has put the
tick back; its cause is read from the log and fixed, and the next ship starts again.

### W3, the TBA calibration, G1, G2

W3 is unit 6, after W2, with no date. The TBA calibration (the watcher's ask pattern against
TBA for ten minutes, read from its lines) runs before week 0 of 2027 and updates the details'
table of outside systems. G1 is unit 9 after the rehearsal and week 2 of 2027's events. G2
is unit 10, after 7 idle days and the owner's yes; ask the owner before deleting the
project.

## Verification

Each guarantee, the named contained test that would fail if it broke, and the command, run
from `docs/superpowers/rig/deploy`. Tests reach nothing outside the container they run in.
No test's length is set by a production interval: every interval the design names is a
setting the tests set small (interface 8, the lease, the grant's alarm), and time is moved
through `clock._wall_s`, `failures.now`, `writer_switch._now` and the clients' clocks; the
drain's, the first cycle's and the handover's bounds pass in a test by moving the clock, not
by waiting. The new tests use the existing slice harness (`tests/watcher_harness.py`, four
events) and fakes, and each finishes in seconds. The whole suite takes 13 to 14 minutes as
built (the architecture page, §8), past the few-minutes target; that defect is not this
plan's, and these tests must not add to it beyond seconds.

**The fakes**: TBA (the stand-in's `timeline.answer`, `tests/fake_tba.py`); R2
(`site_store.FakeMirror` with ETag preconditions; the deploy suite's `CloudflareModel`, whose
S3 route honours `If-Match` and `If-None-Match: *` and whose v4 route ignores them, as seen);
the row store (`tests/fake_row_store.py`;
the holder in the API Worker's local runtime); Google's storage (the suite's fake bucket in
`tests/conftest.py`, for the adoption and the return job); Cloudflare's Workers, Durable
Objects, containers and purge (the local runtime through `@cloudflare/vitest-plugin`, with the
machine and purge fakes); Cloud Scheduler, Cloud Run and wrangler (the deploy suite's
recorders, `test_fakes.py`); Sentry (`sentry_sent`, `run_lines`).

| Guarantee | Test | Command |
|---|---|---|
| The interfaces as built: the refusal's function, answer and entries; the switch record's reading, moves and conditional writes; the open window; the request list on both sides; the production names | unit 0: `test_watcher_writes_contract.py`, `test_writer_state.py`, `test_run_open.py`, `test_watcher_production_contract.py`; `test_writer_state.py`, `test_run_window.py`, `test_requests_list.py`, `test_ship_target.py::test_a_data_writer_other_than_tick_or_watcher_stops_the_ship_before_anything_is_built_naming_it`, `::test_watcher_runs_is_derived_from_data_writer_alone_and_given_to_the_roll_and_every_job`, `::test_ship_env_names_production_s_watcher_resources_as_the_contract_does`; `watcher-starter/test/requests_contract.test.ts` | `make test-backend`, `make test-deploy`, `make test-watcher-starter` |
| Every writing entry point of the server refuses under `watcher` and none under `tick`; an entry point found by walking calls to a store writer without the refusal fails | `test_watcher_writes_refusal.py::test_every_writing_entry_refuses_under_starter`, `::test_nothing_refused_under_none`, `::test_job_entries_raise`, `::test_every_store_writer_is_reached_through_the_refusal` | `make test-backend` |
| The judged group follows the switch record; under `switching` past its bound the check is 503; no record value leaves no writer judged | `test_failures.py::test_judged_group_follows_switch_record`, `::test_switching_past_bound_is_late`, `::test_no_record_value_judges_nothing` | `make test-backend` |
| Lateness counts from the later of the last finish and the judging start: no source late at birth, none late at once after a way back with week-old finishes, the starter's calendar age the same; a judged source without a start fails; a watcher that never cycled on a watch day is late | `test_failures.py::test_source_late_from_own_start`, `::test_way_back_with_old_finishes_not_late`, `::test_calendar_age_from_judging_start`, `::test_judged_source_without_start_fails`, `::test_watcher_late_without_any_cycle` | `make test-backend` |
| A run left open by a failed or killed run closes at its start plus its open window | `test_run_open.py` (unit 0), `test_writer_switch.py::test_drain_passes_after_failed_run` | `make test-backend`, `make test-deploy` |
| The switch refuses to begin unless the record says the tick wrote last, and changes nothing then; it begins before 2026's window close and before season-file ship 3, saying which in the log | `test_writer_switch.py::test_refuses_unless_tick_wrote_last`, `::test_switches_before_window_close_and_before_season_file_ship_3`, `::test_switches_after_window_close_before_season_file_ship_3`, `::test_switches_after_season_file_ship_3`, `::test_starting_line_names_what_the_switch_starts_from` | `make test-deploy` |
| The production starter is deployed with a release before season-file ship 3, its container given no `SEASON_WIDE_FIELDS` (the release's `embedded`) | `test_ship_target.py::ProductionWatcherDeploy::test_production_watcher_deploy_names`, `::test_production_container_settings_checked_first` | `make test-deploy` |
| Season-file ship 3 under the watcher: a hand-over from an embedded watcher to a left-out one of a new code version builds every row again and sends none, rewrites only the live season's event and team files and its season figures file (with their live copies and the index), records nothing, and equals the tick's publish under `left_out` | `test_watcher_ship_3.py::test_ship_3_hands_over_from_an_embedded_watcher_to_one_that_leaves_the_old_fields_out` | `make test-watcher` |
| A trailing season's window close is queued at its instant, and by a grant whose first cycle came after it when its first ready watcher still computes the season (the contract's `window_close` answers); a ready answer without `live_years` is not ready and is the note `ready-refused` | `watcher-starter/test/past.test.ts` "queues a run with close at Dec 28 00:00 Pacific", "queues the close when the first watcher still holds the trailing season after the instant", "queues none when the first watcher holds only the current season", "refuses a ready answer that does not say what the watcher holds"; `test_watcher_contract.py::test_the_watcher_answers_the_grants_calls_as_written` | `make test-watcher-starter`, `make test-watcher` |
| Which seasons are past is the index's, never the clock's: an adoption after the close instant over an index still naming 2026 leaves it to the watcher, whose `GET /ready` names it as the contract says; the close installed, the next watcher names only 2027; the return job then retires 2026 in Google's index, so the tick has no close left | `test_watcher_window_close.py::test_past_seasons_are_the_index_s_not_the_clock_s`, `::test_an_adoption_after_the_close_instant_over_an_unretired_index_closes_the_season_once` | `make test-watcher` |
| A record saying a watcher wrote the index last under a settled tick stops the ship before the roll, nothing changed; the step's refusal prints its contract line | `test_ship_target.py::WriterSwitchShip::test_a_record_saying_a_watcher_wrote_the_index_last_under_a_settled_tick_stops_the_ship_before_the_roll`, `test_writer_switch.py::test_a_refused_precondition_prints_its_line_and_changes_nothing` | `make test-deploy` |
| The switch runs in order: prepare, roll, pause, drain, adoption, holder, resync request and starter, first cycle, starts, record `watcher` | `test_writer_switch.py::test_tick_to_watcher_order` | `make test-deploy` |
| A drain held by a failed run's record ends by the clock and the switch completes | `test_writer_switch.py::test_drain_passes_after_failed_run` | `make test-deploy` |
| Any failed step, and every bound passing, puts the tick back in the same step: refusal off, holder `none` where it was made `required`, no starter, five jobs resumed, record `tick`; and the next ship with `DATA_WRITER=watcher` completes with no step by hand | `test_writer_switch.py::test_every_failed_step_puts_the_tick_back` (parametrised over each step and each bound), `::test_next_ship_converges_after_put_back` | `make test-deploy` |
| A ship whose process died mid-switch is finished by the next ship from the record | `test_writer_switch.py::test_record_left_switching_is_put_back_first`, `::test_record_left_returning_is_finished_first` | `make test-deploy` |
| The holder follows the switch record; on the way back every row send of the running watcher is accepted until the starter is removed; a put-back begun before the step `holder` never deploys `required` | `test_writer_switch.py::test_holder_follows_switch_record`, `::test_way_back_never_refuses_the_watchers_sends`, `::test_put_back_before_holder_keeps_none` | `make test-deploy` |
| A ship at the declared state changes nothing; a later ship hands the right over and waits for the new release, behind an open handover too | `test_ship_target.py::test_converged_ship_does_nothing`, `::test_handover_check_waits_for_release`, `::test_handover_check_waits_behind_open_handover` | `make test-deploy` |
| The way back runs in order: starter removed, return job, holder, roll, full cycle, resume, starts, record `tick` | `test_writer_switch.py::test_way_back_order`, `::test_no_tick_runs_before_the_full_cycle_has_published` | `make test-deploy` |
| The production deploy accepts production names only and checks the container's settings first; the rehearsal's refuses production names | `test_ship_target.py::test_production_watcher_deploy_names`, `::test_production_container_settings_checked_first`, `test_matchday_rig.py::test_rehearsal_deploy_refuses_production_names` | `make test-deploy` |
| The adoption copies the index, the records, the past copy and tables, and the sweep's ETags and digests; it writes nothing unless the record says the tick wrote last | `test_watcher_adopt.py::test_adopt_copies_every_key`, `::test_adopt_carries_sweep_etags`, `::test_adopt_refuses_unless_tick_wrote_last` | `make test-watcher` |
| After the adoption the first cycle writes only real differences | `test_watcher_adopt.py::test_first_cycle_after_adoption_writes_only_clock_files` (the tick publishes the slice to the fake buckets, the adoption runs, the watcher's first cycle writes no rows and only home and Upcoming files) | `make test-watcher` |
| After the way back the tick's index resolves every file, and the row store and its records are the watcher's | `test_watcher_return.py::test_tick_full_cycle_after_return_resolves_every_file`, `::test_records_after_return_are_the_watchers` | `make test-watcher` |
| An unchanged past season writes nothing; a changed one advances its epoch, and the index names it after the install | `test_watcher_past_run.py::test_unchanged_season_writes_nothing`, `::test_changed_season_named_after_install` | `make test-watcher` |
| A past-season run changes no key a reader of production uses until the watcher installs its result | `test_watcher_past_run.py::test_writes_only_its_own_keys` (the past copy, the header and `watcher/parquet/` byte-identical after the run) | `make test-watcher` |
| A nightly check after a past-season run, before and after the install, finds the watcher equal | `test_watcher_past_run.py::test_nightly_check_equal_around_past_run` (unit 4a's file: the install is 4a's, the check as built) | `make test-watcher` |
| Window close by a past-season run equals the tick's | `test_watcher_past_run.py::test_close_equals_tick_window_close` (the slice's season as trailing, both closes compared file for file and in the index) | `make test-watcher` |
| A rows-only run sends the whole season through the watcher | `test_watcher_past_run.py::test_rows_only_sends_whole_season` | `make test-watcher` |
| An event entering its window gets a live copy without a score | `test_watcher_live_copies.py::test_live_copy_follows_the_clock` (unit 4a) | `make test-watcher` |
| The manifest object does not depend on the season | `test_watcher_publish.py::test_manifest_object_key_is_season_independent` | `make test-watcher` |
| The watcher's teams equal the team refresh's | `test_watcher_teams.py::test_teams_equal_refresh_teams` (unit 4a) | `make test-watcher` |
| The nightly pass rechecks one past season serially and queues a changed one | `test_watcher_nightly.py::test_sweep_one_season_serial`, `::test_changed_season_queued` | `make test-watcher` |
| Icons, health checks, dated frozen answers and dated index copies each night | `test_watcher_nightly.py::test_icons_written`, `::test_health_checks_recorded`, `::test_frozen_answers_dated`, `::test_index_copy_dated` | `make test-watcher` |
| A score writes the forced set left out (45 files, 60 writes), and more embedded | `test_watcher_volume.py::test_score_writes_forced_set` (as built, both values on the slice; the whole recording's embedded figures, 2,212 files, 2,267 writes, 60 purge addresses, 2,658 rows, by `make season-file-volume SEASON_WIDE_FIELDS=embedded`, outside the suite) | `make test-watcher` |
| The grant runs past-season runs one at a time, hands results only after the nightly check or on a day without play, and records a run that ended without a result, trying once more | `watcher-starter/test/past.test.ts` "one at a time", "handed after the check", "ended without a result" | `make test-watcher-starter` |
| The grant takes the request list conditionally, the switch's resync request included | `watcher-starter/test/requests.test.ts` | `make test-watcher-starter` |
| Both sides hold to the grant's contract, its `past_runs` exchanges included | `test_watcher_contract.py` (unit 4a), `watcher-starter/test/contract.test.ts` (unit 4b), extended | `make test-watcher` |
| The API Worker's failure check and `/info` equal the Python's on every vector, switch records included; a newly failing source is one Sentry error | `api-worker/test/failure_check/vectors.test.ts`, `::alert_once.test.ts`, `info.test.ts` | `make test-api-worker` |
| The documents name the two switches, the switch record and the new steps | `test_documents.py`, `test_rig_documents.py` (extended) | `make test-backend`, `make test-deploy` |

At G1, unit 9 adds: the removal deletes only the enumerated families, keeps a planted file of
every other family and every file Google's `manifest.json` names, waits for a dated index at
least 7 days old, and runs only with the right and no past-season run
(`test_watcher_removal.py`); the nightly pass gets the right only with no watcher running
(`watcher-starter/test/nightly_lease.test.ts`).

**What a real run must still show** (not tests; each read from its own records): the four
observations before W2; the grant's write-back of the request list refused by `onlyIf` when
the rig changed the list since its read (believed from Cloudflare's reference); the first
production cycle's counts (W2's log); the first nightly pass equal (`watcher-differs`
absent); the first handover (W3's or the first later ship's log); TBA's rate at the watcher's
ask pattern (the calibration before week 0); the bill's rate for an unlisted size (the first
month's invoice); host restarts and their gaps, counted in weeks 1 and 2 of 2027 (the grant's
`instance-ended` lines and the watcher's run lines without a finish, the design's "A host
restart during play: accepted"); match-day lateness and API
latency with real clients (the rehearsal, then weeks 1 and 2 of 2027 from the watcher's
journals and `make cutover-report`).

## Outside systems

| System | Fake | Seen | Believed, and the calibration |
|---|---|---|---|
| Cloudflare's v4 object interface (the rig's `r2_api.py`, reads and plain writes) | `test_fakes.CloudflareModel` | a GET answers the object's quoted ETag as a header; a PUT answers its unquoted ETag in `result` (testdata/r2); a PUT ignores `If-Match` and `If-None-Match`, answering 200 and writing (Thu 2026-12-24, testdata/r2/conditional-*.json) | — |
| R2's S3 interface (the rig's `r2_api.put_conditional`, signed with the S3 key derived from the Cloudflare token) | `test_fakes.CloudflareModel`'s S3 route | `If-None-Match: *` over an existing object, a stale `If-Match` and `If-Match` on an absent object answer 412 with `PreconditionFailed` and write nothing; a PUT over the ETag the v4 GET answered, and `If-None-Match: *` while absent, answer 200 with the new quoted ETag (Thu 2026-12-24, testdata/r2/s3-conditional-*.json; `make r2-conditional-calibration` on `calibration/conditional-probe.json` in the private bucket) | — (another key id answers 401 `Unauthorized`: seen Fri 2026-12-25, testdata/r2/s3-get-other-key-id.json) |
| The Workers R2 binding (the grant's write-back of the request list) | Cloudflare's local runtime | — | a `put` with `onlyIf: {etagMatches}` that does not hold returns `null` and stores nothing (Cloudflare's Workers R2 reference). Seen when a rehearsal grant's write-back meets a list the rig changed since its read and the rig's request survives to the next alarm |

## Differences from the design

Building the interfaces found these; unit 8 carries them into the design and its details.

- **The holder is recorded, not inferred from the step.** The design's rule (`required` while
  `returning` before `holder-none`) gives `required` to a put-back begun before the step
  `holder`, when the holder was never made `required`: a ship that died there would deploy
  `required` beside a tick that sends without a holder number, and every tick's send would be
  refused. The record holds `holder` and `starter`, set and undone by their steps, and a
  put-back takes only the steps that apply.
- **The open window is the service's request limit, not the scheduler's deadline.** A run of
  the tick, a cycle or a daily job lives inside one request to the server, whose limit is
  3,600 s (`deploy.sh`, `--timeout=3600`); `deadline_s` (1,800) is Cloud Scheduler's wait for
  the answer. So each source has `open_s`, the drain's bound is 3,615 s, and the cycles, which
  have no `deadline_s`, are covered.
- **A refused job raises; it does not exit 2.** The reprocess job and the fills run as
  `python -c` drivers and functions, also called inside the server; the refusal raises
  `WatcherWrites` in both, and the job's last line is its text.
- **The steps without a named bound have one.** The roll, a pause or resume, the holder, the
  starter's deploy, the adoption, the return job and the full cycle each get a bound setting
  (interface 8), believed until a real run times them, so `bound_at` is defined at every step.
- **The way back begins with a recorded step** (`returning` at `begun`), written before the
  first step of the way back or a put-back, so the failure check judges `writer-switch` from
  its start.
- **The production starter's own `CURRENT_SEASON` and `TBA_URL`.** The starter requires both
  (`watcher-starter/src/settings.ts`); the deploy gives `CURR_YEAR` read from
  `backend/src/constants.py` and TBA's own address, and never passes either to a container.
- **`watcher_image.py` refuses every repository but the rehearsal's**; unit 2 lets it push to
  `WATCHER_STARTER`'s too.
- **A past-season run's result body** is the same five fields for a `--rows-only` run, with
  its season's epoch unchanged.

Changed by the owner's decisions of Fri 2026-12-25 (the design's "Differences from the code
as built" has the whole list):

- **W2 before season-file ship 3 and before 2026's window close.** "Before W2" loses both
  checks `writer-switch-prepare` made; the step prints `writer-switch: starting …` instead
  (`watcher_production_contract.json`, `ship_log_lines`). `watcher_deploy.deploy_starter`
  deploys a release that lists `SEASON_WIDE_FIELDS`, its container given no value.
- **`GET /ready` names the watcher's live seasons** (`watcher_grant_contract.json`,
  `grant_to_container`), so the grant queues a window close its first cycle took as the
  tick's when the watcher still computes the season.
- **The host restart's lateness is accepted**; restarts are counted in weeks 1 and 2 of 2027
  ("What a real run must still show").

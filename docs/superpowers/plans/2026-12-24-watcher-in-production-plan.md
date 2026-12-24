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

Written into the contract files named here, which both sides' tests read.

1. **`DATA_WRITER`** (`ship.env`): `tick` or `watcher`; `make ship` refuses any other value
   before anything is built. Derived, in the Makefile only: `WATCHER_RUNS` (`none` for `tick`,
   `starter` for `watcher`), added to `ROLL_ENV` and to every Cloud Run job's settings. The
   production API Worker's `ROW_STORE_HOLDER` is read from the switch record by
   `writer_switch.py --holder` (interface 13), never derived from `DATA_WRITER` or the live
   revision.
2. **The refusal** (`backend/tests/data/watcher_writes_contract.json`): `settings.refuse_when_watcher_writes(entry: str) -> None`
   raising `settings.WatcherWrites(entry)` when `settings.watcher_runs() == "starter"`; a route
   answers 409 `{"detail": "the watcher writes production's data", "code": "watcher-writes"}`;
   a job main exits 2 printing `WATCHER WRITES: <entry> refused`. The contract file lists the
   entries and the store write functions from which the test walks calls.
3. **Judging and starts**: `failures/_started.json` gains `"sources": {"<name>": "<iso>"}`.
   `python -m failure_check --judged-since GROUP` (rig) writes the entry of every source of
   `GROUP` (`tick` or `watcher`) as now. In production the verdict judges the group the
   switch record names (`tick`, `watcher`, or the source `writer-switch` alone under
   `switching` and `returning`), each rule counting from the later of the last finish (the
   calendar's time for `calendar-age`) and the source's entry; a judged source without an
   entry is the item `no-start`; `writer-switch` is late after the record's `bound_at`. The
   verdict takes the switch record as an input beside the records, the start file and the
   calendar.
4. **The adoption** (`python -m src.watcher.adopt`, source `job-reprocess`): exits 3 writing
   nothing unless the switch record is `switching` at step `drained` with
   `index_last_written_by: tick`, or `tick` with `index_last_written_by: tick` (the timing
   run); writes the keys tabled in the details, "The writer switch, step by step", step 4,
   and prints `ADOPT <key> written|unchanged bytes=<n>` and `ADOPT row-code inputs=<v>
   digests=<g>`; exit 0 only when every key is written or unchanged.
5. **The return job** (`python -m src.watcher.return_to_tick`): the details, "The way back",
   step 2; prints `RETURN <key> written|unchanged bytes=<n>`. No restore branch.
6. **Past-season runs** (`python -m src.watcher.past_run --year Y [--close] [--rows-only]`):
   the grant starts it as instance `past-{Y}-{serial}` with the nightly size and the
   container settings of a watcher; it writes `hist/{e+1}/…`, its season's fixed-name files
   and icons, and everything else under `watcher/past_runs/{Y}-{serial}/` only; it ends by
   `POST /past-done {"year": Y, "serial": int, "epoch": int, "close": bool, "rows": true |
   "whole"}` at `starter.internal` (403 from any instance not a past-season run, 400 for a
   year that is live). The grant hands the result to the watcher by `POST /past {"year",
   "serial", "epoch", "close", "rows"}` on port 8080, after the nightly pass's check has
   ended, or at once on a day without play when no check runs, starting a watcher if none
   runs. The watcher installs the result (tables, answers, past copy part, index header)
   holding the right; `watcher/index_header.json` is the one home of `hist_epoch` and
   `hist_epochs`, written only by the watcher, which stamps it into every index write and
   writes the index after a `/past` even when no file changed. An instance that ends without
   `/past-done` is the failure `past-run-ended` (source `past-season-run`, subject the
   season); the request runs once more, then is dropped.
7. **The request list**: `watcher/requests.json` `{"schema": 1, "requests": [{"id": uuid,
   "kind": "past-season" | "resync", "year": int | null, "close": bool, "rows_only": bool,
   "by": str, "at": iso}]}`; the rig and `writer_switch.py` write it conditionally
   (`r2_api.py`); the grant takes entries at each alarm and writes the rest back
   conditionally.
8. **Settings of the switch** (`writer_switch.py`): `WRITER_SWITCH_READ_S` (15),
   `WRITER_SWITCH_DRAIN_S` (1,800 plus one read), `WRITER_SWITCH_FIRST_CYCLE_S` (900),
   `WRITER_SWITCH_STARTER_GONE_S` (300), `HANDOVER_CHECK_S` (600); the clock it reads
   (`writer_switch._now`, `_sleep`) is one the tests move.
9. **The manifest object**: `watcher/manifest.json` (`files.manifest_key()` takes no year).
10. **The live copies**: `Files.sync_live(now_ms) -> List[str]` (the addresses to purge),
    called by `Watcher.cycle` after `_keep_right` when the right is held.
11. **Failure check vectors** (`backend/tests/data/failure_check_vectors.json`): written by
    unit 6 from the Python verdict before that code is removed: each case a set of records,
    `_started.json`, the switch record, a calendar, `WATCHER_RUNS`, a time and `since`, and
    the verdict and `/info` body expected.
12. **Production names** (`ship.env`): `WATCHER_STARTER=statbotics-watcher`,
    `WATCHER_SIZE=2x6144x8000`, `NIGHTLY_SIZE=2x6144x8000`; the private bucket and data address
    as production's already are.
13. **The switch record** (`backend/tests/data/writer_state_contract.json`, read by
    `writer_switch.py`, the adoption, the failure check and its vectors):
    `watcher/writer_state.json` `{"schema": 1, "writer": "tick" | "switching" | "watcher" |
    "returning", "step": str, "index_last_written_by": "tick" | "watcher", "release": str,
    "at": iso, "bound_at": iso | null}`, the steps named in the contract file in order;
    absent reads as `tick` with the index last written by the tick. Written only by
    `writer_switch.py`, conditional on its ETag. `writer_switch.py --holder` prints
    `required` while the record is `watcher`, `switching` at `holder` or later, or
    `returning` before `holder-none`, else `none`.
14. **A run's open window**: a record's run is open while `last_started` is after
    `last_finished` and the time is before `last_started` plus the source's `deadline_s`
    (`failures.run_open(record, now) -> bool`, used by the drain and by the verdict's
    `not-finished`).

The nightly pass's write right and the removal are not interfaces of this build: they ship
at G1 (unit 9).

## Units

| Unit | Owns | Depends on | Ship |
|---|---|---|---|
| 1. Server refusal and judging | `backend/src/settings.py` (refusal), the entry points in `src/data/router.py`, `src/data/main.py`, `src/row_store/fill.py`, `src/site/season_figures_fill.py`, the records and Events order fills; `src/failures/__init__.py` (judging by the switch record, the later-of rule, `no-start`, `run_open`), `sources.json` (`writer-switch`, `past-season-run`); `docs/superpowers/rig/deploy/failure_check.py` (`--judged-since`) | interfaces 1 to 3, 13, 14 | W1 |
| 2. The ship | `Makefile`, `ship.env`, `deploy.sh` (production starter steps), new `writer_switch.py` (both steps, the put-back, `--holder`), `watcher_deploy.py` (with `--check watcher`), `handover_check.py`; the Cloud Run job definitions of the adoption and the return job; the make targets' request-list branch; `make smoke` without its update call under `watcher` | interfaces 1, 4, 5, 7, 8, 12, 13, 14 | W1 (tick branch), enables W2 |
| 3. Adoption and return | `backend/src/watcher/adopt.py` (with its permission check), `return_to_tick.py`; `seed_copy.py` (docstring and calls) | interfaces 4, 5, 9, 13 | W1 |
| 4a. Watcher and past-season runs | `backend/src/watcher/past_run.py`, `watcher.py` (`/past` and the install, live copies each cycle), `files.py` (key, forced index write, `sync_live`), `server.py`, `rows.py` (a past season's rows from its tables) | interfaces 6, 9, 10 | W1 |
| 4b. Starter | `watcher-starter/src/*` (past queue, request list, `/past-done`, result hand-over timing, `past-run-ended`, production names in `settings.ts`), `wrangler.toml` comment | interfaces 6, 7 | W1 |
| 5. Nightly additions | `backend/src/watcher/nightly.py` and new `sweep.py`, `icons.py` use, dated index copies | interface 6 | W1 |
| 6. Failure check and `/info` in the API Worker | `api-worker/src/failure_check/`, `api-worker/src/index.ts` routing, `wrangler` binding; removal of `src/failures/route.py`'s verdict route and `/info`'s failure part from the server | interfaces 3, 11, 13 | W3 |
| 8. Documents | DEP §1 (season-file ship 3 before W2), DEP §3 heading and §12, a new DEP section "The writer switch" (with `/info`'s epochs between W2 and W3), DR §3, §5, §9, CLAUDE.md, backend CLAUDE.md, WD, WDD, SD, the overview: the corrections listed in the details | all units' names | W1 and W3 |
| 9. G1 | `Makefile` without `build-api`, `roll`, scheduler and Cloud Run steps and the rehearsal's Google parts; billing commands on Cloudflare's figures; the removal (`backend/src/watcher/removal.py`) and the nightly pass's write right for it, to the rules in the details | W2, W3, the rehearsal, weeks 1 and 2 | G1 |
| 10. G2 | the project's deletion steps (DEP §11), Google's code and documents removed | the owner's yes | G2 |

There is no unit 7: pages keeping the index and files 30 s left this plan for
[the backlog](../backlog.md), since the switch meets the 5-minute requirement without it.

Units 1, 3, 4a, 4b, 5 and 6 run in parallel once unit 0 is merged: each owns its files, and
each meets the others only through interfaces 1 to 14 (the switch record's shape and the
open window are written in unit 0, so unit 1's verdict, unit 3's adoption and unit 2's
switch read the same contract without waiting for each other). Unit 2 builds against the
interfaces in parallel and merges last. Each unit edits only the allowed-fallbacks entries
of files it owns and reports its counts; the coordinator sets `PINNED` at each merge. Each
merge is shipped at once under `DATA_WRITER=tick`.

### Before W2 (checked, not built)

`writer-switch-prepare` reads the first two itself and refuses W2 while either is false;
the rest are read from their own records.

1. Window close of 2026 has run: Google's `manifest.json` has `trailing_year` null and no
   non-Parquet 2026 entry (Mon 2026-12-28 or later).
2. Season-file ship 3 has shipped (earliest Thu 2026-12-31 15:27 PT, after the
   matching-files change): this release's `--list watcher` names no `SEASON_WIDE_FIELDS`.
3. The routing switch in force for 24 h, through a daily sweep; `make cutover-report` meets
   2 s and 5 s; no `row-store-owed` or `row-store-differs` standing.
4. The observations, on rehearsal-named resources, each recorded in the details' table of
   outside systems: `make matchday-watcher DAY=2026-03-21 COMMIT=<release>` at `2x6144x8000`
   reaches a ready watcher; a nightly pass and a past-season run of 2025 run to their end,
   with the run's peak memory; two watchers through a handover, and a watcher, a nightly pass
   and a past-season run at once, start without a refusal; the adoption, run once under
   `tick`, timed.
5. `make failure-check` answers 200; no 2027 event window falls on the day.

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
(`site_store.FakeMirror` with ETag preconditions); the row store (`tests/fake_row_store.py`;
the holder in the API Worker's local runtime); Google's storage (the suite's fake bucket in
`tests/conftest.py`, for the adoption and the return job); Cloudflare's Workers, Durable
Objects, containers and purge (the local runtime through `@cloudflare/vitest-plugin`, with the
machine and purge fakes); Cloud Scheduler, Cloud Run and wrangler (the deploy suite's
recorders, `test_fakes.py`); Sentry (`sentry_sent`, `run_lines`).

| Guarantee | Test | Command |
|---|---|---|
| Every writing entry point of the server refuses under `watcher` and none under `tick`; an entry point found by walking calls to a store writer without the refusal fails | `test_watcher_writes_refusal.py::test_every_writing_entry_refuses_under_starter`, `::test_nothing_refused_under_none`, `::test_job_mains_exit_2`, `::test_every_store_writer_is_reached_through_the_refusal` | `make test-backend` |
| The judged group follows the switch record; under `switching` past its bound the check is 503; no record value leaves no writer judged | `test_failures.py::test_judged_group_follows_switch_record`, `::test_switching_past_bound_is_late`, `::test_no_record_value_judges_nothing` | `make test-backend` |
| Lateness counts from the later of the last finish and the judging start: no source late at birth, none late at once after a way back with week-old finishes, the starter's calendar age the same; a judged source without a start fails; a watcher that never cycled on a watch day is late | `test_failures.py::test_source_late_from_own_start`, `::test_way_back_with_old_finishes_not_late`, `::test_calendar_age_from_judging_start`, `::test_judged_source_without_start_fails`, `::test_watcher_late_without_any_cycle` | `make test-backend` |
| A run left open by a failed or killed run closes at its start plus its deadline | `test_failures.py::test_run_open_ends_at_deadline` | `make test-backend` |
| The switch refuses to begin before 2026's window close in the index, while the release has `SEASON_WIDE_FIELDS`, or unless the record says the tick wrote last; it changes nothing then | `test_writer_switch.py::test_refuses_before_window_close`, `::test_refuses_while_season_wide_setting_exists`, `::test_refuses_unless_tick_wrote_last` | `make test-deploy` |
| The switch runs in order: prepare, roll, pause, drain, adoption, holder, resync request and starter, first cycle, starts, record `watcher` | `test_writer_switch.py::test_tick_to_watcher_order` | `make test-deploy` |
| A drain held by a failed run's record ends by the clock and the switch completes | `test_writer_switch.py::test_drain_passes_after_failed_run` | `make test-deploy` |
| Any failed step, and every bound passing, puts the tick back in the same step: refusal off, holder `none`, no starter, five jobs resumed, record `tick`; and the next ship with `DATA_WRITER=watcher` completes with no step by hand | `test_writer_switch.py::test_every_failed_step_puts_the_tick_back` (parametrised over each step and each bound), `::test_next_ship_converges_after_put_back` | `make test-deploy` |
| A ship whose process died mid-switch is finished by the next ship from the record | `test_writer_switch.py::test_record_left_switching_is_put_back_first`, `::test_record_left_returning_is_finished_first` | `make test-deploy` |
| The holder follows the switch record; on the way back every row send of the running watcher is accepted until the starter is removed | `test_writer_switch.py::test_holder_follows_switch_record`, `::test_way_back_never_refuses_the_watchers_sends` | `make test-deploy` |
| A ship at the declared state changes nothing; a later ship hands the right over and waits for the new release, behind an open handover too | `test_ship_target.py::test_converged_ship_does_nothing`, `::test_handover_check_waits_for_release`, `::test_handover_check_waits_behind_open_handover` | `make test-deploy` |
| The way back runs in order: starter removed, return job, holder, roll, resume, full cycle, starts, record `tick` | `test_writer_switch.py::test_way_back_order` | `make test-deploy` |
| The production deploy accepts production names only and checks the container's settings first; the rehearsal's refuses production names | `test_ship_target.py::test_production_watcher_deploy_names`, `::test_production_container_settings_checked_first`, `test_matchday_rig.py::test_rehearsal_deploy_refuses_production_names` | `make test-deploy` |
| The adoption copies the index, the records, the past copy and tables, and the sweep's ETags and digests; it writes nothing unless the record says the tick wrote last | `test_watcher_adopt.py::test_adopt_copies_every_key`, `::test_adopt_carries_sweep_etags`, `::test_adopt_refuses_unless_tick_wrote_last` | `make test-watcher` |
| After the adoption the first cycle writes only real differences | `test_watcher_adopt.py::test_first_cycle_after_adoption_writes_only_clock_files` (the tick publishes the slice to the fake buckets, the adoption runs, the watcher's first cycle writes no rows and only home and Upcoming files) | `make test-watcher` |
| After the way back the tick's index resolves every file, and the row store and its records are the watcher's | `test_watcher_return.py::test_tick_full_cycle_after_return_resolves_every_file`, `::test_records_after_return_are_the_watchers` | `make test-watcher` |
| An unchanged past season writes nothing; a changed one advances its epoch, and the index names it after the install | `test_watcher_past_run.py::test_unchanged_season_writes_nothing`, `::test_changed_season_named_after_install` | `make test-watcher` |
| A past-season run changes no key a reader of production uses until the watcher installs its result | `test_watcher_past_run.py::test_writes_only_its_own_keys` (the past copy, the header and `watcher/parquet/` byte-identical after the run) | `make test-watcher` |
| A nightly check after a past-season run, before and after the install, finds the watcher equal | `test_watcher_nightly.py::test_check_equal_around_past_run` | `make test-watcher` |
| Window close by a past-season run equals the tick's | `test_watcher_past_run.py::test_close_equals_tick_window_close` (the slice's season as trailing, both closes compared file for file and in the index) | `make test-watcher` |
| A rows-only run sends the whole season through the watcher | `test_watcher_past_run.py::test_rows_only_sends_whole_season` | `make test-watcher` |
| An event entering its window gets a live copy without a score | `test_watcher_live_copies.py::test_live_copy_follows_the_clock` | `make test-watcher` |
| The manifest object does not depend on the season | `test_watcher_publish.py::test_manifest_object_key_is_season_independent` | `make test-watcher` |
| The watcher's teams equal the team refresh's | `test_watcher_teams.py::test_teams_equal_refresh_teams` | `make test-watcher` |
| The nightly pass rechecks one past season serially and queues a changed one | `test_watcher_nightly.py::test_sweep_one_season_serial`, `::test_changed_season_queued` | `make test-watcher` |
| Icons, health checks, dated frozen answers and dated index copies each night | `test_watcher_nightly.py::test_icons_written`, `::test_health_checks_recorded`, `::test_frozen_answers_dated`, `::test_index_copy_dated` | `make test-watcher` |
| A score writes the forced set (45 files, 61 writes) | `test_watcher_volume.py::test_score_writes_forced_set` (as built) | `make test-watcher` |
| The grant runs past-season runs one at a time, hands results only after the nightly check or on a day without play, and records a run that ended without a result, trying once more | `watcher-starter/test/past.test.ts` "one at a time", "handed after the check", "ended without a result" | `make test-watcher-starter` |
| The grant takes the request list conditionally, the switch's resync request included | `watcher-starter/test/requests.test.ts` | `make test-watcher-starter` |
| Both sides hold to the grant's contract | `test_watcher_contract.py`, `watcher-starter/test/contract.test.ts` (extended) | `make test-watcher` |
| The API Worker's failure check and `/info` equal the Python's on every vector, switch records included; a newly failing source is one Sentry error | `api-worker/test/failure_check/vectors.test.ts`, `::alert_once.test.ts`, `info.test.ts` | `make test-api-worker` |
| The documents name the two switches, the switch record and the new steps | `test_documents.py`, `test_rig_documents.py` (extended) | `make test-backend`, `make test-deploy` |

At G1, unit 9 adds: the removal deletes only the enumerated families, keeps a planted file of
every other family and every file Google's `manifest.json` names, waits for a dated index at
least 7 days old, and runs only with the right and no past-season run
(`test_watcher_removal.py`); the nightly pass gets the right only with no watcher running
(`watcher-starter/test/nightly_lease.test.ts`).

**What a real run must still show** (not tests; each read from its own records): the four
observations before W2; the first production cycle's counts (W2's log); the first nightly
pass equal (`watcher-differs` absent); the first handover (W3's or the first later ship's
log); TBA's rate at the watcher's ask pattern (the calibration before week 0); the bill's
rate for an unlisted size (the first month's invoice); host restarts and their gaps (the
grant's lines); match-day lateness and API latency with real clients (the rehearsal, then
weeks 1 and 2 of 2027 from the watcher's journals and `make cutover-report`).

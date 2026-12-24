# The watcher in production, and Google retired: the plan

Builds [the design](../specs/2026-12-24-watcher-in-production-design.md) and
[its details](../specs/2026-12-24-watcher-in-production-design-details.md). The units are
cut so that each owns its files and meets the others only at the interfaces below, which
are settled before any unit starts: a unit that needs another shape changes this section
first. After the interfaces, every unit can run in parallel; unit 2 merges last before
ship 2, and unit 6 is shipped as ship 3.

When something expected is missing or failing, find out why and fix it where it is
written; never add a fallback, default, catch or second address to make the symptom go
away; a degradation is the owner's decision, not yours.

## Interfaces (unit 0, first)

Written into the contract files named here, which both sides' tests read.

1. **`DATA_WRITER`** (`ship.env`): `tick` or `watcher`; `make ship` refuses any other value
   before anything is built. Derived, in the Makefile only: `WATCHER_RUNS` (`none` for `tick`,
   `starter` for `watcher`), added to `ROLL_ENV` and to every Cloud Run job's settings; the
   production API Worker's `ROW_STORE_HOLDER` (`none` under `tick`; under `watcher`, `required`
   when the live revision's `WATCHER_RUNS` is `starter`, else `none` until `writer-switch` step 6).
2. **The refusal** (`backend/tests/data/watcher_writes_contract.json`): `settings.refuse_when_watcher_writes(entry: str) -> None`
   raising `settings.WatcherWrites(entry)` when `settings.watcher_runs() == "starter"`; a route
   answers 409 `{"detail": "the watcher writes production's data", "code": "watcher-writes"}`;
   a job main exits 2 printing `WATCHER WRITES: <entry> refused`. The list of entries is in the
   contract file.
3. **Per-source starts**: `failures/_started.json` gains `"sources": {"<name>": "<iso>"}`;
   `python -m failure_check --init` (rig) and `failure_check --judged-since` add an entry for
   each judged source lacking one, never moving one. The verdict counts a source's `base` from
   its own entry; a judged source without one is not late.
4. **The adoption** (`python -m src.watcher.adopt`, source `job-reprocess`): writes the keys
   tabled in the details, "The writer switch, step by step", step 5, and prints
   `ADOPT <key> written|unchanged bytes=<n>` and `ADOPT row-code inputs=<v> digests=<g>`; exit
   0 only when every key is written or unchanged.
5. **The return job** (`python -m src.watcher.return_to_tick`): the details, "The way back",
   step 2; prints `RETURN <key> written|unchanged|restored bytes=<n>`.
6. **Past-season runs** (`python -m src.watcher.past_run --year Y [--close] [--rows-only]`):
   the grant starts it as instance `past-{Y}-{serial}` with the nightly size and the
   container settings of a watcher; it ends by `POST /past-done {"year": Y, "epoch": int,
   "close": bool, "rows": true | "whole"}` at `starter.internal` (403 from any instance not a
   past-season run, 400 for a year that is live). The grant hands the result to the watcher
   by `POST /past {"year", "epoch", "close", "rows"}` on port 8080, with the resynchronisation
   it sends after the nightly pass's check (never before the check ends), or at once on a day
   without play, starting a watcher if none runs.
   `watcher/index_header.json` is the one home of `hist_epoch` and `hist_epochs`; a past-season
   run renews it, the watcher stamps it into every index write and writes the index after a
   `/past` even when no file changed.
7. **The request list**: `watcher/requests.json` `{"schema": 1, "requests": [{"id": uuid,
   "kind": "past-season" | "resync", "year": int | null, "close": bool, "rows_only": bool,
   "by": str, "at": iso}]}`; the rig writes it conditionally (`r2_api.py`); the grant takes
   entries at each alarm and writes the rest back conditionally.
8. **The nightly pass's write right**: the nightly pass asks `POST /lease {"instance": id}`
   for the removal only; the grant gives it only when no watcher instance runs, and asks it
   to `POST /stop` when it wants to start a watcher; it renews as a watcher does.
9. **The manifest object**: `watcher/manifest.json` (`files.manifest_key()` takes no year).
10. **The live copies**: `Files.sync_live(now_ms) -> List[str]` (the addresses to purge),
    called by `Watcher.cycle` after `_keep_right` when the right is held.
11. **Failure check vectors** (`backend/tests/data/failure_check_vectors.json`): written by
    unit 6 from the Python verdict before that code is removed: each case a set of records,
    `_started.json`, a calendar, `WATCHER_RUNS`, a time and `since`, and the verdict and
    `/info` body expected.
12. **Production names** (`ship.env`): `WATCHER_STARTER=statbotics-watcher`,
    `WATCHER_SIZE=2x6144x8000`, `NIGHTLY_SIZE=2x6144x8000`; the private bucket and data address
    as production's already are.

## Units

| Unit | Owns | Depends on | Ship |
|---|---|---|---|
| 1. Server refusal and judging | `backend/src/settings.py` (refusal), the entry points in `src/data/router.py`, `src/data/main.py`, `src/row_store/fill.py`, `src/site/season_figures_fill.py`, the records and Events order fills; `src/failures/__init__.py`, `sources.json`; `docs/superpowers/rig/deploy/failure_check.py` (`--init` sources) | interfaces 1 to 3 | 1 |
| 2. The ship | `Makefile`, `ship.env`, `deploy.sh` (production starter steps), new `writer_switch.py`, `watcher_deploy.py`, `handover_check.py`; the Cloud Run job definitions of the adoption and the return job; the make targets' request-list branch; `make smoke` without its update call under `watcher` | interfaces 1, 4, 5, 7, 12 | 1 (tick branch), enables 2 |
| 3. Adoption and return | `backend/src/watcher/adopt.py`, `return_to_tick.py`; `seed_copy.py` (docstring and calls) | interfaces 4, 5, 9 | 1 |
| 4a. Watcher and past-season runs | `backend/src/watcher/past_run.py`, `watcher.py` (`/past`, live copies each cycle), `files.py` (key, forced index write, `sync_live`), `server.py`, `rows.py` (a past season's rows from its tables) | interfaces 6, 9, 10 | 1 |
| 4b. Starter | `watcher-starter/src/*` (past queue, request list, `/past-done`, result hand-over timing, nightly lease, production names in `settings.ts`), `wrangler.toml` comment | interfaces 6 to 8 | 1 |
| 5. Nightly additions | `backend/src/watcher/nightly.py` and new `sweep.py`, `icons.py` use, `removal.py` under `src/watcher/` | interfaces 6, 8 | 1 |
| 6. Failure check and `/info` in the API Worker | `api-worker/src/failure_check/`, `api-worker/src/index.ts` routing, `wrangler` binding; removal of `src/failures/route.py`'s verdict route and `/info`'s failure part from the server | interface 11 | 3 |
| 7. Pages' 30 s | `frontend/src/api/core/reader.ts`, `freshness.ts`; `BLOB_GRACE`'s test | none | 1 |
| 8. Documents | DEP §3 heading and §12, a new DEP section "The writer switch", DR §3, §5, §9, CLAUDE.md, backend CLAUDE.md, WD, WDD, SD, the overview: the corrections listed in the details | all units' names | 1 and 3 |
| 9. G1 | `Makefile` without `build-api`, `roll`, scheduler and Cloud Run steps and the rehearsal's Google parts; billing commands on Cloudflare's figures | ships 2 and 3, the rehearsal, weeks 1 and 2 | G1 |
| 10. G2 | the project's deletion steps (DEP §11), Google's code and documents removed | the owner's yes | G2 |

Units 1, 3, 4a, 4b, 5, 6 and 7 run in parallel once unit 0 is merged. Unit 2 builds against
the interfaces in parallel and merges last. Each unit edits only the allowed-fallbacks
entries of files it owns and reports its counts; the coordinator sets `PINNED` at each merge.
Each merge is shipped at once under `DATA_WRITER=tick`.

### Before ship 2 (checked, not built)

1. Window close of 2026 has run (`make info`: `TRAILING_YEAR` null), Mon 2026-12-28 or later.
2. The routing switch in force for 24 h; `make cutover-report` meets 2 s and 5 s.
3. `make matchday-watcher DAY=2026-03-21 COMMIT=<release>` with the rehearsal's sizes set to
   `2x6144x8000` reaches a ready watcher.
4. `make failure-check` answers 200; no 2027 event window falls on the day.

### Ship 2

`DATA_WRITER=watcher` in `ship.env`, merged and shipped. The ship's log holds each step of
`writer-switch` and the first cycle's counts. After it: `make failure-check`, `make info`,
`make sentry-open`, the first nightly pass's verdict the next morning.

### Ship 3, G1, G2

Ship 3 is unit 6, before Sat 2027-01-09. G1 is unit 9 after the rehearsal and week 2 of 2027's
events. G2 is unit 10, after 7 idle days and the owner's yes; ask the owner before deleting
the project.

## Verification

Each guarantee, the named contained test that shows it, and the command, run from
`docs/superpowers/rig/deploy`. Tests reach nothing outside the container they run in; no
test's length is set by a production interval (every interval the design names is a setting
the tests set small, time moved through `clock._wall_s` and the clients' clocks). The new
tests use the existing slice harness (`tests/watcher_harness.py`, four events) and fakes, and
each finishes in seconds. The whole suite takes 13 to 14 minutes as built (the architecture
page, §8), past the few-minutes target; that defect is not this plan's, and these tests must
not add to it beyond seconds.

**The fakes**: TBA (the stand-in's `timeline.answer`, `tests/fake_tba.py`); R2
(`site_store.FakeMirror` with ETag preconditions); the row store (`tests/fake_row_store.py`;
the holder in the API Worker's local runtime); Google's storage (the suite's fake bucket in
`tests/conftest.py`, for the adoption and the return job); Cloudflare's Workers, Durable
Objects, containers and purge (the local runtime through `@cloudflare/vitest-plugin`, with the
machine and purge fakes); Cloud Scheduler, Cloud Run and wrangler (the deploy suite's
recorders, `test_fakes.py`); Sentry (`sentry_sent`, `run_lines`).

| Guarantee | Test | Command |
|---|---|---|
| Every writing entry point of the server refuses under `watcher` and none under `tick` | `test_watcher_writes_refusal.py::test_every_writing_entry_refuses_under_starter`, `::test_nothing_refused_under_none`, `::test_job_mains_exit_2`, `::test_every_store_writer_is_listed` | `make test-backend` |
| The tick's and the jobs' sources are not judged under `watcher`; the watcher's are | `test_failures.py::test_where_follows_watcher_runs` | `make test-backend` |
| No source is late at birth; lateness counts from its own start; a watcher that never cycled on a watch day is late | `test_failures.py::test_source_late_from_own_start`, `::test_unjudged_source_without_start_not_late`, `::test_watcher_late_without_any_cycle` | `make test-backend` |
| The switch runs in order: roll, starts, pause, drain, adoption, holder, starter, first cycle | `test_ship_target.py::test_writer_switch_tick_to_watcher_order` | `make test-deploy` |
| A drain past its bound stops before the adoption and the holder | `test_ship_target.py::test_drain_bound_stops_before_adoption` | `make test-deploy` |
| The holder follows `DATA_WRITER` and the live revision | `test_ship_target.py::test_holder_follows_data_writer` | `make test-deploy` |
| A ship at the declared state changes nothing; a later ship hands the right over and waits for the new release | `test_ship_target.py::test_converged_ship_does_nothing`, `::test_handover_check_waits_for_release` | `make test-deploy` |
| The way back runs in order: starter removed, return job, holder, roll, resume, full cycle | `test_ship_target.py::test_way_back_order` | `make test-deploy` |
| The production deploy accepts production names only; the rehearsal's refuses them | `test_ship_target.py::test_production_watcher_deploy_names`, `test_matchday_rig.py::test_rehearsal_deploy_refuses_production_names` | `make test-deploy` |
| The adoption copies the index, the records, the past copy and tables, and the sweep's ETags and digests | `test_watcher_adopt.py::test_adopt_copies_every_key`, `::test_adopt_carries_sweep_etags` | `make test-watcher` |
| A past-season result never reaches the watcher during the nightly check | `watcher-starter/test/past.test.ts` "handed with the resynchronisation, after the check" | `make test-watcher-starter` |
| After the adoption the first cycle writes only real differences | `test_watcher_adopt.py::test_first_cycle_after_adoption_writes_only_clock_files` (the tick publishes the slice to the fake buckets, the adoption runs, the watcher's first cycle writes no rows and only home and Upcoming files) | `make test-watcher` |
| The way back leaves every file the tick's index names present | `test_watcher_return.py::test_return_restores_removed_objects`, `::test_tick_full_cycle_after_return_resolves_every_file` | `make test-watcher` |
| An unchanged past season writes nothing; a changed one advances its epoch, and the index names it after the hand-over | `test_watcher_past_run.py::test_unchanged_season_writes_nothing`, `::test_changed_season_named_after_handover` | `make test-watcher` |
| Window close by a past-season run equals the tick's | `test_watcher_past_run.py::test_close_equals_tick_window_close` (the slice's season as trailing, both closes compared file for file and in the index) | `make test-watcher` |
| A rows-only run sends the whole season through the watcher | `test_watcher_past_run.py::test_rows_only_sends_whole_season` | `make test-watcher` |
| A past-season run touches no key the watcher writes | `test_watcher_past_run.py::test_writes_only_its_own_keys` | `make test-watcher` |
| An event entering its window gets a live copy without a score | `test_watcher_live_copies.py::test_live_copy_follows_the_clock` | `make test-watcher` |
| The manifest object does not depend on the season | `test_watcher_publish.py::test_manifest_object_key_is_season_independent` | `make test-watcher` |
| The watcher's teams equal the team refresh's | `test_watcher_teams.py::test_teams_equal_refresh_teams` | `make test-watcher` |
| The nightly pass rechecks one past season serially and queues a changed one | `test_watcher_nightly.py::test_sweep_one_season_serial`, `::test_changed_season_queued` | `make test-watcher` |
| Icons, health checks and dated frozen answers each night | `test_watcher_nightly.py::test_icons_written`, `::test_health_checks_recorded`, `::test_frozen_answers_dated` | `make test-watcher` |
| The removal deletes only files neither index names, written 7 days before, and only with the right | `test_watcher_nightly.py::test_removal_keeps_named_in_either_index`, `::test_removal_only_with_right` | `make test-watcher` |
| The grant runs past-season runs one at a time and hands results at night or on a day without play | `watcher-starter/test/past.test.ts` | `make test-watcher-starter` |
| The grant takes the request list conditionally | `watcher-starter/test/requests.test.ts` | `make test-watcher-starter` |
| The nightly pass gets the right only with no watcher running, and gives it back when asked | `watcher-starter/test/nightly_lease.test.ts` | `make test-watcher-starter` |
| Both sides hold to the grant's contract | `test_watcher_contract.py`, `watcher-starter/test/contract.test.ts` (extended) | `make test-watcher` |
| The API Worker's failure check and `/info` equal the Python's on every vector; a newly failing source is one Sentry error | `api-worker/test/failure_check/vectors.test.ts`, `::alert_once.test.ts`, `info.test.ts` | `make test-api-worker` |
| Pages keep the index and files 30 s; the blob grace still covers them | `frontend` freshness tests; `test_storage.py::test_blob_grace_covers_index_ttl` | `make test-frontend`, `make test-backend` |
| The documents name the two switches and the new steps | `test_documents.py`, `test_rig_documents.py` (extended) | `make test-backend`, `make test-deploy` |

**What a real run must still show** (not tests; each read from its own records): the size
2×6 GiB starting (before ship 2); the first production cycle's counts (ship 2's log); the
first nightly pass equal (`watcher-differs` absent); the first handover (ship 3's log); the
bill's rate for an unlisted size (the first month's invoice); host restarts and their gaps
(the grant's lines); match-day lateness and API latency with real clients (the rehearsal,
then weeks 1 and 2 of 2027 from the watcher's journals and `make cutover-report`).

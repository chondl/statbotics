# The match-day watcher: plan

The build of [the design](../specs/2026-12-23-match-day-watcher-design.md), whose
[details](../specs/2026-12-23-match-day-watcher-design-details.md) hold the figures and the
interfaces. Terms are the design's.

Every unit's brief carries the repository's brief line: "When something expected is
missing or failing, find out why and fix it where it is written; never add a fallback,
default, catch or second address to make the symptom go away; a degradation is the
owner's decision, not yours." Every review carries the review lens of the repository's
[CLAUDE.md](../../../CLAUDE.md#fallbacks). A unit that adds, removes or moves a site the
fallback guards flag edits only the entries of the files it owns and reports its counts;
the coordinator sets `PINNED` at each merge.

Nothing in this plan deploys to production or changes a production setting. Every
deployment named is of the rehearsal's own resources. Unit 8's change to the pages is
prepared on its branch and merged only at the owner's cutover.

## How the units are cut

Two units are separate when each can be finished without the other's result. The shapes
between them are settled first, in
[the details' interfaces](../specs/2026-12-23-match-day-watcher-design-details.md#interfaces-between-the-units):
the season's computation `compute_season`; the store's `read` and `write` and its keys; the container's and the grant's calls; the row store's holder; the
watcher's lines, `seen.jsonl`, `written.jsonl` and settings. A unit that needs a different
shape changes that section first and tells the units that use it.

Each unit is finished when its own tests pass against fakes. The work that joins units has
an owner in [The joining step](#the-joining-step).

## The units, riskiest first

### Unit 1: the watcher's size and speed in a Cloudflare container

**What makes it risky**: feasibility and resources. Every link of the chain marked "unit 1"
and the container's size, and so its cost and the margins, rest on a factor of 5 over the
local machine that nobody has measured in a container. The cycle must stay under 66 s.

**What it does**: a measurement image (linux/amd64, pushed with crane and wrangler's
registry credentials) holding the backend and a measurement entry that, with the existing
pipeline code only and the recorded Saturday: runs whole cycles in one process in the
design's order (ask the rehearsal's stand-in from the container; compute from a
start-of-day state and whole; build and send the score's own rows to the rehearsal's row
store, render and upload its own files; the same for the season-wide rows and files, with
sends and uploads in background threads); times each step, the cycle and the rebuild;
reports peak memory. Shapes, exactly: 1 vCPU with 2 GiB and 8 GB disk, 1 vCPU with 4 GiB,
2 vCPU with 4 GiB, and 4 GiB for the nightly pass. Also stops one instance mid-cycle to
time a new start and rebuild. Objects go under `measure/` in the rehearsal's site bucket
and are removed after.

**Owns**: `backend/watcher_measure/`,
`docs/superpowers/research/2026-12-23-match-day-watcher/measurements.md` (each figure
marked measured), the make target `watcher-measure` in `docs/superpowers/rig/deploy/matchday.mk`.

**Done when**: the figures file gives each "unit 1" link, the cycle's length (weeks 2 to 8
and a week-1 publish), the rebuild, and the instance size the build uses (the smallest
whose peak leaves a quarter free); the design's figures are corrected in the same pull
request. If the cycle is over 66 s, the report says so with the figures, and the second
process for files (the details, "Where it runs") becomes part of unit 4.

**Done** Wed 2026-12-23 ([the measurements](../research/2026-12-23-match-day-watcher/measurements.md)):
as built the watcher needs 1 vCPU with 8 GiB; on slow hosts with slow R2 writes a page
within a visit would be 339 s. What that requires before the real rehearsal is listed under
[Before the real rehearsal](#before-the-real-rehearsal).

### Unit 2: left the build

The saved point is a later improvement (the details, "Computing"). The work begun on it
stays on its branch as that improvement's start; nothing of it merges in this build, and no
rating code changes. What it had of this build moves to unit 4: the whole-season
computation it would have wrapped (`compute(year, objs, point=None)` becomes unit 4's
`compute_season`), the week-1 scenario, and the equality of rows and files with the tick's
whole-season publish across a night and with corrections. Its tests of `breaks`, of
`inputs_digest` and of resuming from a point stay on its branch.

### Unit 3: the watcher's store on R2 and its settings

**What makes it risky**: a change of the semantics every state read relies on. The
pipeline's state reads are by Google generation (`state_objects`); the watcher's must give
the same guarantees on R2 with ETag preconditions: no older copy used, a failure recorded
with its key. The row store's records (`record.py`) are shared with the tick, which keeps
Google's storage.

**What it does**: `store.read` and `store.write` through `R2Mirror`; the store chosen per
process for the row store's records and ledger, by a required setting with no default (the
tick: Google's storage; the watcher: R2), where for the watcher a precondition conflict on
the records is `watcher-lease-lost`, never re-applied; every watcher setting of the
interfaces and `python3 -m src.settings --check watcher`; the copy of past seasons' team
years and the EPA seed tables into the private bucket, run by the existing reprocess job,
which holds both Google's identity and the R2 key, and written again by every past-season
reprocess.

**Owns**: `backend/src/watcher/store.py`, `backend/src/watcher/seed_copy.py`, the store
choice in `backend/src/row_store/record.py` and `backend/src/google/state_objects.py`,
`backend/src/settings.py`; tests `backend/tests/test_watcher_store.py` and its cases in
`backend/tests/test_settings.py`.

**Done when**: the store's tests show each guarantee against `site_store.FakeMirror` with
ETag preconditions; the tick's tests pass unchanged; `tests/test_r2_openers.py` lists the
new opener.

### Unit 4: the watcher

**What makes it risky**: the most code and the most integration: the asking tiers, change
detection, the cycle that never waits for writes, the ordered and coalescing writers, the
purge list, the write right, the rebuild and the handover, the freeze, the nightly pass,
failures and lines. It is built against units 3 and 6's interfaces.

**What it does**: `compute_season` in `backend/src/watcher/season.py`, which runs the
tick's own steps unchanged on the answers the watcher holds (in place of the former
`compute(year, objs, point)`: the ingest `src.data.tba.process_year` with the answers
served through `src.tba.main.session`, then `apply_locations`, `avg`, `wins` and
`src.data.epa.main.process_year`); `python -m src.watcher` (the cycle loop) and
`python -m src.watcher --nightly` (the nightly pass); the calls `/ready`, `/stop`,
`/freeze`, `/resync`, `/changed`; the write right's client; rows through `send.plan_publish`/`send.send_plan` in
two publishes per cycle; files rendered by input digest through the renderers,
`site_store.mirror_put`, `publish_index` and `sync_live_copies`, the manifest object kept
through the store; the purge list to the grant; the failure kinds `watcher-behind` (from
`post_result_time`), `watcher-differs`, `watcher-blind`, `watcher-lease-lost` with their
titles; the sources `watcher`, `watcher-nightly` and `starter` and the `late` rule read
from `watcher/calendar.json`; the cycle lines with their own ceiling.

**Owns**: `backend/src/watcher/` except `store.py` and `seed_copy.py`;
`backend/src/failures/sources.json` and the kinds' entries in `backend/src/failures/`;
tests `backend/tests/test_watcher_equivalence.py`, `test_watcher_poll.py`,
`test_watcher_publish.py`, `test_watcher_restart.py`, `test_watcher_lease.py`,
`test_watcher_upcoming.py`, `test_watcher_nightly.py`, `test_watcher_isolation.py`,
`test_watcher_volume.py`, `test_watcher_failures.py`.

**Done when**: its tests pass on the slice with fakes, the equality with the tick's
whole-season publish at every cycle among them; no module of the tick imports it; no file
of the rating code changes.

### Unit 5: the rehearsal as the acceptance test

**What makes it risky**: it is the proof, and it must measure what constraint 3 means: from
each change's appearance, through Cloudflare's edge, with the watcher running and stopped.
The recording holds no posting, and the rehearsal as built reads no prepared file.

**What it does**: `PIPELINE=watcher` (a Cloud Run job of the rehearsal) and
`PIPELINE=watcher-cloudflare` (the rehearsal's containers through the starter); the
stand-in's posting scenario with a stretch in which the watcher is stopped; the conductor's
reads through the edge at the rehearsal's data address (live copies and team files through
the index) and of postings through the API; `written.jsonl` against the stand-in's
appearances; the report's rules 1 to 7 for the watcher, the tick's rules unchanged for
`PIPELINE=google`; the deliberate restart; the contained whole-day run compared with the tick's
publish every hour and at the day's end; each run's empty start of the `watcher/…` keys and the row
store's records.

**Owns**: `backend/matchday/` (conductor, report, contained, stand-in, load, `setup.py`,
`isolation.py`), `docs/superpowers/rig/deploy/matchday.mk` except `watcher-measure`, the
conductor's functions in `docs/superpowers/rig/deploy/deploy.sh` (`matchday_run*`); tests
`backend/tests/test_matchday_*.py` it changes or adds.

**Done when**: `make test-matchday` passes, with a contained run of the slice under
`PIPELINE=watcher` judged by the new rules against a stub watcher that follows the
interface.

### Unit 6: the starter and the row store's holder

**What makes it risky**: it decides when the watcher runs, who may write, what is asked on
days without play, and what is purged at production's zone. A wrong calendar leaves events
unwatched; a wrong right lets two watchers write; a wrong purge list touches addresses it
should not. It runs on the `durable_object` scheduling policy, in public beta.

**What it does**: the grant Durable Object (calendar, 30 s alarm, the asking tiers with
digests of 200 answers, the write right with growing numbers, the four-step handover, the
purge restricted to its data address, the nightly start, `watcher/calendar.json`, the
source `starter`'s record) and one Durable Object per watcher instance; the row store's
`holder` check under `ROW_STORE_HOLDER` (`required` or `none`, no default).

**Owns**: `watcher-starter/` (TypeScript, `wrangler.toml`, tests under
`watcher-starter/test/`), `api-worker/src/row_store/` (the holder check and its tests), the
make target `test-watcher-starter` in `docs/superpowers/rig/deploy/Makefile`.

**Done when**: its vitest suite passes in Cloudflare's local runtime with the containers,
TBA and the purge interface answered by fakes; the API Worker's suite passes with
`ROW_STORE_HOLDER=none` unchanged.

### Unit 7: deploying the rehearsal's watcher

**What makes it risky**: the path was walked once on Wed 2026-12-16 with the same token;
new are the rehearsal's data address on its bucket and the starter's secrets. If the token
is refused attaching the address, the unit stops and reports the permission Cloudflare's
answer names; nothing else in the plan waits on it except rule 5 through the edge.

**What it does**: builds and pushes the watcher's image, deploys the starter and the
container applications under the rehearsal's names with unit 1's sizes, attaches
`data-matchday-statbotics.popcornpenguins.com` to the rehearsal's site bucket, sets the
secrets from the values the rehearsal already holds (the deploy token as the starter's
purge secret), and refuses any name that is not the rehearsal's.

**Owns**: the watcher's functions in `docs/superpowers/rig/deploy/deploy.sh`
(`watcher_image`, `watcher_deploy`, `matchday_data_address`), `backend/Dockerfile.watcher`,
the watcher's lines of `docs/superpowers/rig/deploy/DEPLOY.md` §12; tests in
`docs/superpowers/rig/deploy/test_matchday_rig.py`.

**Done when**: `make test-deploy` passes and a deploy of the rehearsal's watcher answers
`/ready` through the starter.

### Unit 8: the pages' 30 seconds

**What makes it risky**: the least: two constants and the hints and tests that follow
them. It changes what production's pages do, so it waits for the cutover.

**What it does**: `INDEX_TTL_MS` and `FRESH_MS` to 30 s, the hints' "a minute while open"
to match, and the backend's `BLOB_GRACE` test against the new value.

**Owns**: `frontend/src/api/core/reader.ts`, `frontend/src/api/core/freshness.ts`, the
tests that pin them; the `BLOB_GRACE` check in `backend/tests/`.

**Done when**: `make test-frontend` and `make test-pages` pass on its branch; the branch is
left open for the cutover.

## The joining step

Owned by the coordinator, after the units merge:

- The make target `test-watcher` (the watcher's backend tests and the starter's suite,
  each one's time printed) in `docs/superpowers/rig/deploy/Makefile`, and
  `test-watcher-starter` in `make test`.
- The fallback guards' `PINNED` counts.
- The whole-day contained run, then the two real runs, and their figures into the design.

## Before the real rehearsal

What the container measurements show must be built or tuned before the real rehearsal, each
small and each with its test. Each changes the watcher's own path; the tick's path stays as
built.

1. **The past seasons' team years held once, compactly.** The watcher reads them once (from
   the private bucket's copy) into the columns the team pages use and hands them to the
   renderer; `storage.write_objs`'s team render takes them as an argument and reads every
   season itself only when given none (the tick). Owner: unit 4, with the seam in
   `backend/src/google/storage.py`. Test: `test_watcher_publish.py::test_held_past_seasons_render_identical_bytes`
   (every team file byte for byte against the render that reads them itself) and
   `test_watcher_volume.py::test_render_does_not_read_past_seasons` (the reader is not called
   in a cycle). Then `make watcher-measure` on 2 vCPU with 4 and 6 GiB for the peak and the
   render time; the smallest with a quarter free is the size.
2. **Uploads in a process of their own, their parallelism a setting.** `WATCHER_UPLOAD_WORKERS`
   (128 to start) in the watcher's settings; the files writer hands each batch to an
   upload process that holds its own `R2Mirror` (through the same guard). Owner: unit 4,
   with unit 3 for the setting. Test: `test_watcher_publish.py::test_uploads_in_own_process`
   (the batch reaches the fake bucket from the child, a failed put is `write-failed` naming
   the path, the index waits for the batch) and `test_settings.py` for the setting. Then
   `make watcher-measure` reports uploads of 3,674 objects at 32, 64 and 128 and the next
   computation's time beside them.
3. **The rows' batching tuned for the watcher.** `WATCHER_ROW_BATCH_ROWS` and
   `WATCHER_ROW_PAUSE_S` as the watcher's own settings (the tick keeps
   `ROW_STORE_BATCH_ROWS`, `ROW_STORE_PAUSE_S`), and the score's own rows ahead of waiting
   season-wide batches. Owner: unit 4. Test: `test_watcher_publish.py::test_own_rows_ahead_of_waiting_batches`
   and the existing holder and batch tests. Then a timed send of 17,624 rows to the
   rehearsal's row store at 500, 1,000 and 2,000 rows a batch (the row store's statement
   limits bound it), recorded in the measurements.
4. **The starter's instance types.** `WATCHER_INSTANCE_TYPE` and `NIGHTLY_INSTANCE_TYPE` set
   from items 1 and 2's measurements (2 vCPU, 4 or 6 GiB; the nightly pass 6 GiB until item 1
   is measured). Owner: unit 7. Test: `watcher-starter/test/settings.test.ts` for the values
   it accepts.
5. **The measurement's missing parts in the rehearsal's first container run**: the index,
   live copies and purge (about 67 objects and one request), and the rows sent to the real
   row store in week 1. Owner: unit 5, as lines of the report. Test:
   `test_matchday_report.py` cases that read them.

## Verification

Each guarantee of the design, the named test that shows it, and the command. `make test`
runs the backend suite (every `backend/tests/test_watcher_*.py` with it), the API Worker's,
the deploy tooling's, the pages' and the starter's. Tests reach nothing outside the
container they run in, and no test's length is set by a production interval: every
`WATCHER_*` interval is a setting the tests set small, and time is moved through
`clock._wall_s` and the clients' clocks.

**The fakes**:

| Outside system | Fake |
|---|---|
| TBA | the stand-in's `timeline.answer` (`backend/matchday/stand_in/`) mounted on `src.tba.main.session`, and `tests/fake_tba.py` |
| R2 | `site_store.FakeMirror` (`FAKE`, `PRIVATE_FAKE`), with ETag preconditions |
| The row store | `tests/fake_row_store.py`; for the holder check, the API Worker's own row store in Cloudflare's local runtime |
| Cloudflare's Workers, Durable Objects, containers and purge interface | Cloudflare's local runtime through `@cloudflare/vitest-plugin`, the containers and the purge interface answered by fakes in the test configuration |
| Sentry | the `sentry_sent` and `run_lines` fixtures |
| Google's storage | none: the watcher does not use it; `tests/conftest.py` refuses a real client |

**Guarantees and tests**:

| Guarantee | Test | Command |
|---|---|---|
| Rows and prepared files equal the tick's whole-season publish of the same answers after every cycle, across a night, with corrections | `test_watcher_equivalence.py::test_slice_every_cycle_equals_tick_publish`, `::test_across_a_night` (unit 4) | `make test-watcher` |
| The same over the whole recorded Saturday | the contained run's line `equivalence: 16 points equal` (every hour and the day's end) | `make matchday-local DAY=2026-03-21 PIPELINE=watcher` |
| Week 1 exact, files before rows | `test_watcher_equivalence.py::test_week1_scenario_every_cycle`, `test_watcher_publish.py::test_week1_files_first` (unit 4) | `make test-watcher` |
| The rating code is unchanged | the existing suite; `test_watcher_isolation.py::test_rating_code_untouched` (no watcher module patches or subclasses it) | `make test-backend` |
| The asking tiers, every day, team lists without condition, alliances while chosen | `test_watcher_poll.py::test_tiers`, `_team_lists_unconditional`, `_alliances_while_chosen`, `_ended_until_settled`; `watcher-starter/test/asking.test.ts` | `make test-watcher` |
| A cycle never waits for writes; own changes first; week 1 files first; coalescing | `test_watcher_publish.py::test_cycle_does_not_wait_for_uploads`, `_own_changes_first`, `_week1_files_first`, `_newer_value_replaces_pending` | `make test-watcher` |
| Only changed rows and files are written | `test_watcher_publish.py::test_writes_only_changed_rows`, `_renders_only_changed_files` | `make test-watcher` |
| A failed write stays visible and is written next cycle | `test_watcher_publish.py::test_failed_file_recorded_and_written_next_cycle`, `_failed_rows_sent_next_cycle` | `make test-watcher` |
| Lateness counted from appearance; a silent watcher and a blind event are failures | `test_watcher_failures.py::test_behind_from_post_result_time`, `_late_without_cycles`, `_blind_event` | `make test-watcher` |
| The purge lists only the fixed addresses written, only at its own data address | `test_watcher_publish.py::test_purge_list`; `watcher-starter/test/purge.test.ts` | `make test-watcher` |
| A posting reaches rows and files at the next cycle; the starter's change is followed until seen | `test_watcher_upcoming.py::test_posted_team_list`, `_posted_schedule`, `_changed_paths_until_seen` | `make test-watcher` |
| Nothing written before the rebuild ends; a stop mid-cycle ends equal | `test_watcher_restart.py::test_no_write_before_ready`, `_stop_mid_cycle_then_restart_equals_whole_season` | `make test-watcher` |
| One writer at a time, the handover in four steps | `test_watcher_lease.py::test_no_write_without_right`, `_records_conflict_is_lease_lost`; `watcher-starter/test/handover.test.ts`; `api-worker/test/row_store/holder.test.ts` | `make test-watcher`, `make test-api-worker` |
| The nightly pass: a wrong result is `watcher-differs`, new TBA data is a change | `test_watcher_nightly.py::test_same_inputs_difference_recorded_and_repaired`, `_new_answers_handed_over_without_failure` | `make test-watcher` |
| The starter's calendar and nightly start | `watcher-starter/test/calendar.test.ts`, `nightly.test.ts` | `make test-watcher-starter` |
| Production unchanged; the guards hold for the watcher | `test_watcher_isolation.py::test_tick_imports_no_watcher`, `tests/test_rehearsal_guards.py`, `tests/test_r2_openers.py`, `tests/test_settings.py` | `make test-backend` |
| The store's guarantees on R2 | `test_watcher_store.py::test_never_older_copy`, `_conflict_fails`, `_failure_recorded_with_key` | `make test-watcher` |
| Writes within the design's volume figures | `test_watcher_volume.py::test_slice_writes_within_figures`; the contained whole-day run's Class A and rows written | `make test-watcher`; `make matchday-local DAY=2026-03-21 PIPELINE=watcher` |
| The rehearsal's rules judge the watcher | `test_matchday_report.py` cases for rules 1 to 7 | `make test-matchday` |
| Every view within 5 minutes, postings with the watcher running and stopped, the API within constraint 1 while writing, the row store equal | the rehearsal's report, rules 1 to 7 | `make matchday DAY=2026-03-21 PIPELINE=watcher`, then `PIPELINE=watcher-cloudflare` |
| The container's speed, size and rebuild | unit 1's figures file | `make watcher-measure` |
| The pages' 30 s | the frontend tests that pin `INDEX_TTL_MS` and `FRESH_MS` | `make test-frontend` on unit 8's branch |

The goal is met when the run with `PIPELINE=watcher-cloudflare` passes rules 1 to 6. The
whole-day contained run and the two real runs are measurements run in the joining step;
they are not in `make test`, since they need the recording and production's past seasons,
which are not in the repository.

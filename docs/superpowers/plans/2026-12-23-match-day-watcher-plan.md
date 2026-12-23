# The match-day watcher: plan

The build of [the design](../specs/2026-12-23-match-day-watcher-design.md), whose
[details](../specs/2026-12-23-match-day-watcher-design-details.md) hold the figures and the
interfaces. Terms are the design's.

Every unit's brief carries the repository's brief line: "When something expected is
missing or failing, find out why and fix it where it is written; never add a fallback,
default, catch or second address to make the symptom go away; a degradation is the
owner's decision, not yours." Every review carries the review lens of the repository's
[CLAUDE.md](../../../CLAUDE.md#fallbacks). A unit that adds, removes or moves a site the
fallback guards flag edits only the entries of the files it owns and reports its counts.

Nothing in this plan deploys to production or changes a production setting. Every
deployment named is of the rehearsal's own resources.

## How the units are cut

Two units are separate when each can be finished without the other's result. The shapes
between them are settled first, in
[the details' interfaces](../specs/2026-12-23-match-day-watcher-design-details.md#interfaces-between-the-units):
the engine's `SavedPoint`, `take`, `breaks` and `compute`; the store's `read` and `write`;
the container's `/ready`, `/stop`, `/nightly` and the starter's `/lease`; the watcher's run
lines, its `seen.jsonl` and its settings. A unit that needs a different shape changes that
section first and tells the units that use it.

Each unit is finished when its own tests pass against fakes. The joined checks after the
units merge are listed under [Verification](#verification).

## The units, riskiest first

### Unit 1: the watcher's size and speed in a Cloudflare container

**What makes it risky**: feasibility and resources. Every believed link of the design's
chain (computing, rendering, writing to R2, the rebuild) and the container's size, and so
its cost, rest on figures not yet measured in a container. If the season with its past team
years does not fit 4 GiB, or one vCPU is much slower than the local machine, the instance
type, the cost and Choice 2's figures move.

**What it does**: builds a measurement image (linux/amd64, pushed with crane and wrangler's
registry credentials, no Docker daemon, as on Wed 2026-12-16) holding the backend and a
measurement entry that, with the existing pipeline code only: loads the recorded
Saturday's season and the past seasons' team years; computes the season whole and from a
start-of-day state taken in memory; renders every prepared file and the changed ones;
builds the changed rows; writes 2,200 and 3,674 objects of the measured sizes to a bucket
of the rehearsal's (`statbotics-matchday-site`, under a `measure/` prefix removed after)
through `site_store.R2Mirror`; and reports peak memory, each step's time and the start-to-
ready time. Runs on custom instances of 1 vCPU with 2, 3 and 4 GiB. Also stops one
instance mid-run to time a new start and rebuild.

**Owns**: `backend/watcher_measure/` (the entry and its image file),
`docs/superpowers/research/2026-12-23-match-day-watcher/measurements.md` (the figures, each
marked measured), the make target `watcher-measure` in `docs/superpowers/rig/deploy/matchday.mk`.

**Done when**: the figures file gives the instance size the build uses (the smallest whose
peak leaves a quarter free), and each believed link of the chain has its measured figure.
The design's figures are corrected where they differ, in the same pull request.

### Unit 2: the engine and the saved point

**What makes it risky**: correctness that must be exact, in code production runs. The
seam goes into `epa.calc.process_year` and the rating model, which the tick runs; a
result that differs in any digit from the whole-season computation is a wrong rating
published, and production's own path must stay byte-identical.

**What it does**: the interface `SavedPoint`, `take`, `breaks`, `compute`; named factories
for the model's default dictionaries; `process_year` takes an optional saved point and,
given none, runs exactly as built; `breaks` detects each change of the details' table.

**Owns**: `backend/src/watcher/engine.py`, the seam in `backend/src/data/epa/calc.py`,
`backend/src/models/epa/main.py`, `backend/src/models/template.py`; tests
`backend/tests/test_watcher_engine.py`.

**Done when**: on the repository's slice and the week-1 scenario, `compute` from a saved
point equals the whole-season computation at every score; every break returns its reason;
the snapshot fingerprint and every existing test are unchanged.

### Unit 3: the watcher's store on R2

**What makes it risky**: a change of the semantics every state read relies on. The
pipeline's state reads are by Google generation (`state_objects`); the watcher's must give
the same guarantees on R2 with ETag preconditions: no older copy ever used, a lost
conditional write re-read and re-applied, a failure recorded with its key. The row store's
records (`record.py`) are shared with the tick, which must keep Google's storage.

**What it does**: `store.read` and `store.write` over the private bucket through
`R2Mirror`; a store chosen per process for the row store's records and ledger (the tick:
Google's storage, as built; the watcher: R2), as a required setting with no default; the
one-time copy of past seasons' team years and the EPA seed tables into the private bucket,
run by the existing reprocess job, which holds both Google's identity and the R2 key.

**Owns**: `backend/src/watcher/store.py`, the store choice in
`backend/src/row_store/record.py` and `backend/src/google/state_objects.py`,
`backend/src/settings.py` (the new setting), the copy entry
`backend/src/watcher/seed_copy.py`; tests `backend/tests/test_watcher_store.py`.

**Done when**: the store's tests show every guarantee above against `site_store.FakeMirror`
with ETag preconditions; the tick's tests pass unchanged; `tests/test_r2_openers.py` lists
the new opener.

### Unit 4: the watcher

**What makes it risky**: the most code and the most integration: asking TBA by the details'
table, change detection, the side-by-side writers, the write right, the rebuild, the
nightly pass, failures and run lines. It is built against units 2 and 3's interfaces and
finished with `compute(..., point=None)`, the whole-season path.

**What it does**: `python -m src.watcher` (the poll loop; `--nightly` for the pass alone);
the HTTP answers `/ready`, `/stop`, `/nightly`; the write right client; the publish of rows
through `send.plan_publish`/`send.send_plan` and of files through the renderers,
`site_store.mirror_put`, `publish_index` and `sync_live_copies`, with the manifest object
held in memory and persisted through the store; the failure kinds `watcher-behind`,
`watcher-differs`, `watcher-lease-lost` with their titles; the sources `watcher` and
`watcher-nightly`; the settings check `python3 -m src.settings --check watcher`.

**Owns**: `backend/src/watcher/` except `engine.py`, `store.py` and `seed_copy.py`;
`backend/src/failures/sources.json` and the kinds' entries in `backend/src/failures/`;
tests `backend/tests/test_watcher_poll.py`, `test_watcher_publish.py`,
`test_watcher_restart.py`, `test_watcher_lease.py`, `test_watcher_upcoming.py`,
`test_watcher_nightly.py`, `test_watcher_isolation.py`, `test_watcher_volume.py`.

**Done when**: its tests pass on the slice with fakes; no module of the tick imports it.

### Unit 5: the rehearsal as the acceptance test

**What makes it risky**: it is the proof, and its two gaps are real: the recording holds no
posted team list or schedule, and the rehearsal as built reads no prepared file. A rule that
measures the wrong thing would pass a watcher that fails constraint 3.

**What it does**: `PIPELINE=watcher` (the watcher as a Cloud Run job of the rehearsal) and
`PIPELINE=watcher-cloudflare` (the rehearsal's container, through the starter); the
stand-in's posting scenario; the conductor's watch of live copies through the S3 interface
and of postings through the API; the report's rules 1 to 7 of the details for the watcher,
the tick's rules unchanged for `PIPELINE=google`; the deliberate restart; the contained
whole-day run comparing with the whole-season computation at 12 points and the day's end.

**Owns**: `backend/matchday/` (conductor, report, contained, stand-in, load),
`docs/superpowers/rig/deploy/matchday.mk` (except `watcher-measure`), the rehearsal's part
of `deploy.sh`; tests `backend/tests/test_matchday_*.py` it changes or adds.

**Done when**: `make test-matchday` passes, with a contained run of the slice under
`PIPELINE=watcher` judged by the new rules against a stub watcher that follows the
interface.

### Unit 6: the starter

**What makes it risky**: it decides when the watcher runs and who may write. A wrong
calendar leaves events unwatched; a wrong write right lets two watchers write. It runs on
the `durable_object` scheduling policy, in public beta.

**What it does**: the Worker and Durable Object: the watch-day calendar from the season's
event list, the 30 s alarm, starting and stopping the container, the write right
(`/lease`, `/lease/renew`) and its handover at a deploy, the asking of upcoming events on
other days with body digests, the nightly pass at 03:00 PT.

**Owns**: `watcher-starter/` (TypeScript, `wrangler.toml`, tests under
`watcher-starter/test/`), the make target `test-watcher-starter` in
`docs/superpowers/rig/deploy/Makefile`.

**Done when**: its vitest suite passes in Cloudflare's local runtime with the container and
TBA answered by fakes in the test configuration.

### Unit 7: deploying the rehearsal's watcher

**What makes it risky**: the least: the path was walked once on Wed 2026-12-16 with the
same token. What remains is to make it a repeatable step under the rehearsal's name checks.

**What it does**: builds and pushes the watcher's image (crane, wrangler's registry
credentials), deploys the starter and the container application under the rehearsal's
names with unit 1's instance size, sets their secrets from the values the rehearsal
already holds, and refuses any name that is not the rehearsal's.

**Owns**: the watcher's part of `docs/superpowers/rig/deploy/deploy.sh`, the image file
`backend/Dockerfile.watcher`, `docs/superpowers/rig/deploy/DEPLOY.md` §12 (the watcher's
lines); tests in `docs/superpowers/rig/deploy/test_matchday_rig.py`.

**Done when**: `make test-deploy` passes and a deploy of the rehearsal's watcher answers
`/ready` through the starter.

## Verification

Each guarantee of the design, the named test that shows it, and the command. `make test`
runs the backend suite (every `backend/tests/test_watcher_*.py` with it), the API Worker's,
the deploy tooling's, the pages' and, added by unit 6, the starter's; `make test-watcher` is
added to run the watcher's backend tests and the starter's suite alone, printing each
one's time. Tests reach nothing outside the container they run in, and no test's length is
set by a production interval: `WATCHER_POLL_S`, `WATCHER_LEASE_S`, `WATCHER_RENEW_S` and
the other intervals are settings the tests set to small values, and time is moved through
`clock._wall_s` and the clients' clocks.

**The fakes**:

| Outside system | Fake |
|---|---|
| TBA | the stand-in's `timeline.answer` (`backend/matchday/stand_in/`) mounted on `src.tba.main.session`, and `tests/fake_tba.py` |
| R2 | `site_store.FakeMirror` (`FAKE`, `PRIVATE_FAKE`), with ETag preconditions |
| The row store | `tests/fake_row_store.py` |
| Cloudflare's Workers, Durable Objects and containers | Cloudflare's local runtime through `@cloudflare/vitest-plugin`, the container answered by a fake in the test configuration |
| Sentry | the `sentry_sent` and `run_lines` fixtures |
| Google's storage | none: the watcher does not use it; `tests/conftest.py` refuses a real client |

**Guarantees and tests**:

| Guarantee | Test | Command |
|---|---|---|
| The watcher's rows and prepared files equal the whole-season computation after every poll | `test_watcher_equivalence.py::test_slice_every_poll_equals_whole_season` (joined: units 2 and 4) | `make test-watcher` |
| The same over the whole recorded Saturday, at 12 points and at the day's end | the contained whole-day run's line `equivalence: 13 points equal` | `make matchday-local DAY=2026-03-21 PIPELINE=watcher` |
| From the saved point the result is identical to the whole season | `test_watcher_engine.py::test_resume_equals_whole_season_qualification`, `_playoff`, `_busy_stretch` | `make test-watcher` |
| Each listed change forces a whole-season computation | `test_watcher_engine.py::test_breaks_on_week1_score`, `_correction_before_point`, `_reordered_match`, `_roster_change`, `_new_team_year`, `_event_dates`, `_release` | `make test-watcher` |
| Week 1 computed exactly | `test_watcher_engine.py::test_week1_scenario_every_score_whole_season` | `make test-watcher` |
| Production's rating path unchanged | the existing suite, and `test_watcher_engine.py::test_process_year_without_point_is_as_built` | `make test-backend` |
| Only TBA's playing and upcoming events are asked, team lists without a condition, alliances in the selection gap | `test_watcher_poll.py::test_asks_only_playing_and_upcoming`, `_team_lists_unconditional`, `_alliances_in_selection_gap`, `_other_team_lists_hourly` | `make test-watcher` |
| Only changed rows and changed prepared files are written | `test_watcher_publish.py::test_writes_only_changed_rows`, `_writes_only_changed_files` | `make test-watcher` |
| Rows and files side by side, neither waiting for the other | `test_watcher_publish.py::test_file_failure_does_not_hold_rows`, `_row_failure_does_not_hold_files` | `make test-watcher` |
| A failed write stays visible and is written by the next publish | `test_watcher_publish.py::test_failed_file_recorded_and_written_next_poll`, `_owed_rows_sent_next_poll`, `_watcher_behind_at_bounds` | `make test-watcher` |
| A posted team list or schedule is in rows and files after the next poll | `test_watcher_upcoming.py::test_posted_team_list`, `_posted_schedule` | `make test-watcher` |
| Nothing is written before the rebuild ends; a restart mid-publish ends equal | `test_watcher_restart.py::test_no_write_before_ready`, `_stop_mid_publish_then_restart_equals_whole_season` | `make test-watcher` |
| One writer at a time | `test_watcher_lease.py::test_no_write_without_right`, `_conditional_index_refuses_second_writer`; `watcher-starter/test/lease.test.ts` | `make test-watcher` |
| The nightly pass finds and repairs a difference, and writes nothing when there is none | `test_watcher_nightly.py::test_difference_recorded_and_repaired`, `_no_difference_writes_nothing` | `make test-watcher` |
| The starter's calendar, asking and nightly start | `watcher-starter/test/calendar.test.ts`, `asking.test.ts`, `nightly.test.ts`, `handover.test.ts` | `make test-watcher-starter` |
| Production unchanged; the rehearsal's guards hold for the watcher | `test_watcher_isolation.py::test_tick_imports_no_watcher`, `tests/test_rehearsal_guards.py`, `tests/test_r2_openers.py`, `tests/test_settings.py` | `make test-backend` |
| The store gives the state guarantees on R2 | `test_watcher_store.py::test_never_older_copy`, `_conflict_reapplied`, `_failure_recorded_with_key` | `make test-watcher` |
| Writes stay within the design's volume figures | `test_watcher_volume.py::test_slice_writes_within_figures`; the contained whole-day run's printed Class A and rows written against the design's Saturday figures (2.01 million, 9.5 million) | `make test-watcher`; `make matchday-local DAY=2026-03-21 PIPELINE=watcher` |
| The rehearsal's rules judge the watcher | `test_matchday_report.py` cases for rules 1 to 7 | `make test-matchday` |
| Scores, postings and files within 5 minutes; the API within constraint 1 while writing; the row store equal | the rehearsal's report, rules 1 to 7, as a plain process and then in a container | `make matchday DAY=2026-03-21 PIPELINE=watcher`, then `PIPELINE=watcher-cloudflare` |
| The container's size and the believed links | unit 1's figures file | `make watcher-measure` |

The goal is met when the run with `PIPELINE=watcher-cloudflare` passes rules 1 to 6. The
whole-day contained run and the two real runs are measurements, run by the build after the
units merge; they are not in `make test`, since they need the recording and production's
past seasons, which are not in the repository.

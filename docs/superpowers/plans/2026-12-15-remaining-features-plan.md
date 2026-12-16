# Remaining features: build plan

Builds [the design](../specs/2026-12-15-remaining-features-design.md) by its
[details](../specs/2026-12-15-remaining-features-design-details.md), whose requirement
numbers (R1.1 … R6.7) this plan uses. The shapes two units share are in
[the interfaces](2026-12-15-remaining-features-interfaces.md). The plan decides nothing the
design does not: it cuts the work into units, orders the deploys and names each
requirement's test.

All commands run from `docs/superpowers/rig/deploy/`: `make test-backend`,
`make test-frontend`, `make test-pages`, `make test-deploy`, and `make test` for all four.

## Deploys

The other effort on this repository, the no-fallbacks work, named files this build leaves
alone until its releases 2 and 3 have merged (the details, "Starting point and
coordination"). Deploy 1 holds what touches none of them. Each deploy takes a deploy turn
by message with that session.

| Deploy | Holds | Then |
|---|---|---|
| 1 | Units A, B, C | The build agent runs the current season's refresh, checks its record files, then fills the record files of 2002 to 2026: one season first, time reported, then the rest (R4.5 step 2) |
| 2 | Units D, E, F, G, H and the instruction files | Production checks of R4.12; harness runs of R2.3, R3.8, R4.11, R6.7 |
| Later, in its own change, 7 days after deploy 2 | `noteworthy_matches/{year}` leaves the pipeline, the declared list and storage (R4.3) | Recorded in the open items when deploy 2 ships |

Deploy 2 follows the no-fallbacks releases 2 and 3. If those are not merged when units D
to H are otherwise ready, unit D (new files only, no header link) may go out alone first.

## Units

A unit is one agent in its own worktree and branch, merged by the orchestrator into the
build branch. Units of one deploy run at the same time.

| Unit | Requirements | Files it owns | Needs |
|---|---|---|---|
| A. Team page and Teams rows | R1.1 to R1.5, R2.1, R2.2, R5.6 (leftover 5.7) | `frontend/src/pagesContent/team/{overview,main}.tsx`, `frontend/src/utils.tsx`, the Teams page's tables, `frontend/src/components/Table/rowsPerPage.ts`, new tests | nothing |
| B. Pipeline leftovers | R5.2 (5.2 and 5.4 at the writer), R5.4 (5.3), leftover 5.1, `lat` and `lng` on the current season's `events/{year}` | `backend/src/site/home.py`, the location tables and `backend/scripts/make_location_tables.py`, the events file's writer, the upcoming files' writer, the percentile code for the derived columns, their tests | nothing |
| C. Records writer | R4.0 to R4.2, R4.4, R4.4a, R4.6, R4.7, step 1 of R4.5, the Most improved rule | new modules under `backend/src/site/`, its lines in `backend/src/google/storage.py`, `backend/src/site/noteworthy.py`, `backend/src/db_duckdb/main.py`, `backend/src/google/year_path.py` with its vectors, its tests | the interfaces |
| D. Records pages | R4.9 to R4.11, the design's edge table, board addresses and parameters | new files: `frontend/src/pages/records*`, `frontend/src/pagesContent/records/`, `frontend/src/api/records.ts`, help panels, tests, the line in `frontend/public/_redirects` | the interfaces |
| E. Events order | R3.1 to R3.8, the F3.3 change, `team_to_events` declared with its reader | `frontend/src/pagesContent/events/`, `frontend/src/home/` (shared tests of distance and registration, the place kept for the visit), the declared list's `team_to_events` entry | Unit B's `lat`, `lng`; releases 2 and 3 |
| F. Noteworthy tab removed, Matches page | R4.3 (the file stays), R4.8, R4.8a, the Records link in the header, the renamed server exception, the declared list's record files | `frontend/src/pagesContent/matches/`, `frontend/src/api/serverExceptions.ts`, `frontend/tests/guards.test.mjs`, the header | Unit D; releases 2 and 3 |
| G. Display leftovers | R5.3 (5.2 on the page), R5.5 (5.5, 5.6), leftover 5.8 | what each leftover's cause names | releases 2 and 3 |
| H. Head starts | R6.1 to R6.7 | `frontend/src/api/core/{pageReads,intent}.ts`, `frontend/src/api/intentReads.ts`, a new idle-set module | Units D, E, F merged; releases 2 and 3 |

What cannot be used twice at once: ports of the contained browser suite (each unit that
runs `make test-pages` does so alone on the machine: the orchestrator runs it at each
merge, a unit runs only its own page tests); the allowed-fallbacks list and the guards'
pinned sizes (the orchestrator sets them at each merge; a unit reports its entries).

## Review

One adversarial review of each deploy's whole diff before it merges, with the fallback
rule's review lens and the standing lenses. Fixes are confirmed by the suites.

## Verification

Every requirement maps to a contained test, named here; a unit that finds a better home
for one says so in its report. Browser checks are tests of the contained browser suite
(`make test-pages`), never a look at production. Speed is measured by the page-load
harness (`docs/superpowers/research/2026-12-11-page-load-performance/harness/`) before
and after each deploy and reported; it is a measurement, not a test.

| Requirement | Test | Command |
|---|---|---|
| R1.1, R1.2, R1.3, R1.5 layout choice | `frontend/tests/teamPhoto.test.mjs` | `make test-frontend` |
| R1.4 no movement when the photo arrives, at 1024, 1280 and 390 px | `frontend/tests/pages/` team photo test | `make test-pages` |
| R1.6 | the list's entry and its existing test in `frontend/tests/pages/requests.test.mjs` | `make test-pages` |
| R2.1, R2.2 | `frontend/tests/firstView.test.mjs` extended | `make test-frontend` |
| R3.1, R3.2, R3.3 | `frontend/tests/eventsOrder.test.mjs` | `make test-frontend` |
| R3.4, R3.5 | `frontend/tests/home.test.mjs` (the place kept), a page test of the Events page's requests with no follows | `make test-frontend`, `make test-pages` |
| R3.6 | `backend/tests/` freshness vectors for `team_to_events`; `frontend/tests/freshness.test.mjs` | `make test-backend`, `make test-frontend` |
| R3.7 | page test of card heights at 768 px | `make test-pages` |
| R4.0 | `backend/tests/test_records.py::` offseason never enters a board | `make test-backend` |
| R4.1 | `backend/tests/test_records.py::` the file and the filtered answer agree on made-up data; no second definition remains (a guard on the removed SQL names) | `make test-backend` |
| R4.2, Most improved rule | `backend/tests/test_records.py`, `backend/tests/test_most_improved.py` | `make test-backend` |
| R4.3 | `backend/tests/test_rollover_rehearsal.py` still finds `noteworthy_matches/{year}` | `make test-backend` |
| R4.4 | `backend/tests/` filtered answer keeps the six keys and their fields and adds three | `make test-backend` |
| R4.5, R4.6 | `backend/tests/test_records_files.py`: writing a past season's record files changes no epoch and no other file; the rehearsal publishes the record files; `check_prepared` reads every season's record files (`test_check_prepared.py`) | `make test-backend`, `make test-deploy` |
| R4.7 | `backend/tests/test_records_files.py::` a recomputed past season rewrites its record files and `records/all/teams` | `make test-backend` |
| R4.8 | `frontend/tests/recordsRedirect.test.mjs` (each row of the redirect table, with and without filters); a page test that Back does not return | `make test-frontend`, `make test-pages` |
| R4.8a | `frontend/tests/matchesPage.test.mjs` (three states) | `make test-frontend` |
| R4.9 | `frontend/tests/help.test.mjs`, `helpWiring.test.mjs` extended | `make test-frontend` |
| R4.10 | page test: no board scrolls sideways at 390 px | `make test-pages` |
| R4.11 | `frontend/tests/fetchers.test.mjs` (one file per view); sizes reported | `make test-frontend` |
| R4.12 | production figures, reported after deploy 2 (the one check against live data, of the data not the code) | `make smoke` and a read of the files |
| R5.1 | each leftover's failing test first, named in the unit's report | the suite it is in |
| R5.2, R5.3 | `backend/tests/` on made-up dates: a previous-season event being played is in the upcoming files; the week line holds after the first event starts | `make test-backend` |
| R5.4 | the existing test that the tables equal a remake; a test that no 2027 event lacks coordinates | `make test-backend` |
| R5.5 | page tests at 800 px | `make test-pages` |
| R5.6 | `frontend/tests/` wording test for a team with no match | `make test-frontend` |
| R6.1 to R6.6 | `frontend/tests/idleSet.test.mjs`, `intentReads.test.mjs` extended | `make test-frontend` |
| R6.7 | the unit tests above; harness figures reported | `make test-frontend` |
| Static-files rule, fallback rule | `frontend/tests/guards.test.mjs`, `frontend/tests/fallbacks.test.mjs`, `backend/tests/test_allowed_fallbacks.py`, `backend/tests/test_declared_list.py` | `make test` |

Outside systems: The Blue Alliance's match records are stood in for by
`backend/tests/fake_tba.py`; unit C adds a disqualified match to its data if none is
there, from an answer recorded from the real service. Nothing else outside is touched.

## Open items

- **Delete `noteworthy_matches/{year}`** (R4.3), in one change: the pipeline stops
  writing it (`src/site/noteworthy.py` and its uploads), its entry leaves the declared
  list (`backend/tests/data/prepared_files.json`, page kind `older_builds` since deploy 2)
  and the check of `check_prepared.py`, and its objects are deleted from storage (every
  season, Google's storage and R2). Due 7 days after deploy 2 (the deploy that removed the
  Noteworthy tab) has been live, when no page of the previous build is still open.
- **The page fixtures have no team with five rank cards**, so no page test shows a team
  page's rank cards at their widest.

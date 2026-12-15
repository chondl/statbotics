# Fallback audit of the mirror's changes

A read-only audit of `cph-staging` at commit `70bca17` (Fri 12-11 19:55 PT), with read-only
checks of the live data address and the server's `/info` on Fri 12-11 between 22:00 and
22:45 PT. All times are Pacific. Line numbers are those of `70bca17`.

## Terms

- **Fallback**: code that, when something expected is absent, fails, is slow or is malformed,
  quietly does something else so the symptom disappears.
- **Masks a defect**: the fallback hides an underlying problem, now or whenever it occurs.
- **Designed degradation**: deliberate, documented behaviour for a condition expected in normal
  operation, whose failure stays visible where it matters (a status line, a check that fails,
  a test).
- **Change-over shim**: kept for old clients or old data during a transition.
- **The mirror's changes**: everything on `cph-staging` after the **fork point**, upstream's last
  commit `a2cea55` (Sat 2026-06-13). There is no upstream remote; the fork point is the newest
  commit by the upstream author. From it: 442 commits (353 without merges), 1,160 files
  changed, 457 of them outside `docs/`. Every one of the 442 commits is the mirror's.
- **Prepared file**: a file the pipeline writes to the bucket for pages to read.
- **The index**: `manifest.bin`, which maps a prepared file's path to its address.
- **Live copy**: `live/{path}.bin`, a fixed-address copy of a prepared file that changes.
- **Status line**: the page's "Could not load this page's data".
- **`/info` flags**: the error fields of the server's `/info` (`PARTIAL_SKIPPED`,
  `PUBLISH_SKIPPED`, `SEED_INCOMPLETE`, `HOME_FILES_ERROR`, `LIVE_COPIES_ERROR`, `INVARIANTS`).
- **The way back**: the old frontend Cloud Run service `statbotics-web-pp`, kept with its last
  image, which `make site-route-back` puts behind the site's address.
- **The ship check**: `ship_check.py` (`make ship-check`). **check-prepared**: `check_prepared.py`.

## Short answer

The mirror's changes hold **32 fallbacks that mask a defect**, **14 designed degradations** and
**15 change-over shims**. Three documents also still describe a server fallback that no longer
exists. The pattern is widespread: it is not confined to the page data layer, where the owner
met it twice, but runs through the publish step, the scheduled jobs, the TBA reader, the
environment settings and the checks themselves. Most masking fallbacks do log something, but to
a place nobody reads: a Cloud Run log line or an `/info` flag that no check looks at and that
lives only in one server process's memory.

Three masked defects are seen today:

- 3,869 of the 8,527 teams in `teams/all` have no `team/{n}`; their team pages show the status
  line, and no check catches it (row M32).
- The nightly blob collection has been killed every night from Wed 12-09 to Fri 12-11 (answer 503
  after about 700 s) and nothing reports it (row M13).
- `/info` `INVARIANTS` reads `null` although a trailing cycle finished at Fri 12-11 19:16 PT: the
  health checks' results live in one process's memory and were not on the instance that
  answered (pattern P2).

## Masks a defect

"Seen" is the state on Fri 12-11 at the checks above. "Fix" names the outcome, not a design.

| # | Where | When … is absent, it … | Hides | Visible by | Seen | Fixing the cause means |
|---|---|---|---|---|---|---|
| M1 | `backend/src/google/storage.py:373-375` | team list not passed: reads it through `_best_effort` and publishes `teams/all` as `[]` on a read failure | a failed teams read, by publishing an empty list | print only | not seen; cannot fire today (both callers pass the list) | the branch is gone or a failed read stops the publish |
| M2 | `backend/src/google/storage.py:385-387` | `events/all` read fails: skips the file, the old copy stays | a failed DuckDB read; stale search and event lists | print only | not checked | the publish fails when a file it owns cannot be rendered |
| M3 | `backend/src/google/storage.py:455-470` | the all-seasons read for team pages fails: renders no team page, and the cycle then writes its snapshot, so the next partial cycle sees those teams as unchanged (inferred from `_team_render_set`, lines 266-310) | team pages that stay stale until a full cycle | print only | not checked | a team page that should change is always published, or the cycle fails |
| M4 | `backend/src/google/storage.py:472-498` | Noteworthy or an Upcoming list read fails: skips it, the old copy stays | a failed read; stale lists | print only | not checked | as M2 |
| M5 | `backend/src/google/storage.py:42` | `GCS_BUCKET` unset: uses upstream's bucket name `site_v1` in production | a missing setting, by reading another site's store | none | not seen (`deploy.sh:258,299` set it) | a missing setting stops start-up, naming it |
| M6 | `backend/src/constants.py:14-16` | `BACKEND_URL` unset: uses upstream's `api.statbotics.io`; the comment above says ingestion then never runs | a missing setting | none | not seen (`deploy.sh:258` sets it) | as M5 |
| M7 | `backend/src/tba/main.py:16-20` | `TBA_AUTH_KEY` unset: uses the key written in the source | a missing secret | none | not checked | as M5 |
| M8 | `backend/src/google/site_store.py:277-280` | an `R2_*` variable unset: mirror mode `off` in production, every R2 write is skipped and pages stop moving | a missing setting; pages frozen | `/info` `R2_MIRROR` only (jobs check it, `site_store.py:292-304`) | not seen (`r2`) | production without R2 settings refuses to start |
| M9 | `backend/src/google/site_store.py:584-620` | a live-copy sync fails: logs `LIVE COPIES FAILED`, sets `LIVE_COPIES_ERROR`, never raises; the old live copies keep answering 200 for 60 s at a time | pages served data older than the index names, as if current | `/info` flag, log | not seen (`null`) | a failed sync is seen by a check, and an out-of-date live copy is not served |
| M10 | `frontend/src/api/core/store.ts:182-184` | a live copy answers other than 200: reads the file through the index (plan decision D22). For events this is expected (row D2); for the 11 season parts and the top-100 file, which must always have one, it hides their absence | missing live copies of files that must have one | check-prepared, if run | not seen | a season part or top-100 file without its live copy fails a check, and the page does not need a second address |
| M11 | `backend/src/data/router.py:183-213` | the trailing probe or the chain probe raises: logs, answers 200 with `trailing: null` or `chain: false` | a persistently failing trailing season or chained re-render | log only | not seen | a probe failure fails the tick or reaches a check |
| M12 | `backend/src/data/sweep.py:105-128` | the year's reprocess raises: caught, the answer is 200 with `status: error`, the cursor moves on a year | a failed past-season reprocess | answer body, log | not checked | a failed sweep fails its scheduled call and is seen |
| M13 | `backend/src/data/router.py:108-109` | the nightly blob collection runs on the event loop and is killed (see `docs/superpowers/plans/2026-12-11-page-load-performance/api-startup-check.md`) | stale blobs never deleted; the server stalls for about ten minutes each night | log only | **seen**: 503 on Wed 12-09, Thu 12-10, Fri 12-11 | the collection finishes, and a failed one is seen |
| M14 | `backend/src/tba/read_tba.py:230-271` | any exception in an offseason event's quality filter (a TBA error, an answer of an odd shape): the event is dropped from the cycle, no log | a live offseason event missing from the site | none (the dropped-event sweep re-probes events in their dates) | not checked | an unreadable TBA answer is logged and fails visibly, not read as "event not viable" |
| M15 | `backend/src/tba/read_tba.py:175-189` | the fresh viability probe raises: answers `[], 0` ("not viable") | as M14 | none | not checked | as M14 |
| M16 | `backend/src/tba/read_tba.py:519-525` | a ranking row cannot be parsed: dropped, no log | teams shown without a rank | none | not checked | an unreadable row is logged |
| M17 | `backend/src/tba/clean_data.py:28-40` | a district TBA knows and the code does not: the district becomes none, logged once per process | a new district's events and teams lose their district | log once | not checked | an unknown district fails a health check |
| M18 | `backend/src/db_duckdb/main.py:55-61` | the manifest's metadata cannot be read: the API keeps serving its old Parquet copy (or an empty folder on a new instance), no log | a stale or empty API and publish reads | none | not checked | a failed read is logged and fails the request |
| M19 | `backend/src/db_duckdb/main.py:124-133` | no Parquet file matches: answers no rows | a missing Parquet file, read as "no data" | none | not checked | a missing file for a season that has one is an error |
| M20 | `backend/src/site/home.py:195-211` | last season's top teams or champions cannot be read: the home page shows none | a failed read | print only | not seen (both present) | as M2 |
| M21 | `backend/src/site/home.py:544-555` | writing the home files fails: logged, `HOME_FILES_ERROR`, never raised | home page frozen | `/info` flag, log | not seen (`null`) | a failed home publish reaches a check |
| M22 | `backend/src/data/main.py:117-130` | reading prior seasons for the EPA seed fails part-way: keeps what was read; `SEED_INCOMPLETE` is set only when nothing was read (inferred) | EPA seeded from some seasons only | traceback in log | not checked | a failed seed read stops the cycle |
| M23 | `backend/src/data/main.py:278-284` | the stored team-event list cannot be read: the prune of teams with no events is skipped | `teams/all` listing teams with no events | print only | not checked | as M2 |
| M24 | `backend/src/google/snapshot.py:140-149` | any snapshot download error reads as "no snapshot"; the message still says "falling back to DB path" (there is no database) | a storage error, treated as absent: the current season skips cycles (`PARTIAL_SKIPPED`), the trailing season rebuilds in full | `/info` flag for the current season | not seen (`false`) | absent and unreadable are told apart, and unreadable fails |
| M25 | `frontend/src/api/core/resolve.ts:82`, `frontend/src/api/yearFromPath.ts:38-41`, `docs/superpowers/rig/deploy/check_prepared.py:101` | the index lacks `hist_epoch`: uses epoch 1, whose files are old renders; check-prepared uses the same default, so it agrees with the page | a malformed index, by serving old renders | none | not seen (index has `hist_epoch: 2`) | an index without its epoch is missing data |
| M26 | `frontend/src/api/core/store.ts:30-46,103-110` | a file's `unsettled` field or an event's dates are missing or malformed: the file counts as fresh, re-read every minute | a malformed file, by making pages slower | none | not checked | a file that must carry windows and does not fails a test |
| M27 | `frontend/src/pagesContent/event/[event_id]/tabs.tsx:45-54`, `frontend/src/pagesContent/events/groups.ts:34-42`, `frontend/src/components/quickLinks.ts:17-25` | an event's time zone is not a valid zone: uses the UTC date | malformed time zones in the data | none | not checked | an invalid time zone fails a health check |
| M28 | `frontend/src/api/header.tsx:20-27`, `frontend/src/api/teams.tsx:19-22`, `frontend/src/api/event.tsx:17-24` | `teams/all`, `events/all` or a season's file cannot be read: returns `[]`; search, Compare and the line charts draw empty, with no status line | a missing prepared file | none on those parts | not checked | the parts show the status line like every other read |
| M29 | `backend/src/data/avatars.py:340-356` | a past season's icon update raises at its reprocess: logged `ICONS FAIL`, icons stay as they were until the next reprocess | stale or missing past icons | log only | not checked | a failed icon update is seen |
| M30 | `docs/superpowers/rig/deploy/check_prepared.py:123-125` | an event with unreadable dates: left out of the live-copy check | missing live copies, and the malformed dates | none | not checked | an event with unreadable dates is a miss |
| M31 | `docs/superpowers/rig/deploy/ship_check.py:203-211` | the Worker invocation counts rise: printed for a person to judge, never a failure | a page that reaches a Worker | output only | not checked | the check fails on its own rule |
| M32 | `backend/src/google/storage.py:283-285,449-470` (cause) | the defect itself, once masked by the removed server fallback and by the reverted commit `70ae8f8` (branch `build/page-load-3`, not on `cph-staging`): the pipeline renders `team/{n}` only for teams with a current-season row, while `teams/all` lists every team | team pages of teams not in the current season | the page's status line; no check (the ship check opens only team 254; the rehearsal's three teams play every season) | **seen**: 3,869 of 8,527 listed teams lack `team/{n}`, e.g. 2, 3, 5 | every listed team has `team/{n}`, and a check covers every listed team |

Documents that still describe a server fallback which the tenet removed. A reader would expect a
global epoch bump to be harmless; after one, every past page would show the status line until its
season is reprocessed.

| Where | Says |
|---|---|
| `backend/src/constants.py:31-36` | years not yet re-exported into a new global epoch "fall back to the site API" |
| `backend/CLAUDE.md:254-258` | "Years missing from the new epoch fall back to the site API" |
| `backend/CLAUDE.md:467` | "The frontend reads from these buckets first, falling back to the site API." |

## Designed degradation

| # | Where | When … is absent, it … | Expected because | Visible by | Seen |
|---|---|---|---|---|---|
| D1 | `frontend/src/api/core/store.ts:233-237` | the data address cannot be read: serves the stored copy of any age | offline or a dropped connection | test `store.test.mjs` "a rejected early read serves the stored copy"; a fresh browser (the ship check) has no stored copy and shows the status line. The returning visitor sees no sign the copy is old | not checked |
| D2 | `frontend/src/api/core/store.ts:177-184`, `frontend/src/api/core/paths.ts:46-50` | an event of a live year answers 404 at its live address: reads it through the index (plan D18) | a settled event has no live copy | tests in `store.test.mjs`; check-prepared asks a settled event's live address for 404 | not checked |
| D3 | `frontend/src/api/icons.ts:7-21`, `frontend/src/components/teamIconLookup.ts:86-127` | a sheet index or sheet cannot be read: placeholder tiles, retried after 30 s (plan D17) | a team with no icon; a new season | check-prepared checks every index and sheet; `teamIcons.test.mjs` | not checked |
| D4 | `frontend/src/api/core/failedReads.ts:5-56` | a failed read: kept 30 s, then read again | a dropped connection | the status line shows meanwhile; `failedReads.test.mjs` | — |
| D5 | `backend/src/data/avatars.py:14-17,249-253` | a team has no avatar, or TBA's is refused: its latest earlier icon | teams without avatars | refusals logged `ICONS … refused` (no test of a refusal found) | — |
| D6 | `backend/src/tba/cache.py:330-346` | the TBA cache archive cannot be read: runs cold and never overwrites the stored archive | a cache is an optimization | log; `test_tba_cache.py::test_hydrate_failure_blocks_persist_but_never_raises` | — |
| D7 | `backend/src/tba/read_tba.py:590-609` | TBA's alliance answer is unreadable: keeps the stored list, asks again next cycle | TBA's partial lists during selection | log `ALLIANCES UNREADABLE`; `test_event_ingest.py::test_unreadable_alliances_keep_the_stored_list` | — |
| D8 | `backend/src/data/router.py:171-173` | the trailing snapshot is unreadable: a full trailing cycle | a model change refuses old snapshots (documented gotcha) | `/info` `TRAILING_STATUS` | — |
| D9 | `frontend/src/api/serverExceptions.ts:13-21` | the server fails on a filtered tab: `missing` | the two server exceptions | the status line | — |
| D10 | `frontend/src/api/home.ts:45-63` | Cloudflare's trace or the city table cannot be read: no visitor place | a feature for the home page only | the page simply omits the place | — |
| D11 | `frontend/src/utils/safeStorage.ts:5-24` | localStorage is blocked: the default | private browsing | none needed: only follows and settings | — |
| D12 | `docs/superpowers/rig/deploy/site_static.py:1-24` | an earlier build's script file is asked for: it is still served for 7 days | open tabs of earlier builds | the ship check fails when one answers other than 200; `test_site_static.py` | — |
| D13 | `backend/src/data/main.py:663-675` | the chained re-render's call times out: ignored | it runs on server-side; `chain_pending` stays in the index until done | the gate re-schedules while the flag is set | — |
| D14 | `docs/superpowers/rig/deploy/Makefile:207-210` | `make reprocess-curr-year`'s call fails (`|| true`) | a 524 at the edge while the rebuild continues (documented) | the HTTP code is printed | — |

## Change-over shims

| # | Where | Kept for | Over? |
|---|---|---|---|
| C1 | `frontend/src/components/matchNames.ts:3,24-32` | event files without `display_name` | Sampled 2004, 2007, 2014, 2019, 2022, 2025 event files all carry it: over in the sample; check every season, then remove |
| C2 | `frontend/src/pagesContent/event/[event_id]/playoffState.ts:111-150`, `tabs.tsx:117` | event files without `alliances` | as C1 (all sampled files carry it) |
| C3 | `frontend/src/pagesContent/event/[event_id]/alliances.tsx:46-53` | event files without `pre_elim` | as C1 (all sampled carry it) |
| C4 | `frontend/src/api/core/store.ts:18-19,151-165` | deleting the browser store's `v6_` entries | ongoing for returning visitors; costs one idle-time scan per visit |
| C5 | `backend/src/google/snapshot.py:87-127` | the JSON snapshot format before the pickle format | over: every cycle writes the new format, and a schema mismatch is refused anyway |
| C6 | `backend/src/google/publish.py:127-161`, `backend/src/google/storage.py:222-237` | unversioned copies of every current-season file in Google's storage | not over: the way back reads them; no end condition written |
| C7 | `backend/src/google/icons.py:66-84` | data-URI icon files `icons/{year}/{start}` for pages of earlier builds | not over while earlier builds or the way back run; the current frontend reads none |
| C8 | `backend/CLAUDE.md:34-36` | Google's storage layout and `manifest.json` schema 1 with its full map, for the frontend before the round | as C6 |
| C9 | `backend/src/data/router.py:374-404` and the handler below | the read-triggered ping, for the frontend before the round | as C6 |
| C10 | `backend/src/site/*.py` (13 routes) | the server's page routes, now read only by the way back and by the two server exceptions | as C6 |
| C11 | `docs/superpowers/rig/deploy/DEPLOY.md:350,539-546` | the way back itself | no end condition; untested by any check; `frontend/CLAUDE.md` notes its `Dockerfile` no longer builds with `output: "export"`, so it cannot be rebuilt |
| C12 | `CLAUDE.md:27-31`, `DEPLOY.md:353,384-387` | legacy domains: the old site address's 301, the old API and blob aliases, the blob proxy for old tabs | open-ended by design for API clients |
| C13 | `frontend/public/_redirects:1` | `/apikey` → `/docs/api` | can stay; no cost |
| C14 | `backend/src/db_duckdb/main.py:134-137` | seasons whose Parquet predates `ca_half` answer no rows for norcal and socal | not checked whether every season has been reprocessed since |
| C15 | `backend/src/google/storage.py:434-438`, `backend/tests/data/prepared_files.json` (`team_to_events`, `older_builds`) | `team_to_events` for older builds | as C7 |

C6 to C11 form one cluster: they exist so that the way back keeps working. Their end is the
decision to retire the way back.

## Recurring patterns

- **P1. A publish step catches its own failure and prints.** M1-M4, M20, M21, M23, M29, M9.
  The cycle then reports success. Rule: a publish step that cannot render a file it owns fails
  the cycle, or the failure reaches a check.
- **P2. The failure is recorded only in an `/info` flag.** M8, M9, M21, M22, M24, and the health
  checks. These flags are module globals of one process: a new instance or a restart clears
  them, and `invariants.last_results` keeps only the last season processed, so a trailing cycle
  overwrites the current season's failures. Nothing in the rig reads them; the Makefile reads
  only `R2_MIRROR`. Seen today: `INVARIANTS` is `null` after Fri 12-11 19:16 PT's cycle. Rule:
  a recorded failure is durable and something that runs regularly fails on it.
- **P3. A scheduled call answers 200, or fails only in the log.** M11-M13. Rule: a scheduled
  call that did not do its work answers an error.
- **P4. A page turns "missing" into an empty list or a default.** M25-M28. Rule: every read of a
  prepared file ends in data or the status line.
- **P5. A second address when the first misses.** M10, and the owner's two examples (the server
  fallback removed Thu 12-10 and Fri 12-11; commit `70ae8f8`). Rule: one address per file and
  season; a miss is a defect.
- **P6. An environment default names another production or turns a feature off.** M5-M8.
  Rule: production refuses to start without a setting it needs, naming it.
- **P7. A broad `except` around TBA answers drops data silently.** M14-M17. Rule: an unreadable
  answer is logged and counted, never read as "nothing there".
- **P8. A check skips what it cannot judge, or covers only easy samples.** M30, M31, M25's
  shared default, and the coverage gaps under "Guards". Rule: a check fails on what it cannot
  judge.
- **P9. Shims for old readers with no end condition.** C6-C11.
- **P10. Documents promise a fallback the code no longer has.** The three rows above, and the
  message at `snapshot.py:148`.

## Guards that exist and what they do not cover

- **The declared list of prepared files** (`backend/tests/data/prepared_files.json`) names each
  kind of file and how it resolves. It does not say "for every listed team" or "for every listed
  event", and nothing checks completeness per entity, which is how M32 passed.
- **The rehearsal test** (`backend/tests/test_rollover_rehearsal.py`) publishes fake seasons and
  proves each declared path is written and resolvable at three dates. Its three teams
  (lines 60-62) play every season, so a team outside the current season never occurs. It does
  not exercise failures of the publish step (P1).
- **The frontend fetcher tests** (`frontend/tests/fetchers.test.mjs`) read every declared path from
  a fake bucket that throws on another origin. A second address inside the bucket (M10) and a
  missing file turned into `[]` (M28) pass.
- **The import and `fetch(` guards** (`frontend/tests/guards.test.mjs`) are text rules that keep
  server reads to `serverExceptions.ts`. They do not see fallbacks inside the bucket, defaults
  such as `?? []`, or the backend.
- **The ship check** opens one page of each kind in a browser and fails on the status line, a
  not-found state, a request to the server, or wrong cache lifetimes. It is not part of the
  `ship` target (`Makefile:194-195`), although the root `CLAUDE.md` says it "runs after it": it
  runs only when someone types it. It opens one team (254) and fixed events; a page that draws
  from a second address passes; it reads no `/info` flag; its Worker counts never fail (M31).
- **check-prepared** checks the live copies, every season's top-100 file and every icon sheet. It
  is also manual. It does not check `team/{n}`, `team/{n}/{year}`, `teams/all`, `events/all`, a
  settled event's file, Noteworthy, Upcoming or the home files; it skips events with unreadable
  dates (M30) and shares the pages' epoch default (M25).
- **`/info`** shows the flags of P2, but no check reads it.

## What was not examined

- Branches not merged into `cph-staging` (`build/page-load-3` and others), except to place
  `70ae8f8`.
- The bodies of `docs/superpowers/specs`, `plans`, `research`, `deliverables` and `status`,
  beyond a word search of the root, `backend/` and `frontend/` `CLAUDE.md` files, `DEPLOY.md`,
  `DATA-REFRESH.md` and the decision table of the page-load plan.
- The EPA model, `src/data/playoffs.py`, `src/data/tba.py`, `src/data/epa/agg.py` and the
  charts and tables of the frontend beyond the hits of the word search.
- `deploy.sh` beyond its settings lines, `rig/serve.py`, `seed.py`, `update.py`, `smoke/`,
  `rig/verify/`, `models/`, `.github/workflows/`, and `backend/scripts/` beyond a glance.
- Cloud Run logs (M13 is taken from the startup-check note), and whether the way back still
  answers.
- The live data beyond the index, its team parts, `teams/all`, `events/all`, the two live
  seasons' event lists, six past event files and the home listing.

Innocent hits that were read and ruled out, with a line each, are in
[the details file](fallback-audit-details.md). Upstream fallbacks are listed there briefly.

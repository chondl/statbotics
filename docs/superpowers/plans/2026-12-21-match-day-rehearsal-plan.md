# The match-day rehearsal: plan

Written Mon 2026-12-21. It builds [the design](../specs/2026-12-21-match-day-rehearsal-design.md),
whose terms it uses; the design's section names are cited as "design, …". What the
rehearsal must prove is the owner's page
[proving a match day before the season](2026-12-17-server-on-cloudflare-match-day-rehearsal.md)
(on the branch `docs/soc-progress-6` until it merges).

## Before the build

- **The owed-rows findings.** The owner's page: "Before the rehearsal is built, one
  question is answered first, from measurement: whether owed rows can keep falling further
  behind on a busy day without ever catching up. Its findings are a page of their own." That
  page does not exist on `cph-staging` on Mon 2026-12-21. It is its own piece of work,
  outside these units, and the build starts after it.
- **Two steps need the owner's hands** (no decision, a dashboard and a keychain):
  1. In Cloudflare's dashboard (account "Popcorn Penguins"), R2 → Manage API tokens →
     Create API token: **Object Read & Write**, **specific buckets only**,
     `statbotics-rehearsal-site` and `statbotics-rehearsal-private` (unit I creates both
     buckets first and says when). Store the pair with `make secret-set SCOPE=statbotics
     NAME=REHEARSAL_R2_ACCESS_KEY_ID` and `NAME=REHEARSAL_R2_SECRET_ACCESS_KEY` in
     `~/agents/control`, and open a new agent shell.
  2. Nothing else. The Sentry project, the service accounts, the Google bucket, the
     rehearsal row store's token and the stand-in's key are made by agents with the
     credentials already held (`make sentry-setup` creates Sentry projects today).

## Rules for every unit

Every unit's brief carries the brief line:

> When something expected is missing or failing, find out why and fix it where it is
> written; never add a fallback, default, catch or second address to make the symptom go
> away; a degradation is the owner's decision, not yours.

- Tests first; tests are contained (no network, no real clock wait; the conftest refuses
  Google, Cloudflare and TBA) and fast; no test's length is set by a production timer.
- A unit edits only the files it owns. The allowed-fallbacks list
  (`backend/tests/data/allowed_fallbacks.json`): each unit edits only the entries of its own
  files and reports its counts; the coordinator sets `PINNED` and `"round"` at each merge.
- Commands: one plain command at a time, absolute paths or `-C`; no `cd … && …`; no `rm`
  on a path built from variables; files changed with the Edit and Write tools only; no
  `eval` or `sh -c` with built strings. Secrets stay in the environment, never printed or
  written.
- The repository is public: neutral wording, no account names or machine details.

## Step 0 (the coordinator, before the units)

On the branch `soc/rehearsal-join`, from `cph-staging`, one commit that fixes the
interfaces so the units build in parallel:

- `backend/src/clock.py` with the design's functions and their docstrings, bodies raising
  `NotImplementedError`, except `parse_plan`, `rehearsal_time` and `wall_time`, which are
  pure and written in full with their tests (`backend/tests/test_clock.py`, the plan part):
  `parse_plan(text: str) -> Plan`, `rehearsal_time(plan: Plan, wall: datetime) -> datetime`,
  `wall_time(plan: Plan, rehearsal: datetime) -> datetime` (its inverse on running segments).
- `backend/rehearsal/__init__.py` and `backend/rehearsal/observations.py` in full: one frozen
  dataclass per observation file of the design (`RunConfig`, `Tick`, `Request`, `Score`,
  `Commit`), `append(path, record)` and `read(path, kind) -> List[kind]`, JSON field names
  as in the design's table, with a round-trip test (`backend/tests/test_rehearsal_observations.py`).
- `backend/rehearsal/stand_in/timeline.py` with signatures only:
  `answer(rec: Recording, path: str, at: datetime, dist: Disturbances) -> Answer`
  (`Answer`: `status`, `body: bytes`, `etag`, `wait_ms`, `no_answer: bool`),
  `appearances(rec, day: str, dist) -> List[Appearance]` (`match`, `event`, `at`,
  `correction: bool`, `red_score`, `blue_score`), `day_window(rec, day) -> (datetime, datetime)`.
  `backend/rehearsal/recording.py` with `Recording.open(location: str)`, `.answer(path) ->
  Optional[Tuple[int, bytes]]`, `.manifest`. `backend/rehearsal/plan.py` with
  `make_plan(rec, day, start_wall) -> Tuple[Plan, Disturbances]`.
- The Python fallback guard's scope gains `backend/rehearsal/**/*.py`
  (`backend/tests/test_allowed_fallbacks.py`).
- `docs/superpowers/rig/deploy/rehearsal.env` with every name of the design (values the
  units fill), and the `make test-rehearsal` target: the backend tests
  `tests/test_rehearsal_*.py tests/test_clock*.py tests/test_settings.py`, the API Worker's
  `vitest run test/rehearsal`, and the rig's `test_rehearsal_*.py`, each timed like the
  other suites.

Units branch from `soc/rehearsal-join`. A change to a step 0 interface is made by the
coordinator and announced to every unit.

## The units

Seven units. Units C, W, S, L, R and I need nothing of each other beyond step 0 and run at
once; unit H needs C, S and I merged into the join branch.

### Unit C: the calendar clock and the pipeline's settings

**Owns**: `backend/src/clock.py` (bodies), `backend/src/settings.py`,
`backend/src/constants.py`, `backend/src/tba/main.py` (the address only),
`backend/src/row_store/send.py` (`STORE` only), `backend/src/row_store/fill.py` (`--store`
only), and the calendar readings in `backend/src/data/tba.py`, `data/wins.py`,
`data/trailing.py`, `data/invariants_event.py`, `data/router.py`, `data/locations.py`,
`data/main.py`, `tba/read_tba.py`, `site/home.py`, `google/storage.py`,
`google/trailing_publish.py`, `google/site_store.py`, `db_duckdb/main.py`; new
`backend/tests/test_clock_guard.py`; additions to `tests/test_clock.py`,
`tests/test_settings.py`, `tests/test_tba_fetch.py`, `tests/test_row_store_publish.py`,
`tests/test_live_copies.py`; `backend/CLAUDE.md` (a paragraph on the calendar clock and the
three settings).

1. Write `test_clock_guard.py`: walks `backend/src` by syntax tree and lists every call of
   `datetime.now`, `datetime.utcnow`, `datetime.today`, `date.today`, `time.time`; each must
   be inside `src/clock.py` or on the test's list of durations (file, function, why it is a
   duration). Run it: it fails, listing about thirty sites. Add the test that nothing in
   `backend/src` imports `rehearsal`.
2. Classify each site by the design's rule ("Which readings follow it"), one site at a
   time: a calendar reading moves to `clock`, a duration goes on the list with its reason.
   `site_store._now_ms` splits into the live set's calendar reading and the 15-minute
   bound's wall reading, with a test in `test_live_copies.py` that a plan moving the
   calendar moves the set and not the bound. Where a test patched a module's own clock
   (`home._now`, `site_store._now_ms`, `trailing._now`), it now sets the clock's test hook.
3. `clock.now()` with `CLOCK_PLAN` unset returns the wall clock (test with the hook);
   with a plan, `rehearsal_time(plan, wall)`. `naive()` equals `datetime.now()` in UTC.
4. Settings, test first in `test_settings.py`: tunables `CLOCK_PLAN` (default empty: the wall
   clock; malformed: `BadSetting`, and `--check server` refuses it), `TBA_URL` (default TBA's
   address), `ROW_STORE_NAME` (default `main`, lowercase letters only);
   `current_season(code_value)` for `CURRENT_SEASON` (unset: the code value; four digits from
   2002 to the code value, else `BadSetting`). Then `constants.CURR_YEAR`, `read_prefix`,
   `send.STORE`, the tick's payment (`router.py`) and `fill.py`'s default read them.
5. `make test-backend` passes whole, unchanged in every other test: production's behaviour.

### Unit W: the rehearsal address in the API Worker

**Owns**: `api-worker/src/stores.ts` (new), `types.ts`, `request_class.ts`, `routes.ts`,
`cache.ts`, `publish.ts`, `index.ts`, `lines/` (the address and the `client-limits` line's
`address`), `wrangler.toml`, `api-worker/test/rehearsal/` (new);
`docs/superpowers/rig/deploy/ship.env` (`REHEARSAL_ADDRESS`), the Makefile's
`deploy-api-worker` (`--var REHEARSAL_ADDRESS`) and new target `rehearsal-token`
(`row_store_token.py` taking the secret's name and the Worker secret's name),
`sentry_report.py` and the readers behind `api-latency`, `limits-table`, `cutover-report`,
`copy-differences` (leave out address `rehearsal`), their rig tests.

1. Tests first in `test/rehearsal/stores.test.ts`: for every route of the route table and
   each address (`primary`, `legacy`, `test`, a copy, a forwarded request), the object named
   in `ROW_STORE.idFromName` is `main`; at the rehearsal host, only `rehearsal`; a copy
   carrying `x-statbotics-address` set to the rehearsal host is not `rehearsal`.
2. `test/rehearsal/publish.test.ts`: at `test`, store `rehearsal` is 404 and the rehearsal
   token 401; at `rehearsal`, stores `main` and `replay` are 404 and production's token 401;
   at `rehearsal` with its token, a publish opens, sends and commits in the object
   `rehearsal` only.
3. `test/rehearsal/cache.test.ts`: the same path at the same publish number in two stores
   gives two keys; a commit in `rehearsal` leaves `main`'s held number as it was; the
   in-force read and the reads in flight are per store.
4. Then `stores.ts` (`storeFor`, `publishAt`), the address, the key and the per-store holds.
   `REHEARSAL_ADDRESS` is read with no default (the TypeScript fallback guard holds it);
   `make ship` refuses an empty value and a value equal to `TEST_ADDRESS`.
5. Rig tests: the readers leave out address `rehearsal`; `rehearsal-token` creates the
   secret `rehearsal-row-store-token`, grants it to the account `statbotics-rehearsal` only,
   and sets the Worker secret `REHEARSAL_ROW_STORE_TOKEN`.
6. `make test-api-worker` and `make test-deploy` pass whole.

### Unit S: the recording and the stand-in

**Owns**: `backend/rehearsal/record.py`, `backend/rehearsal/recording.py`,
`backend/rehearsal/plan.py`, `backend/rehearsal/stand_in/` (`timeline.py`, `ranks.py`,
`disturb.py`, `app.py`, `__main__.py`), `backend/tests/data/rehearsal/2026-03-21/` with its
README, `backend/tests/test_rehearsal_record.py`, `test_rehearsal_stand_in.py`,
`test_rehearsal_ranks.py`, `test_rehearsal_disturbances.py`, `test_rehearsal_plan.py`.

1. The recorder, test first against a fake TBA transport: every path family of the design,
   each answer's status and bytes kept, a 404 kept as a 404, `answer_ms` kept, pages of
   `teams/{page}` until an empty one, the manifest's SHA-256 of each body. `--trim` keeps
   whole answers of the chosen events and an `events/2026` holding only them.
2. Record the season from TBA (`TBA_AUTH_KEY` in the environment) into the rehearsal bucket
   once unit I has made it, else into a local folder that unit I uploads; then trim the
   slice: two events in play on 2026-03-21 that end the day with alliances and playoffs, one
   event that ended before it, and the district and team lists they need. Note the fetch
   date in the slice's README.
3. `timeline.answer`, test first, one design row at a time: after the day every path is as
   recorded byte for byte; a qualification match unscored in TBA's shape until its
   appearance; events before and after the day; rankings `null`, rebuilt, then recorded;
   alliances at the alliance time; playoff listing; `predicted_time`.
4. `ranks.py`: ranks rebuilt from all of an event's qualification matches equal TBA's
   recorded final rankings for every event of the slice. If an event differs, find which
   sort order or tie rule TBA applies and implement it; an event that still differs after
   that is named in the believed list with how far it differs.
5. `disturb.py`: the clump hour, the slow hour (waits, unanswered share), corrections, the
   61-second edge age; the same seed gives the same answers.
6. `app.py`: the key (401), ETag and 304, `teams/simple`'s fixed ETag, `Cache-Control`, the
   422 for a path not recorded and `GET /_stand-in/unrecorded`, the waits; `GET
   /_stand-in/health`. Settings `STAND_IN_RECORDING`, `STAND_IN_KEY`, `CLOCK_PLAN`,
   `STAND_IN_DISTURBANCES`. The seen and believed lists in its docstring, as the design's
   table.
7. `plan.py`: the day window, the four densest hours at rate 1, rate 3 elsewhere,
   `start_wall` as given, the clump and slow hours as the second and third real-pace hours.

### Unit H: the contained rehearsal (after units C, S and I)

**Owns**: `backend/rehearsal/contained.py`, `backend/tests/test_rehearsal_contained.py`,
the Makefile targets `rehearsal-local` and `rehearsal-fetch` (read-only copy of the
recording and the past seasons' tables into a local folder).

1. The harness: the stand-in's application on `src.tba.main.session` through a `requests`
   transport; the conductor's ticks and the pipeline's background calls to `BACKEND_URL`
   through the FastAPI application in process; the fake bucket, the fake R2 buckets and
   `FakeRowStore` named `rehearsal`; the test wall clock advanced five minutes a tick and by
   each stand-in wait. First test: a single tick at the held morning with no snapshot starts
   the full cycle and the cycle's publish reaches the fake row store. This is where the
   in-process self-call is proven; if the nested call cannot run in process, the transport
   for `BACKEND_URL` runs the route on its own thread, as the server's threadpool does.
2. The module fixture runs the slice: starting data through `rehearsal.setup.copy` (unit
   I's function) from a fake production bucket holding one past season, the morning,
   a rate-1 stretch, a clump, a slow stretch with one unanswered read, a correction, the end,
   then the fill's check. Then the tests listed under "Verification", each reading the one
   run.
3. Hold the slice's run under 30 s on one desktop processor; the suite's timing line lists
   it among the slowest. If it is slower, cut the slice's events, not its stages.
4. `make rehearsal-local DAY=2026-03-21` on the whole recording: prints the design's per
   publish figures and the rank comparison for every event of the day, and the day's
   scored-match count beside the pipeline tables' 1,572.

### Unit L: the conductor and the client load

**Owns**: `backend/rehearsal/conductor.py`, `backend/rehearsal/load/` (`recorded.py`,
`written.py`, `bursts.py`, `watch.py`), `backend/rehearsal/traffic.py`,
`backend/tests/test_rehearsal_conductor.py`, `test_rehearsal_load.py`,
`test_rehearsal_traffic.py`, the Makefile target `rehearsal-traffic`.

1. `traffic.py export`, test first on fake log entries: the public API's requests only (the
   pipeline's paths and the server's own calls left out), time, path and query, user agent,
   the client id as a keyed hash of address and user agent (key: the secret
   `rehearsal-client-key`), no address kept. Then run it once against the server's request
   log (read-only) into the rehearsal bucket, before the cutover, choosing the busiest
   recorded day.
2. The conductor's clock and transport are injected (a test moves the wall clock and records
   requests). Ticks: every five wall minutes on the minute, the scheduler's user agent; one
   tick a minute while the starting data is made, until one answers `skipped` with no cycle
   running.
3. Each load kind, test first: recorded traffic in order at five times its rate with each
   client's user agent, seasons after 2026 left out and counted; written requests from
   appearances (`timeline.appearances`, against a stub until unit S merges), every template a
   route of `backend/tests/data/api_routes.json`; bursts of 33 pages of 1,000 matches every
   ten wall minutes in real-pace hours; score watches every 15 s until the score shows, at
   most 30 minutes; at most 64 requests in flight.
4. Commits: `GET /_row-store/rehearsal/meta` every 5 s with the rehearsal token, one line per
   new `in_force`.
5. Stopping: three ticks answered 5xx in a row, or a path on the stand-in's unrecorded list,
   ends the run with the reason written to `run.json` and a non-zero exit.

### Unit R: the report

**Owns**: `backend/rehearsal/report.py`, `backend/rehearsal/run_lines.py` (the rehearsal
project's finish lines from Sentry, read as `sentry_report.py` reads the server's),
`backend/tests/test_rehearsal_report.py`, the Makefile target `rehearsal-report`.

1. Tests first with built observations: each pass rule passing and failing at its bound
   (a busy tick; a cycle finishing after the next tick; a 99th percentile over 2 s and over 5
   s; a score at 361 s; one table `equal=no`); too little evidence failing with its reason
   (199 requests in send windows, a tick with no finish line, a watch ended at 30 minutes,
   no comparison output); the reported figure with a budget and without one; verdicts per
   kind of hour; the printed lines and the exit status as the design shows them; Pacific
   times with weekday and date.
2. Then the judging as a pure function of the three inputs, and the command.

### Unit I: the rehearsal's resources and the command

**Owns**: `docs/superpowers/rig/deploy/rehearsal.env` (values), `deploy.sh` steps
`rehearsal-buckets`, `rehearsal-accounts`, `rehearsal-secrets`, `rehearsal-services`,
`rehearsal-jobs`; the Makefile targets `rehearsal`, `rehearsal-isolation`,
`rehearsal-calibrate`; `rehearsal_isolation.py`, `sentry_setup.py` (the project
`statbotics-rehearsal`); `backend/rehearsal/setup.py`; `backend/tests/test_rehearsal_setup.py`;
`docs/superpowers/rig/deploy/test_rehearsal_rig.py`; DEPLOY.md, a new section "The match-day
rehearsal".

1. Rig tests first, against the rig's fakes: `rehearsal.env` names no production bucket,
   address, account or secret; the services use the live revision's image digest and
   production's flags; the isolation check stops the command when any of its three asks is
   accepted and passes when all are refused; the command runs its steps in the design's
   order and stops at the first failure; every target exists in `make help`.
2. `setup.copy`, test first on a fake production bucket: past seasons' objects only, a
   manifest with their entries and `trailing_year` null, nothing of 2026 or 2027, snapshots,
   the TBA cache, prepared files or the row store's records; a second copy copies nothing.
3. Create the resources (none of production's is touched): the Google bucket
   `statbotics-rehearsal`; the R2 buckets `statbotics-rehearsal-site` and
   `statbotics-rehearsal-private` (then tell the owner, for the R2 key); the accounts
   `statbotics-rehearsal` (the rehearsal bucket, the `rehearsal-*` secrets) and
   `statbotics-rehearsal-setup` (read on production's bucket, write on the rehearsal
   bucket); the secrets `rehearsal-tba-key`, `rehearsal-client-key`, the R2 pair from the
   owner's environment; the Sentry project.
4. `make rehearsal-isolation` against the real services once the R2 key exists: all three
   refused.

## Order of work, riskiest first

| Unit | What makes it risky |
|---|---|
| S, the recording and the stand-in | Feasibility. Whether rankings rebuilt from scored matches match TBA's final ranks (a tie rule TBA applies but does not publish would leave a believed difference); whether the pipeline's full cycle asks paths outside the families recorded; whether the whole season's recording loads within the stand-in's memory; the alliance and playoff rules are believed, not seen |
| H, the contained rehearsal | Feasibility and its answer. Whether the pipeline's self-calls run in one process, and whether the slice runs in seconds; and `make rehearsal-local` gives the first real figure of rows a publish on the day, which may show before any cloud run that a publish cannot fit |
| C, the calendar clock | Production. It touches about thirty readings in fourteen production files; a duration put on the calendar clock, or the reverse, changes production's timing (the live copies' 15-minute bound shares a function with the live set today), and only the guard and the whole suite catch it |
| W, the rehearsal address | Production and isolation. Today's cache key has no store or host, so a mistake serves rehearsal answers to real clients; the change empties the cache once at its ship |
| I, the resources and the command | Resources. It waits on the owner's R2 key; it creates accounts, permissions and services in the project; the copy of past seasons must leave out exactly what the pipeline would otherwise read wrongly |
| L, the conductor and the load | Evidence that can be lost. The server's request log keeps 30 days and stops seeing public traffic at the cutover, so the export must be made in time; the load must stay within one job's limits while bursting |
| R, the report | Low: a pure function of fixed inputs |

## Ships

Each merge into `cph-staging` is shipped at once with `make ship` by whoever merges it.

| Ship | What merges | What it changes for production |
|---|---|---|
| 1 | Unit C (with step 0's `src/clock.py`) | Nothing visible: every new setting is unset, so the clock is the wall clock, the season the code's, TBA's address and the row store's name as before. Checked after the ship: the ship's own checks, a tick and a cycle's finish lines with the figures of the day before, `make failure-check` |
| 2 | Unit W | Nothing visible: the production addresses read `main` as before; the cache's keys change once, as at every publish; a new host answers from an empty rehearsal row store. Checked: `api-worker-check`, `make compare-live`, a request at the rehearsal address answers 404 and a publish there with production's token 401 |
| 3 | The join branch: units S, H, L, R, I and step 0's rehearsal package | Nothing visible: `backend/rehearsal` is in the image and never run by the server; the rig gains targets |

The rehearsal's runs need all three live: the rehearsal pipeline runs production's live
image, which must hold the five changes and the rehearsal package. The runs themselves are
not ships: they change nothing production serves.

## The first runs

1. `make rehearsal-local DAY=2026-03-21`. Its upserts per scored match are held against the
   replay's 1,174 (within 10%), its stand-in calls per tick against the formula, before any
   run on the real service. A difference is explained and fixed where it is written before
   going on.
2. `make rehearsal DAY=2026-03-21`, with the pipeline still at Google: the run that gates
   phase 4 and the cutover.
3. After phase 4, `make rehearsal DAY=2026-03-21 PIPELINE=cloudflare`; before Google is
   removed, the same, and a week 1 day once the week 1 remedy exists.

## Verification

Each guarantee of the design, the contained test that holds it, and the command. `make
test-rehearsal` (step 0) runs every test below; `make test` runs them with the rest of the
suites. Both run from `docs/superpowers/rig/deploy`.

### The pipeline's changes

| Guarantee | Test | Command |
|---|---|---|
| Unset `CLOCK_PLAN`: the calendar clock is the wall clock | `backend/tests/test_clock.py::test_unset_plan_reads_the_wall_clock` | `make test-rehearsal` |
| The plan's mapping: held before `start_wall`, each segment at its rate, held after the last | `test_clock.py::test_plan_maps_wall_to_rehearsal`, `::test_wall_time_inverts_rehearsal_time` | `make test-rehearsal` |
| A malformed plan is refused at start | `test_settings.py::test_bad_clock_plan_refused_by_check_server` | `make test-rehearsal` |
| Every calendar reading goes through the clock; every other wall reading is a named duration | `test_clock_guard.py::test_every_wall_clock_read_is_named` | `make test-rehearsal` |
| The live set follows the calendar, the 15-minute bound the wall | `test_live_copies.py::test_live_set_follows_the_calendar_and_bound_the_wall` | `make test-backend` |
| `CURRENT_SEASON` unset is the code's season; bad values refused | `test_settings.py::test_current_season_unset_is_the_code_value`, `::test_current_season_refuses_bad_values` | `make test-rehearsal` |
| `TBA_URL` names the address every TBA read uses | `test_tba_fetch.py::test_tba_url_names_every_read` | `make test-backend` |
| `ROW_STORE_NAME` names the address path, the records and the ledger | `test_row_store_publish.py::test_store_name_names_records_and_path` | `make test-backend` |
| No rehearsal code in the pipeline | `test_clock_guard.py::test_src_never_imports_rehearsal` | `make test-rehearsal` |
| Production's behaviour is otherwise unchanged | The whole backend suite | `make test-backend` |

### Isolation

| Guarantee | Test | Command |
|---|---|---|
| Production's addresses and copies read only `main` | `api-worker/test/rehearsal/stores.test.ts` "every route at primary, legacy, test and a copy asks main" | `make test-rehearsal` |
| The rehearsal address reads only `rehearsal`; a copy naming it is not counted there | `stores.test.ts` "every route at rehearsal asks only rehearsal", "a copy naming the rehearsal host is not rehearsal" | `make test-rehearsal` |
| The publish protocol: each address its stores, each token its address | `api-worker/test/rehearsal/publish.test.ts` (four refusals, one accepted publish) | `make test-rehearsal` |
| No cache key or held publish number is shared between stores | `api-worker/test/rehearsal/cache.test.ts` | `make test-rehearsal` |
| `REHEARSAL_ADDRESS` has no default; the ship refuses it empty or equal to the test address | `frontend/tests/fallbacks.test.mjs` (the Worker's source); `docs/superpowers/rig/deploy/test_rehearsal_rig.py::test_ship_refuses_bad_rehearsal_address` | `make test-frontend`, `make test-rehearsal` |
| Production's latency and limits reports leave out the rehearsal | `test_sentry_report.py::test_rehearsal_address_left_out` | `make test-deploy` |
| The rehearsal's settings name nothing of production | `test_rehearsal_rig.py::test_rehearsal_env_names_nothing_of_production` | `make test-rehearsal` |
| The isolation check stops the command on any accepted ask | `test_rehearsal_rig.py::test_isolation_check_stops_on_any_accepted_ask` | `make test-rehearsal` |
| The rehearsal's credentials are refused every production write | Not a test (real services): `make rehearsal-isolation`, the first step of every run | `make rehearsal-isolation` |

### The stand-in

| Guarantee | Test | Command |
|---|---|---|
| After the day every path is as recorded, byte for byte | `test_rehearsal_stand_in.py::test_after_the_day_every_path_is_as_recorded` | `make test-rehearsal` |
| A score appears at its `post_result_time`, unscored in TBA's shape before | `::test_score_appears_at_its_post_result_time` | `make test-rehearsal` |
| Events before the day as recorded, after it empty | `::test_events_outside_the_day` | `make test-rehearsal` |
| Rankings: `null`, rebuilt, then recorded | `test_rehearsal_ranks.py::test_rankings_through_the_day` | `make test-rehearsal` |
| Rebuilt final ranks equal TBA's recorded ranks | `test_rehearsal_ranks.py::test_rebuilt_ranks_equal_tba_final_ranks` | `make test-rehearsal` |
| Alliances at the alliance time, whole | `test_rehearsal_stand_in.py::test_alliances_appear_at_alliance_time` | `make test-rehearsal` |
| A playoff match listed one match ahead | `::test_playoff_match_listed_one_match_ahead` | `make test-rehearsal` |
| The key: 401 without it | `::test_wrong_key_is_401` | `make test-rehearsal` |
| ETag follows the body, 304 on a match; `teams/simple` keeps its first ETag | `::test_etag_follows_body_and_304`, `::test_teams_simple_etag_stays` | `make test-rehearsal` |
| An answer is at most 61 s old | `::test_answer_is_at_most_61_s_old` | `make test-rehearsal` |
| A path not recorded is 422 and listed | `::test_unrecorded_path_is_422_and_listed` | `make test-rehearsal` |
| The clump hour releases held scores together | `test_rehearsal_disturbances.py::test_clump_releases_held_scores_together` | `make test-rehearsal` |
| The slow hour's waits and unanswered share | `::test_slow_hour_waits_and_drops_by_seed` | `make test-rehearsal` |
| A correction appears wrong, then right | `::test_correction_appears_wrong_then_right` | `make test-rehearsal` |
| The same seed gives the same run | `::test_same_seed_same_answers` | `make test-rehearsal` |
| The recorder keeps status and bytes, a 404 as a 404 | `test_rehearsal_record.py::test_recorder_keeps_status_and_bytes` | `make test-rehearsal` |
| The plan: the four densest hours at rate 1, disturbances inside them | `test_rehearsal_plan.py::test_densest_four_hours_at_real_pace` | `make test-rehearsal` |
| The stand-in agrees with TBA today | Not a test (TBA): `make rehearsal-calibrate` | `make rehearsal-calibrate` |

### The contained rehearsal and the volume figures

| Guarantee | Test | Command |
|---|---|---|
| Every appearance reaches the row store within one publish period (contained rule 3) | `test_rehearsal_contained.py::test_every_score_reaches_the_row_store_within_one_period` | `make test-rehearsal` |
| The row store equals the tables at the end (rule 4) | `::test_row_store_equals_tables_at_the_end` | `make test-rehearsal` |
| A tick with no appearance since the last sends no row | `::test_tick_without_appearance_sends_nothing` | `make test-rehearsal` |
| Stand-in calls a tick: one event list read, three per event in play, and the changed events' reads | `::test_stand_in_calls_per_tick` | `make test-rehearsal` |
| Every path the pipeline asked is recorded | `::test_every_path_asked_is_recorded` | `make test-rehearsal` |
| Upserts per scored match on the slice | `::test_upserts_per_scored_match` | `make test-rehearsal` |
| An unanswered read leaves the decision and the next tick catches up | `::test_unanswered_read_is_caught_up` | `make test-rehearsal` |
| The starting data's copy leaves out nothing the morning cycle reads | `::test_starting_data_reads_nothing_left_out` | `make test-rehearsal` |
| The copy takes past seasons only | `test_rehearsal_setup.py::test_copy_takes_past_seasons_only` | `make test-rehearsal` |
| The day's figures before any real run | Not a test (the whole recording): `make rehearsal-local DAY=2026-03-21` | `make rehearsal-local` |

### The conductor and the load

| Guarantee | Test | Command |
|---|---|---|
| A tick every five wall minutes with the scheduler's user agent | `test_rehearsal_conductor.py::test_ticks_every_five_minutes_as_the_scheduler` | `make test-rehearsal` |
| Recorded traffic at five times its rate, each client its own, later seasons left out | `test_rehearsal_load.py::test_recorded_traffic_at_five_times` | `make test-rehearsal` |
| Written requests are routes of the API | `::test_written_requests_are_routes` | `make test-rehearsal` |
| Bursts of 33 pages in real-pace hours | `::test_bursts_33_pages` | `make test-rehearsal` |
| A watch ends when the score shows, at most 30 minutes | `::test_watch_ends_when_score_shows` | `make test-rehearsal` |
| At most 64 requests in flight | `::test_in_flight_cap` | `make test-rehearsal` |
| The run stops and says why (gate 5xx three times, an unrecorded path) | `test_rehearsal_conductor.py::test_stops_and_says_why` | `make test-rehearsal` |
| The traffic export keeps no address | `test_rehearsal_traffic.py::test_export_keeps_no_address` | `make test-rehearsal` |
| The observations' format | `test_rehearsal_observations.py::test_round_trip` | `make test-rehearsal` |

### The report

| Guarantee | Test | Command |
|---|---|---|
| Rule 1, pass and fail (a busy tick; a cycle past the next tick) | `test_rehearsal_report.py::test_rule_1` | `make test-rehearsal` |
| Rule 2 at 2 s and 5 s, only in send windows | `::test_rule_2` | `make test-rehearsal` |
| Rule 3 at 360 s | `::test_rule_3` | `make test-rehearsal` |
| Rule 4 on every table | `::test_rule_4` | `make test-rehearsal` |
| Too little evidence fails, saying why | `::test_missing_evidence_fails` | `make test-rehearsal` |
| The reported figure, with and without a send budget | `::test_owed_rows_figure`, `::test_figure_without_budget` | `make test-rehearsal` |
| Verdicts per kind of hour | `::test_verdicts_per_kind_of_hour` | `make test-rehearsal` |
| The printed lines, Pacific times, exit status | `::test_output_and_exit_status` | `make test-rehearsal` |

### The command

| Guarantee | Test | Command |
|---|---|---|
| The steps in order, stopping at the first failure | `test_rehearsal_rig.py::test_command_steps_in_order_and_stops` | `make test-rehearsal` |
| Production's live image digest and production's flags | `test_rehearsal_rig.py::test_services_use_live_digest_and_production_flags` | `make test-rehearsal` |
| Every rehearsal target exists | `test_rehearsal_rig.py::test_targets_exist` | `make test-rehearsal` |

### Make targets added

`test-rehearsal` (step 0); `rehearsal-token` (unit W); `rehearsal-record` (unit S);
`rehearsal-local`, `rehearsal-fetch` (unit H); `rehearsal-traffic` (unit L);
`rehearsal-report` (unit R); `rehearsal`, `rehearsal-isolation`, `rehearsal-calibrate`
(unit I).

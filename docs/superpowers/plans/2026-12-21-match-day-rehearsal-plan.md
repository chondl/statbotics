# The match-day rehearsal: plan

Written Mon 2026-12-21. It builds [the design](../specs/2026-12-21-match-day-rehearsal-design.md),
whose terms it uses; the design's section names are cited as "design, …". What the
rehearsal must prove is the owner's page
[proving a match day before the season](2026-12-17-server-on-cloudflare-match-day-rehearsal.md)
(on the branch `docs/soc-progress-6` until it merges). The build starts at once.

What a local run proves: that the rehearsal runs correctly, and its volume figures. Every
timing the pass rules are judged on comes from the run on the real infrastructure.

## What is asked of the owner

1. **The two choices in the design's "Open for the owner"** (what rule 3 judges; whether
   the disturbance hours count). Meanwhile the report judges rule 3 as the owner's page
   states it (six minutes), with the other forms printed beside and not counted, and judges
   the disturbance hours (the recommendation, one value in the report).

Nothing else. The Google accounts, buckets and secrets, the Sentry project (`make
sentry-setup` creates projects today with the token held), the rehearsal Worker's token,
the stand-in's key, the export of the recorded traffic and the R2 key use credentials
already held. The R2 key is the account's, derived from the rig's Cloudflare token by
`deploy.sh matchday-secrets` (the owner's decision of Tue 2026-12-22: "I want you to run
this without requiring a new key"); it reaches every R2 bucket, so isolation from
production's R2 buckets rests on the isolation guards and their tests (design, "How
isolation is proven").

## Rules for every unit

Every unit's brief carries the brief line:

> When something expected is missing or failing, find out why and fix it where it is
> written; never add a fallback, default, catch or second address to make the symptom go
> away; a degradation is the owner's decision, not yours.

- Tests first; tests are contained (no network, no real clock wait; the conftest refuses
  Google, Cloudflare and TBA) and fast; no test's length is set by a production timer.
- A unit edits only the files it owns. The Makefile targets of the rehearsal live in
  `docs/superpowers/rig/deploy/matchday.mk`, owned by the coordinator: step 0 writes each
  target calling the script its unit owns. The allowed-fallbacks list: each unit edits only
  the entries of its own files and reports its counts; the coordinator sets `PINNED` and
  `"round"` at each merge.
- Commands: one plain command at a time, absolute paths or `-C`; no `cd … && …`; no `rm`
  on a path built from variables; files changed with the Edit and Write tools only; no
  `eval` or `sh -c` with built strings. Secrets stay in the environment, never printed or
  written. No production write of any kind.
- The repository is public: neutral wording, no account names or machine details.

## Step 0 (the coordinator, before the units)

On the branch `soc/rehearsal` (the join branch), from `cph-staging`. Done Mon 2026-12-21.

1. **The export of the recorded traffic, first**, because the server's request log drops a
   day every day. The inputs bucket `statbotics-matchday-inputs` (us-central1, private:
   uniform access, public access prevented, only the project's own roles) is created with
   the coordinator's own Google credentials, which already read the server's request log
   (as `make outside-callers` does), and the export (design, "The recorded traffic") runs
   over the whole 30 days into `traffic/` (`make matchday-traffic FIRST=… LAST=…`). The
   export script and its test (`backend/matchday/traffic.py`,
   `backend/tests/test_matchday_traffic.py`) are written here. A line holds `time`,
   `method`, `path`, `query`, `status`, `latency_s` and `client`. Public API requests are
   the paths of the API's routes and the two page exceptions (`traffic.PUBLIC_TEMPLATES`,
   held equal to `backend/tests/data/api_routes.json`), each path value letters, digits,
   `_` and `-` only; the query keeps only the parameters its route names. Left out and
   counted: every other path (the pipeline's, the failure check, `/info`, the documentation
   pages, no route), and the server's own calls, the rig's and the synthetic test's (by
   their user agents, as `quiet-hours` leaves them out). No address, user agent or
   referrer; the key of the client id is made in memory and never written.
   The export written Mon 2026-12-21: `traffic/2026-11-21-2026-12-20.jsonl.gz`, 680,748
   lines from 2026-11-21T21:20Z (the log's oldest entry that day) to 2026-12-20T23:59Z,
   3,798 client ids; left out 5,688 requests of no public route and 6,739 own calls; 208
   query parameters dropped. Its busiest day, 2026-12-16, holds 49,096 requests, about
   eight times the design's figure (31,000 at five times, so about 6,200), and its
   heaviest client 50,837 over the 30 days: unit L takes the load from the file, and its
   figures (requests a minute at five times, the job's limits) are read from it before the
   first run on the real infrastructure.
2. **The interfaces**, so the units build in parallel:
   - `backend/src/clock.py`: `Plan` (`start_wall`, `segments`, `start`, `end`, `end_wall`)
     and `Segment` (`start`, `end`, `rate`; JSON `from`, `to`, `rate`); `parse_plan(text)
     -> Plan`, `rehearsal_time(plan, wall)`, `wall_time(plan, rehearsal)` and `wall_now()`
     written in full with their tests (`backend/tests/test_clock.py`, the plan part); the
     test hook `_wall_s` (the wall clock in seconds, which tests set); `plan_in_force()`,
     `now()`, `now_ms()`, `naive()` with their docstrings, bodies raising
     `NotImplementedError` for unit C. `BadSetting` is added to `src/settings.py` beside
     `MissingSetting`, since `parse_plan` raises it.
   - `backend/matchday/__init__.py`; `backend/matchday/observations.py` in full (`Tick`,
     `Request`, `Score`, `Publish`, `RunInfo`; `PartWriter`, `read_file`, `write_run`,
     `read_run`, on google-cloud-storage's `Bucket` surface; the round-trip test
     `backend/tests/test_matchday_observations.py`).
   - Signatures only: `backend/matchday/recording.py` (`Recording.open(location)`,
     `.answer(path) -> Optional[Tuple[int, bytes]]`, `.paths()`, `.manifest`: `Manifest`,
     `PathEntry`); `backend/matchday/stand_in/timeline.py` (`Disturbances` with `Clump`,
     `Slow`, `Corrections`, and `parse_disturbances(text)`; `answer(rec, path, at, dist) ->
     Optional[Answer]` with `status`, `body`, `etag`, `wait_ms`, `no_answer`, None for a path
     not recorded; `appearances(rec, day, dist) -> List[Appearance]` with `match`, `event`,
     `at`, `correction`, `red_score`, `blue_score`; `day_window(rec, day)`);
     `backend/matchday/plan.py` (`make_plan(rec, day, start_wall) -> Tuple[Plan,
     Disturbances]`, `real_pace_hours(plan)`); `backend/matchday/setup.py` (`Buckets`,
     `copy_list(production, first_season, current_season)`, `empty(buckets, keep)`,
     `copy(production, rehearsal)`).
   - The Python fallback guard's scope gains `backend/matchday/**/*.py` (and the root
     `CLAUDE.md`'s list of it).
   - `matchday.env` (every name of the design and its value but `MATCHDAY_ADDRESS` and
     `MATCHDAY_WORKER`, which unit W writes in `ship.env`, the one place each is written),
     at `backend/matchday/matchday.env` since the join, so the image holds the file the rig
     reads (`matchday.names`: the setup job's buckets, the plan's disturbance defaults);
     `docs/superpowers/rig/deploy/matchday.mk` (every target below, each calling its unit's
     script), included at the Makefile's end, and `make test-matchday`: the backend tests
     `tests/test_matchday_*.py tests/test_clock*.py tests/test_settings.py`, the API
     Worker's `vitest run test/matchday`, the rig's `test_matchday_*.py`, each timed like
     the other suites. It fails until units W and I add the API Worker's and the rig's first
     test files: a suite with no test is not a pass.

Units branch from `soc/rehearsal`. A change to a step 0 interface is made by the
coordinator and announced to every unit.

## The units

Eight units. Units S, C, W, E, I, L and R need nothing but step 0 and start at once, in
parallel. Unit H starts when S, C and E are merged into the join branch. Nothing the owner
does is on the path of S, C, W, E, H, L or R: the contained rehearsal and `make
matchday-local` wait on nothing from the owner.

### Unit S: the recording and the stand-in

**Owns**: `backend/matchday/record.py`, `recording.py`, `plan.py`, `stand_in/`
(`timeline.py`, `ranks.py`, `disturb.py`, `app.py`, `__main__.py`),
`backend/tests/data/matchday/2026-03-21/` and its README,
`backend/tests/test_matchday_record.py`, `test_matchday_stand_in.py`,
`test_matchday_ranks.py`, `test_matchday_disturbances.py`, `test_matchday_plan.py`.
**Depends on**: step 0.

1. The recorder, test first against a fake TBA transport: every path family of the design,
   status and bytes kept, a 404 kept as a 404, `answer_ms`, `teams/{page}` until an empty
   page, each body's SHA-256. `--trim` keeps whole answers of the chosen events and an
   `events/2026` holding only them.
2. Record the season from TBA (`TBA_AUTH_KEY`) into the inputs bucket; trim the slice: two
   events in play on 2026-03-21 that end the day with alliances and playoffs, one event
   that ended before it, and the district and team lists they need; the fetch date in the
   README.
3. `timeline.answer`, test first, one design row at a time.
4. `ranks.py`: ranks rebuilt from all of an event's qualification matches equal TBA's
   recorded final rankings for every event of the slice. An event that differs: find the
   sort order or tie rule TBA applies and implement it; one still different is named in the
   believed list with how far it differs.
5. `disturb.py`: clump, slow (waits, unanswered share), corrections, the edge age; the same
   seed gives the same answers. Read production's run lines of the last 30 days (`tba_fault`,
   `tba_429`, time-out lines; read-only) and write the failed share beside the slow hour's
   values in `matchday.env`'s disturbance defaults.
6. `app.py`: the key, ETag and 304, `teams/simple`'s fixed ETag, `Cache-Control`, the 422
   and `/_stand-in/unrecorded`, the waits, `/_stand-in/health`; the seen and believed lists.
7. `plan.py`: the day's window, the four densest hours at rate 1, rate 3 elsewhere, the
   clump and slow hours as the second and third real-pace hours.

### Unit C: the calendar clock and the pipeline's settings

**Owns**: `backend/src/clock.py` (bodies), `src/settings.py`, `src/constants.py`,
`src/tba/main.py` (the address only), and the calendar readings in `src/data/tba.py`,
`data/wins.py`, `data/trailing.py`, `data/invariants_event.py`, `data/router.py`,
`data/locations.py`, `data/main.py`, `tba/read_tba.py`, `site/home.py`, `google/storage.py`,
`google/trailing_publish.py`, `google/site_store.py`, `db_duckdb/main.py`; new
`backend/tests/test_clock_guard.py`; additions to `tests/test_clock.py`,
`tests/test_settings.py`, `tests/test_tba_fetch.py`, `tests/test_live_copies.py`;
`backend/CLAUDE.md` (a paragraph on the calendar clock and the two settings).
**Depends on**: step 0.

1. `test_clock_guard.py`: walks `backend/src` by syntax tree and lists every call of
   `datetime.now`, `datetime.utcnow`, `datetime.today`, `date.today`, `time.time`, and of
   every function on its list of wall-time functions (`failures.now`, the wall half of
   `site_store`'s clock); each call must be inside `src/clock.py` or on the test's list of
   durations (file, function, why). Run it: it fails, listing the sites. Add the test that
   nothing in `backend/src` imports `matchday`.
2. Classify each site by the design's rule, one at a time: a calendar reading moves to the
   clock (the settled check in `src/data/tba.py` and `router._utc_now` among them), a
   duration goes on the list with its reason. `site_store`'s clock splits, with a test in
   `test_live_copies.py` that a plan moving the calendar moves the live set and not the
   bound. A test that patched a module's own clock now sets the clock's test hook,
   `clock._wall_s`.
3. `clock.now()` with `CLOCK_PLAN` unset returns the wall clock; with a plan,
   `rehearsal_time(plan, wall)`; `naive()` equals `datetime.now()` in UTC.
4. Settings, test first: tunables `CLOCK_PLAN` (empty: the wall clock; malformed:
   `BadSetting`, refused by `--check server`) and `TBA_URL` (default TBA's address);
   `current_season(code_value)` for `CURRENT_SEASON`. Then `constants.CURR_YEAR` and
   `read_prefix` read them.
5. `make test-backend` passes whole, every other test unchanged.

### Unit W: the rehearsal Worker

**Owns**: `api-worker/src/cache.ts` (the key), `types.ts` (`WORKER_NAME`),
`api-worker/test/matchday/` (new); the generator of the rehearsal Worker's configuration
(`docs/superpowers/rig/deploy/matchday_worker.py`), `ship.env` (`MATCHDAY_ADDRESS`,
`MATCHDAY_WORKER`), the Makefile's `deploy-api-worker` (passes `WORKER_NAME`; deploys the
rehearsal Worker with the generated configuration), `row_store_token.py` (the secret's and
the script's names as arguments, and `--account`, the one account granted the secret, as
`make matchday-token` already passes them), `docs/superpowers/rig/deploy/test_matchday_worker.py`.
**Depends on**: step 0.

1. Tests first in `test/matchday/cache.test.ts`: two `WORKER_NAME`s at the same publish
   number and path give two keys; an isolate's held number and reads are unchanged in kind.
   `WORKER_NAME` read with no default (the TypeScript fallback guard holds it).
2. Rig tests first: the generated configuration names the script
   `statbotics-api-worker-matchday`, one custom domain equal to `MATCHDAY_ADDRESS`,
   `TEST_ADDRESS` equal to it, the same Durable Object classes and migrations as
   `wrangler.toml`, the Sentry DSN of the project `statbotics-matchday`, no copy token;
   `make ship` refuses `MATCHDAY_ADDRESS` empty or equal to any production address;
   `make matchday-token` creates `matchday-row-store-token`, grants it to the account
   `statbotics-matchday` only, and sets the rehearsal Worker's `ROW_STORE_TOKEN`.
3. Then the key, the generator, the ship's deploy of both scripts.
4. `make test-api-worker` and `make test-deploy` pass whole.

### Unit E: the starting data and the empty state

**Owns**: `backend/matchday/setup.py`, `backend/tests/test_matchday_setup.py`.
**Depends on**: step 0.

1. Tests first on fake buckets: `empty` deletes every object of the rehearsal bucket not on
   the copy's list and every object of both rehearsal R2 buckets, and refuses any bucket not
   named in `matchday.env`; `copy` takes past seasons' objects only and writes a manifest
   with their entries and `trailing_year` null, nothing of 2026 or 2027, snapshots, the TBA
   cache, prepared files or the row store's records; a second `copy` copies nothing; buckets
   left as an earlier run leaves them (snapshot, tables, last-sent records, ledger, TBA cache
   archive, failure records, live copy record) are, after `empty` and `copy`, equal to the
   buckets of a first setup.
2. Then the two functions and the job's entry (`python -m matchday.setup`).

### Unit H: the contained rehearsal

**Owns**: `backend/matchday/contained.py` (also `python -m matchday.contained`, behind
`make matchday-local`), `backend/matchday/fetch.py` (`python -m matchday.fetch`, behind
`make matchday-fetch`: a read-only copy of the recording and of production's past seasons'
tables into a local folder, with the coordinator's credentials),
`backend/tests/test_matchday_contained.py`.
**Depends on**: S, C, E.

1. The harness (design, "The contained rehearsal"). First test: one tick at the held
   morning with no snapshot starts the full cycle, and its publish reaches the fake row
   store. This proves the in-process self-call; if the nested call cannot run in process,
   the transport for `BACKEND_URL` runs the route on its own thread, as the server's
   threadpool does.
2. The module fixture: a fake production bucket with one past season, rehearsal buckets
   left as an earlier run leaves them, `setup.empty` and `setup.copy`, the morning, a rate-1
   stretch, a clump, a slow stretch with one unanswered read, a correction, the end, the
   comparison; then the tests under "Verification", each reading the one run, and one more
   setup and fill showing the second run's starting state equals the first's.
3. The slice's run stays under 30 s on one desktop processor, listed among the slowest
   tests; if slower, cut the slice's events, not its stages.
4. `make matchday-local DAY=2026-03-21`: the design's volume figures against their bounds,
   the rank comparison for every event of the day, the day's match count beside 1,572. It
   reports no timing as a verdict.

### Unit I: the rehearsal's resources and the command

**Owns**: `deploy.sh` steps `matchday-buckets`, `matchday-accounts`, `matchday-secrets`,
`matchday-services`, `matchday-jobs`; `matchday_isolation.py` (forbidden-write asks, the
settings read-back, the custom domain check); `matchday_command.py` (the command's steps);
`backend/matchday/calibrate.py` (`python -m matchday.calibrate`, behind `make
matchday-calibrate`);
`sentry_setup.py` (the project `statbotics-matchday`);
`docs/superpowers/rig/deploy/test_matchday_rig.py`; DEPLOY.md, a new section "The match-day
rehearsal" (the one deployment outside `make ship`, and why it changes nothing production
serves).
**Depends on**: step 0.

1. Rig tests first, against the rig's fakes: `matchday.env` names no production bucket,
   address, account or secret; the services use the live revision's image digest,
   production's flags and every setting of the live revision but the design's table; the
   isolation check stops on any accepted ask, on any setting read back that differs, and on
   a custom domain naming another script; the command runs its steps in order and stops at
   the first failure; every target exists in `make help`.
2. Then the scripts and steps.
3. Create the resources (none of production's touched): the bucket `statbotics-matchday`;
   the R2 buckets `statbotics-matchday-site`, `statbotics-matchday-private`; the accounts
   `statbotics-matchday` (the rehearsal bucket, reading the inputs bucket and writing its
   `runs/`, the `matchday-*` secrets) and
   `statbotics-matchday-setup` (reading production's bucket, writing the rehearsal bucket);
   the secret `matchday-tba-key`; the Sentry project.
4. `deploy.sh matchday-secrets` derives the R2 key from the rig's Cloudflare token and
   stores it; then, once a release holding the isolation guards is live, `make
   matchday-isolation`: all asks refused, the release's guards refusing production's names,
   nothing different.

### Unit L: the conductor and the client load

**Owns**: `backend/matchday/conductor.py`, `backend/matchday/load/` (`recorded.py`,
`written.py`, `bursts.py`, `watch.py`), `backend/tests/test_matchday_conductor.py`,
`test_matchday_load.py`.
**Depends on**: step 0 (appearances from a stub of `timeline.appearances` until S merges).

1. The conductor's clock and transport are injected. Ticks every five wall minutes on the
   minute with Cloud Scheduler's user agent; daily jobs in the window at their
   rehearsal-clock times (blob collection, team refresh), the others named as not sent; a
   tick a minute while the starting data is made.
2. Each load kind, test first, with its clients and user agents as the design's table:
   recorded traffic at five times its rate, later seasons left out and counted; written
   requests, every template a route of `backend/tests/data/api_routes.json`; bursts;
   watches; at most 64 in flight; 429 answers and queue waits recorded.
3. Publishes: `GET /_row-store/main/meta` every 5 s with the rehearsal Worker's token.
4. Stopping: three ticks answered 5xx in a row, a path on the stand-in's unrecorded list,
   or a meta read answered other than 200, each ending the run with its reason in
   `run.json`.

### Unit R: the report

**Owns**: `backend/matchday/report.py`, `backend/matchday/run_lines.py` (the project's
finish lines from Sentry, read as `sentry_report.py` reads the server's),
`backend/tests/test_matchday_report.py`.
**Depends on**: step 0.

1. Tests first with built observations: each pass rule passing and failing at its bound;
   send windows from `publishes`, tick payments included; rule 2 on all answers with the
   uncached figure beside, burst clients left out; rule 3's distribution and the first
   publish after each appearance; too little evidence failing with its reason; the
   reported figure counting cycles with `row_store_owed` above 0 and not a send that left no
   time for its check nor a payment of older tables, and its form without a budget; the
   limits line; verdicts per kind of hour; the printed lines and exit status as the design
   shows them, Pacific times with weekday and date.
2. Then the judging as a pure function of the three inputs, and the command.

## Order of work, riskiest first

| Unit | What makes it risky |
|---|---|
| S, the recording and the stand-in | Feasibility. Whether rankings rebuilt from scored matches match TBA's final ranks (a tie rule TBA applies but does not publish would leave a believed difference); whether the full cycle asks paths outside the families recorded; whether the season's recording loads within the stand-in's memory; the alliance and playoff rules are believed |
| H, the contained rehearsal | Feasibility. Whether the pipeline's self-calls run in one process and the slice in seconds; `make matchday-local` gives the first figure of rows a publish on the day |
| C, the calendar clock | Production. About thirty readings in fourteen production files; a duration put on the calendar clock, or the reverse, changes production's timing, and only the guard and the whole suite catch it |
| W, the rehearsal Worker | Production and isolation. Whether a second script on the zone shares the cache is not settled by Cloudflare's documentation, so the key must separate them; the ship deploys a second script and changes every cache key once |
| I, the resources and the command | Resources and isolation. It creates accounts, permissions and services in the project; its R2 key reaches every R2 bucket, so a guard that let a production bucket through would let the rehearsal write production's site |
| E, the starting data and the empty state | Deletion. It deletes objects; only its refusal of other bucket names, and behind it its account's permissions (Google) and the R2 guard (R2), keep that inside the rehearsal |
| L, the conductor and the load | Fidelity. The load must stay inside one job's limits while bursting, and its clients must meet the limits as real ones do |
| R, the report | Low: a pure function of fixed inputs |

## Ships

Each merge into `cph-staging` is shipped at once with `make ship` by whoever merges it. C
and W ship apart so that each production change is checked alone.

| Ship | What merges | What it changes for production |
|---|---|---|
| 1 | Unit C (with step 0's `src/clock.py`) | Nothing visible: the new settings are unset, so the clock is the wall clock, the season the code's, TBA's address as before. Checked: the ship's checks, a tick and a cycle's finish lines with the figures of the day before, `make failure-check` |
| 2 | Unit W, and the Sentry project of unit I (`sentry_setup.py`, `test_sentry_setup.py`) with `SENTRY_DSN_MATCHDAY` in `ship.env` | Nothing visible: the API Worker's cache keys change once, as at every publish; a second script answers its own address from its own empty row store. Before its pull request: `make sentry-setup` makes the project `statbotics-matchday` and writes `SENTRY_DSN_MATCHDAY` into `ship.env`, committed in the same pull request; the ship refuses an empty one before anything is built, so no ship carrying W can go out without it, and none needs a default. Checked: `api-worker-check`, `make compare-live`, the rehearsal address answers a public route 500 (`{"detail":"Internal Server Error"}`, one Sentry error in the project `statbotics-matchday`: its row store holds no committed publish, so no `curr_year`, and a request the row store fails is a 500, as the server's route errors are; interfaces, section 7.2) and its meta read refuses production's token |
| 3 | The join branch `soc/rehearsal`: step 0 and units S, E, H, L, R, I | Nothing visible: `backend/matchday` is in the image and never run by the server; the rig gains targets |

The runs on the real infrastructure need all three live. They are not ships: they change
nothing production serves.

## The first runs

1. `make matchday-local DAY=2026-03-21`: the volume figures against the design's bounds
   before any run on the real infrastructure. A figure outside its bound is explained and
   fixed where it is written before going on. No timing is judged here.
2. `make matchday DAY=2026-03-21`, with the pipeline at Google: the run that gates phase 4
   and the cutover, and the source of every timing the pass rules judge. Its checks refuse a
   live release without the isolation guards, so it follows the ship of the change that adds
   them, and `deploy.sh matchday-secrets` (the R2 key derived from the rig's token).
3. After phase 4, `make matchday DAY=2026-03-21 PIPELINE=cloudflare` (built in phase 4);
   before Google is removed, the same, and a week 1 day once the week 1 remedy exists.

## Choices made for the owner to confirm

Choices made while working alone, beyond the design's own; the plan is built on each as
written.

| Choice | As decided | Why | The other option |
|---|---|---|---|
| Where the rehearsal's R2 key and the guards' names come from (Tue 2026-12-22) | The rehearsal holds the account's R2 key, derived from the rig's Cloudflare token, under its own secret names (`matchday-r2-*`), granted only to its two accounts. The guards in production code read the rehearsal's names from `backend/matchday/matchday.env`, which gains the rehearsal's row store address and Sentry project number (a rig test holds both equal to `ship.env`'s) | The rehearsal's accounts read no production secret, and the read-back's rule "every secret is `matchday-*`" stays whole; the guards take the names they accept from a file in the image that no deployed setting can change. Production code now names the rehearsal in one place, read only in a process given a rehearsal setting | Grant the rehearsal's accounts production's own secrets `r2-access-key-id`, `r2-secret-access-key` (one copy of the key, but a production secret readable by the rehearsal and a permission change on it); or give the guards their names as settings (which a wrong deployment could set together with a wrong bucket) |

## Verification

Each guarantee of the design, the contained test that holds it, and the command. `make
test-matchday` runs every test below; `make test` runs them with the rest of the suites.
Both run from `docs/superpowers/rig/deploy`.

### The pipeline's changes

| Guarantee | Test | Command |
|---|---|---|
| Unset `CLOCK_PLAN`: the calendar clock is the wall clock | `backend/tests/test_clock.py::test_unset_plan_reads_the_wall_clock` | `make test-matchday` |
| The plan's mapping: held before `start_wall`, each segment at its rate, held after | `test_clock.py::test_plan_maps_wall_to_rehearsal`, `::test_wall_time_inverts_rehearsal_time` | `make test-matchday` |
| A malformed plan is refused at start | `test_settings.py::test_bad_clock_plan_refused_by_check_server` | `make test-matchday` |
| Every calendar reading, direct or through a wall-time function, goes through the clock; every other is a named duration | `test_clock_guard.py::test_every_wall_clock_read_is_named` | `make test-matchday` |
| The live set follows the calendar, the 15-minute bound the wall | `test_live_copies.py::test_live_set_follows_the_calendar_and_bound_the_wall` | `make test-backend` |
| `CURRENT_SEASON` unset is the code's season; bad values refused | `test_settings.py::test_current_season_unset_is_the_code_value`, `::test_current_season_refuses_bad_values` | `make test-matchday` |
| `TBA_URL` names the address every TBA read uses | `test_tba_fetch.py::test_tba_url_names_every_read` | `make test-backend` |
| No rehearsal code in the pipeline | `test_clock_guard.py::test_src_never_imports_matchday` | `make test-matchday` |
| Production's behaviour is otherwise unchanged | The whole backend suite | `make test-backend` |

### Isolation

| Guarantee | Test | Command |
|---|---|---|
| Two scripts never share a cache key | `api-worker/test/matchday/cache.test.ts` "two Worker names, same number and path, two keys" | `make test-matchday` |
| `WORKER_NAME` has no default | `frontend/tests/fallbacks.test.mjs` (the Worker's source) | `make test-frontend` |
| The rehearsal Worker: its one domain and test address are `MATCHDAY_ADDRESS`, its own Sentry project, no copy token, the API Worker's classes and migrations | `docs/superpowers/rig/deploy/test_matchday_worker.py::test_generated_configuration` | `make test-matchday` |
| `MATCHDAY_ADDRESS` and `MATCHDAY_WORKER` accepted only as the rehearsal's own, every other value refused | `test_matchday_worker.py::test_ship_refuses_bad_matchday_address` | `make test-matchday` |
| The rehearsal Worker's token is granted to the rehearsal's account only | `test_matchday_worker.py::test_token_granted_to_the_rehearsal_only` | `make test-matchday` |
| The rehearsal's settings name nothing of production | `test_matchday_rig.py::test_matchday_env_names_nothing_of_production` | `make test-matchday` |
| The isolation check stops on an accepted ask, a setting read back different, a domain naming another script | `test_matchday_rig.py::test_isolation_check_stops` | `make test-matchday` |
| A meta read other than 200 stops the run | `test_matchday_conductor.py::test_stops_and_says_why` | `make test-matchday` |
| A rehearsal process given any bucket, row store address or Sentry project but the rehearsal's own does not start; with no rehearsal setting nothing changes | `backend/tests/test_rehearsal_guards.py` (production's names, the inputs bucket, an empty name, swapped names, a name one character off; "production is unchanged") | `make test-matchday` |
| Every R2 opener refuses every bucket but the rehearsal's two before its client is made, and no opener can be added unguarded | `test_rehearsal_guards.py::test_every_opener_is_refused_production_s_buckets`, `backend/tests/test_r2_openers.py` | `make test-matchday` |
| The isolation check's module drives the guards and fails without them; the rig runs it from the live release | `backend/tests/test_matchday_isolation.py`, `test_matchday_rig.py::test_the_r2_part_is_never_ok_unless_every_guard_ran_and_refused` | `make test-matchday` |
| The R2 key is derived from the rig's token and never printed or passed as an argument | `test_matchday_rig.py::test_secrets_derive_the_r2_key_from_the_rig_s_token_and_never_pass_a_value_as_an_argument`, `test_r2_api.py::test_the_derived_key_is_the_token_s_id_and_the_sha256_of_its_value` | `make test-matchday`, `make test-deploy` |
| The rehearsal's credentials are refused every production write, and the release's guards refuse production's names; the deployed settings are the run's | Not a test (real services): `make matchday-isolation`, the first step of every run | `make matchday-isolation` |

### The empty state

| Guarantee | Test | Command |
|---|---|---|
| Buckets left by an earlier run equal a first setup's after `empty` and `copy` | `test_matchday_setup.py::test_second_setup_equals_the_first` | `make test-matchday` |
| `empty` refuses any bucket not named in `matchday.env` | `test_matchday_setup.py::test_empty_refuses_other_buckets` | `make test-matchday` |
| The copy takes past seasons only; a second copy copies nothing | `test_matchday_setup.py::test_copy_takes_past_seasons_only` | `make test-matchday` |
| A second run starts from the same morning, row store included | `test_matchday_contained.py::test_second_run_starts_from_the_same_state` | `make test-matchday` |
| The copy leaves out nothing the morning cycle reads | `test_matchday_contained.py::test_starting_data_reads_nothing_left_out` | `make test-matchday` |

### The recorded traffic

| Guarantee | Test | Command |
|---|---|---|
| Only public API requests; no address, user agent or referrer; the key never written | `test_matchday_traffic.py::test_export_keeps_nothing_that_identifies` | `make test-matchday` |

### The stand-in

| Guarantee | Test | Command |
|---|---|---|
| After the day every path is as recorded, byte for byte | `test_matchday_stand_in.py::test_after_the_day_every_path_is_as_recorded` | `make test-matchday` |
| A score appears at its `post_result_time`, unscored in TBA's shape before | `::test_score_appears_at_its_post_result_time` | `make test-matchday` |
| Events before the day as recorded, after it empty | `::test_events_outside_the_day` | `make test-matchday` |
| Rankings: `null`, rebuilt, then recorded | `test_matchday_ranks.py::test_rankings_through_the_day` | `make test-matchday` |
| Rebuilt final ranks equal TBA's recorded ranks | `test_matchday_ranks.py::test_rebuilt_ranks_equal_tba_final_ranks` | `make test-matchday` |
| Alliances at the alliance time, whole | `test_matchday_stand_in.py::test_alliances_appear_at_alliance_time` | `make test-matchday` |
| A playoff match listed one match ahead | `::test_playoff_match_listed_one_match_ahead` | `make test-matchday` |
| The key: 401 without it | `::test_wrong_key_is_401` | `make test-matchday` |
| ETag follows the body, 304 on a match; `teams/simple` keeps its first ETag | `::test_etag_follows_body_and_304`, `::test_teams_simple_etag_stays` | `make test-matchday` |
| An answer is at most 61 s old | `::test_answer_is_at_most_61_s_old` | `make test-matchday` |
| A path not recorded is 422 and listed | `::test_unrecorded_path_is_422_and_listed` | `make test-matchday` |
| The clump hour releases held scores together | `test_matchday_disturbances.py::test_clump_releases_held_scores_together` | `make test-matchday` |
| The slow hour's waits and unanswered share | `::test_slow_hour_waits_and_drops_by_seed` | `make test-matchday` |
| A correction appears wrong, then right | `::test_correction_appears_wrong_then_right` | `make test-matchday` |
| The same seed gives the same run | `::test_same_seed_same_answers` | `make test-matchday` |
| The recorder keeps status and bytes, a 404 as a 404 | `test_matchday_record.py::test_recorder_keeps_status_and_bytes` | `make test-matchday` |
| The day, its window, the four densest hours at rate 1, disturbances inside them | `test_matchday_plan.py::test_window_and_densest_hours` | `make test-matchday` |
| The stand-in agrees with TBA today | Not a test (TBA): `make matchday-calibrate` | `make matchday-calibrate` |

### The contained rehearsal and the volume figures

| Guarantee | Test | Command |
|---|---|---|
| Every appearance reaches the row store within one publish period (contained rule 3) | `test_matchday_contained.py::test_every_score_reaches_the_row_store_within_one_period` | `make test-matchday` |
| The row store equals the tables at the end (rule 4) | `::test_row_store_equals_tables_at_the_end` | `make test-matchday` |
| A tick with no appearance since the last sends no row | `::test_tick_without_appearance_sends_nothing` | `make test-matchday` |
| Stand-in calls a tick by the formula | `::test_stand_in_calls_per_tick` | `make test-matchday` |
| Every path the pipeline asked is recorded | `::test_every_path_asked_is_recorded` | `make test-matchday` |
| Upserts per scored match and prepared files a cycle on the slice, pinned | `::test_slice_volume_figures` | `make test-matchday` |
| An unanswered read leaves the decision and the next tick catches up | `::test_unanswered_read_is_caught_up` | `make test-matchday` |
| The day's volume figures within their bounds | Not a test (the whole recording): `make matchday-local DAY=2026-03-21` | `make matchday-local` |

The figures the slice holds, pinned in `test_slice_volume_figures`, on the suite's plan (the
day's plan with its real-pace stretch cut to one hour and rate 6 elsewhere: every stage in
20 day cycles where the day's plan takes 45; `make matchday-local` keeps the day's plan).
They are the slice's (four events, two of them in play, 114 teams), not the day's, and
their timings judge nothing: the whole fixture took 13 s on an aarch64 Linux machine
(47 s under load before the suite's plan).

| Publish | Matches scored | Rows upserted | Rows deleted | Row store calls | Prepared files written |
|---|---|---|---|---|---|
| The morning's full cycle | Every match of the season held then | 565 (year 1, events 4, team years 104, team events 110, matches 232, teams 114) | 0 | 8 | 153 |
| The day's 20 cycles, in all | 60 (59 matches, one of them corrected) | 2,628 (44 a scored match; at most 230 in one publish) | 0 | 2, 6 or 7 a publish | 1,741 (at most 137 a cycle) |

A day publish with nothing scored sends no row, or a playoff listing's and an alliance
list's rows (one publish, 107 rows). The slice's run also holds: both events' final ranks
equal TBA's, the row store equals the tables after the day, a second run's morning equals
the first's, every day cycle ends `ok`, and the Sentry events sent are exactly the known
ones (each morning's `snapshot-absent` and `row-store-differs`, the slow hour's three
`tba-unavailable`). On the day's plan the slice held 45 cycles, 3,946 rows (66 a scored
match) and 2,844 files.

Contained rule 3 is held as the first tick a fresh read can see the score at: the first
tick at least the stand-in's edge age (61 rehearsal seconds) after the appearance. A bound
of 300 wall seconds from the appearance cannot hold: at rate 3, a score that appeared 15
wall seconds before a tick whose read was served a 61 s old body reached the row store at
the next tick, 317 s after its appearance.

The slice gained a week 1 event (2026txbel, the slice's README) because a 2026 cycle makes
its score averages from week 1. Each cycle of the morning records `row-store-differs` (two
a morning on the slice): its publish's check meets the rows an earlier run left in the row
store, which only the fill (step 4) removes.

### The conductor and the load

| Guarantee | Test | Command |
|---|---|---|
| A tick every five wall minutes with the scheduler's user agent; daily jobs in the window at their times | `test_matchday_conductor.py::test_ticks_and_daily_jobs` | `make test-matchday` |
| Recorded traffic at five times its rate, each client its own, later seasons left out | `test_matchday_load.py::test_recorded_traffic_at_five_times` | `make test-matchday` |
| Each kind's clients and user agents as designed | `::test_clients_per_kind` | `make test-matchday` |
| Written requests are routes of the API | `::test_written_requests_are_routes` | `make test-matchday` |
| Bursts of 33 pages in real-pace hours | `::test_bursts_33_pages` | `make test-matchday` |
| A watch ends when the score shows, a 429 poll is followed by the next, at most 30 minutes | `::test_watch_ends_when_score_shows` | `make test-matchday` |
| At most 64 requests in flight | `::test_in_flight_cap` | `make test-matchday` |
| The run stops and says why | `test_matchday_conductor.py::test_stops_and_says_why` | `make test-matchday` |
| The observations' parts join in order | `test_matchday_observations.py::test_round_trip` | `make test-matchday` |

### The report

| Guarantee | Test | Command |
|---|---|---|
| Rule 1, pass and fail | `test_matchday_report.py::test_rule_1` | `make test-matchday` |
| Rule 2 at 2 s and 5 s in send windows from the row store, tick payments included, uncached beside | `::test_rule_2` | `make test-matchday` |
| Rule 3 at 360 s, its distribution, the first publish after each appearance | `::test_rule_3` | `make test-matchday` |
| Rule 4 on every table | `::test_rule_4` | `make test-matchday` |
| Too little evidence fails, saying why | `::test_missing_evidence_fails` | `make test-matchday` |
| The reported figure counts only budget-stopped cycles with rows owed; its form without a budget | `::test_owed_rows_figure`, `::test_figure_without_budget` | `make test-matchday` |
| Verdicts per kind of hour; the limits line | `::test_verdicts_per_kind_of_hour` | `make test-matchday` |
| The printed lines, Pacific times, exit status | `::test_output_and_exit_status` | `make test-matchday` |

### The command

| Guarantee | Test | Command |
|---|---|---|
| The steps in order, stopping at the first failure | `test_matchday_rig.py::test_command_steps_in_order_and_stops` | `make test-matchday` |
| Production's live image digest, flags and settings but the design's table | `test_matchday_rig.py::test_services_use_live_digest_flags_and_settings` | `make test-matchday` |
| Every target exists | `test_matchday_rig.py::test_targets_exist` | `make test-matchday` |

### Make targets added

All in `matchday.mk` (step 0): `test-matchday`, `matchday-traffic` (step 0's export),
`matchday-token` (W), `matchday-record` (S), `matchday-local`, `matchday-fetch` (H),
`matchday-report` (R), `matchday`, `matchday-isolation`, `matchday-calibrate` (I).

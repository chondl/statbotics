# The match-day rehearsal: design

Written Mon 2026-12-21. It designs what the owner's page
[proving a match day before the season](../plans/2026-12-17-server-on-cloudflare-match-day-rehearsal.md)
defines and the owner approved building on Mon 2026-12-21 (that page is on the branch
`docs/soc-progress-6` until it merges). That page fixes what the rehearsal is, its four
pass rules, its reported figure and what it does not show; this document says how it is
built. The build is cut into units in
[the plan](../plans/2026-12-21-match-day-rehearsal-plan.md). Terms of
[the server-on-Cloudflare design](2026-12-16-server-on-cloudflare-design.md) (the row
store, the API Worker, a publish, owed rows, the test address) keep their meaning.

## In short

- The match-day rehearsal runs production's own image, under settings only, against a
  stand-in for The Blue Alliance that serves a recording of the 2026 season, as it stood at
  each moment of Sat 2026-03-21. It writes to a rehearsal row store reached at its own
  address, and to rehearsal buckets. Requests are sent through Cloudflare to that address,
  and one command prints a verdict for each pass rule.
- What the record holds decides what the stand-in can show. TBA still answers every 2026
  match with the time it was played and the time its result was posted, so every score can
  appear at its recorded time. Rankings as they changed are rebuilt from the scored matches
  and checked against TBA's final rankings. Alliances and the playoff schedule appear by a
  stated rule. The pipeline's stores kept none of TBA's 2026 answers (its TBA cache for
  2026 holds only the season's event list), so the recording is fetched from TBA anew.
- Production code changes in five small places, each inert at production's settings:
  one calendar clock, the current season, TBA's address, the row store's name, and the
  API Worker's choice of row store and cache key by address. Nothing else in the pipeline
  knows a rehearsal exists.
- The whole rehearsal also runs contained, in the backend suite: the stand-in, the real
  pipeline code, the fake buckets and fake row store, and a clock the test moves. It holds
  the volume figures (rows a publish, calls a tick) before any run on the real service.
- A run is estimated at $5 to $13, almost all of it rows written to the rehearsal row
  store. Nothing here is left for the owner to decide (section "Open for the owner").

## The parts

```mermaid
flowchart TB
    rec[("The recording<br/>2026 season")] --> standin["The stand-in<br/>for TBA"]
    plan["The clock plan"] --> standin
    plan --> pipe
    plan --> cond
    standin --> pipe["The rehearsal pipeline<br/>production's image"]
    cond["The conductor"] -->|"a tick every<br/>five minutes"| pipe
    pipe --> gcs[("The rehearsal bucket")]
    pipe --> r2[("The rehearsal site<br/>and private buckets")]
    pipe -->|"publish"| addr["The rehearsal address<br/>the API Worker"]
    addr --> store[("The rehearsal<br/>row store")]
    cond -->|"the client load"| cache["Cloudflare's cache"]
    cache --> addr
    cond --> obs[("Observations")]
    obs --> report["The report"]
```

| Part | What it is | Where it runs |
|---|---|---|
| **The recording** | TBA's answers for every path the pipeline asks for the 2026 season, fetched once, with the date they were fetched and TBA's measured answer times | Files in the rehearsal bucket; a trimmed slice in `backend/tests/data/rehearsal/` |
| **The stand-in** | An HTTP service answering TBA's read API from the recording as the 2026 season stood at the rehearsal clock's time, with the disturbances | Cloud Run service `statbotics-rehearsal-tba`, from production's image |
| **The clock plan** | The setting `CLOCK_PLAN`: how the wall clock maps to the rehearsal clock, real pace in the busiest hours and faster in the rest | A setting of the stand-in, the rehearsal pipeline and the conductor |
| **The rehearsal pipeline** | Production's image with rehearsal settings: production's code, size and start | Cloud Run service `statbotics-rehearsal` (in phase 4, a Cloudflare Container) |
| **The rehearsal buckets** | The rehearsal bucket (Google, the pipeline's own store) and the rehearsal site and private buckets (R2: prepared files, failure records) | Google `statbotics-rehearsal`; R2 `statbotics-rehearsal-site`, `statbotics-rehearsal-private` |
| **The rehearsal address** | `api-rehearsal-statbotics.popcornpenguins.com`, a second custom domain of the API Worker, which reads and publishes only the rehearsal row store | The API Worker |
| **The rehearsal row store** | The Durable Object `rehearsal` of the row store's class | Cloudflare |
| **The conductor** | Starts the ticks, sends the client load, watches each new score until the API shows it, and writes the observations | Cloud Run job `statbotics-rehearsal-run`, from production's image |
| **The report** | Reads the observations, the rehearsal pipeline's run lines and the row store comparison, and prints each pass rule's verdict and the reported figure | The rig, `make rehearsal-report` |
| **The contained rehearsal** | The same parts in one process with fakes for every outside system and a moved clock | The backend suite, and `make rehearsal-local` for the whole day |
| **The command** | `make rehearsal DAY=2026-03-21`: checks, deploys, makes the starting data, runs the day, prints the report | The rig |

## The recording

### What record of the day exists

- **The pipeline kept none of TBA's 2026 answers.** Its TBA cache in Google's storage
  holds one archive per season. The 2026 archive (`tba-cache/2026.tar.gz`, 42,772 bytes on
  Mon 2026-12-21) holds `events/2026` alone, because full cycles read matches, rankings and
  alliances without the pickle cache. The pipeline's tables hold the final values, and
  `Match.time`, the scheduled time.
- **TBA still has the day.** Its answer for an event's matches carries, for every match,
  `time` (scheduled), `actual_time` (played) and `post_result_time` (result posted), with the
  final scores and breakdowns. Read Mon 2026-12-21 for `event/2026txhou/matches`: 75 matches,
  none without `actual_time` or `post_result_time`, 30 of them played on Sat 2026-03-21; a
  result was posted 180 to 450 s after the match was played (median 197 s). At
  `event/2026cancmp/matches` (recorded Thu 2026-12-10): 136 matches, 178 to 561 s, median
  189 s.
- **TBA's final rankings carry enough to check rebuilt ones.** `event/2026txhou/rankings`
  gives each team's rank, record, matches played and the sort orders "Ranking Score",
  "Avg Match", "Avg Auto Fuel", "Avg Tower", each of which follows from the scored
  qualification matches and their breakdowns.
- **TBA's answers are cached at its edge.** Read Mon 2026-12-21: `cache-control: public,
  max-age=61, s-maxage=61`, `cf-cache-status: HIT`, a weak `etag`.

So the recording is fetched anew, once, by the recorder (`python -m rehearsal.record
--season 2026`): every path a full cycle and a partial cycle of 2026 ask
(`events/2026`, `districts/2026`, `district/{key}/teams` of each district,
`event/{key}/matches`, `…/rankings`, `…/alliances`, `…/teams/simple` of every 2026 event,
`teams/{page}` until an empty page), each answer stored byte for byte with its status
(a 404 recorded as a 404), and the time each answer took. About 1,500 requests.

### Its form

The rehearsal bucket holds `recordings/{season}/manifest.json` and one object per path,
`recordings/{season}/{path}.json`:

```json
{"season": 2026, "fetched_at": "2026-12-22T18:00:00Z", "recorder": "<release 12>",
 "answer_ms": [112, 98, ...],
 "paths": {"event/2026txhou/matches": {"status": 200, "sha256": "…"}, "...": {}}}
```

The full recording stays out of the repository (it is large, and it is TBA's data). The
suite reads a trimmed slice in `backend/tests/data/rehearsal/2026-03-21/`, in the same form,
made from the recording by `python -m rehearsal.record --trim` and listed in that folder's
README with the fetch date, as `tests/data/tba/` is.

## The stand-in

A Starlette application, `backend/rehearsal/stand_in/app.py`, run by `python -m
rehearsal.stand_in`. What it answers is decided by one pure function,
`timeline.answer(recording, path, at, disturbances) -> Answer`, so the HTTP service, the
contained rehearsal and the conductor's score watches all read the same decisions.

### What it serves at a moment

The moment is the rehearsal clock's time `t`. A match's **appearance** is the moment the
stand-in first serves its score: its `post_result_time`, moved by the disturbances below.

| Path | At `t` |
|---|---|
| `events/2026`, `districts/2026`, `district/{key}/teams`, `teams/{page}`, `event/{key}/teams/simple` | As recorded, all day |
| `event/{key}/matches` of an event that ended before the day | As recorded |
| `event/{key}/matches` of an event that starts after the day | `[]` |
| `event/{key}/matches` of an event in play | Every qualification match, with `score_breakdown` null, scores `-1`, `winning_alliance` `""`, `actual_time` and `post_result_time` null, until its appearance; then as recorded. A playoff match is absent until its listing time (below), then unscored the same way until its appearance |
| `event/{key}/rankings` | `null` before the event's first qualification appearance; then rankings rebuilt from the qualification matches that have appeared; from the last qualification appearance on, as recorded |
| `event/{key}/alliances` | `null` until the event's alliance time (below), then as recorded |

- **A playoff match's listing time**: the alliance time for the event's first playoff
  round; for a later match, the appearance of the match played just before it at the event.
- **An event's alliance time**: halfway between its last qualification appearance and the
  `actual_time` of its first playoff match. The whole list appears at once.
- **`predicted_time`** of a match not yet played is its recorded `actual_time`.
- **Rebuilt rankings** (`stand_in/ranks.py`) rank by the 2026 sort orders in TBA's order:
  ranking score (ranking points per match played), then average match points, average auto
  fuel points, average tower points, each from the appeared matches' breakdowns; records and
  `matches_played` count the same matches. A test compares the ranks rebuilt from all of an
  event's qualification matches with TBA's recorded final rankings, for every event of the
  slice; `make rehearsal-local` prints the same comparison for every event of the day.

### How it answers

- `GET /api/v3/{path}` with `X-TBA-Auth-Key` equal to its setting `STAND_IN_KEY`, else
  401 with TBA's body. A path the recording does not hold is answered 422
  `{"stand_in": "not recorded", "path": …}` and kept in the list `GET /_stand-in/unrecorded`:
  TBA's "no such thing" is only a recorded 404. The pipeline reads a 422 as unreadable (the
  failure `tba-unreadable`, its evidence kept), and the conductor reads the list after every
  tick and stops the run naming the path, instead of carrying on without it.
- `ETag: W/"<first 40 hex of SHA-256 of the body>"`; `If-None-Match` equal to it is 304
  with no body. For `event/{key}/teams/simple` the ETag is the first one the stand-in served
  for the path, whatever the body.
- `Cache-Control: public, max-age=61, s-maxage=61`. The body served at `t` is the one of
  `t − age`, the age drawn per path and per minute between 0 and 61 s from the seed.
- Each answer waits a time drawn from the recording's `answer_ms`, then any slow-hour wait.

### The disturbances

Set by `STAND_IN_DISTURBANCES`, a JSON value in the run's configuration, every draw from
its `seed`, so a run repeats exactly:

```json
{"seed": 20260321,
 "clump": {"from": "2026-03-21T17:00:00Z", "to": "2026-03-21T18:00:00Z", "release_every_s": 900},
 "slow": {"from": "2026-03-21T18:00:00Z", "to": "2026-03-21T19:00:00Z",
          "extra_ms_p50": 500, "extra_ms_p95": 3000, "no_answer_share": 0.002},
 "corrections": {"share": 0.01, "after_s": 600}}
```

- **The clump hour**: a score whose recorded appearance falls in it appears at the next
  multiple of `release_every_s` from the hour's start, together with every score held so
  far.
- **The slow hour**: each answer waits an extra time drawn from a log-normal with that
  median and 95th percentile; a share of answers is never sent, so the pipeline's 30 s
  time-out ends the read.
- **Corrections**: a share of scores, drawn across the whole day, first appear with the red
  alliance's score one point higher than recorded, and are served as recorded `after_s`
  later. That later moment is the correction's appearance.
- The `from` and `to` times are rehearsal-clock times. `make rehearsal` places the clump
  hour and the slow hour as the second and third of the real-pace hours.

### How it is kept true

The module's docstring keeps two lists, as `tests/fake_tba.py` does: **seen** (from the real
TBA, with the date and the evidence) and **believed**. The believed ones are the first
suspects when production disagrees.

| Behaviour | Seen or believed | Evidence |
|---|---|---|
| Final answers byte for byte, each with its status | Seen | The recording, its fetch date in the manifest |
| A score appears at its `post_result_time` | Seen that every 2026 match carries it; believed that TBA served the score from that moment | Read Mon 2026-12-21; DATA-REFRESH notes nothing contrary |
| Answer times | Seen in December, not on a match day | The recorder's `answer_ms` |
| Edge cache age up to 61 s | Seen header, Mon 2026-12-21; the age per path is believed | `cache-control`, `cf-cache-status` |
| Weak ETag that follows the body; 304 on a match | Believed | None |
| `teams/simple` ETag that stays when the body changes | Seen, 2026wvrox, 2026txdri1, 2026vagle2 | [backend/CLAUDE.md](../../../backend/CLAUDE.md), "TBA ETags are NOT content fingerprints" |
| `null` alliances during qualifications, HTTP 200; the whole list at once | Seen at an offseason event, Tue 2026-12-08 | `tests/data/tba/recordings/2026isios/` |
| Alliance time halfway; playoff listing one match ahead | Believed | None |
| Rebuilt rankings | Believed, checked against final ranks | The rank comparison test |
| Unscored match shape (`-1`, null breakdown, null times) | Seen | `matches-simple-20261208T011101.json` (the last match unscored) |
| Rosters, event list and team list fixed through the day | Believed | None; the recording holds today's rosters, and 2027 rookies in `teams/{page}` |
| Clumps, slowness, corrections | Believed: put in on purpose | The owner's page |

**A calibration run** (`make rehearsal-calibrate`) is done when the stand-in is extended or
evidence disagrees with it: it fetches a sample of 50 recorded paths from TBA again and
compares each with what the stand-in serves at the day's end (byte for byte), and records
TBA's answer times. The first live events of 2027 give the chance to see what is believed
today (ETag and edge cache behaviour while scores arrive, alliance and playoff timing): the
calibration then records one event's four paths every minute through a day, and the lists
are updated from it.

## The rehearsal clock

### The clock plan

The setting `CLOCK_PLAN`, read by `src/clock.py`, also read by the stand-in and the
conductor through the same module:

```json
{"start_wall": "2027-01-05T16:00:00Z",
 "segments": [
   {"from": "2026-03-21T12:30:00Z", "to": "2026-03-21T16:00:00Z", "rate": 3},
   {"from": "2026-03-21T16:00:00Z", "to": "2026-03-21T20:00:00Z", "rate": 1},
   {"from": "2026-03-21T20:00:00Z", "to": "2026-03-22T06:00:00Z", "rate": 3}]}
```

- Before `start_wall` the rehearsal clock holds at the first segment's `from`; from then it
  runs through the segments in turn, each at its `rate` (rehearsal seconds per wall
  second, an integer from 1 to 6); after the last segment it holds at its `to`.
  Segments are contiguous and in order; anything else is `BadSetting`, refused by
  `--check server`.
- **Real-pace hours**: the four consecutive whole hours of the day holding the most
  appearances, at rate 1. **Fast hours**: the rest of the day, at rate 3. The day runs from
  30 minutes before its first appearance to 15 minutes after its last. `make rehearsal`
  computes the plan from the recording; the 2026-03-21 day (1,572 matches over 571 minutes
  of scheduled times) then takes about six and a half hours of wall time.
- With `CLOCK_PLAN` unset (production) there is no rehearsal clock, and the calendar clock
  (below) is the wall clock.

### Which readings follow it

**The calendar clock** (`src/clock.py`) is what gives the pipeline the date it believes it
is: the rehearsal clock when `CLOCK_PLAN` is set, the wall clock when it is not. The
pipeline reads time for two purposes, and only one goes through the calendar clock:

- **Calendar readings** ask what moment of the season it is: which events are in play,
  whether an event has started, ended or settled, which matches are upcoming, the trailing
  window, the date of a location table, the stamps written into files. They read
  `clock.now()` (UTC, aware), `clock.now_ms()` or `clock.naive()` (UTC without zone, for the
  sites that read `datetime.now()` today on a machine whose zone is UTC).
- **Durations** ask how long something took or has waited: the send budget, the owed-rows
  bounds, the live copies' 15-minute bound, time-outs, retry waits, blob and sheet graces,
  failure record retention, Sentry's daily caps, the TBA cache's tier ages, the daily jobs'
  minutes (Cloud Scheduler's wall clock). They stay on the wall clock, because ticks come
  every five wall minutes and every bound is written in wall seconds.

A process clock faked for the whole process cannot stand in for this: Google's and R2's
signed requests, Sentry's timestamps and every duration would move with it.

## The rehearsal pipeline

### One image, settings only

The rehearsal pipeline is production's live image (the digest of the live revision of
`statbotics-api` when the run starts), with production's start command and production's
service flags (2 vCPU, 8 GiB, minimum 0 and maximum 2 instances, 3,600 s time-out). Only
settings differ:

| Setting | Production | Rehearsal |
|---|---|---|
| `PROD` | `True` | `True` |
| `RELEASE_COMMIT` | the release | the same release |
| `GCS_BUCKET` | `statbotics-staging-site` | `statbotics-rehearsal` |
| `R2_BUCKET`, `R2_PRIVATE_BUCKET` | `statbotics-site`, `statbotics-private` | `statbotics-rehearsal-site`, `statbotics-rehearsal-private` |
| `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY` | production's key | a key limited to the two rehearsal R2 buckets |
| `TBA_AUTH_KEY` | TBA's key | the stand-in's key, `STAND_IN_KEY` |
| `TBA_URL` (new tunable) | unset: `https://www.thebluealliance.com/api/v3/` | the stand-in's `https://…run.app/api/v3/` |
| `ROW_STORE_URL` | the test address | the rehearsal address |
| `ROW_STORE_NAME` (new tunable) | unset: `main` | `rehearsal` |
| `ROW_STORE_TOKEN` | the row store's token | the rehearsal row store's token |
| `BACKEND_URL` | its own `run.app` address | its own `run.app` address |
| `SENTRY_DSN` | the server project | the project `statbotics-rehearsal` |
| `CURRENT_SEASON` (new) | unset: the code's `CURR_YEAR` | `2026` |
| `CLOCK_PLAN` (new tunable) | unset: the wall clock | the run's plan |
| Service account | the default compute account | `statbotics-rehearsal`, which holds only the rehearsal bucket and the rehearsal secrets |

### The changes in production code

Each is a no-op at production's settings, and none names a rehearsal.

| Change | Where | Why production behaves the same |
|---|---|---|
| **The calendar clock.** New `src/clock.py`: `now()`, `now_ms()`, `naive()`, and `rehearsal_time(plan, wall)`, the plan's pure mapping. Every calendar reading in `backend/src` goes through it: today in `src/data/tba.py`, `src/data/wins.py`, `src/data/trailing.py`, `src/data/invariants_event.py`, `src/data/router.py` (`_probe_due_now`), `src/tba/read_tba.py`, `src/site/home.py`, `src/google/storage.py` (the Upcoming files' `now_s`, the cycle stamps), `src/google/trailing_publish.py`, `src/google/site_store.py` (the live set's windows), `src/db_duckdb/main.py` (the API's upcoming cut), `src/data/locations.py`, `src/data/main.py`. Duration readings stay on the wall clock, `site_store._now_ms` splitting into the live set's calendar reading and the 15-minute bound's wall reading | Many | With `CLOCK_PLAN` unset each function returns the same value as the call it replaces (`naive()` equals `datetime.now()` on a machine in UTC, as Cloud Run's and Cloudflare's are). A guard test lists every wall-clock call in `backend/src` and fails on one that is neither through `src/clock.py` nor on its named list of durations |
| **The current season.** `constants.CURR_YEAR = settings.current_season(2027)`: the setting `CURRENT_SEASON` when set (four digits, from 2002 to the code's value, else `BadSetting`), else the code's value, which season prep keeps editing in `constants.py` | `src/constants.py`, `src/settings.py` | Unset in production |
| **TBA's address.** `read_prefix = settings.tunable("TBA_URL")`, default TBA's address | `src/tba/main.py`, `src/settings.py` | Unset in production |
| **The row store's name.** `send.STORE = settings.tunable("ROW_STORE_NAME")`, default `main`, lowercase letters only; the tick's payment and the fill's `--store` read it | `src/row_store/send.py`, `src/data/router.py`, `src/row_store/fill.py` | Unset in production; the record keys stay `state/row_store/main/…` |
| **The API Worker chooses the row store by address** | `api-worker/src/` (below) | Production's addresses keep `main`; the cache key gains the store's name, which empties the cache once, as every publish does |

The rehearsal's own code (the recorder, the stand-in, the conductor, the starting data, the
contained harness) lives in `backend/rehearsal/`, outside `backend/src`. It ships inside the
image so that the rehearsal runs it from the same image, and production never runs it. A
guard test fails if anything in `backend/src` imports `rehearsal`.

### How it is started

The conductor sends the tick: `GET {pipeline}/v3/site/update_curr_year` every five wall
minutes, on the minute, with the user agent Cloud Scheduler sends, so the pipeline sees the
request production's scheduler sends. The rehearsal pipeline has no scheduler job and runs
no daily job: on Sat 2026-03-21 the four daily jobs (04:30 to 07:30 UTC) fall before the
day's first match. A tick's cycle runs as in production, as the pipeline's own background
call to its `BACKEND_URL`.

### The starting data

`make rehearsal` makes the season as it stood that morning in the pipeline's own way. The
clock is held at the day's start meanwhile:

1. **Past seasons** (`python -m rehearsal.setup copy`, a job under the account
   `statbotics-rehearsal-setup`, which may read production's bucket and write only the
   rehearsal bucket): copies from production's bucket every object a cycle of 2026 reads
   for the seasons before it (their tables and table indexes, `state/records/{year}`, the
   marker `state/records_all_time_started`), then writes a `manifest.json` holding those
   seasons' entries alone, with `trailing_year` null. It leaves out snapshots, the TBA
   cache, prepared files, the row store's records and every 2026 and 2027 object. A copy
   already made is kept; the step copies only what differs.
2. **The season that morning**: with no 2026 snapshot, the first tick finds the snapshot
   absent and starts a full cycle, which reads the whole season from the stand-in and
   writes the snapshot, the tables, the prepared files and its publish. The conductor sends
   a tick every 60 s until one answers `skipped` with no cycle running.
3. **The rehearsal row store**: `python -m src.row_store.fill --store rehearsal` (a job
   with the rehearsal pipeline's settings) brings it to the tables of every season and
   writes each last-sent record, so the store equals the tables before the first score. Its
   check prints `equal=yes` for every table; anything else stops the command.

The setup test runs step 1 against a fake production bucket and then a contained morning
cycle, and fails on any read of an object the copy left out.

## The rehearsal row store and its address

### The API Worker's change

- `wrangler.toml` declares a second custom domain, `api-rehearsal-statbotics.popcornpenguins.com`;
  `make ship` passes `REHEARSAL_ADDRESS` (in `ship.env`) as a variable, as it passes
  `TEST_ADDRESS`.
- `Address` gains `rehearsal`: a request whose host is `REHEARSAL_ADDRESS` and that carries
  no copy token. A request with the copy token is a copy or a forwarded request, never
  `rehearsal`.
- New `src/stores.ts`, the one place that ties an address to a row store:
  `storeFor(address)` is `rehearsal` for `rehearsal` and `main` for every other address;
  `publishAt(address)` gives the stores and the token the publish protocol accepts there:
  `main` and `replay` with `ROW_STORE_TOKEN` at `test`, `rehearsal` with
  `REHEARSAL_ROW_STORE_TOKEN` at `rehearsal`, nothing elsewhere.
- Every read of a store names `storeFor(address)` (`routes.ts`, `cache.ts`); the comparison
  read `sort_values.ts` stays at `test` with `main`.
- **The cache.** The key becomes `https://cache.statbotics.invalid/{store}/{in_force}{minute}{path}?{query}`,
  and the isolate holds the publish number in force, its in-force read and its reads in
  flight per store. Today's key has no store and no host, and the number is held per
  isolate, so without this change a rehearsal answer cached under a publish number that
  `main` also reaches would be served at production's addresses.
- The row store's timing headers are kept at `rehearsal` as at `test`. Request lines carry
  `address: rehearsal`; the `client-limits` line gains `address`. The rig's readers of the
  API Worker's lines (`make api-latency`, `make limits-table`, `make cutover-report`,
  `make copy-differences`) leave out address `rehearsal`.
- The Upcoming list (`/v3/site/upcoming_matches` with a filter) is chosen from the Worker's
  own clock, the wall clock, at every address; its answers at the rehearsal address are
  timed but not judged.

### How isolation is proven

- **By the API Worker's tests** (`api-worker/test/rehearsal/`): for each address and each
  public route, the row store object asked is `main` at `primary`, `legacy`, `test` and for
  a copy, and `rehearsal` only at `rehearsal`; the publish protocol at `test` refuses the
  store `rehearsal` (404) and the rehearsal token (401), and at `rehearsal` refuses `main` and
  `replay` (404) and production's token (401); two stores at the same publish number and
  path give two cache keys, and a publish in one moves only its own number.
- **By construction on the rehearsal's side**: the rehearsal pipeline, the stand-in and the
  conductor hold no production credential. Their account reads and writes only the
  rehearsal bucket and the secrets named `rehearsal-*`; the R2 key reaches only the two
  rehearsal R2 buckets; the row store token is accepted only at the rehearsal address for the
  store `rehearsal`.
- **By the isolation check** (`make rehearsal-isolation`, the first step of `make
  rehearsal`, a job under the account `statbotics-rehearsal`): with the rehearsal's
  credentials it asks for each forbidden write without making one, and stops the command
  unless each is refused: `testIamPermissions` for `storage.objects.create` on production's
  bucket (none granted); a conditional put to `statbotics-site` with an `If-Match` no object
  has (403, not 412); `GET /_row-store/main/meta` at the test address and at the rehearsal
  address with the rehearsal token (401 and 404).

## The client load

The conductor (`python -m rehearsal.conductor`) sends four kinds of request to
`https://{REHEARSAL_ADDRESS}`, from one Cloud Run job, at most 64 in flight:

| Kind | What | Rate |
|---|---|---|
| **Recorded traffic** | The busiest recorded day of the server's request log, the public API's requests in their order and spacing, each recorded client sent under its own user agent `<recorded user agent> statbotics-rehearsal/1 c=<client>`, so the Worker's limits count each client as the real one was counted. A request naming a season after 2026 is left out and counted | Five times the recorded rate, all day |
| **Written requests** | For each appearance, over the next ten minutes at random moments: the match, its event, each of its six teams' team event and matches at the event, the event's matches; for each event in play, every minute, the event and its team events; the templates are checked against `backend/tests/data/api_routes.json` | As the day unfolds, at the rehearsal clock's pace |
| **Bursts** | Every ten wall minutes in real-pace hours, one client sends 33 pages of 1,000 matches at once, the shape of the heaviest real client | As stated |
| **Score watches** | From each appearance, `GET /v3/match/{key}` every 15 s until the answer shows the appeared score (or the correction), at most 30 minutes | One watch a score |

**The recorded traffic** comes from the server's request log in Cloud Logging, kept 30 days
(the oldest entry on Mon 2026-12-21 was from Sat 2026-11-21). `python -m rehearsal.traffic
export` reads it once into `traffic/{first day}-{last day}.jsonl.gz` in the rehearsal bucket:
for each public API request its time, path and query, user agent and a client id, the
keyed hash of address and user agent. No address is kept. After the cutover the server no
longer sees public traffic, so the export is made before it.

### The observations

The conductor writes, under `runs/{run}/` in the rehearsal bucket, appended as it goes:

| File | One line per | Fields |
|---|---|---|
| `run.json` | run | day, release, pipeline host, plan, disturbances, traffic file, multiplier, real-pace hours |
| `ticks.jsonl` | tick | `wall`, `rehearsal`, `http`, `status`, `reason`, `seconds` |
| `requests.jsonl` | request | `wall`, `kind`, `size` (`ordinary`, `bulk`), `path`, `client`, `status`, `seconds`, `cached` (no row store headers) |
| `scores.jsonl` | appearance | `match`, `correction`, `appeared_wall`, `appeared_rehearsal`, `visible_wall` or null, `polls` |
| `commits.jsonl` | publish committed | `in_force`, `committed_at`, `seen_wall`, read from `/_row-store/rehearsal/meta` every 5 s |

## The report

`make rehearsal-report RUN=<run>` (`python -m rehearsal.report`) reads the observations,
the rehearsal pipeline's run lines from the Sentry project `statbotics-rehearsal` (each
run's finish line: source, start, `duration_s`, `outcome`, `note_kinds`,
`row_store_send_s`, `row_store_owed`), and the output of the row store comparison
(`python -m src.row_store.fill --store rehearsal --check-only`, run by the command as the
run's last step). The judging is a pure function of those three inputs.

| Pass rule | Judged on | Passes when |
|---|---|---|
| 1. Every publish ends before the next is due | Real-pace hours: ticks and current-season cycle finish lines | No tick answered `pipeline-busy`, and every cycle a tick started finished before the next tick |
| 2. Answers inside the targets while publishes write | Real-pace hours: requests that overlap a send window, a cycle's `[finish − row_store_send_s, finish]` | 99th percentile at most 2 s for `ordinary`, 5 s for `bulk`, each over at least 200 requests |
| 3. A new score visible within six minutes | Real-pace hours: every appearance | `visible_wall − appeared_wall` at most 360 s for each |
| 4. The row store equals the pipeline's tables | The comparison at the end | `equal=yes` for every table of every season |

- **The reported figure**: the publishes whose finish line names `row-store-behind` (owed
  rows left), real-pace hours and the whole day apart, with the owed rows of each, and for
  each score that appeared before such a publish and became visible after a later one, how
  late it was. In phase 4, with no send budget, the figure counts the publishes whose send
  had not ended when the next tick came.
- **A rule with too little evidence fails, and says why**: fewer than 200 requests of a size
  in send windows, a tick without its finish line, a score whose watch ended at 30 minutes,
  a run line Sentry did not keep, a comparison that did not run. Nothing is judged from
  what is missing.
- Each verdict is also printed per kind of hour (calm, clump, slow), so a failure that
  only the slow hour makes is seen as such. Times are printed in Pacific time, rehearsal
  times as `Sat 03-21 08:00 PT`, wall times with their weekday and date.

```
rehearsal 2026-03-21 run=20270105T1600Z release=ecd2c474a1b2 pipeline=google
real-pace hours Sat 03-21 08:00-12:00 PT (wall Tue 01-05 09:10-13:10 PT)
rule 1 publishes end before the next is due: pass ticks=48 busy=0 cycles=47 longest=212 s
rule 2 answers inside targets while publishes write: pass ordinary p99=0.84 s n=2310, bulk p99=1.92 s n=414
rule 3 new score visible within 6 min: fail scores=842 late=3 worst=7 min 12 s (2026mibel_qm61, slow hour)
rule 4 row store equals the pipeline's tables: pass tables=126 equal=126
figure owed rows: publishes leaving owed rows 4 (real-pace 2), scores late by them 37, latest 11 min 02 s
rehearsal: fail (rule 3)
```

The exit status is 1 unless all four pass.

## The contained rehearsal

`backend/rehearsal/contained.py` runs the whole rehearsal in one process, and
`backend/tests/test_rehearsal_contained.py` runs it on the slice:

- The stand-in's application, mounted on `src.tba.main.session` through a `requests`
  transport, so `_get_tba` and everything above it run as in production.
- The pipeline's routes through the FastAPI application: the conductor's ticks, and the
  pipeline's own background calls to `BACKEND_URL` routed to the same application.
- `tests/fake_gcs.py` for Google's storage, `site_store.FAKE` and `PRIVATE_FAKE` for R2,
  `tests/fake_row_store.py` for the row store, with the name `rehearsal`; the conftest
  already refuses any outside reach.
- The rehearsal clock moved by the test: the plan's `start_wall` is set against a test wall
  clock that the harness advances five minutes a tick, and a stand-in wait advances it too.
  Durations stay on real time and are not judged.
- A transport-level score watch on the fake row store: a score is visible when the row
  store's committed match row holds it; the contained rule 3 allows one publish period,
  300 s, the cache's minute being the API Worker's.

The suite test runs the slice once (a module fixture): the morning full cycle, a stretch
at rate 1, a clump, a slow stretch with one unanswered read, a correction and the end, and
then asserts in separate tests: contained rules 3 and 4; every appearance reaches the row
store; a tick with no appearance since the last sends no row; the stand-in calls of each tick
equal one `events/2026` read plus three per event in play plus what each changed event's cycle
reads; every path the pipeline asked is recorded; the run's upserts per scored match.

`make rehearsal-local DAY=2026-03-21` runs the same harness on the whole recording and the
copied past seasons, fetched read-only to a local folder, and prints per publish the
appearances it held, upserts, deletes, rows a scored match, stand-in calls, prepared files
written and R2 calls, then the rank comparison for every event of the day. It is the
measurement held against the design figures before any run on the real service: about
1,170 upserts a scored match (the replay measured 1,174 on this day), and the stand-in calls
of each tick by the formula above.

## The command

`make rehearsal DAY=2026-03-21 [PIPELINE=google|cloudflare]`, from
`docs/superpowers/rig/deploy`, reading `rehearsal.env` beside `ship.env` (names, addresses,
multiplier, the traffic file; no secret):

1. Checks: the recording and the traffic file exist; the rehearsal secrets exist; the
   release live in production holds `backend/rehearsal` and the five changes.
2. `make rehearsal-isolation`; any forbidden write not refused stops here.
3. Computes the plan and the disturbances from the recording, with `start_wall` 20 minutes
   ahead.
4. Deploys the stand-in and the rehearsal pipeline (production's live image digest, the
   settings above), and creates the conductor's job.
5. The starting data (above).
6. Runs the conductor's job until the plan ends: three ticks past the last appearance, the
   15 minutes in which a live season's owed rows must be paid.
7. The row store comparison, then the report. The stand-in and the rehearsal pipeline are
   scaled to zero; the buckets and the rehearsal row store stay for the next run.

### After phase 4

`PIPELINE=cloudflare` deploys the rehearsal pipeline as a second Cloudflare Container of
the same image with the same settings (its own store then being the R2 rehearsal bucket
phase 4's storage interface names), and points the conductor's tick at that container's
gate. The recording, the stand-in, the clock plan, the rehearsal address, the client load,
the observations, the comparison and the report do not change. The stand-in stays a
Cloud Run service until Google is removed; it is a plain container and runs as a
Cloudflare Container the same way. A week 1 day is the same command with its `DAY`: the
real pipeline starts the day from week 1's placeholder averages as production did, which the
replay could not.

## What a run costs

Estimated for one run of 2026-03-21, about seven hours from setup to report:

| Item | Basis | Estimate |
|---|---|---|
| The rehearsal pipeline, 2 vCPU and 8 GiB | Google's list prices in us-central1 ($0.000024 a vCPU-second, $0.0000025 a GiB-second), billed while busy; at most seven hours busy | at most $2.00 |
| The stand-in (1 vCPU, 2 GiB, one instance) and the conductor's job (2 vCPU, 2 GiB) | The same prices, seven hours each | about $2.60 |
| Rows written to the rehearsal row store | 1,572 scored matches × 1,174 upserts × 4.2 rows written an upsert (the replay: 680,755 written for 162,046), plus the morning's season, about 7.9 million; $1 a million past the 50 million a month the plan includes | $0 to $8 |
| The first run's fill of the past seasons | About 0.7 million rows of earlier seasons × 4.2; later runs write only what differs | $0 to $3, once |
| API Worker and row store requests | About 0.3 million requests; the Workers plan includes 10 million a month | $0 |
| R2 writes of prepared files | About 150 cycles × 500 files at $4.50 a million | about $0.35 |

So $5 to $13 a run, and $16 for the first. The list prices are not read from the bill; the
first run's figures replace these.

## How it fails

- **It cannot write to production.** No credential it holds can (section "How isolation
  is proven"), and the isolation check proves that at every run before anything starts.
- **It stops and says why rather than going on reduced.** A path the recording lacks is a
  failure at that path; a starting data comparison that is not equal stops the command; a
  part that cannot start (a missing secret, a setting refused by `--check server`, the
  stand-in not answering its health read) stops the command naming it; the conductor
  stops when the pipeline's gate answers 5xx three ticks running, writing why to
  `run.json`; the report fails a rule it cannot judge. None of these is retried into a
  pass.
- **It is repeatable.** The plan, the disturbances and every draw come from the run's
  configuration and seed; the recording and the traffic file are fixed objects; the
  starting data is made the same way each run.

## What it does not show

Beyond the owner's list (what real clients ask on a match day, TBA's real behaviour beyond
the disturbances, week 1 until it is pointed at a week 1 day):

- The rosters, event list and team list of that morning: the stand-in serves today's.
- Alliance selection and playoff listing as they really happened: the stand-in's rule.
- The Upcoming list's contents at the rehearsal address, chosen by the Worker's wall
  clock.
- Cloud Scheduler's own timing: the conductor sends the tick.
- Clients from many places: the load comes from one Google region, one address.
- The pages: prepared files are written, and their writing counts in every publish, but
  no page reads them.
- The daily jobs, which fall outside the day's matches.
- A 2027 match day: the run uses this release's code with 2026 as the current season, so
  2027's game breakdown, written after kickoff, is not run.

## Differences from the code as built and from earlier plans

- `constants.CURR_YEAR` becomes a setting with the code's value as its value when unset;
  season prep still edits `src/constants.py`.
- The API Worker's cache key gains the store's name.
- `fill.py`'s `--store` takes its default from `ROW_STORE_NAME` and accepts `rehearsal`.
- The owner's page counts the rehearsal's real-pace hours as its judged hours and calls the
  rest "faster"; this design fixes them as the four densest hours at rate 1 and the rest at
  rate 3, and puts the clump hour and the slow hour inside the real-pace hours.
- The owner's page asks first for a page of findings on whether owed rows can keep
  falling behind on a busy day. It does not exist yet; the plan puts it before the
  build's runs on the real service.

## Open for the owner

None. The choices this design makes (the four densest hours at real pace, rate 3 for the
rest, five times the recorded traffic, the disturbances' values and placement) are test
design within the owner's page, each stated above where the owner can change it in
`rehearsal.env` or the run's configuration. Two steps need the owner's hands, not a
decision; they are listed in the plan: creating the R2 key limited to the rehearsal buckets
in Cloudflare's dashboard, and the owed-rows findings page the owner asked for first.

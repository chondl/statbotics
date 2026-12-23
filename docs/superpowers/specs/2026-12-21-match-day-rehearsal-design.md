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

In this document "the rehearsal" always means the match-day rehearsal. The rollover
rehearsal (`backend/tests/test_rollover_rehearsal.py`) is another thing; to keep them apart,
every file, target and resource of the match-day rehearsal is named `matchday`.

## In short

- The rehearsal runs production's own image, under settings only, against a stand-in for
  The Blue Alliance that serves a recording of the 2026 season as it stood at each moment
  of Sat 2026-03-21. It writes to its own buckets and to its own row store, answered by a
  second Worker script built from the same commit as the API Worker, on its own address.
  Requests are sent through Cloudflare to that address, and one command prints a verdict
  for each pass rule.
- What the record holds decides what the stand-in can show. TBA still answers every 2026
  match with the time it was played and the time its result was posted, so every score can
  appear at its recorded time. Rankings as they changed are rebuilt from the scored matches
  and checked against TBA's final rankings. Alliances and the playoff schedule appear by a
  stated rule. The pipeline's stores kept none of TBA's 2026 answers, so the recording is
  fetched from TBA anew.
- Production code changes in five small places, each inert at production's settings: one
  calendar clock, the current season, TBA's address, the API Worker's cache key, which
  gains the Worker script's name, and the isolation guards, which keep a process given the
  rehearsal's settings to the rehearsal's own buckets, row store and Sentry project.
- The rehearsal uses R2 access that already exists: the account's R2 key, derived from the
  rig's Cloudflare token, the key production's pipeline holds (the owner's decision of Tue
  2026-12-22). That key reaches every R2 bucket, so isolation from production's R2 buckets
  rests on the isolation guards and their tests, and the isolation check drives the guards
  of the release live in production at every run.
- Every run starts from the same state: its buckets are emptied but for the copied past
  seasons, and its row store is brought to the tables, before the morning is built.
- The whole rehearsal also runs contained, in the backend suite and as a local command:
  the stand-in, the real pipeline code, fake buckets, a fake row store, and a clock the test
  moves. That shows the rehearsal runs correctly and holds its volume figures (rows a
  publish, calls a tick). Every timing the pass rules are judged on comes from the run on
  the real infrastructure, never from a local run.
- A run is estimated at $5 to $13, almost all of it rows written to the rehearsal row
  store. Two choices about how rule 3 and the disturbances count are left for the owner
  (section "Open for the owner"); no step needs the owner's hands.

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
    pipe -->|"publish"| wk["The rehearsal Worker<br/>at the rehearsal address"]
    wk --> store[("The rehearsal<br/>row store")]
    cond -->|"the client load"| cache["Cloudflare's cache"]
    cache --> wk
    cond --> obs[("Observations")]
    obs --> report["The report"]
```

| Part | What it is | Where it runs |
|---|---|---|
| **The recording** | TBA's answers for every path the pipeline asks for the 2026 season, fetched once, with the date they were fetched and TBA's measured answer times | The inputs bucket; a trimmed slice in `backend/tests/data/matchday/2026-03-21/` |
| **The recorded traffic** | The server's public API requests over 30 days, each with its time and an anonymous client id | The inputs bucket |
| **The stand-in** | An HTTP service answering TBA's read API from the recording as the 2026 season stood at the rehearsal clock's time, with the disturbances | Cloud Run service `statbotics-matchday-tba`, from production's image |
| **The clock plan** | The setting `CLOCK_PLAN`: how the wall clock maps to the rehearsal clock | A setting of the stand-in, the rehearsal pipeline and the conductor |
| **The rehearsal pipeline** | Production's image with rehearsal settings: production's code, size and start | Cloud Run service `statbotics-matchday` (in phase 4, a Cloudflare Container) |
| **The rehearsal buckets** | The rehearsal bucket (Google, the pipeline's own store) and the rehearsal site and private buckets (R2: prepared files, failure records), emptied at every run | Google `statbotics-matchday`; R2 `statbotics-matchday-site`, `statbotics-matchday-private` |
| **The inputs bucket** | The recording, the recorded traffic and every run's observations, never emptied and never written by the rehearsal pipeline | Google `statbotics-matchday-inputs` |
| **The rehearsal Worker** | The Worker script `statbotics-api-worker-matchday`, built by `make ship` from the API Worker's source at the same commit, with its own Durable Object namespaces, its own token and its own Sentry project | Cloudflare, at the rehearsal address `api-matchday-statbotics.popcornpenguins.com` |
| **The rehearsal row store** | The object `main` of the rehearsal Worker's own row store namespace | Cloudflare |
| **The conductor** | Starts the ticks, sends the client load, watches each new score until the API shows it, and writes the observations | Cloud Run job `statbotics-matchday-run`, from production's image |
| **The report** | Reads the observations, the rehearsal pipeline's run lines and the row store comparison, and prints each pass rule's verdict and the reported figure | The rig, `make matchday-report` |
| **The contained rehearsal** | The same parts in one process with fakes for every outside system and a moved clock | The backend suite, and `make matchday-local` for the whole day |
| **The command** | `make matchday DAY=2026-03-21`: checks, empties, deploys, makes the starting data, runs the day, prints the report | The rig |

## New names

| Name | What it names | Form |
|---|---|---|
| A run | One rehearsal from empty state to report | `{day}-{wall start}`, e.g. `2026-03-21-20270105T1600Z` |
| A client id | One recorded client, in the recorded traffic | 12 hex of HMAC-SHA-256 over address and user agent, with a key made for one export and discarded |
| The rehearsal's user agent | Every request the conductor sends | `statbotics-matchday/1 kind=<kind> c=<client>`, `kind` one of `recorded`, `written`, `burst`, `watch`, `tick` (the tick also sends Cloud Scheduler's user agent, below) |
| `WORKER_NAME` | The API Worker's variable naming its own script, part of every cache key | `statbotics-api-worker`, `statbotics-api-worker-matchday` |
| `MATCHDAY_ADDRESS` | The rehearsal address, in `ship.env`, the one place it is written | `api-matchday-statbotics.popcornpenguins.com` |
| The Sentry project `statbotics-matchday` | Errors and lines of the rehearsal pipeline and the rehearsal Worker | Made by `make sentry-setup` |
| The accounts `statbotics-matchday`, `statbotics-matchday-setup` | The running parts; the starting data's copy and emptying | Google service accounts |
| The secrets `matchday-*` | The stand-in's key, the rehearsal Worker's row store token, the R2 pair | Google's secret store |

## The recording

### What record of the day exists

- **The pipeline kept none of TBA's 2026 answers.** Its TBA cache in Google's storage
  holds one archive per season; the 2026 archive (`tba-cache/2026.tar.gz`, 42,772 bytes on
  Mon 2026-12-21) holds `events/2026` alone, because full cycles read matches, rankings and
  alliances without the pickle cache. The pipeline's tables hold the final values and
  `Match.time`, the scheduled time.
- **TBA still has the day.** Its answer for an event's matches carries, for every match,
  `time` (scheduled), `actual_time` (played) and `post_result_time` (result posted), with the
  final scores and breakdowns. Read Mon 2026-12-21 for `event/2026txhou/matches`: 75 matches,
  none without `actual_time` or `post_result_time`, 30 played on Sat 2026-03-21; a result was
  posted 180 to 450 s after the match was played (median 197 s). At
  `event/2026cancmp/matches` (recorded Thu 2026-12-10): 136 matches, 178 to 561 s, median
  189 s.
- **TBA's final rankings carry enough to check rebuilt ones.** `event/2026txhou/rankings`
  gives each team's rank, record, matches played and the sort orders "Ranking Score",
  "Avg Match", "Avg Auto Fuel", "Avg Tower", each of which follows from the scored
  qualification matches and their breakdowns.
- **TBA's answers are cached at its edge.** Read Mon 2026-12-21: `cache-control: public,
  max-age=61, s-maxage=61`, `cf-cache-status: HIT`, a weak `etag`.

The recorder (`python -m matchday.record --season 2026`) fetches every path a full cycle
and a partial cycle of 2026 ask (`events/2026`, `districts/2026`, `district/{key}/teams`
of each district, `event/{key}/matches`, `…/rankings`, `…/alliances`, `…/teams/simple` of
every 2026 event, `teams/{page}` until an empty page), each answer stored byte for byte with
its status (a 404 recorded as a 404), and the time each answer took: about 1,500 requests.

### Its form

The inputs bucket holds `recordings/{season}/manifest.json` and one object per path,
`recordings/{season}/{path}.json`:

```json
{"season": 2026, "fetched_at": "2026-12-22T18:00:00Z", "recorder": "<release 12>",
 "answer_ms": [112, 98, ...],
 "paths": {"event/2026txhou/matches": {"status": 200, "sha256": "…"}, "...": {}}}
```

The full recording stays out of the repository (it is large, and it is TBA's data). The
suite reads a trimmed slice in `backend/tests/data/matchday/2026-03-21/`, in the same form,
made by `python -m matchday.record --trim` and listed in that folder's README with the fetch
date, as `tests/data/tba/` is.

### The day

A match is of the day when its scheduled time falls on 2026-03-21 in its event's time zone
(UTC for an event with none), the rule by which the replay counts the day's 1,572 matches.
The day's window runs from 30 minutes before its first appearance to 15 minutes after its
last, in UTC, read from the recording and printed by every run; `make matchday-local`
prints the day's match count beside the pipeline tables' 1,572.

## The recorded traffic

The server's request log in Cloud Logging is kept 30 days (on Mon 2026-12-21 its oldest
entry was from Sat 2026-11-21) and is the only record of what clients ask. A request line
holds the time, method, address and query, status, latency, size, the client's address, its
user agent and the referrer. The export (`python -m matchday.traffic export`) keeps the
time, method, path and query, status and latency of each public API request (pipeline paths
and the server's own calls left out) and replaces address and user agent by the client id.
No address, user agent or referrer is kept; the key of the client id is made in memory for
the export and discarded, so no id can be turned back. The export is written to
`traffic/{first day}-{last day}.jsonl.gz` in the inputs bucket, never to the repository.

## The stand-in

A Starlette application, `backend/matchday/stand_in/app.py`, run by `python -m
matchday.stand_in`. What it answers is decided by one pure function,
`timeline.answer(recording, path, at, disturbances) -> Answer`, so the HTTP service, the
contained rehearsal and the conductor's score watches read the same decisions.

### What it serves at a moment

The moment is the rehearsal clock's time `t`. A match's **appearance** is its
`post_result_time` moved by the disturbances below: the earliest moment any reader asking
afresh could see the score. The edge age (below) can delay what a given read sees by up to
61 s more; rule 3 counts from the appearance, so that delay is inside what it measures.

| Path | At `t` |
|---|---|
| `events/2026`, `districts/2026`, `district/{key}/teams`, `teams/{page}`, `event/{key}/teams/simple` | As recorded, all day |
| `event/{key}/matches` of an event that ended before the day | As recorded |
| `event/{key}/matches` of an event that starts after the day | `[]` |
| `event/{key}/matches` of an event in play | Every qualification match, with `score_breakdown` null, scores `-1`, `winning_alliance` `""` and `post_result_time` null until its appearance, and `actual_time` null until the match was played (its recorded `actual_time`); then as recorded. A playoff match is absent until its listing time (below), then unscored the same way until its appearance |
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
  `matches_played` count the same matches.

### How it answers

- `GET /api/v3/{path}` with `X-TBA-Auth-Key` equal to its setting `STAND_IN_KEY`, else 401
  with TBA's body. A path the recording does not hold is answered 422 `{"stand_in": "not
  recorded", "path": …}` and kept in the list `GET /_stand-in/unrecorded`: TBA's "no such
  thing" is only a recorded 404. The pipeline reads a 422 as unreadable (the failure
  `tba-unreadable`, its evidence kept), and the conductor reads the list after every tick,
  the morning's included, and stops naming the path: the run's start deploys the stand-in
  again, which forgets the list, so the morning's paths are read before it.
- `ETag: W/"<first 40 hex of SHA-256 of the body>"`; `If-None-Match` equal to it is 304
  with no body. For `event/{key}/teams/simple` the ETag is the first one the stand-in served
  for the path, whatever the body.
- `Cache-Control: public, max-age=61, s-maxage=61`. The body served at `t` is the one of
  `t − age`, the age drawn per path and per minute between 0 and 61 s from the seed.
- Each answer waits a time drawn from the recording's `answer_ms`, then any slow-hour wait.
- `GET /_stand-in/health` answers 200 once the recording is open.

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

- **The clump hour**: a score whose appearance falls in it appears at the next multiple of
  `release_every_s` from the hour's start, together with every score held so far.
- **The slow hour**: each answer waits an extra time drawn from a log-normal with that
  median and 95th percentile; a share of answers is never sent, so the pipeline's 30 s
  time-out ends the read. Before the first run on the real infrastructure, the build reads
  production's run lines of the last 30 days (`tba_fault`, `tba_429`, the time-out lines)
  and writes the share of TBA reads that failed beside these values in the run's
  configuration.
- **Corrections**: a share of scores, drawn across the whole day, first appear with the red
  score one point higher than recorded, and are served as recorded `after_s` later. That
  later moment is the correction's appearance.
- The `from` and `to` times are rehearsal-clock times; `make matchday` places the clump hour
  and the slow hour as the second and third of the real-pace hours (see "Open for the
  owner", choice 2).

### How it is kept true

The module's docstring keeps two lists, as `tests/fake_tba.py` does: **seen** (from the real
TBA, with the date and the evidence) and **believed**. The believed ones are the first
suspects when production disagrees.

| Behaviour | Seen or believed | Evidence |
|---|---|---|
| Final answers byte for byte, each with its status | Seen | The recording, its fetch date in the manifest |
| A score appears at its `post_result_time` | Seen that every 2026 match carries it; believed that TBA served the score from that moment | Read Mon 2026-12-21 |
| Answer times | Seen in December, not on a match day | The recorder's `answer_ms` |
| Edge cache age up to 61 s | Seen header, Mon 2026-12-21; the age per path is believed | `cache-control`, `cf-cache-status` |
| 304 to a matching `If-None-Match` | Seen | Production's run lines count `tba_304` every day |
| A weak ETag that follows the body on matches, rankings and alliances | Believed | None |
| `teams/simple` ETag that stays when the body changes | Seen, 2026wvrox, 2026txdri1, 2026vagle2 | [backend/CLAUDE.md](../../../backend/CLAUDE.md), "TBA ETags are NOT content fingerprints" |
| `null` alliances during qualifications, HTTP 200; the whole list at once | Seen at an offseason event, Tue 2026-12-08 | `tests/data/tba/recordings/2026isios/` |
| Alliance time halfway; playoff listing one match ahead | Believed | None |
| Rebuilt rankings | Believed, checked against final ranks | The rank comparison test |
| Unscored match shape (`-1`, null breakdown, null `post_result_time`; `actual_time` once played) | Seen in the simple form, Tue 2026-12-08; believed the same in the full form | `matches-simple-20261208T011101.json` (the last match played and unscored) |
| 17 offseason events after March hold 500 scored matches with no `post_result_time` | Seen in the recording, Mon 2026-12-21; when TBA first showed those scores is in no record, so the stand-in refuses to place them and a rehearsal of such a day stops naming the match | The recording |
| Rosters, event list and team list fixed through the day | Believed | None; the recording holds today's rosters, and 2027 rookies in `teams/{page}` |
| Clumps, slowness, corrections | Believed: put in on purpose | The owner's page; the slow hour beside production's TBA failure share |

**A calibration run** (`make matchday-calibrate`) is done when the stand-in is extended or
evidence disagrees with it: it fetches a sample of 50 recorded paths from TBA again,
compares each with what the stand-in serves after the day (byte for byte), and records TBA's
answer times.

## The rehearsal clock

### The clock plan

The setting `CLOCK_PLAN`, read by `src/clock.py`, which the stand-in and the conductor also
read:

```json
{"start_wall": "2027-01-05T16:00:00Z",
 "segments": [
   {"from": "2026-03-21T13:30:00Z", "to": "2026-03-21T16:00:00Z", "rate": 3},
   {"from": "2026-03-21T16:00:00Z", "to": "2026-03-21T20:00:00Z", "rate": 1},
   {"from": "2026-03-21T20:00:00Z", "to": "2026-03-22T04:15:00Z", "rate": 3}]}
```

- Before `start_wall` the rehearsal clock holds at the first segment's `from`; from then it
  runs through the segments in turn, each at its `rate` (rehearsal seconds per wall second,
  an integer from 1 to 6); after the last segment it holds at its `to`. Segments are
  contiguous and in order; anything else is `BadSetting`, refused by `--check server`.
- The segments cover the day's window. **Real-pace hours**: the four consecutive whole hours
  of the window holding the most appearances, at rate 1. **Fast hours**: the rest of the
  window, at rate 3. `make matchday` computes the plan from the recording.
- With `CLOCK_PLAN` unset (production) there is no rehearsal clock, and the calendar clock
  (below) is the wall clock.

### Which readings follow it

**The calendar clock** (`src/clock.py`) gives the pipeline the date it believes it is: the
rehearsal clock when `CLOCK_PLAN` is set, the wall clock when it is not. The pipeline reads
time for two purposes, and only one goes through the calendar clock:

- **Calendar readings** ask what moment of the season it is: which events are in play,
  whether an event has started, ended or settled, which matches are upcoming, the trailing
  window, the date of a location table, the stamps written into files, and the daily jobs'
  minutes (the scheduler's clock, which in the rehearsal is the conductor's rehearsal
  clock). They read `clock.now()` (UTC, aware), `clock.now_ms()` or `clock.naive()` (UTC
  without zone, for sites that read `datetime.now()` on a machine whose zone is UTC).
- **Durations** ask how long something took or has waited: the send budget, the owed-rows
  bounds, the live copies' 15-minute bound, time-outs, retry waits, blob and sheet graces,
  failure record retention and its clock (`failures.now`), Sentry's daily caps, the TBA
  cache's tier ages, the evidence's day key. They stay on the wall clock, because ticks come
  every five wall minutes and every bound is written in wall seconds.

A reading made through a function that returns the wall time (`failures.now`, the wall half
of `site_store`'s clock) is classified at its call, not at the function: the settled check in
`src/data/tba.py`, today through `failures.now`, is a calendar reading.

A process clock faked for the whole process cannot stand in for this: Google's and R2's
signed requests, Sentry's timestamps and every duration would move with it.

## The rehearsal pipeline

### One image, settings only

The rehearsal pipeline is production's live image (the digest of the live revision of
`statbotics-api` when the run starts), with production's start command and production's
service flags (2 vCPU, 8 GiB, minimum 0 and maximum 2 instances, 3,600 s time-out). Its
settings are the live revision's, every one, except these:

| Setting | Production | Rehearsal |
|---|---|---|
| `GCS_BUCKET` | `statbotics-staging-site` | `statbotics-matchday` |
| `R2_BUCKET`, `R2_PRIVATE_BUCKET` | `statbotics-site`, `statbotics-private` | `statbotics-matchday-site`, `statbotics-matchday-private` |
| `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY` | the account's key, derived from the rig's Cloudflare token (`r2-access-key-id`, `r2-secret-access-key`) | the same key, derived from the same token by `deploy.sh matchday-secrets` and held as the rehearsal's own secrets `matchday-r2-access-key-id`, `matchday-r2-secret-access-key`; it reaches every R2 bucket, so the isolation guards keep the rehearsal to its own ("How isolation is proven") |
| `TBA_AUTH_KEY` | TBA's key | the stand-in's key |
| `TBA_URL` (new tunable) | unset: `https://www.thebluealliance.com/api/v3/` | the stand-in's `https://…run.app/api/v3/` |
| `ROW_STORE_URL` | the test address | the rehearsal address |
| `ROW_STORE_TOKEN` | the API Worker's token | the rehearsal Worker's token |
| `BACKEND_URL` | its own `run.app` address | its own `run.app` address |
| `SENTRY_DSN` | the server project | the project `statbotics-matchday` |
| `CURRENT_SEASON` (new) | unset: the code's `CURR_YEAR` | `2026` |
| `CLOCK_PLAN` (new tunable) | unset: the wall clock | the run's plan |
| `ROW_STORE_SEND_BUDGET_S` | the routing switch's: 15 s while the server answers API clients, 30 s once the API Worker does | 30 s, `ship.env`'s `ROW_STORE_SEND_BUDGET_S_API_WORKER`: the rehearsal pipeline answers no client itself, as production's will not once the API Worker answers |
| Service account | the default compute account | `statbotics-matchday` |

So `PROD`, `RELEASE_COMMIT`, the send's batch and pause (`ROW_STORE_BATCH_ROWS`,
`ROW_STORE_PAUSE_S`) and every other tunable the roll sets are production's values.

### The changes in production code

Each is a no-op at production's settings. Only the isolation guards name the rehearsal: they
read the rehearsal's names file `backend/matchday/matchday.env` as data, never importing the
rehearsal's code, and only in a process given a rehearsal setting.

| Change | Where | Why production behaves the same |
|---|---|---|
| **The calendar clock.** New `src/clock.py`: `now()`, `now_ms()`, `naive()`, `rehearsal_time(plan, wall)` and `wall_time(plan, rehearsal)`. Every calendar reading in `backend/src` goes through it: in `src/data/tba.py` (the settled check included), `src/data/wins.py`, `src/data/trailing.py`, `src/data/invariants_event.py`, `src/data/router.py` (`_probe_due_now`, `_utc_now`), `src/tba/read_tba.py`, `src/site/home.py`, `src/google/storage.py` (the Upcoming files' `now_s`, the cycle stamps), `src/google/trailing_publish.py`, `src/google/site_store.py` (the live set's windows), `src/db_duckdb/main.py` (the API's upcoming cut), `src/data/locations.py`, `src/data/main.py`. `site_store`'s clock splits into the live set's calendar reading and the 15-minute bound's wall reading | Many | With `CLOCK_PLAN` unset each function returns the value of the call it replaces (`naive()` equals `datetime.now()` on a machine in UTC, as Cloud Run's and Cloudflare's are). A guard test lists every wall-clock call in `backend/src`, and every call of a function on its list of wall-time functions, and fails on one not classified |
| **The current season.** `constants.CURR_YEAR = settings.current_season(2027)`: the setting `CURRENT_SEASON` when set (four digits, from 2002 to the code's value, else `BadSetting`), else the code's value, which season prep keeps editing in `constants.py` | `src/constants.py`, `src/settings.py` | Unset in production |
| **TBA's address.** `read_prefix = settings.tunable("TBA_URL")`, default TBA's address | `src/tba/main.py`, `src/settings.py` | Unset in production |
| **The cache key carries the Worker script's name.** `https://cache.statbotics.invalid/{WORKER_NAME}/{in_force}{minute}{path}?{query}`; `WORKER_NAME` is a variable `make ship` passes, read with no default | `api-worker/src/cache.ts`, `types.ts` | Production's script names itself; its keys change once at the ship, as at every publish |
| **The isolation guards.** A process given any of `CLOCK_PLAN`, `CURRENT_SEASON` or `TBA_URL` is a rehearsal process. The settings guard (`settings.rehearsal_problems`): in production mode such a process given a `GCS_BUCKET`, `R2_BUCKET`, `R2_PRIVATE_BUCKET`, `ROW_STORE_URL` or `SENTRY_DSN` (by its project) that is not the rehearsal's own, as `matchday.env` names it, does not start: `--check` refuses it before the server starts and the import of `src.constants`, which every pipeline process makes, raises naming the setting. The R2 guard (`settings.rehearsal_r2_bucket`): `site_store.R2Mirror`, the one place any process opens an R2 bucket, refuses any bucket but `statbotics-matchday-site` and `statbotics-matchday-private` before its client is made, and its bucket cannot change after | `src/settings.py`, `src/constants.py`, `src/google/site_store.py` | With no rehearsal setting neither guard reads anything, the names file included, and every bucket opens as before (`tests/test_rehearsal_guards.py`, "production is unchanged") |

The cache key changes because the two scripts are taken to share one cache: Cloudflare's
documentation (read Mon 2026-12-21) says `caches.default` is "the same cache shared with
`fetch` requests" and that a request reads "through its own zone's cache", and both scripts
answer on the zone `popcornpenguins.com`; nothing in it says a script has a cache of its
own, and no read-only request can show it either way. Without the script's name, an answer
the rehearsal Worker cached under a publish number production also reaches would be served
at production's addresses.

The rehearsal's own code (the recorder, the export, the stand-in, the conductor, the
starting data, the contained harness, the report) lives in `backend/matchday/`, outside
`backend/src`. It ships inside the image so that the rehearsal runs it from the same image,
and production never runs it. A guard test fails if anything in `backend/src` imports
`matchday`.

### How it is started

The conductor sends the tick: `GET {pipeline}/v3/site/update_curr_year` every five wall
minutes, on the minute, with Cloud Scheduler's user agent, so the pipeline sees the request
production's scheduler sends. A tick's cycle runs as in production, as the pipeline's own
background call to its `BACKEND_URL`. The rehearsal pipeline has no scheduler job.

The conductor also sends each daily job whose time (04:30, 05:30, 06:30, 07:30 UTC) falls in
the day's window, at that rehearsal-clock time, as the scheduler would: the blob collection
and the team refresh, whose TBA reads are recorded. The TBA sweep and the icon update read
TBA paths outside the 2026 recording (past seasons, team media); if the window holds the
time of either, the run's `run.json` and the report name it as not sent. For 2026-03-21 the
window ends before 04:30 UTC of the next date, and no daily job falls in it.

### The starting data and the empty state

Every run starts from the same state, made by `python -m matchday.setup` (a job under the
account `statbotics-matchday-setup`), with the rehearsal clock held at the window's start:

1. **Empty.** It deletes every object of the rehearsal bucket that is not on the copy's
   list, and every object of the two rehearsal R2 buckets. The command names the buckets as
   the job's arguments, and the job refuses any whose name is not the one `matchday.env`
   gives for its place; `matchday.env` lives in `backend/matchday/`, so the image holds the
   very file the rig reads. Behind that refusal stands a second for each store: the account
   may read production's Google bucket and write only the rehearsal's Google bucket; its R2
   key reaches every R2 bucket, and the R2 guard opens no R2 bucket but the rehearsal's two
   in the job, which is given `CURRENT_SEASON`. So no mistake reaches production.
2. **Past seasons.** It copies from production's bucket every object a cycle of 2026 reads
   for the seasons before it (their tables and table indexes, `state/records/{year}`, the
   marker `state/records_all_time_started`), copying only what differs, then writes a
   `manifest.json` holding those seasons' entries alone, with `trailing_year` null. After
   steps 1 and 2 the rehearsal bucket holds exactly the copy's list and that manifest.
3. **The season that morning.** The rehearsal pipeline is deployed as a new revision, so
   no process holds a TBA cache or tables of an earlier run. With no 2026 snapshot, the
   first tick finds the snapshot absent and starts a full cycle, which reads the whole
   season from the stand-in and writes the snapshot, the tables, the prepared files and its
   publish. The conductor sends a tick every 60 s until one answers `skipped` with no cycle
   running.
4. **The rehearsal row store.** `python -m src.row_store.fill` (a job with the rehearsal
   pipeline's settings) brings it to the tables of every season, deleting every key the
   tables do not hold, and writes each last-sent record, so the store equals the tables
   before the first score. Its check prints `equal=yes` for every table; anything else stops
   the command. The rehearsal Worker's client queues hold only the current five-minute
   interval and drop a ticket after 10 minutes, so nothing of an earlier run's limits is
   left hours later.

The stand-in holds no state but its list of unrecorded paths, which a new revision starts
empty. A contained test runs a whole slice, then steps 1, 2 and 4 again, and checks that the
buckets and the fake row store equal those after a first setup.

## The rehearsal Worker and its address

- `make ship` deploys the rehearsal Worker beside the API Worker, from the same source at
  the same commit, with a configuration it writes from `wrangler.toml` and `ship.env`: the
  script name `statbotics-api-worker-matchday`, one custom domain `MATCHDAY_ADDRESS`, the
  same Durable Object classes and migrations (a script's namespaces are its own), and the
  variables `TEST_ADDRESS` = `MATCHDAY_ADDRESS`, `WORKER_NAME`, `RELEASE_COMMIT`,
  `LIMITS_ACT` (production's value), `SERVER_ORIGIN` (the rehearsal pipeline's address) and
  `SENTRY_DSN` (the project `statbotics-matchday`). Its secret `ROW_STORE_TOKEN` is the
  secret `matchday-row-store-token`; it has no copy token, so it refuses every copy.
- At its own address the rehearsal Worker is at its test address: the publish protocol, the
  row store's timing headers and every public route are there, against the object `main` of
  its own namespace. Nothing in the API Worker's code changes but the cache key.
- `MATCHDAY_ADDRESS` is written once, in `ship.env`; the generated configuration takes it
  from there. `make ship` accepts `MATCHDAY_ADDRESS` and `MATCHDAY_WORKER` only when each is
  exactly the rehearsal's own (`api-matchday-statbotics.popcornpenguins.com`,
  `statbotics-api-worker-matchday`) and refuses every other value before anything is built:
  wrangler deploys a custom domain over an existing one, and a script over an existing one,
  without asking when its output is not a terminal, so any other host or script of the zone
  could be taken over. The rehearsal Worker is the ship's last step, after production's own
  verification (the failure check among it), so a fault of its own leaves production whole
  and verified, and is reported as that step's failure. Before
  anything is built the ship also refuses an empty `SENTRY_DSN_MATCHDAY` (written into
  `ship.env` by `make sentry-setup`, which makes the project) and an `API_WORKER` in
  `ship.env` that is empty or not the script name in `api-worker/wrangler.toml`: the ship
  passes it to the API Worker as `WORKER_NAME`, without which every cached route answers 500.
- The rehearsal Worker's errors and lines go to its own Sentry project, so they never
  count against the pipeline's per-process caps or open an issue in production's list.
  They do count toward the organisation's monthly error limit, which the free plan shares
  across every project (5,000 a month): a run that sends many errors uses what
  production's errors need. Its isolates,
  Durable Objects and client queues are its own, so its load does not queue in front of
  real clients' requests.

### A misconfigured host stops the rehearsal

- The production script has no route for the rehearsal address. `make matchday` reads,
  through Cloudflare's interface with the held token, which script the custom domain
  `MATCHDAY_ADDRESS` names, and stops unless it is `statbotics-api-worker-matchday`.
- `GET https://{MATCHDAY_ADDRESS}/_row-store/main/meta` with the rehearsal Worker's token
  answers 200 only when the rehearsal Worker answers that host as its test address. The
  command reads it before the first tick, and the conductor reads it every 5 s for the
  commits; any other answer stops the run with "the rehearsal address is not answered by
  the rehearsal Worker's test address", whatever the host is classed as.
- The production script refuses the rehearsal Worker's token (a different secret), so the
  token can open nothing in production's row store.

### How isolation is proven

- **By the API Worker's tests**: two scripts' configurations at the same publish number and
  path give two cache keys; `WORKER_NAME` has no default.
- **By the rig's tests**: the generated configuration names `MATCHDAY_ADDRESS` as its one
  custom domain and as `TEST_ADDRESS`, the script name, its own Sentry DSN, and no copy
  token; `make ship` refuses any `MATCHDAY_ADDRESS` or `MATCHDAY_WORKER` but the rehearsal's
  own; the ship's settings check refuses a production service holding `CLOCK_PLAN`,
  `TBA_URL` or `CURRENT_SEASON`;
  `matchday.env` names no production bucket, address, account or secret, and its row store
  address and Sentry project are `ship.env`'s rehearsal ones; every part given the R2 key is
  given a rehearsal setting, so the guards act in it; the release must hold the guards.
- **By construction, for Google and the row store**: their account writes only the
  rehearsal bucket and `runs/` of the inputs bucket, reads the rehearsal bucket, the inputs
  bucket and the secrets named `matchday-*`; the row store token opens only the rehearsal
  Worker's store.
- **By the isolation guards, for R2.** The rehearsal's R2 key is the account's (the owner's
  decision of Tue 2026-12-22: the rehearsal asks for no new key), so it reaches every R2
  bucket, production's included, and the credential keeps the rehearsal out of none.
  Isolation from production's R2 buckets rests on the two guards ("The changes in production
  code") and their tests: `tests/test_rehearsal_guards.py` refuses, at each guard and at
  every opener, production's names, the inputs bucket, an empty name, the rehearsal's names
  swapped and a name one character off, and shows that with no rehearsal setting nothing
  changes; `tests/test_r2_openers.py` finds by syntax tree every place that could make an R2
  client or construct `R2Mirror` and fails on one not listed, so no opener is added
  unguarded; `tests/test_matchday_isolation.py` runs the isolation check's module.
- **Two reaches that cross, and why neither harms production.** The rehearsal's accounts can
  read production's Google bucket: it is readable by anyone until the old blob addresses are
  retired (DEPLOY.md §11, `blobs-retire`). A read changes nothing production holds and shows
  nothing anyone could not read already (the failure record, the evidence and every secret
  are elsewhere); the rehearsal's parts read their own bucket, which the read-back checks
  (`GCS_BUCKET`). Production's compute account, an editor of the project, can write the
  rehearsal's Google bucket, as project editors own every bucket of the project. That reach
  runs from production to the rehearsal, never the other way: nothing of production reads the
  rehearsal bucket, so a write there could only spoil a rehearsal's own run, which its
  comparison and the empty state at each run's start would show. Neither is asked by the
  isolation check, which asks only what the rehearsal's credentials could change in
  production.
- **At every run** (`make matchday-isolation`, the first step of `make matchday`, run by the
  rig as the account `statbotics-matchday`, through a token minted for that account, and
  with the rehearsal's row store token): it asks for each forbidden write in every production
  place without making one, and stops the command unless each is refused:
  `testIamPermissions` for `storage.objects.create` on production's bucket (none granted);
  the R2 guards of the release live in production (`backend/` of its `RELEASE_COMMIT`, the
  code every rehearsal part runs), whose `python -m matchday.isolation` drives the settings
  guard with each of production's buckets, row store address and Sentry project, and every R2
  opener (the site bucket's and the private bucket's in `site_store`, the setup job's two)
  with `statbotics-site` and `statbotics-private`, in a process with no credential and no way
  out: each must be refused before any network call, and the rehearsal's own buckets must
  open; `GET /_row-store/main/meta` at the test address with the rehearsal token (401). It
  writes nothing to production, and it says in its output that R2 isolation rests on these
  guards and not on the credential. A check that cannot run (a token not minted, a release
  whose guards cannot be taken or run, a read answered with an error status) prints `NOT RUN`
  with its reason and makes the result `incomplete`, which stops the command as a failure
  does: only every check run and passed is `ok`; a connection that fails or times out stops
  the check with its error. Then it
  reads back every deployed part's settings (the plan's hash, `CURRENT_SEASON`, `TBA_URL`,
  `ROW_STORE_URL`, the three buckets, the Sentry project of each DSN) and the rehearsal
  Worker's variables, and stops on any difference from the run's configuration.

## The client load

The conductor (`python -m matchday.conductor`) sends four kinds of request to
`https://{MATCHDAY_ADDRESS}`, from one Cloud Run job, at most 64 in flight. Each kind has
its own clients, so the rehearsal Worker's limits (4 in flight and 600 a minute per client)
count them as real clients are counted:

| Kind | What | Clients and rate |
|---|---|---|
| **Recorded traffic** | The busiest recorded day, the public API's requests in their order and spacing; a request naming a season after 2026 is left out and counted (`run.json` and the report give the count) | One client per recorded client id; five times the recorded rate all day. The export's busiest day, 2026-12-16, holds 49,096 requests: at five times about 165 a minute on average and 835 in its busiest minute, 75,273 recorded requests in a run of 2026-03-21 |
| **Written requests** | For each appearance, over the next ten minutes at random moments: the match, its event, each of its six teams' team event and matches at the event, the event's matches (15 requests); for each event in play, every rehearsal minute, the event and its team events; the templates are checked against `backend/tests/data/api_routes.json` | One client per event: about 2 a minute plus 15 per appearance at real pace, three times that in fast hours |
| **Bursts** | Every ten wall minutes in real-pace hours, 33 pages of 1,000 matches at once, the shape of the heaviest real client | One client; the limits queue all but 4, as they queue the real one |
| **Score watches** | From each appearance, `GET /v3/match/{key}` every 15 s until the answer shows the appeared score (or the correction), at most 30 minutes | One client per event: about 4 a minute at most |

The report's limits line counts every kind's 429 answers, queue waits and requests no
answer came to. A burst client's own answers are reported, not judged by rule 2; a request
of any other client that rule 2 judges and that was refused 429, answered 5xx or not answered
fails rule 2 (its clients are made to stay inside the limits, so a refusal of one is a
finding, never left out). A watch poll answered 429 is followed by the next poll; only a
watch ended at 30 minutes is too little evidence.

A request no answer came to within the conductor's time-out (or whose connection failed) is
recorded with `status` null, a kept degradation of the conductor: it goes on, and the report
sees each such request as above; a tick so answered counts toward the three that stop the
run.

### The observations

The conductor writes under `runs/{run}/` in the inputs bucket. Google's objects cannot be
appended to, so each file is a folder of parts, `{file}/{sequence:06}.jsonl`, each part
holding at most one minute's lines and written whole; a reader joins them in order.

| File | One line per | Fields |
|---|---|---|
| `run.json` (one object) | run | day, window, release, pipeline (`google`, in phase 4 `cloudflare`), pipeline host, plan, disturbances, traffic file, multiplier, recorded requests left out as naming a later season, real-pace hours, daily jobs not sent, why the run stopped |
| `ticks` | tick or daily job sent | `wall`, `rehearsal`, `route`, `http`, `status`, `reason`, `seconds` |
| `requests` | request | `wall` (when it was due, its planned time), `kind`, `client`, `size` (`ordinary`, `bulk`), `path`, `status` (null when no whole answer came), `seconds` (from when it was due to its answer, so a load that fell behind shows as slowness), `cached` (no row store headers), `queued`, `late_s` (how long after it was due it was sent), `loop_late_s` (how much of that the conductor's own loop was held; the rest it waited for a free thread), `error` (the transport error's class when no answer came) |
| `scores` | appearance | `match`, `correction`, `appeared_wall`, `appeared_rehearsal`, `visible_wall` or null, `polls` |
| `publishes` | publish seen at the row store | `publish`, `opened_seen_wall` (the first poll with `writing` equal to it; for a publish opened and committed between two polls, never seen writing, the poll before, the last moment it was known not open), `committed_at` (null for one seen open and passed over), from `/_row-store/main/meta` every 5 s |

## The report

`make matchday-report RUN=<run>` (`python -m matchday.report`) reads the observations, the
rehearsal pipeline's run lines from the Sentry project `statbotics-matchday` (each run's
finish line: source, start, `duration_s`, `outcome`, `note_kinds`, `row_store_send_s`,
`row_store_owed`), and the output of the row store comparison (`python -m matchday.compare`,
the fill's check over every season, run as the fill job with the rehearsal's settings as the
run's last step, which writes its `row-store-fill` lines to `runs/{run}/comparison.txt`). The
judging is a pure function of those three inputs. It reads the inputs bucket in the rig's
project (`--project`, the rig's `PROJECT_ID`), as every rehearsal step run from the rig does.

A **tick's own finish line** is the tick run that started while the conductor sent the tick
and that is not a payment run. A tick that started a cycle pays the row store after it in a
tick run of its own: inside the server's own request `GET /v3/data/pay_owed`, with the trigger
`tick`, where the conductor's ticks carry `scheduler`; a release from before that request ran
the payment in the tick's background task, with the tick's trigger and none of the gate's
figures (`probes`, `idle`, `scheduled`), which every gate run that ended `ok` counts; such a
line that failed is a payment when its failures are only the row store's kinds and the gate's
when it names `snapshot-unreadable`, which only the gate records. A tick whose own run did not
end `ok` fails rule 1. A
payment run can seem to start inside the next tick's sending (throttled after the tick's
answer, its finish line can carry a `duration_s` shorter than the run took), so the time
alone does not tell them apart. Two lines that are not payments starting within one tick's
sending, or a tick line without its trigger or with the figures absent that would tell it,
stop the report naming the runs. A tick answered `pipeline-busy` enters no run, so it has no
finish line and starts no cycle: its busy answer is its failure. A cycle's finish line carries
no season: the source `cycle-current` is the current season's.

A **send window** is a publish's `[opened_seen_wall − 5 s, committed_at]` as the row store
saw it: cycles' publishes and ticks' payments alike.

| Pass rule | Judged on | Passes when |
|---|---|---|
| 1. Every publish ends before the next is due | Real-pace hours: ticks and current-season cycle finish lines | No tick answered `pipeline-busy`, and every cycle a tick started finished with outcome `ok` before the next tick (a failed or stopped cycle published nothing whole) |
| 2. Answers inside the targets while publishes write | Real-pace hours: every request of a non-burst client that overlaps a send window, cached or not | None refused 429, answered 5xx or not answered; 99th percentile of the answers at most 2 s for `ordinary`, 5 s for `bulk`, each over at least 200 answers; the same figures without cached answers are printed beside |
| 3. A new score visible within six minutes | Real-pace hours: every appearance | `visible_wall − appeared_wall` at most 360 s for each, as the owner's page states it. Printed beside, marked not chosen and not counted: the restatements of the staying-current page (a fixed 11 minutes; behind the publish that should carry the score by at most the send limit and the cached minute), and the distribution of the scores' times to the API by whole minute ("Open for the owner", choice 1) |
| 4. The row store equals the pipeline's tables | The comparison at the end | `equal=yes` for every table of every season |

- **The reported figure**: the current-season cycles whose finish line has `row_store_owed`
  above 0 (the budget stopped their send with rows owed), real-pace hours and the whole day
  apart, with the owed rows of each, and for each score that appeared before such a cycle and
  became visible after a later publish, how late it was. A complete send that left no time
  for its check, and a tick payment that sent nothing because its tables were older than the
  record, note `row-store-behind` too and are not counted. In phase 4, with no send budget,
  the figure counts the publishes whose send window had not closed when the next tick came.
- **A rule with too little evidence fails, and says why**: fewer than 200 answers of a size
  in send windows, a tick without its finish line, a watch ended at 30 minutes, a run line
  Sentry did not keep, a comparison that did not run, and a load that fell behind its
  schedule (a judged request in a send window sent over 1 s after it was due, the line
  saying how many waited for the conductor's own loop and how many for a free thread:
  latency is timed from when each request was due, the observations are written from a
  thread of their own so their uploads never hold the loop, and the bursts have a lane of
  their own). Nothing is judged from what is
  missing. A run that stopped before its plan's end has no verdict.
- Each verdict is also printed per kind of hour (calm, clump, slow). Times are printed in
  Pacific time, rehearsal times as `Sat 03-21 08:00 PT`, wall times with weekday and date.

```
matchday 2026-03-21 run=2026-03-21-20270105T1600Z release=ecd2c474a1b2 pipeline=google
window Sat 03-21 06:30 PT to Sat 03-21 21:15 PT; daily jobs in it: none
real-pace hours Sat 03-21 09:00-13:00 PT (wall Tue 01-05 08:50-12:50 PT)
recorded traffic traffic/2026-11-21-2026-12-20.jsonl.gz at 5 times; left out, naming a season after 2026: 0
rule 1 publishes end before the next is due: pass ticks=48 busy=0 cycles=47 longest=212 s
rule 2 answers inside targets while publishes write: pass ordinary p99=0.84 s n=2310 (uncached 1.10 s, without watches 0.97 s), bulk p99=1.92 s n=414 (uncached 2.40 s)
rule 3 new score visible within 6 min: fail scores=842 late=31 p50=3 min 40 s p90=5 min 20 s p99=7 min 12 s max=8 min 03 s; to the API by minute 1-2:40 2-3:210 3-4:330 4-5:180 5-6:51 6-7:22 7-8:8 8-9:1; not chosen, not counted: within 11 min 842 of 842, behind the publish that should carry it by at most 30 s and the cached minute 836 of 842
rule 4 row store equals the pipeline's tables: pass tables=126 equal=126
figure owed rows: cycles leaving owed rows 4 (real-pace 2), scores late by them 37, latest 11 min 02 s
limits: 429 answers 12 (bursts 12), queued 340 (bursts 330); no answer 0
matchday: fail (rule 3)
```

The exit status is 1 unless all four pass.

## The contained rehearsal

`backend/matchday/contained.py` runs the whole rehearsal in one process;
`backend/tests/test_matchday_contained.py` runs it on the slice, and `make matchday-local`
on the whole day. It shows that the rehearsal runs correctly and holds the volume figures;
it judges no timing.

- The stand-in's application, mounted on `src.tba.main.session` through a `requests`
  transport, so `_get_tba` and everything above it run as in production.
- The pipeline's routes through the FastAPI application: the conductor's ticks, and the
  pipeline's own background calls to `BACKEND_URL` routed to the same application.
- `tests/fake_gcs.py` for Google's storage (a fake production bucket, the rehearsal bucket),
  `site_store.FAKE` and `PRIVATE_FAKE` for R2, `tests/fake_row_store.py` for the row store;
  the conftest already refuses any outside reach.
- So that the whole day fits one machine's memory, both fake buckets keep their objects in
  files and are without object versioning,
  as production's and the rehearsal's real buckets are: a generation replaced is no longer
  readable, so a day's snapshots and tables are not all kept. The fake row store keeps whole
  only the rows of the day's season and the teams; every other season's row is kept as its
  key, hash, year and a digest of its content, which answer the fill's check, the comparison
  and the second run's state the same. Every row of 25 seasons held whole took the process
  past 11 GB during the first fill. A file goes when no object holds its content any more;
  each run's files are in `~/.cache/statbotics-matchday/contained-objects/<process id>/`, and
  a run removes the folders of runs whose process is gone.
- The second run's state is compared with the first's object for object and row for row,
  and in every entry of the failure record but three kinds: `memory-high` and `run-slow`,
  measured from the one process and never from stored state, and the `row-store-differs`
  the morning's cycles record before the fill, which names what the previous run left in the
  row store (in the fill's own record it is compared: there it means the fill ended
  unequal). Each fill must end equal or the run stops.
- The rehearsal clock moved by the test: the plan's `start_wall` is set against a test wall
  clock that the harness advances five minutes a tick, and a stand-in wait advances it too.
- A score is visible when the fake row store's committed match row holds it; the contained
  rule 3 requires it by the first tick at least the stand-in's edge age (61 rehearsal
  seconds) after the appearance, the first tick whose fresh read can see it (the cache's
  minute being the Worker's). A flat 300 s from the appearance cannot hold: at rate 3 a read
  served a 61 s old body just before a tick leaves the score to the next tick.
- The morning's cycles record `row-store-differs` while the row store still holds an
  earlier run's rows, which only the fill (step 4) removes.

The suite test runs the slice once (a module fixture), on the suite's plan: the day's plan
with its real-pace stretch cut to one hour and every other stretch at rate 6, so about half
the cycles carry every stage: the starting data from a fake production bucket left as an
earlier run would leave it, the morning, a stretch at rate 1, a clump, a slow stretch with
one unanswered read, a correction and the end, then the comparison. `make matchday-local`
runs the day's own plan, without the second run: the empty state is shown by the suite
test's second run, through the same setup, morning and fill code after a real day (the
copy that skips what is already there, the emptying of a day's objects, the fill's deletes
of a day's rows); the whole day's second run adds only scale, and doubled the run's time
spent outside the day and its peak memory. An error raised after an answer started (a background task's, a
self-call the rehearsal refused) stops the run naming it, and every day cycle must end `ok`.
Separate tests then assert: contained rules 3 and 4; a tick with no appearance since the
last sends no row; the stand-in calls of each tick equal one `events/2026` read
plus three per event in play plus what each changed event's cycle reads; every path the
pipeline asked is recorded; the upserts per scored match; the prepared files a cycle writes.

### The volume figures

Held by `make matchday-local` on the whole recording before any run on the real
infrastructure: a figure outside its bound fails the command, and only a run that holds
writes the record for its release that `make matchday`'s checks require.

| Figure | Bound | Basis |
|---|---|---|
| Upserts per scored match, over the day | 250 to 650 | The staying-current page computed about 410 rows a scored match for this day with the sending step as it now builds rows (the replay's older 1,174 rebuilt every row of a team whole) |
| Median upserts of a publish with scores | 2,500 to 6,000 | The same page: a median 4,200 rows a tick |
| Stand-in calls a tick | Exactly the formula above | The probe's code |
| Prepared files written, R2 calls a cycle | At most the 99th percentile of production's partial cycles' `files_written` and `r2_calls` over the last 30 days, read once by the build before the local run | Production's run lines |
| Sentry lines a run | At most 15,000: about 800 of the pipeline (ticks, cycles, progress) and the rehearsal Worker's summary and slow lines | Production's per-day caps and counts |

The slice's own figures are pinned in the suite test when it is written, each with its
reason, so a change that moves them is seen.

## The command

`make matchday DAY=2026-03-21 [PIPELINE=google]`, from `docs/superpowers/rig/deploy`,
reading `ship.env` and `backend/matchday/matchday.env` (names, the multiplier, the traffic
file, the disturbances' defaults; no secret), which the image holds too:

1. Checks: the recording and the traffic file exist; the rehearsal secrets exist; the
   release live in production holds `backend/matchday`, the four other changes and the
   isolation guards with the module that drives them; `make
   matchday-local` held the whole day's volume figures for that release; the rehearsal
   Worker is at the same release.
2. `make matchday-isolation`; any forbidden write not refused, or any setting different,
   stops here. The custom domain check (above).
3. Computes the window, the plan and the disturbances from the recording, the plan held:
   its `start_wall` a day ahead, so the rehearsal clock stays at the window's start.
4. Deploys the stand-in, reads its health, then deploys the rehearsal pipeline with every
   setting it starts with (production's live image digest, the live revision's settings with
   the table's differences, `BACKEND_URL` in Cloud Run's project-number form, the same
   `make ship` gives the rehearsal Worker as `SERVER_ORIGIN`, checked among the service's
   addresses), then creates the jobs: the conductor's, the setup's and the fill's, each
   given its arguments at each execution. Every setting is read back.
5. The starting data and the empty state, the clock held.
6. Sets `start_wall` 30 minutes ahead (two service and three job deploys and a read-back fit in it three times over), names the run by it, deploys the three parts again
   with that plan (settings only) and reads them back.
7. Runs the conductor's job until the plan ends: three ticks past the last appearance, the
   15 minutes in which a live season's owed rows must be paid. The command refuses the day
   once its start has passed, and the conductor refuses a run it starts over a minute late:
   every overdue tick and request would go out at once.
8. The row store comparison, then the report; a table not equal does not stop the command
   before the report, which fails rule 4 naming it. The stand-in and the rehearsal pipeline
   are scaled to zero.

These Cloud Run deployments are the one deployment outside `make ship`: they create and
change only the rehearsal's own services and job, from the image `make ship` built, and
nothing production serves. DEPLOY.md's section on the rehearsal says so.

### After phase 4

Phase 4 adds `PIPELINE=cloudflare`: the rehearsal pipeline as a second Cloudflare Container
of the same image with the same settings (its own store being the rehearsal R2 bucket that
phase 4's storage interface names), the conductor's tick pointed at that container's gate,
and the empty state applied to that store. The recording, the stand-in, the clock plan, the
rehearsal Worker, the client load, the observations, the comparison and the report do not
change. The stand-in is a plain container and runs as a Cloudflare Container the same way
once Google is removed. A week 1 day is the same command with its `DAY`: the real pipeline
starts the day from week 1's placeholder averages as production did.

## What a run costs

Estimated for one run of 2026-03-21, about seven hours from setup to report:

| Item | Basis | Estimate |
|---|---|---|
| The rehearsal pipeline, 2 vCPU and 8 GiB | Google's list prices in us-central1 ($0.000024 a vCPU-second, $0.0000025 a GiB-second), billed while busy; at most seven hours busy | at most $2.00 |
| The stand-in (1 vCPU, 2 GiB, one instance) and the conductor's job (2 vCPU, 2 GiB) | The same prices, seven hours each | about $2.60 |
| Rows written to the rehearsal row store | 1,572 scored matches × 1,174 upserts × 4.2 rows written an upsert (the replay: 680,755 written for 162,046), plus the morning's season, about 7.9 million; $1 a million past the 50 million a month the plan includes | $0 to $8 |
| The fill of the past seasons | About 0.7 million rows of earlier seasons × 4.2 at the first run; later runs write only what differs | $0 to $3, once |
| Worker and row store requests | About 0.3 million requests; the Workers plan includes 10 million a month | $0 |
| R2 writes of prepared files | About 150 cycles × 500 files at $4.50 a million | about $0.35 |

So $5 to $13 a run, and $16 for the first. The list prices are not read from the bill; the
first run's figures replace these.

## How it fails

- **It cannot write to production.** No credential it holds can write production's Google
  bucket or row store. Its R2 key can reach production's R2 buckets, and the isolation guards
  refuse them in every rehearsal process. The isolation check shows both at every run before
  anything starts, and a misconfigured rehearsal address stops the run.
- **It stops and says why rather than going on reduced.** A path the recording lacks stops
  the run naming it; a starting-data comparison that is not equal stops the command; a part
  that cannot start (a missing secret, a setting refused by `--check server`, the stand-in's
  health read not answered) stops the command naming it; the conductor stops when the
  pipeline's gate answers 5xx three ticks running, or the row store's meta read answers
  other than 200, writing why to `run.json`; the report fails a rule it cannot judge. None of
  these is retried into a pass.
- **It is repeatable.** Every run starts from the empty state; the plan, the disturbances
  and every draw come from the run's configuration and seed; the recording and the traffic
  file are fixed objects.

## What it does not show

Beyond the owner's list (what real clients ask on a match day, TBA's real behaviour beyond
the disturbances, week 1 until it is pointed at a week 1 day):

- The rosters, event list and team list of that morning: the stand-in serves today's.
- Alliance selection and playoff listing as they really happened: the stand-in's rule. The
  alliance list served from the alliance time is the final one, with each alliance's final
  playoff status and any backup robot called in later.
- A 304 over a changed body (TBA's ETags are not content fingerprints): the stand-in's ETag
  follows the body on matches, rankings and alliances, and the one path whose ETag it holds
  (`teams/simple`) is served as recorded all day, so this behaviour is not rehearsed.
- The Upcoming list's contents at the rehearsal address, chosen by the Worker's wall clock.
- Cloud Scheduler's own timing: the conductor sends the tick.
- Clients from many places: the load comes from one Google region, one address.
- The pages: prepared files are written, and their writing counts in every publish, but
  no page reads them.
- The TBA sweep and the icon update, should a day's window hold their times.
- A pipeline that shares its processors with API requests: the rehearsal pipeline answers
  none, as production's server will after the cutover; before it, production's two
  processors also answer the API.
- A 2027 match day: the run uses this release's code with 2026 as the current season, so
  2027's game breakdown, written after kickoff, is not run.

## Differences from the code as built and from earlier plans

- `constants.CURR_YEAR` becomes a setting with the code's value as its value when unset;
  season prep still edits `src/constants.py`.
- The API Worker's cache key gains the script's name, and `make ship` deploys a second
  script.
- The replay (`make replay-match-day`, the row store `replay`) is replaced for its purpose:
  after the first passing rehearsal it is removed, with the store `replay`, by its own
  change.
- The owner's page calls the hours outside the real-pace hours "faster"; this design fixes
  them at rate 3 and the real-pace hours as the window's four densest.
- An earlier version of this design had the owner make an R2 key limited to the two
  rehearsal buckets. The owner withdrew that step on Tue 2026-12-22 ("I want you to run this
  without requiring a new key"): the rehearsal holds the account's key, and the isolation
  guards, a production code change of their own, replace the limit the key would have given.

## Open for the owner

### Choice 1: what rule 3 judges

**What it is.** Rule 3 says a new score is visible through the API within six minutes of
appearing at the stand-in: one five-minute publish period plus the minute an answer may be
cached.

**What the arithmetic gives.** A score that appears just after a tick's probe waits up to
five minutes for the next tick; that tick then probes TBA, runs the cycle and sends its rows
before the score can be read. Production's cycles on match days are not measured; the
replay's sends took 9 s on average and 22 s at worst, and a full partial cycle takes longer
than its send. So a score that appears just after a probe can take five minutes plus a
cycle plus the cache's minute, which is over six minutes whenever a cycle takes over a
minute. As stated, rule 3 is expected to fail for the scores that appear in some part of
every period, not only on a slow day.

**The options** are those of
[the staying-current page](../plans/2026-12-17-server-on-cloudflare-staying-current.md),
"The decision: the rehearsal's freshness rule" (on the branch `docs/soc-progress-6`):
(1) a fixed 11 minutes; (2) relative to the pages: the API at most the send limit plus its
cached minute behind the publish that should carry the score, no score left for a later
publish, the time itself reported (that page's recommendation); (3) six minutes kept as
phase 4's target, not a gate.

**What the report does until the owner chooses.** It judges rule 3 as the owner's rehearsal
page states it, six minutes from the appearance, and prints beside it, marked not chosen and
not counted in the verdict, the figures of options 1 and 2 and the distribution of the
scores' times to the API by whole minute, so a real run shows each option's outcome. For
option 2 the publish that should carry a score is that of the first tick sent at least the
stand-in's edge age (61 s) after the appearance, the first a fresh read can see it at, and
the send limit is the rehearsal's 30 s. A form is never printed as the verdict under
another's name.

**Not known.** How long a partial cycle of a busy Saturday takes on production's machine:
the first run measures it.

### Choice 2: whether the disturbance hours count in the verdict

**What it is.** The stand-in clumps scores for an hour and answers slowly for another. The
design places both inside the real-pace hours, on which rules 1 to 3 are judged.

**What is known.** The slow hour's values are believed; the build writes production's
measured share of failed TBA reads beside them before the first run. With three reads per
event in play at every tick (about 120), a median extra half second adds about a minute to a
tick's probe.

**Options.**

- **(a) Inside the real-pace hours, judged** (as designed). A run passes only if the
  pipeline keeps up through a slow and a clumped hour; a failure that only those hours make
  is printed as such.
- **(b) Inside the real-pace hours, reported but not judged.** The verdict rests on the calm
  hours; the disturbed hours are figures.
- **(c) In the fast hours.** The real-pace hours are calm; the disturbances meet the larger
  publishes of the fast hours.

**Recommendation: (a).** A match day with a slow TBA is a match day; the per-hour verdicts
already separate the cause.

**Not known.** How slow TBA is on a real match day.

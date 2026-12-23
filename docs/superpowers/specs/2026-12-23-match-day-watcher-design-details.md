# The match-day watcher: details

The backing for [the design](2026-12-23-match-day-watcher-design.md), sectioned like it:
the figures and how each was obtained, the code seams with their file paths, and the
interfaces between the units of [the plan](../plans/2026-12-23-match-day-watcher-plan.md).
Terms are the design's. Paths are relative to the repository's root.

Figures carry one of three marks: **measured** (obtained with the repository's real code or
on the real service, method stated), **seen** (observed in an answer, a header or a log),
and **believed** (inferred or taken from documentation; the first suspects when the
rehearsal disagrees). "Unit 1" marks a believed figure that the plan's first unit
measures in a container.

## The constraints

The six constraints are the owner's, stated after the first real run of the rehearsal
(Tue 2026-12-22 15:29 to 19:29 PT, release `76234209ba19`, the tick as built). That run
failed its score rule: 720 scores judged, 332 later than 6 minutes, median 5 min 45 s,
90th percentile 13 min, worst 27 min 45 s to the API. Every cycle rewrote about 4,000
prepared files and 5,000 rows, and 48 of its ticks met a cycle still running.

## The design

### What one score forces

Measured Tue 2026-12-22 23:28 to 23:50 PT on an aarch64 Linux machine (8 CPUs by quota),
`cph-staging` at `e6689f2d`, nothing changed and nothing called outside: the recorded
Saturday served through the stand-in's `timeline.answer` with every disturbance off,
past seasons from production's tables in `tests/fake_gcs.FakeBucket`, the steps of
`process_year` run, every current-season prepared file rendered through
`storage.write_objs` with no baseline, rows built with `rows.with_boards(build_rows(...))`,
and the season computed 1 s before and 1 s after each score, every file and row diffed.

| | Qualification 2026mibkn_qm32 | Playoff 2026tnkn_sf1m1 | 23 scores from 23 events in 5 min | Week 1, 2026miche_qm25 |
|---|---|---|---|---|
| Rows changed | 2,513 | 504 | 5,772 | 17,624 (every row) |
| Prepared files changed | 2,200 (13.5 MB) | 732 (12.2 MB) | 3,674 (14.7 MB) | 1,908 (6.9 MB) |

- **A score's own changes** (the qualification score): the event's file, the six teams'
  files, the files of the six teams' upcoming events (at most about 10), `events/2026`, the
  season list, the season parts holding the six teams and the top-100 file, `home/live` and
  the Upcoming files, and 4 record files: about 30 files, 2.0 MB. Rows: 1 match, 6 team
  years, 16 team events, 1 event, 27 later matches of the six teams, the year and 6 events'
  field figures: about 75.
- **Season-wide figures**: 1,831 other teams' `team/{n}` files (ranks, percentiles,
  normalised EPA for about 140) and 342 other events' `event/{e}` files, which embed the
  year object whose `metrics` move with every scored match; 1,831 team years and 608 team
  events in the rows.
- **Week 1 is forced by the rating code, not by the saved point's cut**:
  `backend/src/data/avg.py` `process_year` takes the season's means and spread from the
  completed matches with `week == 1`, and every team's starting rating is made from them
  (`get_init_epa` divides by `score_sd`). One week-1 score moved the score average from
  117.57 to 117.66, so every starting rating, every prediction, every event file and every
  row truly changes. No saved point can hold across it.

### Asking TBA

| Asked | How often | Condition | Why |
|---|---|---|---|
| `events/{year}` | every 30 s | `If-None-Match` | new events, moved dates; its ETag moves on event details |
| `event/{key}/matches`, events playing or starting within 7 days | every 30 s | `If-None-Match` | scores, schedules |
| `event/{key}/teams/simple`, the same events | every 30 s | none | TBA's ETag for this path stayed the same while 2026wvrox's list went from 0 to 30 teams (`backend/CLAUDE.md`, "TBA ETags are NOT content fingerprints") |
| matches and team list, events starting in 8 to 60 days | every 5 minutes | as above | registrations and early schedules |
| matches and team list, events further out | every 30 minutes | as above | constraint 6 asks far more than daily |
| `event/{key}/matches`, events ended and not settled | every 5 minutes | `If-None-Match` | corrections; settled is 84 h after the end date (`backend/src/site/freshness.py`) |
| `event/{key}/rankings` | when the event's matches changed | `If-None-Match` | ranks follow scores |
| `event/{key}/alliances` | when the matches changed, and every cycle between the last qualification match and the first playoff match | `If-None-Match` | alliances are chosen with no match changing |
| every event of each live season | each night | none | the nightly pass |

- **Who asks**: the watcher while it runs; otherwise the starter, by the same table, which
  keeps a SHA-256 of each answer of status 200 and does not read the content. An answer of
  another status is recorded (the source `starter`), never hashed. When a digest changes,
  the starter starts the watcher with the list of changed paths and their digests; the
  watcher asks those paths itself until its answers carry the same digests (TBA's cache may
  answer it a copy up to 61 s older than the starter's), writes, and stops when a cycle
  finds nothing new. A path still differing 145 s after the start is `watcher-blind`.
- **7 days, 60 days**: competition events start each week, so 7 days holds the next
  weekend's events; 60 days holds the season's first weeks in January.
- **Volume** (the recorded Saturday, measured from the recording): 38 events played, 36
  started the next week. Per 30 s: 74 matches and 74 team lists, plus rankings and
  alliances for the events that changed and the event list: about 160 requests, about 5 a
  second for a moment and 4 a second sustained, against the tick's 124 per 5 minutes. The
  slower tiers add under 1 a second.
- **Answer sizes** (measured): matches median 180 KB, largest 212 KB; rankings 6.7 KB;
  alliances 2.1 KB; team list about 8 KB; `events/2026` 344 KB. A 304 carries no body.
- **Answer times** (measured by the recorder in December, not on a match day): median 219
  ms, 99th percentile 663 ms. Asked 10 at a time, the matches requests first: about 5 s
  (believed).
- TBA states no rate limit. Its answers carry `Cache-Control: public, max-age=61` and are
  served by its own Cloudflare cache. A 429 is the note `tba-limited` as built
  (`backend/src/tba/main.py`); an event whose asks have all failed for 145 s is
  `watcher-blind`.
- **A `matches` answer may change without a score** (believed rare): the pipeline ingests
  `predicted_time`, and the stand-in holds it at the recorded `actual_time`
  (`backend/matchday/stand_in/timeline.py:342`), so neither the recording nor the rehearsal
  shows it. The cycle's line (`changes` against `scores_seen`) shows it on the first real
  match day.

### Computing and the saved point

**Timings** (measured, median of 3 runs, the season at 13:29 PT Sat 03-21: 7,859 matches,
7,026 scored):

| Step | Whole season | From the saved point |
|---|---|---|
| averages, wins | 0.08 s | 0.08 s |
| `start_season` and the season's order | 0.13 s | none |
| match loop | 1.32 s to the day's start, 0.29 s after | 0.29 s |
| fallback ratings and playoffs | 0.12 s | 0.12 s |
| `agg` (ranks, percentiles, normalised EPA, aggregates) | 1.00 s | 1.00 s |
| metrics | 0.05 s | 0.05 s |
| **Total** | **about 3.0 s** | **about 1.5 s** |

The production service ran the same Python 3 to 5 times slower (2 vCPUs shared with API
requests, the repository's own measurement); the chain takes 5 times (unit 1).

**What the saved point holds**: the model's `epas`, `counts` and `_sandboxes`; the season's
objects after the last match, in the season's order (`src/data/match_order.py`
`season_order`), before the day's first unfinished match; the point's index in that order;
and a digest of every input the matches before it were rated from (each match's teams,
scores, breakdown and place in the order, the team years `start_season` seeds, the
season's averages). The model's `defaultdict(lambda: init_rating)`
(`src/models/epa/main.py:102`) and its peers become named factories so the state pickles.

**When it is taken**: by the watcher after its rebuild, and after every whole-season
computation; the nightly pass takes one for the next day.

**Equivalence** (measured): for the qualification, playoff and busy cases the model's
state at the day's start was compared by value between the season before and after the
score: identical. In week 1 it differs, as it must.

**What makes the watcher compute the season whole**:

| Change | Why the saved point no longer holds |
|---|---|
| any score at a week-1 event | `avg` takes the season's means from week 1 |
| a corrected score of a match before the point | that match was rated into the state |
| a match placed before the point by the season's order | the order before the point changed |
| a team list change, or a new team in the season | `start_season` seeds team years |
| a new event or changed event dates | the season's order and its seeds can change |
| the past seasons' team years changed (their copy's ETag differs, checked at start and each night) | starting ratings are made from them |
| a new release | the rebuild computes whole |

The first five are `breaks`' reasons; the last two the watcher handles itself. The
whole-season computation is the tick's code (`src/data/epa/calc.py` `process_year`).

### Writing

**The cycle**: ask; compute from the newest answers; then, on the processor, in order:
build the score's own rows, render its own files; build the season-wide rows; render the
season-wide files. Sends and uploads run in background threads, each starting as soon as
its step's output is ready, so they overlap the steps after them; they release the
interpreter's lock while waiting on the network. The next cycle starts when the
processor's steps end (or 30 s after the cycle began, if later), without waiting for
uploads to finish. In week 1 the two file steps go before the two row steps.

**Coalescing**: each writer (rows, files) keeps one queue of pending items by key. A newer
cycle replaces a pending item of the same key; an item already in flight finishes, and
the newer one follows it. So a writer never sends an older value after a newer one, and no
cycle waits for another's writes.

**Rows**: `send.plan_publish` and `send.send_plan` as built (`backend/src/row_store/send.py`):
rows built only where the input digest changed, sent only where the answer's hash changed,
batches of 500 with 0.05 s pauses (`ROW_STORE_BATCH_ROWS`, `ROW_STORE_PAUSE_S`). The watcher
opens one publish for the score's own rows and commits it, then one for the season-wide
rows, so the API's publish number advances for the first before the second is built.

**Prepared files**: rendered by the renderers `storage.write_objs` calls, with the past
seasons' team years held in memory (the DuckDB read of every season, 11.2 s locally, once
at start). Only files whose inputs changed are rendered, by the same digest rule the rows
use: a file is rendered when an object it is built from changed (measured locally: the
2,200 changed files 2.4 s, of which the score's own about 1.1 s; every file 4.5 s).
Uploaded through `site_store.mirror_put`, then the team parts and `manifest.bin` through
`site_store.publish_index`, then the live copies through `site_store.sync_live_copies`.
The watcher holds the manifest object `publish_index` takes in memory and keeps it in the
private bucket in place of Google's `manifest.json`.

**The purge**: after each index write the watcher sends the starter the fixed addresses it
changed (`manifest.bin` and the live copies written, at most about 56) and the starter
purges them by URL at the zone, one request per cycle (at most 100 addresses a request;
the Free plan allows 800 single-address purges a second). The edge copies' `max-age=60`
stays as built. The starter refuses any address outside its own data address
(`data-statbotics.popcornpenguins.com` for production, the rehearsal's own for the
rehearsal). A purge that fails is recorded (`purge-failed`, source `starter`); the edge
then serves the old copy for up to its 60 s, which `watcher-behind` sees. The zone's
answer to the deploy token lists `#cache_purge:edit` among its permissions (read Wed
2026-12-23 with a GET of the zone; no purge was sent); the first purge of the rehearsal's
data address confirms it.

**Superseded files**: every publish leaves the replaced versions of what it wrote, about
20 million a competition season, removed by the server design's twice-yearly removal.

### Pages

- A page keeps the index it read for `INDEX_TTL_MS` (`frontend/src/api/core/reader.ts`) and
  a fresh copy of a file as current for `FRESH_MS` (`frontend/src/api/core/freshness.ts:8`),
  both 60 s as built; a fresh copy is kept in the browser's store across loads, so a page
  loaded again within the minute may draw it with no request.
- The design sets both to 30 s at the cutover. What it costs: a page within a visit asks
  the edge again after 30 s where it would have drawn its copy, one answer of 70 to 86 ms
  from the edge (measured Wed 2026-12-16); no Worker runs and R2 is not read while the
  edge holds the file. `BLOB_GRACE` (8 h 2 min) is derived from the 60 s and a browser's
  4 hours and stays safe at 30 s.
- **The three paths**: a file read at its live copy (live events, season parts, top-100):
  edge, then the page's copy: purge 5 + 30 s. A file read through the index (team files,
  settled events): the index's edge copy, the page's index, then the page's copy: purge 5
  + 30 + 30 s. A page loaded with nothing stored: purge 5 s.

### Where it runs

- **The container**: 1 vCPU, 2 to 4 GiB, 8 GB disk, a custom instance under the
  `durable_object` scheduling policy (public beta), whose Durable Object picks image and
  size at each start. Memory, believed: the live season's objects 313 MB (measured), the
  row store's records and digests about 225 MB (measured as built), the past seasons' team
  years, a second copy of the season during a whole-season computation. The work is one
  process, so a second vCPU helps only the background sends and uploads; if unit 1 finds
  the cycle over its budget (below), the step that uses a second vCPU is a second process
  for the files, fed with the changed objects.
- **The cycle's budget**: with X the processor steps after asking, the page within a visit
  is 148 + 2X seconds (the wait for a cycle under way and the cycle's own steps); for a
  margin of 30 s, X at most 61 s, a cycle at most 66 s. Believed X = 36 s.
- **The image**: `python:3.11-slim` for linux/amd64 with the backend's packages, built and
  pushed to `registry.cloudflare.com` with crane and wrangler's registry credentials, no
  Docker daemon: done once on Wed 2026-12-16 with the deploy token
  ([the container measurements](../research/2026-12-16-server-on-cloudflare/containers.md)).
- **Cold start** (measured Wed 2026-12-16): first answer 3.3 to 3.6 s at the median on a
  restart, 5.6 s under a new name, 12 s at most.
- **The starter**: a TypeScript Worker. One Durable Object, the grant, holds the calendar
  (made from the season's event list), the 30 s alarm (at-least-once, re-armed from
  `alarm()`), the asking of the tiers when no watcher runs, the write right and the purge.
  Each watcher instance has a Durable Object of its own, which owns its container: a
  container is reachable only through its own Durable Object, so a handover needs two. The
  grant keeps the instance running through each watch day, in UTC by the window's rule,
  renewing its inactivity timeout.
- **The plain process**: `python -m src.watcher` with the same settings, run in the
  rehearsal as a Cloud Run job of its own (a job keeps its processor; a Cloud Run service is
  throttled between requests, `backend/CLAUDE.md`, "No work after an answer"). With no
  starter, it purges nothing: the rehearsal's plain-process run measures files at the
  bucket, not at the edge.

### The nightly pass

- At 03:00 PT every night of a live season, in a container of its own (4 GiB, about 10
  minutes) that the grant starts, without the write right: it slows no watcher, whatever
  events play abroad (03:00 PT is 13:00 in Israel).
- **The check, on the same inputs**: the grant asks the running watcher to freeze
  (`POST /freeze`); the watcher writes the answers it holds and the digests of every row
  and file it computed for them to `watcher/{year}/frozen.json.zst`, with the cycle's
  number. On a day the watcher is not running, the frozen set is the one it wrote when it
  last stopped. The pass computes each live season whole from those answers and compares
  digests: any difference is `watcher-differs` naming the table or file; the grant then
  tells the watcher (starting it if stopped) to compute whole at its next cycle, which
  writes the repair and takes a new saved point. The row store is compared with the
  records by the row store's check as built (`send.check_season`).
- **New data**: the pass then asks every event of each live season without condition
  (about 1,500 requests, about 40 s at 10 at a time, believed) and hands each path whose
  body differs from the frozen answer to the grant as a change, with no failure.
- It writes the seasons' tables (Parquet, as `src/google/parquet.py` builds them) and the
  saved point for the next day to the private bucket.

### Starting, deploys and restarts

**The rebuild** (each step measured locally, believed up to 2 minutes in the container,
unit 1): read the saved point (56 MB compressed) and the records from the private bucket;
read the past seasons' team years (11.2 s); ask TBA afresh (about 5 s); compute each live
season whole (3.0 s); render and compare every file (4.5 s); digest every row (1.7 s).
About 25 s locally. Nothing is written before it ends.

**The write right**: the grant gives it with a number that only grows (`POST /lease`,
held `WATCHER_LEASE_S`, renewed every `WATCHER_RENEW_S`). A watcher writes nothing without
a held right. Three guards stop an older holder: the right's expiry; the row store, which
refuses a `POST /publish` carrying a holder number below the highest it has seen (409),
for a Worker whose setting `ROW_STORE_HOLDER` is `required` (the rehearsal's watcher Worker
at once, production's at the cutover; `none`, production's value until then, accepts no
holder field); and the write of `manifest.bin` and of the private manifest object,
conditional on the ETag the watcher last wrote. The row store's records and the ledger are
written conditionally too: a conflict there is a failure (`watcher-lease-lost`), never
re-read and re-applied.

**A deploy**, in four steps: the new release's grant starts a new instance, which rebuilds
and then keeps cycling without writing; when it answers ready, the grant asks the old one
to stop (`POST /stop`): it starts no new cycle, finishes its writes (at most one cycle),
releases the right and exits; the grant gives the right, with a higher number, to the new
one; the new one reads the records and the private manifest again and writes the
difference between its newest state and them. A deploy therefore adds at most the old
watcher's last writes to the changes of that moment. Under the `durable_object` policy a
deploy does not replace running instances (measured Wed 2026-12-16).

**A host restart**: the grant sees the instance gone at its next alarm (within 30 s) and
starts a new one: 30 + 12 + 120 s, about 160 s, believed. No restart was seen in 85 minutes
of measurement; Cloudflare documents restarts at an irregular cadence and no rate.

### Failures

- A row batch: three tries as built (`client.TRIES`), then `row-store-failed` naming the
  table; the rows stay pending and the next cycle sends them.
- A file write: five tries as built, then `write-failed` naming the path; the index is not
  written for those files, so pages keep reading the previous versions, and the next cycle
  writes them.
- **`watcher-behind`, counted from the change's appearance at TBA.** A score carries TBA's
  own `post_result_time` (seen on every 2026 match). Deadlines: rows committed 270 s after
  it (300 less the API Worker's 30 s), files purged 235 s after it (300 less the page's
  60 s and the purge's 5 s). A change without a TBA time (a team list, a schedule) is
  counted from the last ask that did not show it, a lower bound; the rehearsal measures it
  exactly. The clocks of TBA and Cloudflare are believed within a second.
- **A watcher that is not working**: on a watch day the source `watcher` is `late` with no
  finished cycle for 145 s, and an event whose asks all failed for 145 s is
  `watcher-blind`: 300 less TBA's 61 s, the API's 30 s, and asking, computing and the
  score's own rows (5 + 15 + 7) leaves 182 s from the appearance to the cycle that sees it,
  less one 41 s cycle is about 145 s. The grant writes the calendar's state to the private
  bucket at each alarm, and the failure check reads it to judge `late`.
- **Lines**: the watcher's run is one a day (start, progress, finish), and each cycle a
  line of its own with its own ceiling, `WATCHER_CYCLE_LINES_PER_DAY` (2,880: a day of
  30 s cycles), outside `RUN_LINES_PER_DAY`.
- The tick's bounds (`row-store-owed` after 15 minutes, `live-copy-behind`) stay as built.

### Interfaces between the units

Settled here before any unit starts; a unit that needs another shape changes this section
first. Unit numbers are the plan's.

**The engine** (unit 2, `backend/src/watcher/engine.py`):

```python
class SavedPoint:            # what the saved point holds
    year: int
    index: int               # place in season_order of the first match after it
    inputs_digest: str       # digest of every input of the matches before it
    def dumps(self) -> bytes: ...
    @staticmethod
    def loads(raw: bytes) -> "SavedPoint": ...

class Computed(NamedTuple):
    objs: objs_type
    model: EPA               # the state after the season's last match, for take()

def take(year: int, objs: objs_type, model: EPA) -> SavedPoint: ...
def breaks(point: SavedPoint, before: objs_type, after: objs_type) -> Optional[str]:
    """None when the saved point still holds for `after`, else the reason:
    'week1-score', 'correction', 'reordered', 'roster', 'events'."""
def compute(year: int, objs: objs_type, point: Optional[SavedPoint]) -> Computed:
    """The season computed from the point, or whole when point is None."""
```

**The store** (unit 3, `backend/src/watcher/store.py`), over the private bucket through
`site_store.R2Mirror`:

```python
class Stored(NamedTuple):
    body: bytes
    etag: str

def read(key: str) -> Optional[Stored]: ...
def write(key: str, body: bytes, if_match: Optional[str]) -> str:
    """Returns the new ETag. if_match None writes only when the key is absent.
    Raises StoreConflict on a precondition failure, StoreFailed after the client's tries."""
```

Keys: `watcher/{year}/saved_point.pkl.zst`, `watcher/{year}/manifest.json`,
`watcher/{year}/published.json` (path to digest and version), `watcher/{year}/frozen.json.zst`,
`state/row_store/main/{year}/{table}.json` and `state/row_store/main/owed.json` (the row
store's records when the process is the watcher), `watcher/parquet/{year}/{table}.parquet`,
`watcher/parquet/past/team_years.parquet` (written by every past-season reprocess),
`watcher/calendar.json` (the grant's).

**The watcher and the starter** (units 4 and 6): the container answers on port 8080
`GET /ready` (200 once rebuilt), `POST /stop`, `POST /freeze`, `POST /whole` (compute whole
at the next cycle) and `POST /changed` (`{"paths": {path: sha256}}`). The grant answers the
container at the intercepted host `starter.internal`: `POST /lease {"instance": id}` gives
`{"holder": n, "until_ms": t}` or 409 naming the holder; `POST /lease/renew` the new
`until_ms` or 409; `POST /purge {"urls": [...]}` 200 when Cloudflare accepted it, else the
failure. Settings the grant passes at each start: every setting
`python3 -m src.settings --check watcher` names.

**The row store** (unit 6, `api-worker/src/row_store/`): `POST /publish` takes `"holder": n`
when `ROW_STORE_HOLDER` is `required`, and answers 409 `{"detail": "holder n is older than
m"}` below the highest seen; with `none` a body carrying `holder` is refused.

**The watcher and the rehearsal** (units 4 and 5): the cycle lines (source `watcher`:
`cycle_s`, `changes`, `scores_seen`, `rows_upserted`, `rows_written`, `files_written`,
`class_a`, `whole_season` (the reason or empty), `behind_s`); `watcher/{year}/seen.jsonl`,
one line per change first seen (`path`, `seen_ms`), and `watcher/{year}/written.jsonl`
(`path` or row key, `committed_ms` or `purged_ms`); the row store's meta as built. Settings
the tests set small: `WATCHER_CYCLE_S` (30), `WATCHER_NEAR_DAYS` (7), `WATCHER_MID_DAYS`
(60), `WATCHER_MID_S` (300), `WATCHER_FAR_S` (1800), `WATCHER_ENDED_S` (300),
`WATCHER_LEASE_S` (30), `WATCHER_RENEW_S` (10), `WATCHER_BLIND_S` (145).

## How late a change can be

**Each link, worst case, weeks 2 to 8:**

- **TBA's own cache, 61 s** (seen): `Cache-Control: public, max-age=61, s-maxage=61` and
  `cf-cache-status: HIT` on TBA's answers, Mon 2026-12-21.
- **The cycle under way, 41 s** (believed, unit 1): a change that just missed a cycle's
  ask waits for that cycle's processor steps: 5 + 15 + 7 + 7 + 7 = 41 s. Cycles do not wait
  for uploads.
- **Asking, 5 s** (believed): above.
- **Computing, 15 s** (believed, unit 1): the whole season, 3.0 s locally, times 5; the
  saved point's 1.5 s is inside it.
- **The score's own rows and files, 7 s** (believed, unit 1): its files rendered 1.1 s
  locally, times 5; its 75 rows built in about 0.05 s.
- **Season-wide rows built, 7 s** (believed, unit 1): 2,440 rows at 0.57 ms locally, times
  5.
- **Season-wide rows sent, 3 s** (believed): the replay of 2026-03-21 sent 162,046 rows in
  61 publishes averaging 9.3 s each, building included, on Google's machines; sending
  2,440 rows in five batches is believed under 3 s.
- **Season-wide files rendered, 7 s** (believed, unit 1): 2.4 s locally less the score's
  own 1.1 s, times 5.
- **Files uploaded, index, live copies, 12 s** (believed, unit 1): the last uploads after
  the render (2,170 objects of about 6 KB, 32 at a time, `site_store.COPY_WORKERS`, mostly
  overlapping the render), then 11 parts, `manifest.bin` and up to 55 live copies.
- **Purge, 5 s** (believed): one request per cycle; Cloudflare's 2024 account of instant
  purge gives under 150 ms; the rehearsal measures it through the edge.
- **The API Worker's cache, 30 s** (code): a publish number up to 30 s old
  (`api-worker/src/cache.ts`, `IN_FORCE_MAX_AGE_MS`). The timed Upcoming routes are cached
  by the minute, 60 s (`TIMED_KEEP_MS`): those answers change with the clock, not with a
  score.
- **The page's own index and copy, 60 s** (the design: `INDEX_TTL_MS` and `FRESH_MS` at
  30 s each): for a file read through the index. A file at its live copy adds 30 s.

**Sums**, weeks 2 to 8, season-wide figures: API 61 + 41 + 5 + 15 + 7 + 7 + 3 + 30 = 169 s;
page loaded 61 + 41 + 5 + 15 + 7 + 7 + 7 + 12 + 5 = 160 s; within a visit 160 + 60 = 220 s.
A score's own changes: API 61 + 41 + 5 + 15 + 1 + 2 + 30 = 155 s; its files loaded 61 + 41 +
5 + 15 + 7 + 3 + 2 + 5 = 139 s; within a visit 199 s. With the pages' 60 s as built the
within-a-visit figure would be 280 s.

**Week 1**, every row (16,169) and every file (1,908 to 4,000) rewritten, files first:
renders 4.5 s locally times 5, 22.5 s; rows built and sent 37 s (the replay's 65 to 92 s
for 37,000 to 40,000 rows, scaled to 16,169); the cycle 5 + 15 + 22.5 + 37 = 80 s. API 61 +
80 + 5 + 15 + 22.5 + 37 + 30 = 251 s; page loaded 61 + 80 + 5 + 15 + 22.5 + 15 (uploads) + 2
+ 5 = 206 s; within a visit 266 s. At the replay's 39,916 rows the rows take 92 s, the
cycle 135 s and the API 360 s: that is the case where the season held every later match,
which the watcher does not.

**Batching season-wide figures cannot meet the page within a visit**: written every S
seconds they reach it in 61 + 30 + 5 + 15 + 7 + S + 7 + 7 + 12 + 5 + 60 = 209 + S, so S
at most 91 s with no margin; at 120 s, 329 s (Choice 1, b).

**A posted team list or schedule** on a day without play (Choice 2, b): TBA 61 + the
starter's ask 30 + the container's start 12 + the rebuild 120 (which asks and computes) +
the score-like own rows 7 + 3 + the API 30 = 263 s; a page within a visit 61 + 30 + 12 +
120 + 7 + 7 + 7 + 12 + 5 + 30 to 60 = 291 to 321 s. On a watch day the same chain as a
score. Events 8 to 60 days out add up to 270 s (asked every 5 minutes, not 30 s); further
out, up to 1,770 s.

**What the rehearsal measures**: from each appearance's wall time at the stand-in (its
`post_result_time` on the moved clock, the edge age drawn inside it; for a posting, its
posting time) to: the row store's commit and the purge (`written.jsonl` against the
stand-in's appearance); the first API answer showing it (`GET /v3/match/{key}`, and for
postings `/v3/team_events?event=…` and `/v3/matches?event=…`, every 15 s,
`backend/matchday/load/watch.py`); and the first read through the edge, at the rehearsal's
data address, of the event's live copy and of a team's file through the index, every 15 s.
Each lateness read every 15 s can be up to 15 s late, inside every margin above. The
pages' own 30 s and 30 s are added from the pages' code. Timing is judged on the
real-pace hours only (rate 1 of the clock plan).

## Cost through the year

**The calendar** (measured from the recording's 362 events and every 2026 match with a
`post_result_time`): 215 season events; 2,401 scored matches in week 1 and 15,971 in weeks
2 to 8; 4,066 hours inside some event's window by the mirror's rule (start date less 14 h
to end date plus 12 h, `backend/src/data/router.py` `events_in_play`), touching 196
calendar days; 169 days with none. About 5,500 scored offseason matches publish too, each
changing its own event's rows and files only: under the free allowances.

**Publishes** (measured by counting windows of the cycle's length holding at least one
score): 12,333 with 41 s cycles in weeks 2 to 8 and 80 s cycles in week 1.

**Per publish** (believed between measured points): files and rows of a publish of k
scores, interpolated linearly between the one-score figures (2,200 files, 2,513 rows) and
the 23-score figures (3,674, 5,772), held beyond 23; a week-1 publish 1,908 files and 16,169
rows; 67 Class A writes for the index and live copies.

- **Week 1's rows**: the replay's first publish of 2026-03-07 changed 39,916 rows, of
  which 23,747 were later matches not yet posted at that time (DEPLOY.md §3, "The replay
  overstates production's volume"): 16,169 when the season holds only posted schedules.
- **Rows written per row sent**: 680,755 for 162,046 in the replay of 2026-03-21: 4.20.

**Prices** (Cloudflare's pages, read Tue 2026-12-22): R2 Class A $4.50 a million after 1
million a month, Class B $0.36 a million after 10 million; Durable Object rows written
$1.00 a million after 50 million a month; containers $0.0000025 a GiB-second of memory and
$0.00000007 a GB-second of disk while running, $0.000020 a vCPU-second of active CPU.

**Writes**, a year: prepared files $110; rows $105 (week 1 at 16,169 rows), $188 at 39,916
with its 135 s cycles. The earlier figures for comparison, all at 30 s publishes: files
$125, rows $150 / $340; season-wide figures every 120 s: files $68, rows $64 / $175;
season-wide figures in their own files: files $8; ranks computed by the API Worker: rows
$82 / $271. At the recorded Saturday's volume on 40 event days (63,000 matches, 3.5 times
2026's), 30 s publishes would cost $352 in files and $281 in rows.

**The container**: 4,066 hours. Hourly: memory $0.009 a GiB, disk $0.002, CPU while asking
believed 2% of a vCPU $0.0015: $0.0215 at 2 GiB, $0.0395 at 4 GiB: $87 to $161. CPU for
computing: 12,333 cycles at up to 50 CPU-seconds, about $17. Total $104 to $178.

**Other days**: the starter's asking and purges are Worker subrequests and Durable Object
alarms (about 1 million a year, inside the plan's million a month); its duration about 0.2
million GB-seconds a year, inside the 0.4 million a month included. The watcher's starts
on other days: a few a day of about 12 minutes, believed $2 to $8.

**The nightly pass**: 365 nights, about 10 minutes at 4 GiB and 1 vCPU busy: $0.025, $9.

**R2 reads after purges**: each purge makes each Cloudflare location that serves the file
read it once from R2. Bound: 56 addresses, 100 locations, 12,333 cycles: 69 million Class
B in two months, $18; with readers in a few locations, nothing beyond the free 10 million.

**Durable Object time and superseded files**: the server design's $0 to $8 a month for the
row store's and the client queues' time, and up to $2.22 a month for superseded files.

**The year**: $60 + $104 to $178 + $2 to $8 + $9 + $110 + $105 to $188 + $0 to $18 + $0 to
$123 = $390 to $694.

## Risks and what is done about each

- **Speed**: the factor of 5 is the production service's, shared with API requests; a
  dedicated vCPU is believed nearer the local figures. Unit 1 measures a whole cycle.
- **API latency with frequent writes**: the replay slice of 2026-03-21 timed reads during
  its publishes: lookups' 99th percentile 739 ms, bulk pages' 935 ms. The watcher writes
  about 14 times as often on such a day; the rehearsal's rule 2 judges it.

## How it is proven

### Contained tests

- **The slice**: the repository's recorded slice of the Saturday
  (`backend/tests/data/matchday/2026-03-21/`, 4 events, 1.1 MB) through the stand-in on a
  moved clock with its corrections on, the watcher cycling with its settings set small and
  the clock moved by the test (`clock._wall_s`), fake R2 (`site_store.FakeMirror`), fake
  row store (`tests/fake_row_store.py`). After every cycle the fake row store's rows and
  the fake bucket's files (resolved through `manifest.bin` as pages do) are compared byte
  for byte with a whole-season computation of the same moment. The slice is played across
  a night: the clock moves to the next morning, the nightly pass takes the saved point, and
  a second morning of recorded matches (the slice's events moved one day) runs from it.
- **The digest covers the rating's inputs**: for each field the rating code reads of a
  match before the saved point (scores, breakdown, teams, time, comp level, event), a test
  changes it and asserts that `inputs_digest` moves, after the row store's field-by-field
  test.
- **Week 1**: unit 2 looks in `tests/data/tba/` for a recorded week-1 event; with one,
  the scenario uses it, otherwise it re-dates a recorded event to week 1 and says so in
  the test. Every score must force the whole-season computation and match it.
- **Each break** has a test that makes the change and asserts the reason and the equality.
- **The whole Saturday**: the rehearsal's contained mode over the whole day
  (`make matchday-local`), compared at the day's end and at 12 points (every hour, and the
  cycles after each break). It needs the recording and production's past seasons, which
  are not in the repository, so it runs as the rehearsal's contained run.

### The stand-in's posting scenario

The recording holds one final answer per path (1,514 paths fetched Mon 2026-12-21): no team
list is ever empty and no schedule is posted before its event starts. The scenario: for
the 36 events that start the week after the recorded day, times during the day (drawn
from the run's seed) at which `teams/simple` turns from `[]` to the recorded list, keeping
its first ETag as TBA did, and at which `matches` turns from `[]` to the recorded
qualification schedule, unscored. Believed: that TBA posts these whole at once. Half the
postings fall in a stretch in which the conductor stops the watcher (the grant's calendar
for the rehearsal marks it as without play), so the starter's asking and the watcher's
start are measured.

### The rehearsal's rules for the watcher

| Rule | Passes when |
|---|---|
| 1. The watcher's own part | every change's rows committed within 270 s and files purged within 235 s of its appearance at the stand-in |
| 2. API latency while writing | as built: 99th percentile at most 2 s ordinary and 5 s bulk over at least 200 answers in write windows |
| 3. Changes in the API | every score and posting visible within 300 s of its appearance |
| 4. Row store equals the tables | as built, at the day's end |
| 5. Changes in prepared files | read through the edge within 300 s less the page's own 30 s (live copy) or 60 s (through the index) |
| 6. Postings with the watcher stopped | rules 3 and 5 for the postings of the stopped stretch |
| 7. A restart | one deliberate stop of the instance mid-afternoon; the gap to ready and the lateness of that gap's changes are printed, not judged |

In the plain-process run (no starter, no purge) rule 5 reads the bucket through the S3
interface and adds the edge's 60 s; the run in a container reads through the edge.

## Running beside production until the cutover

- The watcher is a new package, `backend/src/watcher/`, with its own entry
  `python -m src.watcher`; `backend/main.py` and the tick's modules do not import it.
- The rehearsal's resources (`backend/matchday/matchday.env`): Google bucket
  `statbotics-matchday`, R2 `statbotics-matchday-site` and `statbotics-matchday-private`,
  Worker `statbotics-api-worker-matchday` with its row store. The watcher's container
  application, the starter and the rehearsal's data address are rehearsal-named
  (`statbotics-watcher-matchday`, `data-matchday-statbotics.popcornpenguins.com`), so the
  rehearsal's name checks in `deploy.sh` and `make ship` accept them and refuse every
  other.
- The settings guard and the R2 guard refuse any production bucket or row store for a
  rehearsal process (`backend/src/settings.py` `rehearsal_problems`, `rehearsal_r2_bucket`;
  `site_store.R2Mirror`). The watcher's store opens R2 only through `R2Mirror`
  (`tests/test_r2_openers.py`). The rehearsal's starter purges only its own data address.
- Each rehearsal run empties the `watcher/…` keys and the row store's records in the
  rehearsal's private bucket before it starts.
- The past seasons' copy is made once from production's tables; past seasons do not change
  during a rehearsal. At the cutover every past-season reprocess writes it.

## Credentials

| Need | What exists |
|---|---|
| Deploy the starter, the containers, push the image | the deploy token and account id; done on Wed 2026-12-16 |
| Purge the fixed addresses | the deploy token, held by the starter as a Worker secret; the zone lists `#cache_purge:edit` for it (read Wed 2026-12-23) |
| The rehearsal's data address | the deploy token, which edits the zone's DNS and made the rehearsal's Worker address; unit 7 attaches the address to the rehearsal's bucket |
| Read and write R2 from the container | the R2 key the rehearsal holds (the account's key, owner's decision Tue 2026-12-22) |
| Send rows | the rehearsal row store's token |
| Ask the stand-in, and in production TBA | the stand-in's key; TBA's key as the server holds it, copied into the starter's and the watcher's secrets at the cutover |
| Sentry | the rehearsal's project |

Not needed: a Google credential in the container, a purge-only token, a GitHub secret.

## Choices for the owner

- **Choice 1**: (a) $110 + $105 to $188 in writes; (b) $68 + $64 to $175. (b)'s lateness
  above. Years: (a) $390 to $694; (b) $60 + $104 to $178 + $2 to $8 + $9 + $68 + $64 to $175
  + $0 to $18 + $0 to $123 = $307 to $639.
- **Choice 2**: (a) 4,694 more hours at $0.0215 to $0.0395, $101 to $185; the chain as on
  a watch day.
- **Choice 3**: a standby holds the same memory and computes the same; it costs what the
  watcher's container costs.
- **Choice 4**: (b) asks about 362 events' matches and team lists every 30 s in January and
  February, about 25 requests a second, from the starter's Durable Object.

## The later improvement

- **Season-wide figures in their own files**: one file per season for every team's ranks,
  percentiles and normalised EPA, one for the year's metrics and percentiles. A cycle then
  renders the score's own 30 files and the season files; the 7 s of season-wide rendering
  and most of the uploads leave the cycle.
- **Ranks at read**: the public API's `team_years` and `team_events` carry `epa.ranks` and
  `epa.norm`; computing them in the API Worker from the season's EPA column, byte for byte,
  removes 2,440 of a score's 2,513 rows. Week 1 still rewrites every row.

## Differences from the code as built

The design's list is complete. The files each item touches:

1. `backend/src/data/router.py`, `backend/src/data/main.py` (unchanged until the cutover).
2. `backend/src/data/epa/calc.py`, `backend/src/models/epa/main.py`,
   `backend/src/models/template.py`.
3. `backend/src/row_store/record.py`, `backend/src/google/state_objects.py`,
   `backend/src/watcher/store.py`.
4. `backend/src/watcher/`, `watcher-starter/`.
5. `api-worker/src/row_store/`.
6. `frontend/src/api/core/reader.ts`, `frontend/src/api/core/freshness.ts`, at the cutover.
7. `backend/matchday/`, `docs/superpowers/rig/deploy/matchday.mk`, `deploy.sh`.
8. [The server design](2026-12-16-server-on-cloudflare-design.md), sections "The pipeline
   container and the watcher", "What you need to do" and "Expected latency: pages".
9. `backend/src/failures/sources.json` and the kinds in `backend/src/failures/`.
10. The server design's section "Cost through the year".

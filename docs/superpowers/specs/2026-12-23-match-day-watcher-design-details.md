# The match-day watcher: details

The backing for [the design](2026-12-23-match-day-watcher-design.md), sectioned like it:
the figures and how each was obtained, the code seams with their file paths, and the
interfaces between the units of [the plan](../plans/2026-12-23-match-day-watcher-plan.md).
Terms are the design's. Paths are relative to the repository's root.

Figures carry one of three marks: **measured** (obtained with the repository's real code or
on the real service, method stated), **seen** (observed in an answer or a log), and
**believed** (inferred or taken from documentation; the first suspects when the rehearsal
disagrees).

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

- **What the qualification score forces through its own data**: the event's file, the six
  teams' files, the files of the six teams' upcoming events (at most about 10),
  `events/2026`, the season list, the season parts holding the six teams and the top-100
  file, `home/live` and the Upcoming files, and 4 record files: about 30 files, 2.0 MB. Its
  rows: 1 match, 6 team years, 16 team events, 1 event, 27 later matches of the six teams,
  and the year and 6 events' field figures: about 75.
- **What changes only through season-wide figures**: 1,831 other teams' `team/{n}` files
  (ranks, percentiles, normalised EPA for about 140), and 342 other events' `event/{e}`
  files, which embed the year object whose `metrics` move with every scored match; 1,831
  team years and 608 team events in the rows.
- **Week 1**: one score moves the season's score average (117.57 to 117.66), so every
  starting rating, every event file and every row truly changes.

### Asking TBA

| Asked | When | Condition | Why |
|---|---|---|---|
| `event/{key}/matches` | every poll, each playing and upcoming event | `If-None-Match` | scores and schedules |
| `event/{key}/teams/simple` | every poll, each playing and upcoming event | none | TBA's ETag for this path stayed the same while 2026wvrox's list went from 0 to 30 teams (`backend/CLAUDE.md`, "TBA ETags are NOT content fingerprints") |
| `event/{key}/rankings` | when the event's matches changed | `If-None-Match` | ranks follow scores |
| `event/{key}/alliances` | when the matches changed, and every poll between the last qualification match and the first playoff match | `If-None-Match` | alliances are chosen with no match changing |
| `events/{year}` | every poll | `If-None-Match` | new events, moved dates |
| `event/{key}/teams/simple` of every other event of the season | once an hour, spread over the hour | none | registrations change weeks ahead; constraint 6 asks more than daily |

- **Upcoming** is 7 days before an event's first day: competition events start each week,
  so a week ahead holds the next weekend's events; events further out are covered hourly.
- **Volume on the recorded Saturday** (measured from the recording): 38 events played, 22 at
  once at the median and 38 at the peak about 12:15 PT; 36 events started the next week.
  Per poll: 38 + 36 matches requests, as many team lists, plus rankings and alliances for
  the events that changed: about 150 requests per 30 s at the peak, 5 a second for a moment
  and about 3 a second sustained. The tick asked 124 per 5 minutes.
- **Answer sizes** (measured): matches median 180 KB, largest 212 KB; rankings 6.7 KB;
  alliances 2.1 KB; team list about 8 KB; `events/2026` 344 KB. A 304 carries no body.
- **Answer times** (measured by the recorder in December, not on a match day): median 219
  ms, 90th percentile 302 ms, 99th 663 ms. Asked 10 at a time, 150 requests take 15 rounds
  of at most 0.66 s; the matches requests, which carry the scores, go first, in 8 rounds:
  about 5 s (believed).
- TBA states no rate limit. Its answers carry `Cache-Control: public, max-age=61` and are
  served by its own Cloudflare cache, so a repeat within the minute costs TBA little. A 429
  is the note `tba-limited` as built (`backend/src/tba/main.py`).
- **The stand-in for the rehearsal** serves the same paths with the same headers
  (`backend/matchday/stand_in/app.py`): weak ETags, the first ETag of a team list kept
  whatever the body, `max-age=61`, and bodies up to 61 s old.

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

The production service ran the same Python 3 to 5 times slower (2 shared vCPUs, the
repository's own measurement); the chain takes 5 times, 15 s, until the container is
measured.

**What the saved point holds**: the model's `epas`, `counts` and `_sandboxes`, and the
season's objects as they stood after the last match, in the season's order
(`src/data/match_order.py` `season_order`), before the day's first unfinished match; the
point's index in that order; and a digest of every input the matches before it were rated
from (each match's teams, scores and place in the order, the team years seeded by
`start_season`, the season's averages). It is saved compressed in the private bucket. The
model's `defaultdict(lambda: init_rating)` (`src/models/epa/main.py:102`) and its peers
become named factories so the state pickles; the season's objects already pickle in the
snapshot (`src/google/snapshot.py`).

**When it is taken**: by the nightly pass, before the day's matches; by the watcher after
its rebuild at start; and after every whole-season computation.

**Equivalence** (measured): for the qualification, playoff and busy cases the model's state
at the day's start was compared by value between the season before and after the score
(every rating, count and sandbox, and the earlier matches' recorded `pre_epas` and `epas`):
identical. In week 1 it differs, as it must.

**What forces a whole-season computation**, each detected by comparing what TBA answered
with what the watcher holds:

| Change | Why the saved point no longer holds | Cost in the chain |
|---|---|---|
| any score at a week-1 event | `avg` takes the season's means from week 1; every starting rating follows | 1.5 s more locally, inside the chain's 15 s |
| a corrected score of a match before the point | that match was rated into the state | the same |
| a match placed before the point by the season's order (a moved time, a replay) | the order before the point changed | the same |
| a team list change, or a new team in the season | `start_season` seeds team years | the same |
| a new event or changed event dates | the season's order and its seeds can change | the same |
| a new release | code or model may differ | the rebuild at start |

The whole-season computation is the same code as the tick's (`src/data/epa/calc.py`
`process_year`); both paths give the same result, which the tests compare at every poll.

### Writing

- **Rows**: `send.plan_publish` and `send.send_plan` as built (`backend/src/row_store/send.py`):
  each object's input digest, rows built only where the digest differs, sent only where
  the answer's hash differs from the last-sent record, batches of 500 with 0.05 s pauses
  (`ROW_STORE_BATCH_ROWS`, `ROW_STORE_PAUSE_S`), then the commit, which advances the
  publish number the API Worker's cache follows. The watcher calls it after every poll
  that saw a change, with no budget cut short: rows not sent stay owed in the ledger as
  built and go with the next publish.
- **Prepared files**: rendered by the renderers `storage.write_objs` calls, with the past
  seasons' team years for team pages held in memory (the full render's DuckDB read of every
  season, 11.2 s, happens once at start), compared by digest with the watcher's record of
  what was published, and written to the site bucket as versioned objects through
  `site_store.mirror_put`; then the team parts and `manifest.bin` through
  `site_store.publish_index`, then the live copies through `site_store.sync_live_copies`.
  The watcher holds the manifest object `publish_index` takes in memory and persists it in
  the private bucket in place of Google's `manifest.json`.
- **Side by side**: rows and files are written by two threads after each computation. A
  failure in one is recorded and does not stop the other. A poll's next computation waits
  for both writers to finish, so a writer never sends an older result after a newer one.
- **Superseded files**: every publish leaves the replaced versions of the files it wrote;
  about 23 million a competition season. Their removal is the server design's twice-yearly
  removal (its section "Superseded files are removed").

### Where it runs

- **The container**: 1 vCPU, 2 to 4 GiB, 8 GB disk, a custom instance under the
  `durable_object` scheduling policy, whose Durable Object picks image and size at each
  start (Cloudflare's documentation, read Tue 2026-12-22; the policy is in public beta).
  Memory, believed: the live season's objects 313 MB (measured), the row store's records and
  digests about 225 MB (measured as built), the past seasons' team years for team pages,
  and a second copy of the season during a whole-season computation. The plan's first unit
  measures the peak and sets the size.
- **The image**: `python:3.11-slim` for linux/amd64 with the backend's packages, built and
  pushed to `registry.cloudflare.com` with crane and wrangler's registry credentials, no
  Docker daemon: done once on Wed 2026-12-16 with the deploy token (93.2 MB compressed;
  [the container measurements](../research/2026-12-16-server-on-cloudflare/containers.md)).
- **Cold start** (measured Wed 2026-12-16): first answer 3.3 to 3.6 s at the median on a
  restart, 5.6 s under a new name, 12 s at most.
- **The starter**: a TypeScript Worker with one Durable Object, whose alarm
  (at-least-once, re-armed from `alarm()`) runs every 30 s. On a watch day it keeps the
  watcher's container running, renewing its inactivity timeout; at the day's end it asks
  the watcher to stop. On other days of a live season it asks TBA for each upcoming event's
  matches and team list, keeps a SHA-256 of each body, and starts the watcher when one
  differs; it does not read the answers' content. At 03:00 PT after a watch day it starts
  the nightly pass. It grants the write right (below).
- **The plain process**: `python -m src.watcher` with the same settings, run in the
  rehearsal as a Cloud Run job of its own (a job keeps its processor; a Cloud Run service
  is throttled between requests, `backend/CLAUDE.md`, "No work after an answer").

### The nightly pass

- At 03:00 PT, the quietest hour for North American events; in the running watcher if an
  event is still being watched (events abroad), otherwise in a container the starter
  starts for it.
- Asks TBA without conditions for every event of each live season: about 1,500 requests,
  about 40 s at 10 at a time (believed from the answer times).
- Computes each season whole, renders every prepared file, builds every row, and compares
  them with the watcher's records and, through the row store's check as built
  (`send.check_season`), with the row store. It writes the season's tables (Parquet, as
  `src/google/parquet.py` builds them) to the private bucket and takes the saved point.
- A difference is the failure `watcher-differs` naming the table or file, and the
  whole-season result is written. The pass runs with 4 GiB if the first unit shows the
  watcher's size cannot hold a second season copy and a full render.

### Starting and restarting

**The rebuild** (believed, each step measured locally unless marked): read the saved point
(56 MB compressed) and the records from the private bucket; read the past seasons' team
years (11.2 s locally); ask TBA afresh (about 5 s); compute each live season whole (3.0 s);
render and compare every file (4.5 s); digest every row (1.7 s). About 25 s locally,
believed up to 2 minutes in the container until the first unit measures it. Nothing is
written before it ends.

**The write right**: the starter's Durable Object grants it to one watcher at a time
(`POST /lease`, held 30 s, renewed every 10 s). A watcher writes nothing without a held
right and stops writing when a renewal fails (failure `watcher-lease-lost`). As a second
guard, the watcher's write of `manifest.bin` and of its private manifest object is
conditional on the version it last wrote, so a second writer's write fails and is
recorded.

**A deploy**: under the `durable_object` policy a deploy does not replace running
instances (measured Wed 2026-12-16). The new release's starter starts a new watcher beside
the old one; when the new one answers ready, the starter moves the write right to it and
asks the old one to stop at the end of its poll.

**A host restart**: the Durable Object sees the container gone at its next alarm (within
30 s), starts a new one, which rebuilds. No restart was seen in 85 minutes of measurement;
Cloudflare documents restarts at an irregular cadence and no rate.

### When a write fails

- A row batch: three tries as built (`client.TRIES`), then `row-store-failed` naming the
  table; the rows stay owed and the next publish sends them.
- A file write: five tries as built in the R2 client, then `write-failed` naming the path;
  the index is not written for that publish, so pages keep reading the previous versions,
  and the next publish writes the file again because it still differs from the record.
- **The bounds of `watcher-behind`**, from the chain: a page loaded within an open visit
  leaves 300 − 61 − 30 − 120 = 89 s from the poll that saw a change to the files' write;
  the API leaves 300 − 61 − 30 − 30 = 179 s to the rows' commit. A change still unwritten
  at those ages has already broken constraint 3 for someone, so it is a failure, recorded
  with its subject (a prepared file's path, `row_store/{year}`).
- The tick's bounds (`row-store-owed` after 15 minutes, `live-copy-behind`) stay as built.

### Interfaces between the units

Settled here before any unit starts; a unit that needs another shape changes this section
first.

**The engine** (unit 2, `backend/src/watcher/engine.py`):

```python
class SavedPoint:            # what the saved point holds
    year: int
    index: int               # place in season_order of the first match after it
    inputs_digest: str       # digest of every input of the matches before it
    def dumps(self) -> bytes: ...
    @staticmethod
    def loads(raw: bytes) -> "SavedPoint": ...

def take(year: int, objs: objs_type, model: EPA) -> SavedPoint: ...
def breaks(point: SavedPoint, before: objs_type, after: objs_type) -> Optional[str]:
    """None when the saved point still holds for `after`, else the reason (a key of the
    table above: 'week1-score', 'correction', 'reordered', 'roster', 'events', 'release')."""
def compute(year: int, objs: objs_type, point: Optional[SavedPoint]) -> objs_type:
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

Keys: `watcher/{year}/saved_point.pkl.zst`, `watcher/{year}/manifest.json` (the object
`publish_index` takes), `watcher/{year}/published.json` (path to digest and version),
`state/row_store/main/{year}/{table}.json` and `state/row_store/main/owed.json` (the
row store's records, read and written through this store when the process is the watcher),
`watcher/parquet/{year}/{table}.parquet`, `watcher/parquet/past/team_years.parquet`.

**The watcher and the starter** (units 4 and 5): the container answers on port 8080
`GET /ready` (200 once rebuilt, 503 before), `POST /stop` (ends the current poll, releases
the write right, exits 0) and `POST /nightly` (runs the nightly pass inside the running
watcher). The starter answers the container at an intercepted host `starter.internal`:
`POST /lease {"instance": id}` gives `{"token": t, "until_ms": n}` or 409 naming the
holder; `POST /lease/renew {"token": t}` gives the new `until_ms` or 409. Settings the
starter passes at each start: every setting `python3 -m src.settings --check watcher`
names, including the rehearsal's `CLOCK_PLAN`, `CURRENT_SEASON` and `TBA_URL` when it
starts the rehearsal's watcher.

**The watcher and the rehearsal** (units 4 and 6): the watcher's run lines (source
`watcher`, one finish line a poll with `poll_s`, `changes`, `scores_seen`,
`rows_upserted`, `rows_written`, `files_written`, `class_a`, `whole_season` (the reason
or empty), `behind_s`); the private object `watcher/{year}/seen.jsonl`, one line per change
first seen (`path`, `seen_ms`); the row store's meta as built. Settings as numbers the
tests set small: `WATCHER_POLL_S` (30), `WATCHER_UPCOMING_DAYS` (7),
`WATCHER_OTHER_TEAMS_S` (3600), `WATCHER_LEASE_S` (30), `WATCHER_RENEW_S` (10).

## How late a score can be

**Each link, worst case:**

- **TBA's own cache, 61 s** (seen): `Cache-Control: public, max-age=61, s-maxage=61` and
  `cf-cache-status: HIT` on TBA's answers, Mon 2026-12-21. A poll can read a copy made
  just before the score.
- **Poll interval, 30 s**: the design's figure, inside the owner's "about every 30 to 60
  s". Asking faster gains at most the phase against TBA's 61 s.
- **Asking TBA, 5 s** (believed): above, "Asking TBA".
- **Computing, 15 s** (believed): the whole season, 3.0 s locally, times 5. The saved point
  takes 1.5 s; the chain counts the whole season so that a whole-season computation is
  inside it.
- **Rows, 23 s** (measured): the replay of 2026-03-21 on the production job (Thu
  2026-12-17; [DEPLOY.md §3](../rig/deploy/DEPLOY.md), "The replay"): 61 publishes of one
  minute's matches each, 162,046 upserts, 9.3 s a publish on average, 22.5 s the longest,
  building included. In week 1 the replay's publishes of 37,000 to 40,000 rows took 65 to
  92 s.
- **Files rendered, 23 s** (believed): a full render 15.7 s locally, of which 11.2 s is the
  DuckDB read the watcher does once; 4.5 s times 5. Only the changed files: 2.4 s
  locally.
- **Files written, 20 s** (believed): 2,200 to 3,674 objects of about 6 KB, 32 at a time
  (`site_store.COPY_WORKERS`), then 11 parts, `manifest.bin` and up to about 55 live
  copies. Not measured: R2 write times from a container.
- **Cloudflare and page copies**: the API Worker uses a publish number up to 30 s old
  (`api-worker/src/cache.ts`, `IN_FORCE_MAX_AGE_MS`); a prepared file's live copy and the
  index carry `max-age=60` (`site_store.LIVE_CACHE`, `INDEX_CACHE`), and an overwritten
  file was seen served old at 51 s and new at 62 s; a page asks for them with `no-cache`
  and keeps the index it read for 60 s within a visit
  (`frontend/src/api/core/reader.ts`, `INDEX_TTL_MS`). So a page loaded fresh adds 60 s and
  a page reached by moving within an open visit up to 120 s for a file read through the
  index (team files, settled events). The API's timed routes (the Upcoming lists) are cached
  by the wall minute, 60 s (`TIMED_KEEP_MS`).

**Sums**, weeks 2 to 8: API 61 + 30 + 5 + 15 + 23 + 30 = 164 s; page loaded 61 + 30 + 5 +
15 + 23 + 20 + 60 = 214 s; within a visit 274 s. Week 1: API 61 + 30 + 5 + 15 + 92 + 30 =
233 s; pages as weeks 2 to 8 (1,908 files a score).

**A posted team list or schedule**: a watch day, the same chain. Another day (Choice 2, b):
TBA 61 + the starter's poll 30 + container start 12 + rebuild 120 (believed; it asks and
computes) + rows 23 + cache 30 = 276 s to the API; + files 23 + 20 + 60 or 120 = 326 to
386 s to the pages.

**After a host restart**: the gap adds the alarm's 30 s at most, the start's 12 s and the
rebuild's 120 s (believed) to the scores that appeared during it.

**What the rehearsal measures**: from each appearance's wall time at the stand-in (its
`post_result_time` on the moved clock, with the edge age drawn inside it) to the first API
answer showing it (`GET /v3/match/{key}` every 15 s, as built, `backend/matchday/load/watch.py`),
and to the first read of the event's live copy, through the S3 interface with the
rehearsal's key every 15 s, showing it; then the seen 60 s, or 120 s for files read through
the index, is added, since the rehearsal's site bucket has no page address. Timing is
judged on the real-pace hours only (rate 1 of the clock plan), as the rehearsal as built
judges it.

## Cost through the year

**The calendar** (measured from the recording's 362 events and every 2026 match with a
`post_result_time`): 215 season events; 2,401 scored matches in week 1 and 15,971 in weeks
2 to 8, on 46 days; 135 days within some event's dates (watch days), 196 with 2 days before
each event, 280 with 7 days.

**Publishes** (measured by counting 30 s windows holding at least one score's
`post_result_time`): 13,899 in the competition season, 1,899 of them in week 1. The
recorded Saturday: 867 publishes for 1,572 scores at 30 s, 611 at 60 s, 375 at 120 s.

**Per publish** (believed between measured points): files and rows changed by a publish of
k scores, interpolated linearly in k between the one-score figures (2,200 files, 2,513
rows) and the 23-score figures (3,674 files, 5,772 rows), held at the latter beyond 23. A
week-1 publish: 1,908 files and 16,169 or 39,916 rows. Per publish also 67 Class A writes
for the index (1 `manifest.bin`, 11 parts, about 55 live copies).

- **Week 1's rows**: the replay found 39,916 rows changing at the first publish of
  2026-03-07, of which 23,747 were later matches not yet posted at the time (DEPLOY.md §3,
  "The replay overstates production's volume"): 16,169 if the season holds only posted
  schedules, as the watcher does.
- **Rows written per row**: 680,755 written for 162,046 upserts in the replay of
  2026-03-21: 4.20, the row store's indexes.

**Prices** (Cloudflare's pages, read Tue 2026-12-22): R2 Class A $4.50 a million after 1
million a month; Durable Object rows written $1.00 a million after 50 million a month;
containers $0.0000025 a GiB-second of memory and $0.00000007 a GB-second of disk while
running, $0.000020 a vCPU-second of active CPU.

**Writes by candidate**, a year (the competition months each take their own allowance):

| Way of writing | Prepared files | Rows (week 1 at 16,169 / 39,916) |
|---|---|---|
| Everything changed, every 30 s poll | $125 | $150 / $340 |
| Everything changed, every 60 s poll | $97 | $108 / not computed |
| Own data every 30 s, the rest every 60 s | $99 | $108 |
| Own data every 30 s, the rest every 90 s | $81 | $83 |
| Own data every 30 s, the rest every 120 s | $68 | $64 / $175 |
| Season-wide figures in their own files, every 30 s | $8 | as above |
| Ranks computed by the API Worker, every 30 s | as above | $82 / $271 |

At the brief's basis of 40 event days at the recorded Saturday's volume (63,000 matches,
about 3.5 times 2026's 18,372): every 30 s, files $352 and rows $281; the rest every
120 s, $161 and $85; season-wide figures in their own files, $4.

**Only every poll meets constraint 3 for pages.** Season-wide figures written on an
interval S reach a page by 61 + 30 + 5 + 15 + S + 20 + 60 = 191 + S seconds when loaded,
251 + S within a visit: S at most 49 s for the visit case, which saves nearly nothing over
every poll. The interval is therefore Choice 1's trade-off, not a free saving.

**The container**: 135 watch days of 24 h = 3,240 h. Hourly: memory $0.009 a GiB, disk 8 GB
$0.002, CPU while polling believed 2% of a vCPU $0.0015: $0.0215 at 2 GiB, $0.0395 at
4 GiB: $70 to $128. CPU for computing: 13,899 publishes at about 60 CPU-seconds (computing,
rendering, rows, believed) = 232 CPU-hours: $17. Total $87 to $145.

**The nightly pass**: 135 nights, about 10 minutes at 8 GiB worst: $0.025 a night, $4.

**The starter**: alarms every 30 s on 145 days are 418,000 requests a year, inside the
plan's million a month; the requests to TBA are subrequests.

**Durable Object time and superseded files**: the server design's estimate of $0 to $8 a
month for the row store's and the client queues' time, and up to $2.22 a month for
superseded files at the season's end: $0 to $123.

## Risks and what is done about each

- **Memory and speed**: the measured figures are local (aarch64, 8 CPUs by quota) and the
  factor of 3 to 5 is the production service's, shared with API requests. A dedicated vCPU
  in a container is believed closer to the local figures; the first unit measures it.
- **The 26 s margin**: the links behind it that are believed are the render (23 s) and the
  writes (20 s). Rendering only the files whose inputs changed takes 2.4 s locally; writing
  with more parallel requests is bounded by R2's one write a second per key only.
- **API latency with frequent writes**: the replay slice of 2026-03-21 timed reads during
  publishes: lookups' 99th percentile 739 ms, bulk pages' 935 ms, none failed. The watcher
  writes about 867 times on such a day where the replay wrote 61 times in its slice, so the
  share of time with a write open grows; the rehearsal's rule 2 judges it.
- **Week 1**: rows take 65 to 92 s a publish at 40,000 rows on the production job; within
  the API's 300 s at 233 s.

## How it is proven

### Contained tests

- **The slice**: the repository's recorded slice of the Saturday
  (`backend/tests/data/matchday/2026-03-21/`, 4 events, 1.1 MB) through the stand-in on a
  moved clock, the watcher polling with `WATCHER_POLL_S` set small and the clock moved by
  the test (`clock._wall_s`), fake R2 (`site_store.FakeMirror`), fake row store
  (`tests/fake_row_store.py`). After every poll the fake row store's rows and the fake
  bucket's files (resolved through `manifest.bin` as pages do) are compared byte for byte
  with a whole-season computation of the same moment (`process_year`, the renders,
  `rows.with_boards(build_rows(...))`).
- **Week 1**: a contained scenario from recorded data with at least one week-1 event
  (`tests/data/tba/`); where none is recorded, a recorded event is re-dated to week 1. Every
  score must force the whole-season computation and match it.
- **Each break of the saved point** has a test that makes the change and asserts the
  reason `breaks` gives and the equality afterwards.
- **The whole Saturday**: the rehearsal's contained mode over the whole day
  (`make matchday-local`, from the folder `make matchday-fetch` fills), comparing at the
  day's end and at 12 points: every hour on the hour, and the polls after each break.
  This needs the recording and production's past seasons, which are not in the repository,
  so it runs as the rehearsal's contained run, not in the suite.

### The stand-in's posting scenario

The recording holds one final answer per path (1,514 paths fetched Mon 2026-12-21): no team
list is ever empty and no schedule is posted before its event starts. The scenario: for
the 36 events that start the week after the recorded day, chosen times during the day
(drawn from the run's seed, 06:00 to 20:00 PT) at which `teams/simple` turns from `[]` to
the recorded list, keeping its first ETag as TBA did, and at which `matches` turns from `[]`
to the recorded qualification schedule, unscored. Believed: that TBA posts these whole at
once. The rehearsal measures each posting to the API (`/v3/team_events?event=…`,
`/v3/matches?event=…`) and to the event's prepared file.

### The rehearsal's rules for the watcher

| Rule | Passes when |
|---|---|
| 1. Polls keep their interval | every poll of the real-pace hours starts 30 s after the one before, or when its writes end if they took longer; the count of delayed polls is printed |
| 2. API latency while writing | as built: 99th percentile at most 2 s ordinary and 5 s bulk over at least 200 answers in write windows |
| 3. Scores in the API | every appearance visible within 300 s |
| 4. Row store equals the tables | as built, at the day's end |
| 5. Scores in prepared files | the live copy shows the score within 300 s minus its 60 s edge copy, and the files read through the index within 300 s minus 120 s |
| 6. Postings | every posted team list and schedule meets rules 3 and 5 |
| 7. A restart | one deliberate stop of the watcher mid-afternoon; the gap to ready and the lateness of that gap's scores are printed, not judged |

## Running beside production until the cutover

- The watcher is a new package, `backend/src/watcher/`, with its own entry
  `python -m src.watcher`; `backend/main.py` and the tick's modules do not import it
  (a test checks the import graph).
- The rehearsal's resources (`backend/matchday/matchday.env`): Google bucket
  `statbotics-matchday`, R2 `statbotics-matchday-site` and `statbotics-matchday-private`,
  Worker `statbotics-api-worker-matchday` with its row store. The watcher's container
  application and starter Worker are rehearsal-named (`statbotics-watcher-matchday`), so
  the rehearsal's name checks in `deploy.sh` and `make ship` accept them and refuse every
  other.
- A process given `CLOCK_PLAN`, `CURRENT_SEASON` or `TBA_URL` is a rehearsal process; the
  settings guard and the R2 guard refuse any production bucket or row store for it
  (`backend/src/settings.py` `rehearsal_problems`, `rehearsal_r2_bucket`;
  `site_store.R2Mirror`). The watcher's store opens R2 only through `R2Mirror`, which
  `tests/test_r2_openers.py` enforces.

## Credentials

| Need | What exists |
|---|---|
| Deploy the starter, the container application and push the image | the deploy token and account id; the container measurements of Wed 2026-12-16 did each |
| Read and write R2 from the container | the R2 key the rehearsal holds (the account's key, owner's decision Tue 2026-12-22) |
| Send rows | the rehearsal row store's token |
| Ask the stand-in, and in production TBA | the stand-in's key; TBA's key as the server holds it, copied into the starter's secrets at the cutover |
| Sentry | the rehearsal's project |

Not needed: a Google credential in the container (state is in R2), the cache purge
permission (pages keep the 60 s edge copy), a GitHub secret (the image is pushed with
crane).

## Choices for the owner

- **Choice 1**: (a) is the "every 30 s" row of the writes table, (b) the "rest every 120 s"
  row. (b)'s lateness: API 61 + 30 + 5 + 15 + 120 + 23 + 30 = 284 s, week 1 353 s; pages
  61 + 30 + 5 + 15 + 120 + 23 + 20 + 60 = 334 s, 394 s within a visit. Years: (a) $60 +
  $87 to $145 + $4 + $125 + $150 to $340 + $0 to $123 = $426 to $797; (b) $60 + $87 to
  $145 + $4 + $68 + $64 to $175 + $0 to $123 = $283 to $575.
- **Choice 2**: (a) 145 more days of 24 h at $0.0215 to $0.0395 an hour, $75 to $137. (b)
  a few starts a day of about 12 minutes, believed. (c) 24 starts a day of about 3 minutes.
- **Choice 3**: a standby holds the same memory and computes the same; its cost is the
  container's.

## The later improvement

- **Season-wide figures in their own files**: one file per season for every team's ranks,
  percentiles and normalised EPA, one for the year's metrics and percentiles; a score then
  writes its own 30 files and the few season files: $8 a year on 2026's calendar, week 1
  included at a whole rewrite every 120 s. The sequence: add the files for every season
  (a reprocess or fill of each past season); ship pages that read them; wait 7 days from
  that ship's `shipped` step; ship writers without the embedded fields.
- **Ranks at read**: the public API's `team_years` and `team_events` carry `epa.ranks` and
  `epa.norm`; computing them in the API Worker from the season's EPA column, byte for byte
  as the pipeline does, removes 2,440 of a score's 2,513 rows. Week 1 still rewrites every
  row, because its ratings themselves move.

## Differences from the code as built

The design's list is the complete one. The files each item touches:

1. The tick: `backend/src/data/router.py`, `backend/src/data/main.py` (unchanged until the
   cutover).
2. `backend/src/data/epa/calc.py`, `backend/src/models/epa/main.py`,
   `backend/src/models/template.py`.
3. `backend/src/row_store/record.py`, `backend/src/google/state_objects.py` (a store per
   process), `backend/src/watcher/store.py`.
4. `backend/src/watcher/poll.py`; the tick's `check_year_partial` stays.
5. `backend/matchday/` (conductor, report, stand-in, load), `docs/superpowers/rig/deploy/matchday.mk`.
6. [The server design](2026-12-16-server-on-cloudflare-design.md), sections "The pipeline
   container and the watcher" and "Expected latency: pages".
7. `backend/src/failures/sources.json` and the kinds in `backend/src/failures/`.
8. The server design's section "Cost through the year".

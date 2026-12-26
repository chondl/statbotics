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

Prepared files, with season-wide figures in files of their own
([the season-file design](2026-12-23-season-file-design-details.md#counts), measured the
same way with the teams post-processed; its busy case is 22 scores, Sat 03-21 12:09 to
12:14 PT; the playoff score was not measured): one qualification score 45 files and 64
writes (2.7 MB); a busy 30 s cycle of 3 scores 91 and 117 (3.0 MB); 22 scores 337 and 384
(5.1 MB); one week-1 score 388 and 437 (5.9 MB), every event file changing with the
starting ratings. Writes are the files, the index, its team part files of changed team
files and the live copies of changed live files.

- **A score's own changes** (the qualification score): the event's file, the six teams'
  files, the files of the six teams' upcoming events (at most about 10), `events/2026`, the
  season list, the season parts holding the six teams and the top-100 file, `home/live` and
  the Upcoming files, and 4 record files: about 30 files, 2.0 MB. Rows: 1 match, 6 team
  years, 16 team events, 1 event, 27 later matches of the six teams, the year and 6 events'
  field figures: about 75.
- **Season-wide figures**: in the rows, 1,831 team years and 608 team events. In prepared
  files, the season figures file `season_figures/{year}` (the year object, whose `metrics`
  move with every scored match, and the normalised-EPA table) and the 11 team figures parts
  `team_figures/{year}.part={start}` (each team's current-season ranks, percentiles and
  normalised EPA), which pages join with the event and team files; no other team's or
  event's file changes for them.
- **Week 1 is forced by the rating code**: `backend/src/data/avg.py` `process_year` takes
  the season's means and spread from the completed matches with `week == 1`, and every
  team's starting rating is made from them (`get_init_epa` divides by `score_sd`). One
  week-1 score moved the score average from 117.57 to 117.66, so every starting rating,
  every prediction, every event file and every row truly changes. Rows are already sent
  only when their answer changed; in week 1 every answer changes.
- **The three week-1 row figures, once**: **17,624** is measured here, for a week-1 score on
  the season as the stand-in served it on Sat 2026-03-07 (an event's matches are empty
  before its start, believed to be how TBA serves unposted schedules): the figure the
  chain and the cost use; the container measurement reproduced it exactly. **33,850** is
  measured in a container for the season holding every later match unplayed, to 05-28
  (the stand-in refuses 2026bc's matches from 05-29): a case that does not arise, since
  match schedules are posted 24 hours or less before their matches (the owner, Wed
  2026-12-23), kept as a bound.
  **39,916** is measured by the replay of 2026-03-07 (DEPLOY.md §3, "The replay"), which
  held every later match of the whole season: the upper bound of the row cost.
  **16,169** is 39,916 less the replay's 23,747 unposted matches, derived and no longer
  used. Files: 388 measured for one week-1 score (above).

### Asking TBA

| Asked | How often | Condition | Why |
|---|---|---|---|
| `events/{year}` | every 30 s | `If-None-Match` | new events, moved dates; its ETag moves on event details |
| `event/{key}/matches`, events playing or starting within 7 days | every 30 s | `If-None-Match` | scores, schedules |
| `event/{key}/teams/simple`, the same events | every 30 s | none | TBA's ETag for this path stayed the same while 2026wvrox's list went from 0 to 30 teams (`backend/CLAUDE.md`, "TBA ETags are NOT content fingerprints") |
| matches and team list, events starting in 8 to 60 days | every 5 minutes | as above | registrations and early schedules |
| matches and team list, events further out | every 30 minutes | as above | constraint 6 asks far more than daily |
| `event/{key}/matches`, events ended and not settled | every 5 minutes | `If-None-Match` | corrections; settled is 84 h after the end date (`backend/src/site/freshness.py`) |
| `event/{key}/rankings` | when the event's matches changed, and every 30 s within its watch window once a match is scored | `If-None-Match` | ranks follow scores, and TBA's cache can answer them older than the matches; the tick reads an active event's rankings at every tick |
| `event/{key}/alliances` | when the matches changed, and every 30 s within the watch window once the qualification matches are over (or there are none) | `If-None-Match` | alliances are chosen with no match changing |
| every event of each live season | each night | none | the nightly pass |

The rows above the rankings are **the tiers** the design names. An event without two valid
dates is asked as one playing.

- **Who asks**: the watcher while it runs; otherwise the starter, by the same table, which
  keeps a SHA-256 of each answer of status 200 and does not read the content. An answer of
  another status is recorded (the source `starter`), never hashed. When a digest changes,
  the starter starts the watcher with the list of changed paths and their digests; the
  watcher asks those paths itself until its answers carry the same digests (TBA's cache may
  answer it a copy up to 61 s older than the starter's), writes, and stops when a cycle
  finds nothing new, every past-season result it was handed is installed and reported to
  the grant, and that cycle began after the grant saw it ready (`Watcher.done`), so what
  the grant hands it in the alarm that found it ready is taken first. A path still
  differing 145 s after the start is `watcher-blind`.
- **7 days, 60 days**: competition events start each week, so 7 days holds the next
  weekend's events; 60 days holds the season's first weeks in January.
- **Volume** (the recorded Saturday, measured from the recording): 38 events played, 36
  started the next week. Per 30 s: 74 matches and 74 team lists, plus the rankings and
  alliances of the 38 events in their windows (mostly answered 304) and the event list:
  about 230 requests, about 8 a second, against the tick's 124 per 5 minutes (0.4 a
  second): about 19 times. The slower
  tiers add under 1 a second. What share TBA's own cache answers is not measured; it is
  believed to be most, since every answer carries a 61 s lifetime.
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

### Computing

Every cycle computes each live season whole, with the code the tick runs, unchanged and in
the tick's order (`backend/src/data/main.py` `process_year`): the ingest
`src/data/tba.py` `process_year` reading TBA's answers from the answers the watcher holds,
through the TBA reader's session (`src.tba.main.session`, the seam the rehearsal's
contained harness already uses), then `apply_locations`, `src/data/avg.py`
`process_year`, `src/data/wins.py` `process_year` and `src/data/epa/main.py`
`process_year` (the match loop, `agg`, `metrics`). Its results are the tick's by
construction; the tests compare them with the tick's whole-season publish of the same
answers anyway.

The live seasons are the current season and the trailing season while its window is open,
and after it until the past copy holds it, its window close's result installed
(`past.live_years`, read from the past copy). So a watcher started between a window close's
date and that install computes what a watcher already running computes, and the nightly
pass, which takes its seasons by the same rule, computes the same seasons.

**Timings** (measured, median of 3 runs, the season at 13:29 PT Sat 03-21: 7,859 matches,
7,026 scored): averages and wins 0.08 s; `start_season` and the season's order 0.13 s; the
match loop 1.61 s; fallback ratings and playoffs 0.12 s; `agg` (ranks, percentiles,
normalised EPA, aggregates) 1.00 s; metrics 0.05 s: about 3.0 s locally. In Cloudflare
containers (measured, the plan's first unit): the whole season 4.2 to 4.6 s on fast hosts
and 8.0 to 9.0 s on slow ones, 1 to 2.3 times the local figure; with the ingest 5.1 to
11.1 s; 9.0 to 33.8 s while the previous cycle's uploads ran in the same process.

**The saved point, a later improvement**: resuming from the rating state at the day's
start takes 1.5 s against 3.0 s locally (measured; the state at the day's start was
identical by value before and after a qualification, a playoff and a busy-stretch score).
It would save 2 to 5 s of a cycle in a container and about $2 a year of processor time, and would
need a seam in the rating code production runs, named default factories in the model
(`src/models/epa/main.py:102`) and a set of conditions that force the whole season (any
week-1 score, a correction or a moved match before the point, a team list change, new
events or dates, a change of past seasons). The work begun on it is kept on its branch for
that improvement.

### Writing

**The cycle** (`backend/src/watcher/handover.py`, `order`): ask; compute from the newest
answers; then, on the processor, in order: find each live season's changed rows once (the
digests); build and hand over the score's own rows (its matches, its events, its teams'
team years and team events); build and hand over the playing rows (every other changed row
of teams that have played this season, with every match, event and the year, and every
deleted row); build and hand over the start-only rows (the team years and team events of
teams with no match yet, which move only with the season's averages: most rows in week
1); then render each season's files and hand over its own files, then its other files.
Each row group is one batch, so one publish and one commit: three a cycle at most. No row
waits behind the render, in week 1 or after it.

**Which files are a score's own**: its events' files, its teams' `team/{n}` (and, for the
trailing season, `team/{n}/{year}`), and for the current season `events/{year}`,
`team_to_events`, `noteworthy_matches/{year}`, the season lists and season parts, the team
figures parts, home and the Upcoming files; and the season figures file of the score's
season. The season figures file is an own file because a score moves the season object
`year` it holds, and the score's event page draws `year` and each team event's normalised
EPA from it beside the event file: handed over with the event file, it reaches the same
index write. In the batch of other files it would wait behind every other event and team
file a score rewrites while the event files embed the season figures (about 2,000), and
the score's event page would join its new event file with an older season figures file for
that long. Under `SEASON_WIDE_FIELDS=left_out` the batch of other files is nearly empty: a
season-wide change alone renders no event or team file.

Sends and uploads run in background threads, each starting as soon as its batch is handed
over, so they overlap the steps after them; they release the interpreter's lock while
waiting on the network. The next cycle starts when the processor's steps end (or 30 s after
the cycle began, if later), without waiting for uploads to finish.

**Coalescing** (`backend/src/watcher/writers.py`, `Queue`): an item already in flight
finishes before a newer value of it follows. A newer value of a row still waiting takes the
waiting value's place, keeping the earlier appearance, so a row waiting is written within
one drain of what waited with it however often newer values come. A newer value of a file
still waiting is taken out of its batch and written with the newer batch, so a batch's
index still follows its files. A waiting item in a batch behind an own batch's place
always moves to the own batch. So a writer never sends an older value after a newer one,
and no cycle waits for another's writes.

**Rows**: `send.plan_publish` and `send.send_plan` as built (`backend/src/row_store/send.py`):
rows built only where the input digest changed, sent only where the answer's hash changed,
batches of 500 with 0.05 s pauses (`ROW_STORE_BATCH_ROWS`, `ROW_STORE_PAUSE_S`). The watcher
opens one publish for the score's own rows and commits it, then one for the season-wide
rows, so the API's publish number advances for the first before the second is built. At
each batch boundary of a season-wide send, a newer cycle's own rows go ahead of the
batches still waiting, so the score itself is never queued behind a long week-1 send.
Measured in containers: 5,772 rows built and sent in 16.5 to 25.3 s; a whole send of
33,334 rows 47.7 to 75.3 s (430 to 226 rows a second, the build most of it: 33,850 rows
built in 57.5 s without sending). The watcher's batch size and pause become its own
settings, tuned before the real rehearsal.

**Prepared files**: rendered by the renderers `storage.write_objs` calls. Only files whose
inputs changed are rendered, by the same digest rule the rows use: a file is rendered when
an object it is built from changed, as the file carries it (the full render measured 19.7
to 36.2 s in containers; a score's 45 files, season-wide figures in their own files,
1.1 s measured locally, about 2 s on a slow host, believed). As built, any render of a team file reads
every past season's team years as objects (`storage.py:665`): about 2.7 GB and a large part
of the render's time, every cycle. The build holds them once, in the columns the team pages
use, and hands them to the renderer, which keeps reading them itself when given none (the
tick's path, unchanged); the rendered bytes must be identical either way. Uploads run in a
process of their own, `WATCHER_UPLOAD_WORKERS` at a time (128 to start; 32 as built), so
they take no processor from the cycle.
Uploaded through `site_store.mirror_put`, then the team parts and `manifest.bin` through
`site_store.publish_index`, then the live copies through `site_store.sync_live_copies`.
The watcher holds the manifest object `publish_index` takes in memory and keeps it in the
private bucket in place of Google's `manifest.json`.

**The purge**: after each index write the watcher sends the starter the fixed addresses it
changed: `manifest.bin`, the live copies written and the fixed-name files written
(`home/…`, `records/…`, `team_to_events/{year}`, `event_places/{year}`), each a file pages
read at an address that does not change, with an edge copy of `max-age=60`, so each must be
purged for the chain's "purge 5 s". The starter purges them by URL at the zone, in requests
of at most 100 addresses (Cloudflare's limit a request; the Free plan allows 800
single-address purges a second), usually one a cycle; a list over 100 (the first index write
of a process, a resynchronisation) is sent in several. The edge copies' `max-age=60` stays
as built. The starter refuses a list naming any other address, a versioned file or another
data address (`data-statbotics.popcornpenguins.com` for production, the rehearsal's own for
the rehearsal), whole. A purge that is refused, by the starter or by Cloudflare, is the
failure `purge-failed` (source `starter`); the edge then serves the old copy for up to its
60 s, which `watcher-behind` sees. The zone's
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
- The design sets both to 30 s, a change kept in [the backlog](../backlog.md). What it costs: a page within a visit asks
  the edge again after 30 s where it would have drawn its copy, one answer of 70 to 86 ms
  from the edge (measured Wed 2026-12-16); no Worker runs and R2 is not read while the
  edge holds the file. `BLOB_GRACE` (8 h 2 min) is derived from the 60 s and a browser's
  4 hours and stays safe at 30 s.
- **The three paths**: a file read at its live copy (live events, season parts, top-100):
  edge, then the page's copy: purge 5 + 30 s. A file read through the index (team files,
  settled events): the index's edge copy, the page's index, then the page's copy: purge 5
  + 30 + 30 s. A page loaded with nothing stored: purge 5 s.

### Where it runs

- **The container**: 2 vCPU, 4 to 6 GiB, 8 GB disk, a custom instance under the
  `durable_object` scheduling policy (public beta), whose Durable Object picks image and
  size at each start. Measured as built (the plan's first unit): 2 GiB is killed in the
  rebuild's full render, 4 GiB in the first cycle's render (on 1 and on 2 vCPU), 6 GiB runs
  with 11% free, 8 GiB with 28% (peak 5,877 MB; 6,168 MB on the held season). The memory
  above the computed season (about 1.6 GB) is the render's read of every past season's
  team years as objects; held once compactly, the peak is believed near 3 GB, so 4 GiB, or
  6 GiB if the rehearsal measures more. The second vCPU is for the uploads' own process: a
  second vCPU in one process changed little (measured).
- **The image**: `python:3.11-slim` for linux/amd64 with the backend's packages, built and
  pushed to `registry.cloudflare.com` with crane and wrangler's registry credentials, no
  Docker daemon: done once on Wed 2026-12-16 with the deploy token
  ([the container measurements](../research/2026-12-16-server-on-cloudflare/containers.md)).
- **Cold start** (measured Wed 2026-12-23): first answer 1.0 to 2.9 s when the host holds
  the image, 9 to 17.5 s when it pulls it (1.0 GB uncompressed).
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

- At 03:00 PT every night of a live season, in a container of its own (about 10 minutes;
  its steps peaked at 4,027 MB of 4 GiB as built, measured, so 6 GiB until the past seasons
  are held compactly) that the grant starts, without the write right: it slows no watcher, whatever
  events play abroad (03:00 PT is 13:00 in Israel).
- **The check, on the same inputs**: the grant asks the running watcher to freeze and then
  reads that it did: `POST /freeze {"night"}` is answered at once (`asked`), the watcher
  freezes on its cycle's thread after the cycle in progress, and `GET /freeze` answers the
  ask's state (`asked`, `frozen` with the keys written, or `refused` with why), read at the
  grant's alarm and the next ones; the pass starts only once it names the night `frozen`. No
  request is held open for the freeze: the cycle's thread takes it only after its cycle in
  progress and the pause after it, up to 30.9 s over the whole 2026 season against the
  grant's 10 s call bound, while the freeze itself takes 0.92 s and writes 7.76 MB (measured
  Sat 2026-12-26, `make freeze-measure`). The freeze writes the answers it holds and the
  digests of every row and file it computed for them to `watcher/{year}/frozen.json.zst`,
  with the cycle's number. It first finishes every write handed over, so the digests frozen
  are those of what is published; `POST /freeze` answers 409 while a past-season result's
  install has writes not done, and a freeze that finds one at its turn, or finds the right
  lost, is `refused` (the grant asks again). On a day the watcher is not running, the frozen set is
  the one it wrote when it last stopped: a watcher's loop freezes at its stop, after its
  last writes and before it gives up the right (`Watcher.finish`). A watcher that lost the
  right, or stops with an install half done, freezes nothing; the grant hands that result
  to the next watcher, which freezes at its own stop. A watcher whose container ended
  uncleanly (a host restart, a crash) froze nothing, so the grant queues a
  resynchronisation, and the next watcher reads the records again, writes the difference
  and freezes at its stop. The pass computes each live season whole from those answers
  (the seasons of `past.live_years`, above, "Computing") and compares
  its digests with the watcher's and with what is published (the files the index in the
  site bucket names and the fixed-name files there, the row store's last-sent records, and
  the row store through its check as built, `send.check_season`): any difference is
  `watcher-differs` naming the table or file. A file the index still names that the season
  no longer renders (an event TBA dropped) is not compared: the tick's publish keeps such
  an entry too. The grant then tells the
  watcher (starting it if stopped) to resynchronise (`POST /resync`): read the records
  again and write every difference between its newest state and what is published.
- **New data**: the pass then asks every event of each live season without condition
  (about 1,500 requests, about 40 s at 10 at a time, believed) and hands each path whose
  body differs from the frozen answer to the grant as a change, with no failure.
- It writes the seasons' tables (Parquet, as `src/google/parquet.py` builds them) to the
  private bucket.

### Starting, deploys and restarts

**The rebuild**: read the records (the row store's last-sent records, the record of what
was published, the private manifest) from the private bucket; read the past seasons' team
years (128 MB from R2 in 1.1 to 1.3 s, measured); ask TBA afresh for every event the tiers
name; compute each live season whole; render and compare every file; build every row.
Measured in containers from the process's start to ready: 54 to 63 s on fast hosts, 97 to
107 s on slow ones; after a kill mid-cycle, 101.6 s (108.5 s from the start call) on a slow
host. Reading the records and asking TBA over the network were not part of it. Nothing is
written before it ends.

**The write right**, which the code calls the lease, its number the holder number: the
grant gives it with a number that only grows (`POST /lease`, held `WATCHER_LEASE_S`, 60 s,
renewed every `WATCHER_RENEW_S`, 10 s, from a thread of its own, whatever a cycle is
doing): the wall clock in milliseconds when the right is given, or one more than the last
number if that is higher, so a grant made again (the rehearsal removes the starter at each
run's end and start) still gives numbers above every one the row store has seen. How long
the right lasts is judged on the wall clock, never the calendar clock a clock plan moves.
A watcher writes nothing without a held right: each writer asks before every batch, the
files writer again before the index and before the fixed-name files, and a write starts
only with more than half the lease left, so a holder whose renewals stopped has stopped
writing well before the grant can give the right to another. A right lost empties the
writers' queues. Three guards stop an older holder: the right's expiry; the
row store, which refuses a
`POST /publish` carrying a holder number below the highest it has seen (409), for a Worker
whose setting `ROW_STORE_HOLDER` is `required` (the rehearsal's watcher Worker at once,
production's at the writer switch, as the switch record's holder; `none`, production's value until then, accepts no holder
field); and the write of `manifest.bin` and of the private manifest object, conditional on
the ETag the watcher last wrote or read, ahead of every fixed-name file. The row store's last-sent records and its ledger of owed
rows (both as built) are written conditionally too: a conflict there is the failure
`watcher-lease-lost`, never re-read and re-applied. A season's records read again (a right
given, a resynchronisation) forget only that season's held records (`Rows.load`): the
copies held of another season's carry the ETags its next record write is made over.

**A deploy**, in four steps: the new release's grant starts a new instance, which rebuilds
and then keeps cycling without writing; when it answers ready, the grant asks the old one
to stop (`POST /stop`): the cycle in progress still hands over what it computed, then it
starts no new cycle, finishes its writes, freezes (`Watcher.finish`, above, "The nightly
pass"), releases the right and exits; the grant frees the right when its container ends and
gives it, with a higher number, to the new one, which takes it during its cycle in progress,
before that cycle's hand-over. The new one reads the records and the private manifest again
and writes the difference between its newest state and them. So no cycle is left without a
writer (`tests/test_watcher_deploy_gap.py`); a deploy adds the old watcher's last drain
and freeze and the new one's first full render, about 10 to 20 s, believed (no hand-over has
been measured). Under the `durable_object` policy a
deploy does not replace running instances (measured Wed 2026-12-16).

**A host restart**: the grant sees the instance gone at its next alarm (within 30 s) and
starts a new one: 30 + 108.5 s, about 140 s on a slow host (measured restart), about 90 s on
a fast one. The short measurement of Fri 2026-12-25 measured more for a whole restart at the
production image: 192 s from the restart to the first write (about 70 s to the rebuild's
start, the rebuild 83.5 s, the first cycle about 38 s to its rows), and the changes of that gap
361 s to the API, over the 5 minutes, accepted by the owner ([the watcher-in-production design](2026-12-24-watcher-in-production-design.md#a-host-restart-during-play-accepted)).
The ended watcher froze nothing, so the grant queues a resynchronisation for the
new one. No restart was seen in 85 minutes
of measurement; Cloudflare documents restarts at an irregular cadence and no rate.

### Failures

- A row batch: three tries as built (`client.TRIES`), then `row-store-failed` naming the
  table; the rows stay pending and the next cycle sends them.
- A file write: five tries as built, then `write-failed` naming the path; the index is not
  written for those files, so pages keep reading the previous versions, and every next
  cycle hands them over again, whether their inputs change or not, until they are written,
  which clears `write-failed`.
- A call to the grant that is not answered proves no right: the watcher writes nothing and
  asks again; unanswered for 145 s it is `watcher-blind` naming `starter/lease`. An
  unanswered purge counts as not purged.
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
- A purge Cloudflare refuses is the failure `purge-failed` (source `starter`).
- The tick's bounds (`row-store-owed` after 15 minutes, `live-copy-behind`) stay as built.

### Interfaces between the units

Settled here before any unit starts; a unit that needs another shape changes this section
first. Unit numbers are the plan's; unit 2 has left the build.

**The season's computation** (unit 4, `backend/src/watcher/season.py`):

```python
def compute_season(
    year: int,
    answers: Answers,                 # the TBA answers the watcher holds, by path
    teams: List[Team],
    all_team_years: Dict[int, Dict[int, TeamYear]],   # the past seasons, for the seeds
) -> Tuple[List[Team], objs_type]:
    """The season whole, by the tick's own steps in the tick's order: src.data.tba
    process_year (answers served through src.tba.main.session), apply_locations,
    avg, wins, epa. No rating code is changed."""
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

Keys: `watcher/{year}/manifest.json`,
`watcher/{year}/published.json` (path to digest and version), `watcher/{year}/frozen.json.zst`,
`state/row_store/main/{year}/{table}.json` and `state/row_store/main/owed.json` (the row
store's records when the process is the watcher), `watcher/parquet/{year}/{table}.parquet`,
`watcher/parquet/past/team_years.parquet` (written by every past-season reprocess),
`watcher/calendar.json` (the grant's).

**The watcher and the starter** (units 4 and 6): the container answers on port 8080
`GET /ready` (200 once rebuilt, `{"ready": true, "live_years": [...]}`: the seasons it
computes whole, from which the grant learns whether a trailing season's window close is still
owed after its instant), `POST /stop`, `POST /freeze` (`{"night"}`, answered at once; 409
while an install's writes are not done) and `GET /freeze` (the ask's state), `POST /resync`
(read the
records again and write every difference), `POST /changed` (`{"paths": {path: sha256}}`),
`POST /past` (a past-season run's result `{"year", "serial", "epoch", "close", "rows"}`,
answered 409 when an object its install reads is absent: the grant keeps the result, records
`past-refused` and offers it again each cycle) and `GET /past` (the installs' report,
`{"finished": [{"year", "serial"}], "installing": […]}`: finished means the season's rows
sent, the index written and the fixed-name files settled; the grant lets each finished
result go). The grant answers the
container at the intercepted host `starter.internal`: `POST /lease {"instance": id}` gives
`{"holder": n, "until_ms": t}` or 409 naming the holder; `POST /lease/renew {"instance": id,
"holder": n}` `{"holder": n, "until_ms": t}`, or 409 when the right held is not this
instance's number `n` or has run out (400 without a whole `holder`); `POST /purge {"urls":
[...]}` `{"purged": k}` when Cloudflare accepted every request (at most 100 addresses each,
in order), 403 naming the first address that is not `manifest.bin`, a live copy or a
fixed-name file at the starter's own data address, 400 for an empty list, 502 with
Cloudflare's words (and which request of how many) when Cloudflare refused one; every answer
but 200 is the failure `purge-failed`. A request's
`instance` must be the container's own (the intercept fixes it), else 403. The right has no
release call: it ends with the holder's container, which the grant sees end, or with its
time. From the nightly pass only (403 from any other instance), `POST /changed {"paths":
{path: sha256}}` when answers changed and `POST /resync {}` when anything differed, which
the grant hands to the watcher at its next cycle, starting it if stopped. A path is TBA's,
relative to `TBA_URL` (`event/2027casj/matches`), and its digest the SHA-256 of the answer's
body, in hex. Settings the grant passes at each start: every setting
`python3 -m src.settings --check watcher` names, listed in the starter's setting
`WATCHER_SETTING_NAMES`, with the Worker's values, and three it sets itself, which that list
may not name: `WATCHER_GRANT` `starter`, `WATCHER_INSTANCE` the instance's name
(`watcher-{release 12}-{n}`, `nightly-{date}`) and `WATCHER_DATA_URL`
`https://{DATA_ADDRESS}`. The container's size is the starter's `WATCHER_INSTANCE_TYPE` and
`NIGHTLY_INSTANCE_TYPE` (a named instance type or `{"vcpu", "memoryMib", "diskMb"}`). The
plain process takes `WATCHER_GRANT` `none` and none of the other two.

**The calendar** (unit 6, read by unit 4's failure check): `watcher/calendar.json`, written
at each of the grant's cycles: `schema` 1, `watch_windows` (`[[from_ms, until_ms], …]`, on
the calendar clock: each dated event of the live seasons from 14 hours before its start
date's 00:00 UTC to 36 hours after its end date's, overlapping ones joined, the rehearsal's
stretches without play cut out; the failure check judges the source `watcher` late only
when the calendar clock's reading of its own time falls inside one, so a grant that stops
writing still leaves the watch days it knew), `written_ms`, `calendar_ms` (the calendar
clock, the rehearsal clock under `CLOCK_PLAN`), `release`, `cycle_s`, `live_seasons`,
`watch_day`, `events` (a count per season), `undated` (events without two valid dates, asked
every cycle), `watcher` (`instance`, `release`, `ready`, or null), `handing_over_from`,
`holder`, `pending_paths`, `pending_resync` and `nightly` (`date`, `name`, `frozen`). The
failure check judges the source `starter` late (the rule `calendar-age`) when `written_ms` is
older than 150 s on the wall clock, five cycles: a grant whose cycles fail writes none. No
calendar at all (no starter has run) is no lateness.

**The source `starter`'s record** (unit 6, read by the failure check like every source's):
`failures/starter.json`, written when it changes, in the record's shape (`schema`, `source`,
`last_started` and `last_finished` null, `failures`, `notes`, each entry `kind`, `subject`,
`first`, `last`, `count`, `detail`). Its failure is `purge-failed` (subject `purge`); its
notes are `tba-limited`, `tba-unavailable`, `tba-status` (subject the path),
`instance-ended` and a refused `/stop`, `/freeze`, `/changed` or `/resync` (`stop-refused`,
…; subject the instance's role, `watcher` or `nightly`, the instance named in the detail).
An unclean end clears once the next watcher is ready; a note not seen again for 24 hours
leaves the record.

**The settled requests and answers** are checked in as
`backend/tests/data/watcher_grant_contract.json` (the routes both ways, bodies, statuses,
the purge's request to Cloudflare, the container's settings, the calendar and the record)
and `backend/tests/data/row_store_holder_contract.json` (the publish openings and the
holder check's answers). `backend/tests/test_watcher_contract.py` holds the watcher to
them, `watcher-starter/test/contract.test.ts` the starter and
`api-worker/test/row_store/holder_contract.test.ts` the row store, so a change on one side
alone fails a contained test.

**The starter and the rehearsal** (units 5, 6 and 7): two settings only the rehearsal's
starter holds, required there and refused on any other (a rehearsal starter is one with a
`CLOCK_PLAN` or a `TBA_URL` that is not TBA's own): `WITHOUT_PLAY`, the stopped stretch as
JSON `[["from", "to"]]` in UTC rehearsal-clock times, in which no day is a watch day, so the
grant asks the stand-in and starts the watcher on a change; and the secret
`STARTER_REHEARSAL_TOKEN`, made by the rig like the row store's token, the bearer token of
the conductor's three controls (401 without it): `POST /rehearsal/stop`, sent once the
stretch has begun, 200 `{"stopped": instance or null}` when the grant has asked the watcher
kept for the watch day to stop (as its own cycle does at the stretch's start; 502 when the
watcher refused), and `POST /rehearsal/start`, sent once the stretch has ended, 200
`{"watcher": instance}` with a watcher running again, each 409 naming the calendar's time
when the grant's calendar is not yet past the edge (so the conductor sends each once its
own rehearsal clock is a little past the edge, the two clocks being Cloudflare's and the
conductor's); and `POST /rehearsal/restart`, which stops the running watcher's container at
once (200 `{"stopped": instance}`, 409 with none running) so that the grant starts a new
one at its next cycle, as after a host restart. Rule 6 takes the 200s of `stop` and `start`
as its evidence. A production starter answers these paths 404.

**The row store** (unit 6, `api-worker/src/row_store/`): `POST /publish` takes `"holder": n`
when `ROW_STORE_HOLDER` is `required`, and answers 409 `{"detail": "holder n is older than
m", "code": "holder-older"}` below the highest seen, which the watcher, reading the code and
never the wording (another 409 at the opening is a refusal), records as `watcher-lease-lost` (subject
`row_store/holder`) and stops; with `none` a body carrying `holder` is refused (400) and
every other opening is as before. The watcher holding the right from the grant sends its
holder number at the top level of the opening; the plain process sends none.

**The watcher and the rehearsal** (units 4 and 5): the cycle lines (source `watcher`:
`cycle_s`, `changes`, `scores_seen`, `rows_upserted`, `rows_written`, `files_written`,
`class_a`, `behind_s`); `watcher/{year}/seen.jsonl`,
one line per change first seen (`path`, `seen_ms`), and `watcher/{year}/written.jsonl`
(`path` or row key, `committed_ms` or `purged_ms`); the row store's meta as built. Settings
the tests set small: `WATCHER_CYCLE_S` (30), `WATCHER_NEAR_DAYS` (7), `WATCHER_MID_DAYS`
(60), `WATCHER_MID_S` (300), `WATCHER_FAR_S` (1800), `WATCHER_ENDED_S` (300),
`WATCHER_LEASE_S` (60), `WATCHER_RENEW_S` (10, at most a third of the lease),
`WATCHER_BLIND_S` (145). The server's `WATCHER_RUNS` (`none`, `plain`, `starter`) says
where a watcher is configured to run: the failure check and `/info` judge and show the
source `watcher` under `plain` and `starter`, and `watcher-nightly` and `starter` under
`starter` only. Production's value is derived from the writer switch `DATA_WRITER` (`none`
under `tick`, `starter` under `watcher`), and the production failure check judges the group
of sources the switch record names.

## How late a change can be

The watcher's links are measured in Cloudflare containers by the plan's first unit
([the measurements](../research/2026-12-23-match-day-watcher/measurements.md), Wed
2026-12-23), on the busy stretch of the recorded Saturday (23 scores in 5 minutes, 5,772
rows and 3,674 files changed). Hosts of one shape ran about twofold apart in speed, and R2's
put time ranged 0.14 to 0.54 s at the median from run to run; the worst case takes the slow
host and the slow puts together, which no single run showed.

**What the measurements show about the writers.** Uploading 3,674 objects 32 at a time took
19.2 s at a 0.14 s put median, 27.3 s at 0.21 s and 63 to 65 s at 0.53 to 0.54 s: 115
rounds of 32 times the median gives 16, 24 and 62 s, so the upload is bound by its
parallelism against R2's latency, not by bandwidth. It also costs processor time: on a slow
host of 1 vCPU the uploads slowed the next computation from 14.5 s to 33.8 s, so about 19 s
of processor went to the 32 upload threads (request signing and TLS in Python, under the
interpreter's lock, which is also why a second vCPU in the same process changed little:
29.9 s against 28.2 to 32.6 s). Two levers follow, each believed until the rehearsal
measures it: uploads in a process of their own on a second vCPU, so they take no processor
from the cycle; and 128 at a time. With season-wide figures in files of their own a busy
30 s cycle writes 117 objects, one round of 128: 0.14 to 0.54 s; 22 scores' 384 objects
three rounds, 0.4 to 1.6 s; a week-1 score's 437 four, 0.6 to 2.2 s (believed: rounds times
the measured put medians).
The render as built reads every past season's team years as objects whenever it renders a
team file (`storage.py:665`), about 2.7 GB and a large share of the full render's 19.7 to
36.2 s. Holding the past seasons' team years once, in the columns the team pages use, is
believed to bring the render to the changed files' own share and the peak near 3 GB (the
measurement's estimate); a score's 45 files rendered in 1.1 s locally (measured), about 2 s
on a slow host (believed, doubled as the design doubles its local figures).

**Each link, worst case, weeks 2 to 8, with both levers** (slow host, slow puts):

- **TBA's own cache, 61 s** (seen): `Cache-Control: public, max-age=61, s-maxage=61` and
  `cf-cache-status: HIT` on TBA's answers, Mon 2026-12-21.
- **The cycle under way, 30 s**: asking 3.2 + computing 14.5 + rendering 2 = 19.7 s,
  under the 30 s interval, so the interval sets the wait.
- **Asking, 3.2 s** (measured against the rehearsal's stand-in; TBA's own times are the
  recorder's, median 219 ms).
- **Computing, 14.5 s** (measured, slow host; 9.0 s the whole season, 2.1 s the ingest, the
  rest a copy the measurement took and the watcher does not); 7.0 s on a fast host.
- **Rows built and sent, 25.3 s** (measured, slow host, in a thread during the render;
  16.5 s on a fast host). The score's own 75 rows go first, in their own publish, within
  about 1 to 2 s.
- **Rendering the changed files, 2 s** (believed: a score's 45 files, 1.1 s measured
  locally, doubled for a slow host); 1.1 s on fast hosts.
- **Uploads, 0.5 s** (believed: a busy cycle's 117 objects, one round of 128 in their own
  process at a 0.54 s put median); 0.14 s at 0.14 s.
- **The index, live copies and purge, 7 s** (believed; not run in the measurement: the
  index, its team part files and the live copies, then one purge request of about 20
  addresses; Cloudflare's 2024 account of instant purge gives under 150 ms).
- **The API Worker's cache, 30 s** (code: `IN_FORCE_MAX_AGE_MS`). The timed Upcoming routes
  are cached by the minute, 60 s, and change with the clock, not with a score.
- **The page's own index and copy, 60 s** (the design: `INDEX_TTL_MS` and `FRESH_MS` at
  30 s each): for a file read through the index; a live copy adds 30 s.

**Sums, weeks 2 to 8**: API 61 + 30 + 3.2 + 14.5 + 25.3 + 30 = 164 s; page loaded 61 + 30 +
3.2 + 14.5 + 2 + 0.5 + 7 = 118 s; within a visit 118 + 60 = 178 s. In the design's table
the watcher's links are 73 s (API) and 57 s (pages). **Fast host, fast puts**: API 61 + 30 +
0.6 + 7.0 + 16.5 + 30 = 145 s; loaded 61 + 30 + 0.6 + 7.0 + 1.1 + 0.14 + 7 = 107 s; within a
visit 167 s.

**As measured, without the levers** (slow host, slow puts): the next computation slowed to
33.8 s and the full render 36.2 s make a cycle of 3.2 + 33.8 + 36.2 = 73 s; API 61 + 73 +
3.2 + 33.8 + 25.3 + 30 = 226 s; page loaded 61 + 73 + 3.2 + 33.8 + 36.2 + 65 + 7 = 279 s;
within a visit 339 s. With the uploads' process alone (render as built): cycle 54 s, within
a visit 251 s; with the held past seasons alone (uploads as built): within a visit 291 s.

**The cycle's budget**: with X the processor steps after asking, a page within a visit is
about 61 + (3.2 + X) + 3.2 + X + 7.5 + 60 = 135 + 2X; for a margin of 30 s, X at most
67 s. With the levers X = 16.5 s.

**Week 1 as TBA served it** (17,624 rows, measured on a fast host: computing 2.5 s, full
render 18.7 s, processor steps 21.5 s; 388 files and 437 writes with season-wide figures in
their own files, measured; the render believed unchanged, its event files being most of
it). Rows sent at
the measured rates of 430 and 226 rows a second take 41 to 78 s (scaled), longer than a
cycle, so a cycle's season-wide rows can wait for the previous cycle's send: the worst
rows latency is two sends. Slow host (computing and render twice the fast host's), files
first, uploads with the levers: cycle 0.3 + 5 + 37 = 42 s. API 61 + 42 + 0.3 + 5 + 78 + 78 +
30 = 294 s; the score itself, its rows sent ahead at the next batch, 61 + 42 + 0.3 + 5 + 2 +
30 = 140 s; page loaded 61 + 42 + 0.3 + 5 + 37 + 2.2 + 7 = 154 s; within a visit 214 s.
Fast host: API 61 + 22 + 0.3 + 2.5 + 41 + 41 + 30 = 198 s; loaded 61 + 22 + 0.3 + 2.5 +
18.7 + 0.6 + 7 = 112 s; within a visit 172 s.

**Week 1 with every later match held**, a bound only: schedules are posted 24 hours or less
ahead, so week 1 holds no later week's schedule, and were far-off schedules ever held their
rows could be updated infrequently until closer to match time (acceptable to the owner, not
built). (33,850 rows, 2,154 files, measured on a fast host:
computing 13.3 s, render 24.8 s, processor steps 38.4 s; rows built only 57.5 s; sending
scaled to 79 to 150 s). Fast host: API 61 + 38 + 0.3 + 13.3 + 79 + 79 + 30 = 301 s. Slow
host (twice the processor figures): API 61 + 77 + 0.3 + 27 + 150 + 150 + 30 = 495 s; page
loaded 61 + 77 + 0.3 + 27 + 50 + 10 + 7 = 232 s; within a visit 292 s. A second process
building the rows (2 vCPU, 23,177 rows, measured): 38.4 s against 45.6 s, 7 s saved, 1.8 GB
more.

**Batching season-wide figures cannot meet the page within a visit**: written every S
seconds they reach the API in 61 + 30 + 3.2 + 14.5 + 2 + S + 25.3 + 30 = 166 + S and a page
within a visit in 61 + 30 + 3.2 + 14.5 + 2 + S + 2 + 0.5 + 7 + 60 = 180 + S; at 120 s,
286 s and 300 s (Choice 1, b).

**A posted team list or schedule** on a day without play (Choice 2, b): TBA 61 + the
starter's ask 30 + start to ready 108.5 (measured after a kill, slow host; it asks and
computes) + the posting's own rows 2 + the API 30 = 232 s; its files: + the own render and
upload about 14.5 + 7 = 221 s loaded, 281 s within a visit. Events 8 to 60 days out add up
to 270 s (asked every 5 minutes); further out, up to 1,770 s.

**What the rehearsal measures**: from each appearance's wall time at the stand-in (its
`post_result_time` on the moved clock, the edge age drawn inside it; for a posting, its
posting time) to: the row store's commit and the purge (`written.jsonl` against the
stand-in's appearance); the first API answer showing it (`GET /v3/match/{key}`, and for
postings `/v3/team_events?event=…` and `/v3/matches?event=…`, every 15 s,
`backend/matchday/load/watch.py`); and the first read through the edge, at the rehearsal's
data address, of the event's live copy and of a team's file through the index, every 15 s.
Each lateness read every 15 s can be up to 15 s late, inside every margin above. The
pages' own 30 s and 30 s are added from the pages' code. Timing is judged on the
real-pace hours only: the rehearsal's clock plan maps the wall clock to the recorded day,
at the recorded pace for its four densest hours and three times faster elsewhere. The
conductor is the rehearsal's job that sends the load, starts the pipeline and watches.

## Cost through the year

**The calendar** (measured from the recording's 362 events and every 2026 match with a
`post_result_time`): 215 season events; 2,401 scored matches in week 1 and 15,971 in weeks
2 to 8; 4,066 hours inside some event's window by the mirror's rule (start date less 14 h
to end date plus 12 h, `backend/src/data/router.py` `events_in_play`), touching 196
calendar days; 169 days with none. About 5,500 scored offseason matches publish too, each
changing its own event's rows and files only: under the free allowances.

**Publishes** (measured by counting windows of the cycle's length holding at least one
score): 12,296 with 41 s cycles in weeks 2 to 8 and 84 s cycles in week 1 (1,341 in week
1); 12,008 with 135 s cycles in week 1. The measured cycles (30 s with the levers, up to
73 s without) give between these: the write costs below are not sensitive to it within a
few dollars.

**Per publish** (believed between measured points): rows of a publish of k scores,
interpolated linearly between the one-score figure (2,513 rows) and the 23-score figure
(5,772), held beyond 23; a week-1 publish 17,624 rows (39,916, the replay's figure, for the
upper bound of the row cost; 33,850 measured for the held season). Prepared file writes
(Class A, the index, team part files and live copies included): 64 for one score and 384
for 22, linear between (15.2 writes an added score), and 437 for a week-1 score (measured,
[the season-file design](2026-12-23-season-file-design-details.md#counts)). Rows written per
row sent: 680,755 for 162,046 in the replay of 2026-03-21: 4.20.

**Prices** (Cloudflare's pages, read Tue 2026-12-22): R2 Class A $4.50 a million after 1
million a month, Class B $0.36 a million after 10 million; Durable Object rows written
$1.00 a million after 50 million a month; containers $0.0000025 a GiB-second of memory and
$0.00000007 a GB-second of disk while running, $0.000020 a vCPU-second of active CPU.

**Writes**, a year: prepared files about 1.4 million (weeks 2 to 8: 10,955 publishes holding
15,971 scores, 10,955 × 64 + 5,016 × 15.2 = 0.78 million; week 1: 1,341 × 437 + 1,060 × 15.2
= 0.60 million), 0.95 million in March, at R2's free million a month: $0 to $1; rows $111
(week 1 at 17,624 rows), $188 at 39,916 with its 135 s cycles. Season-wide figures every
120 s (Choice 1, b), at 30 s cycles: files $0 to $1, rows $64 to $175. Ranks computed by the
API Worker, the score's own 75 rows a score and every row in week 1: rows $52 to $129. At
the recorded Saturday's volume on 40 event days (63,000 matches, 3.5 times 2026's), 30 s
publishes would cost $281 in rows.

**The container**: 4,066 hours. Hourly: memory $0.009 a GiB, disk $0.002 (8 GB), CPU while
asking believed 2% of a vCPU $0.0015. With the held past seasons, 4 to 6 GiB (a peak near
3 GB believed, so 4 GiB is at the rule of a quarter free, 6 GiB above it): $0.0395 to
$0.0575 an hour, $161 to $234. As built, 8 GiB (measured peak 5,877 MB, 6,168 MB on the
held season): $0.0755 an hour, $307. Processor: a busy cycle's measured steps take 28 to
54 s, and the uploads about 19 s more on the second vCPU: about 70 CPU-seconds, 12,296
cycles, about 240 CPU-hours, $17. Totals: $178 to $251 with the held past seasons, $324 as
built. A second vCPU adds no idle cost: only active processor time is billed.

**Other days**: the starter's asking and purges are Worker subrequests and Durable Object
alarms (about 1 million a year, inside the plan's million a month); its duration about 0.2
million GB-seconds a year, inside the 0.4 million a month included. The watcher's starts
on other days: a few a day of about 12 minutes, believed $2 to $8.

**The nightly pass**: 365 nights, about 10 minutes; its steps peaked at 4,027 MB of 4 GiB
(measured), so 6 GiB as built, less with the held past seasons: $8 to $10.

**R2 reads after purges**: each purge makes each Cloudflare location that serves the file
read it once from R2. Bound: 56 addresses, 100 locations, 12,296 cycles: 69 million Class
B in two months, $18; with readers in a few locations, nothing beyond the free 10 million.

**Durable Object time and files awaiting removal**: the server design's $0 to $8 a month
for the time of the row store and of the clients' queues (a Durable Object is
Cloudflare's unit of code with its own storage, billed by the time it is busy), and up to
$2.22 a month for superseded files, the replaced versions of prepared files kept until the
twice-yearly removal: $0 to $123. With the reads after purges, the design's "$0 to $141".

**The year**: $60 + $178 to $251 + $2 to $8 + $8 to $10 + $0 to $1 + $111 to $188 + $0 to
$18 + $0 to $123 = $359 to $659; the middle $509, $42 a month. As built (8 GiB): $60 + $324 +
$2 to $8 + $10 + $0 to $1 + $111 to $188 + $0 to $141 = $507 to $732, $42 to $61 a month.
With the later improvement (rows $52 to $129): $300 to $600, $25 to $50 a month.

## Risks and what is done about each

- **Speed**: the factor over the local machine measured 1 to 2.3, and hosts of one shape
  differ about twofold; R2's put latency set the uploads and varied fourfold from run to
  run. The chain takes the slow figures.
- **API latency with frequent writes**: the replay of 2026-03-21 timed reads during its 61
  publishes: lookups' 99th percentile 739 ms, bulk pages' 935 ms. The watcher writes about
  14 times as often on such a day; the rehearsal's rule 2 judges it.
- **A `matches` answer changing without a score** (above, "Asking TBA").

## How it is proven

### Contained tests

- **The slice**: the repository's recorded slice of the Saturday
  (`backend/tests/data/matchday/2026-03-21/`, 4 events, 1.1 MB) through the stand-in on a
  moved clock with its corrections on, the watcher cycling with its settings set small and
  the clock moved by the test (`clock._wall_s`), fake R2 (`site_store.FakeMirror`), fake
  row store (`tests/fake_row_store.py`). After every cycle the fake row store's rows and
  the fake bucket's files (resolved through `manifest.bin` as pages do) are compared byte
  for byte with the tick's whole-season publish of the same answers (`process_year`, the
  renders, `rows.with_boards(build_rows(...))`). The slice is played across a night: the
  clock moves to the next morning, the nightly pass runs, and a second morning of recorded
  matches (the slice's events moved one day) follows. This equality is the central proof:
  it holds the watcher's ingest of its held answers, its writers' coalescing and its
  render-by-digest to the tick's output.
- **Week 1**: unit 4 looks in `tests/data/tba/` for a recorded week-1 event; with one, the
  scenario uses it, otherwise it re-dates a recorded event to week 1 and says so in the
  test. Every cycle must equal the tick's publish, with files written before rows.
- **The whole Saturday**: the rehearsal's contained mode over the whole day
  (`make matchday-local`), compared at the day's end and every hour. It needs the recording and production's past seasons, which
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

## Running beside production until the writer switch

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
  during a rehearsal. In production the adoption makes it at the writer switch, and the
  watcher installs each past-season run's result into it
  ([the watcher-in-production design](2026-12-24-watcher-in-production-design.md), "Where
  Google's jobs go"; the rules in
  [its details](2026-12-24-watcher-in-production-design-details.md), "Past-season runs"):
  - The grant keeps a result until the watcher it was handed to reports the install
    finished (`GET /past`), and hands it to every next watcher meanwhile; a second install
    of a result writes only what differs. An install's rows not acknowledged and its index
    write are handed over again, after a right lost and given again or a
    resynchronisation too.
  - While a result of a season is kept, the grant starts no run of that season.
  - A run stores only its own season's paths (those the TBA cache keeps in the season's
    archive), never TBA's team list.
  - A run still going an hour after its container started is stopped by the grant and
    counts as a run that ended without a result.

## Credentials

| Need | What exists |
|---|---|
| Deploy the starter, the containers, push the image | the deploy token and account id; done on Wed 2026-12-16 |
| Purge the fixed addresses | the deploy token, held by the starter as a Worker secret; the zone lists `#cache_purge:edit` for it (read Wed 2026-12-23) |
| The rehearsal's data address | the deploy token, which edits the zone's DNS and made the rehearsal's Worker address; unit 7 attaches the address to the rehearsal's bucket |
| Read and write R2 from the container | the R2 key the rehearsal holds (the account's key, owner's decision Tue 2026-12-22) |
| Send rows | the rehearsal row store's token |
| Ask the stand-in, and in production TBA | the stand-in's key; TBA's key as the server holds it, copied into the starter's and the watcher's secrets at the writer switch |
| Sentry | the rehearsal's project |

Not needed: a Google credential in the container, a purge-only token, a GitHub secret.

## How each constraint is met

- **Constraint 1**: the API Worker as built (`api-worker/`): answers from the row store
  through Cloudflare's cache under the publish number; a cap of 4 requests in flight per
  client, past which requests wait in that client's own queue up to 30 s and are then
  answered 429; a budget of 600 a minute, past which 429; compatibility shown by the
  answer comparison (`make compare-live`, DEPLOY.md §3). The watcher changes none of it.
- **Constraint 5**: after the writer switch nothing at Google writes: the tick and the daily
  jobs move to the watcher, the nightly pass and past-season runs
  ([the watcher-in-production design](2026-12-24-watcher-in-production-design.md), "Where
  Google's jobs go"); the server keeps answering the failure check and `/info` until W3, and
  Google is retired at G2.

## Choices for the owner

- **Choice 1**: years (a) $469 to $818; (b) the same less the writes' difference ($89 at
  the low end, $55 at the high): $380 to $763, $32 to $64 a month.
- **Choice 2**: (a) 4,694 more hours at $0.0395 to $0.0575, $185 to $270, the chain as on a
  watch day; (b) as above, "A posted team list or schedule".
- **Choice 3**: the gap is the alarm's 30 s and the measured 108.5 s from the start call to
  ready after a kill (slow host; 54 to 63 s ready on fast hosts). A standby holds the same
  memory and computes the same; it costs what the watcher's container costs. As built a
  restart of the server reruns the tick from its last snapshot.
- **Choice 4**: (b) asks about 362 events' matches and team lists every 30 s in January and
  February, about 25 requests a second, from the starter's Durable Object. Under (a) a
  change 8 to 60 days out waits up to 270 s more than the chain, about 9 minutes on a day
  without play; further out up to 1,770 s more.

## The later improvement

- **Ranks at read**: the public API's `team_years` and `team_events` carry `epa.ranks` and
  `epa.norm`; computing them in the API Worker from the season's EPA column, byte for byte,
  removes 2,440 of a score's 2,513 rows. Week 1 still rewrites every row.
- **The saved point**: above, "Computing".

## Differences from the code as built

The design's paragraph is complete. The files each difference touches:

- The tick replaced: `backend/src/data/router.py`, `backend/src/data/main.py` (unchanged
  until the writer switch, then refusing under it); `backend/src/watcher/`, `watcher-starter/`.
- State in R2: `backend/src/row_store/record.py`, `backend/src/google/state_objects.py`,
  `backend/src/watcher/store.py`.
- The row store's holder: `api-worker/src/row_store/`.
- Pages' 30 s: `frontend/src/api/core/reader.ts`, `frontend/src/api/core/freshness.ts`, when
  the backlog's change is built.
- The rehearsal: `backend/matchday/`, `docs/superpowers/rig/deploy/matchday.mk`, `deploy.sh`.
- Season-wide figures in prepared files of their own, and the writes, render and upload
  figures above that follow from them: [the season-file design](2026-12-23-season-file-design.md)
  and its [differences from the code as built](2026-12-23-season-file-design-details.md#differences-from-the-code-as-built).
- Failure kinds `watcher-behind`, `watcher-differs`, `watcher-blind`, `watcher-lease-lost`,
  `purge-failed`; sources `watcher`, `watcher-nightly`, `starter`:
  `backend/src/failures/sources.json` and `backend/src/failures/`.
- [The server design](2026-12-16-server-on-cloudflare-design.md): sections "The pipeline
  container and the watcher", "What you need to do", "Expected latency: pages" and "Cost
  through the year".
- Changed before the writer switch, after the observations of Sat 2026-12-26: the freeze is
  asked and then read back (`POST /freeze {"night"}`, `GET /freeze`), where `POST /freeze`
  waited for the freeze and the grant's 10 s call gave up first at the whole season's size, so
  no nightly pass started beside a running watcher (`backend/src/watcher/server.py`,
  `watcher.py`, `watcher-starter/src/grant.ts`, the contract's `freeze`).

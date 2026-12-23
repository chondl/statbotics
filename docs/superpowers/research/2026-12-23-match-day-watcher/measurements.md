# The match-day watcher in a Cloudflare container: measurements

The figures behind every link [the design](../../specs/2026-12-23-match-day-watcher-design.md)
marks "unit 1" ([the plan](../../plans/2026-12-23-match-day-watcher-plan.md), unit 1). Every
figure is **measured** with the repository's existing pipeline code in Cloudflare containers
on Wed 2026-12-23 between 00:30 and 02:55 PT, unless its line says otherwise. Each run's raw
figures are in [runs/](runs/); `make watcher-measure` makes them again
([DEPLOY.md §12](../../rig/deploy/DEPLOY.md#the-watchers-measurement-in-cloudflare-containers)).

## Short answer

- **The size**: with the code as built, **1 vCPU with 8 GiB** (8 GB disk). The peak was
  5,877 MB resident on the seasons as TBA served them, which leaves 28% of 8 GiB; on the
  season holding every later match (Choice 5's case) it was 6,168 MB, 24.7% free, at the
  rule's edge. 2 GiB is killed during the rebuild's full render. 4 GiB rebuilds (4,027 MB of
  4,096) and is killed in the first cycle's render, on 1 and on 2 vCPU. 6 GiB ran the cycles
  of weeks 2 to 8 and week 1 with 11% free.
- **Where the memory goes**: the full render (`storage.write_objs`) reads every season's team
  years as model objects for the team pages (`read_tables("team", get_team_years_db)`,
  `src/google/storage.py:665`). That read alone added about 2.7 GB in a local profile; each
  full render rose 2.4 to 2.9 GB above the computed season.
- **Two speeds of host**: the same shape ran about twice as fast on some hosts as on
  others. On fast hosts the whole season computes in 4.2 to 4.6 s and the full render takes
  19 to 22 s; on slow hosts it is 8.0 to 9.0 s and 34 to 39 s. The design's factor of 5
  over the local machine is 1 to 2.3.
- **The cycle against 66 s** (weeks 2 to 8, the busy stretch of 23 scores): the processor
  steps (compute and the full render, with the rows sent in a thread meanwhile) end 28 to
  54 s after the cycle starts, under 66 s on every shape that ran. **The files are written
  later**: uploading 3,674 objects 32 at a time took 19 to 65 s, and the last ended 47 to 96 s
  after the start. Only one run, on a fast host whose R2 puts took 0.14 s at the median,
  wrote its files within 66 s (47.4 s). On a slow host of 1 vCPU the uploads slowed the next
  computation from 14.5 s to 33.8 s, so the next cycle's processor steps would end after
  about 73 s. So: **the cycle holds 66 s on fast hosts and not on slow ones, and the file
  writes hold the design's 12 s on none** (19 to 65 s).
- **The rebuild** (start to ready): 54 to 63 s on fast hosts, 97 to 107 s on slow ones;
  after an instance was killed mid-cycle, the new start's process answered after 3.3 s and
  was ready after 102 s (a slow host).
- **Week 1**: as TBA served it on Sat 2026-03-07, one score changed every row (17,624) and
  1,908 files, as the per-score work found. The processor steps ended at 21.5 s and the files
  were written by 31.1 s; the rows, sent to the real row store at the rates measured, take 41
  to 78 s (scaled), so the cycle holds the design's 84 s. On the season holding every later
  match (33,850 rows a cycle measured; 39,916 in the replay) it does not: 72 s with the rows
  built into an in-container row store, 93 to 177 s with them sent (scaled). A second
  process building the rows on a second vCPU (Choice 5 (b)) saved 7 s of 54 on 23,177 rows.
- **R2's conditional writes** behave as `site_store.FakeMirror` models them (412 for a stale
  `If-Match` and for `If-None-Match: *` on an existing key; the ETag is the quoted MD5).

## How it was measured

- **Where**: Cloudflare containers of the application `statbotics-matchday-measure` under the
  `durable_object` scheduling policy, each started at the shape its run names (1 or 2 vCPU,
  2 to 8 GiB, 8 GB of disk). Inside every shape `cpu.max` reads `max 100000`, no quota: the
  vCPU share is enforced outside the container, as on Wed 2026-12-16.
- **What runs**: the image `backend/watcher_measure/image.py` builds (`python:3.11-slim`,
  linux/amd64, pushed with crane and wrangler's registry credentials, no Docker daemon),
  holding the backend, the recorded Saturday and production's past seasons as
  `make matchday-fetch` copied them. The entry (`python -m watcher_measure serve`) uses the
  pipeline's own code only: `src.data.tba.process_year` through `epa.metrics` for computing,
  `storage.write_objs` with the home, record and Events order publishers for rendering,
  `send.publish_rows` for rows, `site_store.R2Mirror` for R2.
- **TBA**: the computation reads the stand-in's timeline over the recording, in process, at
  the measured moment. A cycle's asking is timed separately over the network against the
  rehearsal's stand-in (`statbotics-matchday-tba`, Cloud Run, us-central1): each playing
  event's matches and the changed events' rankings and alliances, 10 at a time, after one
  round that wakes it. TBA itself was not asked.
- **Rows** go to the rehearsal's row store at `api-matchday-statbotics.popcornpenguins.com`
  (store `main`) with the rehearsal Worker's token; **files** go to `statbotics-matchday-site`
  under `measure/`, removed after.
- **The cases**: the busy stretch of Sat 2026-03-21 (23 scores from 23 events, 12:09 to
  12:14 PT; 38 events playing): the season as TBA served it 1 s before (A) and at the
  stretch's end (B). A week-1 score (2026miche_qm25, Sat 2026-03-07) on the season as TBA
  served it that day, and on the season as it stood on 05-28 with every match of 03-07 and
  after unplayed, as the replay makes it (`replay.day_plan`, `replay.season_at`).
- **The rebuild**, as the design lists it: load the past seasons, read the EPA seed and the
  teams, compute the season whole, render and digest every prepared file, build every row
  (standing for the design's digest of every row; reading the records is not included).
- **A cycle**, in the design's order in one process: ask; compute the whole season; the
  changed rows built and sent in a background thread while every prepared file renders;
  the changed files uploaded 32 at a time in background threads while the next cycle's
  computation runs. The render is the full render as built (`write_objs` has no render of
  the changed files alone); the changed files' own share is given summed from each file's
  share of its renderer.
- **Memory**: the process's resident set sampled every 50 ms (peak per step), `VmHWM`, and
  the cgroup's `memory.peak` (page cache included).

## Size: which shapes hold the work

| Shape | Rebuild (start to ready) | What happened | Peak resident | cgroup peak |
|---|---|---|---|---|
| 1 vCPU, 2 GiB, 8 GB | none | killed for memory 56.9 s after the start, in the rebuild's full render (2,003 MB at the last sample) | 2,003 MB | the limit |
| 1 vCPU, 4 GiB | 62.9 s (fast host) | killed for memory in the first cycle's full render, 160 s after the start | 4,027 MB | 4,096 MiB |
| 2 vCPU, 4 GiB | 97.0 s (slow host) | killed for memory in the first cycle's full render, 217 s after the start | 4,079 MB | 4,096 MiB |
| 1 vCPU, 6 GiB | 106.8 s (slow host) | the cycles of weeks 2 to 8 and week 1 | 5,485 MB | 6,144 MiB (page cache) |
| 1 vCPU, 8 GiB, first run | 59.1 s (fast host) | the cycles of weeks 2 to 8 and week 1 | 5,877 MB | 6,886 MB |
| 1 vCPU, 8 GiB, second run | 53.7 s (fast host) | every cycle, the held week 1 included (18,361 matches) | 6,168 MB | 7,183 MB |
| 2 vCPU, 8 GiB | 57.0 s (fast host) | every cycle; with the rows in a second process (Choice 5 (b)) | 4,961 MB | 7,742 MB |

- **The rule** "the smallest whose peak leaves a quarter free" gives **1 vCPU with 8 GiB**
  (5,877 MB resident on the seasons as served: 28% free; with the page cache, 16%). On the
  held season of Choice 5 the peak was 6,168 MB, 24.7% free: 8 GiB is at the rule's edge
  there, and 10 GiB would leave 40%.
- The runs stopped short where the table says: 1 vCPU, 6 GiB and the first 8 GiB run ended
  at the held week-1 case on faults of the measurement or the row store (a label the key
  check refused, since fixed; a refused send, below); the 2 vCPU, 8 GiB run's last step,
  removing its objects, met R2's 20 s read time-out on a delete of 1,000 keys (deletes since
  go 200 keys a call). Every figure here is from a step that finished.
- **The nightly pass at 4 GiB** (compute whole, render every file, build every row, as the
  rebuild does): the rebuild on 1 vCPU, 4 GiB peaked at 4,027 MB of 4,096 MiB. It ran, with
  2% free; writing the seasons' Parquet was not part of it.
- **The rebuild's own peak** was 4,027 to 4,155 MB on every shape, in its full render. The
  cycles peaked higher, 4,654 to 5,877 MB, because the render runs while the rows thread
  still holds the season it is sending.
- **Memory over the computed season**: the live season's objects and the seed hold about
  1.6 GB after the seed read (1,580 to 1,664 MB resident); each full render then adds 2.4 to
  2.9 GB, of which about 2.7 GB is the read of every season's team years as objects (local
  profile, sampling the main thread's stack with the resident set). A render that read the
  team pages' columns without making objects would bring the cycle near 3 GB; that is a
  change to the renderers, not measured here.
- **Cost of 8 GiB**: memory is billed while running at $0.0000025 a GiB-second, so 8 GiB
  costs $0.036 an hour more than 4 GiB: about $146 a year over the design's 4,066 watch-day
  hours (computed).

## Speed: the busy stretch's cycle (weeks 2 to 8)

Seconds from the cycle's start. Rows: 5,772 changed rows built and sent in a thread. Files:
3,674 changed files (14.7 MB) of the 9,903 rendered.

| | 1 vCPU, 6 GiB (slow host) | 1 vCPU, 8 GiB, first run (fast host) | 1 vCPU, 8 GiB, second run (fast host) | 2 vCPU, 8 GiB (fast host) |
|---|---|---|---|---|
| Asking the stand-in: 84 requests, 5.8 MB | 3.2 | 3.3 | 0.6 | 3.3 |
| Computing, the whole season (step) | 14.5 (whole season 9.0, ingest 2.1) | 7.3 (4.6, 1.0) | 7.0 (4.4, 1.0) | 6.9 (4.2, 0.9) |
| Full render, every file (step) | 36.2 | 21.9 | 20.6 | 19.7 |
| The changed files' own share of the render | 12.1 | 7.2 | 7.1 | 6.5 |
| **Processor steps end** (compute and render) | **53.9** | **32.6** | **28.2** | **29.9** |
| Rows built and sent, in a thread meanwhile (step) | 25.3 (plan 6.7) | 18.1 (plan 3.9) | 10.8, built only (in-container row store) | 16.5 (plan 2.8) |
| Uploads of the changed files (step), during the next computation | 27.3 (put median 0.21 s) | 63.4 (0.53 s) | 19.2 (0.14 s) | 64.9 (0.54 s) |
| The next computation while uploading (step; alone above) | 33.8 | 9.0 | 12.5 | 8.9 |
| **Files written** | **88.2** | **96.0** | **47.4** | **94.8** |

The second 8 GiB run built its rows into the suite's in-memory row store inside the
container: from 02:25 PT the rehearsal's row store answered 401 to the rehearsal Worker's
token as Google's secret store holds it (version 1, unchanged since Tue 12-22), so that run
measures building, not sending. Its sources: [runs/1vcpu-6gib.json](runs/1vcpu-6gib.json),
[runs/1vcpu-8gib-first.json](runs/1vcpu-8gib-first.json),
[runs/1vcpu-8gib.json](runs/1vcpu-8gib.json), [runs/2vcpu-8gib.json](runs/2vcpu-8gib.json).

- The computing step's time includes a deep copy of the model's start-of-day state the
  measurement takes (1.4 to 2.9 s), which the watcher, computing whole every cycle, does
  not take; the whole-season figure in brackets leaves it and the ingest out.
- **Against 66 s**: the processor steps hold it on every shape that ran (28 to 54 s). The
  files' uploads do not hold the design's 12 s: 19 to 65 s for 3,674 objects. On 1 vCPU of a
  slow host the 32 upload threads slowed the next computation 2.3 times (14.5 to 33.8 s);
  a cycle started then would end its processor steps after about 3.2 + 33.8 + 36.2 = 73 s,
  over 66 s. On fast hosts the next computation was slowed 1.2 to 1.8 times (7.0 to 12.5 s).
  R2's put time differed from run to run, 0.14 to 0.54 s at the median, and set the upload
  time; its cause was not measured (placement is Cloudflare's; the location was not
  recorded).
- **A second vCPU** changed little in one process: the processor steps 29.9 against 28.2 to
  32.6 s, the uploads as slow as the first 8 GiB run's.

## Speed: week 1

The score 2026miche_qm25 on Sat 2026-03-07. Seconds from the cycle's start.

| | As TBA served it (17,624 rows, 1,908 files) | Every later match held (33,850 rows, 2,154 files) |
|---|---|---|
| Shape, host | 1 vCPU, 8 GiB, fast, second run | the same run |
| The season | 2,041 matches | 18,361 matches (to 05-28), 17,104 unplayed |
| Asking the stand-in (29 requests, 4.9 MB) | 0.3 | 0.3 |
| Computing, the whole season (step) | 2.5 (whole season 1.5) | 13.3 (the replay's `season_at`) |
| Full render (step) | 18.7 | 24.8 |
| **Processor steps end** | **21.5** | **38.4** |
| Rows built, in a thread, into the in-container row store (step) | 21.2 | 57.5 |
| Uploads (step) | 9.6 (1,908 objects) | 33.5 (2,154 objects) |
| The next computation while uploading (step) | 6.1 | 27.2 |
| **Everything written** | **31.1** | **71.9** |
| Peak resident | 5,154 MB | 6,168 MB |

- **Rows sent to the real row store** in week 1 were measured only in the first runs, whose
  week-1 season was computed after the Saturday's in the same process and so held some of
  the Saturday's rosters (the TBA reader's tiered probe cache): 22,064 rows a cycle, sent
  in a thread during the render in 51.1 s (first 8 GiB run), 53.4 s (2 vCPU) and 97.8 s
  (6 GiB, slow host). At those rates (430 and 226 rows a second) the week-1 cycle's 17,624
  rows take 41 to 78 s, and 39,916 rows 93 to 177 s (scaled, not measured). The cache was
  emptied before each case from the second 8 GiB run on, which reproduced the per-score
  work's 17,624 rows and 1,908 files exactly.
- **Against 84 s** (week 1): as TBA served it, the processor steps end at 21.5 s and the rows
  at 41 to 78 s (scaled): it holds. With every later match held it does not: 71.9 s with the
  rows only built, 93 to 177 s with them sent (scaled).
- **The held case's season** has 33,850 rows a cycle, not the replay's 39,916: the measured
  season ends on 05-28 (the stand-in refuses 2026bc's matches from 05-29, scored with no
  `post_result_time`), so the later off-season events are not in it.
- **Choice 5 (b), the rows in a second process on a second vCPU** (2 vCPU, 8 GiB, the first
  held case, 23,177 rows a cycle, sent to the real row store; a forked process with the
  pipeline's own publish step):

  | | Rows in a thread | Rows in a second process |
  |---|---|---|
  | Rows built and sent | 45.6 s | 38.4 s |
  | Processor steps end | 26.4 s | 24.7 s |
  | The next computation, while rows and uploads run | 12.9 s | 11.2 s |
  | Everything written | 54.0 s | 46.8 s |
  | cgroup peak | 5,969 MB | 7,742 MB (the fork's copy of the process) |

  It saved 7 s of 54, and needs the memory of a second process (about 1.8 GB more here).

## The rebuild and a new start after a stop

| | 1 vCPU, 4 GiB | 2 vCPU, 4 GiB | 1 vCPU, 6 GiB | 1 vCPU, 8 GiB | 2 vCPU, 8 GiB |
|---|---|---|---|---|---|
| First answer after `start()` | 9.1 s | 2.0 s | 17.5 s | 9.5 s | 1.0 s |
| Import | | | 10.0 s | 5.1 s | 4.3 s |
| Past seasons loaded, EPA seed and teams read | | | 14.1 s | 8.1 s | 7.7 s |
| Season computed whole (step) | | | 19.3 s | 10.9 s | 9.9 s |
| Every file rendered and digested | | | 34.4 s | 19.2 s | 19.2 s |
| Every row built | | | 25.5 s | 13.9 s | 14.2 s |
| **Ready** (from the process's start) | **62.9 s** | **97.0 s** | **106.8 s** | **59.1 s** | **57.0 s** |

- **First answer**: 9 to 17.5 s when the host had to pull the image (1.0 GB uncompressed),
  1.0 to 2.9 s otherwise.
- **After a stop** (1 vCPU, 8 GiB; [runs/1vcpu-8gib-restart.json](runs/1vcpu-8gib-restart.json)):
  the instance was killed (`destroy()`, as a host stop that gives no time) while its first
  cycle rendered; it had stopped 3.9 s after the call. Started again under the same name, its
  process answered after 3.3 s and was ready after 101.6 s (108.5 s from the start call).
  That instance ran on a slow host: its first start had been ready after 103.3 s, while the
  measuring run's instance of the same shape was ready after 53.7 s. An earlier kill, during
  the first whole send, gave 2.9 s and 103.4 s
  ([runs/steps-alone-1vcpu-8gib-restart.json](runs/steps-alone-1vcpu-8gib-restart.json)).
- Not in the rebuild measured: reading the saved state and the records from the private
  bucket (the design's 56 MB), and asking TBA afresh over the network. Reading the past
  seasons' team years from R2 instead of the image: 128 MB in 23 objects read in 1.2 to
  1.3 s (written in 2.1 to 3.6 s).

## Writing

| What | Measured |
|---|---|
| 2,200 objects, 13.3 MB, the qualification score's make, 32 at a time, alone | 10.4 s (put median 0.14 s), 14.5 s (0.20 s), 37.4 to 38.1 s (0.53 s) |
| 3,674 objects, 14.7 MB, the busy stretch's files, during the next computation | 19.2 s, 27.3 s (25.5 s alone), 63.4 to 64.9 s |
| 128 MB of past seasons' team years, 23 objects: written, read | 1.2 to 3.6 s; 1.1 to 1.3 s |
| Every row, 33,334, the first send to an empty record, alone | 47.7 to 51.1 s (fast hosts), 65.6 to 75.3 s (slow hosts) |
| 5,772 rows, in a thread during the render | 16.5 to 18.1 s (fast), 25.3 s (slow; 16.9 s alone) |

- The put times grouped by run, not by host speed: the fastest puts were on a fast host,
  the 0.53 s puts on fast hosts too.
- No put was refused or retried; the R2 key is the rehearsal's (the account's derived key).
- The row store's check after each send found its counts differing from the measurement's
  record (`row-store-differs`): the rehearsal's row store held rows of the rehearsal's own
  runs that the measurement's empty record did not. It does not change the timings.

## Calibration: three believed behaviours of R2's conditional writes

Seen Wed 2026-12-23 at 00:56 PT, from an aarch64 Linux machine, against
`statbotics-matchday-private` under `measure/calibration/` (removed after; none left),
through `site_store.R2Mirror` with the rehearsal's R2 key:

| Behaviour the store relies on | `site_store.FakeMirror` | Real R2 |
|---|---|---|
| A put with `If-Match` on a stale ETag is refused | `RecordConflict` | 412 `PreconditionFailed`; `R2Mirror.put` raises `RecordConflict`; the object is unchanged |
| A put with `If-None-Match: *` on an existing key is refused | `RecordConflict` | 412 `PreconditionFailed`; `R2Mirror.put` raises `RecordConflict`; the object is unchanged |
| A single-part put's ETag is the quoted MD5 of the body | `'"' + md5 + '"'` | the same, from the put's answer and from a read |

Also seen: `If-Match` with the current ETag writes (200); `If-None-Match: *` on an absent key
writes (200). No difference from the fake.

## The design's "unit 1" links against the measurements

| Link (the design's figure) | Measured |
|---|---|
| The cycle under way, 41 s | processor steps 28 to 54 s; with the next computation slowed by uploads, about 73 s on a slow host of 1 vCPU |
| Computing, 15 s (3.0 s locally times 5) | the whole season 4.2 to 9.0 s, with the ingest 5.1 to 11.1 s; 9.0 to 33.8 s while uploads run |
| The score's own rows and files, 7 s; season-wide rows built, 7 s; sent, 3 s | the 5,772 rows of 23 scores built and sent in 16.5 to 25.3 s (2.8 to 6.7 s of it the plan) |
| Season-wide files rendered, 7 s | the full render as built 19.7 to 36.2 s; the changed files' own share 6.5 to 12.1 s |
| Files uploaded, index, live copies, 12 s | 3,674 objects 19 to 65 s; 2,200 objects 10 to 38 s (index and live copies not measured) |
| The rebuild, up to 2 minutes | 54 to 107 s; after a kill, ready after 102 s |
| Cold start, 12 s at most | 17.5 s when the host pulls the image |
| The container, 1 vCPU, 2 to 4 GiB | 1 vCPU, 8 GiB with the code as built |
| The nightly pass, 4 GiB | the same steps peaked at 4,027 MB of 4,096 MiB |
| Week 1: renders 22.5 s, rows of 16,169 built and sent 37 s, the cycle 80 s | 17,624 rows and 1,908 files: render 18.7 s, processor steps 21.5 s, rows sent 41 to 78 s (scaled), so the cycle about 45 to 80 s |
| Week 1 at 39,916 rows: 92 s, the cycle 135 s | 33,850 rows built in 57.5 s, everything 71.9 s with the rows only built; 39,916 rows sent 93 to 177 s (scaled) |
| Choice 5 (b), a second process building rows: about 268 s and 274 s instead of 361 s | 7 s saved on 23,177 rows (38.4 s against 45.6 s), about 1.8 GB more memory |
| The factor of 5 over the local machine | 1 to 2.3 |

## Not measured, and what is not settled

- **Why hosts differ** about twice in speed, and why R2's puts took 0.53 s at the median on
  the fast hosts against 0.21 s on the slow ones. The container's location was not recorded.
- **Asking TBA itself**: the stand-in answered from Cloud Run in us-central1; TBA's own times
  are the recorder's (median 219 ms).
- **The index, the team parts and the live copies** (`publish_index`, `sync_live_copies`)
  and the purge: not run; their objects are about 67 a cycle.
- **A render of the changed files alone**: the code has none; the changed files' share is
  summed from each file's share of its renderer.
- **Memory with a render that does not make every season's team years into objects**: not
  built, so not measured.
- **The rehearsal's row store** refused one whole send in the first 8 GiB run (about 02:10
  PT, its cause not captured then), and from 02:25 PT answered every send 401 to the token
  Google's secret store holds for the rehearsal Worker (version 1, unchanged). The Worker's
  copy of the token appears to have changed; the measurement did not change it, and a
  watcher build was being deployed against the rehearsal's resources during the night. So
  week 1's sends to the real row store, with the cache emptied, are not measured; the
  scaled figures above stand for them. The rehearsal's row store also holds the rows the
  measurement sent (whole seasons of 2026 at the measured moments), which its next run's
  fill replaces.
- **Ranges, not one figure**: each shape ran once (8 GiB twice), and hosts differ about
  twice in speed, so a figure is the range seen, not a distribution.

# The match-day watcher

Written Wed 2026-12-23 (Pacific). How the mirror keeps its data current: what runs, how
late a change at the source can reach the API and the pages, what it costs over a year,
and how it is proven. Every figure is derived in
[the details](2026-12-23-match-day-watcher-design-details.md), sectioned like this
document, and marked there **measured** (with the repository's code or on the real
service), **seen** (in an answer or a log) or **believed** (inferred; the first suspect
when the rehearsal disagrees). The build follows
[the plan](../plans/2026-12-23-match-day-watcher-plan.md).

Nothing is needed from the owner to build and prove this design, and no new credential.
Four trade-offs are the owner's ([Choices for the owner](#choices-for-the-owner)); the
build proceeds on the option recommended for each.

## The constraints

1. **API latency**: 99th percentile 2 s for ordinary requests and 5 s for pages of 1,000
   rows; a heavy client may be queued but must not slow others; abuse is answered 429
   eventually; the API stays exactly compatible with upstream Statbotics.
2. **Pages read static files only**, the tenet in the repository's
   [CLAUDE.md](../../../CLAUDE.md#tenet-pages-read-only-static-files).
3. **Data at most 5 minutes out of date** relative to The Blue Alliance (TBA, the source
   of every schedule, team list and score), in the API and in the pages.
4. **Average cost over a year about $50 a month**, ideally less.
5. **On Cloudflare**, with Google dropped.
6. **Team lists and match schedules promptly**, far more often than once a day, from the
   moment they are posted, before an event's matches start.

## Terms

- **The watcher** is one Python process that asks TBA, holds each live season in memory,
  computes it with the mirror's rating code, and writes what changed. A **live season**
  is the current season, and the previous one until Dec 28 (the 2026 season until Mon
  2026-12-28 00:00 PT).
- **A cycle** is one round of the watcher: ask, compute, write. A cycle starts every 30 s,
  or when the one before it ends if that took longer. **A publish** is a cycle's writing
  when it found a change.
- **The tick** is the five-minute pipeline that runs production as built. **The writer
  switch** is moving production's writing from the tick to the watcher (`DATA_WRITER` in
  `ship.env`; [the watcher-in-production design](2026-12-24-watcher-in-production-design.md)).
  It is not **the routing switch**, which moves the API addresses to the API Worker
  (DEPLOY.md §3, "The routing switch").
- **The row store** is the database the API Worker answers the public API from, as built.
  **Prepared files** are the data files pages read, at the mirror's **data address**.
- **A score's own changes** are the about 30 files and 75 rows its data changes directly:
  its event, its six teams, their next events, the season lists. **Season-wide figures**
  are values computed across a season and copied into many rows and files (ranks,
  percentiles, normalised EPA, the season's prediction accuracy): through them one score
  changes about 2,440 more rows. In prepared files they are kept in files of their own, the
  season figures file and the team figures parts of
  [the season-file design](2026-12-23-season-file-design.md), so one score writes 45 files
  (60 writes with the index, team part files and live copies; measured Fri 2026-12-25, `make
  season-file-volume`).
- **The starter** is a small Cloudflare Worker that asks TBA when the watcher is not
  running, starts and stops the watcher, purges Cloudflare's copies of changed files, and
  grants **the write right**, which one watcher holds at a time.
- **A watch day** is a day on which an event of a live season is within its window, 14 h
  before its first day to 12 h after its last, as the mirror already counts.
- **The rehearsal** is the existing re-run of the match day Sat 2026-03-21 (the recorded
  Saturday) against a stand-in for TBA, on its own Worker, row store and buckets; it is the
  acceptance test.

## The design

```mermaid
flowchart TB
  T["TBA"] -->|"every 30 s"| W["Watcher<br/>live seasons in memory"]
  S["Starter"] -->|"start, stop, write right"| W
  S -.->|"asks when the<br/>watcher is stopped"| T
  W -->|"changed rows"| R[("Row store")]
  W -->|"changed prepared files"| B[("R2 site bucket")]
  W -->|"purge list"| S
  W -->|"records"| P[("R2 private bucket")]
  R --> A["API Worker"]
  B --> E["Cloudflare edge"]
  A --> C["API clients"]
  E --> V["Browsers"]
```

- **Asking, every day of a live season.** Events playing or starting within 7 days, and
  the season's event list, every 30 s; events 8 to 60 days out every 5 minutes; further
  out every 30 minutes; events ended but not yet settled (84 h after their end) every 5
  minutes. These are **the tiers**, [tabled in the details](2026-12-23-match-day-watcher-design-details.md#asking-tba).
  The watcher asks while it runs, on watch days; on other days the starter asks and starts
  the watcher when an answer changed. Team lists are asked without TBA's version tag, which
  has been seen unchanged while a list filled.
- **Computing.** Every cycle computes each live season whole with the rating code the
  tick uses, unchanged, so its results are the tick's by construction: 4.2 to 9.0 s in a
  container for the recorded Saturday's season (measured).
- **Writing.** A cycle never waits for the previous cycle's writes. It hands its rows over
  before it renders any file, in three batches: the score's own rows, the rows of teams
  that have played, then the rows of teams with no match yet (most of week 1's rows). Then
  it hands over the score's own files (its event's and teams' files, the season lists and
  parts, the team figures parts, the season figures file, home, Upcoming), then the other
  files. The season figures file goes with the event file because the score's event page
  draws its season figures from it. A score's own rows go ahead of any other rows still
  waiting. Only what changed is sent. The fixed
  addresses it changed (the index of files, the live copies, the fixed-name files) are
  purged at Cloudflare through the starter. A visitor therefore sees a score, its event and
  its teams first, and other teams' ranks and percentiles some seconds later.
  [Details](2026-12-23-match-day-watcher-design-details.md#writing).
- **Pages** keep the index and each file they read as current for 30 s and 30 s, where
  pages as built keep them 60 s each; this is in [the backlog](../backlog.md), not part of
  the writer switch, which meets the 5-minute constraint without it.
- **Where it runs.** The watcher runs in a Cloudflare container of 2 vCPU and 4 to 6 GiB.
  Two things are built for that size, both shown necessary by the measurements: the past
  seasons' team years, which every render of team pages reads as objects (about 2.7 GB and
  a large part of the render's time), are held once in a compact form; and uploads run in a
  process of their own, many at once, on the second vCPU. As built and measured, the
  watcher needs 1 vCPU with 8 GiB. It also runs as a plain process, so its first real run
  can be on the rehearsal's existing machines; its goal is met only in a Cloudflare
  container.
- **The nightly pass.** Each night a separate container takes the answers the watcher held,
  computes each live season whole and compares with what was published; a difference is
  the failure `watcher-differs`, and the watcher writes the repair. It then asks TBA afresh
  for every event and hands any change to the watcher.
- **Starting, deploys, restarts.** A new watcher computes everything before its first write.
  A deploy hands the write right over in order, with no gap. A host restart, which
  Cloudflare does at irregular times, stops the watcher about 140 s (108.5 s measured from
  the start call to ready on a slow host, plus up to 30 s for the starter to notice;
  Choice 3).
  [Details](2026-12-23-match-day-watcher-design-details.md#starting-deploys-and-restarts).
- **Failures stay visible.** A write that fails, a change later than its deadline counted
  from when it appeared at TBA, and a watcher that stopped cycling are each a recorded
  failure in the failure check and Sentry. No fallback is added.

## How late a change can be

From the moment TBA's own API would give a change to the moment a client or a visitor can
see it, on the slower of the two kinds of Cloudflare host seen (they differ about twofold),
with local seconds scaled to a container by 1.25 (the compute step's container measurement)
to 3 (the rating steps' ratio, a deliberate upper bound). The figures, and the working of
each link, are
[the architecture page's §5](https://github.com/chondl/statbotics/blob/docs/soc-progress-6/docs/superpowers/plans/2026-12-24-match-day-architecture.md#5-likely-performance),
from the whole-day local run of the recorded Saturday and the week-1 local run. Fixed
waiting: TBA's own cache 61 s (seen), up to one cycle 30 s, the API Worker's cache 30 s, the
purge reaching the edge 7 s (estimated), and inside an open visit the page's two copies at
30 s each: 121 s to the API, 98 s to a page loaded, 158 s to a page reached inside an open
visit. Pages as built keep each copy 60 s, which adds 60 s to the last column until the
backlog's 30 s copies ship.

**Weeks 2 to 8, slow host** (bold is over 300 s):

| Path | ×1.25, median cycle | ×3, median cycle | ×1.25, 90th percentile cycle | ×3, 90th percentile cycle |
|---|---|---|---|---|
| API: the score's own rows | 146 s | 210 s | 199 s | **338 s** |
| API: every changed row | 154 s | 218 s | 222 s | **366 s** |
| Page loaded | 127 s | 198 s | 186 s | **340 s** |
| Page reached inside an open visit | 187 s | 258 s | 246 s | **400 s** |

**Week 1, slow host** (bold is over 300 s):

| Path | ×1.25, median cycle | ×3, median cycle | ×1.25, slowest of three cycles | ×3, slowest of three cycles |
|---|---|---|---|---|
| API: the score's own rows | 143 s | 213 s | 185 s | **312 s** |
| API: every changed row, rows at 226 a second (measured) | 229 s | **311 s** | 270 s | **410 s** |
| API: every changed row, rows at 800 a second (estimated) | 173 s | 255 s | 214 s | **354 s** |
| Page loaded | 133 s | 219 s | 178 s | **328 s** |
| Page reached inside an open visit | 193 s | 279 s | 238 s | **388 s** |

- **Read across**: at ×1.25 every path holds with at least 30 s to spare up to the 90th
  percentile cycle and the slowest of three week-1 cycles. At ×3 week 1's every-row path
  misses at the median cycle (311 s), and every path misses at the 90th percentile or
  slowest cycles. The slowest tenth of cycles is not covered; timing whole cycles in a
  container settles it.
- **Week 1's rows are the thin link**: 17,624 rows take 41 to 78 s to build and send,
  longer than a cycle, so a cycle's rows can wait for the previous cycle's; the plan tunes
  their batching before the real rehearsal. Postings, corrections and restarts are in
  Choices 2 to 4.
- **Week 1 holds no later week's schedule.** Match schedules are posted 24 hours or less
  before their matches (the owner, Wed 2026-12-23), so a week-1 score rewrites the 17,624
  rows of the season as TBA serves it, never the 33,850 a season with every later match
  scheduled would have. Were far-off schedules ever held, updating their rows infrequently
  until closer to match time is acceptable; it is not built.
- **No hot loop is rewritten in another language** (the owner, Wed 2026-12-23). Most of
  week 1's lateness is fixed waiting (TBA's cache, the cycle under way, the API Worker's
  cache), not computing; the levers first in line if more margin is needed are a shorter
  cycle and a shorter API Worker cache.

## Cost through the year

On 2026's calendar: 12,296 publishes drive the write rows, 4,066 watch-day hours the
container row. The figures are
[the architecture page's §4](https://github.com/chondl/statbotics/blob/docs/soc-progress-6/docs/superpowers/plans/2026-12-24-match-day-architecture.md#4-likely-cost)
at 2 processors and 6 GiB, with what
[the watcher-in-production design](2026-12-24-watcher-in-production-design-details.md#cost-through-the-year)
adds (past-season runs, the nightly recheck of past seasons, dated frozen answers, superseded
files kept until the removal).

| Part | Low | Middle | High |
|---|---|---|---|
| Workers Paid plan (already paid) | $60 | $60 | $60 |
| The watcher's container on watch days, 2 processors 6 GiB | $251 | $255 | $276 |
| The watcher's starts on other days | $2 | $5 | $8 |
| The nightly pass, every night | $8 | $9 | $10 |
| The starter, its asking and purges | $0 | $0 | $0 |
| Prepared file writes | $0 | $0 | $1 |
| Row writes (1.0 row billed per row changed, measured) | $0 | $0 | $4 |
| Reads after purges | $0 | $3 | $19 |
| The row store's running time | $0 | $48 | $96 |
| Superseded files kept until the removal | $0 | $3 | $6 |
| Past-season runs, the nightly past recheck, dated frozen answers | $0 | $2 | $4 |
| **The year** | **$321** | **$385** | **$484** |
| **A month** | **$27** | **$32** | **$40** |

Under $50 a month at every point. If Cloudflare bills two processors only as its listed
8 GiB size, the year is $73 more: $557 at the high end, $46 a month. Memory is billed while
running, which is why holding the past seasons compactly is in this build.
Prepared file writes are about 1.4 million a year with season-wide figures in their own
files, 0.95 million in March, the busiest month, at R2's free million a month
([the season-file design](2026-12-23-season-file-design.md#figures)). Season-wide figures
multiply a score's row writes by about 30; the [later improvement](#the-later-improvement)
removes most of that.

## Risks and what is done about each

| Risk | What is done |
|---|---|
| Hosts of one shape differ about twofold in speed, and R2's write time varied 0.14 to 0.54 s at the median from run to run, causes unknown | The chain takes the slow figures; the rehearsal measures the two build items on whatever hosts it gets |
| The two build items do not give what is believed (render without the past seasons' read, uploads many at once in their own process) | Each is built with its test before the real rehearsal; without them a page within a visit is 339 s on a slow host |
| Writes every cycle slow the API | The rehearsal's rule on API latency while writing; reads during the earlier replay of 2026-03-21 kept a 99th percentile of 739 ms, at a fourteenth of the watcher's writes |
| Two watchers writing at once | Only the holder of the write right writes; the row store and the index refuse an older holder |
| The recording holds no posted team list or schedule | The stand-in posts them in a scenario built from recorded data, with the watcher running and stopped |
| About 19 times the tick's requests to TBA, most answered 304 | TBA states no limit; repeats within its minute are believed to come from its cache; asks failing for 145 s are a failure |

## How it is proven

- **Correct**: the watcher's rows and prepared files equal the tick's whole-season publish
  of the same answers at every cycle of a recorded slice (across a night, with
  corrections), and every hour of the whole recorded Saturday.
- **Fast enough**: the rehearsal, as a plain process and then in a Cloudflare container,
  passes when every change is within 5 minutes in the API and through the edge, postings
  included, the API meets constraint 1 while the watcher writes, and the row store equals
  the whole-season tables. Tests: the [plan's Verification](../plans/2026-12-23-match-day-watcher-plan.md#verification).

## How each constraint is met

| Constraint | Verdict |
|---|---|
| 1. API latency | Met as built: the API Worker answers from the row store with its cache, queues a client past 4 requests in flight, answers 429 past 600 a minute, and its answers are compared with the server's for compatibility. New is only the writing every cycle, judged by the rehearsal |
| 2. Static pages | Met: pages still read only prepared files; the purge and the 30 s copies run no Worker on a page's request |
| 3. 5 minutes | Met on a slow host up to the 90th percentile cycle in weeks 2 to 8 and the slowest of three week-1 cycles at the lower scaling (at least 30 s to spare); at the upper scaling week 1's every-row path misses at the median cycle (311 s) and every path misses at the slower cycles ([How late a change can be](#how-late-a-change-can-be)). Schedules are posted 24 hours or less ahead, so no later schedule is held. Not met for events far ahead and settled corrections (Choice 4), and across a host restart (Choice 3); thin on days without play (Choice 2) |
| 4. Cost | $27 to $40 a month, $32 at the middle, at 2 processors and 6 GiB; $46 at the high end if two processors are billed as the 8 GiB size |
| 5. Cloudflare | The watcher, the starter, the nightly pass, past-season runs, the row store and the pages run on Cloudflare and use nothing at Google. After the writer switch nothing at Google writes: the daily jobs move to the watcher and the nightly pass ([the watcher-in-production design](2026-12-24-watcher-in-production-design.md), "Where Google's jobs go") |
| 6. Prompt team lists | Met: asked every day, every 30 s within 7 days of an event |

## Running beside production until the writer switch

The watcher runs only on the rehearsal's own resources, guarded as the rehearsal is;
production's settings and pages do not change for it until the writer switch.
[Details](2026-12-23-match-day-watcher-design-details.md#running-beside-production-until-the-writer-switch).

## Choices for the owner

### Choice 1: how often season-wide figures are written

Season-wide figures are most of the writes. **As built** the tick's first rehearsal run
measured a median of 5 min 45 s and a worst of 27 min 45 s to the API.

| | (a) Every cycle | (b) Every 120 s |
|---|---|---|
| Ranks, percentiles, normalised EPA, accuracy | as in the table above | up to 286 s in the API, 300 s in a page within a visit |
| Writes a year; the year | $111 to $189; $30 to $55 a month, $42 middle | $64 to $176; $26 to $54 a month, $40 middle |

**Recommendation (a)**: it meets constraint 3, which (b) does not for pages, and its cost is
under $50 at the middle. **The build proceeds on (a).**

### Choice 2: days without play

On the 169 days of 2026 with no event in its window the watcher is stopped and the starter
asks. **As built** the tick asks hourly on such days and asks no team list but those of
events its filters dropped.

| | (a) Watcher running every day | (b) Starter asks and starts the watcher |
|---|---|---|
| A posted team list or schedule, events within 7 days | as in the table above | about 232 s to the API, 221 s to a loaded page, 281 s to a page within a visit |
| Added a year | $185 to $270 | $2 to $8 |

**Recommendation (b)**: it meets 5 minutes, thinly for a page within a visit (the watcher's
start to ready, 108.5 s measured on a slow host, is most of it). **The build proceeds on
(b).**

### Choice 3: a second watcher on standby

A host restart stops the watcher about 140 s: up to 30 s for the starter to notice, and
108.5 s measured from the start call to ready after a kill mid-cycle on a slow host
(54 to 63 s on fast hosts). A standby holding the same memory without the write right would
take over in seconds. **As built** the tick runs again from its last snapshot.

| | (a) No standby | (b) A standby on watch days |
|---|---|---|
| Changes in a restart's gap | up to about 140 s later | seconds later |
| Added a year | $0 | $178 to $251 |

**Recommendation (a)** until the rehearsal and the first weeks of 2027 show how often hosts
restart; none was seen in 85 minutes of measurement. **The build proceeds on (a).** The short
measurement of Fri 2026-12-25 measured a whole restart at 192 s to the first write and its
changes up to 361 s to the API: the owner accepted that lateness on Fri 2026-12-25, with
restarts counted in weeks 1 and 2 of 2027
([the watcher-in-production design](2026-12-24-watcher-in-production-design.md#a-host-restart-during-play-accepted)).

### Choice 4: how often events further away are asked

**As built** the tick asks only events within their dates; a correction at a settled event
waits for some later run.

| | (a) The tiers | (b) Every event not settled, every 30 s |
|---|---|---|
| Team list or schedule 8 to 60 days out; further out | about 9 minutes; about 34 minutes | as in the table above |
| Correction at an event ended, not settled; settled | about 9 minutes; the next night | as in the table above; the next night |
| Requests to TBA at peak | about 8 a second on a busy match day | about 25 a second in January and February, when nothing plays |

**Recommendation (a)**: constraint 6 is met many times a day, and (b) asks a volunteer service
about 25 times a second for changes that come days ahead. **The build proceeds on (a).**

## The later improvement

Each its own feature after this one is proven, none changing what a page or client sees:
**ranks and normalised EPA computed by the API Worker when it reads a row** (row writes
about $52 to $129; the year about $300 to $600, $25 to $50 a month). A
**saved point**, computing each cycle from the rating state at the day's start (half the
whole season's 4.2 to 9.0 s), would shorten the cycle 2 to 5 s.

## Differences from the code as built

The tick is replaced by the watcher and the starter (in the rehearsal now, in production
at the writer switch); the watcher keeps its state in R2, not Google's storage; TBA is asked every
day of a live season, team lists included;
the rehearsal gains the watcher, an edge-read data address, postings and rules from each
change's appearance; the [server design](2026-12-16-server-on-cloudflare-design.md)'s
watcher and purge-only token are replaced, and its row costs were a quarter of the
metered writes. The code-level list is in the
[details](2026-12-23-match-day-watcher-design-details.md#differences-from-the-code-as-built).

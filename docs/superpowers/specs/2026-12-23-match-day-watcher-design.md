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
Five trade-offs are the owner's ([Choices for the owner](#choices-for-the-owner)); the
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
- **The tick** is the five-minute pipeline that runs production as built. **The cutover**
  is moving production from the tick to the watcher: the owner's decision.
- **The row store** is the database the API Worker answers the public API from, as built.
  **Prepared files** are the data files pages read, at the mirror's **data address**.
- **A score's own changes** are the about 30 files and 75 rows its data changes directly:
  its event, its six teams, their next events, the season lists. **Season-wide figures**
  are values computed across a season and copied into many rows and files (ranks,
  percentiles, normalised EPA, the season's prediction accuracy): through them one score
  changes about 2,170 more files and 2,440 more rows.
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
  tick uses, unchanged, so its results are the tick's by construction: 3.0 s locally for
  the recorded Saturday's season.
- **Writing.** A cycle never waits for the previous cycle's writes. It writes a score's own
  rows and files first, then the season-wide rows, then the season-wide files; in week 1
  of a season, when every row and file changes, files go first. Only what changed is sent.
  The fixed addresses it changed (the index of files and the live copies) are purged at
  Cloudflare through the starter. [Details](2026-12-23-match-day-watcher-design-details.md#writing).
- **Pages** keep the index and each file they read as current for 30 s and 30 s, where
  pages as built keep them 60 s each; this ships with the cutover.
- **Where it runs.** The watcher runs in a Cloudflare container of 1 vCPU and 2 to 4 GiB;
  the plan's first unit measures its speed and size. It also runs as a plain process, so
  its first real run can be on the rehearsal's existing machines; its goal is met only in a
  Cloudflare container.
- **The nightly pass.** Each night a separate container takes the answers the watcher held,
  computes each live season whole and compares with what was published; a difference is
  the failure `watcher-differs`, and the watcher writes the repair. It then asks TBA afresh
  for every event and hands any change to the watcher.
- **Starting, deploys, restarts.** A new watcher computes everything before its first write.
  A deploy hands the write right over in order, with no gap. A host restart, which
  Cloudflare does at irregular times, stops the watcher about 160 s (believed; Choice 3).
  [Details](2026-12-23-match-day-watcher-design-details.md#starting-deploys-and-restarts).
- **Failures stay visible.** A write that fails, a change later than its deadline counted
  from when it appeared at TBA, and a watcher that stopped cycling are each a recorded
  failure in the failure check and Sentry. No fallback is added.

## How late a change can be

Worst case, from the moment TBA's server has a score to the moment it can be seen. The
watcher's own links are believed until the plan's first unit measures them in a container;
the [details](2026-12-23-match-day-watcher-design-details.md#how-late-a-change-can-be)
give each of the twelve links.

| | API | Page loaded | Page reached within an open visit |
|---|---|---|---|
| TBA's own cache (seen) | 61 s | 61 s | 61 s |
| The watcher: the cycle under way, asking, computing, writing (believed) | 78 s | 99 s | 99 s |
| Caches: the API Worker's 30 s (code); the page's 30 s and 30 s (the design) | 30 s | 0 s | 60 s |
| **Weeks 2 to 8: total, margin** | **169 s, 131 s** | **160 s, 140 s** | **220 s, 80 s** |
| **Week 1, every row rewritten (17,624, measured): total, margin** | **259 s, 41 s** | **210 s, 90 s** | **270 s, 30 s** |
| **Week 1 if every later schedule were held (39,916 rows)** | **361 s, 61 s over** | **261 s** | **321 s, 21 s over** |

- **A score's own changes** reach each view 14 to 21 s sooner; in week 1's worst case the
  score itself reaches the API in 249 s, its ratings later ([Choice 5](#choice-5-week-1-if-tba-holds-later-schedules)).
- **The cycle** must stay under 66 s in weeks 2 to 8 and 84 s in week 1 for these margins
  to stay 30 s or more; believed 41 s and 84 s.
- **Postings, corrections and restarts** have their own figures in Choices 2 to 4. The
  rehearsal measures every view from each change's appearance at the stand-in.

## Cost through the year

On 2026's calendar: 12,296 publishes drive the write rows, 4,066 watch-day hours the
container row. [Derivations](2026-12-23-match-day-watcher-design-details.md#cost-through-the-year).

| Part | A year |
|---|---|
| Workers Paid plan (already paid) | $60 |
| The watcher's container on watch days | $104 to $178 |
| The watcher's starts on other days | $2 to $8 |
| The nightly pass, every night | $9 |
| The starter, its asking and purges | $0, inside the plan |
| Prepared file writes | $110 |
| Row writes | $111 to $188 |
| Reads after purges, Durable Object time, files awaiting removal | $0 to $141 |
| **The year** | **$396 to $694: $33 to $58 a month, $45 at the middle** |

Season-wide figures multiply a score's file writes by about 70 and its row writes by about
30; each row sent is metered as 4.2 rows written (the row store's indexes, measured). The
row range is week 1's: 17,624 rows a publish, up to 39,916 if later schedules are held. A
second vCPU barely moves the container's cost: only active processor time is billed.

## Risks and what is done about each

| Risk | What is done |
|---|---|
| The container's speed is not measured; the watcher's links rest on a factor of 5 over the local machine | The plan's first unit measures whole cycles in containers of 1 and 2 vCPU before anything rests on them |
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
| 3. 5 minutes | Met in weeks 2 to 8 and in week 1 as measured; not met in week 1 if TBA holds later schedules (Choice 5), on days without play for a page within a visit (Choice 2), for events far ahead and settled corrections (Choice 4), and across a host restart (Choice 3) |
| 4. Cost | $33 to $58 a month, $45 at the middle |
| 5. Cloudflare | The watcher, the starter, the nightly pass, the row store and the pages run on Cloudflare and use nothing at Google. Still at Google after the cutover: the daily recheck of past seasons, team details and icons, until the [server design](2026-12-16-server-on-cloudflare-design.md) moves them |
| 6. Prompt team lists | Met: asked every day, every 30 s within 7 days of an event |

## Running beside production until the cutover

The watcher runs only on the rehearsal's own resources, guarded as the rehearsal is;
production's routing, settings and pages do not change until the cutover.
[Details](2026-12-23-match-day-watcher-design-details.md#running-beside-production-until-the-cutover).

## Choices for the owner

### Choice 1: how often season-wide figures are written

Season-wide figures are most of the writes. **As built** the tick's first rehearsal run
measured a median of 5 min 45 s and a worst of 27 min 45 s to the API.

| | (a) Every cycle | (b) Every 120 s |
|---|---|---|
| Ranks, percentiles, normalised EPA, accuracy | as in the table above | up to 278 s in the API, 329 s in a page within a visit |
| Writes a year; the year | $221 to $298; $33 to $58 a month | $132 to $243; $26 to $53 a month |

**Recommendation (a)**: it meets constraint 3 and stays under $50 at the middle. **The build
proceeds on (a).**

### Choice 2: days without play

On the 169 days of 2026 with no event in its window the watcher is stopped and the starter
asks. **As built** the tick asks hourly on such days and asks no team list but those of
events its filters dropped.

| | (a) Watcher running every day | (b) Starter asks and starts the watcher |
|---|---|---|
| A posted team list or schedule, events within 7 days | as in the table above | 263 s to the API, 291 to 321 s to a page within a visit, believed |
| Added a year | $101 to $185 | $2 to $8 |

**Recommendation (b)**: it misses 5 minutes only for a page within a visit, by the watcher's
start, which unit 1 measures. **The build proceeds on (b).**

### Choice 3: a second watcher on standby

A host restart stops the watcher about 160 s, believed: up to 30 s for the starter to
notice, 12 s to start, 2 minutes to compute everything. A standby holding the same memory
without the write right would take over in seconds. **As built** the tick runs again from
its last snapshot.

| | (a) No standby | (b) A standby on watch days |
|---|---|---|
| Changes in a restart's gap | up to about 160 s later | seconds later |
| Added a year | $0 | $104 to $178 |

**Recommendation (a)** until the rehearsal and the first weeks of 2027 show how often hosts
restart; none was seen in 85 minutes of measurement. **The build proceeds on (a).**

### Choice 4: how often events further away are asked

**As built** the tick asks only events within their dates; a correction at a settled event
waits for some later run.

| | (a) The tiers | (b) Every event not settled, every 30 s |
|---|---|---|
| Team list or schedule 8 to 60 days out; further out | about 9 minutes; about 34 minutes | as in the table above |
| Correction at an event ended, not settled; settled | about 9 minutes; the next night | as in the table above; the next night |
| Requests to TBA at peak | about 5 a second | about 25 a second, in January and February |

**Recommendation (a)**: constraint 6 is met many times a day, and (b) asks a volunteer service
five times as much for changes that come days ahead. **The build proceeds on (a).**

### Choice 5: week 1 if TBA holds later schedules

A week-1 score moves every starting rating, so every row is rewritten: 17,624 rows for the
season as TBA served it on Sat 2026-03-07 (measured), 39,916 if every later match is held
(the earlier replay of that day, whose publishes of that size took up to 92 s). In that
case the score reaches the API in 249 s, its ratings in 361 s. **As built** the tick
writes week 1 every 5 minutes at best.

| | (a) As designed | (b) A second process building rows on a second vCPU in week 1 |
|---|---|---|
| Ratings in week 1 at 39,916 rows | 361 s in the API, 321 s in a page within a visit | about 268 s and 274 s, believed |
| Added | nothing | about $3 a year, and a second kind of process to build and prove |

**Recommendation (a)**: the case needs schedules posted a week ahead, which is believed not to
happen, and the rehearsal cannot show week 1. **Not known**: how far ahead TBA posts
schedules, and the container's speed. **The build proceeds on (a)**; unit 1 times both week-1
figures.

## The later improvement

Each its own feature after this one is proven, none changing what a page or client sees:
**season-wide figures in prepared files of their own** (file writes $110 to about $8 a
year); **ranks and normalised EPA computed by the API Worker when it reads a row** (row
writes about $52 to $129); together about $235 to $533 a year, $20 to $44 a month. A
**saved point**, computing each cycle from the rating state at the day's start (1.5 s
locally instead of 3.0 s), would shorten the cycle about 7 s.

## Differences from the code as built

The tick is replaced by the watcher and the starter (in the rehearsal now, in production
at the cutover); the watcher keeps its state in R2, not Google's storage; TBA is asked every
day of a live season, team lists included; pages keep their copies 30 s from the cutover;
the rehearsal gains the watcher, an edge-read data address, postings and rules from each
change's appearance; the [server design](2026-12-16-server-on-cloudflare-design.md)'s
watcher and purge-only token are replaced, and its row costs were a quarter of the
metered writes. The code-level list is in the
[details](2026-12-23-match-day-watcher-design-details.md#differences-from-the-code-as-built).

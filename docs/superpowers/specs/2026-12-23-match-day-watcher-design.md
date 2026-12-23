# The match-day watcher

Written Wed 2026-12-23 (Pacific). This is the design of how the mirror keeps its data
current: what runs, how late a change at the source can reach the API and the pages, what
it costs over a year, and how it is proven. Every figure is derived, with its source and
method, in [the details](2026-12-23-match-day-watcher-design-details.md), which are
sectioned like this document. The build follows
[the plan](../plans/2026-12-23-match-day-watcher-plan.md).

Nothing is needed from the owner to build and prove this design. Four trade-offs are the
owner's to decide ([Choices for the owner](#choices-for-the-owner)); the build proceeds on
the option recommended for each.

## The constraints

The design is judged against these six and nothing else:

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

- **The watcher** is one Python process that asks TBA about the events that matter, holds
  each live season in memory, and writes what changed. A **live season** is the current
  season, and the previous one until Dec 28 of its year.
- **A cycle** is one round of the watcher's work: ask TBA, compute, write. A cycle starts
  every 30 seconds, or as soon as the one before it ends when that took longer.
- **The tick** is the five-minute pipeline that runs production as built; the watcher
  computes with the same rating code.
- **The row store** is the SQLite database in a Cloudflare Durable Object from which the
  API Worker answers the public API, as built.
- **Prepared files** are the data files in R2, Cloudflare's object store, that pages
  read, as built. **The index** is the prepared file that names the current version of
  every other; pages read through it, or read a fixed **live copy** of a file that may
  still change.
- **EPA** is the rating the mirror computes for every team, match by match. A competition
  season has **weeks 1 to 8** of events; week 1 sets the season's score averages, from
  which every team's starting rating is made.
- **A score's own changes** are the about 30 prepared files and 75 rows its data changes
  directly: its event, its six teams, their next events, the season lists. **Season-wide
  figures** are values computed across the season and copied into many rows and files:
  every team's ranks and percentiles, normalised EPA, the season's prediction accuracy.
  Through them one score changes about 2,170 more files and 2,440 more rows.
- **The saved point** is the rating state of a season after every match before the day's
  first unfinished match, from which the watcher computes the rest of the season.
- **The starter** is a small Cloudflare Worker with Durable Objects that asks TBA when the
  watcher is not running, starts and stops the watcher's container, purges Cloudflare's
  copies of changed files, and grants **the write right**, the permission to write, which
  one watcher holds at a time.
- **The rebuild** is what a watcher does on start before it may write: read its saved
  state, ask TBA afresh, compute every live season whole.
- **The nightly pass** is a whole-season computation in a container of its own each
  night, which checks the watcher's results.
- **A watch day** is a day on which an event of a live season is within its dates, from 14
  hours before its first day to 12 hours after its last, the window the mirror already
  uses. **The replay** is an earlier measurement that sent a recorded day's publishes to
  a test row store on Cloudflare and timed them.
- **The rehearsal** is the existing replay of the match day Sat 2026-03-21 against a
  stand-in for TBA, on its own Worker, row store and buckets; it is the acceptance test.

## The design

```mermaid
flowchart TB
  T["TBA"] -->|"every 30 s"| W["Watcher<br/>live seasons in memory"]
  S["Starter"] -->|"start, stop, write right"| W
  S -.->|"asks when the<br/>watcher is stopped"| T
  W -->|"changed rows"| R[("Row store")]
  W -->|"changed prepared files"| B[("R2 site bucket")]
  W -->|"purge list"| S
  W -->|"saved state"| P[("R2 private bucket")]
  R --> A["API Worker"]
  B --> E["Cloudflare edge"]
  A --> C["API clients"]
  E --> V["Browsers"]
```

**What is asked, every day of a live season.** TBA's answers carry an ETag, a version tag
that lets an unchanged answer come back empty; the team list's has been seen unchanged
while the list filled, so team lists are asked without it.

| What | How often | Asked by |
|---|---|---|
| The season's event list (new events, dates) | every 30 s, with ETag | the watcher, else the starter |
| Matches and team list of events playing or starting within 7 days | every 30 s | the watcher, else the starter |
| The same, events starting in 8 to 60 days | every 5 minutes | the watcher, else the starter |
| The same, events further out | every 30 minutes | the watcher, else the starter |
| Matches of events ended but not settled (84 hours after their end) | every 5 minutes, with ETag | the watcher, else the starter |
| Rankings and alliances | when an event's matches changed, and alliances on every cycle while they are chosen | the watcher |
| Every event of the season, without condition | each night | the nightly pass |

The watcher runs on watch days. On other days the starter asks, keeps a digest of each
answer of status 200, and when one changes starts the watcher with the paths that changed;
the watcher stops once its own answers show those changes and are written. On the busiest
recorded day this is about 4 requests a second, mostly answered from TBA's own cache.

**What is computed.** A change is computed with the tick's rating code from the saved
point: 1.5 s on the recorded Saturday's season against 3.0 s whole, identical in every case
measured. A change that reaches before the saved point makes the watcher compute the
season whole and take a new saved point: any week-1 score, a corrected score or a moved
match before the point, a changed team list, a new team or event, new dates. In week 1
the whole-season computation and the rewrite of every row are forced by the rating code
itself: each week-1 score moves the season's averages and so every starting rating.

**What is written, in what order.** Each cycle computes from the newest answers and never
waits for the previous cycle's writes. It then writes in this order, each step building on
the processor while the sends and uploads of the steps before it run beside it:

1. the score's own rows, then its own files;
2. the season-wide rows;
3. the season-wide files, then the index, the changed live copies, and a purge of
   Cloudflare's copies of those few fixed addresses through the starter.

In week 1, when every row and file changes, files go before rows. Rows and files are
built and compared as built: only what changed is sent or uploaded. A write still in
flight when a newer cycle has a newer value for the same row or file gives way to it.

**Pages.** A page keeps the index and each file it read as current for 30 s, where pages
as built keep them 60 s; these two figures ship with the cutover to the watcher. With the
purge, a file's copy at Cloudflare's edge is replaced when it is written.

**Where it runs.** The watcher runs in a Cloudflare container of 1 vCPU and 2 to 4 GiB,
whose size and speed the plan's first unit measures. The starter keeps it running through
each watch day. The watcher also runs as a plain process, so that its first real run can
be on the rehearsal's existing machines; its goal is met only when it has run in a
Cloudflare container.

**The nightly pass.** Each night at 03:00 PT the starter starts the nightly pass in a
container of its own, without the write right, so it slows no watcher. It takes the
answers the watcher held at that moment and the watcher's results for them, computes each
live season whole from the same answers, and compares: any difference is the failure
`watcher-differs`, and the watcher then computes the season whole at its next cycle, which
writes the repair. The pass then asks TBA afresh for every event of each live season; an
answer that differs from the watcher's is handed to the watcher as a change, with no
failure. It also writes the season's tables to the private bucket.

**Starting, deploys and restarts.** On start the watcher reads its saved state from the
private bucket, asks TBA afresh and computes each live season whole; meanwhile visitors
see what was last published. A deploy starts the new watcher beside the old one; once the
new one is ready, the old one finishes its writes and gives up the write right, and the new
one reads the records of what was published again before its first write. A host restart,
which Cloudflare does at irregular times, stops the watcher for its start (3 to 12 s,
measured) and rebuild (believed under 2 minutes).

**Failures stay visible.** A row send or file write that fails is tried again as built,
then recorded with its subject; what it did not write still differs and is written by the
next cycle. Lateness is counted from when the change appeared at TBA (a score carries
TBA's own posting time): a score whose rows are not committed 270 s after it appeared, or
whose files are not purged 235 s after, is the failure `watcher-behind`. On a watch day a
watcher with no finished cycle for 145 s, or an event whose asks have failed for 145 s, is
a failure too (`late`, `watcher-blind`). Each reaches the failure check, the endpoint that
answers 503 while anything fails, and Sentry, the error service. No fallback is added.

## How late a change can be

The worst case in weeks 2 to 8, for a score's season-wide figures (the last thing a cycle
writes), from the moment TBA's server has the score. The
[details](2026-12-23-match-day-watcher-design-details.md#how-late-a-change-can-be) derive
each link; the links marked "unit 1" wait for the container's measurements.

| Link | API | Page loaded | Page reached within an open visit | Source |
|---|---|---|---|---|
| TBA's own cache | 61 s | 61 s | 61 s | seen: `max-age=61` on TBA's answers |
| The cycle under way when it appeared | 41 s | 41 s | 41 s | believed, unit 1: the cycle's own steps below |
| Asking TBA | 5 s | 5 s | 5 s | believed: TBA's answer times |
| Computing | 15 s | 15 s | 15 s | believed, unit 1: 3.0 s measured locally, 5 times slower |
| The score's own rows and files | 7 s | 7 s | 7 s | believed, unit 1 |
| Season-wide rows built | 7 s | 7 s | 7 s | believed, unit 1 |
| Season-wide rows sent | 3 s | | | believed: the replay's rate |
| Season-wide files rendered | | 7 s | 7 s | believed, unit 1 |
| Files uploaded, index, live copies | | 12 s | 12 s | believed, unit 1 |
| Purge of the fixed addresses | | 5 s | 5 s | believed |
| The API Worker's cache | 30 s | | | code |
| The page's own index and copy | | | 60 s | the design: 30 s and 30 s |
| **Total** | **169 s** | **160 s** | **220 s** | |
| **Margin to 5 minutes** | **131 s** | **140 s** | **80 s** | |

- **A score's own changes** arrive 14 to 21 s sooner than its season-wide figures.
- **Week 1**, files first, every row (16,169 a publish) and every file rewritten: the
  cycle is 80 s; API 251 s, page loaded 206 s, within a visit 266 s; margins 49, 94 and
  34 s.
- **A posted team list or schedule** takes the same chain on a watch day for events within
  7 days, and 270 s more for events 8 to 60 days out (asked every 5 minutes). On other days
  the watcher's start and rebuild come first: about 263 s to the API and 290 to 320 s to a
  page within a visit, believed ([Choice 2](#choice-2-days-without-play)).
- **A corrected score** at an event not yet settled arrives within about 9 minutes; at a
  settled event, at the next nightly pass ([Choice 4](#choice-4-how-often-events-further-away-are-asked)).
- **A deploy** adds at most the old watcher's last writes, under one cycle. **A host
  restart** adds up to about 160 s, believed ([Choice 3](#choice-3-a-second-watcher-on-standby)).
- **What the rehearsal measures**: from each appearance at the stand-in, to the API and,
  through Cloudflare's edge at the rehearsal's own data address, to the prepared files;
  the page's own 60 s is added as written in the pages' code.

## Cost through the year

On 2026's calendar (counted from the recording of every 2026 match): 12,333 publishes in
the competition season, 4,066 watch-day hours. List prices; each derivation is in the
[details](2026-12-23-match-day-watcher-design-details.md#cost-through-the-year).

| Part | A year |
|---|---|
| Workers Paid plan (already paid) | $60 |
| The watcher's container on watch days | $104 to $178 |
| The watcher's starts on other days | $2 to $8 |
| The nightly pass, every night | $9 |
| The starter, its asking and purges | $0, inside the plan |
| Prepared file writes | $110 |
| Row writes | $105 to $188 |
| R2 reads after purges | $0 to $18 |
| Durable Object time and superseded files | $0 to $123 |
| **The year** | **$390 to $694: $33 to $58 a month, $45 at the middle** |

- **Two things drive the cost**: season-wide figures, which multiply a score's writes by
  about 70; and week 1, whose every publish rewrites every row. Each row sent is metered
  as 4.2 rows written, because of the row store's indexes (measured in the replay).
- **The row range is week 1's**: 16,169 rows a publish when the season holds only the
  schedules TBA has posted, which is what the watcher holds (believed); 39,916, the
  replay's figure with every later match held, bounds it.
- [The later improvement](#the-later-improvement) takes the year to about $260 to $570.

## Risks and what is done about each

| Risk | What is done |
|---|---|
| The container's speed and memory are not measured; every "unit 1" link rests on a factor of 5 over the local machine | The plan's first unit measures a whole cycle in a container of 1 and 2 vCPU; the cycle must stay under 66 s for the within-a-visit margin to stay 30 s or more |
| The cycle takes longer than believed in week 1 | Files go first in week 1; the replay measured 65 to 92 s for 40,000-row publishes on Google's machines, which is the bound |
| A host restart during play | Deploys hand over in order; the rehearsal measures a deliberate restart; [Choice 3](#choice-3-a-second-watcher-on-standby) |
| Writes every cycle slow the API | The rehearsal's rule on API latency while writing; the replay measured a 99th percentile of 739 ms during its publishes, a fourteenth as many as the watcher's |
| A saved point that gives a different result | Contained tests compare with the whole-season computation at every cycle, across a night and with corrections; the nightly pass every night |
| Two watchers writing at once | Only the holder of the write right writes; the row store refuses a publish from an older holder; the index write is conditional on the version last written |
| A `matches` answer may change between scores (predicted times), adding publishes | Believed rare; each cycle's run line shows changes against scores on the first real match day |
| The recording holds no posted team list or schedule, and the rehearsal day is a watch day | The stand-in posts them in a scenario built from recorded data, once with the watcher running and once with it stopped |
| Seven to ten times the requests to TBA | TBA states no limit and serves repeats from its cache; a 429 is recorded, and asks failing for 145 s are a failure |

## How it is proven

- **Correct**: contained tests drive the watcher through a recorded slice of the Saturday,
  across a night with a new saved point and with corrections on, and compare every row and
  prepared file with the whole-season computation at every cycle; a test changes each
  field the rating reads of a match before the saved point and checks that the saved point
  sees it. The whole Saturday is compared at 12 points and the day's end.
- **Fast enough**: the rehearsal is its acceptance test. Over the four hours it plays at
  real speed it measures each change from its appearance at the stand-in: to the row
  store's commit and to the files' purge (the watcher's own part), to the API, and to the
  prepared files through the edge. It passes when every view is within 5 minutes, posted
  team lists and schedules included, with the watcher running and stopped; when the API
  meets constraint 1 while the watcher writes; and when the row store equals the
  whole-season tables at the day's end.
- **Where**: once as a plain process on the rehearsal's machines, then in a Cloudflare
  container; the goal is met only by the run in the container.
- The [plan's Verification](../plans/2026-12-23-match-day-watcher-plan.md#verification)
  names the test and command for every guarantee here.

## Running beside production until the cutover

The watcher runs only on the rehearsal's own Worker, row store, buckets, data address and
containers. Production keeps the tick and its behaviour does not change: the routing
switch `API_ADDRESSES_SERVED_BY` is not touched, no production setting changes, the pages
keep their 60 s, and nothing in production imports the watcher. The rehearsal's isolation
guards in `backend/src/settings.py` and `site_store.R2Mirror` hold for the watcher as for
the tick, and the starter purges only addresses of its own data address. Moving
production to the watcher, with the pages' 30 s, is the owner's decision once the
rehearsal has passed in a container.

## Credentials

Only what exists is used. The deploy token deploys the starter and the containers and
pushes the image (done once already without a Docker daemon), and the zone lists cache
purge among its permissions (read Wed 2026-12-23); it is held by the starter as a secret,
never by the container, which asks the starter to purge. The R2 key the rehearsal holds,
the rehearsal's row store token, the stand-in's key and the Sentry project complete the
list. The watcher keeps its state in R2, so the container holds no Google credential.

## Choices for the owner

### Choice 1: how often season-wide figures are written

**What it is.** Season-wide figures are about 70 times a score's own writes, and most of
the cost. **As built** the tick writes everything that changed every 5 minutes at best;
its first real rehearsal run measured a median of 5 min 45 s and a worst of 27 min 45 s to
the API.

| | (a) Every cycle | (b) Every 120 s |
|---|---|---|
| A score's own changes | as in the chain | as in the chain |
| Ranks, percentiles, normalised EPA, accuracy | as in the chain | up to 278 s in the API, 329 s in a page within a visit |
| Writes a year | $215 to $298 | $132 to $243 |
| The year | $33 to $58 a month | $26 to $53 a month |

**Recommendation: (a)**: it meets constraint 3 and stays under $50 at the middle of its
range. **Not known**: the container's speed. **The build proceeds on (a).**

### Choice 2: days without play

**What it is.** On the 169 days of 2026 with no event in its window the watcher is not
running; the starter asks and starts it. **As built** the tick asks hourly on such days,
and asks no team list except for events its filters dropped.

| | (a) Watcher running every day | (b) Starter asks and starts the watcher |
|---|---|---|
| A posted team list or schedule, events within 7 days | as in the chain | about 263 s to the API, 290 to 320 s to a page within a visit |
| Added a year | $101 to $185 | $2 to $8 |

**Recommendation: (b)**: it meets constraint 6 by far and misses 5 minutes only for a page
within a visit, by the watcher's rebuild time. **Not known**: the rebuild time, which unit
1 measures. **The build proceeds on (b).**

### Choice 3: a second watcher on standby

**What it is.** A host restart stops the watcher for about 160 s, believed, which takes
the changes of that gap past 5 minutes. A standby holding the same memory, without the
write right, would take over in seconds. **As built** a restart stalls the API 16 to 20 s
and the tick runs again from its last snapshot.

| | (a) No standby | (b) A standby on watch days |
|---|---|---|
| Changes in a restart's gap | up to about 160 s later than the chain | seconds later |
| Added a year | $0 | $104 to $178 |

**Recommendation: (a)** until the rehearsal and the first weeks of 2027 show how often
hosts restart; none was seen in 85 minutes of measurement and Cloudflare states no rate.
**The build proceeds on (a).**

### Choice 4: how often events further away are asked

**What it is.** Events far ahead and events that have ended change rarely: a team list
weeks out, a corrected score after an event. **As built** the tick asks only events within
their dates and the season's event list; a correction at a settled event waits for some
later run.

| | (a) Tiers as in the table above | (b) Every event not settled, every 30 s |
|---|---|---|
| Team list or schedule 8 to 60 days out | about 9 minutes | as in the chain |
| Further out | about 34 minutes | as in the chain |
| Correction, event not settled / settled | about 9 minutes / next night | as in the chain / next night |
| Requests to TBA | about 4 a second at peak | about 25 a second in January and February |

**Recommendation: (a)**: constraint 6 is met many times a day, and (b) asks TBA, a
volunteer service, six times as much for changes that come days ahead. **The build
proceeds on (a).**

## The later improvement

Two changes remove most of the cost of season-wide figures without changing what any page
or client sees, each its own feature after this one is proven:

- **Season-wide figures in prepared files of their own**, read by the pages in place of the
  copies embedded in every team and event file. Under the rule that prepared files change
  only by adding: add the files for every season, ship pages that read them, wait 7 days,
  stop writing the embedded copies. Prepared file writes fall from $110 to about $8 a year
  and each cycle shortens by the season-wide rendering.
- **Ranks and normalised EPA computed by the API Worker when it reads a row**, the answers
  kept byte for byte. Row writes fall to about $80 to $170, nearly all week 1.

## Differences from the code as built

1. The tick is replaced by the watcher and the starter, in the rehearsal now and in
   production at the owner's cutover.
2. `epa.calc.process_year` gains a seam to resume from a saved point; the rating model's
   default factories become named functions so that its state can be saved.
3. The watcher keeps its state in the private R2 bucket: the saved point, the row store's
   records, the record of what was published, the season's tables. The tick keeps Google's
   storage.
4. Team lists are asked for every event, and something asks TBA every day of a live
   season, by the tiers above.
5. The row store's publish opening carries the write right's number for the watcher's row
   store, which refuses an older holder.
6. The pages keep the index and a fresh copy 30 s instead of 60 s, shipped with the
   cutover.
7. The rehearsal gains the watcher, as a plain process and in a container, its own data
   address through Cloudflare's edge, a posting scenario run with the watcher running and
   stopped, and rules measured from each change's appearance.
8. The [server design](2026-12-16-server-on-cloudflare-design.md)'s watcher (a scheduled
   Worker) and its purge-only token are replaced by this design's watcher and starter,
   which purges with the deploy token it already holds.
9. New failure kinds `watcher-behind`, `watcher-differs`, `watcher-blind` and
   `watcher-lease-lost`; new sources `watcher`, `watcher-nightly` and `starter`.
10. The server design counted row writes as rows sent; the row store meters 4.2 written
    rows for each, so its row figures were a quarter of the cost.

# The match-day watcher

Written Wed 2026-12-23 (Pacific). This is the design of how the mirror keeps its data
current while events play: what runs, how late a score can reach the API and the pages,
what it costs over a year, and how it is proven. Every figure here is derived, with its
source and method, in [the details](2026-12-23-match-day-watcher-design-details.md), which
is sectioned like this document. The build follows
[the plan](../plans/2026-12-23-match-day-watcher-plan.md).

Nothing is needed from the owner to build and prove this design. Three trade-offs are the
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
6. **Team lists and match schedules promptly**, more often than once a day, from the
   moment they are posted, before an event's matches start.

## Terms

- **The watcher** is one Python process that runs continuously while events play, asks
  TBA about the events that matter, holds each live season in memory, and writes what
  changed.
- **A poll** is one round of the watcher's asking, every 30 seconds. **A publish** is the
  writing that follows a poll that saw a change.
- **The row store** is the SQLite database in a Cloudflare Durable Object from which the
  API Worker answers the public API, as built.
- **Prepared files** are the data files in R2, Cloudflare's object store, that pages read,
  as built.
- **EPA** is the rating the mirror computes for every team, match by match.
- **Season-wide figures** are the values computed across a whole season and copied into
  many rows and prepared files: every team's ranks and percentiles, normalised EPA, and
  the season's prediction accuracy.
- **The replay** is an earlier measurement that sent a recorded day's publishes, minute by
  minute, to a test row store on Cloudflare and timed them.
- **The saved point** is the rating state of a season after every match before the day's
  first unfinished match, from which the watcher computes the rest of the season.
- **The starter** is a small Cloudflare Worker with a Durable Object that starts and stops
  the watcher's container and grants **the write right**, the permission to write, which
  one watcher holds at a time.
- **The nightly pass** is a whole-season computation from fresh TBA answers, run each
  night, that checks and repairs what the watcher wrote.
- **A watch day** is a day on which an event of a live season is within its dates, by the
  rule the mirror already uses for that. An event is **playing** on its watch days and
  **upcoming** in the 7 days before its first.
- **The tick** is the five-minute pipeline that runs production as built.
- **The rehearsal** is the existing replay of the match day Sat 2026-03-21 against a
  stand-in for TBA, on its own Worker, row store and buckets; it is the acceptance test.

## The design

```mermaid
flowchart TB
  T["TBA"] -->|"every 30 s"| W["Watcher<br/>live season in memory"]
  S["Starter"] -->|"start, stop, write right"| W
  S -.->|"other days: asks<br/>upcoming events"| T
  W -->|"changed rows"| R[("Row store")]
  W -->|"changed prepared files"| B[("R2 site bucket")]
  W -->|"saved point, records"| P[("R2 private bucket")]
  R --> A["API Worker"]
  B --> E["Cloudflare edge"]
  A --> C["API clients"]
  E --> V["Browsers"]
```

**What the watcher asks.** Every 30 seconds it asks TBA about each playing and upcoming
event: the matches, with the ETag so that an unchanged answer costs nothing, and the team
list without one, because TBA's ETag for team lists has been seen unchanged while the list
filled. It asks for rankings and alliances when an event's matches changed, and for
alliances on every poll between the last qualification match and the first playoff match,
when alliances are chosen. It asks for the season's event list at every poll, with its
ETag, and for the team list of every other event of the season once an hour. On the busiest recorded day
that is about 3 requests a second, mostly answered by TBA's own cache.

**What it computes.** A change is computed with the rating code the pipeline already
uses, from the saved point: 1.5 s on the recorded Saturday's season against 3.0 s for the
whole season, with results identical in every case measured. Some changes reach before the
saved point and make the watcher compute the whole season and take a new saved point: any
week-1 score (week 1 sets the season's score average, from which every starting rating is
made), a corrected score or a moved match before the point, and a change to a team list or
a new team in the season.

**What it writes.** After each poll that saw a change, the watcher writes every row and
every prepared file whose content changed, rows and files side by side, neither waiting
for the other. Rows are built and compared as built: only those whose inputs changed are
built, and only those whose answer changed are sent. Files are rendered and compared with
what was last published, and only those that differ are written, then the index pages
read. The API Worker, the row store, its limits and the pages are unchanged.

**Where it runs.** The watcher runs in a Cloudflare container of 1 vCPU and 2 to 4 GiB,
the size set by the first unit of the plan, which measures it. The starter starts it at
the beginning of each watch day and stops it at the end. On other days of a live season
the starter itself asks TBA, every 30 seconds, for the team lists and matches of upcoming
events, and starts the watcher when an answer changed; the watcher stops once it has published
and a poll finds nothing new. The watcher also runs as a plain process, so that its first real run can
be on the rehearsal's existing machines before its container is deployed; its goal is not
met until it has run in a Cloudflare container.

**The nightly pass.** Each night at 03:00 PT after a watch day, the starter starts the
watcher for the nightly pass (inside the running watcher when events still play). It asks
TBA afresh for every event of each live season, computes each season whole, compares
every row and prepared file with what was published, and writes the season's tables to
the private bucket. A difference is recorded as the failure `watcher-differs`, which
reaches Sentry and the failure check, and the whole-season result is written in its place.
It also catches a correction at an event that has ended, which nothing else asks about.

**Starting and restarting.** On start the watcher reads its saved point and its records of
what was published from the private bucket, asks TBA afresh, computes each live season
whole, and only then writes, and only what differs. Meanwhile visitors see what was last
published. A deploy starts the new watcher beside the old one; the new one takes the
write right when it is ready, and the old one stops, so a deploy leaves no gap. A host restart,
which Cloudflare does at irregular times, leaves a gap of the container's start (3 to 12 s,
measured) and the rebuild (not yet measured; believed under about 2 minutes).

**When a write fails.** A row send or file write that fails is tried again as built, then
recorded with its subject (`row-store-failed`, `write-failed`); what it did not write
still differs from the published record and is written by the next publish. A change still
unwritten longer than the chain below allows is the failure `watcher-behind`: 89 s after
the poll that saw it for prepared files, 179 s for rows. No fallback is added: a failure
stays visible in the pipeline's run lines, in the failure check (the endpoint that answers
503 while anything is failing) and in Sentry, the error service.

## How late a score can be

The worst case for a score at weeks 2 to 8, from the moment TBA's server has it to the
moment a client or a page can see it. The details give the
[derivation of each link](2026-12-23-match-day-watcher-design-details.md#how-late-a-score-can-be).

| Link | API | Page loaded | Page reached within an open visit | Source |
|---|---|---|---|---|
| TBA's own cache | 61 s | 61 s | 61 s | seen: `max-age=61` on TBA's answers |
| Poll interval | 30 s | 30 s | 30 s | the design |
| Asking TBA | 5 s | 5 s | 5 s | believed: TBA's answer times measured in December |
| Computing | 15 s | 15 s | 15 s | measured 3.0 s locally for the whole season; 5 times slower believed |
| Rows built and sent | 23 s | | | measured: longest publish of the replay of 2026-03-21, 22.5 s |
| Files rendered | | 23 s | 23 s | measured 4.5 s locally; 5 times slower believed |
| Files written, with the index pages read | | 20 s | 20 s | believed |
| Cloudflare and page copies | 30 s | 60 s | 120 s | code and seen: the API Worker's 30 s, the files' `max-age=60`, the page's 60 s index |
| **Total** | **164 s** | **214 s** | **274 s** | |
| **Margin to 5 minutes** | **136 s** | **86 s** | **26 s** | |

- **Week 1**: a publish rewrites every row of the season; the replay measured 65 to 92 s for
  publishes of 40,000 rows, so the API's worst case is 233 s.
- **A posted team list or schedule** at a playing or upcoming event takes the same chain on
  a watch day. On another day the watcher's start and rebuild replace its computing: about
  276 s to the API and 326 to 386 s to the pages, believed ([Choice 2](#choice-2-team-lists-and-schedules-on-days-without-play)).
- **After a host restart** the scores of the gap add up to about 2 minutes, believed, which
  can take a page past 5 minutes ([Choice 3](#choice-3-a-second-watcher-on-standby)).
- **What the rehearsal measures**: every link at once, from the appearance at the stand-in
  to the API and to the prepared file; the files' edge copies are added from their seen
  `max-age`, since the rehearsal's bucket has no page address. The believed links are
  measured first, in the container, by the plan's first unit.

## Cost through the year

On 2026's calendar, counted from the recording of every 2026 match: 13,899 publishes in
the competition season, 135 watch days. List prices; the
[details](2026-12-23-match-day-watcher-design-details.md#cost-through-the-year) give each
derivation.

| Part | A year |
|---|---|
| Workers Paid plan (already paid) | $60 |
| The watcher's container on watch days | $87 to $145 |
| The nightly pass | $4 |
| The starter | $0, inside the plan |
| Prepared file writes | $125 |
| Row writes | $150 to $340 |
| Durable Object time and superseded files | $0 to $123 |
| **The year** | **$426 to $797: $35 to $66 a month** |

- **Two figures drive the cost**: season-wide figures, which make one score rewrite about
  2,200 prepared files and 2,500 rows where its own data changes about 30 files and 75
  rows; and week 1, whose every publish rewrites every row. Each row sent is metered as
  4.2 rows written, because of the row store's indexes (measured in the replay).
- **The row range** is week 1's: 16,169 rows a publish if the season holds only posted
  schedules (believed, as production does), 39,916 if every later match is held.
- At the recorded Saturday's volume on 40 event days, about 3.5 times 2026's real
  competition season, the writes alone would be $633 a year.
- [The later improvement](#the-later-improvement) brings the year to $241 to $611, $20 to
  $51 a month.

## Risks and what is done about each

| Risk | What is done |
|---|---|
| The watcher's memory and speed in a container are not measured | The plan's first unit measures them in a Cloudflare container before anything is built on them; the instance size and the believed links follow from it |
| The margin for a page reached within an open visit is 26 s | Measured by that unit; rendering only the files whose inputs changed (2.4 s locally against 4.5 s) is the step that widens it |
| A host restart during play | Deploys hand over without a gap; the rehearsal measures a deliberate restart; [Choice 3](#choice-3-a-second-watcher-on-standby) |
| Writes every 30 s slow the API | The rehearsal's rule on API latency during writes; the replay measured a 99th percentile of 739 ms during publishes at this volume |
| A saved point that gives a different result | Contained tests compare with the whole-season computation at every poll; the nightly pass checks every night |
| Two watchers writing at once | Only the holder of the write right writes; the index write is conditional on the version the watcher last wrote |
| The recording holds no posted team list or schedule | The stand-in posts them in a scenario built from recorded data; the posting times are believed |
| Week 1 is not in the recording | A contained week-1 scenario for correctness; the replay's week-1 figures for time and cost |
| Seven times the requests to TBA | TBA states no limit and serves repeats from its cache; a 429 is recorded as the note `tba-limited` |

## How it is proven

- **Correct**: contained tests drive the watcher through a recorded slice of the Saturday,
  score by score, and compare every row and prepared file with the whole-season
  computation at every poll; the whole Saturday is compared at 12 points and at the day's
  end. Each condition that forces a whole-season computation has its own test.
- **Fast enough**: the rehearsal is its acceptance test. It passes when, over the four
  hours it plays at real speed, the worst case from a score's appearance at the stand-in is under 5
  minutes to the API and to the prepared files with Cloudflare's copy added, a posted team list or
  schedule meets the same bound on a watch day, the API meets constraint 1 while the
  watcher writes, and the row store equals the whole-season tables at the day's end.
- **Where**: once as a plain process on the rehearsal's machines, then in a Cloudflare
  container. The goal is met only by the run in the container.
- The [plan's Verification](../plans/2026-12-23-match-day-watcher-plan.md#verification)
  names the test and command for every guarantee here.

## Running beside production until the cutover

The watcher runs only on the rehearsal's own Worker, row store, buckets and container.
Production keeps the tick, and its behaviour does not change: the routing switch
`API_ADDRESSES_SERVED_BY` is not touched, no production setting changes, and nothing in
production imports the watcher. The rehearsal's isolation guards in
`backend/src/settings.py` and `site_store.R2Mirror` hold for the watcher as for the tick:
the watcher opens R2 only through `R2Mirror`. Moving production from the tick to the
watcher is the owner's decision, taken when the rehearsal has passed in a container.

## Credentials

Only what exists is used: the deploy token and account id, which already created a
container, a Durable Object and a Worker and pushed an image to Cloudflare's registry
without a Docker daemon; the R2 key the rehearsal holds; and the rehearsal's own secrets
(the row store's token, the stand-in's key, the Sentry project). The watcher keeps its
state in R2, so the container holds no Google credential. The cache purge, which the token
cannot do, is not used: pages keep the 60-second edge copy as built, inside the chain
above.

## Choices for the owner

### Choice 1: how often season-wide figures are written

**What it is.** One score changes about 30 prepared files and 75 rows through its own
data, and about 2,170 files and 2,440 rows more only through season-wide figures. Writing
those at every poll is what constraint 3 asks; it is also most of the cost.

**What the code does as built.** The tick writes everything that changed every 5 minutes
at best; the first real rehearsal run measured a median of 5 min 45 s and a worst of
27 min 45 s to the API.

| | (a) At every poll | (b) Every 120 s, own data at every poll |
|---|---|---|
| A score's own event, teams and lists | as in the chain above | as in the chain above |
| Ranks, percentiles, normalised EPA, accuracy; every rating in week 1 | as in the chain above | up to 284 s late in the API at weeks 2 to 8, 353 s in week 1; 334 to 394 s in the pages |
| Writes a year | $275 to $465 | $132 to $243 |
| The year | $35 to $66 a month | $24 to $48 a month |

**Recommendation: (a)**, because it meets constraint 3 everywhere and stays near $50 at
the middle of its range; [the later improvement](#the-later-improvement) then lowers it.
**Not known**: the container's speed, which moves both columns' lateness equally. **The
build proceeds on (a).**

### Choice 2: team lists and schedules on days without play

**What it is.** On a watch day a posted team list or schedule takes the chain above. On
the other days of a live season (145 in 2026) the watcher is not running.

**What the code does as built.** The tick asks no team list except for events its filters
dropped; a team added to an event appears only with its schedule or a full run.

| | (a) Watcher runs on every day with an upcoming event | (b) The starter asks every 30 s and starts the watcher | (c) The starter starts the watcher once an hour |
|---|---|---|---|
| Worst case to the API | 164 s | about 276 s | about 65 min |
| Worst case to the pages | 274 s | 326 to 386 s | about 66 min |
| Added a year | $75 to $137 | $2 to $4 | $4 to $7 |

**Recommendation: (b)**: it meets constraint 6 by a wide margin and the API part of
constraint 3, for a few dollars; (a) buys the last minute for pages at the price of the
largest part after the writes. **Not known**: the watcher's start and rebuild time, which
is (b)'s whole difference; the plan's first unit measures it. **The build proceeds on (b).**

### Choice 3: a second watcher on standby

**What it is.** A host restart during play stops the watcher for its start and rebuild,
about 2 minutes believed, which can take a page past 5 minutes for the scores of that gap.
A second watcher holding the same memory, without the write right, would take over in
seconds.

**What the code does as built.** A restart of the server stalls the API 16 to 20 s and its
pipeline runs again from its last snapshot.

| | (a) No standby | (b) A standby on watch days |
|---|---|---|
| Scores in a restart's gap | up to about 2 minutes later than the chain | seconds later |
| Added a year | $0 | $87 to $145 |

**Recommendation: (a)** until the rehearsal and the first weeks of 2027 show how often
hosts restart: none was seen in 85 minutes of measurement, and Cloudflare states no rate.
**Not known**: the restart rate. **The build proceeds on (a).**

## The later improvement

Two changes remove most of the cost of season-wide figures without changing what any page
or client sees:

- **Season-wide figures in prepared files of their own**, read by the pages in place of
  the copies embedded in every team and event file. Under the rule that prepared files
  change only by adding, that is: add the new files for every season, ship pages that read
  them, wait 7 days, then stop writing the embedded copies. Prepared file writes fall from
  $125 to $8 a year.
- **Ranks and normalised EPA computed by the API Worker when it reads a row**, with the
  answers kept byte for byte. Row writes fall to $82 to $271, nearly all of it week 1.

Each is its own feature, designed after this one is proven.

## Differences from the code as built

1. The tick is replaced by the watcher, in the rehearsal now and in production at the
   owner's cutover.
2. `epa.calc.process_year` gains a seam to resume from a saved point; the rating model's
   default factories become named functions so that its state can be saved.
3. The watcher keeps its own state in the private R2 bucket: the saved point, the
   last-sent records of the row store, the record of what was published, and the season's
   tables. The tick keeps Google's storage.
4. Team lists are asked for every playing and upcoming event at every poll.
5. The rehearsal gains the watcher as a pipeline, run as a plain process and in a
   container; its score rule becomes 300 s for the watcher, and it gains rules for prepared
   files, posted team lists and schedules, and a restart. The stand-in gains a scenario that
   posts team lists and schedules.
6. The [server design](2026-12-16-server-on-cloudflare-design.md)'s watcher, a scheduled
   Worker that started the pipeline, and its cache purge are replaced by this design's
   watcher and starter, without a purge.
7. New failure kinds `watcher-behind`, `watcher-differs` and `watcher-lease-lost`, and new
   sources `watcher` and `watcher-nightly`.
8. The server design counted row writes as rows sent; the row store meters 4.2 written rows for
   each, so its row figures were a quarter of the cost.

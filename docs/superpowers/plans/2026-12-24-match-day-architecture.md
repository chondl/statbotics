# Match days: the architecture as it stands, its likely cost and speed, and the choices

State as of Thu 2026-12-24 09:30 PT. This page follows
[requirements, what is built, and the evidence](2026-12-23-match-day-watcher-status.md) and
[three alternatives looked at](2026-12-23-match-day-alternatives.md), both of Wed
2026-12-23. Where a figure here differs from theirs, this page is newer and says why.
Derivations, the step-by-step arithmetic and the fuller tables are in
[the details](2026-12-24-match-day-architecture-details.md), sectioned like this page.

Every figure carries one of five marks: **measured on the real service** (at Cloudflare or
in production), **measured in a container** (a Cloudflare container), **measured locally**
(the project's own code on recorded data, on an aarch64 Linux machine), **scaled from
local** (measured locally, then multiplied by a ratio of host speeds), or **estimated**
(worked out from prices or from other figures, the working shown in the details).

## 1. The answer

- **Built and live.** Production still runs **the five-minute tick**, the pipeline that
  recomputes and publishes every five minutes. Release `a50831e6` (Thu 2026-12-24 01:12 to
  01:23 PT) is **ship 1** of three releases that move **season-wide figures** (ranks,
  percentiles and other values that a score anywhere can change) out of the
  **prepared files** (the data files pages read) for events and teams into files of their
  own: production now writes those files beside the copies still inside event and team
  files (**the old fields**), and a one-off fill wrote them for 23 past seasons. Ship 2
  moves the pages; ship 3 drops the old fields. **The match-day watcher**, the process
  meant to replace the tick, is built and merged but runs only in **the rehearsal**, the
  re-run of a recorded match day on its own resources. Moving production from the tick to
  the watcher is **the cutover**, the owner's decision. The new pages (ship 2) are built
  and measured, not shipped.
- **Cost.** The year is likely **$248 to $477, $308 at the middle: $21 to $40 a month**
  (estimated), under $50 at every point. Most of the range is the container's memory,
  4 GiB or 6 GiB. The design of Wed 2026-12-23 said $359 to $659.
- **5 minutes, weeks 2 to 8 and week 1.** A **cycle** is one round of the watcher: ask The
  Blue Alliance (TBA, the source of every schedule, team list and score), compute, write.
  **Week 1** is the first week of a season, when every score moves every team's rating;
  weeks 2 to 8 are the rest. With a cycle of median size the requirement holds on every
  path, to the API and to
  pages, however local figures are scaled: at most 279 s (scaled from local). With the
  slowest cycles and the slowest scaling it is missed: up to 366 s to the API and 400 s to
  a page reached inside an open visit. Of the API's figure, 121 s is fixed waiting that no
  amount of speed removes.
- **Not known, and what settles it.** How a second of work on the local machine translates
  to a second in a Cloudflare container (between 1.25 and 3 times); the real rate at which
  rows reach **the row store**, the database at Cloudflare that **the API Worker** answers
  the public API from; how fast the API answers while the watcher writes every 30 s;
  and the upload process's memory, which decides 4 or 6 GiB. A short measurement in a real
  Cloudflare container, about $1 to $2 (estimated), would settle all four
  ([choice 7.2](#72-a-short-measurement-in-a-real-cloudflare-container)).

## 2. Requirements against evidence

| Requirement | Evidence | Mark | Standing |
|---|---|---|---|
| **API latency**: 99th percentile within 2 s for ordinary requests and 5 s for 1,000-row pages; a heavy client queued without slowing others; abuse refused with 429 eventually; exact compatibility with upstream Statbotics | The API Worker's 99th percentile was 0.47 s over 24 hours of real clients ending Wed 2026-12-23 morning, 0.62 s in the hour of a replay that wrote 18,821 rows, 739 ms in a replay of the recorded Saturday and 838 ms in a replay of week 1. It queues a client past 4 requests in flight and answers 429 past 600 a minute; its answers are compared with the server's | measured on the real service | Met as built. Not shown while the watcher writes every 30 s |
| **Pages read static files only**, and get no slower in the browser | The new pages still read only prepared files. In the page comparison no cell is slower in 18 or more of 21 runs, all pass; the largest median cost is +22 ms on a phone after ship 3 ([5b](#b-page-speed)) | measured locally | Met by construction; the residual is [choice 7.1](#71-ship-the-new-pages-now) |
| **At most 5 minutes behind The Blue Alliance**, API and pages | 127 to 279 s with a median-size cycle; up to 400 s with the slowest cycles at the slowest scaling ([5a](#a-lateness-link-by-link)) | scaled from local | Holds unless hosts are as slow as the upper scaling assumes |
| **About $50 a month averaged over a year**, ideally less | $21 to $40 a month ([4](#4-likely-cost)) | estimated | Met at every point of the range |
| **On Cloudflare** | The watcher and its two helpers ([section 3](#3-the-architecture-as-it-stands)), the row store and the pages run on Cloudflare. Still at Google after the cutover: the daily recheck of past seasons, team details and icons. Production still runs the tick at Google | measured in a container (about 5 minutes, before the file restructuring) | Met for match days once cut over |
| **Team lists and schedules of upcoming events promptly**, far more often than daily | Within 5 minutes for events in the next 7 days, about 9 minutes for 8 to 60 days out, about 34 minutes beyond; on a day without play about 232 s to the API | estimated (the watcher design); tested only with made-up postings in the project's tests | Met on paper; never run on the real service |

## 3. The architecture as it stands

```mermaid
flowchart TB
  T["The Blue Alliance"] -->|"asked every 30 s"| W["Match-day watcher"]
  S["Starter"] -->|"runs the container,<br/>grants the write right"| W
  W -->|"rows, in priority order"| R[("Row store")]
  W -->|"prepared files whose<br/>inputs changed"| B[("Prepared files in R2")]
  W -->|"addresses to purge"| S
  S -->|"purge"| E["Cloudflare edge"]
  R --> A["API Worker"]
  A --> C["API clients"]
  B --> E
  E --> V["Pages in browsers"]
```

The match-day watcher is one Python process in a Cloudflare container. Every 30 s it asks
TBA, holds each live season (the current season, and the previous one until Dec 28) in
memory and computes it whole with the tick's rating code, so its results equal the tick's
by construction.

It hands over rows to the row store before it renders any file, in priority order: a
score's own rows, then the rows of teams that have played, then the rest. Then it renders
only the prepared files whose inputs changed and uploads them to Cloudflare's file
storage, R2. **The starter** is a small Cloudflare Worker that starts and stops the
watcher's container, lets one watcher write at a time, and **purges** the edge, telling
Cloudflare's copies near visitors to drop what changed.
**The nightly pass** recomputes each live season every night in a separate container and
compares the result with what was published.

Pages read prepared files only. Season-wide figures (each team's ranks and percentiles,
normalised EPA, and the season's own summary) now live in **the season figures file**, one
small file per season, and in **the team figures parts**, eleven files per live season by
team-number range. Before this restructuring the same figures were copied into every event
and team file, so one score rewrote about 2,200 files; now it writes 45 (61 writes with the
index and copies; measured locally). The old fields are those copies, still written
by production; ship 3, at least 7 days after ship 2, drops them from live seasons' files.

| Part | State |
|---|---|
| The five-minute tick | Runs production, unchanged |
| Season figures file and team figures parts | **Live.** Production writes them beside the old fields since release `a50831e6` (ship 1). The fill wrote 23 past seasons (2002 to 2025, without 2021) and reproduced 154,357 of 154,357 stored values first |
| API Worker and row store | Live at a test address, filled by production. Production's API addresses are still answered by the server at Google until the cutover |
| The watcher, the starter, the nightly pass | **Built and waiting.** Merged, switched off in production; the watcher runs only in the rehearsal, where it already writes as after ship 3 |
| The watcher's week-1 changes, render by inputs, no collector pauses | Built and merged ([6](#6-week-1)) |
| The new pages (ship 2) | **Built and waiting.** Measured, not shipped ([7.1](#71-ship-the-new-pages-now)) |
| Ship 3 | Not shipped; no earlier than 7 days after ship 2 |
| Pages keeping their copies 30 s instead of 60 s | **Not built.** Ships with the cutover; the page figures below assume it |
| The watcher and starter deployed for production; the cutover | **Not done** |
| A faster row send; ranks computed by the API Worker | **Not built.** Optional later features |

## 4. Likely cost

A year on 2026's calendar: 12,296 publishes (cycles that write) and 4,066 hours on days
with events (estimated, from the watcher design's calendar). Prices are Cloudflare's
published ones, read Wed 2026-12-23.

| Part | Low | Middle | High | What drives it |
|---|---|---|---|---|
| Workers Paid plan | $60 | $60 | $60 | $5 a month, already paid |
| The watcher's container | $178 | $182 | $276 | Memory: 4 GiB low and middle, 6 GiB high; processor time by host speed |
| Starts on days without play | $2 | $5 | $8 | estimated |
| The nightly pass | $8 | $9 | $10 | measured in a container |
| File writes | $0 | $0 | $1 | About 1.34 million a year; the busiest month, March, about 0.93 million, inside R2's free million |
| Row writes | $0 | $0 | $4 | 1.0 row billed per row changed (measured on the real service) inside the plan's 50 million a month |
| Reads after purges | $0 | $3 | $19 | 24 to 60 purged addresses a publish |
| The row store's running time | $0 | $48 | $96 | estimated; the least known part |
| Superseded files kept until removal | $0 | $1 | $3 | estimated |
| **The year** | **$248** | **$308** | **$477** | |
| **A month** | **$21** | **$26** | **$40** | |

- **Compared with the design's $359 to $659**: almost all of the difference is row writes,
  which the design costed at 4.2 rows billed per row changed ($111 to $188); the real
  service bills 1.0. The earlier status page's $54 a month and the alternatives page's $21
  to $44 are both superseded by this table, which uses the built file layout and the
  container memory of a whole-day run.
- **What moves the range most**: the container size. 4 GiB is $146 of memory a year, 6 GiB
  $220. If only an 8 GiB container can carry 2 processors, the year rises by $73 to $146
  ([7.6](#76-the-container-size)).
- **Slightly high**: the processor part predates the render fix, which took most of a
  cycle's render time away; it would fall from $18 to $42 to about $9 to $22 (estimated).

## 5. Likely performance

### a. Lateness link by link

Lateness is counted from the moment TBA's own API would give a change to the moment a
client or a visitor can see it, as a worst case. Some waits are fixed whatever the speed:

| Fixed wait | API | Page loaded | Page reached inside an open visit |
|---|---|---|---|
| TBA's own cache before it serves a new score (seen) | 61 s | 61 s | 61 s |
| Up to one cycle until the watcher asks again | 30 s | 30 s | 30 s |
| The API Worker's cache (code) | 30 s | | |
| The purge reaching the edge (estimated) | | 7 s | 7 s |
| The page's own copies, 30 s and 30 s after the cutover | | | 60 s |
| **Fixed waiting** | **121 s** | **98 s** | **158 s** |

The rest is work: asking, computing, finding which rows changed, building them, sending
them, rendering files and uploading them. That work was measured locally in a whole-day
run of the recorded Saturday (Sat 2026-03-21) and a week-1 run (around a score on Sat
2026-03-07). Two things limit those figures:

- **Local seconds scale to a container by between 1.25 and 3 times** on the slower of the
  two kinds of Cloudflare host seen (they differ about twofold). 1.25 comes from matching
  the compute step to its container measurement; 3 treats every local second, inflated by
  a busy machine, as real work.
- **The whole-day run predates the render fix and the collector fix.** Its render figures
  are replaced below by the render measured after the fix; its compute figures still carry
  the collector's pauses, so they may be high.

**Weeks 2 to 8, slow host** (scaled from local; "slowest" is the 90th percentile cycle):

| Path | ×1.25, median cycle | ×3, median cycle | ×1.25, slowest cycle | ×3, slowest cycle |
|---|---|---|---|---|
| API: the score's own rows | 146 s | 210 s | 199 s | 338 s |
| API: every changed row | 154 s | 218 s | 222 s | **366 s** |
| Page loaded | 127 s | 198 s | 186 s | **340 s** |
| Page reached inside an open visit | 187 s | 258 s | 246 s | **400 s** |

**Week 1, slow host** (scaled from local; "slowest" is the slowest of three scored cycles):

| Path | ×1.25, median cycle | ×3, median cycle | ×1.25, slowest cycle | ×3, slowest cycle |
|---|---|---|---|---|
| API: the score's own rows | 143 s | 213 s | 185 s | **312 s** |
| API: every changed row | 173 s | 255 s | 214 s | **354 s** |
| Page loaded | 133 s | 219 s | 178 s | **328 s** |
| Page reached inside an open visit | 193 s | 279 s | 238 s | **388 s** |

- **Read across**: under the lower scaling every path holds with at least 54 s to spare;
  under the upper scaling a median cycle holds and the slowest cycles miss.
- **Older figures**: the design said 164 s to the API in weeks 2 to 8 and 294 s in week 1;
  an estimate of Wed 2026-12-23 evening said 151 s for week 1. Both are superseded: they
  assumed the rating steps alone (about a quarter of the watcher's real compute step) and
  counted no separate step for finding changed rows. Before the render fix the same
  whole-day run gave up to 637 s for a page inside a visit.

### b. Page speed

The page comparison loads the new pages and production's in a real browser over fake
copies of the site, cell by cell (a page, a way of loading it, and a broadband or
slow-phone profile), 7 or 21 runs each, scripts served compressed as the live site serves
them.

- **Cold loads on a phone are level**: medians +3 to +8 ms over files as served until
  ship 3 (measured locally).
- **The 11 cells nearest their bounds, 21 runs each** (Thu 2026-12-24, 08:44 to 08:57 PT):
  every cell passes the rule (new median within the old median plus the larger spread);
  none is slower in 18 or more of 21 runs. Taking each run's pair of loads, the median
  difference is −4 to +10 ms over files as served until ship 3 and 0 to +22 ms after it.
- **The one consistent residual after ship 3**: the move from a match page to its event
  page on a phone, +22 ms at the median, slower in 14 of 21 runs. It is attributed to the
  one extra small request (the season figures file, about 2 KB) sharing the event file's
  bandwidth.
- **How much is noise**: production's build timed against itself had 2 of 38 cells flagged as a
  consistent cost, about the rate at which the 7-run rule flags noise.

### c. API latency

As the earlier pages gave it, from the real service: a 99th percentile of 739 ms in a
replay of the recorded Saturday and 838 ms in a week-1 replay; 0.47 s over 24 hours of
real clients ending Wed 2026-12-23 morning; 0.62 s in the hour of the replay of Wed
2026-12-23 11:52 PT. The watcher writes about fourteen times as often as those replays;
whether reads stay that fast under it is not shown.

## 6. Week 1

**What drives it.** In the first week of a season every score moves the season's averages,
so every team's starting rating moves, and with it about 17,600 rows (17,624 measured
locally) and about 390 files a cycle. Most of the lateness is still fixed waiting, not
work: of week 1's 173 to 354 s to the API, 121 s is waiting.

**What has been done**, all built and merged:

| Change | Effect |
|---|---|
| Priority hand-over: a score's own rows first, then teams that have played, then teams with no match yet | The score itself reaches the API before the other 17,000 rows; the project's tests hold the order |
| Faster row encoding, byte for byte the same | 0.544 to 0.402 ms a row (measured locally) |
| Render by inputs: a file is built only when an input it is built from moved | Week-1 render 9.9 to 2.3 CPU s at the median; weeks 2 to 8, 33.9 to 3.6 (measured locally) |
| No collector pauses: the season held in memory is set aside from Python's memory collector | Longest pause 10.9 to 0.3 s in week 1, 5.9 to 0.8 s in weeks 2 to 8; memory level about 2.4 GB (measured locally) |

**Options if more margin is needed**:

| Option | Saves | Costs |
|---|---|---|
| The API Worker's cache from 30 s to 5 s | Up to 25 s to the API (measured locally, in a simulation) | More reads reach the row store; effect on cost and read speed not measured |
| A shorter cycle than 30 s | Nothing on a slow host, where a cycle already takes 30 s or more; up to about 15 s on a fast host (estimated) | About twice the requests to TBA |
| A larger container | About 2 to 5 s, by building rows in a second process (estimated) | About $73 a year more memory |
| Rows for far-off schedules on a slower clock | Only arises if TBA holds schedules a week or more ahead; schedules are posted 24 hours or less before matches, so it is believed not to arise | Not built. The owner accepted it on Wed 2026-12-23 if the case ever arises |
| Compiled code for the hot loops | At most about 9 s (estimated) | The owner decided against it on Wed 2026-12-23 |

**Recommended**: keep week 1 as built, measure it in a container
([7.2](#72-a-short-measurement-in-a-real-cloudflare-container)), and if margin is needed
take the API Worker's cache first: it is the largest saving and changes no data.

## 7. Choices for the owner

### 7.1 Ship the new pages now

**What it is.** Ship 2: the event, match, team and Compare pages read the season figures
file and the team figures parts. Seven days later ship 3 may drop the old fields.

**As things stand.** Production's pages read the old fields. The new pages are built and
compared:

- Until ship 3, files still carry the old fields and the new pages draw from them: −4 to
  +10 ms on a phone at the median, no cell slower in 18 or more of 21 runs, all pass.
- After ship 3 the pages join the event file with the season figures file: the match to
  event move on a phone is +22 ms at the median, slower in 14 of 21 runs.
- Production's build against itself flags cells at about the same rate, so the rest is noise.

| Option | Cost | What a visitor sees |
|---|---|---|
| **(a) Ship now, re-measure before ship 3** | None now; one more comparison before ship 3 | Nothing different until ship 3; then, if confirmed, about 22 ms more on one move on a phone |
| (b) Hold until the residual is removed | The design's request table changed so an event file's season figures ride in a file the page already reads; a design change, a build and another comparison | No change; the file-write saving waits |
| (c) Never take ship 3 | Production keeps writing about 2,200 files a score: about $110 a year in file writes, and the watcher's writes and upload time return to their old size (up to 65 s a busy cycle) | No change |

**Recommendation (a).** Until ship 3 the new pages run on files carrying the old fields,
where no consistent cost is seen; the residual belongs to ship 3, and re-measuring then
decides it on fresh evidence. **Not known**: how often a visitor makes the match to event
move cold on a phone; whether the residual is visible at Cloudflare's edge, which the
comparison cannot model.

### 7.2 A short measurement in a real Cloudflare container

**What it is.** Run the watcher in a Cloudflare container for minutes, not hours: a few
week-1 cycles and about half an hour of the busy stretch of the recorded Saturday, on the
rehearsal's own resources only. Production is untouched; nothing can be shipped while it
runs.

**What it settles**: the render and compute links on real hosts (so the 1.25 to 3 times
range collapses to one figure); the rate rows reach the real row store (800 a second is an
estimate); how fast the API answers reads while rows are sent; and memory by process,
which decides the container size.

**Likely cost: about $1 to $2** (estimated; the arithmetic is in
[the details](2026-12-24-match-day-architecture-details.md#72-a-short-measurement-in-a-real-cloudflare-container)):

| Part | Estimate |
|---|---|
| About 32,000 file writes (two starts, 10 week-1 cycles, 60 busy cycles) | $0 to $0.14 |
| About 500,000 row writes | $0 to $0.50 |
| The container, 1 to 2 hours | $0.20 to $0.40 |
| The rehearsal's machines at Google, 1 to 2 hours | $0.33 to $0.66 |
| The comparison at the end | $0.15 |

**Recommendation**: run it before any whole-day real run. It costs a fraction of the whole
day's $7 to $9 and replaces every scaled figure on this page. **Not known**: whether the short run can
skip the rehearsal's full setup and so the bucket fix in 7.3.

### 7.3 The whole-day real rehearsal

**What it is.** The recorded Saturday replayed in a Cloudflare container, the four busiest
hours at real pace, about 10 hours by the clock. It stays unstarted until the owner agrees.

**What must be true first**:

- Pull request 166 merged: the rehearsal's setup empties its bucket many objects at a
  time; one at a time it ran out its hour on the first attempt.
- The run's timer for building rows fixed: it reads zero in every cycle since the
  priority hand-over, because it times a step the cycle no longer calls.
- The run's bound on purged addresses raised: it allows 56, and the whole-day local run
  reached 60.

**Likely cost**: $14 to $17 was estimated before the file restructuring; with the new write
counts about $7 to $9 at list prices (estimated). **Recommendation**: after 7.2, and only
if 7.2 leaves a question that needs a whole day. **Not known**: how often Cloudflare
restarts hosts, which only a long run shows.

### 7.4 A leftover file for an offseason event

**What it is.** The offseason event `2026mnbt2` was dropped from TBA's 2026 season the day
after it ended. Its prepared file `event/2026mnbt2` remains.

**As things stand.** Production's tick leaves the file as last written. The watcher's comparison
names it under a heading of its own ("left the season") and counts those points equal.
Removing a prepared file falls under the owner's rule that prepared files change only by
adding.

| Option | Cost | What a visitor sees |
|---|---|---|
| **(a) Leave it** | None | An old link shows the event as last written |
| (b) Remove it under the rule | A ship and the 7-day wait | An old link shows the page's "could not load" line |

**Recommendation (a)**, as production does; the watcher keeps it visible. **Not known**:
whether TBA restores such events, and whether any visitor reaches this one.

### 7.5 The season-file design's three choices

The build proceeded on the recommendation of each, as
[the season-file design](https://github.com/chondl/statbotics/blob/cph-staging/docs/superpowers/specs/2026-12-23-season-file-design.md#choices-for-the-owner)
allows; each is open to change.

1. **What an event page draws before the season figures file arrives.** Taken: draw once
   with both files. The comparison held that file 150 ms and saw no added wait.
2. **The normalised-EPA computation in two languages.** Taken: a copy in the page, held to
   the pipeline's by a test over shared values; the alternatives cost 40 KB a page or 258
   more files a score.
3. **Values joined from two publishes.** Taken: accept that for up to a minute or two a
   page may show one or two points' difference on 5 to 12% of normalised EPA values.

### 7.6 The container size

**What it is.** Memory is most of the bill and is billed at the size asked for, used or not.

**As things stand.** The watcher peaked at 2,941 MB in the whole-day run before the fixes and levels
at about 2.4 GB after the collector fix (measured locally). The upload process's own memory
was never measured; the largest child process reached 2,550 MB, which may be another child.

| Option | Memory a year | What happens |
|---|---|---|
| 4 GiB | $146 | At its edge if the upload process is small; running out restarts the watcher, about 140 s of lateness |
| **6 GiB** | $220 | Room for an upload process of about 1 GB |
| 8 GiB | $293 | Needed if the upload process really holds 2.5 GB |

**Recommendation**: let 7.2 decide; if it does not, 6 GiB, since $73 a year buys margin
against a 140 s gap. **Not known**: Cloudflare's published sizes pair 4 GiB with half a
processor, 6 GiB with one, and 2 processors with 8 GiB. Whether 2 processors can be had
with 4 or 6 GiB is not known; if not, the design's 2-processor container costs the 8 GiB
row.

## 8. What went wrong and what was learned

- **A downtime alert was mailed Thu 2026-12-24 02:04 PT.** After release `a50831e6` the
  2026 season was reprocessed at 01:39 PT. 15,341 rows of its matches had been written
  under an older version of the row fingerprint, so the sender counted them as changed,
  and 22,341 rows were owed to the row store for longer than 15 minutes. That is a recorded
  failure, so the failure check answered failing and the uptime monitor called it downtime.
  Nobody was affected: production's API addresses are answered by the server, not the row
  store. The tick paid the rows to zero by 02:28 PT. A whole-season reprocess should have
  been expected to owe rows past 15 minutes.
- **The first week-1 figure, 182 s to the API, was too optimistic.** It used the rating
  steps alone; the whole-day run showed a compute step about four times that, a separate
  step for finding changed rows, and 117 to 659 own rows a score where 75 were assumed.
- **The render figure was wrong twice before its cause was found.** The design believed
  about 2 s on a slow host; a re-measurement put a full render at 7.7 s; the whole-day run
  measured 21.8 CPU s at the median for 67 files. The cause: deciding what to build by
  comparing whole tables, several times a cycle, which also set off collections of the
  whole memory. Deciding from each object's fingerprint fixed it.
- **The test suite takes 13 to 14 minutes** on a quiet machine (775 s and 833 s, measured
  locally), against a target of a few minutes. Not fixed.

## 9. Open items not needing a decision

- The legacy Cloudflare token is to be rotated before the cutover ship.
- The synthetic API test's quiet window moved to evenings (18:00 to 00:00 PT is the
  quietest stretch).
- Three 1,000-row API pages took 7.7 to 7.8 s at the API Worker on Wed 2026-12-23 05:06 PT;
  cause unknown.
- Sentry's uptime issue will not let itself be resolved by hand.
- A ship takes over 5 minutes to go live (668 s for `a50831e6`).
- The deploy guide counts 4 shells where there are now 5.
- The test suite's time (section 8).

# Match days: the architecture as it stands, its likely cost and speed, and the choices

State as of Thu 2026-12-24 09:30 PT. Read after: nothing; this page stands alone.
Derivations, the step-by-step arithmetic and the fuller tables are in
[the details](2026-12-24-match-day-architecture-details.md), sectioned like this page.

| Document | Read after | Explains |
|---|---|---|
| This page | nothing | The architecture as it stands, its likely cost, lateness and page speed, week 1, and the choices for the owner |
| [The details](2026-12-24-match-day-architecture-details.md) | this page | The working behind each section: sources, step times, formulas, the cost by part, the page comparison's table |
| [Requirements, what is built, and the evidence](2026-12-23-match-day-watcher-status.md), Wed 2026-12-23 | background only | The requirements as first read, and the state on Wed 2026-12-23 10:30 PT |
| [Three alternatives looked at](2026-12-23-match-day-alternatives.md), Wed 2026-12-23 | background only | The three alternatives investigated |

This page supersedes the cost and lateness figures of both earlier pages; where it differs,
it says why.

Every figure carries one of five marks: **measured on the real service** (at Cloudflare or
in production), **measured in a container** (a Cloudflare container), **measured locally**
(the project's own code on recorded data, on an aarch64 Linux machine), **scaled from
local** (measured locally, then multiplied by a ratio of host speeds), or **estimated**
(worked out from prices or from other figures, the working shown in the details).

## 1. The answer

- **Built and live.** Production still runs **the five-minute tick**, the pipeline that
  recomputes and publishes every five minutes on **the server**, production's server at
  Google, which also answers the public API until the cutover. Release `a50831e6` (Thu
  2026-12-24 01:12 to 01:23 PT) is **ship 1** of three releases that move **season-wide
  figures** (ranks, percentiles and other values that a score anywhere can change) out of
  the **prepared files** (the data files pages read) for events and teams into files of
  their own: production now writes those files beside the copies still inside event and
  team files (**the old fields**), and a one-off fill wrote them for 23 past seasons. Ship
  2 moves the pages; ship 3 drops the old fields. **The match-day watcher**, the process
  meant to replace the tick, is built and merged but runs only in **the rehearsal**, the
  project's re-run of a recorded match day on resources of its own, never production's.
  The rehearsal has run locally (**the whole-day local run** of a recorded Saturday and
  **the week-1 local run**); it has not yet run the watcher in a Cloudflare container.
  Moving production from the tick to the watcher is **the cutover**, the owner's decision.
  The new pages (ship 2) are built and measured, not shipped.
- **Cost.** The year is likely **$248 to $477, $381 at the middle: $21 to $40 a month,
  $32 at the middle** (estimated), under $50 at every point. The middle assumes a 6 GiB
  container, the size recommended in [7.6](#76-the-container-size). The largest causes of
  the range, in order: the row store's running time ($96 between low and high, the least
  known part), the container's memory ($73 between 4 GiB and 6 GiB), the processor time
  ($24). **The watcher design**, the approved design of Wed 2026-12-23 the watcher was
  built from
  ([link](https://github.com/chondl/statbotics/blob/cph-staging/docs/superpowers/specs/2026-12-23-match-day-watcher-design.md)),
  said $359 to $659.
- **5 minutes, weeks 2 to 8 and week 1.** A **cycle** is one round of the watcher: ask The
  Blue Alliance (TBA, the source of every schedule, team list and score), compute, write.
  **Week 1** is the first week of a season, when every score moves every team's rating;
  weeks 2 to 8 are the rest. Local seconds scale to a Cloudflare container by between 1.25
  and 3 times; both are shown.
  - At the lower scaling every path holds for every cycle shown, at most 270 s.
  - At the upper scaling, even with a median-size cycle, week 1 misses on one path: every
    row a week-1 score changes reaches the API after 311 s. The late rows are the rest of
    the season's, above all those of teams with no match yet, which are sent last; the
    score's own rows (213 s) and both page paths (219 s and 279 s) still hold.
  - At the upper scaling with the 90th percentile cycle of weeks 2 to 8, or the slowest of
    three week-1 cycles, every path misses: up to 410 s to the API and 400 s to a page
    reached inside an open visit.
  - These figures send rows at 226 a second, the rate measured in a container. At 800 a
    second, an estimate, week 1's every-row path is 255 s at the median and holds. Of the
    API's figure, 121 s is fixed waiting that no amount of speed removes.
- **Not known, and what settles it.** How a second of work on the local machine translates
  to a second in a Cloudflare container (between 1.25 and 3 times); the real rate at which
  rows reach **the row store**, the database at Cloudflare that **the API Worker** answers
  the public API from (226 a second measured, 800 estimated); how fast the API answers
  while the watcher writes every 30 s; and **the upload process**'s memory, which decides
  4 or 6 GiB. A short measurement in a real Cloudflare container, about $1 to $2
  (estimated), would settle all four
  ([choice 7.2](#72-a-short-measurement-in-a-real-cloudflare-container)). Also not known:
  whether 1,000-row API pages meet their 5 s bound, and the row store's running time.

## 2. Requirements against evidence

| Requirement | Evidence | Mark | Standing |
|---|---|---|---|
| **API latency**, ordinary requests: 99th percentile within 2 s; a heavy client queued without slowing others; abuse refused with 429 eventually; exact compatibility with upstream Statbotics | The API Worker's 99th percentile was 0.47 s over 24 hours of real clients ending Wed 2026-12-23 morning, 0.62 s in the hour of a replay that wrote 18,821 rows, 739 ms in a replay of the recorded Saturday and 838 ms in a replay of week 1. It queues a client past 4 requests in flight and answers 429 past 600 a minute; its answers are compared with the server's | measured on the real service | Met as built. Not shown while the watcher writes every 30 s |
| **API latency**, 1,000-row pages: 99th percentile within 5 s | No percentile for 1,000-row pages alone. The only three timed, `/v3/matches` for three events on Wed 2026-12-23 05:06 PT, took 7.7 to 7.8 s at the API Worker; cause unknown | measured on the real service | **Not shown**; the three pages timed broke 5 s |
| **Pages read static files only**, and get no slower in the browser | The new pages still read only prepared files. In **the page comparison** (below, [5b](#b-page-speed)) no cell is slower in 18 or more of 21 runs and every cell passes. Largest median differences after ship 3, on a phone: +22 ms on the move from a match page to its event page, +11 to +20 ms on event pages | measured locally | Met by construction; the differences after ship 3 are [choice 7.1](#71-ship-the-new-pages-now) |
| **At most 5 minutes behind The Blue Alliance**, API and pages | 127 to 311 s with a median-size cycle; up to 410 s with the 90th percentile or slowest cycles at the upper scaling ([5a](#a-lateness-link-by-link)) | scaled from local | Holds at the lower scaling. At the upper scaling, missed by week 1's every-row path at a median cycle and by every path at the 90th percentile or slowest cycles |
| **About $50 a month averaged over a year**, ideally less | $21 to $40 a month, $32 at the middle ([4](#4-likely-cost)) | estimated | Met at every point of the range |
| **On Cloudflare** | The watcher and its two helpers ([section 3](#3-the-architecture-as-it-stands)), the row store and the pages run on Cloudflare. Still at Google after the cutover: the daily recheck of past seasons, team details and icons. Production still runs the tick at Google. The watcher's steps ran in Cloudflare containers on Wed 2026-12-23, before the file restructuring ([7.2](#72-a-short-measurement-in-a-real-cloudflare-container)); the watcher as built has not | measured in a container | Met for match days once cut over |
| **Team lists and schedules of upcoming events promptly**, far more often than daily | Within 5 minutes for events in the next 7 days, about 9 minutes for 8 to 60 days out, about 34 minutes beyond. On a day without play the watcher is stopped, and the starter ([section 3](#3-the-architecture-as-it-stands)) starts it when something is posted: a team list or schedule then reaches the API after about 232 s | estimated (the watcher design); tested only with made-up postings in the project's tests | Met on paper; never run on the real service |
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
score's own rows, then the rows of teams that have played, then the rest (**the priority
hand-over**). Then it renders only the prepared files whose inputs changed (**render by
inputs**: a file is built only when an object it is built from moved) and uploads them to
Cloudflare's file storage, R2, through **the upload process**, a child process that writes
many files at once. The season held in memory is set aside from Python's memory collector
(**the collector change**), so the collector no longer pauses the cycle to walk it.
**The starter** is a small Cloudflare Worker that starts and stops the watcher's
container, lets one watcher write at a time, and **purges** the edge, telling Cloudflare's
copies near visitors to drop what changed. **The nightly pass** recomputes each live
season every night in a separate container and compares the result with what was
published.

Pages read prepared files only. Season-wide figures (each team's ranks and percentiles,
normalised EPA, and the season's own summary) now live in **the season figures file**, one
small file per season, and in **the team figures parts**, eleven files per live season by
team-number range. EPA (Expected Points Added) is the project's rating of a team in
points. Before this restructuring the same figures were copied into every event and team
file, so one score rewrote about 2,200 files; now it rewrites 45 files, 61 writes counting
the index of files and the fixed-name copies pages also read (measured locally). The old
fields are those copies, still written by production; ship 3, at least 7 days after ship
2, drops them from live seasons' files.

| Part | State |
|---|---|
| The five-minute tick | Runs production, unchanged |
| Season figures file and team figures parts | **Live.** Production writes them beside the old fields since release `a50831e6` (ship 1). The fill wrote 23 past seasons (2002 to 2025, without 2021) and reproduced 154,357 of 154,357 stored values first |
| API Worker and row store | Live at a test address, filled by production. Production's API addresses are still answered by the server until the cutover |
| The watcher, the starter, the nightly pass | **Built and waiting.** Merged, switched off in production; the watcher runs only in the rehearsal, where it already writes as after ship 3 |
| The priority hand-over, faster row encoding, render by inputs, the collector change | Built and merged ([6](#6-week-1)) |
| The new pages (ship 2) | **Built and waiting.** Measured, not shipped ([7.1](#71-ship-the-new-pages-now)) |
| Ship 3 | Not shipped; no earlier than 7 days after ship 2 |
| Pages keeping their copies 30 s instead of 60 s | **Not built.** Ships with the cutover; the page figures below assume it |
| The watcher and starter deployed for production; the cutover | **Not done** |
| A faster row send; ranks computed by the API Worker | **Not built.** Optional later features |

## 4. Likely cost

A year on 2026's calendar: 12,296 publishes (cycles that write) and 4,066 hours on days
with events (estimated, from the watcher design's calendar). Prices are Cloudflare's
published ones, read Wed 2026-12-23. The working of every line is in
[the details](2026-12-24-match-day-architecture-details.md#4-likely-cost).

| Part | Low | Middle | High | What drives it |
|---|---|---|---|---|
| Workers Paid plan | $60 | $60 | $60 | $5 a month, already paid |
| The watcher's container | $178 | $255 | $276 | Memory: 4 GiB low, 6 GiB middle and high; processor time by host speed |
| Starts on days without play | $2 | $5 | $8 | A few starts a day of about 12 minutes on 169 days (estimated) |
| The nightly pass | $8 | $9 | $10 | 365 nights of about 10 minutes; size measured in a container |
| File writes | $0 | $0 | $1 | About 1.34 million a year; the busiest month, March, about 0.93 million, inside R2's free million |
| Row writes | $0 | $0 | $4 | 1.0 row billed per row changed (measured on the real service) inside the plan's 50 million a month |
| Reads after purges | $0 | $3 | $19 | 24 to 60 purged addresses a publish, each read once by up to 100 Cloudflare locations |
| The row store's running time | $0 | $48 | $96 | estimated; the least known part |
| Superseded files kept until removal | $0 | $1 | $3 | estimated |
| **The year** | **$248** | **$381** | **$477** | |
| **A month** | **$21** | **$32** | **$40** | |

- **What moves the range**, largest first: the row store's running time, $96; the
  container's memory, $73 (4 GiB is $146 a year, 6 GiB $220); the processor time, $24;
  reads after purges, $19; the rest $16 together.
- **The row store's running time** is the time the row store and the API Worker's
  per-client queues are busy, which Cloudflare bills as Durable Object time (a Durable
  Object is Cloudflare's unit of code with its own storage). The server design estimated
  $0 to $8 a month: one object busy all month fits inside the plan, several do not. The
  middle is the midpoint. **Not known**: the real busy time. The account's usage figures
  for the row store would settle it; they show the write side now, and the read side only
  once the API Worker answers production's addresses after the cutover. The short
  measurement ([7.2](#72-a-short-measurement-in-a-real-cloudflare-container)) does not.
- **If only an 8 GiB container can carry two processors**, the year rises by $73 over the
  middle ([7.6](#76-the-container-size)).
- **Compared with the watcher design's $359 to $659**: almost all of the difference is row
  writes, which the watcher design costed at 4.2 rows billed per row changed ($111 to $188); the
  real service bills 1.0. The earlier status page's $54 a month and the alternatives
  page's $21 to $44 are both superseded by this table, which uses the built file layout and
  the container memory of the whole-day local run.
- **Slightly high**: the processor part predates render by inputs, which took most of a
  cycle's render time away; it would fall from $18 to $42 to about $9 to $22 (estimated).

## 5. Likely performance

### a. Lateness link by link

Lateness is counted from the moment TBA's own API would give a change to the moment a
client or a visitor can see it. Each fixed wait is taken at its longest; the work is taken
at the median cycle, the 90th percentile cycle or the slowest cycle seen, as each column
says. A page is either **loaded** (opened afresh, reading the edge) or **reached inside an
open visit** (clicked to from a page already open). Inside a visit the page keeps two
copies, each current for 30 s after the cutover: its copy of the index of files, which
says which version of each file is current, and its copy of the file itself. A change can
wait out both, 60 s.

| Fixed wait | API | Page loaded | Page reached inside an open visit |
|---|---|---|---|
| TBA's own cache before it serves a new score (seen) | 61 s | 61 s | 61 s |
| Up to one cycle until the watcher asks again | 30 s | 30 s | 30 s |
| The API Worker's cache (code) | 30 s | | |
| The purge reaching the edge (estimated) | | 7 s | 7 s |
| The page's own copies, 30 s and 30 s after the cutover | | | 60 s |
| **Fixed waiting** | **121 s** | **98 s** | **158 s** |

The rest is work: asking, computing, finding which rows changed, building them, sending
them, rendering files and uploading them. That work was measured in the whole-day local
run of the recorded Saturday (Sat 2026-03-21) and the week-1 local run (around a score on
Sat 2026-03-07). Three things limit those figures:

- **Local seconds scale to a container by between 1.25 and 3 times** on the slower of the
  two kinds of Cloudflare host seen (they differ about twofold). 1.25 comes from matching
  the compute step to its container measurement; 3 treats every local second, inflated by
  a busy machine, as real work.
- **The whole-day local run predates render by inputs and the collector change.** Its
  render figures are replaced below by the render measured after the change; its compute
  figures still carry the collector's pauses, so they may be high.
- **Rows are sent at 226 a second**, the rate measured in a container on a slow host;
  rows were built in the same thread while the render ran, so the send alone may be
  faster. 800 a second is an estimate of the send alone. The score's own rows are taken
  as a send of about 2 s (estimated); at 226 a second it would be 1 to 4 s, which moves
  those figures by at most 2 s.

**Weeks 2 to 8, slow host** (scaled from local; bold is over 300 s):

| Path | ×1.25, median cycle | ×3, median cycle | ×1.25, 90th percentile cycle | ×3, 90th percentile cycle |
|---|---|---|---|---|
| API: the score's own rows | 146 s | 210 s | 199 s | **338 s** |
| API: every changed row | 154 s | 218 s | 222 s | **366 s** |
| Page loaded | 127 s | 198 s | 186 s | **340 s** |
| Page reached inside an open visit | 187 s | 258 s | 246 s | **400 s** |

One cycle in ten of the busy hours (about 15 of 148) was slower than the 90th percentile
column. How late such a cycle is has not been worked out: the slowest of each step (compute
54 s, finding changed rows 70 s, locally) may come from different cycles, so their sum is
not a cycle seen.

**Week 1, slow host** (scaled from local; bold is over 300 s):

| Path | ×1.25, median cycle | ×3, median cycle | ×1.25, slowest of three cycles | ×3, slowest of three cycles |
|---|---|---|---|---|
| API: the score's own rows | 143 s | 213 s | 185 s | **312 s** |
| API: every changed row, rows at 226 a second (measured) | 229 s | **311 s** | 270 s | **410 s** |
| API: every changed row, rows at 800 a second (estimated) | 173 s | 255 s | 214 s | **354 s** |
| Page loaded | 133 s | 219 s | 178 s | **328 s** |
| Page reached inside an open visit | 193 s | 279 s | 238 s | **388 s** |

The week-1 local run had three scored cycles, so its slowest is the slowest of three, not
a percentile.

- **Read across**: at the lower scaling every path holds with at least 30 s to spare. At
  the upper scaling week 1's every-row path misses even at the median cycle, 311 s: the
  rows of teams with no match yet, about 11,300 of a week-1 score's 17,764, go last and
  arrive late; the score's own rows and both page paths hold. At the upper scaling with
  the 90th percentile or slowest cycles every path misses.
- **Older figures**: the watcher design's 164 s to the API in weeks 2 to 8 and 294 s in
  week 1, the week-1 findings' 182 s and the estimate of Wed 2026-12-23 17:20 PT, 151 s for
  week 1, are superseded; each one's reason is in
  [the details](2026-12-24-match-day-architecture-details.md#a-lateness-link-by-link).
  Before render by inputs the same whole-day local run gave up to 637 s for a page inside
  a visit.

### b. Page speed

**The page comparison** loads the new pages and production's in a real browser over fake
copies of the site, 7 or 21 runs each, scripts served compressed as the live site serves
them. A **cell** is one page, one way of loading it and one network profile (broadband or
a slow phone). A cell **passes** when the new median is within the old median plus the
larger of the two builds' spreads (the spread of a build's load times in that cell).
A cell is a **consistent cost** when the new build is slower in at least 6 of 7 runs (or
the same share of 21) by more than 5 ms. Taking each run's pair of loads, new minus old,
gives the median differences below.

- **The 11 cells nearest their bounds, 21 runs each, on a phone** (Thu 2026-12-24, 08:44
  to 08:57 PT): every cell passes; none is a consistent cost; none is slower in 18 or more
  of 21 runs.
- **Until ship 3**, over files still carrying the old fields: −4 to +10 ms at the median
  in every cell; cold loads +3 to +8 ms.
- **After ship 3**, when the pages join the event file with the season figures file:
  - event pages on a phone, +11 to +20 ms (cold +13 ms, slower in 15 of 21 runs; reload
    inside 30 s +11 ms, 16 of 21; reload after 61 s +20 ms, 13 of 21);
  - the move from a match page to its event page, +22 ms, slower in 14 of 21 runs, the
    largest median difference;
  - match and past-season pages, 0 to +9 ms.

  The event-page differences are attributed to the one extra small request (the season
  figures file, about 2 KB) sharing the event file's bandwidth.
- **How much is noise**: production's build timed against itself, 7 runs over 38 cells,
  flagged 2 cells as a consistent cost (+15 ms and +26 ms on a phone) and failed 2 on the
  pass rule, with no change at all.

### c. API latency

The figures are in [section 2](#2-requirements-against-evidence). Whether reads stay that
fast while the watcher writes is not shown: it would write a median cycle's 2,518 rows
(whole day, measured locally) every 30 s, about fourteen times the rows a second of the
replay of the recorded Saturday. The week-1 replay wrote faster, about 40,000 rows every
2 minutes, but in one publish at a time.

## 6. Week 1

**What drives it.** In the first week of a season every score moves the season's averages,
so every team's starting rating moves, and with it about 17,600 rows (17,624 counted field
by field for one score, measured locally) and 388 files, 432 writes. Most of the lateness
is still fixed waiting, not work: of week 1's 143 to 410 s to the API, 121 s is waiting.

**What has been done**, all built and merged:

| Change | Effect |
|---|---|
| The priority hand-over ([section 3](#3-the-architecture-as-it-stands)) | The score itself reaches the API before the other 17,000 rows; the project's tests hold the order |
| Faster row encoding, byte for byte the same | 0.544 to 0.402 ms a row (measured locally) |
| Render by inputs | Week-1 render 9.9 to 2.3 CPU s at the median; weeks 2 to 8, 33.9 to 3.6 (measured locally, both builds on the same cycles in one process) |
| The collector change | Longest pause 10.9 to 0.3 s in week 1, 5.9 to 0.8 s in weeks 2 to 8; memory level about 2.4 GB (measured locally) |

The "before" render medians in this table differ from those of the local runs (12.1 CPU s
in week 1, 21.8 in weeks 2 to 8) because they come from other cycles.

**Options if more margin is needed**:

| Option | Saves | Costs |
|---|---|---|
| A faster row send (compressed, several requests at once) | At 800 rows a second instead of 226, about 56 s on week 1's every-row path (estimated) | Not built; listed as an optional later feature |
| The API Worker's cache from 30 s to 5 s | Up to 25 s to the API (measured locally, in a simulation) | More reads reach the row store; effect on cost and read speed not measured |
| A shorter cycle than 30 s | Nothing on a slow host, where a cycle already takes 30 s or more; on a fast host not estimated | About twice the requests to TBA |
| A larger container | About 2 to 5 s, by building rows in a second process (estimated) | About $73 a year more memory |
| Rows for far-off schedules on a slower clock | Only arises if TBA holds schedules a week or more ahead; schedules are posted 24 hours or less before matches, so it is believed not to arise | Not built. The owner accepted it on Wed 2026-12-23 if the case ever arises |
| Compiled code for the hot loops | At most about 9 s (estimated) | The owner decided against it on Wed 2026-12-23 |

**Recommended**: keep week 1 as built and measure the send rate in a container
([7.2](#72-a-short-measurement-in-a-real-cloudflare-container)). If the real rate is near
226 a second, a faster row send is the largest saving; if it is near 800, take the API
Worker's cache first, which changes no data.

## 7. Choices for the owner

### 7.1 Ship the new pages now

**What it is.** Ship 2: the event, match, team and Compare pages read the season figures
file and the team figures parts. Seven days later ship 3 may drop the old fields.

**As things stand.** Production's pages read the old fields. The new pages are built and
compared ([5b](#b-page-speed)): until ship 3, −4 to +10 ms on a phone at the median; after
ship 3, event pages on a phone +11 to +20 ms and the move from a match page to its event
page +22 ms. No cell is a consistent cost and every cell passes, in both states.
Production's build against itself showed differences of +15 to +26 ms and 2 failures of
the pass rule with no change at all, so differences of this size are within what the
comparison shows as noise.

| Option | Cost | What a visitor sees |
|---|---|---|
| **(a) Ship now, re-measure before ship 3** | None now; one more comparison before ship 3 | Nothing different until ship 3; then, if the re-measurement confirms it, about 10 to 20 ms more on an event page on a phone and about 22 ms on the move from a match page to its event page |
| (b) Hold until the after-ship-3 difference is removed | The event page would take its season figures from a file it already reads instead of a separate request: a change to the season-file design, a build and another comparison. Which file is not worked out; carrying the values in event files costs 258 more file writes a score (measured, the season-file design) | No change; the file-write saving waits |
| (c) Never take ship 3 | Production keeps writing about 2,200 files a score: about $110 a year in file writes (estimated on the alternatives page), and the watcher's uploads return to their old size (19 to 65 s a busy cycle, measured in a container) | No change |

**Recommendation (a).** Until ship 3 the new pages run on files carrying the old fields,
where no difference beyond noise is seen; the differences belong to ship 3, are all within
what production's build shows against itself, and re-measuring then decides them on fresh
evidence. **Re-measured before ship 3**: the 11 cells at 21 runs each over files as after
ship 3, and production's build against itself at 21 runs, so that noise is known at the
same number of runs. **Not known**: how often a visitor loads an event page cold on a
phone or makes the match to event move; whether the differences are visible at
Cloudflare's edge, which the comparison cannot model.

### 7.2 A short measurement in a real Cloudflare container

**What it is.** Run the watcher in a Cloudflare container on the rehearsal's own resources
only: a few week-1 cycles and about half an hour of the busy stretch of the recorded
Saturday, under an hour of cycles and 1 to 2 hours by the clock with setup and the
comparison at the end. Production is untouched. Nothing can be shipped while it runs: a
ship resets a setting of the rehearsal's API, and the watcher's writes would be refused.

**What it settles**: the render and compute links on real hosts (so the 1.25 to 3 times
range collapses to one figure); the rate rows reach the real row store (226 a second
measured with building sharing the thread, 800 estimated for the send alone); how fast the
API answers reads while rows are sent; and memory by process, which decides the container
size.

**What the earlier container runs left open.** On Wed 2026-12-23 00:30 to 02:55 PT the
pipeline's own code, arranged as the watcher runs it, ran in Cloudflare containers: seven
runs on six sizes, each a rebuild, a busy-stretch cycle and week-1 cycles. They measured
the compute step (14.5 s on a slow host), the full render, uploads, rows built and sent in
a thread while the render ran (226 to 430 rows a second), memory by size and the time to
start. They ran before the file restructuring, render by inputs, the priority hand-over
and the upload process, so they could not time the watcher's steps as built, separate the
send from building rows, or measure the upload process's memory.

**What must be true first**, of the three conditions of the whole-day real rehearsal
([7.3](#73-the-whole-day-real-rehearsal)):

- The run's timer for building rows fixed: **needed**. The run exists to time the steps,
  and that timer reads zero.
- The run's bound on purged addresses raised: **needed**. The busy stretch is where the
  whole-day local run reached 60 addresses against the bound of 56.
- Pull request 166 merged: needed only if the short run uses the rehearsal's full setup,
  which empties the rehearsal's bucket. **Not known**: whether it can skip that setup.

**Likely cost: about $1 to $2** (estimated; the arithmetic is in
[the details](2026-12-24-match-day-architecture-details.md#72-a-short-measurement-in-a-real-cloudflare-container)):

| Part | Estimate |
|---|---|
| About 32,000 file writes (two starts, 10 week-1 cycles, 60 busy cycles) | $0 to $0.14 |
| About 500,000 row writes | $0 to $0.50 |
| The container, 1 to 2 hours | $0.20 to $0.40 |
| The rehearsal's machines at Google, 1 to 2 hours | $0.33 to $0.66 |
| The comparison at the end | $0.15 |

**Recommendation**: run it before the whole-day real rehearsal. It costs a fraction of the
whole day's $7 to $9 and replaces every scaled figure on this page.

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

**As things stand.** Production's tick leaves the file as last written. The watcher's
comparison with the tick checks every file and row at hourly **points** of the recorded
day; it names this file under a heading of its own ("left the season") and counts those
points equal. Removing a prepared file falls under the owner's rule that prepared files
change only by adding.

| Option | Cost | What a visitor sees |
|---|---|---|
| **(a) Leave it** | None | An old link shows the event as last written |
| (b) Remove it under the rule | A ship and the 7-day wait | An old link shows the page's "could not load" line |

**Recommendation (a)**, as production does; the watcher keeps it visible. **Not known**:
whether TBA restores such events, and whether any visitor reaches this one.

### 7.5 The season-file design's three choices

[The season-file design](https://github.com/chondl/statbotics/blob/cph-staging/docs/superpowers/specs/2026-12-23-season-file-design.md#choices-for-the-owner)
left three choices to the owner. The build proceeded on its recommendation for each, as
that design allows; each is open to change, at the cost of a build and a ship.

**1. What an event page draws before the season figures file arrives.** Only in the open
case, an unsettled event whose season figures file is not yet at the edge, does the event
file arrive first.

| Option | What a visitor sees | Cost |
|---|---|---|
| **(a) Draw once, with both files (taken)** | Today's page once both have arrived; in the open case one R2 read later, about 150 ms at the median, up to about 700 ms | None |
| (b) Draw with the event file, then fill in | No cell colours and an empty normalised-EPA column until the second file arrives; never later than today | Each table drawn twice; every colouring component handles absent percentiles |

The page comparison held the season figures file 150 ms behind the event file and saw no
added wait (958 ms held against 971 ms not held). **Not known**: how often the open case
happens.

**2. The normalised-EPA computation in two languages.** The page computes a team event's
normalised EPA with about ten lines of the pipeline's rule copied into TypeScript.

| Option | What it is | Cost |
|---|---|---|
| **(a) A copy, guarded (taken)** | A test holds the page's copy to the pipeline's over shared values | A second copy of a rule |
| (b) The file lists every value | 11,951 values, 41.5 KB, changing every score | Every event page reads about 40 KB more |
| (c) Values stay in event files | No copy | 258 more event files a score |

Nothing further is unknown.

**3. Values joined from two publishes.** A page can join an event file and a season figures
file from two publishes, for the seconds between a publish's writes and while a copy one
publish old is still held: up to a minute or two.

| Option | What a visitor sees | Cost |
|---|---|---|
| **(a) Accept the bound (taken)** | For up to a minute or two, one or two points' difference on 5 to 12% of normalised-EPA values | None |
| (b) Join only matching files | No difference; the mixed case loads more slowly by one R2 read | About 2 KB more in the season figures file; a rule for a publish caught mid-write |
| (c) Values stay in event files | No difference | About 2,200 files a score, the cost the restructuring removed |

**Not known**: how often a visitor meets a joined pair.

### 7.6 The container size

**What it is.** A container has a memory size and a processor share. Memory is most of
the bill and is billed at the size asked for, used or not; processor time is billed only
while used, so a second processor costs nothing while idle.

**What the watcher needs.** Two processors: one for the cycle, one for the upload process.
The lateness tables assume the cycle has a whole processor: they scale from container
runs on one processor. In those runs, uploads sharing the single processor slowed the next
compute step 2.3 times on a slow host (14.5 s to 33.8 s); the watcher design sized it at 2
processors for that reason. With half a processor none of the lateness figures on this
page hold.

**As things stand.** The watcher peaked at 2,941 MB in the whole-day local run before the
collector change and levels at about 2.4 GB after it (measured locally). The upload
process's own memory was never measured; the largest child process reached 2,550 MB,
which may be another child. Cloudflare's published sizes pair 4 GiB with half a processor,
6 GiB with one and 8 GiB with two. The container runs of Wed 2026-12-23 started sizes
outside that list, 2 processors with 4 GiB and 1 with 6 GiB and 8 GiB (measured in a
container), so a size can be asked for by processor and memory separately.

| Option, with 2 processors | Memory a year | What happens |
|---|---|---|
| 4 GiB | $146 | At its edge if the upload process is small; running out restarts the watcher, about 140 s of lateness (30 s for the starter to notice, 108.5 s from start to ready on a slow host, measured in a container) |
| **6 GiB** | $220 | Room for an upload process of about 1 GB |
| 8 GiB | $293 | Needed if the upload process really holds 2.5 GB |

**Recommendation**: let 7.2 decide; if it does not, 6 GiB, since $73 a year buys margin
against a 140 s gap. **Not known**: whether Cloudflare bills a size outside its published
list at the same rates per GiB and per processor as the listed ones; if not, two
processors cost the 8 GiB row.

## 8. What went wrong and what was learned

- **A downtime alert was mailed Thu 2026-12-24 02:04 PT.** After release `a50831e6` the
  2026 season was reprocessed at 01:39 PT. The tick's sender, the step that sends changed
  rows to the row store, tells a changed row by its fingerprint, a digest of the row. 15,341
  rows of the season's matches had been written under an older version of the fingerprint,
  so the sender counted them as changed, and 22,341 rows in all were owed to the row store
  (changed, not yet sent) for longer than 15 minutes; what the other 7,000 were is not
  recorded. Rows owed that long are a recorded failure, so the failure check (the address
  the uptime monitor reads) answered failing and the monitor called it downtime. Nobody
  was affected: production's API addresses are answered by the server, not the row store.
  The tick paid the rows to zero by 02:28 PT. A whole-season reprocess should have been
  expected to owe rows past 15 minutes.
- **The week-1 findings' figure, 182 s to the API, was too optimistic.** It used the
  rating steps alone; the whole-day local run showed a compute step about four times that,
  a separate step for finding changed rows, and 117 to 659 own rows in a week-1 score's
  cycle (each held one score) where 75 were assumed.
- **The render figure was wrong twice before its cause was found.** The watcher design
  believed about 2 s on a slow host; a re-measurement put a full render at 7.7 s; the
  whole-day local run measured 21.8 CPU s at the median for 67 files. The cause: deciding
  what to build by comparing whole tables, several times a cycle, which also set off
  collections of the whole memory. Deciding from each object's fingerprint fixed it.
- **The test suite takes 13 to 14 minutes** on a quiet machine (775 s and 833 s, measured
  locally), against a target of a few minutes. Not fixed.

## 9. Open items not needing a decision

- A ship takes over 5 minutes to go live (668 s for `a50831e6`).
- Sentry's uptime issue will not let itself be resolved by hand.
- The test suite's time (section 8).
- The 1,000-row API pages are under [section 2](#2-requirements-against-evidence).
- Three housekeeping items (a credential to rotate, a test's time window, a count in the
  deploy guide) are in
  [the details](2026-12-24-match-day-architecture-details.md#9-open-items-not-needing-a-decision).

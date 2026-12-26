# Match days: the architecture, its measured speed and cost, and the cache bound

State as of Fri 2026-12-25 21:00 PT; the owner's decisions since are folded in as of Sat
2026-12-26 11:30 PT. The short version for the owner is
[the one page on the writer switch](2026-12-26-watcher-switch-one-page.md). Read after:
[the overview](2026-12-17-server-on-cloudflare-overview.md), which gives the requirements,
the terms, where production stands, what is left in order of risk and the dated gates. The
working behind each section is in [the details](2026-12-24-match-day-architecture-details.md),
sectioned like this page. What changed since the version of Thu 2026-12-24 09:45 PT is in
[section 9](#9-what-changed-since-thu-2026-12-24).

Every figure carries one of five marks: **measured on the real service** (production at
Cloudflare), **measured in a container** (the match-day watcher in a Cloudflare container,
in the match-day rehearsal), **measured locally** (the project's code on recorded data, on
an aarch64 Linux machine), **derived** (worked out from measured figures, the working in the
details) or **estimated** (worked out from prices or from other estimates).

## 1. The answer

The API is answered at Cloudflare since the API cutover; the data is still written at
Google by the tick until the writer switch ([the overview](2026-12-17-server-on-cloudflare-overview.md#where-production-is-now)).
This page judges the architecture after the writer switch.

- **Scores stay within 5 minutes in steady running and not across a restart.** In the short
  container measurement (2 processors, 6 GiB), a score of weeks 2 to 8 reached the API after
  151 s at the median and 211 s at the slowest of 105 scores (measured in a container).
  Across a restart of the match-day watcher it took up to 361 s to the API and 436 s to a
  page inside an open visit. Week 1 was not measured end to end; derived from its parts, the
  slowest of 13 scores reaches a page inside an open visit after 290 s. The owner accepted
  the lateness across a restart on Fri 2026-12-25.
- **Postings are at the bound for a loaded page.** Team lists and schedules reached a loaded
  page after 301 s at the slowest, within the measurement's 15 s resolution of 300 s; inside
  an open visit the page's own copies would take them past it.
- **Cost: $27 to $40 a month, $32 at the middle** (estimated), under $50 at every point. The
  watcher's memory peaked at 1.73 GB in the container, well inside its 6 GiB.
- **The cache bound is decided:** the API Worker may serve an answer cached before a
  publish for up to 30 s, for the initial release
  ([section 7](#7-the-api-workers-cache-bound-after-a-publish)).

## 2. Requirements against evidence

| Requirement | Evidence | Mark | Standing |
|---|---|---|---|
| **API latency** | First hour after the API cutover: ordinary 1.2 s (1,371 requests), 1,000-row pages 0.58 s (395), no 5xx, no 429, one client queued for 0.10 s in all. While the match-day watcher sent rows in the container: 0.24 s and 0.40 s. The last comparison before the API cutover, 2,516 requests asked of both the server and the API Worker after the list order was fixed, found no difference | measured on the real service; measured in a container | **Met** in the first hour. The readings at 24 and 72 hours are not yet made |
| **Pages read static files only**, and get no slower | Pages read only prepared files. Until season-file ship 3 the new pages differ from the old by −4 to +10 ms at the median on a phone; after it event pages +11 to +20 ms and the move from a match page to its event page +22 ms ([5b](#b-page-speed)) | measured locally | **Met by construction**; the differences after season-file ship 3 are small and have a cause |
| **At most 5 minutes behind TBA**, API and pages | Scores of weeks 2 to 8: at most 211 s to the API and a page loaded, 271 s to a page inside an open visit. Across a restart: up to 361, 376 and 436 s. Week 1: at most 290 s, derived ([5a](#a-lateness)) | measured in a container; week 1 derived | **Met in steady running. Not met across a restart**, which the owner accepted on Fri 2026-12-25. Week 1 not shown end to end |
| **About $50 a month or less** | $27 to $40 a month, $32 at the middle ([4](#4-likely-cost)) | estimated | **Met** at every point |
| **On Cloudflare**, with Google dropped | The API, the row store and the pages are on Cloudflare; the data is written at Google until the writer switch | measured on the real service | **Met for the API.** The rest follows the overview's gates |
| **Upcoming events' team lists and schedules promptly** | 32 postings at real pace: to the API 166 s at the median and 286 s at the slowest; to a page loaded 166 s and 301 s. Inside an open visit not measured; the page's copies would add up to 60 s | measured in a container | **At the bound** for a page loaded; over it inside an open visit if the copies' full 60 s is added |

## 3. The architecture

```mermaid
flowchart TB
  T["The Blue Alliance"] -->|"asked each cycle"| W["Match-day watcher"]
  S["Starter"] -->|"starts it,<br/>grants the write right"| W
  W -->|"rows, score first"| R[("Row store")]
  W -->|"changed files"| B[("Prepared files in R2")]
  W -->|"addresses to purge"| S
  S -->|"purge"| E["Cloudflare edge"]
  R --> A["API Worker"]
  A --> C["API clients"]
  B --> E
  E --> V["Pages in browsers"]
```

This is the architecture after the writer switch. Today the tick at Google stands where the
match-day watcher is, writing the same row store and prepared files every five minutes. The
mechanisms are owned by [the match-day watcher's design](https://github.com/chondl/statbotics/blob/cph-staging/docs/superpowers/specs/2026-12-23-match-day-watcher-design.md)
and [the season-file design](https://github.com/chondl/statbotics/blob/cph-staging/docs/superpowers/specs/2026-12-23-season-file-design.md);
what follows is the gist that the figures below rest on.

- **The match-day watcher** is one Python process in a container of 2 processors and
  6 GiB. Every 30 s it asks TBA and computes each live season whole with the tick's rating
  code, so its results equal the tick's by construction. It sends a score's own rows to the
  row store first, then the season's other changed rows, then writes only the prepared files
  whose inputs changed. A cycle starts every 30 s, or at once when the last took longer, and
  does not wait for a send still running.
- **The starter** starts and stops the watcher's container, lets one watcher write at a
  time, and tells Cloudflare's copies near visitors to drop what changed (the purge).
- **Season-wide figures** (ranks, percentiles, normalised EPA; EPA is the project's rating of
  a team in points) live in files of their own. After season-file ship 3 one score of weeks 2
  to 8 rewrites 45 files, not about 2,200 as today (measured locally). A page draws an event only from an
  event file and a season figures file of the same publish; each wait for a matching pair is
  one counted log line.

## 4. Likely cost

A year on 2026's calendar: 12,296 publishes, and 4,066 hours in which some event is within
its window (from 14 hours before its first day to 12 hours after its last), on 196 days
(estimated). Prices are Cloudflare's published ones. The working of
every line is in [the details](2026-12-24-match-day-architecture-details.md#4-likely-cost).

| Part | Low | Middle | High | What drives it |
|---|---|---|---|---|
| Workers Paid plan | $60 | $60 | $60 | $5 a month, already paid |
| The watcher's container, 2 processors and 6 GiB | $251 | $255 | $276 | Memory $220 a year at every point; processor time by host speed ([section 8](#8-what-the-figures-do-not-show)) |
| Starts on days without play | $2 | $5 | $8 | A few starts a day of about 12 minutes on 169 days |
| The nightly pass | $8 | $9 | $10 | 365 nights of about 10 minutes |
| File writes | $0 | $0 | $1 | About 1.34 million a year, inside R2's free million a month |
| Row writes | $0 | $0 | $4 | 1.0 row billed per row changed (measured on the real service) |
| Reads after purges | $0 | $3 | $19 | 24 to 60 purged addresses a publish |
| The row store's running time | $0 | $48 | $96 | The least known part |
| Superseded files kept | $0 | $1 | $3 | |
| What the writer switch adds | $0 | $4 | $7 | Past-season runs, the nightly recheck of past seasons, superseded files kept until their removal begins |
| **The year** | **$321** | **$385** | **$484** | |
| **A month** | **$27** | **$32** | **$40** | |

- **The row store's running time** is the time the row store and the API Worker's
  per-client queues are busy, which Cloudflare bills by the second. Since the API cutover
  the account's usage figures show both reads and writes; they have not yet been read for a
  cost.
- **Memory is now measured.** The watcher peaked at 1.73 GB and its upload process (the
  child process that uploads files) at 0.17 GB, about 1.9 GB together, against 3.0 GB measured locally and up to 2.5 GB allowed
  for the upload process alone (measured in a container). 6 GiB is generous: 4 GiB would
  save $73 a year, but the owner chose 6 GiB on Thu 12-24 until better data, and nothing
  here asks to change it. The size of 2 processors and 6 GiB is not on Cloudflare's published
  list; the short container measurement's usage figures match billing at 6 GiB, not at the
  listed 8 GiB (derived). Billing at 8 GiB would add $73 a year.
- **The processor part is still estimated** from local seconds, $18 to $42 a year.
- **The short container measurement cost about $5.00** at list prices (about $2.30 after
  the plan's allowances), above its estimate of $0.68 to $1.85: it needed two runs, two
  setups failed first, and each deleted container went on billing.
- **Google's own bill is outside these figures** and continues until the project is
  deleted ([the overview](2026-12-17-server-on-cloudflare-overview.md#for-the-owner)).

## 5. Lateness and speed

### a. Lateness

Lateness is counted from the moment TBA's own API would give a change to the moment a
client or a visitor can see it, for a page loaded and a page inside an open visit (terms in
the overview).

Much of the lateness is fixed waiting that no speed removes: TBA's own cache, 61 s;
up to one cycle until the watcher asks again; for the API, the API Worker's cache, up to
30 s; for a page, the purge reaching Cloudflare's copies near visitors; inside a visit, the page's copies, up to
60 s. **Cycles are longer than 30 s**: a busy cycle took 39 s at the median and 48 s at the
slowest (measured in a container), so the wait for the next ask is up to 48 s.

**Weeks 2 to 8**, the busy Saturday at real pace, 105 scores in steady running (measured in
a container; the measurement's resolution is 15 s):

| Path | Median | Slowest, steady running | Slowest, across a restart |
|---|---|---|---|
| API: the score's own rows | 151 s | 211 s | **361 s** |
| API: every changed row | 163 s (derived) | 231 s (derived) | about 380 s (derived) |
| Page loaded | 211 s | 211 s | **376 s** |
| Page reached inside an open visit | 271 s | 271 s | **436 s** |

- **Steady running holds for scores** on every path, with at least 29 s to spare at the
  slowest. Postings are at the bound ([section 2](#2-requirements-against-evidence)).
- **A restart does not hold.** The measurement restarted the watcher on purpose. The first
  write came 3 min 12 s after the restart was asked: a rebuild (66 to 84 s across the
  measurement's five starts), then the cycles to catch up. The 9 scores whose writes the
  restart cut off reached the API after up to 361 s, 61 s over; the page paths miss by up
  to 136 s. The owner accepted this lateness on Fri 2026-12-25: it comes once per restart.
  How often restarts come is item 1 of
  [the overview's list](2026-12-17-server-on-cloudflare-overview.md#what-is-left-riskiest-first).

**Week 1**, the first Saturday (derived, not end to end): the measurement's watcher ran 13
scores at real pace and recorded when each score's rows were committed; when a client or a
visitor sees them is derived from the delays the faster-paced stretch before it measured.

| Path | Median | Slowest of 13 |
|---|---|---|
| API: the score's own rows | 150 s | 200 s |
| API: every changed row | 182 s | 240 s; about 280 s when two scored cycles' sends queue |
| Page loaded | 171 s | 230 s |
| Page reached inside an open visit | 231 s | 290 s |

### b. Page speed

Season-file ship 2 moved the pages to the season figures files on Thu 12-24 15:27 PT. The
page comparison before it timed the new pages against production's in a real browser over
fake copies of the site, 21 runs on a phone. Until season-file ship 3 the differences are
−4 to +10 ms at the median, within the harness's own noise. After season-file ship 3, event
pages are +11 to +20 ms and the move from a match page to its event page +22 ms, caused by
the one extra small request; every page and case compared stayed within its limit (measured
locally).

### c. API latency

The figures are in [section 2](#2-requirements-against-evidence). While the match-day
watcher sent rows in the container, the rehearsal's API Worker answered ordinary requests
within 0.24 s and 1,000-row pages within 0.40 s at the 99th percentile, with none refused or
failed (measured in a container).

## 6. Week 1

**What drives it.** In the first week of a season every score moves the season's
averages, so every team's starting rating moves, and with it about 17,600 rows and 388
files a score (measured locally). The match-day watcher sends a score's own rows first, so a score
reaches the API before the other rows.

**What is shown.** Week 1's figures are derived: the slowest of 13 scores reaches a page
inside an open visit after 290 s, 10 s inside the 5-minute requirement
([5a](#a-lateness)). The measurement stopped before week 1's real-pace stretch could be
watched end to end, because the nightly pass asked TBA for team media that the match-day
rehearsal's recording lacks. A week-1 measurement end to end needs that recording first.

**What would add margin**, if week 1 end to end comes close to 300 s:

| Option | Saves | Costs |
|---|---|---|
| The API Worker's cache bound from 30 s to 5 s | Up to 25 s to the API | The fault in [section 7](#7-the-api-workers-cache-bound-after-a-publish) fixed first |
| Pages keeping their copies 30 s instead of 60 s | Up to 30 s inside an open visit | Not built; in [the backlog](../backlog.md) |

**The path to week 1 of 2027.** The writer switch, in the offseason; the whole-day real
rehearsal before the first events (about the end of February 2027); then weeks 1 and 2 of
2027 on the match-day watcher, with Google and the way back to the tick kept until they
have passed. The dates are in the overview's gates.

## 7. The API Worker's cache bound after a publish

**What it is.** Cloudflare's cache keeps the API Worker's answers. After a publish, an
identical request can still get the answer cached before it, for as long as the cache bound
allows. Each copy of the API Worker reads the number of the publish in force again, in the
background, once its copy of the number is 5 s old, and waits for a new reading only once
it is older than the cache bound. The cache bound counts inside the 5-minute requirement.

**What the code does today: 30 s.** The server design, approved Thu 2026-12-17, said 5 s.
At 5 s, a burst of identical requests after a publish waited for the new number behind
other clients' reads in the row store, which broke the 2 s line for ordinary requests ([the burst findings](2026-12-17-server-on-cloudflare-burst-findings.md), fault B). The
code holds 30 s since Sun 2026-12-20, so a cached answer never waits, and the design as
shipped on Fri 12-25 states 30 s. On Fri 12-25 the synthetic test met one answer from before
a publish 9 s after the publish's commit: within 30 s, as designed. Every lateness figure in
[5a](#a-lateness) includes the 30 s.

| Option | Cost | What a client sees |
|---|---|---|
| **(a) Keep 30 s** | None | Up to 30 s after a publish, a repeated request may get the previous answer. A change reaches the API up to 25 s later than at 5 s; the slowest steady figure to the API is 211 s |
| (b) 5 s, with the burst fault fixed first | A change to how the API Worker reads the publish number, so that a waiting reading never holds a cached answer; how is not worked out. Then the synthetic test and a ship | The previous answer for at most 5 s; changes up to 25 s sooner. If the fix falls short, a burst after a publish waits seconds again, over the 2 s line |

**Decided: (a), 30 s, for the initial release.** The reasons: on the API path, which is the only path the cache bound touches,
steady running reaches the API within 211 s, 89 s inside the 5-minute requirement. The one
measured miss, across a restart, is 61 s over on that path, more than option (b) would save.
And 5 s brings back a fault that broke the latency requirement. In week 1, the derived
280 s for every row when two sends queue is within 25 s of the requirement, but it is
derived; the choice is to be revisited if week 1, measured end to end, confirms a figure that close.

**Not known:** how the burst fault would be fixed; how much of each measured lateness the
cache added (anywhere from 0 to 30 s); how often real clients repeat a request within 30 s
of a publish.

## 8. What the figures do not show

The unknowns that bear on the writer switch (a hand-over between two watchers, how long a
container may run, the copy from Google's storage, the deleted container that kept running)
are items 1, 3 and 4 of [the overview's list](2026-12-17-server-on-cloudflare-overview.md#what-is-left-riskiest-first).
Three more limit the figures on this page:

- **The fast kind of Cloudflare host.** Cloudflare places each container on a host of one
  of two kinds, which earlier runs showed differ about twofold in speed. All five starts of
  the measurement behaved as one kind, taken as the slow one, so the figures are the slower
  case; the fast kind was not seen.
- **A whole day**: host restarts, memory growth past 2 hours, the slow stretches. The
  whole-day real rehearsal shows them.
- **Real match-day traffic**: none has been recorded; the first events of 2027 are the
  first.

## 9. What changed since Thu 2026-12-24

- **Lateness is measured, not scaled.** The page of Thu 12-24 scaled local seconds by 1.25
  to 3 times. The short container measurement replaced those figures for weeks 2 to 8. At
  the median they came close to the lower scaling (151 s against 146 s to the API), though
  the container computed about 8 times slower than the local machine; pages were slower
  than scaled (211 s against 127 s loaded), for reasons the findings do not break down.
  Week 1 stays derived.
- **A restart was measured over the requirement**; the page of Thu 12-24 counted a restart
  as a 140 s gap only.
- **The API cutover was made** on Fri 12-25 about 17:03 PT, and 1,000-row pages are now
  shown within their bound; the only three timed before, on Wed 12-23, had taken 7.7 to
  7.8 s.
- **The owner's decisions of Thu 12-24** are folded into the text: the writer switch in the
  offseason, before the whole-day real rehearsal; season-file ship 2 shipped; the short
  container measurement run; 2 processors and 6 GiB; pages join only matching files; the
  dropped offseason event's file taken out of the index at the trailing season's window
  close and deleted by Wed 2026-12-30. Those were the page's open choices on Thu 12-24.
- **The owner's decisions since Fri 12-25** are folded in too: the lateness across a restart
  accepted (Fri 12-25); the writer switch no longer waits for season-file ship 3 (Fri 12-25);
  the cache bound kept at 30 s for the initial release, so section 7 is no longer an open
  choice.
- **The cost's low end rises** from the $248 a year this page gave on Thu 12-24 to $321,
  because the container is 6 GiB at every point and the writer switch's additions are
  counted. The year was $248 to $477 and is $321 to $484.
- **Pages keeping their copies 30 s** is no longer part of the writer switch; it is in the
  backlog, and the figures count today's 60 s.
- **A faster row send** left the week-1 options: week 1's large sends reached the row
  store at 478 to 824 rows a second (measured in a container), near the 800 that option
  would have brought.

# The mirror's move to Cloudflare: overview

State as of Fri 2026-12-25 21:00 PT. This page is the front door: where production is now,
what shipped, what is left in order of risk, the dated gates, and a map of the other
documents. Read after: nothing.

## In short

- **The public API is answered at Cloudflare.** Since the API cutover, Fri 2026-12-25 about
  17:03 PT, the API Worker answers both API addresses from the row store. In its first hour
  real clients got ordinary answers within 1.2 s and 1,000-row pages within 0.58 s at the
  99th percentile, with no server error and nobody refused.
- **The data is still written at Google**, by the tick. Everything for the writer switch is
  in production, switched off, since the preparation ship of Fri 12-25 18:46 PT.
- **Five minutes behind The Blue Alliance holds in steady running and fails across a
  restart** of the match-day watcher, as the short container measurement showed. Week 1 is
  derived to hold, not measured end to end.
- **Cost: $27 to $40 a month, $32 at the middle** (estimated), under the $50 figure.
- **Next**: the writer switch, on a day without play after Fri 2027-01-01 20:14 PT at the
  earliest; then the whole-day real rehearsal before the first events; Google deleted only
  after two real weeks of 2027 and the owner's yes.
- **For the owner**: one choice, the API Worker's cache bound after a publish; rotating the
  old Cloudflare token; later, the yes to delete the Google project.

## Terms

- **TBA**: The Blue Alliance, the source of every schedule, team list and score.
- **The server**: production's service at Google.
- **The tick**: the pipeline that runs on the server every five minutes, asks TBA what
  changed, computes, and writes the data.
- **Prepared files**: the static files the site's pages read, in Cloudflare's R2 storage.
- **The row store**: the database at Cloudflare that holds every row the API can answer.
- **The API Worker**: the Cloudflare program that answers the public API from the row store.
- **The routing switch**: the setting that says whether the server or the API Worker
  answers the API addresses. **The API cutover** moved it to the API Worker.
- **The match-day watcher**: the process built to replace the tick. In a Cloudflare
  container it asks TBA every 30 s, computes, and writes only what changed. **The starter**
  is the small Cloudflare program that starts it and lets one watcher write at a time.
- **The writer switch**: production's data written by the match-day watcher instead of the
  tick. One setting declares it; the ship carries it out step by step, and puts the tick back
  in the same ship if a step fails. **The way back** returns production to the tick while
  Google exists.
- **The preparation ship**: the release that put everything for the writer switch into
  production, switched off.
- **Season-file ships 1, 2 and 3**: the three releases that move season-wide figures (ranks,
  percentiles, normalised EPA) out of event and team files into files of their own: writers
  first, then pages, then the old copies dropped. **The matching-files ship** made pages
  join an event file only with the season figures file of the same publish.
- **The trailing season's window close**: the tick's retirement of the previous season
  (2026) once its window ends, writing it as a past season.
- **The short container measurement**: the match-day watcher run in a Cloudflare container
  over two recorded match days, Thu 12-24 22:51 PT to Fri 12-25 05:02 PT.
- **The whole-day real rehearsal**: a recorded Saturday replayed whole through the
  match-day watcher in a Cloudflare container, about 10 hours.
- **The synthetic test**: the project's run of several thousand unusual requests against
  the API, comparing the server's and the API Worker's answers.
- **The failure check**: the mirror's own record of what is failing now, read by the uptime
  monitor.

## Where production is now

```mermaid
flowchart TB
  T["TBA"] --> K["Tick at Google"]
  K -->|"changed files"| F[("Prepared files in R2")]
  K -->|"changed rows"| R[("Row store")]
  R --> A["API Worker"]
  A --> C["API clients"]
  A -->|"failure check, info"| K
  F --> P["Pages in browsers"]
```

- **API clients** reach the API Worker at both addresses. It passes only the failure check
  and the status page through to the server.
- **Visitors** see no change: pages read prepared files, written by the tick every five
  minutes when something changed.
- **Heavy clients** are limited: 4 requests in flight and 600 a minute a client; past that a
  request waits up to 30 s, then is refused with 429. In the first hour one client waited,
  0.10 s in all.
- **What API clients may notice**: rows that tie on the sort value come in a stable order
  (the server's changed between reads); an absurdly large number in a path answers 404, not
  500; a trailing-slash redirect names the public address; the paths only the pipeline uses
  answer 404.
- **The match-day watcher** runs only in the rehearsal. Its production image is built and
  checked by every ship.

## What shipped

| When (Pacific) | Release | What went live |
|---|---|---|
| Thu 2026-12-17 | `cf1bc878`, `5ab62b93` | The row store, filled; every real request copied to the API Worker and compared |
| Mon 2026-12-21 14:41 | | The limits on heavy clients act |
| Thu 2026-12-24 01:23 | `a50831e6` | Season-file ship 1: season figures files written; 23 past seasons filled |
| Thu 2026-12-24 15:27 | `bbcd0dc2` | Season-file ship 2: pages read the season figures files |
| Fri 2026-12-25 13:02 | `79384c70` | Every list read of the server given a stated order |
| Fri 2026-12-25 about 17:03 | `975acac8` | **The API cutover** |
| Fri 2026-12-25 18:46 | `b418f3c4` | **The preparation ship**: the writer switch's steps, the match-day watcher's production image, the starter, the nightly pass, all switched off |
| Fri 2026-12-25 20:13 | `6e0356c3` | **The matching-files ship**, with the log line that counts visitors' waits for a matching pair |

**What the API cutover took on its day:**

- **A stated order for every list.** The server's list reads had no stated order. With more
  than one thread its order was an accident, and the synthetic test found seven pages that
  differed from the API Worker's. Every list read now has the row store's order.
- **The synthetic test's publish check corrected.** It read the publish number every 2 s
  and missed a half-second publish; it now reads every 0.25 s and judges a read after a
  publish against the cache bound of 30 s.
- **A stale test catalogue.** A team in the synthetic test's catalogue was gone from the
  teams table; the catalogue was made again, and a run now checks it against production
  before it starts.

The short container measurement cost about $5.00 at list prices and left production
untouched. Each of the four ships of Fri 12-25 ended `ship: ok`.

## What is left, riskiest first

1. **A restart of the match-day watcher puts changes over five minutes.** Measured across a
   deliberate restart: 361 s to the API, 376 s to a page loaded, 436 s to a page inside an
   open visit. Risky because it is the one measured miss of the requirement, it recurs: every
   ship after the writer switch replaces the watcher, by a hand-over never yet seen, and
   Cloudflare restarts hosts at a rate not known; no remedy is designed.
   [Figures](2026-12-24-match-day-architecture.md#a-lateness).
2. **Week 1 is not measured end to end.** Derived from its parts, the slowest score reaches
   a page inside an open visit after 290 s, 10 s inside the bound. Risky because the margin
   is small, the first real week 1 is in production, and the next measurement first needs
   the rehearsal's recording of team media, whose absence stopped this one.
3. **Four observations before the writer switch are not made**: how long a container may
   run (the nightly pass failed after 165 s on the missing recording; a past-season run was
   not asked); a hand-over between two watchers; how long the copy from Google's storage
   takes at the writer switch, which is how long production has no writer; and the
   starter's conditional write. Risky because the writer switch depends on each and no test
   inside the container reaches them.
4. **A deleted container kept running** for 10.5 and 15 minutes after its starter and
   application were deleted, cycling and billed. Risky because the way back and the
   removal of a starter assume that a deleted container stops; why it did not is not known.
5. **Two API Worker faults have no known cause**: one request answered 500 after the row
   store's connection was lost (once in about 26,000, Thu 12-24), and 1,000-row pages of
   7.7 s while reaching a client's queue (Wed 12-23). Risky because a real client can now
   meet either; neither recurred in the first hour.
6. **The writer switch itself.** The switch's steps (the copy from Google's storage, the
   server refusing writes, the starter started) have never run against production; a failed
   step puts the tick back in the same ship, and Google stays as the way back. Gated by
   items 3, 8 and 9 and the API cutover's 24 hours.
7. **The whole-day real rehearsal**, before the first events. Risky in resources: about 10
   hours with no ship while it runs, about $7 to $9 at list prices, and the recording gap of
   item 2 fixed first. It is the only test of a whole day: host restarts, memory past
   2 hours, the slow stretches.
8. **Season-file ship 3**, an ordinary ship. Its check requires each live season's figures
   file to name every event file's digest, written by the current season's next publish.
   Little risk; a second page comparison before it was recommended and is not among its
   conditions.
9. **The trailing season's window close**, done by the tick by itself. It writes 2026 as a
   past season and unnames the dropped offseason event's file, deleted by Wed 2026-12-30.
   Little risk; if it fails, the writer switch waits.
10. **The API Worker answering the failure check and the status page**, so the server is no
    longer needed for them. A build of known shape, after the writer switch.
11. **Stopping the build at Google, then deleting the project.** After the whole-day real
    rehearsal and weeks 1 and 2 of 2027 on the match-day watcher, Google is left idle for
    7 days, then deleted on the owner's yes. Little risk in feasibility; it cannot be undone.

Also open: the API cutover's readings at 24 and 72 hours, with a comparison of answers once
a day; the whole test suite takes 13 to 14 minutes, against a target of a few.

## The dated gates

| When (Pacific) | Gate | What it allows |
|---|---|---|
| Sat 2026-12-26 about 17:03 | The API cutover in force 24 hours, through a daily sweep, latency within bounds, no rows owed | The writer switch (one of its gates) |
| Mon 2026-12-28, first tick after 00:00 | The trailing season's window close | The writer switch (one of its gates) |
| Mon 2026-12-28 about 17:03 | The API cutover's 72-hour reading | The API cutover's observation ends |
| Fri 2027-01-01 20:14, at the earliest | Season-file ship 3: 7 days after season-file ship 2 and the matching-files ship | The writer switch, which refuses to start before it |
| A day without play, after all of the above and item 3 | The writer switch | The match-day watcher writes production |
| Before kickoff, Sat 2027-01-09 | The API Worker answers the failure check (planned; its design gives it no date) | The server needed for nothing a client reaches |
| About the end of February 2027 | The whole-day real rehearsal | The first events of 2027 on the match-day watcher |
| After weeks 1 and 2 of 2027, then 7 idle days | Stopping the build at Google; the owner's yes | Deleting the Google project |

## For the owner

- **The cache bound**: keep 30 s, or go to 5 s once its burst fault is fixed. Written up
  with figures and a recommendation in
  [the architecture page, section 7](2026-12-24-match-day-architecture.md#7-the-open-choice-the-api-workers-cache-bound-after-a-publish).
- **The old Cloudflare token** of the legacy account (the Cloudflare account that holds the
  mirror's former domain and its API address) still needs rotating: a new token with the old
  one's permissions under the same name, then the old one revoked.
- **Google's bill**: the project's December spend reached its $25 alert (alerts only, no
  cap), mostly from the rehearsal's stand-ins at Google.
- **Deleting the Google project** waits for the owner's yes, asked once its conditions hold.

## Document map

| Document | Read after | Explains |
|---|---|---|
| This page | nothing | Where production is, what shipped, what is left in order of risk, the dated gates, the owner's items |
| [The match-day architecture](2026-12-24-match-day-architecture.md), with [its details](2026-12-24-match-day-architecture-details.md) | this page | The architecture against the six requirements; measured lateness; cost; week 1; the cache-bound choice |
| [The watcher-in-production design](https://github.com/chondl/statbotics/blob/cph-staging/docs/superpowers/specs/2026-12-24-watcher-in-production-design.md) | this page | How the writer switch runs, the way back, the ships in time, the order to retire Google |
| [The server design](../specs/2026-12-16-server-on-cloudflare-design.md) | this page | The API Worker, the row store, the cache and the limits as designed |
| [The plan](2026-12-17-server-on-cloudflare-plan.md) | the server design | How the API's move was built; the seventeen conditions before the API cutover |
| [The progress file](2026-12-17-server-on-cloudflare-progress.md) | this page | Every ship and measurement with its evidence |
| [Operating it](https://github.com/chondl/statbotics/blob/cph-staging/docs/superpowers/rig/deploy/DEPLOY.md) | the plan | The routing switch, the season-file ships, the writer switch, the rehearsal |
| [The synthetic test](2026-12-17-server-on-cloudflare-synthetic-test.md) | this page | What it asks and what passing means |
| [The burst findings](2026-12-17-server-on-cloudflare-burst-findings.md) | this page | Bursts, their causes, the fixes, the burst fault behind the cache bound |
| [The live differences](2026-12-17-server-on-cloudflare-live-differences.md) | this page | Each kind of difference between the server's and the API Worker's answers |
| [The whole-table sorts](2026-12-17-server-on-cloudflare-whole-table-sorts.md) | the burst findings | Sorts that read a whole table, and their options |
| [The interfaces](2026-12-17-server-on-cloudflare-interfaces.md) | the plan | The fixed agreements between the parts |
| [The rehearsal page](2026-12-17-server-on-cloudflare-match-day-rehearsal.md) | this page | The match-day rehearsal and its pass rules |
| [The backlog](../backlog.md) | this page | Ideas recorded and not designed, pages' 30 s copies among them |
| Background, figures superseded by the architecture page: [the staying-current page](2026-12-17-server-on-cloudflare-staying-current.md), [the five-minutes page](2026-12-22-api-five-minutes-behind.md), [the status page](2026-12-23-match-day-watcher-status.md), [the alternatives page](2026-12-23-match-day-alternatives.md) | this page | Why the tick cannot keep within five minutes, and the alternatives looked at |
| Seven review documents: [plan](2026-12-17-server-on-cloudflare-plan-review.md), [phase 1](2026-12-17-server-on-cloudflare-phase-1-review.md), [changed rows](2026-12-17-server-on-cloudflare-changed-rows-review.md), [phase 2](2026-12-17-server-on-cloudflare-phase-2-review.md), [phase 3 plan](2026-12-17-server-on-cloudflare-phase-3-plan-review.md), [phase 3](2026-12-17-server-on-cloudflare-phase-3-review.md), [after the preparatory ship](2026-12-17-server-on-cloudflare-after-prep-review.md) | the plan | Each review's findings and what was done |

## What changed since Wed 2026-12-23

- The page is rewritten as the single overview of the move, after the owner's direction of
  Thu 12-24: the writer switch in the offseason and Google retired after it.
- The API cutover was made; the match-day watcher is in production, switched off.
- The match-day watcher's lateness is measured in a Cloudflare container; the cost is
  restated at $27 to $40 a month from $39 to $68.
- The server design's last three phases (the pipeline moved to Cloudflare, its schedule
  and clean-up, Google removed) are replaced by the writer switch and the retirement of
  Google.
- The decisions and choices listed on the earlier version are settled and folded into the
  pages that own them.

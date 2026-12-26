# The mirror's move to Cloudflare: overview

**Start with [the one page on the writer switch](2026-12-26-watcher-switch-one-page.md)**: what
changes, where it stands, what the owner will notice and what is still open, as of Sat
2026-12-26 11:30 PT. The rest of this page is the detail behind it.

State as of Fri 2026-12-25 21:00 PT; the owner's decisions since are folded in as of Sat
2026-12-26 11:30 PT. This page is the front door: the requirements, where
production is now, what shipped, what is left in order of risk, the dated gates, and a map
of the other documents. Read after: nothing.

## The requirements

The owner's six requirements for the mirror, against which every figure here is judged:

1. **API latency**: ordinary requests within 2 s and pages of 1,000 rows within 5 s, at the
   99th percentile; answers the same as upstream Statbotics.
2. **Pages read static files only**, and get no slower.
3. **Data at most 5 minutes behind The Blue Alliance**, in the API and in pages.
4. **About $50 a month or less**, averaged over a year.
5. **On Cloudflare**, with Google dropped.
6. **Upcoming events' team lists and schedules appear promptly**, judged here against the
   same 5 minutes.

## Terms

- **TBA**: The Blue Alliance, the source of every schedule, team list and score.
- **The server**: production's service at Google. **The server's status page** (`/info`)
  says which release runs and what is failing.
- **The tick**: the pipeline that runs on the server every five minutes, asks TBA what
  changed, computes, and writes the data. **A publish** is one round of writing new data;
  each publish has a number, which the API Worker reads to know which answers are current.
  **The cache bound** is how long after a publish the API Worker may still serve an answer
  cached before it; **its burst fault** is a slowdown of bursts of requests that a shorter
  cache bound brought on.
- **Prepared files**: the static files the site's pages read, in Cloudflare's R2 storage.
- **The row store**: the database at Cloudflare that holds every row the API can answer.
- **The API Worker**: the Cloudflare program that answers the public API from the row store.
- **The routing switch**: the setting that says whether the server or the API Worker
  answers the API addresses. **The API cutover** moved it to the API Worker.
- **The daily sweep**: the server's nightly job that rechecks one past season against TBA.
- **Week 1** is the first week of a season's events, when every
  score moves every team's rating; **weeks 2 to 8** are the rest of the season.
- **The match-day watcher** (**the watcher** for short): the process built to replace the
  tick. In a Cloudflare container it runs a cycle every 30 s, or at once when a cycle took
  longer: it asks TBA, computes, and writes only what changed. **The starter**
  is the small Cloudflare program that starts it and lets one watcher write at a time.
  **The nightly pass** recomputes each live season every night in a separate container and
  compares it with what was published. **A past-season run** is a one-off container that
  recomputes one past season.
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
- **The trailing season's window close**: the previous season (2026) stays live until Mon
  2026-12-28 00:00 PT; the first tick after then writes it as a past season.
- **The match-day rehearsal**: the project's re-run of a recorded match day on resources of
  its own, never production's, with stand-ins at Google playing TBA and the clients.
- **The short container measurement**: the match-day rehearsal run with the match-day
  watcher in a Cloudflare container over two stretches of recorded match days (the first
  Saturday of week 1, and the densest half hour of a busy Saturday), Thu 12-24 22:51 PT to
  Fri 12-25 05:02 PT.
- **The whole-day real rehearsal**: the match-day rehearsal over a whole recorded Saturday
  through the match-day watcher in a Cloudflare container, about 10 hours. It has not run.
- **A page loaded** is a page opened afresh; **a page inside an open visit** is clicked to
  from a page already open, which keeps its own copies for up to 60 s.
- **The synthetic test**: the project's run of several thousand unusual requests against
  the API, comparing the server's and the API Worker's answers.
- **The failure check**: the mirror's own record of what is failing now, read by the uptime
  monitor.

## In short

- **The public API is answered at Cloudflare.** Since the API cutover, Fri 2026-12-25 about
  17:03 PT, the API Worker answers both API addresses from the row store. In its first hour
  real clients got ordinary answers within 1.2 s and 1,000-row pages within 0.58 s at the
  99th percentile, with no server error and nobody refused.
- **The data is still written at Google**, by the tick. Everything for the writer switch is
  in production, switched off, since the preparation ship of Fri 12-25 18:46 PT.
- **Scores stay within 5 minutes in steady running and not across a restart** of the
  match-day watcher, as the short container measurement showed. Postings of team lists and
  schedules reached a loaded page after 301 s at the slowest, at the bound, and would pass
  it inside an open visit. Week 1 is
  derived to hold, not measured end to end.
- **Cost: $27 to $40 a month, $32 at the middle** (estimated), under $50.
- **Next**: the writer switch, on a day without play once its gates pass, planned for Sat
  2026-12-26 about 17:03 PT; it waits neither for season-file ship 3 nor for the trailing
  season's window close (the owner's decision of Fri 2026-12-25). Then the whole-day real
  rehearsal before the first events; Google deleted only after two real weeks of 2027 and
  the owner's yes.
- **For the owner**: rotating the legacy account's Cloudflare token; later, the yes to
  delete the Google project. No choice is open.

## Where production is now

```mermaid
flowchart TB
  T["TBA"] --> K["Server at Google,<br/>running the tick"]
  K -->|"changed files"| F[("Prepared files in R2")]
  K -->|"changed rows"| R[("Row store")]
  R --> A["API Worker"]
  A --> C["API clients"]
  A -->|"failure check,<br/>status page"| K
  F --> P["Pages in browsers"]
```

- **API clients** reach the API Worker at both addresses. It passes only the failure check
  and the server's status page through to the server.
- **Visitors** see no change: pages read prepared files, written by the tick every five
  minutes when something changed.
- **Heavy clients** are limited: 4 requests in flight and 600 a minute a client; past that a
  request waits up to 30 s, then is refused with 429. In the first hour one client waited,
  0.10 s in all.
- **What API clients may notice**: rows that tie on the sort value come in a stable order
  (the server's changed between reads); an absurdly large number in a path answers 404, not
  500; a trailing-slash redirect names the public address; the paths only the pipeline uses
  answer 404.
- **The match-day watcher** runs only in the match-day rehearsal. Its production image is
  built and checked by every ship.

## What shipped

| When (Pacific) | What went live |
|---|---|
| Thu 2026-12-17 | The row store, filled; every real request copied to the API Worker and compared |
| Mon 2026-12-21 14:41 | The limits on heavy clients act |
| Thu 2026-12-24 01:23 | Season-file ship 1: season figures files written; 23 past seasons filled |
| Thu 2026-12-24 15:27 | Season-file ship 2: pages read the season figures files |
| Fri 2026-12-25 13:02 | Every list read of the server given a stated order |
| Fri 2026-12-25 about 17:03 | **The API cutover** |
| Fri 2026-12-25 18:46 | **The preparation ship**: the writer switch's steps, the match-day watcher's production image, the starter, the nightly pass, all switched off |
| Fri 2026-12-25 20:13 | **The matching-files ship**, with a log line that counts visitors' waits for a matching pair |

**What the API cutover took on its day.** The server's list reads had no stated order; with
more than one thread its order was an accident, and the synthetic test found seven pages
that differed from the API Worker's. Every list read now has the row store's order. Two
faults of the synthetic test itself were also fixed, and it then passed.

Each of the four ships of Fri 12-25 ended `ship: ok`. The short container measurement cost
about $5.00 at list prices and left production untouched.

## What is left, riskiest first

1. **A restart of the match-day watcher puts changes over 5 minutes.** Measured across a
   deliberate restart: 361 s to the API, 376 s to a page loaded, 436 s to a page inside an
   open visit. Risky because it is the one measured miss of requirement 3 and it recurs:
   every ship after the writer switch replaces the watcher, by a hand-over between two
   watchers never yet seen, and Cloudflare restarts hosts at a rate not known. The owner
   accepted this lateness on Fri 2026-12-25: it comes once per restart, and restarts are
   counted in weeks 1 and 2 of 2027. [Figures](2026-12-24-match-day-architecture.md#a-lateness).
2. **Week 1 is not measured end to end.** Derived from its parts, the slowest score reaches
   a page inside an open visit after 290 s, 10 s inside the bound. Risky because the margin
   is small, the first real week 1 is in production, and the next measurement first needs
   the match-day rehearsal's recording of TBA's team media, whose absence stopped this one.
3. **Three of the four observations the writer switch's design requires are not made in
   full** (the fourth, that the production image starts and reaches a ready watcher, was
   seen): how long a container may run (the nightly pass failed after 165 s on the missing
   recording, and a past-season run of 2025 was not asked); several containers at once
   (a watcher and a nightly pass ran together, but no hand-over between two watchers and no
   past-season run); and how long the copy of production's state from Google's storage
   takes at the writer switch, which is how long production has no writer. Risky because
   the writer switch depends on each and no test inside the container reaches them. Beside
   them, the starter's conditional write of its list of requests (a write that succeeds only
   if nobody wrote since it read) has never been exercised. Each outcome is tabled in
   [the architecture page's details](2026-12-24-match-day-architecture-details.md#8-what-the-figures-do-not-show).
4. **A deleted container kept running** for 10.5 and 15 minutes after its starter and
   application were deleted, cycling and billed. Risky because the way back assumes that a
   deleted container stops; why it did not is not known.
5. **Two API Worker faults have no known cause**: one request answered 500 after the row
   store's connection was lost (once in about 26,000 copies of real requests that day, Thu
   12-24), and three 1,000-row pages of 7.7 to 7.8 s while reaching a client's queue (Wed 12-23). Risky because a
   real client can now meet either; neither recurred in the first hour.
6. **The writer switch itself.** Its steps (the copy from Google's storage, the server
   refusing writes, the starter started) have never run against production. A failed step
   puts the tick back in the same ship, and Google stays as the way back. Gated by item 3
   and the API cutover's first 24 hours; not by items 8 and 9 (the owner's decision of Fri
   2026-12-25).
7. **The whole-day real rehearsal**, before the first events. Risky in resources: about 10
   hours with no ship while it runs, about $7 to $9 at list prices, and the recording gap of
   item 2 fixed first. It is the only test of a whole day: host restarts, memory past
   2 hours, the slow stretches.
8. **Season-file ship 3**, an ordinary ship. Its check requires that each live season's
   figures file name the exact version of every event file of the season, which the
   current season's next publish writes. Little risk. A second page comparison before it
   was recommended on Thu 12-24 and is not among its conditions: a gap for the agents, not
   a choice for the owner.
9. **The trailing season's window close**, done by whichever writes production at that
   moment: the match-day watcher, through a past-season run, when the writer switch comes
   first. It writes 2026 as a past season and takes the file of a dropped offseason event
   (`2026mnbt2`) out of the site's index (the tick's jobs then delete it by Wed 2026-12-30;
   under the watcher it is kept, unnamed, until Google is no longer deployed). Little risk.
10. **The API Worker answering the failure check and the server's status page**, so the
    server is no longer needed for them. A build of known shape, after the writer switch.
11. **Stopping the deploys to Google, then deleting the project.** After the whole-day real
    rehearsal and weeks 1 and 2 of 2027 on the match-day watcher, Google is left idle for
    7 days, then deleted on the owner's yes. Little risk in feasibility; it cannot be undone.

Also open: the API cutover's readings at 24 and 72 hours, with a comparison of answers once
a day; the whole test suite takes 13 to 14 minutes, against a target of a few.

## The dated gates

| When (Pacific) | Gate | What it allows |
|---|---|---|
| Sat 2026-12-26 about 17:03 | The API cutover in force 24 hours, through one daily sweep, latency within bounds, no rows left unsent | The writer switch (one of its gates) |
| A day without play after the row above and item 3, planned for Sat 2026-12-26 about 17:03 | The writer switch | The match-day watcher writes production |
| Mon 2026-12-28 00:00 | The trailing season's window close, by the writer of the moment | 2026 written as a past season |
| Mon 2026-12-28 about 17:03 | The API cutover's 72-hour reading | The API cutover's observation ends |
| Fri 2027-01-01 20:14, at the earliest | Season-file ship 3: 7 days after season-file ship 2 and the matching-files ship | The old copies of season-wide figures dropped; the writer switch does not wait for it |
| Before kickoff, Sat 2027-01-09 | The API Worker answers the failure check (planned; the writer switch's design gives it no date) | The server needed for nothing a client reaches |
| About the end of February 2027 | The whole-day real rehearsal | The first events of 2027 on the match-day watcher |
| After weeks 1 and 2 of 2027, then 7 idle days | Stopping the deploys to Google; the owner's yes | Deleting the Google project |

## For the owner

- **Decided, no longer open**: the cache bound stays 30 s for the initial release
  ([the architecture page, section 7](2026-12-24-match-day-architecture.md#7-the-api-workers-cache-bound-after-a-publish));
  on the way back, a starter that does not confirm it stood down is removed after 5 minutes
  and the tick put back; a normalised EPA may now and then differ from upstream's in its last
  shown digit, in exchange for the same values on every machine. The last two are written up
  in [the watcher-in-production design](https://github.com/chondl/statbotics/blob/cph-staging/docs/superpowers/specs/2026-12-24-watcher-in-production-design.md).
- **The legacy account's Cloudflare token** (the account that holds the mirror's former
  domain and its API address) is due to be replaced: a new token with the old one's
  permissions under the same name, then the old one revoked. It is the owner's step because
  tokens are created in Cloudflare's dashboard and stored in the Mac's Keychain; why it is
  due is not recorded in these documents.
- **Google's bill**, for information: the project's December spend reached its $25 alert
  (an alert only, no cap), mostly from the match-day rehearsal's stand-ins at Google. It
  continues, with each rehearsal run adding to it, until the project is deleted. Nothing is
  asked of the owner.
- **Deleting the Google project** waits for the owner's yes, asked once its conditions hold.

## Document map

| Document | Read after | Explains |
|---|---|---|
| [The one page on the writer switch](2026-12-26-watcher-switch-one-page.md) | nothing | The writer switch for the owner: what changes, where it stands, what the owner will notice, the decisions made, what is open |
| This page | nothing | The requirements, where production is, what shipped, what is left in order of risk, the dated gates, the owner's items |
| [The match-day architecture](2026-12-24-match-day-architecture.md), with [its details](2026-12-24-match-day-architecture-details.md) | this page | The architecture against the six requirements; measured lateness; cost; week 1; the cache bound, decided |
| [The watcher-in-production design](https://github.com/chondl/statbotics/blob/cph-staging/docs/superpowers/specs/2026-12-24-watcher-in-production-design.md) | this page | How the writer switch runs, its four observations, the way back, the ships in time, the order to retire Google |
| [The match-day watcher's design](https://github.com/chondl/statbotics/blob/cph-staging/docs/superpowers/specs/2026-12-23-match-day-watcher-design.md) | this page | The match-day watcher's cycle, the starter, the nightly pass, the calendar of asking |
| [The season-file design](https://github.com/chondl/statbotics/blob/cph-staging/docs/superpowers/specs/2026-12-23-season-file-design.md) | this page | Season figures files, the three season-file ships, matching files |
| [The server design](../specs/2026-12-16-server-on-cloudflare-design.md) | this page | The API Worker, the row store, the cache and the limits as designed |
| [The plan](2026-12-17-server-on-cloudflare-plan.md) | the server design | How the API's move was built; the seventeen conditions before the API cutover |
| [The progress file](2026-12-17-server-on-cloudflare-progress.md) | this page | Every ship and measurement with its evidence |
| [Operating it](https://github.com/chondl/statbotics/blob/cph-staging/docs/superpowers/rig/deploy/DEPLOY.md) | the plan | The routing switch, the season-file ships, the writer switch, the match-day rehearsal |
| [The synthetic test](2026-12-17-server-on-cloudflare-synthetic-test.md) | this page | What it asks and what passing means |
| [The burst findings](2026-12-17-server-on-cloudflare-burst-findings.md) | this page | Bursts, their causes, the fixes, the burst fault behind the cache bound |
| [The live differences](2026-12-17-server-on-cloudflare-live-differences.md) | this page | Each kind of difference between the server's and the API Worker's answers |
| [The whole-table sorts](2026-12-17-server-on-cloudflare-whole-table-sorts.md) | the burst findings | Sorts that read a whole table, and their options |
| [The interfaces](2026-12-17-server-on-cloudflare-interfaces.md) | the plan | The fixed agreements between the parts |
| [The rehearsal page](2026-12-17-server-on-cloudflare-match-day-rehearsal.md) | this page | The match-day rehearsal and its pass rules |
| [The backlog](../backlog.md) | this page | Ideas recorded and not designed, pages' 30 s copies among them |
| Background, figures superseded by the architecture page: [the staying-current page](2026-12-17-server-on-cloudflare-staying-current.md), [the five-minutes page](2026-12-22-api-five-minutes-behind.md), [the watcher's requirements and evidence of Wed 12-23](2026-12-23-match-day-watcher-status.md), [the alternatives page](2026-12-23-match-day-alternatives.md) | this page | Why the tick cannot keep within 5 minutes, and the alternatives looked at |
| Seven review documents: [plan](2026-12-17-server-on-cloudflare-plan-review.md), [phase 1](2026-12-17-server-on-cloudflare-phase-1-review.md), [changed rows](2026-12-17-server-on-cloudflare-changed-rows-review.md), [phase 2](2026-12-17-server-on-cloudflare-phase-2-review.md), [phase 3 plan](2026-12-17-server-on-cloudflare-phase-3-plan-review.md), [phase 3](2026-12-17-server-on-cloudflare-phase-3-review.md), [after the routing switch's first ship, Thu 12-17](2026-12-17-server-on-cloudflare-after-prep-review.md) | the plan | Each review's findings and what was done |

## What changed since Wed 2026-12-23

- The page is rewritten as the single overview of the move, after the owner's direction of
  Thu 12-24: the writer switch in the offseason and Google retired after it.
- The API cutover was made; the match-day watcher is in production, switched off.
- The match-day watcher's lateness is measured in a Cloudflare container.
- The cost is restated at $27 to $40 a month, from the $39 to $68 a month this page gave on
  Wed 12-23.
- The server design's last three phases (the pipeline moved to Cloudflare, its schedule
  and clean-up, Google removed) are replaced by the writer switch and the retirement of
  Google.
- The decisions and choices listed on the earlier version are settled and folded into the
  pages that own them.

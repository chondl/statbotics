# The mirror's server on Cloudflare: overview and where it stands

State as of Mon 2026-12-21 00:10 PT, after the measurements of the night of Sun 2026-12-20. This page is the whole of the work in one place: what
it is for, what is live, what the evidence says, what is left, and what waits on the
owner. The other documents of the work are detail behind it, listed in the last section.

## In short

The mirror's server runs at Google: one service that both computes the data (the
**pipeline**) and answers the public API. The work moves it to Cloudflare in six phases,
so that the API is fast and isolated from the pipeline, the cost stays under the budget,
and Google can be removed.

- **Phases 1 and 2 are live.** A new program at Cloudflare, the **API Worker**, holds a
  copy of every row the API can answer, is sent the rows that change, and was compared
  against the server on every real request for three days.
- **Phase 3's code is shipped but switched off.** One setting, the **routing switch**,
  decides whether the server or the API Worker answers clients. It still names the
  server. Changing it is the **cutover**, and it is the owner's call.
- **Nothing a client or a visitor can see has changed so far.**
- **The cutover is not yet ready.** Of its seventeen conditions, eleven are met and six
  are not. No wrong answer of the API Worker is known on **the live release** (the sixth
  ship, Sun 2026-12-20 03:42 PT). What is left is listed under "What stands between now
  and the cutover".
- **Phases 4 to 6 are [the watcher-in-production design](../specs/2026-12-24-watcher-in-production-design.md)'s
  ships** W1 to W3, G1 and G2; the writer switch (W2) is not the cutover.

## Terms

- **A publish** is one run of the pipeline that writes new data: after a scored match,
  after a change in teams, and once a day in **the daily sweep**, which re-reads every
  season at about 21:30 PT. Outside the competition season most days hold only the daily
  sweep.
- **The row store** is the database inside Cloudflare that the API Worker answers from.
- **The primary API address** and **the legacy API address** are the two public
  addresses of the API, one on the mirror's current domain and one kept on its former
  domain for clients that never moved. Each domain is in its own Cloudflare account:
  **the primary account** and **the legacy account**.
- **The test address** reaches the API Worker directly. Every measurement of the API
  Worker so far was taken there.
- **Equal under ties**: two answers hold the same rows and differ only in the order of
  rows that tie on the sort value.
- **The synthetic test** sends about 6,350 unusual requests to the server and to the API
  Worker and classifies every difference.
- **The failure check** is the mirror's own record of what is failing now. A ship fails
  on a failure recorded during it, not on one that stood before.

## What it is for

The requirements the owner set, and what the evidence says of each so far.

| Requirement | Evidence so far |
|---|---|
| An ordinary API request answers within 2 s at the 99th percentile, a 1,000-row page within 5 s | The synthetic test's paced requests, 99th percentile: ordinary 1.3 s, 1,000-row pages 1.5 s. Measured on the live release: ordinary 1.13 s, 1,000-row pages 1.25 s. One answer took 20.8 s, cause not known |
| A client that sends a burst does not slow other clients | Met in the measured bursts; the bursting client itself still passes 5 s in the heaviest case. Figures under "Bursts" below |
| Answers identical to upstream Statbotics, so no client changes code | About 51,000 real requests compared in the first 62 hours of the three days: none wrong. Seven differed on the first morning, explained below. After the cutover a client can meet the four intended differences of the next section |
| API reads stay fast while rows are written | In a replay (a past match day's publishes run again into a second, separate row store), during publishes, 99th percentile: single lookups 0.74 s, 1,000-row pages 0.94 s. The design's line for building a second row store was 1 s |
| Cost at most $50 a month, ideally less | Not yet measurable: Google is still running. With the watcher at 2 processors and 6 GiB the estimate is $27 to $40 a month averaged over a year, $32 at the middle ([the architecture page's §4](https://github.com/chondl/statbotics/blob/docs/soc-progress-6/docs/superpowers/plans/2026-12-24-match-day-architecture.md#4-likely-cost), with [the watcher-in-production design](../specs/2026-12-24-watcher-in-production-design.md#cost)'s additions); $46 at the high end if two processors are billed as the 8 GiB size |
| A way back at every step | Phases 1 and 2 changed nothing a client sees. The cutover is undone by setting the routing switch back and shipping; that has not been exercised. The writer switch is undone by the way back (`DATA_WRITER=tick` and a ship) until G2. G2 has none |

## What a client and a visitor will notice

**A visitor of the site: nothing.** Pages read prepared files, which this work does not
touch. Two page features call the API (the filtered match boards of the Records page and
the filtered Upcoming list of the Matches page); after the cutover the API Worker answers
them, with the same content.

**An API client, after the cutover:** the same addresses, the same answers. Four things
differ, each on purpose:

- Rows that tie on the sort value may come in a different order. The server itself
  changes that order from minute to minute, so its pages of a tied sort already overlap
  and drop rows; the API Worker's order is stable.
- A path holding an absurdly large number answers 404; the server answers 500 (a defect
  of the server).
- A redirect for a trailing slash names the public address over `https`; the server's
  names its own internal address over `http` (a defect of the server).
- The paths only the pipeline uses answer 404 at the public addresses. Three days of
  logs show no outside caller of them.

**Limits for heavy clients** exist in the API Worker: at most 4 requests in flight and
600 a minute for one client, the rest queued and, past a bound, refused. Today they only
record what they would have done. They act only after the owner has read that record.

## How it is put together

```mermaid
flowchart TB
    client["API clients, two page features"]
    switch{"Routing switch"}
    server["Server at Google<br/>pipeline and API"]
    worker["API Worker at Cloudflare"]
    store[("Row store")]
    files[("Prepared files")]
    pages["Site pages"]

    client --> switch
    switch -->|"now"| server
    switch -.->|"after the cutover"| worker
    worker --> store
    server -->|"changed rows after each publish"| store
    server -->|"copy of each answer, to compare"| worker
    server --> files
    pages --> files
```

- **The row store** holds every row the API can answer, 433,226 of them, each with its
  finished answer. The API Worker answers from it and from Cloudflare's cache.
- **After each publish** the pipeline sends the row store only the rows that changed.
  This happens after the prepared files are written and inside a fixed 15 seconds, so a
  page publish is never delayed by it. Rows that did not fit are **owed rows**, paid by
  the next runs; rows owed too long raise a failure.
- **The comparison** (phase 2): the server still answers every client, and a copy of
  each answer goes to the API Worker, which answers the same request itself and records
  any difference.

## The six phases

| Phase | What it does | State |
|---|---|---|
| 1 The row store, filled from Google | The row store exists, is filled, and is sent the rows each publish changes | Live since Thu 2026-12-17. Four of its verification steps (a second replay and tests of Cloudflare's cache) are not done |
| 2 Real requests compared | Every real answer is compared with the API Worker's | Live since Thu 2026-12-17 08:49 PT; the three days ended Sun 2026-12-20 08:49 PT |
| 3 The API answered by the API Worker | The cutover | Code in the live release, with the routing switch at the server. Cutover not made |
| 4 The pipeline moves to Cloudflare | The pipeline runs in a container at Cloudflare | Held |
| 5 The schedule, the cache clearing and the clean-up | The pipeline's schedule follows the event calendar, a publish clears Cloudflare's cached copies of the files it changed, and old files are removed | Held |
| 6 Google removed | The Google project is deleted; cannot be undone | Held; needs the owner's yes |

## What the evidence says

**The copy is right.** The first fill matched the server's tables on all 433,226 rows.
Of 2,451 hand-picked requests, 2,355 answer byte for byte the same and 96 are equal
under ties; none differs otherwise.

**Real traffic agrees.** In the first 62 hours of the three days, 33,576 answers at the
legacy API address were all equal. At the primary API address 17,599 were compared:
17,508 equal, 83 equal under ties, 6 differing and 1 whose data changed between the two
answers (the record's four counts add to one fewer than its total). The six are from the
first morning and are status and documentation pages that phase 2 did not yet serve. 563 distinct clients were seen. The whole three days are under "What stands between now and the cutover".

**The row store stayed current, but its sending had a defect.** These were offseason
days with few data changes, and each was sent. After phase 3's first ship, however,
40,293 rows had to be re-sent only because the release changed how rows are checked, not
because their content changed, and 62 runs in a row each spent their 15 seconds without
sending any. No answer was wrong meanwhile. The live release fixes this: its first daily sweep sent
its rows in 13.4 s and left none owed.

**The synthetic test found real defects, now fixed.** Its first run found three defects
of the API Worker (a missing header on a redirect, a doubled slash at the start of a
path, and a cache header on two not-found answers). All three are fixed in the live
release. Its second run, on the live release, found no wrong answer but did not pass: see "What stands between now and the cutover".

**The row counts match the design.** In a replayed day of an ordinary week a scored
match changed about 1,170 rows (the design said 1,140). In week 1, the first competition
week, a scored match changes about 20,000, because every team's rating moves with the
season's average; the design said this too. What does not fit is the time: see the first
risk below.

**Bursts.** Three cases were measured at the test address, each one client sending 29
requests at once, with a second client asking for cached answers meanwhile. "The fixes" are in the live
release: a cached answer no longer waits behind a burst, a team's matches are found by an
index, and a page of 1,000 rows gives way to waiting lookups. The API Worker at the test
address is the one that would answer clients after the cutover.

| Case | The bursting client before the fixes | After | The second client, at most |
|---|---|---|---|
| 21 lookups and 8 pages of 1,000 rows | 4.5 to 5.4 s | 1.3 to 2.1 s | 0.07 s |
| 29 lookups | 1.7 to 2.2 s | 0.6 to 1.6 s | 0.08 s |
| 7 lookups and 22 pages of 1,000 rows | 4.8 to 5.9 s | 4.5 to 5.4 s | 0.10 s |

Before the fixes the second client's cached answers waited behind the burst. Real
clients' answers were being compared at the same time; across those, cached or not, the
99th percentile during the bursts was 0.21 s. The third
case barely improved: the bursting client still passes 5 s.

**Ships.** Six ships carried the work. Four ended `ship: ok`. Two ended in a failed
check after the code was live: one from two time-outs on calls to The Blue Alliance
(cause not known), one because the machine running the check was overloaded by other
build work.

## What stands between now and the cutover

[The plan](2026-12-17-server-on-cloudflare-plan.md) names seventeen conditions. In the
night of Sun 2026-12-20 the three days were read whole and the synthetic test was run on
the live release. Eleven conditions are met. The six that are not:

- **The synthetic test's verdict is "fail"** (two conditions), though it found no wrong
  answer. Of 5,654 requests it classed 24 as defects of the API Worker, and each is a
  gap in the test's own rules: seven where both sides hold the same rows and the server
  orders them by accident of its query, fourteen where a redirect through the legacy API
  address correctly names the legacy API address, and three tied rows asked during a
  publish. The rules need correcting and the test running again, which can only happen
  in its quiet hours, 21:00 to 03:00 PT.
- **The latency verdict** (one condition). At the 99th percentile ordinary requests took
  1.13 s against 2 s and 1,000-row pages 1.25 s against 5 s. Two things keep it open.
  One client sending five bursts in a row saw its own 1,000-row pages reach 6.4 s (other
  clients stayed under 1.7 s). And one answer took 20.8 s, with the row store held for
  20.5 s at Sun 2026-12-20 22:02 PT; the cause is not known.
- **The cost of a real publish** (one condition). The daily sweep sent its rows in 13.4
  s of the 15 s allowed, with 49,660 rows checked and none left owed. No publish of a
  scored match has happened, since no event is playing; the condition asks for one.
- **Changing the routing while requests are in flight** (one condition): its command has
  not been run.
- **Phase 1's four remaining verification steps** (one condition): not started.

The three days, read whole (85 hours to the night's reading): 46,088 answers at the
legacy API address, all equal; 27,057 at the primary API address, of which 20 differed and 5
changed between the two answers. All 23 recorded difference lines are explained: 13 from
the first morning, and 10 on Sun 2026-12-20 at 03:01
to 03:06 PT from the three defects the live release fixed. Since the live release:
7,081 compared, none differing. During ten bursts of real clients in the last day, other
clients' 99th percentile was 0.31 s.

A defect of the reporting command was also found: it has never left the synthetic test's
own requests out of the three days' figures.

The state of each condition with its evidence is in
[the progress file](2026-12-17-server-on-cloudflare-progress.md), "Before the cutover
ship: the conditions on Sun 2026-12-20 night".

## Waiting on the owner

| Item | What it is | Where the backing is |
|---|---|---|
| The cutover | Changing the routing switch, once the conditions are read | [The progress file](2026-12-17-server-on-cloudflare-progress.md), the conditions table |
| When limits act, and the heaviest burst | In 62 hours the limits would have queued about 257 requests (longest wait 4.4 s) and refused none; one client held 31 requests in flight against the limit of 4. Limits acting would queue the heaviest burst; a second row store would share its load at up to $64 a competition season | [The burst findings](2026-12-17-server-on-cloudflare-burst-findings.md), "Options for the owner" |
| A rate limiting rule on the legacy API address | A rule set at Cloudflare in July, outside this work, refuses a client that sends more than 60 requests in 10 s, before any of this code sees the request. It refused between 400 and 16,228 requests on the days read. Kept, it goes on refusing those clients after the cutover, differently from the primary API address, and the synthetic test cannot pass there. Removed, those clients are answered and the API Worker's own limits are the only ones. Which clients it refuses has not been read | Not written up beyond this row |
| The legacy account's API token | The token that lets a ship upload to the legacy account is due to be replaced, as the owner said during the design. Nothing fails meanwhile. The owner makes a new one at Cloudflare and stores it under the same name | The owner's own instruction |
| A token that may only clear cached files | Phase 5's cache clearing needs it; the existing tokens are refused that permission | [The design](../specs/2026-12-16-server-on-cloudflare-design.md), the owner's list |
| Week 1 | Which of the three ways under "Risks" lands before week 1, the first competition week of the 2027 season, some weeks after kickoff in January | "Risks" below for the three ways; [the backlog](../backlog.md) for the two that are not phase 4 |
| Choices made while working alone | Each was decided by the design or by the option that fails visibly, and awaits confirmation | [The plan](2026-12-17-server-on-cloudflare-plan.md), "Choices made for the owner to confirm" |
| Go-ahead for phases 4 to 6 | Phase 4 ends the pipeline and the API sharing one machine and lifts the 15 seconds; phase 6 ends Google's cost and needs a separate yes | [The design](../specs/2026-12-16-server-on-cloudflare-design.md), the phases |

## Risks and what is not known

- **Week 1 of the 2027 season does not fit.** Building the 20,000 rows of a week 1
  publish takes about 22 s, against the 15 s allowed, so rows would be owed through week
  1 match days and the API would answer with older ratings than the pages. Three ways
  out: phase 4, which lifts the 15 seconds; moving the season's average on a 15-minute
  timer instead of at every match; or storing ratings apart from the season's average.
  The last two are in [the backlog](../backlog.md).
- **The heaviest burst still passes 5 s** for the client that sends it (the third case
  under "Bursts").
- **The row store answers a burst in waves**, releasing queued answers together.
  Cloudflare does not document this. If it changed for the worse, bursting clients would
  wait longer; the latency lines of every request would show it.
- **The cost is an estimate** until Google is gone. The queue that enforces the limits
  writes more than the design counted: an estimated $0.65 to $3.10 a month.
- **Whether the two time-outs on Thu 2026-12-17 were The Blue Alliance or the network**
  is not known.
- **The API Worker's summary lines of latency are incomplete**: about a third were lost
  when Cloudflare ended an instance. The three days' latency verdict is read from the
  per-request comparison records, which are complete, so it is not affected.

## Where the build differs from the design

- **Rows are sent after the prepared files**, not before them.
- **Only changed rows are built and sent.** Building the whole season at every publish
  cost about 30 s of processor time.
- **A second row store taking turns was not built**: reads during publishes stayed under
  the 1 s line.
- **The replay of a match day runs in slices** with a stated number of publishes.
- **"Equal under ties" covers every sort the server leaves undefined**, wider than the
  design's wording.

The full list is in [the plan](2026-12-17-server-on-cloudflare-plan.md), "Differences
from the approved design".

## How the build went

- Thirteen pull requests merged (117, 121 to 132); one open (133, the progress record
  and this page).
- Seven reviews. Every high-severity finding was fixed; the worst was a publish that
  could leave real changes unsent.
- The whole suite runs in about five and a half minutes, at the edge of the project's
  target of a few minutes.
- **Three mistakes of the build**, each with its fix: a test ran a command with real
  credentials and created an unused log destination at Cloudflare (tests now run
  without credentials); a ship ran while the machine was busy and failed its page check
  (no ship under load); the first replay ran on the real service and wrote 40,000 rows a
  publish before its volume was checked (such volumes are now held by a local test
  first).
- The build session was interrupted for two days from Thu 2026-12-17; the verification
  after phase 3's first ship was redone from the progress file.

## Production today, apart from this work

- **The failure check has failed since Thu 2026-12-17 21:31 PT**: The Blue Alliance's
  data for one 2010 event lists six playoff teams with no alliance, which a health check
  refuses. It stood before the last ship, so it does not fail ships and does not bear on
  the cutover. Nobody is working on it.
- **Fifteen issues are open in Sentry**, none new since the last ship. Twelve can be
  closed with a comment: six from the synthetic test provoking the server's 500, three
  from the owed rows since fixed, two time-outs and one lost comparison. Two wait on the
  2010 event. One is the uptime monitor, which still watches the server's own address
  and should be moved to the public address by its set-up command; it is not a condition
  of the cutover.

## Where the detail is

| Document | Holds |
|---|---|
| [The design](../specs/2026-12-16-server-on-cloudflare-design.md) | The approved design, its cost figures and the six phases |
| [The plan](2026-12-17-server-on-cloudflare-plan.md) | How each phase is built, the seventeen conditions with the command that reads each, the differences from the design |
| [The progress file](2026-12-17-server-on-cloudflare-progress.md) | Every ship and measurement with its evidence, and how a new session resumes |
| [The burst findings](2026-12-17-server-on-cloudflare-burst-findings.md) | Bursts, their cause, the fixes, the owner's options |
| [The live differences](2026-12-17-server-on-cloudflare-live-differences.md) | Each kind of difference between the server and the API Worker |
| [The synthetic test](2026-12-17-server-on-cloudflare-synthetic-test.md) | What the synthetic test asks and what passing means |
| [The interfaces](2026-12-17-server-on-cloudflare-interfaces.md) | The fixed agreements between the parts |
| [Operating it](../rig/deploy/DEPLOY.md) | Section 3: the row store and the routing switch |
| [The backlog](../backlog.md) | The two week 1 ideas |
| The seven reviews: [plan](2026-12-17-server-on-cloudflare-plan-review.md), [phase 1](2026-12-17-server-on-cloudflare-phase-1-review.md), [changed rows](2026-12-17-server-on-cloudflare-changed-rows-review.md), [phase 2](2026-12-17-server-on-cloudflare-phase-2-review.md), [phase 3 plan](2026-12-17-server-on-cloudflare-phase-3-plan-review.md), [phase 3](2026-12-17-server-on-cloudflare-phase-3-review.md), [after the preparatory ship](2026-12-17-server-on-cloudflare-after-prep-review.md) | Each review's findings and what was done about each |

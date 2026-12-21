# The mirror's server on Cloudflare: overview and where it stands

State as of Mon 2026-12-21 03:30 PT, after the measurements of the night of Sun 2026-12-20 and the seventh ship. This page is the whole of the work in one place: what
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
- **The cutover is not yet ready.** Of its seventeen conditions, twelve are met and five
  are not. No wrong answer of the API Worker is known. Two of the five need the
  synthetic test run again, which happens in the night of Mon 2026-12-21; three need the
  owner's judgement. All are under "What stands between now and the cutover".
- **The live release** is the seventh ship, Mon 2026-12-21 02:21 PT. It changed how the
  row store reads every list, so the three days of comparison ran on code that is no
  longer the code that would answer clients.
- **Phases 4 to 6 are held** until the owner says to go on.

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
| An ordinary API request answers within 2 s at the 99th percentile, a 1,000-row page within 5 s | The synthetic test's paced requests, 99th percentile: ordinary 1.3 s, 1,000-row pages 1.5 s. Measured on the sixth ship: ordinary 1.13 s, 1,000-row pages 1.25 s. One answer took 20.8 s, a sort that reads a whole table (below) |
| A client that sends a burst does not slow other clients | Met in the measured bursts; the bursting client itself still passes 5 s in the heaviest case. Figures under "Bursts" below |
| Answers identical to upstream Statbotics, so no client changes code | About 51,000 real requests compared in the first 62 hours of the three days: none wrong. Seven differed on the first morning, explained below. After the cutover a client can meet the four intended differences of the next section |
| API reads stay fast while rows are written | In a replay (a past match day's publishes run again into a second, separate row store), during publishes, 99th percentile: single lookups 0.74 s, 1,000-row pages 0.94 s. The design's line for building a second row store was 1 s |
| Cost at most $50 a month, ideally less | Not yet measurable: Google is still running. The design's estimate is $19 to $48 a month averaged over a year; one cost found during the build adds up to $3, so the top of the range is about $51 |
| A way back at every step | Phases 1 and 2 changed nothing a client sees. The cutover is undone by setting the routing switch back and shipping; that has not been exercised. Phase 4 keeps a way back for seven days. Phase 6 has none |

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
sending any. No answer was wrong meanwhile. The sixth ship fixed this: its first daily sweep left
none owed. (Its publish of a past season was still stopped by the 15 seconds; the sweep's
payment, which has no limit, sent the rest in 13.4 s.)

**The synthetic test found real defects, now fixed.** Its first run found three defects
of the API Worker (a missing header on a redirect, a doubled slash at the start of a
path, and a cache header on two not-found answers). All three were fixed in the sixth ship. Its second run, on the sixth ship, found no wrong answer but did not pass: see "What stands between now and the cutover".

**The row counts match the design.** In a replayed day of an ordinary week a scored
match changed about 1,170 rows (the design said 1,140). In week 1, the first competition
week, every publish changes about 18,000 rows that exist that day (the replay counts about
40,000, as it also re-predicts matches of events not yet scheduled), because every team's
rating moves with the season's average; the design said this too. What does not fit is the
time, in week 1 and on a busy ordinary Saturday alike: see the first risk below and
[staying current on a match day](2026-12-17-server-on-cloudflare-staying-current.md).

**Bursts.** Three cases were measured at the test address, each one client sending 29
requests at once, with a second client asking for cached answers meanwhile. "Before" is
the fifth ship, "after" the live release.

| Case | The bursting client before | After | The second client, at most |
|---|---|---|---|
| 21 lookups and 8 pages of 1,000 rows | 4.5 to 5.4 s | 1.6 to 2.7 s | 0.08 s |
| 29 lookups | 1.7 to 2.2 s | 0.6 to 1.5 s | 0.07 s |
| 7 lookups and 22 pages of 1,000 rows | 4.8 to 5.9 s | 2.2 to 5.1 s | 0.03 s |

In the third case the bursting client's lookups now take 2.2 to 2.9 s and its slowest
page 5.1 s, at the line. In the synthetic test of the night before, on the sixth ship,
one client sending five such bursts in a row saw its pages reach 6.4 s; that is to be
measured again.

**Sorts that read a whole table.** A sorted list with no narrowing filter, such as every
match sorted by key, has no index to use and reads the whole table: 241,088 match rows,
about 20 s when the row store has not touched them recently. On the sixth ship every
other client waited behind it, up to 8.5 s. No real client has sent such a request since
the server's log begins in July; the synthetic test does. The live release reads every
list in steps of at most 2,000 rows and lets waiting requests run between steps.
Measured at the test address: during such a sort (still 19 to 22 s for the client that
sends it), eight lookups from another client took 0.6 to 1.2 s, against 0.64 s with no
sort running. Making the sort itself fast is a choice with a cost, in "Waiting on the
owner".

**Ships.** Seven ships carried the work. Five ended `ship: ok`. Two ended in a failed
check after the code was live: one from two time-outs on calls to The Blue Alliance
(cause not known), one because the machine running the check was overloaded by other
build work.

## What stands between now and the cutover

[The plan](2026-12-17-server-on-cloudflare-plan.md) names seventeen conditions. Twelve
are met, among them the three days of real traffic read whole, the share of failed
answers (none), and changing the routing while requests are in flight (650 requests
across a change of a test route, none dropped). The five that are not:

- **The synthetic test passing** (two conditions). Its run on the sixth ship found no
  wrong answer but ended "fail": of 5,654 requests it classed 24 as defects of the API
  Worker, each a gap in the test's own rules, and two of its five bursts went over their
  line. The rules are corrected in the live release. The next run is in the test's quiet
  hours, the night of Mon 2026-12-21.
- **The latency verdict** (one condition). At the 99th percentile ordinary requests took
  1.13 s against 2 s and 1,000-row pages 1.25 s against 5 s. Over the three days two
  kinds of request were over the line, both from before the burst fixes; whether that
  history counts is the owner's judgement. The bursts are measured again with the
  synthetic test.
- **The cost of a publish of a scored match in production** (one condition). The daily
  sweep leaves none owed, but only because its payment has no limit. A busy Saturday has
  since been modelled: the sending step falls hours behind
  ([staying current on a match day](2026-12-17-server-on-cloudflare-staying-current.md)).
  No scored match has been published, since no event is playing, and the plan names nothing that
  may stand in for one. Real evidence first comes with a 2027 event.
- **Phase 1's verification** (one condition). Two of its four remaining steps now hold.
  One needs a permission from the owner and does not block. One can no longer run as
  written, because the command it used was removed in phase 3; what replaces it is the
  owner's judgement.

The three days, read whole (85 hours): 46,088 answers at the legacy API address, all
equal; 27,057 at the primary API address, of which 20 differed and 5 changed between
the two answers. All 23 recorded difference lines are explained: 13 from the first
morning, and 10 on Sun 2026-12-20 at 03:01 to 03:06 PT from the three defects the sixth
ship fixed. On the live release so far: 1,245 compared, none differing, and the 2,451
hand-picked requests again 2,354 equal and 97 equal under ties.

The state of each condition with its evidence is in
[the progress file](2026-12-17-server-on-cloudflare-progress.md).

## Waiting on the owner

| Item | What it is | Where the backing is |
|---|---|---|
| The cutover | Changing the routing switch, once the conditions are read. Three conditions need a judgement first: whether the three days' two slow kinds of request from before the burst fixes count; what stands in for a scored-match publish while no event plays; what replaces phase 1's step whose command was removed | [The progress file](2026-12-17-server-on-cloudflare-progress.md), the conditions table |
| When limits act, and the heaviest burst | In 62 hours the limits would have queued about 257 requests (longest wait 4.4 s) and refused none; one client held 31 requests in flight against the limit of 4. Limits acting would queue the heaviest burst; a second row store would share its load at up to $64 a competition season | [The burst findings](2026-12-17-server-on-cloudflare-burst-findings.md), "Options for the owner" |
| How long the comparison runs on the live release | The three days of real traffic ran on the code before the list reads changed. The comparison is still running; the owner set three days for the first period and has not said what the changed code needs | This page, "What stands between now and the cutover" |
| Sorts that read a whole table | Other clients no longer wait behind one, at no cost. Making the sort itself fast costs: the large columns moved to their own table (most sorts 2 to 3 s, two kinds slower, up to $64 more a competition season, a migration), an index for every sortable column ($200 to $1,650 a competition season), or refusing such requests, which breaks compatibility. Also: whether a very deep offset, which takes several passes over a table, is refused past some depth | [The whole-table sorts](2026-12-17-server-on-cloudflare-whole-table-sorts.md); [the plan](2026-12-17-server-on-cloudflare-plan.md), "Choices made for the owner to confirm" |
| A rate limiting rule on the legacy API address | A rule set at Cloudflare in July, outside this work, refuses a client that sends more than 60 requests in 10 s, before any of this code sees the request. It refused between 400 and 16,228 requests on the days read. Kept, it goes on refusing those clients after the cutover, differently from the primary API address; it refused 181 of the synthetic test's requests in its first run and none in its second. Removed, those clients are answered and the API Worker's own limits are the only ones. Which clients it refuses has not been read | Not written up beyond this row |
| The legacy account's API token | The token that lets a ship upload to the legacy account is due to be replaced, as the owner said during the design. Nothing fails meanwhile. The owner makes a new one at Cloudflare and stores it under the same name | The owner's own instruction |
| A token that may only clear cached files | Phase 5's cache clearing needs it; the existing tokens are refused that permission | [The design](../specs/2026-12-16-server-on-cloudflare-design.md), the owner's list |
| Week 1 | Which of the three ways under "Risks" lands before week 1, the first competition week of the 2027 season, some weeks after kickoff in January | "Risks" below for the three ways; [the backlog](../backlog.md) for the two that are not phase 4 |
| Choices made while working alone | Each was decided by the design or by the option that fails visibly, and awaits confirmation | [The plan](2026-12-17-server-on-cloudflare-plan.md), "Choices made for the owner to confirm" |
| Go-ahead for phases 4 to 6 | Phase 4 ends the pipeline and the API sharing one machine and lifts the 15 seconds; phase 6 ends Google's cost and needs a separate yes | [The design](../specs/2026-12-16-server-on-cloudflare-design.md), the phases |

## Risks and what is not known

- **A busy ordinary Saturday does not fit either**: scores would reach the API hours late,
  modelled. Two small changes are proposed for the owner's decision in
  [staying current on a match day](2026-12-17-server-on-cloudflare-staying-current.md).
- **Week 1 of the 2027 season does not fit.** Sending the 18,000 rows of a week 1
  publish takes about 50 to 70 s, against the 15 s allowed, so rows would be owed through week
  1 match days and the API would answer with older ratings than the pages. Three ways
  out: phase 4, which lifts the 15 seconds; moving the season's average on a 15-minute
  timer instead of at every match; or storing ratings apart from the season's average.
  The last two are in [the backlog](../backlog.md).
- **The heaviest burst is at the 5 s line** for the client that sends it (the third case
  under "Bursts"), and several in a row passed it on the sixth ship.
- **A sort that reads a whole table takes about 20 s** for the client that sends it.
  Other clients are no longer held, but each such request is billed for 241,000 rows
  read.
- **Writes wait behind a read that walks a whole table.** A row send that waits past the
  pipeline's 10 s time-out is sent again; the repeat writes nothing, and rows not sent
  in the 15 seconds are owed rows.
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

- Eighteen pull requests merged (117, 121 to 137); one open (138, the progress record).
- Ten reviews. Every high-severity finding was fixed; the worst was a publish that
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
| [Operating it](../rig/deploy/DEPLOY.md) | Section 3: the row store and the cutover |
| [The whole-table sorts](2026-12-17-server-on-cloudflare-whole-table-sorts.md) | Sorts that read a whole table: the cause, the options and their costs |
| [The match-day rehearsal](2026-12-17-server-on-cloudflare-match-day-rehearsal.md) | The test that proves a match day before the season, and the owner's decision that the cutover waits for it |
| [Staying current on a match day](2026-12-17-server-on-cloudflare-staying-current.md), with [its details](2026-12-17-server-on-cloudflare-staying-current-details.md) | Whether the row store keeps up on a busy Saturday, why it does not today, and the two decisions about the sending step and the rehearsal's freshness rule |
| [The backlog](../backlog.md) | The two week 1 ideas |
| The seven reviews: [plan](2026-12-17-server-on-cloudflare-plan-review.md), [phase 1](2026-12-17-server-on-cloudflare-phase-1-review.md), [changed rows](2026-12-17-server-on-cloudflare-changed-rows-review.md), [phase 2](2026-12-17-server-on-cloudflare-phase-2-review.md), [phase 3 plan](2026-12-17-server-on-cloudflare-phase-3-plan-review.md), [phase 3](2026-12-17-server-on-cloudflare-phase-3-review.md), [after the preparatory ship](2026-12-17-server-on-cloudflare-after-prep-review.md) | Each review's findings and what was done about each |

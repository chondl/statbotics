# The mirror's server on Cloudflare: overview and where it stands

State as of Tue 2026-12-22 00:40 PT, after the thirteenth ship. This page is the whole of
the work in one place: what it is for, what is live, what the evidence says, what is left,
and what waits on the owner. The other documents of the work are detail behind it, listed
in the last section.

## In short

The mirror's server runs at Google: one service that both computes the data (the
**pipeline**) and answers the public API. The work moves it to Cloudflare in six phases,
so that the API is fast and isolated from the pipeline, the cost stays under the budget,
and Google can be removed.

- **Phases 1 and 2 are live.** A new program at Cloudflare, the **API Worker**, holds a
  copy of every row the API can answer, is sent the rows that change, and is compared
  against the server on every real request. No wrong answer is known since the sixth
  ship's fixes.
- **Phase 3's code is live but switched off.** One setting, the **routing switch**,
  decides whether the server or the API Worker answers clients. It still names the
  server, so every real client is still answered by the server and nothing a client or a
  visitor can see has changed. Changing it is the **cutover**.
- **Live since the owner's decisions of Mon 2026-12-21:** the limits on heavy clients act;
  new logging of slow requests, bursts and The Blue Alliance's time-outs; a new stop rule
  for the step that sends rows, with a send limit that follows the routing switch; and the
  match-day rehearsal's code with its own Worker. The live release is the thirteenth ship
  (pull requests 146 and 147, Mon 2026-12-21 23:15 to 23:26 PT, `ship: ok`). At 23:29 PT
  the failure check passed and nothing was open in Sentry.
- **The cutover waits for the match-day rehearsal**, by the owner's decision of Mon
  2026-12-21: the real pipeline run through a recorded busy Saturday. It is built, its
  local run on the live release passed, and its first real run waits only on a storage
  key the owner must make.
- **Staying current on a match day:** the row store is fast enough by a wide margin; the
  sending step, which could fall behind, is changed. Every timing still has to come from
  the rehearsal's real run.
- **Waiting on the owner:** the rehearsal's storage key, the rehearsal's third pass rule,
  confirmation of the choices made while away (the send limit first), and the legacy
  token's replacement before the cutover ship. Phases 4 to 6 are held: the owner has not
  given the go-ahead.

## Terms

- **A publish** is one run of the pipeline that writes new data: after a scored match,
  after a change in teams, and once a day in **the daily sweep** at about 21:30 PT.
  Outside the competition season most days hold only the daily sweep.
- **A tick** is the pipeline's five-minute schedule: each tick asks The Blue Alliance what
  changed, and if anything did, runs a **cycle** (recompute, write the prepared files,
  then the sending step).
- **The row store** is the database inside Cloudflare that the API Worker answers from.
- **The sending step** is the part of each publish that sends the changed rows to the row
  store. **The send limit** is the time each send may take (DEPLOY.md calls it the send
  budget), and its **stop rule** decides when to stop so its last calls still fit; **owed
  rows** are rows a send did not fit, sent later by a **payment**, a send of owed rows
  only. A tick holds at most two sends, its publish's and a payment.
- **The primary API address** and **the legacy API address** are the two public
  addresses of the API, one on the mirror's current domain and one kept on its former
  domain for clients that never moved. Each domain is in its own Cloudflare account:
  **the primary account** and **the legacy account**.
- **The test address** reaches the API Worker directly.
- **Equal under ties**: two answers hold the same rows and differ only in the order of
  rows that tie on the sort value.
- **The synthetic test** sends about 6,350 unusual requests to the server and to the API
  Worker, classifies every difference, and measures bursts.
- **The match-day rehearsal** has a **local run**, the whole day on one machine with
  stand-ins for every outside service, which proves it runs correctly and counts rows, and
  a **real run** on Cloudflare and Google, from which every timing comes.
- **The failure check** is the mirror's own record of what is failing now.

## What it is for

The requirements the owner set, and what the evidence says of each so far.

| Requirement | Evidence so far |
|---|---|
| An ordinary API request answers within 2 s at the 99th percentile, a 1,000-row page within 5 s | Real requests' copies since the seventh ship (Mon 2026-12-21 02:14 PT): within in every kind with enough requests, 99th percentile 0.21 to 0.36 s. The synthetic test's paced requests in its last whole run (Sun 2026-12-20): ordinary 1.13 s, 1,000-row pages 1.25 s. A sort that reads a whole table takes about 20 s |
| A client that sends a burst does not slow other clients | With the limits acting, five bursts at the test address left another client's lookups at 0.59 s at most. A sort that reads a whole table no longer holds other clients ([the whole-table sorts](2026-12-17-server-on-cloudflare-whole-table-sorts.md)) |
| Answers identical to upstream Statbotics, so no client changes code | 73,145 real requests compared over the three days of comparison and 14,156 since the seventh ship; every difference explained, the last three by defects of the API Worker fixed in the sixth ship ([the live differences](2026-12-17-server-on-cloudflare-live-differences.md)). The synthetic test's last whole run found no wrong answer; it has not run whole on the live release |
| API reads stay fast while rows are written | In a replay (a past match day's publishes run again into a second row store), 99th percentile during publishes: lookups 0.74 s, 1,000-row pages 0.94 s. A real match day is the rehearsal's to show |
| Cost at most $50 a month, ideally less | Not measurable while Google runs. Estimated $19 to $48 a month over a year, plus up to $3 found during the build; a real run of the rehearsal $5 to $13, the first $16 |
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
- The paths only the pipeline uses answer 404 at the public addresses. Logs show no
  outside caller of them.

**Limits for heavy clients** act since the eighth ship (Mon 2026-12-21 14:41 PT): one
client may have 4 requests in flight and 600 a minute; a request past that waits in a
queue for up to 30 s, then is refused with a 429. While the server answers clients, the
limits act only on the copies, so no real client has yet waited. With the legacy API
address's own rate limiting rule removed, both addresses meet the same limits.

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
- **After each publish** the sending step sends only the rows that changed, after the
  prepared files are written, so a page publish is never delayed by it.
- **The comparison** (phase 2): the server still answers every client, and a copy of
  each answer goes to the API Worker, which answers the same request itself and records
  any difference.

## The six phases

| Phase | What it does | State |
|---|---|---|
| 1 The row store, filled from Google | The row store exists, is filled, and is sent the rows each publish changes | Live since Thu 2026-12-17. Its three out-of-date verification steps are replaced by the owner's decision of Mon 2026-12-21 (under "What stands between now and the cutover") |
| 2 Real requests compared | Every real answer is compared with the API Worker's | Live since Thu 2026-12-17 08:49 PT; still running |
| 3 The API answered by the API Worker | The cutover | Code in the live release, with the routing switch at the server. Cutover not made |
| 4 The pipeline moves to Cloudflare | The pipeline runs in a container at Cloudflare | Held |
| 5 The schedule, the cache clearing and the clean-up | The schedule follows the event calendar, a publish clears the cached copies of files it changed, old files go | Held |
| 6 Google removed | The Google project is deleted; cannot be undone | Held; needs the owner's yes |

## The owner's decisions of Mon 2026-12-21, and what was done

| Decision | What was done |
|---|---|
| The limits act before the cutover, each client's state a log line in Sentry | Eighth ship. The line says whether a client was near a limit; a report lists who was queued or refused, and for how long |
| Slow requests, bursts and The Blue Alliance's time-outs handled by logging | Eighth and ninth ships: a report of real clients' slow requests by cause (the **slow-requests report**); each request's wait for the row store's turn logged; a time-out's cause and duration logged |
| No second row store | Not built |
| Real traffic to date is adequate | No further comparison period; the comparison still runs |
| The heaviest burst at the 5 s line accepted, with tracking | The synthetic test's burst rules restated for acting limits (thirteenth ship) |
| The cutover waits for the match-day rehearsal | Designed, built and shipped in the tenth to thirteenth ships |
| The legacy API address's rate limiting rule removed | Deleted Mon 2026-12-21 12:16 PT; its definition is kept in [the progress file](2026-12-17-server-on-cloudflare-progress.md) |
| Sentry's issues closed, the 2010 failure handled once | Every issue closed with its cause. The 2010 failure is on a list of known failures, and season 2010 was processed again Mon 2026-12-21 21:46 PT; the failure check has passed since |
| The uptime monitor | It already watched the public address; nothing to change |
| Phases 4 to 6 | No go-ahead given; held |

## Staying current on a match day

The owner asked whether owed rows can keep falling further behind on a busy day and never
catch up. [The staying-current page](2026-12-17-server-on-cloudflare-staying-current.md)
answers from a model of the busiest ordinary Saturday of 2026: the row store could take
about 450,000 rows in a tick, far more than the 4,200 to 7,700 that change. What can fall
behind is the sending step, and how far depends on the send limit (the first choice under
"Waiting on the owner"). What binds after that is the pipeline's own cycle at Google, which
took 121 to 238 of the 300 s between ticks in December (one earlier record 280).

The rehearsal's local run of the whole day on the live release agrees on volume: a median
of 4,908 rows a publish with scores and a peak of 8,475, against the model's 4,200 typical
and 7,700 peak; all 1,572 matches in 93 publishes and the row store equal to the tables at
the end ([the progress file](2026-12-17-server-on-cloudflare-progress.md), "The ship of
PRs 146 and 147, and the whole-day local rehearsal on the live release"). It counts 272 rows a scored match where the replay
counted about 1,170, because the replay re-predicted matches of events weeks away, rows
that did not exist that day. A local run measures no time: how long a match-day cycle and
its send take comes only from the real run.

## The match-day rehearsal

[The rehearsal page](2026-12-17-server-on-cloudflare-match-day-rehearsal.md) defines it:
production's own pipeline, fed Sat 2026-03-21 (1,572 scored matches) by a stand-in for The
Blue Alliance at the pace it happened, writing to its own buckets and row store, answered
by its own Worker at its own address, while match-day requests are sent through
Cloudflare. It passes when every publish ends before the next is due, answers stay inside
the latency targets, a new score reaches the API in time (**the third pass rule**, which
waits on the owner's choice), and the row store equals the tables at the end.

It is built and shipped. Its local run on the live release (Mon 2026-12-21 23:27 to Tue
2026-12-22 00:34 PT) passed and wrote the record the real run requires. The real run's
command now stops only on the owner's storage key, and the isolation check, which must see
every write into production refused, is incomplete only in the storage part that needs
that key. So the first real run waits on the owner's key alone.

## What stands between now and the cutover

[The plan](2026-12-17-server-on-cloudflare-plan.md) names seventeen conditions. Twelve
are met, among them the three days of real traffic read whole, the share of failed answers
(none), and changing the routing while requests are in flight (650 requests, none
dropped). Two are replaced by the owner's decisions of Mon 2026-12-21:

- **A scored-match publish seen in production** is replaced by the match-day rehearsal
  passing.
- **Phase 1's remaining verification** is replaced: a slow first answer after a quiet
  spell by the slow-requests report; old answers held in Cloudflare's cache by the
  rehearsal's third pass rule; every publish checked by its fourth, with one more check of
  every table as the last act before the cutover.

Three are not met (4, 5 and 16), and one thing closes all three: **the synthetic test run
whole, in its window of 11:00 to 17:00 PT, on the restated rules, and passing**; the next
window is Tue 2026-12-22. Two of the three are
the synthetic test passing, before and after the last fixes. The third is the timing
verdict: real requests are within the targets since the seventh ship, and the owner
accepted the heaviest burst at the 5 s line, so what is left of it is the synthetic test's
latency and burst parts. On Mon 2026-12-21 only its bursts ran: the bursting client's
slowest page in each burst took 6 to 11 s (median 4 to 6 s), waiting in the limits' queue,
which the restated rules now account for.

Before the cutover ship, too: the legacy account's token replaced. After it, the cutover
is observed at 1, 24 and 72 hours. The state of each condition with its evidence is in
[the progress file](2026-12-17-server-on-cloudflare-progress.md), "Before the cutover
ship: the conditions on Mon 2026-12-21 night".

## Waiting on the owner

| Item | What it is | Where the backing is |
|---|---|---|
| The rehearsal's storage key | Make a storage key limited to the rehearsal's two buckets and store it, about five steps | [The progress file](2026-12-17-server-on-cloudflare-progress.md), "The match-day rehearsal made ready", "What waits for the owner" |
| The rehearsal's third pass rule (the freshness rule) | As written, a score must reach the API within six minutes, which a cycle of 200 s or more cannot meet. Options: a fixed 11 minutes; relative to the pages, the time itself reported (recommended); six minutes kept as phase 4's target, not a gate. With it, whether the rehearsal's hour of slow answers and hour of clumped scores count in the verdict (recommended: they count) | [The staying-current page](2026-12-17-server-on-cloudflare-staying-current.md), "The decision: the rehearsal's freshness rule"; [the rehearsal's design](../specs/2026-12-21-match-day-rehearsal-design.md), "Open for the owner" |
| Choices made while away | The next table | The sections linked there |
| The legacy account's API token | Due to be replaced, and still not replaced; the cutover ship uses it. Make a new token with the old one's permissions, store it under the same name, open new agent shells, let the next ship's permission step prove it, then revoke the old one | [The rehearsal page](2026-12-17-server-on-cloudflare-match-day-rehearsal.md), "Reminders" |
| A token that may only clear cached files | Phase 5's cache clearing needs it; the existing tokens are refused that permission | [The design](../specs/2026-12-16-server-on-cloudflare-design.md), the owner's list |
| The cutover | Changing the routing switch, once the conditions above hold | This page, "What stands between now and the cutover" |
| Go-ahead for phases 4 to 6 | Not given. Phase 4 ends the pipeline and the API sharing one machine and lifts the send limit; phase 6 ends Google's cost and needs a separate yes | [The design](../specs/2026-12-16-server-on-cloudflare-design.md), the phases |

**Choices made while the owner was away**, each for the owner to confirm or change:

| Chosen | Why, and what it costs | The other option |
|---|---|---|
| The send limit (ninth ship): 15 s a send while the server answers clients; 30 s a send once the API Worker does, so a tick's two sends hold the next cycle about 72 s at most. With it, the new stop rule, which keeps back only what the last calls need (the staying-current page's options A and B) | The staying-current page recommends one 60 s limit for a tick's sends. The two sends can run on different server instances, so one limit could not be shared; 30 s each keeps the tick's total near 60 s. In the model this sends every score at once at central speeds, but at the slowest speeds scores can be up to 14 ticks late (2,831 rows owed at the peak) | 60 s for the publish's send: every score at once at every modelled speed, the next cycle held up to about 102 s |
| Known failures recorded once by a person, matched to the exact data, raised again if the data changes | The owner's decision to handle such a failure once; nothing is accepted automatically | Accepting unchanged failures by rule |
| Season 2010 processed again out of turn | The daily sweep would reach it only about Sun 2027-01-10 | Wait for the sweep |
| Week 1's remedy looked at after the cutover | The rehearsal page's reminder; phase 4, one of the remedies, comes after the cutover anyway | Choose it now |
| Sorts that read a whole table left as built, followed by the slow-requests report (this page's reading of the owner's logging decision) | No real client has sent one | A costed option in [the whole-table sorts](2026-12-17-server-on-cloudflare-whole-table-sorts.md) |
| Seven smaller choices of measurement: the synthetic test's burst rules, its judging of the slowest lookup and its fixed window; "near a limit" and "slow"; the rehearsal's own Worker script and what its comparison of runs leaves out | Each with its reason and alternative in its page | [The synthetic test](2026-12-17-server-on-cloudflare-synthetic-test.md); [the rehearsal page](2026-12-17-server-on-cloudflare-match-day-rehearsal.md), "The smaller open items"; [the rehearsal's design](../specs/2026-12-21-match-day-rehearsal-design.md) |

Older choices of the build are in [the plan](2026-12-17-server-on-cloudflare-plan.md),
"Choices made for the owner to confirm".

## Risks and what is not known

- **How long a match-day cycle takes.** Whether a cycle plus its send fits in the 300 s
  between ticks decides whether scores reach the API on time; only the rehearsal's real
  run measures it.
- **What real clients ask on a match day.** No match-day traffic has been recorded; the
  rehearsal's requests are a reasoned guess until the first real event of 2027.
- **Week 1 of the 2027 season does not fit.** In week 1, the first competition week,
  every publish changes about 18,000 rows, because every team's rating moves with the
  season's average, and sending them takes about 50 to 70 s. Three ways out: phase 4,
  which lifts the send limit; moving the season's average on a 15-minute timer instead of
  at every match; or storing ratings apart from the season's average. The last two are in
  [the backlog](../backlog.md).
- **The local run's memory peaks at about 9.8 GB on a 12 GiB machine**, part of its growth
  through the day not yet explained. It did not stop the passing run; it is the first
  suspect if a longer run fails.
- **The rehearsal's Sentry project has taken 79 errors this month**, counted against the
  organisation's shared monthly limit of 5,000.
- **The heaviest burst is at the 5 s line** for the client that sends it, accepted by the
  owner and tracked by the synthetic test's burst rules.
- **A sort that reads a whole table takes about 20 s** for the client that sends it, and
  each is billed for 241,000 rows read.
- **The row store answers a burst in waves**, which Cloudflare does not document; each
  request's wait for its turn is now logged, so a change for the worse would show.
- **The cost is an estimate** until Google is gone.
- **The API Worker's summary lines of latency lose about a third** when Cloudflare ends an
  instance, so they are read as a lower bound; the latency verdict is read from the
  complete per-request lines.
- **Two defects outside this work's design**, recorded in the progress file's ship
  sections: the whole suite takes about six and a half minutes, past the project's target
  of a few minutes, the page suite most of it; and a new server instance's first answers
  after a ship take up to 28 s.

## How the build went

Thirteen ships, the last Mon 2026-12-21 23:15 PT; every one but the second and third ended
`ship: ok`. Each, with its pull requests and evidence, is in
[the progress file](2026-12-17-server-on-cloudflare-progress.md).

## Where the detail is

| Document | What it explains | Read after |
|---|---|---|
| [The design](../specs/2026-12-16-server-on-cloudflare-design.md) | The approved design, its cost figures and the six phases | This page |
| [The plan](2026-12-17-server-on-cloudflare-plan.md) | How each phase is built, the seventeen conditions with the command that reads each, the build's choices, the differences from the design | The design |
| [The progress file](2026-12-17-server-on-cloudflare-progress.md) | Every ship and measurement with its evidence, the state of each condition, and how a new session resumes | The plan |
| [The rehearsal page](2026-12-17-server-on-cloudflare-match-day-rehearsal.md) | The match-day rehearsal: the risk, why the replay is not enough, the pass rules, the owner's decision that the cutover waits, the replacements for phase 1's steps, the smaller items the owner decided | This page |
| [The staying-current page](2026-12-17-server-on-cloudflare-staying-current.md), with [its details](2026-12-17-server-on-cloudflare-staying-current-details.md) | Whether the row store keeps up on a busy Saturday, the model's figures, the send limit and the third pass rule | This page |
| [The rehearsal's design](../specs/2026-12-21-match-day-rehearsal-design.md) and [its plan](2026-12-21-match-day-rehearsal-plan.md) | How the rehearsal is built: the stand-in, isolation from production, the local run, the cost of a run, the two choices open for the owner | The rehearsal page |
| [Operating it](../rig/deploy/DEPLOY.md) | Section 3: the row store, the send limit and the cutover; section 12: running the rehearsal | The plan |
| [The burst findings](2026-12-17-server-on-cloudflare-burst-findings.md) | Bursts, their cause, the fixes and the measurements | This page |
| [The whole-table sorts](2026-12-17-server-on-cloudflare-whole-table-sorts.md) | Sorts that read a whole table: the cause, the options and their costs | The burst findings |
| [The synthetic test](2026-12-17-server-on-cloudflare-synthetic-test.md) | What the synthetic test asks, its window, its burst rules and what passing means | This page |
| [The live differences](2026-12-17-server-on-cloudflare-live-differences.md) | Each kind of difference between the server and the API Worker | This page |
| [The interfaces](2026-12-17-server-on-cloudflare-interfaces.md) | The fixed agreements between the parts | The plan |
| [The backlog](../backlog.md) | The two week 1 ideas that are not phase 4 | This page |
| Seven review documents: [plan](2026-12-17-server-on-cloudflare-plan-review.md), [phase 1](2026-12-17-server-on-cloudflare-phase-1-review.md), [changed rows](2026-12-17-server-on-cloudflare-changed-rows-review.md), [phase 2](2026-12-17-server-on-cloudflare-phase-2-review.md), [phase 3 plan](2026-12-17-server-on-cloudflare-phase-3-plan-review.md), [phase 3](2026-12-17-server-on-cloudflare-phase-3-review.md), [after the preparatory ship](2026-12-17-server-on-cloudflare-after-prep-review.md) | Each review's findings and what was done about each; later reviews are in their pull requests | The plan |

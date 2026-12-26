# The mirror's server on Cloudflare: proving a match day before the season

Written Mon 2026-12-21. Read after [the overview](2026-12-17-server-on-cloudflare-overview.md),
whose terms this page uses. It answers the owner's question: how to prove that a match
day in weeks 2 to 8 works, without waiting for the season. It proposes one new test,
**the match-day rehearsal**, and asks for one decision. Approving the page also confirms
the replacements for phase 1's out-of-date steps and the choices made in the smaller open
items, both near the end.

## In short

- This page assumes Google is removed before the first match day of week 1, so that day
  has no way back. That removal is still the owner's decision (phase 6). A match day must
  therefore be proven beforehand, by a test that behaves like a real one.
- The earlier test, **the replay**, does not behave like a real match day, and it is not
  enough. Its figures even hint at a problem: a real publish on a busy Saturday may not
  fit the time allowed for sending its rows.
- The proposal is the match-day rehearsal: the real pipeline, run as production runs it,
  fed a recorded busy Saturday at the pace it happened, while requests are answered from
  the data it writes.
- The match-day rehearsal is the largest piece of work left before the season. The one
  decision is whether the cutover waits for it.

## The risk

On a match day in weeks 2 to 8, many events play at once. At most every five minutes the
pipeline asks The Blue Alliance what changed, recomputes ratings, and publishes: it writes
the prepared files and sends the changed rows to the row store. While a publish is still
running, the next one is skipped. Clients keep asking the whole time. Four things can go wrong, and
December cannot show any of them, because no match is being scored:

1. **A publish takes too long.** Scores reach the pages and the API late.
2. **Clients are slowed while a publish writes.** The row store does one thing at a time,
   so heavy writing can make requests wait past the 2-second target.
3. **The row store drifts from the pipeline's tables.** A publish sends the wrong rows, or
   leaves owed rows that are never paid, and the API serves wrong answers.
4. **A client gets an old or slow answer**: an old answer long after a new score, or a
   slow first answer after a quiet spell.

## Why the replay is not enough

The replay took about an hour of a recorded match day (138 of its 1,572 matches) and
pushed those matches into a spare copy of the row store.

| | A real match day | The replay |
|---|---|---|
| What runs | The whole pipeline: ask The Blue Alliance, compute, write pages, send rows | A separate program that only recomputes ratings and sends rows |
| Pace | A publish at most every five minutes, holding every match scored since the last: about 9 on that day's average, up to 25 at its peak | A publish per minute of match time, about 2 matches each, back to back |
| The Blue Alliance | Asked at every publish, and it can be slow | Never asked |
| Rankings and alliances | Change through the day | Left at their final values |
| Clients | Reading the same row store throughout | About 540 test lookups, nothing like real traffic |
| The code | What is live now | What was live on Thu 2026-12-17, before two later ships changed how rows are sent and how lists are read |

It showed two things. A scored match changes about 1,170 rows, which matches the design.
And a replay publish of about 2 matches took 9 seconds on average and 22 at worst to send,
against the 15-second send limit, the time a publish may spend sending its rows. A real publish holds several times as many
matches, plus ranking rows the replay left out.

**So risk 1 is not only a week 1 matter.** A busy publish in an ordinary week may pass its
send limit. Since measured and modelled
([staying current on a match day](2026-12-17-server-on-cloudflare-staying-current.md)):
on that Saturday it happens at nearly every publish, and a score reaches the API hours
late, not minutes. That page sets out the remedy for the owner to choose.

## The match-day rehearsal

```mermaid
flowchart TB
    rec["Recorded match day<br/>Sat 2026-03-21"] --> tba["Stand-in for<br/>The Blue Alliance"]
    tba --> pipe["The real pipeline,<br/>every five minutes"]
    pipe --> store[("Rehearsal row store")]
    pipe --> files["Rehearsal prepared files"]
    clients["Match-day requests"] --> worker["The rehearsal Worker"]
    worker --> store
```

- **The day.** Saturday 2026-03-21, the busiest day of weeks 2 to 8 in the 2026 season
  (1,572 scored matches).
- **The Blue Alliance** is replaced by a stand-in that serves the recorded match day: a
  score appears at its match's recorded time. Real scores arrive later, in clumps,
  and are sometimes corrected. That pattern was not recorded, so the stand-in delays and
  clumps scores on purpose for part of the run, and answers slowly for part of it.
- **The pipeline** is production's own code on its own machine of production's size,
  started every five minutes as production starts it. Production is not slowed and its
  data is not touched. The rehearsal sets the addresses the pipeline uses (the stand-in, a
  rehearsal row store, a rehearsal place for prepared files) and three more things: the date
  the pipeline believes it is, the data it starts from (the season as it stood that
  morning), and which season counts as current.
- **Clients.** No match-day traffic has ever been recorded: the mirror's traffic log
  begins in July. The rehearsal sends the recorded off-season traffic at several times its rate,
  plus requests written to ask for the day's own events, teams and matches as they are
  scored, plus bursts like those the heaviest real clients send. The requests go through
  Cloudflare's cache as public requests do, to **the rehearsal Worker**: the API Worker's
  code from the same commit, as its own Worker script at its own address, so production's
  Worker and row store are never touched.
- **Pace.** The busiest hours run at the real pace. The rest of the day may run faster,
  which is harder on writing. Pass rules 1 to 3 below are judged on the real-pace hours
  only, pass rule 4 on the whole day.

**It passes when all of these hold:**

1. Every publish ends before the next is due, so none is skipped.
2. Clients' answers stay inside the targets while publishes write: 2 seconds for ordinary
   requests, 5 seconds for 1,000-row pages, at the 99th percentile.
3. A new score is visible through the API within six minutes of appearing at the
   stand-in: one publish period of five minutes, plus the one minute an answer is allowed
   to stay cached. A cycle of 200 s or more cannot meet this. Its bound becomes whatever
   the owner promises under the requirement of Tue 2026-12-22, that the API is never more
   than five minutes behind The Blue Alliance
   ([the five-minutes page](2026-12-22-api-five-minutes-behind.md)).
4. At the end, the rehearsal row store equals the pipeline's tables, row for row.

**It also reports one figure for the owner to judge**, which does not by itself fail the
rehearsal: how many publishes passed their send limit and left owed rows, and how late each
such score reached the API. After phase 4 there is no send limit, and the figure
is how many publishes had not sent all their rows before the next was due.

**What it still does not show:**

- What real clients ask on a match day. The written requests are a reasoned guess until
  the first real one.
- The Blue Alliance's real behaviour, beyond the slowness and clumping put in on purpose.
- Week 1, when every match moves every team's rating and a publish is far larger. Week 1
  needs a remedy before the season (the three recorded remedies are under "Reminders").
  The same rehearsal, pointed at a week 1 day, is how the week 1 remedy will be proven.

## When the match-day rehearsal is run

It is a repeatable command, run at each point where what it proves could change:

1. **As soon as it is built**, with the pipeline still at Google. This run gates the start
   of phase 4. If it fails only on late scores (the figure above), the owner judges it,
   and phase 4 may go ahead as the remedy.
2. **After the pipeline moves to Cloudflare** (phase 4), inside the seven days in which
   phase 4 still has a way back. The pipeline then runs on different machines, so the
   timing must be proven again.
3. **Before Google is removed** (phase 6), as the last gate, together with a week 1 day
   once the week 1 remedy exists.

A run (a second machine of production's size and a second row store, for a day) is
estimated at $5 to $13, the first at $16, almost all of it rows written to the rehearsal
row store ([the rehearsal's design](../specs/2026-12-21-match-day-rehearsal-design.md)).

## The decision: does the cutover wait for the match-day rehearsal

**What the cutover is.** One switch that makes the API Worker answer real clients. While
Google still runs, it can be turned back by one ship. That has not yet been tried.

**What is known today.** On December's traffic no wrong answer of the API Worker is
known, and paced requests are inside the latency targets at the 99th percentile. The
latency verdict as a whole is still open (the overview, "What stands between now and the
cutover"). Nothing is known about a real match day on the code that is live.

**Option A: the cutover waits.** The match-day rehearsal is built and passed first. It
becomes the cutover's condition in place of "a scored-match publish seen in production".
The cutover then happens with a match day already proven, and waits for the largest
remaining piece of work.

**Option B: the cutover does not wait.** The condition about a scored-match publish moves
from the cutover to the match-day rehearsal, which gates phase 4 and phase 6. So do the
two steps of phase 1 that the rehearsal replaces (below): at the cutover, how soon a new
score shows through Cloudflare's cache is then unproven. The other open conditions of the
cutover still apply. Real clients move sooner, and December's
traffic keeps testing the API Worker while the rehearsal is built. If the rehearsal then
fails, clients are already on the API Worker: the fix must land, or the switch be turned
back, before the first match day.

**Decided by the owner, Mon 2026-12-21: Option A.** The cutover waits for the match-day
rehearsal. The owner's reason: the cutover must not move clients onto an architecture
that cannot stay current on a match day. Before the rehearsal is built, one question is
answered first, from measurement: whether owed rows can keep falling further behind on a
busy day without ever catching up. Its findings are a page of their own.

**Where it stands** (Tue 2026-12-22 23:00 PT). Built and shipped, with no change for
production. Its local runs pass: a median of 4,908 rows a publish with scores, a peak of
8,475, 272 rows a scored match (the replay's 1,170 counted re-predicted matches of events
weeks away, rows that did not exist that day), all 1,572 matches, the row store equal at
the end. By the owner's decision of Tue 2026-12-22 it runs with the storage key production
already uses, not a new one: a process given a rehearsal setting refuses to start unless
its buckets, row store and Sentry project are the rehearsal's own, and the one storage
client refuses any bucket but its own (the fourteenth ship).

Its first real run, Tue 2026-12-22 11:58 to 21:51 PT, cost about $5. Rules 2 and 4
passed: clients were never slowed by the writing (ordinary answers 0.26 s, 1,000-row pages
0.74 s at the 99th percentile) and all 121 tables ended equal. Rules 1 and 3 failed:
cycles took a median of 207 s and up to 379 s of the 300 s between ticks, and 332 of 720
scores reached the API late (longest 27 min 45 s). A defect did the most damage: the
payment of owed rows ran after the tick had answered, when the service gets no processor,
and three times held the pipeline for about half an hour. Its fix and the report's fixes
are being shipped, with a second real run after them, under way at the time of writing
([the progress file](2026-12-17-server-on-cloudflare-progress.md), "The match-day
rehearsal's first real run, Tue 2026-12-22").

## The out-of-date steps of phase 1

Phase 1 ended with four verification steps not done. One, the comparison of every row of
the row store with the pipeline's tables, now holds. The other three guard risks in the
list above, and the plan as written no longer fits them. This is what replaces each.
Approving this page confirms the three replacements.

| The step was about | The risk | What is done instead |
|---|---|---|
| A slow first answer after a quiet spell (its command no longer exists) | Risk 4 | The burst work found part of the cause: the row store sleeps after 10 seconds without a call and wakes in under a second. Whether that is all of it is not known. Real slow requests already record whether they were a first answer after a quiet spell, and the report of slow requests by cause, listed below, shows how often it happens and how slow it is |
| Old answers held in Cloudflare's cache after a publish (waits on a permission) | Risk 4 | The match-day rehearsal's third pass rule |
| Every publish checked against the pipeline's tables (the list of checked publishes has three gaps) | Risk 3 | The match-day rehearsal's fourth pass rule, and the existing comparison of every row of the row store with the pipeline's tables, run once more as the last act before the cutover. It found no difference on Mon 2026-12-21 |

## The smaller open items

On Mon 2026-12-21 the owner decided: the limits act before the cutover, with logging of
their effect; slow requests, bursts and The Blue Alliance's time-outs are handled by
logging, not by further changes; no second row store; a past season's failure that never
changes is handled once, not raised every day. Each item below is a small change, shipped
with the limits turned on in the eighth and ninth ships. Where a detail was open, the
choice made is stated, so the owner can change it.

| Item | What is built | Choice made |
|---|---|---|
| Limits turned on | A client over its limit is queued, then refused. Each client's state is already logged to Sentry as a log line, not an error. The line gains whether the client was near a limit, and a report shows who was queued or refused and for how long | "Near a limit" means 4 requests in flight (the limit itself) or 480 or more a minute (the limit is 600) |
| Slow requests | A report that groups every slow request of real clients by cause: queued by the limits, waiting behind a write, a sort of a whole table, a deep offset, a first answer after a quiet spell | "Slow" stays at 1 second for every request, the line already logged, so more is seen, not less |
| Bursts and waves | The row store records how long each request waited for its turn, apart from how long its own work took, so the cost of waves to other clients can be read from real traffic | None |
| The Blue Alliance time-outs | A time-out's log line gains its cause and the time it took, so a slow answer can be told from a network fault | Log only, no mail, like the mirror's other warnings that are not failures |
| Log lines lost when Cloudflare ends an instance | Stopping the loss needs a change of architecture, so it is not built. Latency is judged from the per-request lines, which are complete, and the lossy summary lines are treated as a lower bound | The latency verdict is read from the complete lines; it was read so on Mon 2026-12-21 night |
| The 2010 failure | The Blue Alliance lists 6 of the 8 alliances for one 2010 event, and always has. Such a case is recorded once as known, matched to the exact data, and is raised again only if the data changes | A person records each known case. Nothing is accepted automatically |

Done on Mon 2026-12-21: the rate limiting rule on the legacy API address is removed.
Every Sentry issue is closed with its cause; none was open at 23:29 PT. Season 2010 was
processed again with the known-failures list in place, and the failure check has passed
since. The uptime monitor already watched the public address.

## Reminders

- **Replace the legacy account's Cloudflare token before the cutover ship.** That ship
  uses it. Create a new token in the legacy account with the old one's permissions, store
  it under the same name, open new agent shells, let the next ship's permission step
  prove it, then revoke the old one.
- **Week 1** needs one of the three recorded remedies before the season: moving the pipeline
  to Cloudflare (phase 4), which lifts the send limit; moving the season's score
  average every 15 minutes instead of at every publish; or storing ratings relative to
  that average. This is to be looked at after the cutover.

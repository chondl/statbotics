# The mirror's server on Cloudflare: proving a match day before the season

Written Mon 2026-12-21. Read after [the overview](2026-12-17-server-on-cloudflare-overview.md),
whose terms this page uses. It answers the owner's question: how to prove that a match
day in weeks 2 to 8 works, without waiting for the season. It proposes one new test,
**the match-day rehearsal**, asks for one decision, and at the end lists what is being
done about the smaller open items.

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
the page files and sends the changed rows to the row store. A publish that runs long makes
the next one wait. Clients keep asking the whole time. Four things can go wrong, and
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
| Pace | A publish at most every five minutes, holding every match scored since the last: roughly 13 on that day's average, more at its peak | A publish per minute of match time, about 2 matches each, back to back |
| The Blue Alliance | Asked at every publish, and it can be slow | Never asked |
| Rankings and alliances | Change through the day | Left at their final values |
| Clients | Reading the same row store throughout | About 540 test lookups, nothing like real traffic |
| The code | What is live now | What was live on Thu 2026-12-17, before two later ships changed how rows are sent and how lists are read |

It showed two things. A scored match changes about 1,170 rows, which matches the design.
And a replay publish of about 2 matches took 9 seconds on average and 22 at worst to send,
against the 15 seconds a publish is allowed. A real publish holds several times as many
matches, plus ranking rows the replay left out.

**So risk 1 is not only a week 1 matter.** A busy publish in an ordinary week may pass its
15 seconds. When that happens nothing breaks: the unsent rows become owed rows and are
sent by the next publish, so a score reaches the API five or ten minutes late. Whether
that happens, and how often, is not known. It is the first thing the match-day rehearsal
measures. If it happens often, the remedy is the one already recorded for week 1.

## The match-day rehearsal

```mermaid
flowchart TB
    rec["Recorded match day<br/>Sat 2026-03-21"] --> tba["Stand-in for<br/>The Blue Alliance"]
    tba --> pipe["The real pipeline,<br/>every five minutes"]
    pipe --> store[("Rehearsal row store")]
    pipe --> files["Rehearsal page files"]
    clients["Match-day requests"] --> worker["The API Worker"]
    worker --> store
```

- **The day.** Saturday 2026-03-21, the busiest day of weeks 2 to 8 in the 2026 season
  (1,572 scored matches).
- **The Blue Alliance** is replaced by a stand-in that serves that day as the record shows
  it: a score appears at its match's recorded time. Real scores arrive later, in clumps,
  and are sometimes corrected. That pattern was not recorded, so the stand-in delays and
  clumps scores on purpose for part of the run, and answers slowly for part of it.
- **The pipeline** is production's own code on its own machine of production's size,
  started every five minutes as production starts it. Production is not slowed and its
  data is not touched. The rehearsal sets the addresses the pipeline uses (the stand-in, a
  rehearsal row store, a rehearsal place for page files) and three more things: the date
  the pipeline believes it is, the data it starts from (the season as it stood that
  morning), and which season counts as current.
- **Clients.** No match-day traffic has ever been recorded: the mirror's records begin in
  July. The rehearsal sends the recorded off-season traffic at several times its rate,
  plus requests written to ask for the day's own events, teams and matches as they are
  scored, plus bursts like those the heaviest real clients send. The requests go through
  Cloudflare's cache as public requests do.
- **Pace.** The busiest hours run at the real pace. The rest of the day may run faster,
  which is harder on writing. The timing rules below are judged on the real-pace hours
  only.

**It passes when all of these hold:**

1. Every publish ends before the next is due, so none is skipped, and its rows are sent
   inside the 15 seconds allowed with no owed rows. A run that owes rows is not hidden:
   the count of such publishes and the delay to each score is the result, and the owner
   judges it.
2. Clients' answers stay inside the targets while publishes write: 2 seconds for ordinary
   requests, 5 seconds for 1,000-row pages, at the 99th percentile.
3. A new score is visible through the API within one publish period plus the one minute an
   answer may be cached: six minutes from the publish that carries it.
4. At the end, the rehearsal row store equals the pipeline's tables, row for row.

**What it still does not show:**

- What real clients ask on a match day. The written requests are a reasoned guess until
  the first real one.
- The Blue Alliance's real behaviour, beyond the slowness and clumping put in on purpose.
- Week 1, when every match moves every team's rating and a publish is far larger. Week 1
  needs its own fix before the season. The same rehearsal, pointed at a week 1 day, is how
  that fix will be proven.

## When the match-day rehearsal is run

It is a repeatable command, run at each point where what it proves could change:

1. **As soon as it is built**, with the pipeline still at Google and the API on
   Cloudflare.
2. **After the pipeline moves to Cloudflare** (phase 4). The pipeline then runs on
   different machines, so the timing must be proven again.
3. **Before Google is removed** (phase 6), as the last gate, together with a week 1 day
   once the week 1 fix exists.

## The decision: does the cutover wait for the match-day rehearsal

**What the cutover is.** One switch that makes the API Worker answer real clients. While
Google still runs, it can be turned back by one ship. That has not yet been tried.

**What is known today.** On December's traffic no wrong answer of the API Worker is known
and the measured latency is inside the targets. Nothing is known about a real match day on
the code that is live.

**Option A: the cutover waits.** The match-day rehearsal is built and passed first. It
becomes the cutover's condition in place of "a scored-match publish seen in production".
The cutover then happens with a match day already proven, and waits for the largest
remaining piece of work.

**Option B: the cutover does not wait.** The condition about a scored-match publish moves
from the cutover to the match-day rehearsal, which gates phase 4 and phase 6. The other
open conditions of the cutover still apply. Real clients move sooner, and December's
traffic keeps testing the API Worker while the rehearsal is built. If the rehearsal then
fails, clients are already on the API Worker: the fix must land, or the switch be turned
back, before the first match day.

**Recommendation: Option B.** No match is scored before the season, so the match-day risks
cannot occur in between, and the rehearsal gates every step that cannot be undone.

**Not known.** How much building the stand-in takes. The record holds each match's time.
Whether it holds enough to show rankings and alliances as they changed through the day,
and whether the pipeline accepts a set date and starting data without change, are looked
at first. The result comes back to the owner before anything is built.

## The out-of-date steps of phase 1

The overview lists verification steps of phase 1 that were never done. Three guard risks
in the list above, and the plan as written no longer fits them. This is what replaces
each. Approving this page confirms the three replacements.

| The step was about | The risk | What is done instead |
|---|---|---|
| A slow first answer after a quiet spell (its command no longer exists) | Risk 4 | The cause was found during the burst work and fixed. Real slow requests already record whether they were a first answer after a quiet spell, and the report of slow requests by cause, listed below, keeps that visible |
| Old answers held in Cloudflare's cache after a publish (waits on a permission) | Risk 4 | The match-day rehearsal's third pass rule |
| Every publish checked against the pipeline's tables (three gaps in the record) | Risk 3 | The match-day rehearsal's fourth pass rule, and the existing comparison of every row of the row store with the pipeline's tables, run once more as the last act before the cutover. It found no difference on Mon 2026-12-21 |

## The smaller open items

These follow the owner's decisions of Mon 2026-12-21. Each is a small change. They ship
together, with the limits turned on, before the cutover. Where a detail was open, the
choice made is stated, so the owner can change it.

| Item | What is built | Choice made |
|---|---|---|
| Limits turned on | A client over its limit is queued, then refused. Each client's state is already logged to Sentry as a log line, not an error. The line gains whether the client was at a limit, and a report shows who was queued or refused and for how long | "Close to a limit" means 4 requests in flight, or 480 or more a minute (the limits are 4 and 600) |
| Slow requests | A report that groups every slow request of real clients by cause: queued by the limits, waiting behind a write, a sort of a whole table, a deep offset, a first answer after a quiet spell | "Slow" stays at 1 second for every request, the line already logged, so more is seen, not less |
| Bursts and waves | The row store records how long each request waited for its turn, apart from how long its own work took, so the cost of waves to other clients can be read from real traffic | None |
| The Blue Alliance time-outs | A time-out's log line gains its cause and the time it took, so a slow answer can be told from a network fault | Log only, no mail, as for the other notes |
| Log lines lost when Cloudflare ends an instance | Stopping the loss needs a change of architecture, so it is not built. Latency is judged from the per-request lines, which are complete, and the lossy summary lines are treated as a lower bound | The earlier latency verdict was read from the lossy lines. It is re-read from the complete lines before the cutover |
| The 2010 failure | The Blue Alliance lists 6 of the 8 alliances for one 2010 event, and always has. Such a case is recorded once as known, matched to the exact data, and is raised again only if the data changes | A person records each known case. Nothing is accepted automatically |

Done on Mon 2026-12-21: the rate limiting rule on the legacy API address is removed, and
14 of 16 open Sentry issues are closed with their cause. The uptime monitor already
watched the public address.

## Reminders

- **Replace the legacy account's Cloudflare token before the cutover ship.** That ship
  uses it. Create a new token in the legacy account with the old one's permissions, store
  it under the same name, open new agent shells, let the next ship's permission step
  prove it, then revoke the old one.
- **Week 1** needs one of three recorded remedies before the season: moving the pipeline
  to Cloudflare (phase 4), which lifts the 15-second allowance; moving the season's score
  average every 15 minutes instead of at every publish; or storing ratings relative to
  that average. This is to be looked at after the cutover.

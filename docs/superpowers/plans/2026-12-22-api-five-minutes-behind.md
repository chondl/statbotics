# The API at most five minutes behind The Blue Alliance

Written Tue 2026-12-22, from the match-day rehearsal's records up to 17:06 PT that day,
while its first real run was still going. Read after
[the overview](2026-12-17-server-on-cloudflare-overview.md), whose terms this page uses
(publish, tick, cycle, row store, sending step, send limit, owed rows, payment, the
match-day rehearsal, the cutover). How each figure was obtained is in
[the details](2026-12-22-api-five-minutes-behind-details.md).

## The answer

**Five minutes can be met only on paper, by 11 seconds, and only while every send
succeeds.** No design that meets it has run; its figures are modelled, or are the longest
seen so far in one unfinished run. The owner chooses between three things: **the
repairs**, small, which keep the API at about 11 minutes behind at worst; **rows first**, a
large redesign that meets five minutes in the model with 11 seconds to spare in weeks 2 to
8, misses by up to a minute in week 1 at the slower estimate, and reaches 6.4 minutes when
a send fails; or **scores at once**, which brings a score itself within 2.8 minutes but
shows it before the ratings it moves, which exact answers (defined below) forbid, and
leaves those ratings at 11 minutes unless rows first is built too. No design gives a bound
a little over five minutes for less: between the repairs' 11 minutes and rows first's five,
every step needs the same large change.

As built, a score can reach the API 11 minutes after The Blue Alliance (TBA) first serves
it when all goes well; around 14:35 PT on Tue 12-22 the rehearsal showed at least 47
minutes when a send failed. Rows first costs $6 to $10 a month more over a year at
Cloudflare and needs phase 4, the pipeline's move to Cloudflare, which is held. The repairs
are needed under every choice: from the cutover, production's server would stall as the
rehearsal's did.

## Terms

- **Behind**: the time from the moment TBA first serves a new score to anyone until the
  mirror's API serves it, at the worst case, never the median. TBA serves its answers
  through its own cache for up to 61 seconds, so that minute counts. The ratings, ranks and
  predictions a score moves are the mirror's own figures; this page gives them a second
  figure, **every row the score moves**.
- **Exact answers**: every answer holds the values the server would give for one publish,
  as upstream Statbotics would (the overview's requirement of identical answers). A score
  shown beside ratings it has not yet moved belongs to no publish, so it is not exact.

## What happened at the 14:35 PT tick

All times Tue 12-22, Pacific. The rehearsal ran at three times real pace then.

1. **14:00 to 14:03:09:** a cycle asked TBA's stand-in (48 s), recomputed (11 s), wrote the
   prepared files (109 s), then its other files and its snapshot, the saved state the next
   cycle starts from (10 s). Pages had the new scores.
2. **14:03:09 to 14:03:40:** the sending step sent 62 rows; then one call got no connection
   in three tries, which used up the 30-second send limit. The cycle failed with 4,890 rows
   owed. Why is not known: the rehearsal's own Worker logged nothing of that call.
3. **14:03:44 to 14:35:00:** the payment read the season's tables, a read of 2 to 9
   seconds, for 31 minutes, holding the pipeline, so seven ticks were skipped and no cycle
   ran. The evidence points to one cause: the payment runs after its tick has answered, and
   the pipeline's machine at Google gets processor time only while a request is open; the
   rehearsal's pipeline answers no API clients, and the read ended 51 ms after the 14:35
   tick's request came.
4. **14:35:51:** the payment's run, begun at 14:03:44, ended failed, having sent nothing:
   4,890 rows owed for 32 minutes, past the 15-minute bound. This is the failure reported
   at 14:35. **14:40 to 14:43:** the next cycle sent 12,822 rows in 25 seconds.

**What clients saw:** the API's scores frozen at the publish of 13:57:51 until 14:43:09 (45
minutes) and pages from 14:03 to about 14:43 (40 minutes). Seventy-one scores that appeared
from 13:56 to 14:19 were not seen within the rehearsal's 30-minute watch; the earliest
waited at least 47 minutes.

**A second stall** ran from 16:28 to 17:03, in the hour of clumped scores, through the same
long payment (28 minutes, six ticks skipped). Its send did not fail on a connection: it
stopped at 15 seconds of its 30 with 4,782 rows owed, after sending 611; the row store
logged no slow call, and the pipeline was at three quarters of its memory. Why it stopped
early is not known. So two of 28 cycles left rows owed.

**Whose defect:** the sending step's, not the stand-in's or the rehearsal's. Production's
server answers API clients all day today, so its payments get processor time; from the
cutover it answers none, like the rehearsal's pipeline.

## The chain as built

Worst case for one score, in seconds.

| Link | Worst | How known |
|---|---|---|
| TBA's own cache | 61 | TBA's answers' headers; that the mirror's requests meet it is believed |
| Waiting for the next tick | 300 | the tick's period; measured 298 |
| A tick skipped behind work under way | 0, plus 300 each | no cycle passed 300 s; the two payments skipped 13 of 42 ticks |
| The cycle, its send at the end | 283 | the run's longest, 268 (median 206), with TBA's 85 in place of the stand-in's 70 |
| of it: asking TBA | 85 | production's longest in December; the stand-in's 70 (median 48) |
| of it: recomputing | 14 | measured (median 10) |
| of it: files and snapshot | 200 | measured longest: files 164 (median 105), other files 14, snapshot 25 |
| of it: the send | 32 | measured (median 16); limit 30 s |
| The API's cache | 30 | the code (not the minute the staying-current page assumed); measured up to 31 |
| **Total** | **674 (11.2 min)** | the calm real-pace hour measured: median 5.8, 90% 8.0, longest 9.3 min |

Each step's longest came from a different cycle. The five-minute tick alone uses the whole
allowance. Beside it, a page can show a score about 40 seconds before the API, then waits
up to a minute on Cloudflare's cached copy and a minute on the browser's. While rows were
written, ordinary answers stayed at 0.24 s at the 99th percentile (measured; too few
1,000-row pages to judge them).

## The levers

What each change does to the worst case; the details hold the full list.

| Change | Saves, seconds | Cost or risk |
|---|---|---|
| A minute's asking while matches are played, only those events, all at once (phase 4's design) | 240 | up to about 110 small requests to TBA a minute |
| A cycle that follows at once when a change came in, instead of skipping ticks | up to 60 | the machine busy all match day |
| The payment made inside a request and bounded, or left to the next cycle | the 30 to 47 minute tail | small |
| The cycle asks TBA only for what changed, many at once | about 75 (modelled) | TBA's tolerance not known |
| Rows sent first, matches first, in a process of their own | 200 | pages keep up only with a processor and memory of the send's own |
| Files written by a lane of their own from the newest finished cycle, so no cycle waits for files | about 200 | up to three cycles' data in memory: a 12 GiB machine, not known to suffice |
| A scored match's row written at once, from TBA's answer | the whole cycle | the score shows before its ratings: not exact |
| TBA's webhooks: a signed post for every score update (verified on TBA's documentation) | up to 121 when one arrives | no stated retry or delivery guarantee, so the worst case stays the minute's asking |

## Three designs

These are not the staying-current page's options A to C.

- **The repairs** (small to medium): the payment repaired, a minute's asking, back-to-back
  cycles, and a 60-second send limit. Stalls end; the worst case stays: a change that just
  missed a cycle waits for the rest of it and a whole next one. Pages wait up to 60 seconds
  more when the row store is slow. Runs at Google now.
- **Rows first** (large): the repairs, plus asking TBA only for what changed; then each
  cycle sends its rows, matches first, in a process of its own; files are written by a lane
  of their own from the newest finished cycle, and the next cycle starts as soon as the
  last one's rows are committed. If a cycle had to wait for the last one's files, the worst
  case would be 495 seconds. Needs 4 processors and 12 GiB, so phase 4.
- **Scores at once** (large): the repairs, plus the minute's asking writing a scored match's
  answer from TBA's own answer, before the cycle writes the finished row. Alone it leaves
  every row the score moves at the repairs' 11 minutes. Runs at Google or at Cloudflare.

| Worst case, seconds | As built | Repairs | Rows first | Scores at once |
|---|---|---|---|---|
| Every row the score moves, weeks 2 to 8 | 674 | 679 | 289 | 679 (289 with rows first) |
| The score alone, weeks 2 to 8 | 674 | 679 | 289 | 166, not exact |
| The same with one failed send | 47 min seen | about 990 | 383 | 166 |
| Every row, week 1 (18,000 rows a publish) | tens of minutes | 715 to 755 | 292 to 357 | as repairs or rows first |
| Margin to five minutes, every row, weeks 2 to 8 | short by 374 | short by 379 | 11 | short by 379 (11) |

Week 1 under rows first depends on how fast 18,000 rows send, which nothing has measured:
36 seconds at this run's rate gives 292; 50 to 70 seconds, the staying-current page's
model, gives 317 to 357, over five minutes. What would bring week 1 inside: fewer rows a
publish there, by one of the overview's week 1 remedies.

## The decision: how to meet five minutes

**What it is.** The requirement that the API never be more than five minutes behind TBA.
**What the code does today.** Worst case 11.2 minutes, 47 or more when a send fails
(measured in the rehearsal); typical 5.8 minutes in its calm hour.

| Option | Cost a month over a year | A user of the API sees | A page visitor sees | Size |
|---|---|---|---|---|
| The repairs | Google about $4 more; Cloudflare within the design's $19 to $48 (to $51 with the $3) | about 11 min at worst, no more 45-minute stalls | no more 40-minute stalls; up to 60 s later when the row store is slow | small to medium |
| Rows first | Cloudflare $25 to $58, to $61 with the overview's $3 found in the build; Google about $18 more | 4.8 min at worst on paper, 6.4 when a send fails, 5.3 to 6 in week 1 at the slower estimate | pages modelled no later than today | large, after phase 4 |
| Scores at once | as the repairs, plus cents | scores within 2.8 min, not exact; ratings 11 min | as the repairs | large |

**Recommendation: rows first, at Cloudflare after phase 4, with the repairs at Google
first.** It is the only design that can meet five minutes with exact answers. Its margin is
seconds and holds only while sends succeed, and its cost passes $50 a month if the design's
own cost lands above about $40 to $44. Choosing it is also giving phase 4 its go-ahead;
until then the API stays at the repairs' 11 minutes. Scores at once is the step to add if
the owner accepts answers that are not exact for up to one cycle.

**Measured** in the run, still in progress: each cycle's steps, owed rows, skipped ticks,
score-to-API times, the cache's delay, answers while writing. **Modelled:** asking TBA in
about 10 seconds, the files' own lane, every design's chain, every cost. **Not known:** why
the send of 14:03 got no connection and why the send of 16:28 stopped at half its limit;
week 1's send time; how fast TBA answers many requests at once; whether up to three cycles'
data fit in 12 GiB (the run reached 6.4 GB of 8 with one); whether TBA's 61-second cache
applies to the mirror's requests; the rehearsal's slow hour, still to come. The rehearsal's
own report also cannot yet be trusted on whether every cycle ended in time: it found none
of the 30 cycle endings that Sentry holds.

**What the rehearsal must measure:** for any design, each cycle's steps, the send, owed
rows and every score's time from the stand-in to the API, its longest included; for rows
first also a cycle's start to its rows committed, peak memory, and pages no later than
today; for scores at once that the finished row always replaces the early one; then a week
1 day, which settles its send time.

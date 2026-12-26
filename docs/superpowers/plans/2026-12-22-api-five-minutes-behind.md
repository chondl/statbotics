# The API at most five minutes behind The Blue Alliance

Written Tue 2026-12-22, from the match-day rehearsal's records up to 17:06 PT that day,
while its first real run was still going. Read after
[the overview](2026-12-17-server-on-cloudflare-overview.md), whose terms this page uses
(publish, tick, cycle, row store, sending step, send limit, owed rows, payment, the
match-day rehearsal, the cutover). How each figure was obtained is in
[the details](2026-12-22-api-five-minutes-behind-details.md).

## The answer

**No design on this page keeps the API within five minutes in the worst case; the best,
rows first, comes to 5.4 minutes, and only while every send succeeds.** Adding two small
changes to it, asking TBA every 30 seconds and letting the API hold an answer 5 seconds
instead of 30, brings it to 4.5 minutes on paper, with 32 seconds to spare in weeks 2 to 8,
and in week 1 only if its sends keep this run's speed. Every figure here is modelled from
the longest step times seen in one unfinished run; nothing that meets five minutes has run.

What each design can promise, at the worst case, with every step at its longest at once:

| Design | Weeks 2 to 8 | One failed send | Week 1 |
|---|---|---|---|
| As built | 17 min | no bound (47 min or more seen) | no bound |
| **The repairs**: small | 15 min | 22 min | 15 min, or no bound if a send needs over 60 s |
| **Rows first**: large | 5.4 min | 7.2 min | 5.4 to 6.5 min |
| Rows first with the two small changes | 4.5 min | 6.3 min | 4.5 to 5.6 min |
| **Scores at once**: large | the score 2.8 min, not exact; its ratings as the repairs | the score 2.8 min | the score 2.8 min |

The owner's choice is between promising about 15 minutes with the repairs alone; five
minutes in weeks 2 to 8 on paper with rows first and the two small changes, a large change
with a thin margin; or scores at once, which shows a score before the ratings it moves and
so bends exact answers (defined below). Week 1 meets five minutes only if its 18,000-row
sends keep this run's speed, which nothing has measured; otherwise it needs fewer rows a
publish, by one of the overview's week 1 remedies. The repairs are
needed under every choice: from the cutover, production's server would stall as the
rehearsal's did around 14:35 PT on Tue 12-22.

## Terms

- **Behind**: the time from the moment The Blue Alliance (TBA) first serves a new score to
  anyone until the mirror's API serves it, at the worst case. TBA serves its answers
  through its own cache for up to 61 seconds, so that minute counts. A score also moves
  ratings, ranks and predictions, the mirror's own figures; the bounds above are for every
  row the score moves, since a score's row alone is served only at its publish's commit.
- **Exact answers**: every answer holds the values the server would give for one publish,
  as upstream Statbotics would (the overview's requirement of identical answers). A score
  shown beside ratings it has not yet moved belongs to no publish, so it is not exact.
- **Worst case**: every link at its longest seen or allowed, added up, never a median and
  never a single cycle's total in place of its parts.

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
   4,890 rows owed for 32 minutes, past the 15 minutes after which owed rows count as a
   failure. This is the failure reported at 14:35. **14:40 to 14:43:** the next cycle sent
   12,822 rows in 25 seconds.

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

| Link | Worst, s | How known |
|---|---|---|
| TBA's own cache | 61 | TBA's answers' headers; that the mirror's requests meet it is believed |
| Waiting for the tick that will see the score | 590 | 300 to the next tick, and 290 more: a cycle over 300 s makes that tick skip |
| The cycle, to its send's end | 361 | the sum of its steps' longest, below; the longest whole cycle seen was 268 |
| of it: the tick's probe; asking TBA | 10; 85 | measured; production's longest in December (the stand-in's 70) |
| of it: recomputing, with averages and wins | 15 | measured |
| of it: files, other files, snapshot | 164; 14; 25 | measured |
| of it: the send; the time between steps | 32; 16 | measured; the send's limit 30 s |
| The API's cache | 30 | the code (not the minute the staying-current page assumed); measured up to 31 |
| **Total** | **1,042 (17 min)** | 674 with the longest cycle seen; measured in the calm real-pace hour: median 5.8, 90% 8.0, longest 9.3 min |

The worst case adds each step's longest because nothing stops them coinciding; no cycle
seen did. Beside the API, a page shows a score about 40 seconds earlier, then waits up to a
minute on Cloudflare's cached copy and a minute on the browser's. While rows were written,
ordinary answers stayed at 0.24 s at the 99th percentile (measured; too few 1,000-row pages
to judge them).

## The levers

What each change does to the worst case; the details hold the full list.

| Change | Saves, seconds | Cost or risk |
|---|---|---|
| A minute's asking while matches are played, only those events, all at once (phase 4's design) | about 520 | up to about 110 small requests to TBA a minute |
| Back-to-back cycles: a cycle follows at once when a change came in, instead of skipping ticks | removes skipped ticks | the machine busy all match day |
| The payment made inside a request and bounded, or left to the next cycle | the 30 to 47 minute tail | small |
| The cycle asks TBA only for what changed, many at once | about 75 (modelled) | TBA's tolerance not known |
| Rows sent first, matches first, in a process of their own | about 200 a cycle | pages keep up only with a processor and memory of the send's own |
| Files written by a lane of their own from the newest finished cycle, so no cycle waits for files | about 200 | up to three cycles' data in memory: a 12 GiB machine, not known to suffice |
| Asking every 30 seconds instead of 60 | 30 | twice the requests to TBA, whose tolerance is not known |
| The API holding an answer 5 seconds after a commit instead of 30 | 25 | a read of the publish number every 5 s per Worker instance, inside the plan |
| A scored match's row written at once, from TBA's answer | the whole cycle | the score shows before its ratings: not exact |
| TBA's webhooks: a signed post for every score update (verified on TBA's documentation) | up to 121 when one arrives | no stated retry or delivery guarantee, so the worst case stays the asking's |

## Three designs

These are not the staying-current page's options A to C. Each figure is the sum of worsts.

- **The repairs** (small to medium): the payment repaired, a minute's asking, back-to-back
  cycles, and a 60-second send limit. A change that just missed a cycle's asking waits for
  the whole of it (380 s with a 60 s send) and then its own: 15 minutes. In week 1, if a
  send needs more than 60 seconds, part of every publish's rows stays owed through play.
- **Rows first** (large): the repairs, plus asking TBA only for what changed; each cycle
  then sends its rows, matches first, in a process of its own, and commits about 80 seconds
  after it starts (asking 10, recomputing 15, planning 4, send 36, time between steps 16);
  files are written by a lane of their own from the newest finished cycle, so the next
  cycle never waits for files. Without that lane a change would wait for the files too:
  8.8 minutes. A failed send costs its tries and one more cycle. Needs 4 processors and 12
  GiB: at Google on a larger machine, or at Cloudflare after phase 4.
- **Scores at once** (large): the repairs, plus the minute's asking writing a scored match's
  answer from TBA's own answer, before the cycle writes the finished row. It holds only
  while that write succeeds; the ratings stay at the repairs' 15 minutes unless rows first
  is built too.

**What would reach five minutes beyond these.** Rows first plus the 30-second asking and
the 5-second hold: 268 seconds in weeks 2 to 8, small additions whose risk is TBA's
tolerance of twice the requests. Week 1: 268 seconds if its sends keep this run's speed,
296 to 336 at the staying-current page's slower model; at the slower figure it needs fewer
rows a publish as well. Cycles that do
not recompute the whole season would save only about 15 seconds of recomputing twice,
because the season's recompute is short; the long links are waiting, files and the send.

## The decision: what to promise

**What it is.** The requirement that the API never be more than five minutes behind TBA.
**What the code does today.** 17 minutes at the worst case when sends succeed, no bound
when one fails (the rehearsal saw 47 minutes or more); typical 5.8 minutes.

| Option | Cost a month over a year | A user of the API sees | A page visitor sees, worst case | Size |
|---|---|---|---|---|
| The repairs | Google about $4 more; Cloudflare within the design's $19 to $48, or to $51 with the overview's $3 found in the build | 15 min at worst, no more stalls | 16 min, against 18 as built | small to medium |
| Rows first with the two small changes | Cloudflare after phase 4 $25 to $61; Google, no phase 4, about $18 more | 4.5 min on paper in weeks 2 to 8, 6.3 when a send fails, 4.5 to 5.6 in week 1 | about 13 min, modelled | large |
| Scores at once | as the repairs, plus cents | scores within 2.8 min, not exact; ratings 15 min | as the repairs | large |

Under every option API answer times are expected to stay as measured (0.24 s for ordinary
answers at the 99th percentile while writing), with up to twice as many publishes a day;
not measured for any design. Whichever is chosen also settles the rehearsal's third pass
rule, the overview's open choice of freshness rule: its bound becomes the chosen option's.

**Recommendation: the repairs now at Google, then rows first with the two small changes at
Cloudflare after phase 4.** It is the only option that can meet five minutes with exact
answers, in weeks 2 to 8 and on paper. Its margin is 32 seconds and holds only while sends
succeed; week 1 may also need a week 1 remedy. Its cost passes $50 a month if the design's own
cost lands above about $37 to $41 with the overview's $3. Choosing it at Cloudflare is also
giving phase 4 its go-ahead; until then the promise is the repairs' 15 minutes. Scores at
once is the step to add if the owner accepts answers that are not exact for up to one cycle.

**Measured** in the run, still in progress: each step's times, owed rows, skipped ticks,
score-to-API times, the cache's delay, answers while writing. **Modelled:** asking TBA in 10
seconds, the files' own lane, every design's chain, every cost. **Not known:** why the send
of 14:03 got no connection and why the send of 16:28 stopped at half its limit; week 1's
send time; TBA's tolerance of many or more frequent requests; whether up to three cycles'
data fit in 12 GiB (the run held 6.4 GB of 8 with one); whether TBA's 61-second cache
applies to the mirror's requests; the rehearsal's slow hour, still to come. The
rehearsal's own report cannot yet be trusted on whether every cycle ended in time: it found
none of the 30 cycle endings that Sentry holds.

**What the rehearsal must measure:** for any design, each step's times, the send, owed rows
and every score's time from the stand-in to the API, its longest included; for rows first
also a cycle's start to its commit, peak memory, and pages; for scores at once that the
finished row always replaces the early one; then a week 1 day, which settles its send time.

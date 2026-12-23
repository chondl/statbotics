# The API at most five minutes behind The Blue Alliance

Written Tue 2026-12-22, from the match-day rehearsal's records up to 17:06 PT that day,
while its first real run was still going. Read after
[the overview](2026-12-17-server-on-cloudflare-overview.md), whose terms this page uses
(publish, tick, cycle, row store, sending step, send limit, owed rows, payment, the
match-day rehearsal, the cutover). How each figure was obtained is in
[the details](2026-12-22-api-five-minutes-behind-details.md).

## The answer

**Yes for every score, but not as built and not by tuning.** As built, a score can reach
the API 11 minutes after The Blue Alliance (TBA) first serves it when all goes well, and
the rehearsal showed at least 47 minutes when a send fails. Five minutes holds in the worst
case only if the API's rows stop waiting behind the prepared files and behind the cycle
before them. Design B below does that: about 4.3 minutes for a score and 4.8 (4.9 in week
1) for every row the score moves, with writes exact and pages no later than today. It
costs $6 to $10 a month more over a year at Cloudflare, taking
[the design's](../specs/2026-12-16-server-on-cloudflare-design.md) estimate to $25 to $58
a month, and it is a large change. Its margin is thin (about 45 s for a score, about 10 s
for every row) and rests on speeds the rehearsal must confirm. Design C meets five minutes
with a wide margin but shows a scored match for up to one cycle before its post-match
ratings arrive, which the requirement of exact answers forbids unless the owner allows it.
Both run on Cloudflare after phase 4; at Google Design B would cost about $210 a season
more. The choice is in "The decision" below.

**Under every option one defect has to be repaired, and it would reach production at the
cutover.** Around the 14:35 PT tick the API's scores and the pages both stood still for 40
minutes; production would behave the same once its server stops answering API clients.

## What "behind" means here

**Behind** is the time from the moment TBA first serves a new score to anyone until the
mirror's API serves it, judged at the worst case, never the median. TBA serves its answers
through its own cache for up to 61 seconds, so that minute counts. The ratings, ranks and
predictions a score moves are the mirror's own figures, which TBA does not serve; this
page gives them a second figure, "every row the score moves".

## What happened at the 14:35 PT tick

All times Tue 12-22, Pacific. The rehearsal ran at three times real pace then.

1. **14:00 to 14:03:09:** a cycle asked TBA's stand-in (48 s), recomputed (11 s), wrote the
   prepared files (109 s), then its other files and its snapshot, the saved state the next
   cycle starts from (10 s). Pages had the new scores.
2. **14:03:09 to 14:03:40:** the sending step sent 62 rows; then one call got no connection
   in three tries, which used up the 30-second send limit. The cycle failed with 4,890 rows
   owed. Why the connection failed is not known: the rehearsal's own Worker logged nothing
   of that call.
3. **14:03:44 to 14:35:00:** the payment read the season's tables, a read of 2 to 9 seconds,
   for 31 minutes. It runs after the tick has answered, and the pipeline's machine at Google
   gets processor time only while a request is open; the rehearsal's pipeline answers no API
   clients, so it had almost none (the read ended 51 ms after the 14:35 tick's request
   came). It held the pipeline, so seven ticks were skipped and no cycle ran.
4. **14:35:** the read had used the whole send limit, so nothing was sent, and the tick
   failed on rows owed over 15 minutes. **14:40 to 14:43:** the next cycle sent 12,822 rows
   in 25 seconds, the owed ones with them.

**What clients saw:** API answers frozen at the publish of 13:57:51 until 14:43:09, and
pages frozen from 14:03 to about 14:43. Seventy-one scores that appeared from 13:56 to 14:19
were not visible within the rehearsal's 30-minute watch; the earliest waited at least 47
minutes. The same happened again from 16:28 to 17:03, in the hour of clumped scores.

**Whose defect:** the sending step's, not the stand-in's or the rehearsal's. Production's
server answers API clients all day today, so its payments get processor time; from the
cutover it answers none, like the rehearsal's. Separately, the rehearsal's own report says
no cycle has a finish line, though Sentry holds all 30.

## The chain as built

Worst case for one score, seconds. "Measured" is from the run in progress.

| Link | Worst | How known |
|---|---|---|
| TBA's own cache | 61 | TBA's answers' headers; that the mirror's requests meet it is believed |
| Waiting for the next tick | 300 | the tick's period; measured 298 |
| A tick skipped behind work under way | 0, plus 300 each | no cycle passed 300 s; payments skipped 13 of 42 ticks |
| The cycle, its send at the end | 268 | measured longest (median 206) |
| of it: asking TBA's stand-in | 70 | measured (median 48); production 39 to 85 in December |
| of it: recomputing | 14 | measured (median 10) |
| of it: writing the prepared files and snapshot | 200 | measured longest 164 for the files (median 105), the others 11 |
| of it: the send | 32 | measured (median 16); limit 30 s |
| The API's cache | 30 | the code; measured up to 31 |
| **Total** | **659 (11 min)** | the calm real-pace hour measured: median 5.8, 90% 8.0, longest 9.3 min |

Each step's longest came from a different cycle. The five-minute tick alone uses the whole
allowance. Beside it, a page can show a score about 40 seconds before the API, then waits
up to a minute on its edge copy and a minute on its own copy. The row store limits
nothing: it took 12,822 rows in 25 seconds while ordinary answers stayed at 0.24 s at the
99th percentile.

## The levers

What each change does to the worst case; the details hold the full list.

| Change | Saves, seconds | Cost or risk |
|---|---|---|
| A watcher asking every minute while matches are played, only those events, all at once (phase 4's design) | 240 | Up to about 110 small requests to TBA a minute |
| A cycle that follows at once when a change came in, instead of skipping ticks | up to 60 | the machine busy all match day |
| The payment made inside a request and bounded, or left to the next cycle | the 30 to 47 minute tail | small |
| The cycle asks TBA only for what changed, many at once | about 60 (modelled) | TBA's tolerance not known |
| Rows sent beside the files, matches first, no send limit | 105 to 200 | pages lose nothing only with a processor and memory of the send's own |
| The next cycle starts once the last one's rows are sent | 150 to 200 | two cycles in memory: a 12 GiB machine |
| A scored match's row sent at once by the watcher | the whole cycle | the score shows before its post-match ratings |
| TBA's webhooks: a signed post for every score update (verified on TBA's documentation) | up to 121 when one arrives | no stated retry or delivery guarantee, so the worst case stays the watcher's |

## Three designs

| Worst case, seconds | As built | A | B | C |
|---|---|---|---|---|
| A score, weeks 2 to 8 | 659 | 649 | 256 | 166 |
| Every row the score moves, weeks 2 to 8 | 659 | 649 | 289 | as A or B |
| A score, week 1 (18,000 rows a publish) | tens of minutes | about 670 | about 260 | 166 |
| Every row, week 1 | tens of minutes | about 670 | about 292 | as A or B |
| Margin to five minutes, for a score | short by 359 | short by 349 | 44 | 134 |

- **Design A, the repairs and a minute's watch** (the cheapest): the first three levers and
  no send limit. It ends the stalls, but a change that just missed a cycle still waits for
  the rest of it and a whole next one.
- **Design B, rows first, cycles overlapped**: Design A and the next three levers, on a
  machine of 4 processors and 12 GiB. Pages keep their own path, no later than today.
- **Design C, scores at once** (the widest margin): Design A, and the watcher writes a
  scored match's answer from TBA's own answer; the cycle then writes the finished row.

## The decision: how to meet five minutes

**What it is.** The requirement that the API never be more than five minutes behind TBA.

**What the code does today.** Worst case 11 minutes, and 47 minutes or more when a send
fails (measured Tue 12-22). Typical 5.8 minutes in the rehearsal's calm hour.

| Option | Cost a month over a year | What a user of the API sees | Size |
|---|---|---|---|
| Design A | Google: about $4 more; Cloudflare: inside the design's $19 to $48 | scores in about five minutes typically, eleven at worst; no more 40-minute stalls | small to medium |
| Design B (recommended) | Cloudflare: $25 to $58 in all; Google: not sensible (about $18 more) | every score and the ratings it moves within five minutes, writes exact | large |
| Design C | as Design A, plus cents | every score within three minutes; for up to one cycle a scored match shows its result before its post-match ratings | large |
| Design B with Design C | as Design B | scores within three minutes, every row within five | largest |

**Recommendation: Design B, at Cloudflare after phase 4.** It is the one design that
meets five minutes for everything a score changes without bending exact answers, and it
keeps pages at least as current as today. Its cost passes $50 a month only at the high end
of the design's own range. If the rehearsal of Design B shows too little margin, Design C
is added for scores. Design A's repairs are part of every option, and without them
production would meet the stall from the cutover.

**Measured** in the run, still in progress: every cycle and step figure, owed rows, skipped
ticks, score-to-API times, the cache's delay. **Modelled:** asking TBA in about 10 seconds,
a week 1 send of about 36 seconds at the run's 2.0 ms a row, overlapped cycles, every cost.
**Not known:** how fast TBA answers many requests at once during events; whether two
cycles fit in 12 GiB (the run reached 6.4 GB of 8 with one); why the call failed at 14:03;
whether TBA's 61-second cache applies to the mirror's requests; the rehearsal's slow hour,
still to come.

**What the rehearsal must measure:** for any design, each cycle's steps, the send, owed
rows and every score's time from the stand-in to the API, its longest included; for Design
B also a cycle's start to its rows committed, the wait behind the previous cycle, peak
memory with two cycles and pages no later than today; for Design C that the finished row
always replaces the early one; then a week 1 day.

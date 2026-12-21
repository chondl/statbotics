# The mirror's server on Cloudflare: can the row store stay current on a match day?

Written Mon 2026-12-21. Read after [the overview](2026-12-17-server-on-cloudflare-overview.md),
whose terms this page uses. It answers the owner's question before the match-day rehearsal
is built: can owed rows keep falling further behind on a busy day and never catch up? It
asks for two decisions. How each figure was obtained is in
[the details](2026-12-17-server-on-cloudflare-staying-current-details.md).

## The answer

The row store itself is fast enough, by a wide margin. What falls behind is the pipeline's
**sending step**, the part of each publish that sends changed rows to the row store: it may
take only 15 seconds, and a rule meant to keep time for its last calls wastes about half of
them. On the busiest ordinary Saturday of 2026, scores would therefore reach the API about
six hours late at the median, modelled; owed rows do not grow without limit, and the daily
sweep at about 21:30 PT clears them, but the API serves old scores all day. Given 60 seconds
instead of 15, the sending step sends every score in the publish that sees it, at every rate
the measurements allow. The tighter limit is then the pipeline's own **cycle** (the run a
**tick**, the five-minute schedule, starts when The Blue Alliance has changed: ask,
recompute, write the prepared files, publish): for the whole 2026 season it took up to 238
of the 300 seconds between ticks in December. That limit exists at Google today, with or
without Cloudflare.

| Sat 2026-03-21, the busiest day of weeks 2 to 8 | |
|---|---|
| Rows that change in a tick: typical, busiest tenth, peak | 4,200, 5,700, 7,700 |
| Rows the sending step sends in a tick today | about 3,000 (1,100 to 7,700 across the measured rates) |
| Rows the row store could take in a tick | about 400,000 |
| Seconds to send a busy tick's rows without the 15-second limit | 13 to 31 |
| Seconds of a cycle of the 2026 season (December) | 121 to 238 |

Week 1 is different: about 18,000 rows change in every tick, because each match moves the
season's average and with it every team's rating. The changes proposed below keep up with
it only at the central rates, so one of the recorded week 1 remedies is still needed.

**Measured:** the rows that change in each tick of the recorded day, and the row store's and
pipeline's speeds on the seventh ship. **Modelled:** the pipeline's own sending code run on
a clock set to those speeds, tick by tick. **Not known:** how long a cycle takes on a match
day, how fast production builds this season's rows, and real match-day traffic.

## The decision: what to do about the sending step

**Why the 15 seconds exist.** The sending step runs inside the server at Google, after the
prepared files are written, holding the pipeline's lock. Two things are protected. The
owner ruled on Thu 2026-12-17 that pages served fast outrank the API's freshness, so a slow
row store must never delay the next publish of prepared files. And the plan kept the send
short because it shares the server's two processors with the API's clients. The 15 seconds
were sized at three times the largest publish
the design foresaw (week 1, about 5 seconds); real publishes are several times larger. At
the cutover the server stops answering API clients, so the second reason ends then. The
first remains, but needs a bound, not 15 seconds: the files of the publish are already out,
and a longer send can delay only the next cycle.

**What the code does today.** Each publish and each tick's payment of owed rows gets 15
seconds; planning takes 1.5 to 3 of them and the rule above holds back 7 more. Owed rows on
the busy Saturday: 8,000 to 13,000 from mid-morning to late afternoon (modelled).

| Option | Size | A busy Saturday | Week 1 | Risk |
|---|---|---|---|---|
| A. Raise the limit to 60 s in the cutover ship, tied to the routing switch (back to 15 s if the switch is turned back) | Small: one setting made shippable (`settings.py`, `ship.env`), its tests and three guides | every score in the publish that sees it, at every measured rate | enough at the central rates, not at the slowest | the next cycle can wait up to 60 s behind a slow row store; a long cycle plus the send can make the next tick skip |
| B. Keep 15 s, keep back only what the last calls need | Small: the send's stop rule (`send.py`, `client.py`) and its tests | at the central rates, every score within 15 minutes and 45 at worst; at the slowest rates still hours late | no help | none known |
| C. Send the team seasons' ranks every 15 minutes, not every tick | Large: how a publish is planned, owed and checked | with B, every score within one tick at the central rates; ranks up to 15 minutes old | its week 1 form (the season's average every 15 minutes) is a recorded remedy | the proof that a publish sends exactly what changed must be redone |

**Recommendation: A and B together, both before the cutover.** A removes the shortfall; B
stops wasting half of any limit, including the payments' after play. C only if the
rehearsal shows A and B are not enough; it is large and comes back to the owner first.

**Not known:** the build speed in production (the outcome under B swings with it); whether a
match-day cycle plus a 13 to 31 second send stays under 300 seconds.

**The second choice: the rehearsal's third pass rule.** It says a new score is visible
through the API within six minutes of appearing at the stand-in for The Blue Alliance. No
pipeline at Google can meet it: a score waits for the next tick (up to 300 s), then a cycle
(up to 250 s on a busy day, estimated from December's), then the API's one-minute cache.
After A and B the bound is about 7 minutes typically and about 11 at worst, close to the
pages' own. Today it is hours. The design
promised pages about 3.5 minutes typically and 8 at worst, counting a cycle of 30 to 51 s
that busy days do not have, and ruled that the API may lag the pages, a failure after 15
minutes. The options: (1) a fixed 11 minutes; (2) relative to the pages: the API never more
than its one-minute cache behind the pages, and no score left for a later publish, with the
time reported for the owner to judge; (3) keep six minutes as phase 4's target, not as a
gate. **Recommendation: (2),** since it tests what this work changes; the pages' own
lateness is the pipeline's, measured by the same rehearsal.

## What the match-day rehearsal must still prove

Beside its pass rules, at every tick: the cycle's length against 300 seconds, the rows owed,
and the age of the oldest score not yet in the row store.

# The mirror's server on Cloudflare: can the row store stay current on a match day?

Written Mon 2026-12-21. Read after [the overview](2026-12-17-server-on-cloudflare-overview.md),
whose terms this page uses. It answers the owner's question before the match-day rehearsal
is built: can owed rows keep falling further behind on a busy day and never catch up? It
asks for two decisions. How each figure was obtained is in
[the details](2026-12-17-server-on-cloudflare-staying-current-details.md).

## The answer

In the model, the architecture stays current on a busy Saturday once the **send limit**
(the time a publish may spend sending its changed rows to the row store) is 60 seconds, and
nothing found calls for a different direction; this holds only if a match-day **cycle**
(the pipeline's run after each change at The Blue Alliance) plus its send fits in the 300
seconds between **ticks** (the five-minute schedule), which the match-day rehearsal must
measure. The row store itself is fast enough by a wide margin. What can fall behind is the
pipeline's **sending step**, the part of each publish that sends changed rows to the row
store: today its send limit is 15 seconds, and its **stop rule**, which keeps time back for
its last calls, can keep back about half of that after one slow call (modelled). Whether
today's code falls behind depends on speeds not yet measured in production. The model was
run at three sets of speeds for the pipeline and the row store: the slowest, the central
(each speed in the middle of the range tried for it) and the fastest that the evidence
allows. On the busiest ordinary Saturday of 2026, scores reach the API on time at the
fastest, about six hours late at the median at the central, and not before the daily sweep
at about 21:30 PT at the slowest. With a send limit of 60 seconds, every score is sent in
the publish that sees it at all three, even if a long cycle makes every other tick skip.
What binds then is the pipeline's own cycle, which exists at Google today, with or without
Cloudflare: every five minutes a tick asks whether The Blue Alliance has changed, and if it
has, a cycle runs (ask, recompute, write the prepared files, then the sending step). In
December a cycle over the finished 2026 season took 121 to 238 of the 300 seconds between
ticks, and one earlier record holds 280. Week 1 still needs one of the overview's three ways
out.

| Sat 2026-03-21, the busiest day of weeks 2 to 8 | | How known |
|---|---|---|
| Rows that change in a tick: typical, busiest tenth, peak | 4,200, 5,700, 7,700 | computed locally, with an estimate for rankings |
| Rows the sending step sends in a tick today, central (slowest to fastest) | 3,000 (1,100 to 7,700 or more) | modelled |
| Rows the row store could take in a tick | about 450,000 | derived from measured call times |
| Seconds to send a tick's rows with no send limit, typical tick at central speeds to peak tick at the slowest | 13 to 31 | modelled |
| Seconds of a cycle over the finished 2026 season | 121 to 238 | measured, December |

**Measured:** the row store's call times on the seventh ship, December's cycles, and three
daily sweeps whose sends stopped with 2.8 to 3.5 of their 15 seconds unused. **Computed
locally:** the rows that change in each five minutes of the recorded day. **Derived:** how
fast the pipeline builds this season's rows in production, from the daily sweep's older
rows. **Modelled:** the pipeline's own sending code run tick by tick on a clock set to those
speeds. **Not known:** that build speed for real, a match-day cycle's length, real match-day
traffic, and why row store calls are twice as slow on the seventh ship as before the sixth.

## The decision: what to do about the sending step

**Why the send limit exists.** The sending step runs inside the server at Google, after the
prepared files are written, holding the pipeline's lock, so the current publish's files are
never delayed; the send limit caps what a slow row store can cost the next cycle (the
owner's ruling of Thu 2026-12-17: pages served fast outrank the API's freshness). The plan
sized it at three times the largest publish it foresaw and a third of a slow cycle, then
taken as 51 seconds. Busy cycles are estimated at 200 to 250 seconds and a busy publish's
send is modelled at 13 to 31 seconds, so by the plan's own rule the send limit would be 70
to 80 seconds. One more reason is an inference, not written down: the send runs in the one
server process that also answers the API's clients. That reason ends at the cutover, when
the API Worker answers them, and returns if the routing switch is turned back; the
documented reason does not depend on the cutover.

**What the code does today.** A tick makes two sends, each with its own send limit: the
cycle's publish and then a **payment**, a send of owed rows only. Planning takes 1.5 to 3 of
the 15 seconds, and the stop rule keeps back about 7 more at central speeds (about 11 at the
slowest). Owed rows at central speeds: 8,000 to 13,000 from 07:45 to late afternoon, cleared
by about 19:15 PT while the last matches are still played; at the slowest, some are left for
the daily sweep.

| Option | Size | A busy Saturday | Week 1 | Risk |
|---|---|---|---|---|
| A. A send limit of 60 s once the API Worker answers clients (15 s while the server does) | Small: one setting made shippable, its tests and three guides | every score in the publish that sees it, at all three speeds | enough at central speeds, not at the slowest | a slow row store can hold the next cycle 120 s (60 s for each of the two sends) unless the payment keeps 15 s (75 s) or both share one 60 s limit; a long cycle plus the send can make the next tick skip |
| B. Keep 15 s; the stop rule keeps back only what the last calls need | Small: the stop rule and its tests | at central speeds nine scores in ten within 15 minutes, the latest after 45; at the slowest speeds still hours late | no help | a slow call at the very end can leave no time for the calls that close and confirm a send, a recorded failure where today's rule stops cleanly; not modelled |
| C. Send team season rows every 15 minutes, not every tick | Large: how a publish is planned, owed and checked | with B, every score within one tick at central speeds; a team's season rating and ranks up to 15 minutes old | its week 1 form, the season's average every 15 minutes, is one of the three ways out | the proof that a publish sends exactly what changed must be redone |

**Recommendation: A and B together, built and shipped before the cutover.** The 60 seconds
take effect in production when the routing switch names the API Worker, and in the match-day
rehearsal from its first run; the tick's two sends share them (or the payment keeps 15
seconds), so a slow row store holds the next cycle at most about a minute. B stops the stop
rule wasting half of any send limit, including that of the payments after play ends. C only
if the rehearsal shows A and B are not enough; it is large and comes back to the owner first.

**As built** (the ninth ship, Mon 2026-12-21, a choice made for the owner to confirm): B,
and A as 15 s a send while the server answers clients and 30 s a send once the API Worker
does, so a tick's two sends hold the next cycle about 72 s at most. The two sends can run
on different server instances, so one 60 s limit could not be shared between them; 30 s
each keeps the tick's total near 60 s. In the model that sends every score at once at
central speeds, but at the slowest speeds scores can be up to 14 ticks late (2,831 rows
owed at the peak; [the details](2026-12-17-server-on-cloudflare-staying-current-details.md)).
The alternative, 60 s for the publish's send, sends every score at once at every modelled
speed and holds the next cycle up to about 102 s.

**Not known:** the build speed in production, on which B's outcome swings; whether a
match-day cycle plus its send fits in the 300 seconds between ticks.

## The decision: the rehearsal's freshness rule

**What the rule is for.** The rehearsal's third pass rule says a new score is visible
through the API within six minutes of appearing at the stand-in for The Blue Alliance: one
tick plus the API's one-minute cache. It is there to catch an API that falls behind.

**What the pipeline can meet.** A score waits for the next tick (up to 300 s), then a cycle
(estimated at 200 to 250 s on a busy day, its send included), then the cache. With A and B
that is about 7 minutes typically and about 11 at worst, five more when a long cycle makes a
tick skip; today it is hours at central speeds. The design put pages at about 3.5
minutes typically and 8 at worst, as the pipeline stood on Wed 2026-12-16, counting a cycle of 30 to 51 seconds
that busy days do not have; the owner's ruling of Thu 2026-12-17 lets the API lag the pages,
a failure after 15 minutes.

| Option | What a pass proves | What it lets through | What the owner sees |
|---|---|---|---|
| 1. A fixed 11 minutes | scores within 11 minutes | nothing slower; a skipped tick fails it | a pass or fail on one number, tied to Google's cycle |
| 2. Relative to the pages: the API at most the send limit plus its one-minute cache behind them, and no score left for a later publish; the time itself reported | the sending step keeps up | a slow cycle, which the report shows; it fails a week 1 day at the slowest speeds | whether this work keeps up, and the pipeline's own lateness beside it |
| 3. Six minutes kept as phase 4's target, not a gate | nothing at Google | everything | no gate on freshness before phase 4 |

**Recommendation: option 2.** It tests what this work changes, and the cycle's lateness,
which exists today with or without Cloudflare, is reported for the owner to judge.
**Not known:** a match-day cycle's length, which sets the figure the report will show.

## What the match-day rehearsal must still prove

Beside its pass rules, at every tick: the cycle's length, its send included, against the 300
seconds between ticks, which confirms or overturns the answer above; the rows owed; and the
age of the oldest score not yet in the row store.

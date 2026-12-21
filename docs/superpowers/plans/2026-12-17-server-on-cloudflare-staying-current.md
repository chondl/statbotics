# The mirror's server on Cloudflare: can the row store stay current on a match day?

Written Mon 2026-12-21. Read after [the overview](2026-12-17-server-on-cloudflare-overview.md),
whose terms this page uses. It answers the question the owner set before the match-day
rehearsal is built ([the rehearsal page](2026-12-17-server-on-cloudflare-match-day-rehearsal.md),
"The decision"): can owed rows keep falling further behind on a busy day and never catch
up? How each figure was obtained is in
[the details](2026-12-17-server-on-cloudflare-staying-current-details.md).

## The answer

**The architecture can stay current; the sending step as built today cannot.** The row
store takes rows far faster than a match day makes them. What falls behind is the sending
step, held to a budget of 15 seconds. Without that budget, which phase 4 removes and which
could also be removed at Google, every scored match reaches the row store within the tick
that sees it, at every rate the measurements allow.

- On the busiest Saturday of weeks 2 to 8, a typical tick (one run of the five-minute
  schedule) changes about 4,200 rows; 5,700 in the busiest tenth of ticks, 7,700 at the peak.
  The sending step today sends about 3,000 a tick at the central estimate of its rates: a
  margin (rows sent over rows changed) of about 0.7. Across the rates the measurements allow,
  the margin is 0.25 to 1.8 or more: there is no safety margin.
- At the central estimate, owed rows stand at 8,000 to 13,000 from mid-morning to late
  afternoon. The scored matches' own rows are sent last and reach the row store about six
  hours late at the median, twelve at worst. These are modelled.
- Owed rows do not grow without bound. A row that changes again is owed once, so the debt is
  capped by the rows the day changes, and the daily sweep at about 21:30 PT pays whatever is
  left. But all day the API serves old scores.
- Without the budget, sending a busy tick's rows takes 13 to 18 seconds at the median and
  at most 23 to 31 seconds, of the 300 between ticks.
- The rest of the tick is now the narrower margin. Asking The Blue Alliance, recomputing and
  writing the prepared files took 121 to 238 seconds a cycle for the whole 2026 season in
  December; no match-day tick has been timed. That is a limit of the pipeline at Google
  today, with or without the row store.
- Week 1 changes about 18,000 rows a tick, every tick. No send held to 15 seconds keeps up;
  without the budget it takes about 50 to 70 seconds a tick.

## Terms

- **A tick** is one run of the five-minute schedule. A tick that finds a change at The Blue
  Alliance starts **a cycle**: ask, recompute, write the prepared files, then a publish.
  After the cycle the same tick makes **a payment**, a send of owed rows only.
- **The sending step** is the part of a publish, and of a payment, that plans, builds the
  changed rows and sends them to the row store in calls of up to 500 rows, then closes the
  publish (**the commit**) and compares each table's count and checksum with the row store
  (**the check**).
- **The budget** is the 15 seconds each sending step may spend, counted from its start.
- **The arrival** is how many rows change between two ticks, a row changed twice counted
  once. **The capacity** is how many rows a tick's publish and payment send while rows are
  owed. **The margin** is capacity over arrival.

## The figures

| | Weeks 2 to 8, Sat 2026-03-21 | Week 1, Sat 2026-03-07 |
|---|---|---|
| Ticks with a scored match | 169, from 05:45 to 20:25 PT | 214 |
| Scored matches | 1,572; a tick: median 8, busiest tenth 18, peak 25 | 1,167 |
| Arrival a tick: median, busiest tenth, peak | 4,200, 5,700, 7,700 | about 18,000 every tick |
| Capacity a tick today (central; range) | 3,000 (1,100 to 7,700 or more) | the same |
| Margin at the median arrival (central; range) | 0.7 (0.25 to 1.8 or more) | about 0.16 |
| Sending time a tick without the budget | median 13 to 18 s, at most 23 to 31 s | about 50 to 70 s |

The arrival was measured locally with the pipeline's own planning code over each recorded
day, five minutes of match time at a time. It counts only rows that existed that day and
adds an estimate for rankings and alliances, which the recorded tables hold only at their
final values. A scored match changes about 410 rows here, against 1,170 in the replay of
Thu 2026-12-17, which played one minute at a time and re-predicted matches of events weeks
away.

**The rates**, measured on the seventh ship on Mon 2026-12-21 (the eighth, at 14:51 PT,
changed only how reads are timed): a row store call took 0.3 s at the median and 0.9 s in
the slowest tenth, some 1,500 rows a second; a replayed slice of the busy Saturday sent 160
rows a second end to end. The pipeline's building of a 2026 row in production is estimated
at 1.3 to 3 ms. Capacity and sending times are modelled: the pipeline's own sending code run
on a clock set to these rates. At the replay's rate, a floor, the busiest tick's send
without the budget would take 48 s: the conclusion holds.

## Why owed rows do not catch up

Five things in the code hold today's capacity below the arrival:

1. **A fixed budget.** Each sending step stops after 15 seconds, however much is owed.
   Planning takes 1.5 to 3 of them.
2. **The stop rule keeps half the budget back.** A publish sends no more once what is left
   is less than eight of its slowest calls so far: one batch, the commit, and a check call for
   each of its six tables (the five listed below and the teams). One call of 0.9 s puts 7 of
   the 15 seconds out of reach. The daily sweeps of Fri 2026-12-18 to Sun 2026-12-20 show it:
   each one's publish of a past season stopped with 2.8 to 3.5 s of the budget unused.
3. **The payment pays little.** It first reads the season's tables (5 to 9 s on Thu
   2026-12-17, the last time a tick paid) inside the same 15 seconds; the stop rule ends it
   after its first slow call.
4. **The same rows go first, every tick.** Rows are sent table by table (the season,
   events, team seasons, team events, matches) and in key order. A team season holds its
   ranks, percentiles and normalised rating, which move for most teams with any match:
   about 2,700 of them change every tick and are sent before anything else. The matches,
   which hold the scores, come last.
5. **The age figure does not reset during play.** The ledger (the record of owed rows by
   season) keeps the time a season first owed rows until it owes none. So the run figure
   `row_store_owed_age_s` grows all day even when every owed row is minutes old: "farther
   and farther behind" is partly how it is counted.

Planning does not grow with the debt, and nothing makes owed rows grow while capacity is
spare; items 2 and 3 make the capacity much smaller than the budget suggests.

## The rest of the tick

No run record of the 2026 season is kept: Sentry's run lines (one line per pipeline run)
begin Tue 2026-12-15 and the server's log keeps 30 days. The closest evidence is December's
cycles of the whole 2026 season (24,341 matches), whose steps the log times:

| Step | Tue 2026-12-15 | Thu 2026-12-17 |
|---|---|---|
| Ask The Blue Alliance | 39 s | 85 s |
| Recompute | 22 s | 28 s |
| Write the prepared files | 122 s (4,185 written) | 80 s (none written) |
| Records, snapshot, row store | 6 s | 31 s |
| Other steps | 9 s | 14 s |
| Whole cycle | 198 s | 238 s |

On Sat 2026-03-21 fewer matches had been played, so recomputing is shorter; but up to 25
events score in a tick, so asking takes longer and many files are written. A cycle of 200 to
250 s plus the payment is close to the 300 s between ticks; a longer one makes the next tick
skip, and its scores wait five minutes more. The slowest cycle of the 2026 season on record took 280 s.

## Readers while writing

Known: in the replay of Thu 2026-12-17, during publishes, single lookups answered within
0.74 s at the 99th percentile and 1,000-row pages within 0.94 s; in the synthetic test, 75
answers during three publishes, the slowest 1.21 s; during the daily sweep's writes, real
requests stayed under 0.15 s. Not known: readers under match-day traffic now that a call on
2026 rows takes up to 1.8 s, and while sending runs 13 to 31 s a tick without the budget.

## Measured, modelled, not known

| | |
|---|---|
| Measured | The arrival over the recorded days; the row store's call times and the replay's rate on the seventh ship; the stop rule's unused seconds in production; December's cycle steps |
| Modelled | Capacity, owed rows and delays tick by tick; sending time without the budget |
| Not known | How fast the pipeline builds 2026 rows in production; a match-day cycle's length; real match-day traffic; how The Blue Alliance spreads scores over a tick; the payment's read on the seventh ship; why a row store call takes twice as long as on Thu 2026-12-17 |

## What the match-day rehearsal must still prove

Beside its pass rules it must report, at every tick: the whole cycle's length against
300 s, the rows owed, and the age of the oldest scored match not yet in the row store. Its
third pass rule cannot hold as written (below, "Differences from other pages").

## Directions

- **Remove the budget, in phase 4 or at Google.** A publish sends all of the tick's
  changes, 13 to 31 s on a busy Saturday, and no row is owed at any modelled rate. At Google
  the cycle grows by those seconds (no page waits: the send follows the prepared files); in
  phase 4 the cycle's length is not known.
- **Reserve for the check what the check costs.** Its calls are small reads. Modelled at the
  central rates, inside 15 s, the longest wait for a score falls from twelve hours to 45
  minutes; at the pessimistic rates it does not suffice.
- **Send the team seasons' ranks every 15 minutes, not every tick.** Modelled with the fair
  reserve at the central rates: every score within one tick. The same idea, applied to week
  1's season average, is one of the recorded week 1 remedies.

## Differences from other pages

- **The rehearsal page** expects a late score to be "five or ten minutes late"; modelled,
  it is hours. It gives about 13 matches a publish; the recorded day has 8 at the median and
  9 on average. Its third pass rule (a score visible within six minutes) cannot hold with a
  cycle of 200 s or more: a score posted just after a tick reaches the row store 300 s plus a
  cycle later. The rule needs restating before the rehearsal is built.
- **The overview** says week 1 changes about 20,000 rows a scored match. The replay of
  2026-03-07 sent about 40,000 a publish of one match, counting matches of events not yet
  started; about 18,000 of those rows existed that day. It says the sixth ship's first daily sweep "sent its rows in 13.4 s and left none owed": 13.4
  s is the sweep's last payment, after its publish of 2013 had been stopped by the budget
  owing 6,356 rows. Its 34,829 is rows built; the sweep sent 8,661.
- **The replay of Thu 2026-12-17** wrote 680,755 rows for 162,046 sent because each upsert
  rewrote all its row's indexes. Since the sixth ship an upsert writes about one row, but a
  call takes about twice as long: on the same rows the replay's rate fell from 202 to 160
  rows a second.
- **DEPLOY.md §3** calls `row_store_owed_age_s` the age of the oldest debt; it is the time
  since the season last owed nothing.

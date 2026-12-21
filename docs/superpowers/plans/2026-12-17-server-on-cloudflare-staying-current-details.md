# Can the row store stay current on a match day: working detail

Written Mon 2026-12-21, beside [the findings page](2026-12-17-server-on-cloudflare-staying-current.md),
holding how each of its figures was obtained and the backing of its two decisions. Times
are Pacific. The scripts named here lived in a scratch folder
outside the repository and are described, not kept.

## The arrival

**How it was held.** A script ran the replay's own machinery (`src/row_store/replay.py`:
`load_season`, `epa_seed`, `day_plan`, `season_at`) on the seventh ship's code (`ecd2c474`)
with five-minute windows of match time in place of one-minute ones. Each window was planned
by `send.plan_publish` against an in-memory last-sent record kept by `record.taken`, and
sent by `send.send_plan` with no budget to `tests/fake_row_store.py`, the fake the tests
use, so each window's count is what a publish of that window would send if nothing were
owed. The season's tables were read from production's bucket read-only (the downloads
went to the scratch folder). A window is a five-minute span of the matches' times
(`Match.time`, TBA's scheduled time), aligned to the clock as the ticks are. Windows with no
scored match were left out: no cycle runs for them. Sat 2026-03-21 ran in parts in
parallel (windows 0 to 84, 85 to 139 and 140 to 168; the second part was stopped by the
machine's memory limit at window 141 and the third began again at 140), each part starting
from the season with every earlier window played; Sat 2026-03-07 (1,167 scored matches in
214 windows) ran its first 6 windows only (below).

**Corrections to the replay's count**, both shown separately:

- *Match rows of events not yet started.* The recorded tables hold every match of the
  season, so the replay re-predicts matches of events weeks away. On the day, The Blue
  Alliance held no schedule for them. Rows of matches whose event starts after the day are
  counted apart and left out of "existing that day".
- *Rankings and alliances*, which the replay holds at their final values. Estimate: every
  team event of an event with a qualification match scored in the window (its ranking
  moves), and at an event's first playoff match its alliance teams' team events and the
  event, each only when the window did not already change that row. An upper bound for
  rankings, as not every team's rank moves with every match.

**Sat 2026-03-21** (169 windows, 05:45 to 20:25 PT, 1,572 scored matches), rows a window:

| | Median | 90% | Peak | Mean |
|---|---|---|---|---|
| Scored matches | 8 | 18 | 25 | 9 |
| Rows changed, by the replay's rule | 5,018 | 7,877 | 10,705 | 5,048 |
| of them, match rows of events not yet started | 1,165 | 2,552 | 3,716 | 1,266 |
| Rows changed that existed that day | 3,981 | 5,378 | 7,177 | 3,782 |
| The same with the ranking and alliance estimate (the arrival) | 4,209 | 5,737 | 7,676 | 3,990 |
| By table: the season | 1 | 1 | 1 | 1 |
| events | 61 | 121 | 162 | 64 |
| team seasons | 2,698 | 3,235 | 3,486 | 2,504 |
| team events | 904 | 1,577 | 3,025 | 935 |
| matches (by the replay's rule) | 1,427 | 3,083 | 4,399 | 1,544 |

The busiest window, 08:30 PT, held 21 matches of 21 events and 7,177 rows that existed.
Over the day a scored match changed 407 rows that existed (543 by the replay's rule);
in windows of ten matches or more, 319. Every row whose inputs changed also changed its
answer (rows built equal rows sent in every window). The first window (2 matches, 4,472
rows) equals publish 1 of both replays, a check that the script plans as the replay does.

**Sat 2026-03-07** (week 1, first 6 windows, one match each): every window changed about
40,000 rows (39,105 to 40,176), of which 21,940 were match rows of events not yet started;
18,015 at the median existed that day: every team season (3,835), every team event
(about 11,400, rosters being known weeks ahead), every event (341) and every existing match
(2,401). One match moves the season's score average, from which every team's rating is
made, so a window of one match and a window of twenty change the same rows. Running the
whole day was not needed for that figure and was stopped after 6 windows to free the
machine.

**Why team seasons dominate after week 1.** A team season row holds its normalised rating
(`norm_epa`, on the season's mean and spread) and its ranks and percentiles (world,
country, state, district), each relative to every team of the season
(`backend/src/db/models/team_year.py`), so one scored match moves most of them.

## The rates

**The row store's calls.** The API Worker logs every five minutes a summary of its
`row_store` family (the pipeline's and the replay's calls) and a line for every call of
1 s or more. During the replay slice of Mon 2026-12-21 13:01 to 13:23 PT on the seventh
ship (the replay sends rows in calls of up to 500, so a median call of about 0.33 s is
some 1,500 rows a second):

| Five minutes ending | Calls | Median | 90% | Longest |
|---|---|---|---|---|
| 13:05 | 78 | 0.39 s | 0.87 s | 1.6 s |
| 13:10 | 60 | 0.28 s | 0.95 s | 1.8 s |
| 13:15 | 72 | 0.28 s | 0.88 s | 1.4 s |
| 13:20 | 63 | 0.33 s | 0.99 s | 1.4 s |

During Thursday's slice (Thu 2026-12-17 11:54 to 12:27 PT, code before the sixth ship) the
same family's median was 0.13 to 0.19 s and its 90th percentile 0.60 to 0.79 s. During the
daily sweep of Sun 2026-12-20 (2013's rows, much smaller) the main row store's calls had a
median of 0.12 to 0.13 s and a longest of 0.18 s. Why the seventh ship's calls on 2026 rows
are twice as slow at the median is not known; the sixth ship added the side index and the
seventh the stepped reads.

**The replay slice.** `make replay-match-day DAY=2026-03-21 PUBLISHES=30`, started 12:39 PT,
execution `statbotics-replay-4tqh2`, writing only the `replay` row store. Its projection
(`publishes=31 upserts=76804`) was read before its writes and was in line with Thursday's
first 31 publishes. Publish 0 sent 18,124 rows in 100.3 s. Publishes 1 to 30 sent the same
58,680 rows as Thursday's publishes 1 to 30:

| | Thursday's code | The seventh ship |
|---|---|---|
| Rows written per row sent | 4.17 | 1.00 |
| Mean send a publish (1,956 rows) | 9.7 s | 12.2 s |
| End to end | 202 rows/s | 160 rows/s |
| Fit, seconds a publish | 2.42 + 3.72 ms a row | 4.23 + 4.09 ms a row |
| Longest | 19.7 s | 25.1 s |

The replay's send time includes building the rows, and the replay runs the build with the
garbage collector walking the deep copies of the season it holds (it calls `send_plan`
directly, without the pipeline's `_collector_frozen`). So its rate is a floor for the
pipeline's, not the pipeline's.

**The pipeline's own building**, from the daily sweep of Sun 2026-12-20 on the sixth ship,
read from its progress lines a minute apart:

| Step | Planning | Whole step | Rows built | Rows sent | Calls |
|---|---|---|---|---|---|
| 2013's publish, budget 15 s, stopped at matches | 2.17 s | 11.52 s | 8,701 | 1,720 | 6 |
| The payment of 2013's owed rows, no budget | 1.97 s | 13.43 s | 6,708 | 2,492 | 6 |

The sweep's run, all its sends together: 34,829 rows built, 8,661 sent, 23 calls; its last
gauge `row_store_send_s` (13.43 s) is the payment's alone. Its log line at 21:32 PT: `ROW
STORE 2013 behind: the budget of 15 s stopped the publish at matches; 6356 rows owed`. The
two sweeps before stopped the same way: 2011's publish (Fri 2026-12-18, 12.21 s, 2,434
rows owed) and 2012's (Sat 2026-12-19, 11.68 s, 1,820 owed), so each of the three left
2.8 to 3.5 s of its 15 s unused.

That is at most 1.1 and 1.7 ms a row built, calls included, for 2013's small rows. Rows of
2026 are larger (match rows carry board columns): locally 0.42 ms a row built and sent to
the fake, and production ran the same Python work 3 to 5 times slower (the interfaces,
"Settled after the preparatory ship"), so 1.3 to 2.1 ms.

**Planning** (`row_store_plan_s`): 0.92 s at the 2027 cycle on Sun 2026-12-20, 1.97 to
2.17 s at the sweep's 2013 publishes. For 2026 after one scored match the digests took
0.51 s locally, so about 1.5 to 2.5 s in production, plus five metadata calls.

**The payment's read** (`row_store_owed_read_s`): 5 to 9 s on Thu 2026-12-17, before the
collector was frozen; 2.0 s locally after. No tick has paid since, so the live figure is
not known; the model takes 5 s.

## The model

`send.send_plan`, unchanged, driven with a clock the model moves (`client._monotonic` and
`client._sleep` replaced) and a client whose calls cost what was measured. Each played
tick: the cycle's publish with a budget of 15 s less planning, then the payment with 15 s
less the read and planning, changed rows only; each after-play tick, the payment alone.
The last-sent record is kept by the pipeline's rule (a row is sent when its answer differs
from what the row store holds; its digest settles when built). The publish carries the
teams table, with nothing to send, so the stop rule keeps back eight calls as it does for
the current season.

| Parameter | Central | Range tried | From |
|---|---|---|---|
| Building a row | 2 ms | 1.3 to 3 ms | the pipeline's building, above |
| A rows call | 0.1 s + 0.5 ms a row | | the row store's median |
| One slow call a publish | 0.9 s | 0.5 to 1.4 s | the row store's 90% and longest |
| Planning | 2.5 s | 1.5 to 3 s | above |
| The payment's read | 5 s | 3 to 8 s | above |

The slow call is each publish's third rows call: the first calls carry the season's one
row and the few event rows. Results over the 169 played ticks of Sat 2026-03-21 and the 13
ticks after play to the daily sweep (21:30 PT), arrival with the corrections above:

| Scenario | Build, slow call, planning, read | Capacity while owing | Owed rows, peak | Owed at 21:30 PT | Scored match rows: delay to the row store |
|---|---|---|---|---|---|
| Central | 2 ms, 0.9 s, 2.5 s, 5 s | 2,957 a tick | 13,475 (14:45 PT) | 0 (paid by 19:15 PT) | median 77 ticks (6.4 h), 90% 128, longest 148 (12.3 h) |
| Fastest | 1.3 ms, 0.5 s, 1.5 s, 3 s | at least 7,676 (never owing) | 0 | 0 | none |
| Slowest | 3 ms, 1.4 s, 3 s, 8 s | 1,063 a tick | 16,534 | 5,917 | none sent before the daily sweep |
| Central, a publish every other tick (a cycle over 5 minutes) | as central | 3,110 a publish, half as many publishes | 17,306 | 0 | longer than central |
| Central, the stop rule keeping back one slowest call and 0.1 s a later call | as central | | 2,093 | 0 | median 0, 90% 3 ticks, longest 9 (45 min) |
| Central, team seasons sent every third tick | as central | | 5,875 | 0 | median 1, 90% 3, longest 9 |
| Central, both | as central | | 3,665 | 0 | median 0, longest 1 tick |
| Slowest, both | as slowest | | 6,542 | 0 | median 1, 90% 9, longest 30 (2.5 h) |

Owed rows in the central run, Sat 2026-03-21: 8,211 at 07:45 PT, 11,355 at 09:45, 10,778 at
11:50, 13,100 at 13:50, 12,415 at 15:50, 5,721 at 17:50, none from 19:15.

In the central run the payment's budget after the read and planning is 7.5 s, and the
stop rule ends it after its first slow call; after play, when only payments run, each sends
one batch of 500 rows.

Without the budget (the same rates, every tick's rows sent): sending takes a median of
13.1 s a tick, 17.3 s in the busiest tenth and 22.8 s at most (central); 17.8, 23.6 and
31.0 s (slowest); with the replay's rule's larger counts, 20.8, 31.7 and 42.3 s. No row
is ever owed. For week 1, 18,000 rows a tick at 2.7 to 3.7 ms a row (building and calls)
is 49 to 67 s, before planning; at the replay's 40,000, 108 to 148 s.

## The rest of the tick

| Step | Tue 2026-12-15 | Thu 2026-12-17 |
|---|---|---|
| Ask The Blue Alliance | 39 s | 85 s |
| Recompute | 22 s | 28 s |
| Write the prepared files | 122 s (4,185 written) | 80 s (none written) |
| Records, snapshot, row store | 6 s | 31 s |
| Other steps | 9 s | 14 s |
| Whole cycle | 198 s | 238 s |

On Sat 2026-03-21 fewer matches had been played, so recomputing is shorter; but up to 25
events score in a tick, so asking takes longer and many files are written: hence the
estimate of 200 to 250 s for a busy day's cycle. Plus the payment, that is close to the 300 s
between ticks; a longer cycle makes the next tick skip, and its scores wait five minutes more.

Each cycle prints its steps' times to the server's log. The two trailing cycles of 2026 in
the table: Tue 2026-12-15 11:46 to 11:49 PT (`partial, 4,185 files
written`, 198 s, before the row store step existed) and Thu 2026-12-17 16:10 to 16:14 PT
(238 s, its row store step 17.9 s on the code before the sixth ship). "Other steps" is the whole cycle less the steps listed (averages, records of wins, events
order files, the time between steps). Other partial cycles of the whole season: 121 s and
134 s with nothing written. The run lines design (Thu 2026-12-11 to Tue 2026-12-15) found a
slowest trailing cycle of 280 s and a full current-season cycle, of 2027 with no matches, of
261 s. The mirror did serve the
2026 season, but no run record of it is kept: the run lines began Tue 2026-12-15 and the
log bucket keeps 30 days (`retentionDays` 30; the oldest step line found is from Tue 2026-11-24).

## Readers while writing

- Thursday's replay probes (the progress file, row 8 of phase 1): 538 probe lines, none
  failed; lookups p50 222 ms, p90 532, p99 739, longest 1,074; 1,000-row pages p50 362,
  p90 668, p99 935, longest 1,501. Code before the sixth ship, calls about half as long as
  now.
- The synthetic test's publish part, Sun 2026-12-20: three publishes seen, 75 answers
  during them, the slowest a 1,000-row page of 1.21 s.
- The daily sweep of Sun 2026-12-20 21:30 to 21:37 PT: the real requests the API Worker
  answered in that time (a few a minute) stayed at 0.01 to 0.14 s.

## Why owed rows do not catch up

Five things in the code hold the sending step's capacity (rows sent in a tick while rows are
owed) below the arrival (rows changed between two ticks):

1. **A fixed budget.** Each publish and each payment (a tick's send of owed rows only, after
   its cycle) stops after `ROW_STORE_SEND_BUDGET_S`, 15 s, counted from its start, however
   much is owed. Planning (`row_store_plan_s`) takes 1.5 to 3 s of it.
2. **The stop rule keeps half the budget back.** `send_plan` sends no more once what is left
   is less than the slowest build so far plus `1 + calls_after` of the slowest calls so far
   (`client.nearly_spent`), where `calls_after` is the commit and one check call per table:
   eight calls for a current-season publish (six tables). One call of 0.9 s puts 7 s out of
   reach. The daily sweeps of Fri 2026-12-18 to Sun 2026-12-20 each stopped their past
   season's publish with 2.8 to 3.5 s unused (above, "The rates").
3. **The payment pays little.** It reads the season's tables inside the same budget (5 to
   9 s on Thu 2026-12-17), and the stop rule ends it after its first slow call.
4. **The same rows go first, every tick.** Tables go in the order season, events, team
   seasons, team events, matches, and keys in sorted order. About 2,700 team seasons change
   every tick (above) and are sent first; the matches, which hold the scores, come last.
5. **The age figure does not reset during play.** The ledger entry's `since` and
   `changed_since` (`send.record_owed`) stay until the entry owes nothing, so the run figure
   `row_store_owed_age_s` grows all day even while every owed row is minutes old. DEPLOY.md
   §3 calls it "the age of its oldest debt"; it is the time since the season last owed
   nothing.

Planning does not grow with the debt (digests are taken again only of rows whose values
changed, and a stopped publish sends what it built in one last batch), and nothing makes owed
rows grow while capacity is spare.

## The decision's backing

**Why the budget exists**, from the plan
([decision 6](2026-12-17-server-on-cloudflare-plan.md), Differences item 11, decision 30)
and the interfaces: the send runs after the snapshot so that a slow or failing row store
never delays a publish of prepared files (the owner's ruling of Thu 2026-12-17: "live pages
served fast outrank the API's freshness"); it "holds the server's process for at most 15 s a
publish" (DEPLOY.md §3); and 15 s was "three times the largest publish the design foresees
(week 1, about 5 s of paced writes) and a third of a slow partial run" (decision 6), a slow
partial run then being 51 s. A third of today's busy cycle (200 to 250 s, estimated) is 70 to
80 s. Not written in the plan, and so an inference: the send runs in the one server process
(one interpreter lock, interfaces "Where the step's time went") that also answers the API's
clients, so a longer send would slow them. After the cutover the server answers no public
API request (the API Worker does; `/info` and the failure check pass through), so that
inferred reason ends then; it returns if the routing switch is turned back. The cutover has
not been made, so this rests on the routing switch's design, not on observation. The send stays after the
snapshot, so a longer send delays only the next cycle, never the current publish's files. A
row store that does not answer still ends the step after one call's tries (`TRIES` 3,
`ROW_STORE_TIMEOUT_S` 10 s); the budget bounds a row store that answers slowly.

**Option A's change.** `ROW_STORE_SEND_BUDGET_S` is a tunable with its default in
`backend/src/settings.py` but not among `ROLL_TUNABLES`, so today changing it is a code
change. Made a roll tunable, it is one line in `ship.env` beside `API_ADDRESSES_SERVED_BY`,
shipped with it. It is read by `send.publish_rows`, the tick's `_pay_live` and the sweep's
first read (`_answers_within_budget`); tests that name it: `test_settings.py`,
`test_row_store_publish.py`, `test_row_store_owed.py`, `test_row_store_changed_rows.py`,
`test_row_store_fill.py`; guides: DEPLOY.md, DATA-REFRESH.md, `backend/CLAUDE.md`.
A tick makes two budgeted sends, each with the whole setting: the cycle's `publish_rows`,
then the tick's payment (`data/router.py` `_pay_live_debts` → `send.pay_owed(live_only=True)`,
one budget "counted from here"). Both hold the pipeline lock, so at 60 s each a slow row
store can hold the next cycle 120 s; with the payment kept at 15 s, 75 s; with one 60 s
limit shared by the tick's two sends, 60 s. At 60 s the model's publishes send everything,
so the payment has nothing left to send on a played tick.

**Option B's change.** `client.nearly_spent` prices every call it keeps back at the slowest
call so far. Modelled with one slowest call kept back for the batch and 0.1 s for each call
after it. Not modelled: a slow commit or check call near the end then finds the budget spent
(`client._timeout` refuses a call with none left: `row-store-failed`), or a complete send
finds no time for the check (`row-store-behind`).

**The model, by option** (Sat 2026-03-21, the corrections above, 13 ticks after play):

| Option | Rates | Owed rows, peak | Scored match rows: delay |
|---|---|---|---|
| Today (15 s) | central | 13,475 | median 77 ticks, longest 148 |
| Today (15 s) | slowest | 16,534 | none sent before the daily sweep |
| A, 30 s | central | 0 | none |
| A, 30 s | slowest | 2,831 | median 0, 90% 6 ticks, longest 14 |
| A, 60 s | central and slowest | 0 | none; sending 13 to 31 s a tick |
| B | central | 2,093 | median 0, 90% 3 ticks, longest 9 (45 min) |
| B | slowest | 14,277 | median 86 ticks (7 h), longest 161 |
| C | central | 5,875 | median 1, 90% 3, longest 9 |
| B and C | central | 3,665 | longest 1 tick |
| B and C | slowest | 6,542 | median 1, 90% 9, longest 30 |
| A, 60 s, and B | slowest | 0 | none |
| A, 60 s, a publish every other tick (a long cycle) | slowest | 0 after each publish | the skipped tick's five minutes only; sending at most 35.9 s |

The central speeds are the middle of the range tried for each (build 1.3 to 3 ms, slow call
0.5 to 1.4 s, planning 1.5 to 3 s, read 3 to 8 s), not a judgement that they are the most
likely. The row store's capacity in a tick, about 450,000 rows, is the median call (about
0.33 s for 500 rows, some 1,500 rows a second) times the 300 s between ticks: derived from
call times, not a measured throughput.

Week 1 under A: 18,000 rows a tick take 49 to 67 s of sending plus planning, so 60 s is
enough at the central rates and not at the slowest ones; every row changes again at the
next tick, so what is left stays owed until week 1's play ends.

**The third pass rule's bound.** After A and B: the next tick (0 to 300 s, 150 typical), the
cycle (estimated 200 to 250 s on a busy day; up to 238 s for the whole season in December),
the send inside it (13 to 31 s), the API's cache (0 to 60 s): about 7 minutes typical,
about 11 at worst (300 + 250 + 31 + 60 s), five more for each tick a long cycle makes skip.
The design ([lateness](../specs/2026-12-16-server-on-cloudflare-design.md), "Expected
latency: pages") gives a page about 3.5 minutes typical and about 8 at worst as of Wed
2026-12-16, and about 1 and 4 once phase 4's watcher asks every minute, counting a partial
run of 30 to 51 s; that figure came from cycles of the 2027 season, which has no matches.
The plan's Differences item 11 lets the API lag the pages, a failure past 15 minutes.

## Figures behind the corrections to other pages

- Thursday's replay slice (progress file, phase 1 row 8): 61 publishes, 138 matches,
  162,046 rows sent, 680,755 written; its publishes 1 to 30 against today's are in the
  table under "The rates".
- The replay of 2026-03-07 (progress file, phase 1 row 8) sent about 40,000 rows a publish
  of one match, as the local run's first 6 windows did; the overview's "about 20,000" a
  scored match matches neither that nor the 18,000 that existed that day.
- The rehearsal page's "roughly 13 on that day's average" against 1,572 matches in the
  169 ticks that had any (9.3 on average).

## Production writes made for this page

One: the replay slice above, to the `replay` row store, which no client reads. Nothing
else was written; the Cloud Run job `statbotics-replay` was made afresh by the command, as
it always is.

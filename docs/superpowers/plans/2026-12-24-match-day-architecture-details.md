# Match days, the architecture as it stands: details

Read after: [the main page](2026-12-24-match-day-architecture.md). The derivations behind
it, sectioned like it. Terms and marks are the main page's. The measurement records named
here were kept outside the repository unless a link is given.

## 1. The answer

The sources, oldest first, and what each contributed. Where two disagree, the newer is
used and the difference is explained in the section that uses it.

| Source | Written | Used for |
|---|---|---|
| [The server design](https://github.com/chondl/statbotics/blob/cph-staging/docs/superpowers/specs/2026-12-16-server-on-cloudflare-design.md) | Wed 2026-12-16 | The row store's running time, $0 to $8 a month |
| [The container measurements](https://github.com/chondl/statbotics/blob/cph-staging/docs/superpowers/research/2026-12-23-match-day-watcher/measurements.md) | Wed 2026-12-23 00:30 to 02:55 PT | The compute step on real hosts, the send rate of 226 rows a second, sizes started, uploads sharing one processor |
| [The watcher design](https://github.com/chondl/statbotics/blob/cph-staging/docs/superpowers/specs/2026-12-23-match-day-watcher-design.md) | Wed 2026-12-23 | Requirements, tiers of asking, calendar, the 140 s restart gap, the 232 s on a day without play, the cost of starts, the nightly pass and reads after purges, Choices |
| [Requirements, what is built, and the evidence](2026-12-23-match-day-watcher-status.md) | Wed 2026-12-23 10:30 PT | Why nothing ships while a rehearsal runs; the old layout's 2,050 files a cycle |
| [Three alternatives looked at](2026-12-23-match-day-alternatives.md) | Wed 2026-12-23 12:10 PT | The old layout's $110 a year in file writes and its 19 to 65 s uploads |
| [The season-file design](https://github.com/chondl/statbotics/blob/cph-staging/docs/superpowers/specs/2026-12-23-season-file-design.md) | Wed 2026-12-23 | Files per score, the three ships, its three choices |
| Rows billed per row changed, a replay on the real row store | Wed 2026-12-23 11:48 to 11:56 PT | 1.0 row billed per row changed; API latency in that hour |
| [Week-1 findings](https://github.com/chondl/statbotics/blob/cph-staging/docs/superpowers/research/2026-12-23-week1/findings.md) | Wed 2026-12-23 12:30 PT, updated once built | Which rows change in week 1; the 182 s figure; the encoder's speed as built |
| The week-1 ceiling and profile | Wed 2026-12-23 17:20 PT | 121 s of fixed waiting; what compiled code could save |
| The whole-day and week-1 local runs under the new file layout | ran Wed 2026-12-23 17:09 PT to Thu 2026-12-24 00:43 PT on code before render by inputs; written up Thu 2026-12-24 01:15 PT | Write counts, step times, memory, the cost by part |
| [Render by inputs, pull request 180](https://github.com/chondl/statbotics/pull/180) | merged Wed 2026-12-23 23:51 PT | Render before and after |
| The collector measurement | Wed 2026-12-23 23:15 to 23:51 PT | Collector pauses before and after; memory level |
| Ship 1 and the fill | Thu 2026-12-24 01:12 to 02:28 PT | What is live; the alert |
| The ship 2 review | Thu 2026-12-24 05:00 to 05:50 PT | The paired-run reading of page speed |
| [The page comparison's record](https://github.com/chondl/statbotics/blob/feature/sf-match/docs/superpowers/research/2026-12-23-season-file/page-load.md) | Thu 2026-12-24 to 08:57 PT | Page speed, compressed |
| The watcher's code, `backend/src/watcher/` on `cph-staging` at `a50831e6` | read Thu 2026-12-24 | Whether a cycle waits for its row send ([section 3](#3-the-architecture-as-it-stands)) |
| [Pull request 166](https://github.com/chondl/statbotics/pull/166) and the open pull requests | read Thu 2026-12-24 09:40 PT | The state of 7.2's conditions |

The page comparison's record gives the clock times of its last runs (the compressed runs
and the 21-run comparison) as 15:57 to 16:58 PT; their records are stamped 15:57 to 16:58
UTC, which is 07:57 to 08:58 PT. This page uses the Pacific times.

## 2. Requirements against evidence

API latency, the API Worker, from the real service:

| When | What ran | 99th percentile | Mark |
|---|---|---|---|
| Thu 2026-12-17 | Replay of the recorded Saturday in production | 739 ms | measured on the real service |
| Server design, step 9 | Replay of week 1, about 40,000 rows a publish every 2 minutes | 838 ms | measured on the real service |
| 24 hours ending Wed 2026-12-23 morning | Real clients, public API, 21,528 requests | 0.47 s (median 0.05 s, largest 7.8 s) | measured on the real service |
| Wed 2026-12-23, the 3 hours before 11:48 PT | Real clients | 0.54 s | measured on the real service |
| Wed 2026-12-23, the hour holding the replay | Real clients while 18,821 rows were written | 0.62 s | measured on the real service |

The watcher would write a cycle's 2,518 rows at the median (all cycles with a change over
the whole day, measured locally) every 30 s, about 84 rows a second: about fourteen times
the rows a second of the replay of Thu 2026-12-17 (the watcher design's figure). The
week-1 replay wrote about 40,000 rows every 2 minutes, about 330 rows a second, more than
the watcher's median cycle, but as one publish every 2 minutes rather than a write every
30 s.

No 99th percentile for 1,000-row pages alone has been computed; the only 1,000-row pages
timed are the three of [section 9](#9-open-items-not-needing-a-decision).

## 3. The architecture as it stands

**What each kind of file is built from** under the new layout (pull request 180): an event
file from the event, its matches and its team events; a team file from the team and its
current season's row; the season lists, parts and team figures parts from every team year
and the season object; the season figures file from the season object, team years and
event membership. A week-1 score really changes every event file of the season, the
season lists, parts and figures, and the scoring teams' own files. Every other team file
only looked changed before render by inputs, because only the season-wide fields had moved.

**A cycle does not wait for its row send** (read from the code at `a50831e6`):

- `watcher.py` `_hand_over` follows `handover.order`: plan, then for each priority group
  build the rows in the cycle's thread and `rows_writer.submit` them, then render each
  season and `files_writer.submit` its files.
- `writers.py` `Writer.submit` puts the batch in the writer's queue and hands the write to
  a pool of one thread (`ThreadPoolExecutor(max_workers=1)`); it returns at once. The
  module's own rule: "a cycle never waits for a write".
- `Watcher.cycle` begins with `_collect`, which takes only the writes already finished
  (`Writer.collect`, no wait). Only `drain`, at the stop and the freeze, waits for writes.
- `__main__.py` `loop` starts the next cycle `cycle_s` (30 s) after the last began, or at
  once if it took longer, whether or not a send is still running.
- So the page paths do not include the send, and the week-1 page figures (219 s and 279 s
  at ×3 with the median cycle) stand as computed.
- What the code adds that the formulas leave out: the rows writer is one thread, so a
  cycle's season-wide batches wait behind a send still in flight from the cycle before; an
  own batch goes ahead of waiting season-wide batches, and a season-wide send gives way at
  its next batch boundary (`WATCHER_ROW_BATCH_ROWS`, 500 rows by default; about 2.2 s at
  226 a second). A newer value of a row still waiting takes the older one's place
  (`Queue`, `in_place`), so the queue does not grow with every cycle. The send thread
  shares the cycle's process; its own processor work (requests, not row building) may
  slow the render a little, which no measurement separates.

**The rehearsal already writes as after ship 3.** Its setting leaves the old fields out;
the setting is refused in any process that is not a rehearsal process.

**Ship 1** started Thu 2026-12-24 01:12 PT and was live in 668 s. The ship's checks found
the API Worker at the test address on the new release, and both public API addresses
answered by the server. The 2026 season was then reprocessed (01:39 PT) and the fill
wrote the season figures files of 2002 to 2025, without 2021 (01:46 PT, 49 s), each
season's stored values reproduced first: 1,550 of 1,550 for 2002 up to 15,305 of 15,305
for 2025.

## 4. Likely cost

Inputs, from the watcher design's calendar (estimated): 12,296 publishes, of which 10,955
in weeks 2 to 8 holding 15,971 scores and 1,341 in week 1 holding 2,401 scores; 4,066
hours inside some event's window (start date less 14 h to end date plus 12 h, the
mirror's rule), which touch 196 calendar days, about 20.7 hours each on average; the
other 169 days of 2026 have none (196 + 169 = 365). March holds week 1 and 45% of weeks 2
to 8.

**File writes** (measured locally): 61 writes for one score; 14.9 for each further score
up to 22; 432 for a week-1 score.

- Weeks 2 to 8: 10,955 × 61 + 5,016 × 14.9 = 0.743 million.
- Week 1: 1,341 × 432 + 1,060 × 14.9 = 0.595 million.
- March: 0.595 + 0.45 × 0.743 = 0.929 million, under R2's free million: $0. High case $1
  for restarts, nightly repairs and offseason publishes pushing March past it.

**Row writes**: 1.0 row billed per row changed plus 10 a publish (measured on the real
service: 18,851 billed for 18,821 changed over three publishes).

- Middle: 2,473 rows a cycle with a change (the mean over the whole day's 363 cycles with
  a change, measured locally; the median of the same cycles is 2,518, and of the busy
  hours' 148 cycles 1,858) × 10,955 = 27.1 million; week 1 at 17,624 a publish × 1,341 =
  23.6 million; March 35.9 million, under the 50 million included: $0.
- High: week 1 at 39,916 rows (every later schedule held) in about 1,053 publishes, the
  count with the watcher design's 135 s week-1 cycles for that heavier case (each cycle
  is longer, so fewer publish): March 54.2 million, 4.2 million over: $4.

**The container**, 4,066 hours, memory at $0.009 a GiB-hour:

| Size | Memory a year | Basis |
|---|---|---|
| 4 GiB | $146.4 | The watcher peaked at 2,941 MB; with a quarter kept free it needs 3.9 GB |
| 6 GiB | $219.6 | An upload process of about 1 GB |
| 8 GiB | $292.8 | An upload process of 2.5 GB, the largest child seen |

Disk 8 GB: $8.1. Asking while idle: $6.1 (the watcher design). Processor at $0.072 a
vCPU-hour on the whole-day local run's 56.8 local CPU s a cycle with a change (the mean
over its 363 cycles with a change): ×1.25, $17.5; ×1.53, $21.4; ×3, $41.8. The middle's
×1.53 is the fast host's ratio under the upper rule (the rating steps take 4.2 to 4.6 s
on a fast host against 3.0 s locally); it sits above the slow host's lower ratio of 1.25
because the two come from different rules (the calibrated rule gives a fast host ×0.60).
It is a midpoint for cost, not a host anyone measured the watcher on. Container total:

- low, 4 GiB: 146.4 + 8.1 + 17.5 + 6.1 = $178;
- middle, 6 GiB (the size the main page recommends): 219.6 + 8.1 + 21.4 + 6.1 = $255;
- high, 6 GiB: 219.6 + 8.1 + 41.8 + 6.1 = $276.

At 4 GiB the middle would be $182 and the year $308, $26 a month. At 8 GiB each column
rises by $73.2: the middle $328 and the year $454, $38 a month; the high $349 and the year
$550, $46 a month.

**Starts on days without play** (the watcher design, estimated): on the 169 days of 2026
with no event in its window the starter asks TBA and starts the watcher a few times a day
for about 12 minutes: $2 to $8; the middle is the midpoint.

**The nightly pass** (the watcher design): 365 nights of about 10 minutes (estimated), at
the size its measured peak needs (4,027 MB of 4 GiB in a container, so 6 GiB with
headroom): $8 to $10.

**Reads after purges**: each purge makes each Cloudflare location that serves a purged
file read it once from R2, a Class B read at $0.36 a million above 10 million free a month.
Taken as 100 locations, every publish of the year, and the reads falling in two months
(March and April):

- high, 60 addresses (the whole-day local run's largest): 60 × 100 × 12,296 = 73.8
  million, 36.9 million a month, 26.9 million over each month: 53.8 million × $0.36 a
  million = $19;
- middle, 24 addresses (its median): 29.5 million, 4.75 million over each month: $3;
- low: readers in a few locations, inside the free 10 million: $0.

**The row store's running time** (the server design, estimated): the time the row store
and the API Worker's per-client queues are busy, billed as Durable Object time at $12.50
a million GB-seconds above the plan's 400,000 GB-seconds a month. One object busy all
month fits inside the plan; several do not. The server design put it at $0 to $8 a month,
$0 to $96 a year; the middle, $48, is the midpoint. The working behind $8 is not given
there.

**Superseded files kept until removal** (estimated): every publish leaves the replaced
versions of what it wrote until the twice-yearly removal, about 38 GB a year, held up to
half a year. The high case, $3, prices the 38 GB for six months at $0.015 a GB-month
(R2's price page also quotes $0.0185; at that price about $4). The low case falls inside
R2's free 10 GB. The middle, $1, is not worked out in the sources.

**The range, part by part** (high less low): the row store's running time $96; memory $73;
processor $24; reads after purges $19; starts $6; row writes $4; superseded files $3; the
nightly pass $2; file writes $1. Together $228, the range of $229 less rounding.

**The processor after render by inputs** (estimated): the 56.8 s held 31.1 s of render; with
the render at about 3.6 s a cycle (pull request 180's median) a cycle is about 29.3 s,
so ×1.25 gives 36.6 vCPU-s × 12,296 = 125 hours, $9.0, and ×3 gives 300 hours, $21.6.

**Instance types** published by Cloudflare (read Wed 2026-12-23): standard-1 half a
processor with 4 GiB, standard-2 one processor with 6 GiB, standard-3 two processors with
8 GiB, standard-4 four with 12 GiB. The limits page lists up to 8 processors and 24 GiB an
instance, more than the price table. The container measurements of Wed 2026-12-23 started
each run at the size it named, processor and memory separately, six combinations in all
(measured in a container):

| Combination | On the published list | What happened |
|---|---|---|
| 1 processor, 2 GiB | no | started; killed for memory in the rebuild |
| 1 processor, 4 GiB | no | started; killed for memory in the first cycle's render |
| 2 processors, 4 GiB | no | started; killed for memory in the first cycle's render |
| 1 processor, 6 GiB | yes (standard-2) | ran the cycles |
| 1 processor, 8 GiB | no | ran the cycles, twice |
| 2 processors, 8 GiB | yes (standard-3) | ran every cycle |
| **2 processors, 6 GiB (the recommendation)** | no | **never started** |

The memory kills were under that night's code (every season's team years as objects, a
full render every cycle), which peaked far above the watcher as built. Prices are given
per GiB-second of memory provisioned and per processor-second used; the price page does
not say whether a size outside the table is billed at those rates.

**What the watcher needs** (the container measurements): on one processor of a slow host
the 32 upload threads slowed the next compute step from 14.5 s to 33.8 s; a second
processor changed little for one process alone (processor steps 29.9 s against 28.2 to
32.6 s). The watcher design therefore puts the upload process on a second processor. The
lateness tables scale from the compute step measured on one whole processor.

**Earlier cost figures and why they differ:**

| Figure | Written | Why it differs |
|---|---|---|
| $359 to $659 a year (the watcher design) | Wed 2026-12-23 morning | Row writes at 4.2 rows billed per row changed, measured before a change on Sat 2026-12-19 made an ordinary write cost 1 row |
| About $54 a month (the status page) | Wed 2026-12-23 10:30 PT | The watcher design's figures before both corrections |
| $21 to $44 a month (the alternatives page) | Wed 2026-12-23 12:10 PT | Correct rows and the restructured files, but the container's memory still the watcher design's |
| $21 to $40 a month, $32 at the middle; up to $46 with 8 GiB (this page) | Thu 2026-12-24 01:15 PT | Memory from the whole-day local run; writes counted on the built layout; the middle at 6 GiB |

## 5. Likely performance

### a. Lateness link by link

**The step times** of the whole-day local run, busy hours (11:00 to 15:00 PT, 148 cycles with a
change), median and 90th percentile in CPU s (measured locally, on a machine at a load of
13 to 24 against 8 processors):

| Step | Median | 90th percentile |
|---|---|---|
| Compute | 11.6 | 24.2 |
| Finding changed rows | 4.5 | 10.5 |
| Building rows | 0.8 | 3.7 |
| Render, before render by inputs | 21.8 | 45.1 |
| Render, after render by inputs (pull request 180, nine cycles from 12:00 PT) | 3.6 | 5.7 (the highest, without its collector pause) |

Rows written per cycle in the same busy hours: 1,858 at the median, 4,862 at the 90th
percentile; the score's own share 204 and 863. Files written per cycle: 67 and 175. Over
the whole day's cycles with a change the same figures are 2,518 and 4,399 rows, 75 and
155 files (160 writes at the 90th percentile).

The render after the change (pull request 180) comes from that pull request's own
measurement, the code before and after rendering the same nine cycles side by side in one
process: 33.9 to 3.6 CPU s at the median. Its "before" figure differs from the 21.8 s
above because the cycles differ.

**The two scalings** (from the whole-day local run):

- **×1.25, calibrated**: the containers measured the compute step at 14.5 s on a slow host
  against 11.6 local CPU s here.
- **×3, the watcher design's rule**: the rating steps for the whole season compute in 3.0
  s locally and 8.0 to 9.0 s on slow hosts (4.2 to 4.6 s on fast ones, ×1.53). Applied to
  every local CPU second, it treats the seconds a busy machine (load 13 to 24 on 8
  processors) added as real work too, so it is an upper bound by construction, the same
  basis the main page gives.

**The 90th percentile columns** add each step's own 90th percentile; the sources record
steps per cycle, not whole cycles, and do not give the 90th percentile of whole cycles.
The busy hours' slowest of each step (measured locally): compute 54.3, finding changed
rows 69.8, building 16.6, render before render by inputs 163.9 CPU s; rows written 10,125.
The render's slowest after render by inputs is not known over the day; the highest of
the nine cycles of pull request 180's measurement is 5.7 s. A cycle holding all of these
(not a cycle seen), at ×1.25: C = 3.2 + 1.25 × (54.3 + 69.8 + 16.6 + 5.7) = 186.2 s; API,
every changed row, 61 + 186.2 + 3.2 + 1.25 × (54.3 + 69.8 + 16.6) + 10,125 ÷ 226 + 30 =
501 s; page loaded 61 + 186.2 + 186.2 + 1.1 + 7 = 441 s (estimated).

**The send rate.** 226 rows a second is measured in a container: on a slow host of one
processor, 22,064 rows were built and sent to the real row store in a thread in 97.8 s
while the render ran (430 a second on a fast host). Building shared that thread and the
render shared the processor, so the send alone may be faster. 800 rows a second is
estimated by subtraction: the fast host's 51.1 s less the build time measured into an
in-container fake leaves about 0.52 s for each batch of about 470 rows (the week-1
findings). Both tables use 226; week 1 is also given at 800.

**The formulas** (slow host; each fixed wait at its longest): C is one cycle's work, asking
(3.2 s, measured in a container) plus the four steps scaled; the cycle under way is the
larger of 30 s and C. A change waits out the cycle under way, then its own cycle's work,
so C counts twice in every path. The page paths leave out the send because the cycle
renders while the rows writer sends ([section 3](#3-the-architecture-as-it-stands)); the
API paths assume the rows writer is free at the hand-over.

- API, every changed row: 61 + cycle under way + asking + compute + finding + building +
  rows ÷ 226 a second + 30.
- API, the score's own rows: the same with only the own rows' share of building and a send
  of about 2 s (estimated).
- Page loaded: 61 + cycle under way + C + upload (0.54 s, or 1.08 s for 175 files) + 7.
- Page inside an open visit: page loaded + 60.

**Weeks 2 to 8, worked** (the results are the main page's table):

| | ×1.25 median | ×3 median | ×1.25 90th percentile | ×3 90th percentile |
|---|---|---|---|---|
| C | 28.8 | 64.7 | 58.3 | 135.5 |
| Asking to hand-over | 24.3 | 53.9 | 51.2 | 118.4 |
| Send of every changed row at 226 a second | 8.2 | 8.2 | 21.5 | 21.5 |

**Week 1** (the week-1 local run, three scored cycles; median and slowest in CPU s):
compute 9.5 and 16.9; finding changed rows 5.3 and 12.8; building 17,764 rows 7.6 (0.42 ms
a row); render before render by inputs 12.1 and 22.5, after it 2.3 and 5.6 (pull request
180's own side-by-side measurement, whose "before" median of 9.9 s comes from other
cycles). Asking 0.3 s (measured in a container): the week-1 case asks the stand-in 29
paths (4.9 MB), where the busy stretch of weeks 2 to 8 asks 84 (5.8 MB, 3.2 s). Upload
2.2 s. The rows of teams with no match yet go last.

17,764 is the most rows a scored cycle of the week-1 local run wrote (cycle 5: 659 own,
5,804 of teams that have played, 11,301 of teams with no match yet). 17,624 is the count,
field by field, of the rows one week-1 score changes (the week-1 findings: 6,323 of teams
that have played, 11,301 of teams with no match yet). The 11,301 are the same set in both
counts: 64% of the score's 17,624 and of the cycle's 17,764 alike. The cycle's 140 extra
rows are rows of teams that have played, from other changes TBA reported in that cycle.

| | ×1.25 median | ×3 median | ×1.25 slowest | ×3 slowest |
|---|---|---|---|---|
| C | 31.2 | 74.4 | 53.9 | 129.0 |
| Send of 17,764 rows at 226 a second (measured) | 78.6 | 78.6 | 78.6 | 78.6 |
| Send of 17,764 rows at 800 a second (estimated) | 22.2 | 22.2 | 22.2 | 22.2 |

At 226 a second each "every changed row" figure is 56.4 s higher than at 800: 173, 255,
214 and 354 s become 229, 311, 270 and 410 s. Of those 78.6 s, the rows of teams with no
match yet take 50.0 s (11,301 ÷ 226), so the rows of teams that have played reach the API
about 50 s before them: at ×3 with the median cycle, by about 261 s at the latest.

The week-1 API figures here use the chain formula. The local measurements of Thu
2026-12-24 also ran the repository's week-1 simulation (the recorded first Saturday's
1,167 scores through the watcher's order and in-place queue, rows sent at 800 a second),
which gives slightly lower figures (178 s against 185 s by the formula for the same
inputs before render by inputs), because not every score meets the slowest cycle. At 226
rows a second, where a send outlasts most cycles, it has not been run.

**Earlier lateness figures and why they differ:**

| Figure | Written | Why it differs from the main page |
|---|---|---|
| Weeks 2 to 8: API 164 s, page loaded 118 s, inside a visit 178 s; week 1: API 294 s (the watcher design) | Wed 2026-12-23 morning | Render of a score's files believed about 2 s; finding changed rows counted inside the send; week-1 rows built at 1.7 ms each, a figure taken while the build shared the processor with the render |
| Week 1: 180 s, then 182 s once built (week-1 findings) | Wed 2026-12-23 12:30 PT and later | Step times from the rating steps alone (compute 5 s on a slow host), 75 own rows a score |
| Week 1: 151 s; weeks 2 to 8 about 156 s (the ceiling) | Wed 2026-12-23 17:20 PT | Anchored the slow host on the rating steps alone; a full render re-measured at 7.7 s |
| Weeks 2 to 8: 168 to 637 s; week 1: 154 to 490 s (the whole-day and week-1 local runs) | Thu 2026-12-24 01:15 PT | The render before render by inputs; rows sent at 800 a second in week 1 |

### b. Page speed

**The 21-run comparison** (Thu 2026-12-24, 08:44 to 08:57 PT; phone profile; scripts
compressed; the median of each run's new load minus its old load, in ms, and the runs in
which the new build was slower):

| Cell | Until ship 3 | After ship 3 |
|---|---|---|
| Unsettled event, cold | +5 (13 of 21) | +13 (15 of 21) |
| Unsettled event, reload inside 30 s | -4 (8) | +11 (16) |
| Unsettled event, reload after 61 s | -2 (10) | +20 (13) |
| Match of an unsettled event, cold | +8 (13) | +6 (13) |
| Match of an unsettled event, reload inside 30 s | -2 (10) | +9 (14) |
| Match of an unsettled event, reload after 61 s | +6 (16) | +4 (14) |
| Past-season match, cold | +3 (12) | 0 (10) |
| Past-season match, reload inside 30 s | +9 (14) | +7 (13) |
| Past-season match, reload after 61 s | +2 (13) | +1 (11) |
| Past-season team page, cold | +3 (12) | 0 (10) |
| Match to event move | +10 (13) | +22 (14) |

Every cell passes the rule; none is a consistent cost (slower in at least 6 of 7 runs, or
its share of 21, by more than 5 ms). The comparison's record summarises the same run as
"+3 to +13 ms" until ship 3; the paired differences its log prints are −4 to +10 ms, which
this page uses.

**Production's build against itself** (08:31 to 08:41 PT, 7 runs, 38 cells): 2 cells flagged
as a consistent cost (a past-season event, cold, phone, +26 ms; event to match move,
phone, +15 ms) and 2 failing the pass rule. This is the only noise measure, at 7 runs;
the comparison ran 21. Of the after-ship-3 differences, those of the unsettled event's
three cells and the match to event move have an attributed cause, the season figures
file's extra request; the match and past-season cells (0 to +9 ms) have none.

**Earlier runs served scripts uncompressed** (before 07:57 PT). There the event and match
pages on a phone were consistently 10 to 40 ms slower. Uncompressed, a script's added bytes cost
the phone profile several times what they cost a visitor: a cold match page took about
1,450 ms uncompressed and about 870 ms compressed. Served compressed, as the live site
serves it, those costs are gone.

**The open case** (the season figures file held 150 ms behind the event file): new build
on a phone, 958 ms held against 971 ms not held; no added wait.

### c. API latency

See [section 2](#2-requirements-against-evidence).

## 6. Week 1

**Which rows change** for one week-1 score (measured locally, field by field): 3,744 team
years, 11,495 team events, 2,041 matches (1,192 completed, whose predictions are made
again), 343 events and the season row: 17,624. 11,301 of them (64%) belong to teams with no
match yet. A typical change is in the second decimal: 0.02 EPA points at the median.

**Changes made, with their measurements:**

- Encoding: byte for byte the same on all 17,624 week-1 rows and on 687,113 rows of
  production's seasons; 0.544 to 0.402 ms a row as built with its checks.
- Collector (weeks 2 to 8 scenario, first 10 cycles): longest pause 5.87 to 0.84 CPU s;
  week 1, 6 cycles: 10.94 to 0.34 CPU s. Memory after each cycle about 2.07 to 2.46 GB over
  30 cycles.
- Render (pull request 180): a cycle with no score 22.1 to 0.5 CPU s; every cycle handed
  over identical files.

**Where the options' savings come from**: the API Worker's cache and the shorter cycle,
from the week-1 simulation (a cache of 5 s took the rows of teams with no match yet from
177 to 152 s; an interval of 15 s changed nothing on a slow host; no fast host was
simulated). The faster row send: 17,764 rows take 78.6 s at 226 a second and 22.2 s at
800, 56.4 s less (estimated); the week-1 findings name compression and several requests
at once as the way, and that step only if the real rate is below about 500 a second. The
larger container: building rows in a
second process saves about 5 s, about 2 s with the faster encoding, at 1.8 GB more memory.
Compiled code: at most about 9 s with the render re-measured.

## 7. Choices for the owner

### 7.1 Ship the new pages now

The ship 2 review (Thu 2026-12-24 05:00 to 05:50 PT) found the comparison had timed the new
pages only over files without the old fields; the comparison since times both states, as
the main page's figures do. It also found the page test that failed one run in three to be
a race in the test present on every build, including production's.

**Option (c)'s figures.** About $110 a year in file writes is the alternatives page's
estimate for the old layout, about 27.8 million file writes a year at $4.50 a million
above R2's free million a month; its month-by-month working is not on that page. Uploads
of 19 to 65 s a busy cycle were measured in a container on the old layout (3,674 changed
files a cycle, 32 at a time). **Option (b)'s figure**: keeping the normalised-EPA values
in event files costs 258 more event files a score (measured, the season-file design's
choice 2 (c)); keeping every season-wide figure there, the old fields, costs about 2,200
files a score (its choice 3 (c)). What it would cost to carry only what the event page
takes from the season figures file is not worked out.

**After ship 3**, by cell (from the table in [5b](#b-page-speed)): event pages on a phone
+13, +11 and +20 ms; the match to event move +22 ms; match and past-season pages 0 to +9
ms.

### 7.2 A short measurement in a real Cloudflare container

The arithmetic, from the write counts measured locally under the new layout:

| Part | Files written | Rows written |
|---|---|---|
| Two starts (a start writes everything that differs from its copy) | 8,930 + 8,984 | 26,631 + 30,792 |
| 10 week-1 cycles at 432 writes and 17,764 rows | 4,320 | 177,640 |
| 60 busy cycles (30 minutes) at the whole day's 90th percentile, 160 writes and 4,399 rows | 9,600 | 263,940 |
| **Total** | **about 32,000** | **about 500,000** |

- File writes at $4.50 a million: $0.14, or $0 inside the free million a month.
- Rows at $1 a million: $0.50, or $0 inside the included 50 million a month.
- The container at about $0.20 an hour (the earlier estimate: $1.60 for 8 hours).
- The rehearsal's machines at Google at about $0.33 an hour (the earlier estimate: $3.30
  for the 10-hour run).
- The comparison at the end, $0.15.
- Total: $0.68 for 1 hour with writes inside the allowances, $1.85 for 2 hours at list
  prices (estimated).
- Each start beyond the two: about 9,000 file writes and about 30,000 rows, $0.04 and
  $0.03 at list prices, $0 inside the allowances, and about 1 to 2 minutes of container
  time to ready (estimated).

**Fast and slow hosts in the earlier runs** (the container measurements): host speed was
Cloudflare's placement, not chosen, and the container's location was not recorded. Of the
seven measuring runs, four were on fast hosts (1 processor 4 GiB, 62.9 s to ready;
1 processor 8 GiB twice, 59.1 and 53.7 s; 2 processors 8 GiB, 57.0 s), two on slow ones
(2 processors 4 GiB, 97.0 s; 1 processor 6 GiB, 106.8 s), and one (1 processor 2 GiB) was
killed before it was ready, its host's speed not shown. A separate restart run's
instance was on a slow host: ready after 103.3 s at its first start, and after 102 s at
the start that followed its kill. On fast hosts the rating
steps take 4.2 to 4.6 s and the full render 19 to 22 s; on slow ones 8.0 to 9.0 s and 34
to 39 s. The measurements note that each shape ran once (8 GiB twice), so their figures
are ranges seen, not a distribution.

**The conditions' state** (Thu 2026-12-24 09:40 PT):

- The timer for building rows: `backend/matchday/contained_real.py` still times
  `w.rows.changed` (`f.timed("rows_build_s", …)`), which the watcher's cycle no longer
  calls since the priority hand-over (it calls `Rows.plan` and `Rows.build`). Not built;
  no open pull request touches it.
- The bound on purged addresses: not raised; no open pull request touches it.
- [Pull request 166](https://github.com/chondl/statbotics/pull/166), "Rehearsal setup:
  delete the Google bucket's objects in parallel": open since Wed 2026-12-23 08:28 PT, not
  a draft, with its test; its text says it is not merged because a merge needs a ship.

**The earlier container runs** (the container measurements, Wed 2026-12-23 00:30 to 02:55
PT): seven runs on six combinations of processors and memory (1 processor with 2, 4, 6 and 8 GiB, the 8 GiB twice; 2
processors with 4 and 8 GiB). Each ran a rebuild; those that lived ran the busy stretch's
cycle of 23 scores and week-1 cycles. 2 GiB and 4 GiB were killed for memory in the full
render. The code was the pipeline's own (computing whole, rendering every file, rows built
and sent in a thread), before the file restructuring, render by inputs, the priority
hand-over and the upload process.

**Why nothing ships while it runs** (the status page): a ship resets a setting of the
rehearsal's API, after which the watcher's writes are refused.

### 7.3 The whole-day real rehearsal

The estimate of Wed 2026-12-23 (before the restructuring): 1.6 million file writes about
$7.40, rows $2 to $4, the container about $1.60, the machines at Google about $3.30, the
comparison $0.15: $14 to $17. A typical cycle wrote about 2,050 files then (the status page's
figure) and 75 now (the median over the whole day's cycles with a change; measured
locally; per score the counts are about 2,200 and 45), so file writes fall to about 58,500, $0.26; the rest unchanged gives $7.31 to
$9.31 at list prices, about $5 if rows fall inside the plan's allowance.

### 7.4 A leftover file for an offseason event

In the comparison after the whole-day local run, the five points from Sat 2026-03-21
17:00 PT on (the recorded day's clock) carry the heading "left the
season: event/2026mnbt2" and are equal; under the old layout the same points counted as 5
differing.

### 7.5 The season-file design's three choices

The options, costs and unknowns on the main page are those of
[the season-file design](https://github.com/chondl/statbotics/blob/cph-staging/docs/superpowers/specs/2026-12-23-season-file-design.md#choices-for-the-owner),
which also gives its measurements: 611 of 11,951 normalised-EPA values moved by one point
for one score, 1,289 for 22 scores, 1,450 by up to two points for a week-1 score.

### 7.6 The container size

Memory measured locally: the watcher's peak 2,941 MB in the whole-day local run (3,266 MB
under the old layout), 1,797 MB in the week-1 local run; the largest child process 2,550
MB, which counts every child the run waited for and so is not certainly the upload
process. After the collector change the watcher's resident memory levels at about 2.4 GB over 30 cycles of
weeks 2 to 8.

**The 140 s gap** (the watcher design): a watcher that stops, whether by running out of
memory or by a host restart, is started again by the starter: up to 30 s for the starter
to notice, then 108.5 s from the start call to ready, measured in a container after a kill
mid-cycle on a slow host (54 to 63 s on fast hosts).

**Processors**: see [section 4](#4-likely-cost), "What the watcher needs" and the
instance types.

## 8. What went wrong and what was learned

The alert, in order (Thu 2026-12-24, Pacific):

| Time | Event |
|---|---|
| 01:12 | Ship 1, release `a50831e6`, starts; live at 01:23 |
| 01:39 | The 2026 season reprocessed |
| 01:46 | The fill writes 23 past seasons' season figures files |
| after 01:39 | 22,341 rows owed past 15 minutes: the failure check answers failing |
| 02:04 | The uptime monitor mails a downtime alert |
| by 02:28 | The tick pays the rows to zero; the failure check answers ok |

The suite on the build of ship 1 and ship 2 (measured locally, load 3 to 5 on 8
processors): the first run 775 s in all (backend 320 s, pages 268 s, deploy 79 s, API
Worker 77 s, frontend 20 s, starter 11 s); the second 833 s in all, of which the parts
recorded are backend 326 s, deploy 83 s, API Worker 87 s, frontend 20 s and starter 14 s
(530 s). Its pages time was not recorded separately; the total leaves about 303 s for
it.

## 9. Open items not needing a decision

The three slow API pages: `/v3/matches` for three events, 1,000 rows each, 7.7 to 7.8 s at
the API Worker, Wed 2026-12-23 05:06 PT; the 99th percentile of the same day was 0.47 s.
Three housekeeping items:

- The legacy Cloudflare token is to be rotated before the cutover ship.
- The synthetic API test's quiet window moved to evenings (18:00 to 00:00 PT is the
  quietest stretch): 11:00 to 17:00 PT holds about 1,384 public requests an hour, 979 a day
  more than 18:00 to 00:00 PT.
- The deploy guide counts 4 shells where there are now 5.

# Match days, the architecture as it stands: details

The derivations behind [the main page](2026-12-24-match-day-architecture.md), sectioned
like it. Terms and marks are the main page's. The measurement records named here were
kept outside the repository unless a link is given.

## 1. The answer

The sources, oldest first, and what each contributed. Where two disagree, the newer is
used and the difference is explained in the section that uses it.

| Source | Written | Used for |
|---|---|---|
| [The watcher design](https://github.com/chondl/statbotics/blob/cph-staging/docs/superpowers/specs/2026-12-23-match-day-watcher-design.md) | Wed 2026-12-23 | Requirements, tiers of asking, calendar, the container's measured steps, Choices |
| [The season-file design](https://github.com/chondl/statbotics/blob/cph-staging/docs/superpowers/specs/2026-12-23-season-file-design.md) | Wed 2026-12-23 | Files per score, the three ships, its three choices |
| Rows billed per row changed, a replay on the real row store | Wed 2026-12-23 11:48 to 11:56 PT | 1.0 row billed per row changed; API latency in that hour |
| [Week-1 findings](https://github.com/chondl/statbotics/blob/cph-staging/docs/superpowers/research/2026-12-23-week1/findings.md) | Wed 2026-12-23 12:30 PT, updated once built | Which rows change in week 1; the 182 s figure; the encoder's speed as built |
| The week-1 ceiling and profile | Wed 2026-12-23 17:20 PT | 121 s of fixed waiting; what compiled code could save |
| The whole-day and week-1 local runs under the new file layout | Thu 2026-12-24 01:15 PT | Write counts, step times, memory, the cost by part |
| [Render by inputs, pull request 180](https://github.com/chondl/statbotics/pull/180) | merged Wed 2026-12-23 23:51 PT | Render before and after |
| The collector measurement | Wed 2026-12-23 23:15 to 23:51 PT | Collector pauses before and after; memory level |
| Ship 1 and the fill | Thu 2026-12-24 01:12 to 02:28 PT | What is live; the alert |
| The ship 2 review | Thu 2026-12-24 05:00 to 05:50 PT | The paired-run reading of page speed |
| [The page comparison's record](https://github.com/chondl/statbotics/blob/feature/sf-match/docs/superpowers/research/2026-12-23-season-file/page-load.md) | Thu 2026-12-24 to 08:57 PT | Page speed, compressed |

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

The watcher would write a cycle's 2,518 rows at the median (whole day, measured locally) every
30 s, about fourteen times the write rate of the replay of Thu 2026-12-17 (the watcher
design's figure).

## 3. The architecture as it stands

**What each kind of file is built from** under the new layout (pull request 180): an event
file from the event, its matches and its team events; a team file from the team and its
current season's row; the season lists, parts and team figures parts from every team year
and the season object; the season figures file from the season object, team years and
event membership. A week-1 score really changes every event file of the season, the
season lists, parts and figures, and the scoring teams' own files. Every other team file
only looked changed before the fix, because only the season-wide fields had moved.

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
hours on days with events. March holds week 1 and 45% of weeks 2 to 8.

**File writes** (measured locally): 61 writes for one score; 14.9 for each further score
up to 22; 432 for a week-1 score.

- Weeks 2 to 8: 10,955 × 61 + 5,016 × 14.9 = 0.743 million.
- Week 1: 1,341 × 432 + 1,060 × 14.9 = 0.595 million.
- March: 0.595 + 0.45 × 0.743 = 0.929 million, under R2's free million: $0. High case $1
  for restarts, nightly repairs and offseason publishes pushing March past it.

**Row writes**: 1.0 row billed per row changed plus 10 a publish (measured on the real
service: 18,851 billed for 18,821 changed over three publishes).

- Middle: 2,473 rows a cycle with a change (measured locally) × 10,955 = 27.1 million;
  week 1 at 17,624 a publish × 1,341 = 23.6 million; March 35.9 million, under the 50
  million included: $0.
- High: week 1 at 39,916 rows (every later schedule held) in about 1,053 publishes: March
  54.2 million, 4.2 million over: $4.

**The container**, 4,066 hours, memory at $0.009 a GiB-hour:

| Size | Memory a year | Basis |
|---|---|---|
| 4 GiB | $146.4 | The watcher peaked at 2,941 MB; with a quarter kept free it needs 3.9 GB |
| 6 GiB | $219.6 | An upload process of about 1 GB |
| 8 GiB | $292.8 | An upload process of 2.5 GB, the largest child seen |

Disk 8 GB: $8.1. Asking while idle: $6.1 (the design). Processor at $0.072 a vCPU-hour
on the whole-day run's 56.8 local CPU s a cycle with a change: ×1.25, $17.5; ×1.53, $21.4;
×3, $41.8. Container total: low $178, middle $182, high $276.

**The processor after the render fix** (estimated): the 56.8 s held 31.1 s of render; with
the render at about 3.6 s a cycle (pull request 180's median) a cycle is about 29.3 s,
so ×1.25 gives 36.6 vCPU-s × 12,296 = 125 hours, $9.0, and ×3 gives 300 hours, $21.6.

**Instance types** published by Cloudflare (read Wed 2026-12-23): standard-1 half a
processor with 4 GiB, standard-2 one processor with 6 GiB, standard-3 two processors with
8 GiB, standard-4 four with 12 GiB. The limits page lists up to 8 processors and 24 GiB an
instance, more than the price table, so other sizes may exist; the sources do not say.

**Earlier cost figures and why they differ:**

| Figure | Written | Why it differs |
|---|---|---|
| $359 to $659 a year (the watcher design) | Wed 2026-12-23 morning | Row writes at 4.2 rows billed per row changed, measured before a change on Sat 2026-12-19 made an ordinary write cost 1 row |
| About $54 a month (the status page) | Wed 2026-12-23 10:30 PT | The design's figures before both corrections |
| $21 to $44 a month (the alternatives page) | Wed 2026-12-23 12:10 PT | Correct rows and the restructured files, but the container's memory still the design's |
| $21 to $40 a month (this page) | Thu 2026-12-24 01:15 PT | Memory from the whole-day run; writes counted on the built layout |

## 5. Likely performance

### a. Lateness link by link

**The step times** of the whole-day run, busy hours (11:00 to 15:00 PT, 148 cycles with a
change), median and 90th percentile in CPU s (measured locally, on a machine at a load of
13 to 24 against 8 processors):

| Step | Median | 90th percentile |
|---|---|---|
| Compute | 11.6 | 24.2 |
| Finding changed rows | 4.5 | 10.5 |
| Building rows | 0.8 | 3.7 |
| Render, before the fix | 21.8 | 45.1 |
| Render, after the fix (pull request 180, nine cycles from 12:00 PT) | 3.6 | 5.7 (the highest, without its collector pause) |

Rows written per cycle: 1,858 at the median, 4,862 at the 90th percentile; the score's own
share 204 and 863. Files written: 67 and 175.

**The two scalings** (from the whole-day measurement):

- **×1.25, calibrated**: the containers measured the compute step at 14.5 s on a slow host
  against 11.6 local CPU s here.
- **×3, the design's rule**: the whole season computes in 3.0 s locally and 8.0 to 9.0 s
  on slow hosts.

**The formulas** (worst case, slow host): C is one cycle's work, asking (3.2 s, measured in
a container) plus the four steps scaled; the cycle under way is the larger of 30 s and C.

- API, every changed row: 61 + cycle under way + asking + compute + finding + building +
  rows ÷ 226 a second (the slow container's rate) + 30.
- API, the score's own rows: the same with only the own rows' share of building and a send
  of about 2 s (estimated).
- Page loaded: 61 + cycle under way + C + upload (0.54 s, or 1.08 s for 175 files) + 7.
- Page inside an open visit: page loaded + 60.

**Weeks 2 to 8, worked:**

| | ×1.25 median | ×3 median | ×1.25 90th | ×3 90th |
|---|---|---|---|---|
| C | 28.8 | 64.7 | 58.3 | 135.5 |
| Asking to hand-over | 24.3 | 53.9 | 51.2 | 118.4 |
| Send of every changed row | 8.2 | 8.2 | 21.5 | 21.5 |
| API, every changed row | 154 | 218 | 222 | 366 |
| API, own rows | 146 | 210 | 199 | 338 |
| Page loaded | 127 | 198 | 186 | 340 |
| Page inside an open visit | 187 | 258 | 246 | 400 |

**Week 1** (the week-1 local run, three scored cycles; median and slowest in CPU s):
compute 9.5 and 16.9; finding changed rows 5.3 and 12.8; building 17,764 rows 7.6 (0.42 ms
a row); render before the fix 12.1 and 22.5, after it 2.3 and 5.6 (pull request 180).
Asking 0.3 s (measured in a container). Send of 17,764 rows at 800 a second, 22.2 s
(estimated); the start-only rows go last. Upload 2.2 s.

| | ×1.25 median | ×3 median | ×1.25 slowest | ×3 slowest |
|---|---|---|---|---|
| C | 31.2 | 74.4 | 53.9 | 129.0 |
| API, every changed row | 173 | 255 | 214 | 354 |
| API, own rows | 143 | 213 | 185 | 312 |
| Page loaded | 133 | 219 | 178 | 328 |
| Page inside an open visit | 193 | 279 | 238 | 388 |

The week-1 API figures here use the chain formula. The whole-day measurement ran the
repository's week-1 simulation instead, which gives slightly lower figures (178 s against
185 s by the formula for the same inputs before the render fix), because not every score
meets the worst cycle.

**Earlier lateness figures and why they differ:**

| Figure | Written | Why it differs from the main page |
|---|---|---|
| Weeks 2 to 8: API 164 s, page loaded 118 s, inside a visit 178 s; week 1: API 294 s (the watcher design) | Wed 2026-12-23 morning | Render of a score's files believed about 2 s; finding changed rows counted inside the send; week-1 rows built at 1.7 ms each, a figure taken while the build shared the processor with the render |
| Week 1: 180 s, then 182 s once built (week-1 findings) | Wed 2026-12-23 12:30 PT and later | Step times from the rating steps alone (compute 5 s on a slow host), 75 own rows a score |
| Week 1: 151 s; weeks 2 to 8 about 156 s (the ceiling) | Wed 2026-12-23 17:20 PT | Anchored the slow host on the rating steps alone; a full render re-measured at 7.7 s |
| Weeks 2 to 8: 168 to 637 s; week 1: 154 to 490 s (the whole-day measurement) | Thu 2026-12-24 01:15 PT | The render before the fix |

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
phone, +15 ms) and 2 failing the pass rule.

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
from the week-1 simulation (a cache of 5 s took the start-only rows from 177 to 152 s; an
interval of 15 s changed nothing on a slow host). The larger container: building rows in a
second process saves about 5 s, about 2 s with the faster encoding, at 1.8 GB more memory.
Compiled code: at most about 9 s with the render re-measured.

## 7. Choices for the owner

### 7.1 Ship the new pages now

The ship 2 review (Thu 2026-12-24 05:00 to 05:50 PT) found the comparison had timed the new
pages only over files without the old fields; the comparison since times both states, as
the main page's figures do. It also found the page test that failed one run in three to be
a race in the test present on every build, including production's.

### 7.2 A short measurement in a real Cloudflare container

The arithmetic, from the write counts measured locally under the new layout:

| Part | Files written | Rows written |
|---|---|---|
| Two starts (a start writes everything that differs from its copy) | 8,930 + 8,984 | 26,631 + 30,792 |
| 10 week-1 cycles at 432 writes and 17,764 rows | 4,320 | 177,640 |
| 60 busy cycles (30 minutes) at the 90th percentile, 160 writes and 4,399 rows | 9,600 | 263,940 |
| **Total** | **about 32,000** | **about 500,000** |

- File writes at $4.50 a million: $0.14, or $0 inside the free million a month.
- Rows at $1 a million: $0.50, or $0 inside the included 50 million a month.
- The container at about $0.20 an hour (the earlier estimate: $1.60 for 8 hours).
- The rehearsal's machines at Google at about $0.33 an hour (the earlier estimate: $3.30
  for the 10-hour run).
- The comparison at the end, $0.15.
- Total: $0.68 for 1 hour with writes inside the allowances, $1.85 for 2 hours at list
  prices (estimated).

### 7.3 The whole-day real rehearsal

The estimate of Wed 2026-12-23 (before the restructuring): 1.6 million file writes about
$7.40, rows $2 to $4, the container about $1.60, the machines at Google about $3.30, the
comparison $0.15: $14 to $17. A typical cycle wrote 2,050 files then and 75 now (measured
locally), so file writes fall to about 58,500, $0.26; the rest unchanged gives $7.31 to
$9.31 at list prices, about $5 if rows fall inside the plan's allowance.

### 7.4 A leftover file for an offseason event

In the whole-day comparison, the five points from 00:00 UTC on carry the heading "left the
season: event/2026mnbt2" and are equal; under the old layout the same points counted as 5
differing.

### 7.5 The season-file design's three choices

As in [the design](https://github.com/chondl/statbotics/blob/cph-staging/docs/superpowers/specs/2026-12-23-season-file-design.md#choices-for-the-owner).

### 7.6 The container size

Memory measured locally: the watcher's peak 2,941 MB in the whole-day run (3,266 MB under
the old layout), 1,797 MB in the week-1 run; the largest child process 2,550 MB, which
counts every child the run waited for and so is not certainly the upload process. After
the collector fix the watcher's resident memory levels at about 2.4 GB over 30 cycles of
weeks 2 to 8.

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
processors): backend 320 and 326 s, pages 268 s, deploy 79 and 83 s, API Worker 77 and
87 s, frontend 20 s, starter 11 and 14 s; 775 and 833 s in all.

## 9. Open items not needing a decision

The three slow API pages: `/v3/matches` for three events, 1,000 rows each, 7.7 to 7.8 s at
the API Worker, Wed 2026-12-23 05:06 PT; the 99th percentile of the same day was 0.47 s.
The synthetic test's window: 11:00 to 17:00 PT holds about 1,384 public requests an hour,
979 a day more than 18:00 to 00:00 PT.

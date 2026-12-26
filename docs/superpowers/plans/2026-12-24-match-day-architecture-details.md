# Match days, the architecture: details

Read after: [the main page](2026-12-24-match-day-architecture.md). The working behind it,
sectioned like it. Terms and marks are the main page's. The measurement records named here
were kept outside the repository unless a link is given.

## 1. The answer

The sources, oldest first, and what each contributed. Where two disagree, the newer is
used and the difference is explained in the section that uses it.

| Source | Written | Used for |
|---|---|---|
| [The server design](../specs/2026-12-16-server-on-cloudflare-design.md) | Wed 2026-12-16, approved Thu 2026-12-17 | The row store's running time, $0 to $8 a month; the cache bound as approved and as now stated |
| [The burst findings](2026-12-17-server-on-cloudflare-burst-findings.md) | Sat 2026-12-19 | The burst fault behind the cache bound of 30 s |
| [The watcher design](https://github.com/chondl/statbotics/blob/cph-staging/docs/superpowers/specs/2026-12-23-match-day-watcher-design.md) | Wed 2026-12-23 | The calendar, tiers of asking, the cost of starts, the nightly pass and reads after purges |
| [The season-file design](https://github.com/chondl/statbotics/blob/cph-staging/docs/superpowers/specs/2026-12-23-season-file-design.md) | Wed 2026-12-23 | Files per score, the three season-file ships |
| The whole-day and week-1 local runs | Wed 2026-12-23 to Thu 2026-12-24 | Write counts and rows per cycle, behind the cost |
| [The page comparison's record](https://github.com/chondl/statbotics/blob/feature/sf-match/docs/superpowers/research/2026-12-23-season-file/page-load.md) | Thu 2026-12-24 to 08:57 PT | Page speed |
| [The watcher-in-production design](https://github.com/chondl/statbotics/blob/cph-staging/docs/superpowers/specs/2026-12-24-watcher-in-production-design.md) | Thu 2026-12-24 | The writer switch, its gates, what it adds to the cost |
| The short container measurement's findings | Fri 2026-12-25 05:40 PT | Every figure marked measured in a container |
| [The progress file](2026-12-17-server-on-cloudflare-progress.md) | to Fri 2026-12-25 20:49 PT | The API cutover, its first hour, the preparation ship, the matching-files ship |

## 2. Requirements against evidence

**API latency, the API Worker:**

| When | What ran | 99th percentile | Mark |
|---|---|---|---|
| Wed 2026-12-23, 24 hours | Copies of real clients' requests | 0.47 s | measured on the real service |
| Fri 2026-12-25 17:03 to 18:05 PT | Real clients, the first hour after the API cutover | ordinary 1.2 s (1,371, median 0.06 s, largest 4.8 s); 1,000-row pages 0.58 s (395, largest 0.90 s) | measured on the real service |
| Short container measurement, busy Saturday | 4,209 ordinary requests and 544 pages of 1,000 rows in the row store's publish windows | 0.24 s and 0.40 s; none refused or failed; 675 queued by the client limits | measured in a container |
| Short container measurement, week 1 at six times real pace | 3,725 ordinary and 899 pages of 1,000 rows | 0.27 s and 0.61 s; none of 13,185 refused or failed | measured in a container |

The two slowest requests of the first hour, 4.8 s and 3.7 s, came in its first minutes, one
of them the verification's own browser load. In the first hour 16 real requests took 1 s
or more.

**Postings at real pace** (32 team lists and schedules, the busy Saturday): to the API
166 s at the median, 286 s at the slowest; to a page loaded 166 s and 301 s, TBA's 61 s
added (measured in a container).

## 3. The architecture

**A cycle does not wait for its row send** (read from the code at `a50831e6`): the cycle
hands each batch to a writer with a pool of one thread and returns at once; the next cycle
starts 30 s after the last began, or at once if it took longer, whether or not a send is
still running. The rows writer is one thread, so a cycle's other rows wait behind a send
still in flight from the cycle before; a score's own rows go ahead of waiting rows at the
next batch of 500.

**One score's writes** after season-file ship 3: 45 files, 61 writes counting the index of
files and the fixed-name copies (measured locally); before, about 2,200 files.

**The steps of a cycle** that saw a change, median and slowest (measured in a container):

| Step | Busy Saturday, real pace | Week 1, real pace |
|---|---|---|
| Asking TBA (the rehearsal's stand-in) | 7.0 s, 14.1 s | 4.6 s, 14.2 s |
| Computing the season | 23.6 s, 26.9 s | 18.1 s, 20.1 s |
| Finding changed rows | 3.3 s, 4.3 s | 2.0 s, 4.0 s |
| Building rows | 0.9 s, 2.9 s | 0.1 s, 6.7 s |
| Rendering files | 3.3 s, 7.4 s | 1.7 s, 5.0 s |
| Whole cycle | 39.4 s, 47.7 s | 29.5 s, 47.9 s |

Computing the season is 60% of a busy cycle. Asking alternated between about 4 s and 12 s
against the stand-in, which real TBA may not match.

## 4. Likely cost

Inputs, from the watcher design's calendar (estimated): 12,296 publishes, 10,955 in weeks 2
to 8 and 1,341 in week 1; 4,066 hours inside some event's window, on 196 days.

- **File writes** (measured locally): 61 for one score, 14.9 for each further score, 432
  for a week-1 score. March, the busiest month, about 0.93 million, under R2's free
  million: $0; $1 in the high case.
- **Row writes**: 1.0 row billed per row changed (measured on the real service). March
  35.9 million, under the 50 million included: $0; high case, week 1 at 39,916 rows a
  publish, $4.
- **The container**, 4,066 hours at 6 GiB: memory $219.6 a year; disk $8.1; asking while
  idle $6.1; processor at $0.072 a processor-hour on 56.8 local CPU s a cycle, scaled ×1.25
  ($17.5), ×1.53 ($21.4) and ×3 ($41.8). Low $251, middle $255, high $276.
- **Starts on days without play** $2 to $8; **the nightly pass** $8 to $10; **reads after
  purges** $0 to $19 (60 addresses × 100 locations × 12,296 publishes at the high end);
  **superseded files** $0 to $3 (the watcher design and the local runs).
- **The row store's running time**: the server design's $0 to $8 a month, $0 to $96 a
  year; the middle is the midpoint.
- **What the writer switch adds**: its design lists past-season runs, the nightly recheck
  and dated frozen answers at $0 to $4, and superseded files kept until their removal
  begins at $0 to $6. Its totals ($321, $385, $484) are $0, $4 and $7 above the parts
  above at 6 GiB; the table uses its totals, $3 under the sum of its listed parts at the
  high end, a difference the design does not explain.

**Memory in the container** (measured in a container):

| Process | Peak |
|---|---|
| Watcher, week 1 | 948 MB and 1,220 MB |
| Watcher, busy Saturday | 1,536, 1,519 and 1,729 MB |
| Upload process | 109 to 172 MB |
| Both together, largest | about 1.9 GB of 6 GiB |
| The same plans locally | 2,282 and 2,995 MB |

Not shown: the nightly pass's and a past-season run's memory, and growth past 2 hours.

**Billing at 6 GiB** (derived): the two runs' instances ran about 2.8 and 2.6 hours (Thu
12-24 23:26 PT to Fri 12-25 02:15 PT, and Fri 12-25 02:43 to 05:17 PT), with a nightly pass
of 165 s; at 6 GiB that is about 32.6 GiB-hours, and Cloudflare's usage figures give 32.5. At
8 GiB it would be about 43.

**The short container measurement's cost**, from Cloudflare's usage figures, Thu 12-24
22:20 PT to Fri 12-25 05:30 PT:

| Part | Usage | List price |
|---|---|---|
| Containers | 32.5 GiB-hours, 1.6 processor-hours, 43.3 GB-hours of disk | $0.42 |
| R2, the rehearsal's buckets | 94,977 class A, 7,575 class B operations | $0.43 |
| Row store, rows written | 1,942,083 | $1.94 |
| Row store and client queues, running time | 3,325 GB-seconds | $0.02 |
| The rehearsal's machines at Google, about 6.7 hours | | about $2.20 (estimated) |
| **Total** | | **about $5.00**; about $2.30 after the plan's allowances |

## 5. Lateness and speed

### a. Lateness

**How it was counted.** The measurement's conductor timed each change from TBA's post time
to the API's answer and to the event file at the edge, polling every 15 s, with TBA's
cache of 61 s (seen) added in front. The API Worker's cache, the cycle's waits and the purge
fall inside the measured part. A page inside an open visit adds the page's own copies, 60 s.

**Weeks 2 to 8**: 105 scores in steady running and 9 whose writes the deliberate restart
cut off. The 90th percentile in steady running: own rows 181 s, page loaded 211 s.
"Every changed row" adds a cycle's send of its other rows after its own: 2,012 rows at the
median (9,210 at most) in 11.6 s (20.1 s at most).

**Week 1.** The conductor stopped at Fri 12-25 00:50 PT, before the real pace, when the
nightly pass asked TBA for team media the recording lacks. So week 1 has two kinds of
figure: the conductor's timings through the stretch at six times real pace (27 scores,
each cycle covering about 3 minutes of play), and the watcher's own record at real pace (13
scores), whose row commits are measured and whose visibility is derived from the offsets
the faster stretch measured (the API showed a score 11 s after its commit at the median,
20 s at most; the edge file 32 s and 50 s).

| Path | Six times real pace, median | Six times, slowest | Real pace, median | Real pace, slowest of 13 |
|---|---|---|---|---|
| API: own rows | 121 s | 136 s | 150 s (commit 139 s) | 200 s (commit 180 s) |
| API: every changed row | | | 182 s | 240 s |
| Page loaded | 136 s | 181 s | 171 s | 230 s |
| Page inside an open visit | 196 s | 241 s | 231 s | 290 s |

Each week-1 scored cycle at real pace sent 17,550 to 20,723 rows in 22 to 40 s; two scored
cycles in a row put one send behind the other, up to about 40 s more.

**The send rate** (measured in a container):

| Case | Rows a second |
|---|---|
| Week 1 scored cycles at real pace | 478 to 824, about 610 at the median |
| Busy Saturday, every send of each start | 301, 222 and 244 (268 over all) |
| Busy Saturday, per cycle in steady running | 186 at the median, 507 at most |

Large sends near the earlier estimate of 800; small sends near the earlier measured 226,
because each publish's opening, commit and check cost the same whatever its size.

**Host speed.** Five starts of the watcher; the only comparison at one season state, 14.0 s
against 17.2 s to compute, is no twofold split, so all five are taken as one kind. The
container computed about 8 times the local machine's time (21 to 26 s against 2.7 s), past
the 1.25 to 3 times the earlier page used, so the figures are treated as the slow kind's.

**Earlier lateness figures and why they differ:**

| Figure | Written | Why it differs |
|---|---|---|
| Weeks 2 to 8: API 164 s; week 1: API 294 s (the watcher design) | Wed 2026-12-23 | Render believed about 2 s; rows built at a rate taken while the build shared the processor |
| Week 1: 182 s (the week-1 findings) | Wed 2026-12-23 | Step times from the rating steps alone |
| Weeks 2 to 8: API 146 to 366 s, page loaded 127 to 340 s; week 1: API 143 to 410 s (this page, Thu 12-24) | Thu 2026-12-24 09:45 PT | Local seconds scaled by 1.25 to 3 times; replaced by the container's measured figures |

### b. Page speed

The 21-run comparison (Thu 2026-12-24, 08:44 to 08:57 PT; phone; scripts compressed; the
median of each run's new load minus its old, in ms, and the runs in which the new build was
slower):

| Cell | Until season-file ship 3 | After season-file ship 3 |
|---|---|---|
| Unsettled event, cold | +5 (13 of 21) | +13 (15 of 21) |
| Unsettled event, reload inside 30 s | −4 (8) | +11 (16) |
| Unsettled event, reload after 61 s | −2 (10) | +20 (13) |
| Match of an unsettled event, cold | +8 (13) | +6 (13) |
| Past-season match, cold | +3 (12) | 0 (10) |
| Match to event move | +10 (13) | +22 (14) |

Every cell passed; production's build timed against itself at 7 runs flagged 2 of 38 cells,
the only measure of the harness's noise.

### c. API latency

See [section 2](#2-requirements-against-evidence).

## 6. Week 1

**Which rows change** for one week-1 score (measured locally): 3,744 team years, 11,495
team events, 2,041 matches, 343 events and the season row: 17,624. 11,301 of them (64%)
belong to teams with no match yet. A typical change is 0.02 EPA points.

**The options' savings**: the cache at 5 s took the rows of teams with no match yet from
177 to 152 s in the week-1 simulation (measured locally); pages' copies at 30 s save up to
30 s inside a visit ([the backlog](../backlog.md)).

## 7. The open choice: the API Worker's cache bound after a publish

- **The approved figure.** The server design as approved on Thu 2026-12-17 said "a cached
  answer can outlast a publish by up to 5 seconds and no longer".
- **The fault at 5 s** ([the burst findings](2026-12-17-server-on-cloudflare-burst-findings.md),
  fault B): a copy of the API Worker read the publish number at most every 5 s and waited
  for it; behind a burst, that reading queued behind other clients' reads in the row store,
  which answers a burst's reads together when it has handled them all, so cached answers
  waited seconds. The fix let a copy use a number up to 30 s old, read it again in the
  background once 5 s old, and wait only at 30 s. In the code since Sun 2026-12-20
  (`IN_FORCE_MAX_AGE_MS`).
- **The design brought in line**: on Fri 2026-12-25, before the API cutover, the server
  design's sentence was changed to 30 s, with the change and its reason in its differences
  section, and the synthetic test now judges a read after a publish against the 30 s.
- **The answer seen 9 s after a commit**: the synthetic test of Fri 12-25 13:03 to 15:26 PT
  asked `GET /v3/team_years?year=2027&metric=epa&limit=100` 9 s after publish 98's commit
  and got the answer cached under publish 97 (one count differing by one team); both
  answers were equal by 15:29 PT.

## 8. What the figures do not show

The watcher-in-production design names four observations to make before the writer switch,
on the rehearsal's own resources. What the short container measurement saw of each:

| Observation | Seen? |
|---|---|
| The production image at 2 processors and 6 GiB starts and reaches a ready watcher | Seen: five starts, each rebuilt in 66 to 84 s |
| A container's run time: a nightly pass over production-sized seasons, a past-season run of 2025 | Not seen: the nightly pass failed after 165 s on the stand-in's missing team media; no past-season run asked |
| Containers at once: two watchers through a hand-over; a watcher, a nightly pass and a past-season run | Partly: a watcher and a nightly pass ran at once; no hand-over, no past-season run |
| The copy from Google's storage at the writer switch, timed | Not seen: it runs inside the ship |
| Believed: the starter's conditional write of the request list | Not seen |
| Believed: deleting a container application stops its instances | Seen with a delay: 10.5 and 15 minutes of cycling and billing |

**What else went wrong in the measurement**: the rehearsal's setup failed twice (R2
answered each 1,000-key delete in over 20 s), fixed by smaller deletes; the first image's
cycle lines counted only writes finished during a cycle; the first busy-Saturday start
resent 30,792 rows and 8,921 files because the morning was built by the release then live.
